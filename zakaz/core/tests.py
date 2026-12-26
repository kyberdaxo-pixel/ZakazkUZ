"""Platforma yadrosi testlari: RBAC, audit, chat izolyatsiyasi va moliya."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.test import TestCase
from django.urls import reverse

from core import finance
from core.models import (
    AuditLog,
    SystemSettings,
    DirectConversation,
    DirectMessage,
    EscrowHold,
    SupportTicket,
    Wallet,
)
from public.models import Order, Profile

from core.rbac import audit

User = get_user_model()


class RegisterRoleTests(TestCase):
    def test_public_cannot_register_as_staff(self):
        response = self.client.post(
            reverse("public:register"),
            {
                "username": "haker",
                "email": "",
                "password": "parol12345",
                "password2": "parol12345",
                "role": "superadmin",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="haker").exists())


class AuditChainTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="admin_test", password="parol12345"
        )
        self.user.profile.role = Profile.Role.SUPERADMIN
        self.user.profile.save()

    def test_chain_is_valid(self):
        audit(self.user, "test_action", target=self.user)
        self.assertTrue(AuditLog.verify_chain())

    def test_tamper_breaks_chain(self):
        audit(self.user, "test_action", target=self.user)
        log = AuditLog.objects.first()
        log.action = "o'zgartirilgan"
        log.save(update_fields=["action"])
        self.assertFalse(AuditLog.verify_chain())


class PrivateChatTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            username="mijoz", password="parol12345"
        )
        self.worker = User.objects.create_user(
            username="ijrochi", password="parol12345"
        )
        self.outsider = User.objects.create_user(
            username="begona", password="parol12345"
        )

    def test_messages_are_private(self):
        conv = DirectConversation.objects.create(
            user_a=self.client_user, user_b=self.worker
        )
        DirectMessage.objects.create(
            conversation=conv, sender=self.client_user, text="maxfiy"
        )
        self.assertTrue(conv.has_participant(self.client_user))
        self.assertFalse(conv.has_participant(self.outsider))
        self.assertEqual(
            DirectConversation.objects.filter(
                Q(user_a=self.client_user, user_b=self.outsider)
                | Q(user_a=self.outsider, user_b=self.client_user)
            ).count(),
            0,
        )


class EscrowTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            username="buyurtmachi", password="parol12345"
        )
        self.worker = User.objects.create_user(
            username="bajaruvchi", password="parol12345"
        )
        self.order = Order.objects.create(
            title="Escrow test",
            description="Escrow oqimini tekshirish uchun zakaz.",
            price=Decimal("1000000"),
            client=self.client_user,
            executor=self.worker,
            status=Order.Status.IN_PROGRESS,
        )

    def test_hold_and_release(self):
        finance.deposit_funds(self.client_user, Decimal("2000000"))
        escrow = finance.hold_escrow(self.order)
        self.assertEqual(escrow.status, EscrowHold.Status.HELD)
        self.assertEqual(Wallet.objects.get(user=self.client_user).balance,
                         Decimal("1000000"))

        finance.release_escrow(self.order)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        self.assertEqual(
            Wallet.objects.get(user=self.worker).balance, Decimal("900000")
        )

    def test_double_release_is_blocked(self):
        finance.deposit_funds(self.client_user, Decimal("2000000"))
        finance.hold_escrow(self.order)
        finance.release_escrow(self.order)
        with self.assertRaises(finance.FinanceError):
            finance.release_escrow(self.order)


class RbacTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser(
            username="root", password="parol12345"
        )
        self.admin = User.objects.create_user(
            username="admin", password="parol12345"
        )
        self.admin.profile.role = Profile.Role.ADMIN
        self.admin.profile.save()
        self.client_user = User.objects.create_user(
            username="oddiy", password="parol12345"
        )

    def test_client_cannot_open_staff_panel(self):
        self.client.force_login(self.client_user)
        response = self.client.get(reverse("core:staff_dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_open_finance_panel(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("core:staff_finance"))
        self.assertEqual(response.status_code, 403)

    def test_superadmin_can_open_settings(self):
        self.client.force_login(self.superuser)
        response = self.client.get(reverse("core:staff_settings"))
        self.assertEqual(response.status_code, 200)

    def test_suspended_user_is_blocked(self):
        self.client_user.profile.is_suspended = True
        self.client_user.profile.save()
        self.client.force_login(self.client_user)
        response = self.client.get(reverse("private:dashboard"))
        self.assertEqual(response.status_code, 403)


class TicketTests(TestCase):
    def test_ticket_visibility(self):
        user = User.objects.create_user(username="foydalanuvchi", password="parol12345")
        other = User.objects.create_user(username="boshqa", password="parol12345")
        ticket = SupportTicket.objects.create(
            user=user, subject="Muammo", priority="normal"
        )
        self.client.force_login(other)
        response = self.client.get(
            reverse("core:ticket_detail", args=[ticket.pk])
        )
        self.assertEqual(response.status_code, 403)


class MaintenanceModeTests(TestCase):
    """Texnik rejim hech qachon kirish sahifasini bloklamasligi kerak."""

    def setUp(self):
        config = SystemSettings.load()
        config.maintenance_mode = True
        config.save()

    def tearDown(self):
        config = SystemSettings.load()
        config.maintenance_mode = False
        config.save()

    def test_login_page_stays_accessible(self):
        response = self.client.get(reverse("public:login"))
        self.assertEqual(response.status_code, 200)

    def test_home_is_unavailable(self):
        response = self.client.get(reverse("public:landing"))
        self.assertEqual(response.status_code, 503)
