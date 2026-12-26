from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.db.models.signals import post_save
from django.dispatch import receiver


class Profile(models.Model):
    """Foydalanuvchi profili — rol, avatar, bio va reyting."""

    class Role(models.TextChoices):
        CLIENT = "client", "Zakaz beruvchi"
        EXECUTOR = "executor", "Zakaz oluvchi"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Foydalanuvchi",
    )
    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.CLIENT,
        verbose_name="Rol",
    )
    avatar = models.ImageField(
        upload_to="avatars/", null=True, blank=True, verbose_name="Avatar"
    )
    bio = models.TextField(blank=True, verbose_name="Qisqacha ma'lumot")
    phone = models.CharField(max_length=20, blank=True, verbose_name="Telefon")
    rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
        verbose_name="Reyting",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Profil"
        verbose_name_plural = "Profillar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT

    @property
    def is_executor(self):
        return self.role == self.Role.EXECUTOR

    @property
    def initials(self):
        name = self.user.get_full_name() or self.user.username
        parts = [part for part in name.replace(".", " ").split() if part]
        return "".join(part[0] for part in parts[:2]).upper() or "Z"

    def recalculate_rating(self):
        """Ijrochi reytingini uning yakunlangan zakazlari asosida qayta hisoblaydi."""
        average = Review.objects.filter(
            order__executor=self.user
        ).aggregate(value=Avg("rating"))["value"]
        self.rating = round(average or 0, 2)
        self.save(update_fields=["rating"])


class Order(models.Model):
    """Zakaz (buyurtma)."""

    class Status(models.TextChoices):
        OPEN = "open", "Ochiq"
        IN_PROGRESS = "in_progress", "Jarayonda"
        COMPLETED = "completed", "Bajarildi"
        REJECTED = "rejected", "Rad etilgan"

    title = models.CharField(max_length=255, verbose_name="Sarlavha")
    description = models.TextField(verbose_name="Tavsif")
    price = models.DecimalField(
        max_digits=12, decimal_places=2, verbose_name="Narx (so'm)"
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        verbose_name="Holati",
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="client_orders",
        verbose_name="Zakaz beruvchi",
    )
    executor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="executor_orders",
        verbose_name="Ijrochi",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Yaratilgan")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Yangilangan")

    class Meta:
        verbose_name = "Zakaz"
        verbose_name_plural = "Zakazlar"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return self.title

    @property
    def is_open(self):
        return self.status == self.Status.OPEN

    @property
    def is_completed(self):
        return self.status == self.Status.COMPLETED

    @property
    def status_badge(self):
        return {
            self.Status.OPEN: "warning",
            self.Status.IN_PROGRESS: "info",
            self.Status.COMPLETED: "success",
            self.Status.REJECTED: "secondary",
        }.get(self.status, "secondary")


class Review(models.Model):
    """Yakunlangan zakaz uchun baho va sharh."""

    order = models.OneToOneField(
        Order,
        on_delete=models.CASCADE,
        related_name="review",
        verbose_name="Zakaz",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="given_reviews",
        verbose_name="Baholovchi",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="Baho (1–5)",
    )
    comment = models.TextField(blank=True, verbose_name="Sharh")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Sharh"
        verbose_name_plural = "Sharhlar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.order.title} — {self.rating}/5"


class Message(models.Model):
    """Zakaz bo'yicha ichki chat xabari."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="Zakaz",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages",
        verbose_name="Yuborgan",
    )
    text = models.TextField(verbose_name="Xabar")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Xabar"
        verbose_name_plural = "Xabarlar"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username}: {self.text[:40]}"


class Notification(models.Model):
    """Foydalanuvchi bildirishnomasi."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Foydalanuvchi",
    )
    message = models.TextField(verbose_name="Xabar")
    link = models.URLField(blank=True, verbose_name="Havola")
    read = models.BooleanField(default=False, verbose_name="O'qilgan")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Bildirishnoma"
        verbose_name_plural = "Bildirishnomalar"
        ordering = ["-created_at"]

    def __str__(self):
        return self.message[:60]


# ---------------------------------------------------------------------------
# Signallar
# ---------------------------------------------------------------------------
@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_profile(sender, instance, created, **kwargs):
    """Yangi foydalanuvchi uchun avtomatik profil yaratadi.

    Bunday qilib createsuperuser va seed buyruqlaridan keyin ham
    `request.user.profile` doimo mavjud bo'ladi.
    """
    if created:
        Profile.objects.get_or_create(
            user=instance,
            defaults={"role": Profile.Role.CLIENT},
        )
