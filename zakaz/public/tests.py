from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import Bid, EscrowHold, Wallet
from core.rbac import get_profile

from .models import Order, Profile, Review

User = get_user_model()


class PublicPagesTests(TestCase):
    def test_landing_page_opens(self):
        response = self.client.get(reverse("public:landing"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Zakaz.uz")

    def test_login_and_register_pages_open(self):
        self.assertEqual(
            self.client.get(reverse("public:login")).status_code, 200
        )
        self.assertEqual(
            self.client.get(reverse("public:register")).status_code, 200
        )


class AuthFlowTests(TestCase):
    def test_register_creates_user_and_profile(self):
        response = self.client.post(
            reverse("public:register"),
            {
                "username": "testijrochi",
                "email": "test@example.uz",
                "password": "parol12345",
                "password2": "parol12345",
                "role": "worker",
            },
        )
        self.assertRedirects(response, reverse("private:dashboard"))
        user = User.objects.get(username="testijrochi")
        self.assertTrue(user.check_password("parol12345"))
        self.assertEqual(user.profile.role, Profile.Role.WORKER)

    def test_register_rejects_short_password(self):
        response = self.client.post(
            reverse("public:register"),
            {
                "username": "qisqa",
                "email": "",
                "password": "123",
                "password2": "123",
                "role": "client",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="qisqa").exists())

    def test_login_with_valid_credentials(self):
        User.objects.create_user(username="mijoz", password="parol12345")
        response = self.client.post(
            reverse("public:login"),
            {"username": "mijoz", "password": "parol12345"},
        )
        self.assertRedirects(response, reverse("private:dashboard"))

    def test_login_with_invalid_credentials(self):
        User.objects.create_user(username="noma'lum", password="noto'g'ri")
        response = self.client.post(
            reverse("public:login"),
            {"username": "noma'lum", "password": "noto'g'ri"},
        )
        self.assertRedirects(response, reverse("private:dashboard"))


class RoleEscalationTests(TestCase):
    def setUp(self):
        # Oddiy foydalanuvchi, roli ADMIN (Django superuser emas).
        self.admin = User.objects.create_user(
            username="admin_test", password="parol12345"
        )
        self.admin.profile.role = Profile.Role.ADMIN
        self.admin.profile.save()
        self.target = User.objects.create_user(
            username="target", password="parol12345"
        )

    def test_admin_cannot_promote_to_superadmin(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("core:staff_users"),
            {"user_id": self.target.pk, "role": "superadmin"},
        )
        self.target.profile.refresh_from_db()
        self.assertNotEqual(self.target.profile.role, Profile.Role.SUPERADMIN)

    def test_role_change_invalidates_tokens(self):
        profile = get_profile(self.target)
        before = profile.token_version
        profile.role = Profile.Role.WORKER
        profile.save()
        self.assertEqual(profile.token_version, before + 1)


class OrderFlowTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            username="buyurtmachi", password="parol12345"
        )
        self.executor = User.objects.create_user(
            username="bajaruvchi", password="parol12345"
        )
        self.executor.profile.role = Profile.Role.WORKER
        self.executor.profile.save()

        self.order = Order.objects.create(
            title="Test zakaz",
            description="Test uchun yaratilgan batafsil tavsif.",
            price=Decimal("1000000"),
            client=self.client_user,
        )

    def test_worker_can_bid_and_client_accepts(self):
        self.client.force_login(self.executor)
        response = self.client.post(
            reverse("core:bid_create", args=[self.order.pk]),
            {"amount": "900000", "message": "Tayyorman"},
        )
        self.assertEqual(response.status_code, 302)
        bid = Bid.objects.get(order=self.order, worker=self.executor)
        self.assertEqual(bid.status, Bid.Status.PENDING)

        # Mijoz balansini to'ldiramiz va taklifni qabul qilamiz.
        wallet = Wallet.objects.get(user=self.client_user)
        wallet.balance = Decimal("2000000")
        wallet.save()

        self.client.force_login(self.client_user)
        self.client.post(reverse("core:bid_accept", args=[bid.pk]))
        self.assertRedirects(
            response, reverse("public:order_detail", args=[self.order.pk])
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.IN_PROGRESS)
        self.assertEqual(self.order.executor, self.executor)
        escrow = EscrowHold.objects.get(order=self.order)
        self.assertEqual(escrow.status, EscrowHold.Status.HELD)

    def test_delivery_release_and_review(self):
        self.order.executor = self.executor
        self.order.status = Order.Status.IN_PROGRESS
        self.order.save()

        # Mijoz hamyonini to'ldiramiz va escrow band qilamiz.
        from core import finance

        finance.deposit_funds(self.client_user, Decimal("2000000"))
        finance.hold_escrow(self.order)

        self.client.force_login(self.executor)
        self.client.post(reverse("core:deliver_order", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERED)

        self.client.force_login(self.client_user)
        self.client.post(reverse("core:approve_delivery", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)

        self.client.post(
            reverse("private:order_detail", args=[self.order.pk]),
            {"action": "review", "rating": "5", "comment": "Ajoyib ish!"},
        )
        review = Review.objects.get(order=self.order)
        self.assertEqual(review.rating, 5)
        self.executor.profile.refresh_from_db()
        self.assertEqual(self.executor.profile.rating, 5)

    def test_dispute_locks_order(self):
        self.order.executor = self.executor
        self.order.status = Order.Status.IN_PROGRESS
        self.order.save()

        self.client.force_login(self.client_user)
        self.client.post(
            reverse("core:dispute_open", args=[self.order.pk]),
            {"reason": "Ish sifatsiz"},
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DISPUTED)
        self.assertTrue(hasattr(self.order, "dispute"))
