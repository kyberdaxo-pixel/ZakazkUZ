"""Loyihaga boshlang'ich foydalanuvchilar va demo ma'lumotlarni qo'shadi.

Ishlatish:
    python manage.py seed

Buyruq idempotent — qayta ishga tushirilsa, ma'lumotlar ikki marta
qo'shilmaydi, faqat yangilanadi.
"""
import os
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from public.models import Message, Notification, Order, Profile, Review

User = get_user_model()

SUPERUSER = {
    "username": os.getenv("SUPERUSER_USERNAME", "xalilulloh"),
    "password": os.getenv("SUPERUSER_PASSWORD", "xalilulloh.2010"),
    "email": "admin@zakaz.uz",
    "first_name": "Xalilulloh",
    "last_name": "Zakaz.uz",
    "role": Profile.Role.CLIENT,
    "bio": "Zakaz.uz platformasining egasi va bosh administrator.",
    "phone": "+998 90 000 00 00",
}

DEMO_USERS = [
    {
        "username": "aziza",
        "password": "aziza123",
        "email": "aziza@example.uz",
        "first_name": "Aziza",
        "last_name": "Karimova",
        "role": Profile.Role.CLIENT,
        "bio": "Startup loyihalari va onlayn biznes egalariman. "
        "Sifatli ijrochilar bilan ishlashni yaxshi ko'raman.",
        "phone": "+998 91 234 56 78",
    },
    {
        "username": "sardor",
        "password": "sardor123",
        "email": "sardor@example.uz",
        "first_name": "Sardor",
        "last_name": "Aliyev",
        "role": Profile.Role.CLIENT,
        "bio": "IT kompaniyasi rahbiri. Loyihalarni bosqichma-bosqich "
        "va ochiq muzokaralar asosida amalga oshiraman.",
        "phone": "+998 93 345 67 89",
    },
    {
        "username": "jasur",
        "password": "jasur123",
        "email": "jasur@example.uz",
        "first_name": "Jasur",
        "last_name": "Tursunov",
        "role": Profile.Role.EXECUTOR,
        "bio": "Python/Django dasturchisi. 5+ yillik tajriba: CRM, ERP, "
        "API va avtomatlashtirish tizimlari.",
        "phone": "+998 94 456 78 90",
    },
    {
        "username": "malika",
        "password": "malika123",
        "email": "malika@example.uz",
        "first_name": "Malika",
        "last_name": "Rahimova",
        "role": Profile.Role.EXECUTOR,
        "bio": "UI/UX dizayner va frontend mutaxassis. Figma, React va "
        "zamonaviy brend-identifikatsiya.",
        "phone": "+998 95 567 89 01",
    },
    {
        "username": "nilufar",
        "password": "nilufar123",
        "email": "nilufar@example.uz",
        "first_name": "Nilufar",
        "last_name": "Yusupova",
        "role": Profile.Role.EXECUTOR,
        "bio": "SEO va raqamli marketing mutaxassisi. Organik o'sish, "
        "kontent strategiyasi va analitika.",
        "phone": "+998 97 678 90 12",
    },
]

