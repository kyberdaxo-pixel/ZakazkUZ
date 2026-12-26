from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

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
                "role": "executor",
            },
        )
        self.assertRedirects(response, reverse("private:dashboard"))
        user = User.objects.get(username="testijrochi")
        self.assertTrue(user.check_password("parol12345"))
        self.assertEqual(user.profile.role, Profile.Role.EXECUTOR)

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
        response = self.client.post(
            reverse("public:login"),
            {"username": "noma'lum", "password": "noto'g'ri"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "noto", status_code=200)


class OrderFlowTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            username="buyurtmachi", password="parol12345"
        )
        self.executor = User.objects.create_user(
            username="bajaruvchi", password="parol12345"
        )
        self.executor.profile.role = Profile.Role.EXECUTOR
        self.executor.profile.save()

        self.order = Order.objects.create(
            title="Test zakaz",
            description="Test uchun yaratilgan batafsil tavsif.",
            price=Decimal("1000000"),
            client=self.client_user,
        )

    def test_executor_can_accept_order(self):
        self.client.force_login(self.executor)
        response = self.client.post(
            reverse("private:order_accept", args=[self.order.pk])
        )
        self.assertRedirects(
            response, reverse("private:order_detail", args=[self.order.pk])
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.IN_PROGRESS)
        self.assertEqual(self.order.executor, self.executor)

    def test_client_cannot_accept_order(self):
        self.client.force_login(self.client_user)
        response = self.client.post(
            reverse("private:order_accept", args=[self.order.pk])
        )
        self.assertRedirects(response, reverse("private:dashboard"))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.OPEN)

    def test_complete_and_review_flow(self):
        self.order.executor = self.executor
        self.order.status = Order.Status.IN_PROGRESS
        self.order.save()

        self.client.force_login(self.executor)
        self.client.post(reverse("private:order_complete", args=[self.order.pk]))
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)

        self.client.force_login(self.client_user)
        self.client.post(
            reverse("private:order_detail", args=[self.order.pk]),
            {"action": "review", "rating": "5", "comment": "Ajoyib ish!"},
        )
        self.order.refresh_from_db()
        review = Review.objects.get(order=self.order)
        self.assertEqual(review.rating, 5)
        self.executor.profile.refresh_from_db()
        self.assertEqual(self.executor.profile.rating, 5)
