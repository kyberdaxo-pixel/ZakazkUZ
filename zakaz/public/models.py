from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.db.models.signals import post_save
from django.dispatch import receiver


class Profile(models.Model):
    """Foydalanuvchi profili — RBAC roli, avatar, bio, KYC va reyting."""

    class Role(models.TextChoices):
        CLIENT = "client", "Mijoz"
        WORKER = "worker", "Ijrochi"
        MODERATOR = "moderator", "Moderator"
        FINANCE_ADMIN = "finance_admin", "Moliya admini"
        SUPPORT_AGENT = "support_agent", "Qo'llab-quvvatlash agenti"
        ADMIN = "admin", "Admin"
        SUPERADMIN = "superadmin", "Superadmin"

    class KYCStatus(models.TextChoices):
        NONE = "none", "Tekshirilmagan"
        PENDING = "pending", "Ko'rib chiqilmoqda"
        VERIFIED = "verified", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    STAFF_ROLES = {
        Role.MODERATOR,
        Role.FINANCE_ADMIN,
        Role.SUPPORT_AGENT,
        Role.ADMIN,
        Role.SUPERADMIN,
    }
    ADMIN_ROLES = {Role.ADMIN, Role.SUPERADMIN}
    FINANCE_ROLES = {Role.FINANCE_ADMIN, Role.SUPERADMIN}
    SUPPORT_ROLES = {Role.SUPPORT_AGENT, Role.ADMIN, Role.SUPERADMIN}
    MODERATOR_ROLES = {Role.MODERATOR, Role.ADMIN, Role.SUPERADMIN}

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Foydalanuvchi",
    )
    role = models.CharField(
        max_length=20,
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
    is_verified = models.BooleanField(default=False, verbose_name="Verifikatsiya")
    kyc_status = models.CharField(
        max_length=20,
        choices=KYCStatus.choices,
        default=KYCStatus.NONE,
        verbose_name="KYC holati",
    )
    is_suspended = models.BooleanField(
        default=False, verbose_name="Bloklangan"
    )
    token_version = models.PositiveIntegerField(
        default=0, verbose_name="Token versiyasi"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Profil"
        verbose_name_plural = "Profillar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    def save(self, *args, **kwargs):
        """Rol yoki bloklash o'zgarganda token versiyasini oshiradi."""
        if self.pk:
            old = (
                Profile.objects.filter(pk=self.pk)
                .values("role", "is_suspended")
                .first()
            )
            if old and (
                old["role"] != self.role
                or old["is_suspended"] != self.is_suspended
            ):
                self.token_version += 1
        super().save(*args, **kwargs)

    @property
    def is_client(self):
        return self.role == self.Role.CLIENT

    @property
    def is_worker(self):
        return self.role == self.Role.WORKER

    @property
    def is_executor(self):
        """Eski shablonlar uchun alias."""
        return self.is_worker

    @property
    def _is_root(self):
        """Django superuser har doim to'liq huquqqa ega."""
        user = getattr(self, "user", None)
        return bool(user and user.is_superuser)

    @property
    def is_staff(self):
        return self.role in self.STAFF_ROLES or self._is_root

    @property
    def is_moderator(self):
        return self.role == self.Role.MODERATOR

    @property
    def is_finance(self):
        return self.role in self.FINANCE_ROLES

    @property
    def is_support(self):
        return self.role in self.SUPPORT_ROLES

    @property
    def is_admin(self):
        return self.role in self.ADMIN_ROLES

    @property
    def is_superadmin(self):
        return self.role == self.Role.SUPERADMIN or self._is_root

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
        DELIVERED = "delivered", "Topshirilgan"
        COMPLETED = "completed", "Bajarildi"
        CANCELLED = "cancelled", "Bekor qilingan"
        DISPUTED = "disputed", "Nizomda"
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
            self.Status.DELIVERED: "info",
            self.Status.COMPLETED: "success",
            self.Status.CANCELLED: "secondary",
            self.Status.DISPUTED: "danger",
            self.Status.REJECTED: "secondary",
        }.get(self.status, "secondary")

    @property
    def is_delivered(self):
        return self.status == self.Status.DELIVERED

    @property
    def is_disputed(self):
        return self.status == self.Status.DISPUTED

    @property
    def is_cancelled(self):
        return self.status == self.Status.CANCELLED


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