ORDERS = [
    {
        "title": "CRM tizim yaratish",
        "description": "Maktab uchun o'qituvchilar, o'quvchilar va ota-onalarni "
        "boshqaradigan to'liq CRM tizim kerak. Hisobotlar, davomat va "
        "to'lovlar moduli bo'lishi shart.",
        "price": Decimal("12000000"),
        "status": Order.Status.COMPLETED,
        "client": "aziza",
        "executor": "jasur",
        "days_ago": 21,
    },
    {
        "title": "Landing page dizayni",
        "description": "Yangi mahsulot uchun zamonaviy, tez yuklanadigan va "
        "konversiyaga yo'naltirilgan landing page dizayni kerak. 3 ta "
        "versiya va mobil moslashuv.",
        "price": Decimal("3500000"),
        "status": Order.Status.IN_PROGRESS,
        "client": "sardor",
        "executor": "malika",
        "days_ago": 6,
    },
    {
        "title": "Telegram bot yaratish",
        "description": "Buyurtmalarni qabul qiladigan Telegram bot: menyu, "
        "savat, to'lov holati va admin panel. Django backend bilan "
        "integratsiya.",
        "price": Decimal("2000000"),
        "status": Order.Status.OPEN,
        "client": "aziza",
        "executor": None,
        "days_ago": 3,
    },
    {
        "title": "Mobil ilova UI/UX dizayni",
        "description": "Yetkazib berish xizmati uchun iOS va Android ilovasi "
        "dizayni. Figma'da prototype, design system va 30+ ekran.",
        "price": Decimal("7500000"),
        "status": Order.Status.OPEN,
        "client": "sardor",
        "executor": None,
        "days_ago": 2,
    },
    {
        "title": "SEO optimizatsiya",
        "description": "Onlayn do'kon uchun texnik SEO audit, kalit so'zlar "
        "tahlili, ichki optimizatsiya va 3 oylik kontent rejasi.",
        "price": Decimal("1800000"),
        "status": Order.Status.COMPLETED,
        "client": "aziza",
        "executor": "nilufar",
        "days_ago": 15,
    },
    {
        "title": "E-commerce platforma yaratish",
        "description": "Katta katalog, to'lov integratsiyasi, promo-kodlar va "
        "analitika bo'lgan to'liq e-commerce platformasi. Django + "
        "PostgreSQL.",
        "price": Decimal("25000000"),
        "status": Order.Status.OPEN,
        "client": "sardor",
        "executor": None,
        "days_ago": 1,
    },
    {
        "title": "Reklama kampaniyasi uchun video montaj",
        "description": "Instagram va YouTube uchun 60 soniyalik reklama "
        "videosi. Matn, subtitr va zvuk dizayni bilan.",
        "price": Decimal("4200000"),
        "status": Order.Status.COMPLETED,
        "client": "aziza",
        "executor": "malika",
        "days_ago": 10,
    },
]

REVIEWS = [
    {
        "order_title": "CRM tizim yaratish",
        "reviewer": "aziza",
        "rating": 5,
        "comment": "Juda professional ish! Muddatidan oldin topshirdi, "
        "har bir detallni tushuntirib berdi. Rahmat!",
    },
    {
        "order_title": "SEO optimizatsiya",
        "reviewer": "aziza",
        "rating": 4,
        "comment": "Natijalar yaxshi, faqat hisobotlar biroz kechroq keldi. "
        "Ushbu hamkorlikdan mamnunman.",
    },
    {
        "order_title": "Reklama kampaniyasi uchun video montaj",
        "reviewer": "aziza",
        "rating": 5,
        "comment": "Video ajoyib chiqdi! Brendimizni to'liq akks ettirdi.",
    },
]

MESSAGES = [
    {
        "order_title": "Landing page dizayni",
        "sender": "sardor",
        "text": "Salom! Dizayn qanday ketmoqda?",
        "minutes_ago": 180,
    },
    {
        "order_title": "Landing page dizayni",
        "sender": "malika",
        "text": "Salom! Birinchi variant tayyor bo'ldi. Bugun ko'rsataman, "
        "fikringizni eshitishim kerak.",
        "minutes_ago": 150,
    },
    {
        "order_title": "Landing page dizayni",
        "sender": "sardor",
        "text": "Zo'r, kutamiz!",
        "minutes_ago": 120,
    },
]

NOTIFICATIONS = [
    {
        "user": "aziza",
        "message": 'Zakazingiz "CRM tizim yaratish" bajarildi! Baho berishingiz mumkin.',
        "read": True,
    },
    {
        "user": "jasur",
        "message": 'Yangi sharh oldingiz: 5/5 — "CRM tizim yaratish"',
        "read": False,
    },
    {
        "user": "malika",
        "message": 'Sizga buyurtma topshirildi: "Landing page dizayni"',
        "read": False,
    },
    {
        "user": "nilufar",
        "message": 'Zakaz "SEO optimizatsiya" uchun sharh qoldirildi: 4/5',
        "read": False,
    },
]


class Command(BaseCommand):
    help = "Boshlang'ich foydalanuvchilar va demo ma'lumotlarni qo'shadi."

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("Seed boshlandi..."))

        self._create_users()
        self._create_orders()
        self._create_reviews()
        self._create_messages()
        self._create_notifications()
        self._recalculate_ratings()

        self.stdout.write(self.style.SUCCESS("Seed yakunlandi!"))
        self._print_credentials()

    # ------------------------------------------------------------------
    def _create_users(self):
        users = [SUPERUSER] + DEMO_USERS

        for data in users:
            user, created = User.objects.update_or_create(
                username=data["username"],
                defaults={
                    "email": data["email"],
                    "first_name": data["first_name"],
                    "last_name": data["last_name"],
                    "is_active": True,
                    "is_staff": data is SUPERUSER,
                    "is_superuser": data is SUPERUSER,
                },
            )
            user.set_password(data["password"])
            user.save(update_fields=["password"])

            Profile.objects.update_or_create(
                user=user,
                defaults={
                    "role": data["role"],
                    "bio": data["bio"],
                    "phone": data["phone"],
                },
            )

            status = "yaratildi" if created else "yangilandi"
            self.stdout.write(f"  • {user.username} — {status}")

    def _create_orders(self):
        now = timezone.now()

        for data in ORDERS:
            client = User.objects.get(username=data["client"])
            executor = (
                User.objects.filter(username=data["executor"]).first()
                if data["executor"]
                else None
            )
            order, created = Order.objects.get_or_create(
                title=data["title"],
                client=client,
                defaults={
                    "description": data["description"],
                    "price": data["price"],
                    "status": data["status"],
                    "executor": executor,
                },
            )
            if created:
                Order.objects.filter(pk=order.pk).update(
                    created_at=now - timedelta(days=data["days_ago"]),
                    updated_at=now - timedelta(days=data["days_ago"]),
                )
            self.stdout.write(
                f"  • Zakaz: {order.title} — "
                f"{'yaratildi' if created else 'mavjud'}"
            )

    def _create_reviews(self):
        for data in REVIEWS:
            order = Order.objects.get(title=data["order_title"])
            reviewer = User.objects.get(username=data["reviewer"])
            review, created = Review.objects.get_or_create(
                order=order,
                reviewer=reviewer,
                defaults={
                    "rating": data["rating"],
                    "comment": data["comment"],
                },
            )
            if created:
                self.stdout.write(f"  • Sharh: {order.title} — qo'shildi")

    def _create_messages(self):
        now = timezone.now()
        for data in MESSAGES:
            order = Order.objects.get(title=data["order_title"])
            sender = User.objects.get(username=data["sender"])
            message, created = Message.objects.get_or_create(
                order=order,
                sender=sender,
                text=data["text"],
                defaults={},
            )
            if created:
                Message.objects.filter(pk=message.pk).update(
                    created_at=now - timedelta(minutes=data["minutes_ago"])
                )

    def _create_notifications(self):
        for data in NOTIFICATIONS:
            user = User.objects.get(username=data["user"])
            Notification.objects.get_or_create(
                user=user,
                message=data["message"],
                defaults={"read": data["read"]},
            )

    def _recalculate_ratings(self):
        for profile in Profile.objects.filter(
            role=Profile.Role.EXECUTOR
        ):
            profile.recalculate_rating()

    def _print_credentials(self):
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=" * 56))
        self.stdout.write(self.style.SUCCESS("  Kirish ma'lumotlari"))
        self.stdout.write(self.style.SUCCESS("=" * 56))
        self.stdout.write(
            self.style.WARNING(
                f"  SUPERUSER : {SUPERUSER['username']} / {SUPERUSER['password']}"
            )
        )
        for user in DEMO_USERS:
            self.stdout.write(
                f"  {user['username']:<10}: {user['password']:<12} "
                f"({user['role']})"
            )
        self.stdout.write(self.style.SUCCESS("=" * 56))
