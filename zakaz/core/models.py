"""Platforma yadrosi: RBAC sozlamalari, audit, moliya, nizolar va xususiy chatlar."""
import hashlib
import json
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class SystemSettings(models.Model):
    """Platforma sozlamalari (singleton) va kill-switch."""

    singleton = models.BooleanField(default=True, unique=True, editable=False)
    site_name = models.CharField(max_length=100, default="Zakaz.uz")
    maintenance_mode = models.BooleanField(default=False)
    registration_enabled = models.BooleanField(default=True)
    orders_enabled = models.BooleanField(default=True)
    withdrawals_enabled = models.BooleanField(default=True)
    api_enabled = models.BooleanField(default=True)

    commission_rate = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("10.00"), verbose_name="Komissiya (%)"
    )
    min_escrow = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("10000"),
        verbose_name="Minimal escrow",
    )
    max_escrow = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("100000000"),
        verbose_name="Maksimal escrow",
    )
    withdrawal_limit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("50000000"),
        verbose_name="Yechish limiti",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Tizim sozlamasi"
        verbose_name_plural = "Tizim sozlamalari"

    def __str__(self):
        return self.site_name

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(singleton=True)
        return obj


class AuditLog(models.Model):
    """O'zgarmas audit izchili (hash-chain)."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        verbose_name="Kim",
    )
    action = models.CharField(max_length=100, verbose_name="Amal")
    target_type = models.CharField(max_length=100, blank=True, verbose_name="Obyekt turi")
    target_id = models.CharField(max_length=100, blank=True, verbose_name="Obyekt ID")
    ip_address = models.GenericIPAddressField(
        null=True, blank=True, verbose_name="IP"
    )
    user_agent = models.TextField(blank=True, verbose_name="User-Agent")
    metadata = models.JSONField(default=dict, blank=True, verbose_name="Metadata")
    prev_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Audit yozuvi"
        verbose_name_plural = "Audit yozuvlari"
        ordering = ["-id"]
        indexes = [models.Index(fields=["action"]), models.Index(fields=["-id"])]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} — {self.action}"

    def _payload(self, prev_hash=None):
        data = {
            "actor": self.actor_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "ip": self.ip_address,
            "metadata": self.metadata,
            "prev": prev_hash if prev_hash is not None else self.prev_hash,
            "created_at": self.created_at.isoformat(),
        }
        return json.dumps(data, sort_keys=True, default=str)

    def save(self, *args, **kwargs):
        if not self.pk:
            last = AuditLog.objects.order_by("-id").first()
            self.prev_hash = last.hash if last else ""
            self.hash = hashlib.sha256(self._payload().encode("utf-8")).hexdigest()
        super().save(*args, **kwargs)

    @classmethod
    def verify_chain(cls):
        prev = ""
        for log in cls.objects.order_by("id"):
            if log.prev_hash != prev:
                return False
            expected = hashlib.sha256(log._payload(prev_hash=prev).encode()).hexdigest()
            if log.hash != expected:
                return False
            prev = log.hash
        return True


class Wallet(models.Model):
    """Foydalanuvchi hamyoni — mavjud balans."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wallet",
        verbose_name="Foydalanuvchi",
    )
    balance = models.DecimalField(
        max_digits=14, decimal_places=2, default=0, verbose_name="Balans"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Hamyon"
        verbose_name_plural = "Hamyonlar"

    def __str__(self):
        return f"{self.user.username}: {self.balance}"


class LedgerEntry(models.Model):
    """Har bir pul harakati uchun batafsil yozuv."""

    class EntryType(models.TextChoices):
        DEPOSIT = "deposit", "Kiritish"
        WITHDRAWAL = "withdrawal", "Yechish"
        ESCROW_HOLD = "escrow_hold", "Escrow bandlash"
        ESCROW_RELEASE = "escrow_release", "Escrow yechish"
        ESCROW_REFUND = "escrow_refund", "Escrow qaytarish"
        COMMISSION = "commission", "Komissiya"
        ADJUSTMENT = "adjustment", "Tuzatish"

    class Direction(models.TextChoices):
        CREDIT = "credit", "Kirim"
        DEBIT = "debit", "Chiqim"

    wallet = models.ForeignKey(
        Wallet, on_delete=models.CASCADE, related_name="ledger_entries"
    )
    entry_type = models.CharField(max_length=30, choices=EntryType.choices)
    direction = models.CharField(max_length=10, choices=Direction.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    balance_after = models.DecimalField(max_digits=14, decimal_places=2)
    reference = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Ledger yozuvi"
        verbose_name_plural = "Ledger yozuvlari"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["-created_at"])]

    def __str__(self):
        return f"{self.wallet.user.username} — {self.get_entry_type_display()} {self.amount}"


class EscrowHold(models.Model):
    """Buyurtma uchun muzlatilgan mablag'."""

    class Status(models.TextChoices):
        HELD = "held", "Band qilingan"
        RELEASED = "released", "Yechib berilgan"
        REFUNDED = "refunded", "Qaytarilgan"
        SPLIT = "split", "Bo'lingan"
        CANCELLED = "cancelled", "Bekor qilingan"

    order = models.OneToOneField(
        "public.Order",
        on_delete=models.CASCADE,
        related_name="escrow",
        verbose_name="Zakaz",
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="client_escrows",
        verbose_name="Mijoz",
    )
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="worker_escrows",
        verbose_name="Ijrochi",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.HELD
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Escrow"
        verbose_name_plural = "Escrow yozuvlari"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Escrow #{self.pk} — {self.amount}"


class CommissionRecord(models.Model):
    """Platforma komissiyasi hisobi."""

    escrow = models.OneToOneField(
        EscrowHold,
        on_delete=models.CASCADE,
        related_name="commission_record",
        verbose_name="Escrow",
    )
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Komissiya"
        verbose_name_plural = "Komissiyalar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.amount} ({self.rate}%)"


class DepositRequest(models.Model):
    """Pul kiritish so'rovi."""

    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="deposit_requests",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=50, blank=True)
    reference = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_deposits",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Kiritish so'rovi"
        verbose_name_plural = "Kiritish so'rovlari"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} — {self.amount}"


class WithdrawalRequest(models.Model):
    """Pul yechish so'rovi."""

    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="withdrawal_requests",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=50, blank=True)
    reference = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_withdrawals",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Yechish so'rovi"
        verbose_name_plural = "Yechish so'rovlari"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} — {self.amount}"


class Bid(models.Model):
    """Ijrochi taklifi."""

    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        ACCEPTED = "accepted", "Qabul qilingan"
        REJECTED = "rejected", "Rad etilgan"
        WITHDRAWN = "withdrawn", "Bekor qilingan"

    order = models.ForeignKey(
        "public.Order",
        on_delete=models.CASCADE,
        related_name="bids",
        verbose_name="Zakaz",
    )
    worker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bids",
        verbose_name="Ijrochi",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    message = models.TextField(blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Taklif"
        verbose_name_plural = "Takliflar"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "worker"], name="unique_bid_per_worker"
            )
        ]

    def __str__(self):
        return f"{self.worker.username} → {self.order.title}: {self.amount}"


class Milestone(models.Model):
    """Zakaz bosqichi."""

    class Status(models.TextChoices):
        PENDING = "pending", "Kutilmoqda"
        SUBMITTED = "submitted", "Topshirilgan"
        APPROVED = "approved", "Tasdiqlangan"
        DISPUTED = "disputed", "Nizomda"

    order = models.ForeignKey(
        "public.Order",
        on_delete=models.CASCADE,
        related_name="milestones",
        verbose_name="Zakaz",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Bosqich"
        verbose_name_plural = "Bosqichlar"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.order.title} — {self.title}"


class Dispute(models.Model):
    """Zakaz bo'yicha nizom."""

    class Status(models.TextChoices):
        OPEN = "open", "Ochiq"
        UNDER_REVIEW = "under_review", "Ko'rib chiqilmoqda"
        RESOLVED_RELEASE = "resolved_release", "Ijrochiga berildi"
        RESOLVED_REFUND = "resolved_refund", "Mijozga qaytarildi"
        RESOLVED_SPLIT = "resolved_split", "Bo'lib berildi"

    order = models.OneToOneField(
        "public.Order",
        on_delete=models.CASCADE,
        related_name="dispute",
        verbose_name="Zakaz",
    )
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="opened_disputes",
        verbose_name="Kim ochgan",
    )
    reason = models.TextField(verbose_name="Sabab")
    status = models.CharField(
        max_length=30, choices=Status.choices, default=Status.OPEN
    )
    worker_share = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        verbose_name="Ijrochi ulushi (%)",
    )
    resolution_note = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resolved_disputes",
        verbose_name="Kim hal qilgan",
    )
    created_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Nizom"
        verbose_name_plural = "Nizomlar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Nizom #{self.pk} — {self.order.title}"


class Report(models.Model):
    """Shikoyat (profil, zakaz, xabar yoki sharh)."""

    class TargetType(models.TextChoices):
        USER = "user", "Foydalanuvchi"
        ORDER = "order", "Zakaz"
        MESSAGE = "message", "Xabar"
        REVIEW = "review", "Sharh"

    class Status(models.TextChoices):
        OPEN = "open", "Ochiq"
        REVIEWING = "reviewing", "Ko'rib chiqilmoqda"
        RESOLVED = "resolved", "Hal qilingan"
        DISMISSED = "dismissed", "Rad etilgan"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports_made",
        verbose_name="Kim shikoyat qilgan",
    )
    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveIntegerField(verbose_name="Obyekt ID")
    reason = models.TextField(verbose_name="Sabab")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="handled_reports",
    )
    resolution = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Shikoyat"
        verbose_name_plural = "Shikoyatlar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_target_type_display()} #{self.target_id}"


class SupportTicket(models.Model):
    """Qo'llab-quvvatlash ticketi."""

    class Status(models.TextChoices):
        OPEN = "open", "Ochiq"
        PENDING = "pending", "Kutilmoqda"
        RESOLVED = "resolved", "Hal qilingan"
        CLOSED = "closed", "Yopiq"

    class Priority(models.TextChoices):
        LOW = "low", "Past"
        NORMAL = "normal", "Oddiy"
        HIGH = "high", "Yuqori"
        URGENT = "urgent", "Shoshilinch"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tickets",
        verbose_name="Foydalanuvchi",
    )
    subject = models.CharField(max_length=255, verbose_name="Mavzu")
    message = models.TextField(verbose_name="Xabar")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.OPEN
    )
    priority = models.CharField(
        max_length=20, choices=Priority.choices, default=Priority.NORMAL
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_tickets",
        verbose_name="Mas'ul",
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Ticket"
        verbose_name_plural = "Ticketlar"
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.subject}"


class TicketMessage(models.Model):
    """Ticket ichidagi xabar."""

    ticket = models.ForeignKey(
        SupportTicket, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ticket_messages",
    )
    message = models.TextField()
    is_internal = models.BooleanField(default=False, verbose_name="Ichki izoh")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Ticket xabari"
        verbose_name_plural = "Ticket xabarlari"
        ordering = ["created_at"]

    def __str__(self):
        return f"#{self.ticket_id} — {self.sender.username}"


class DirectConversation(models.Model):
    """Ikkita foydalanuvchi orasidagi yopiq chat."""

    user_a = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_a",
    )
    user_b = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_b",
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Shaxsiy chat"
        verbose_name_plural = "Shaxsiy chatlar"
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user_a", "user_b"], name="unique_direct_conversation"
            )
        ]

    @classmethod
    def between(cls, user1, user2):
        first, second = sorted([user1.pk, user2.pk])
        conversation, _ = cls.objects.get_or_create(
            user_a_id=first, user_b_id=second
        )
        return conversation

    def has_participant(self, user):
        return user.pk in (self.user_a_id, self.user_b_id)

    def other_user(self, user):
        return self.user_b if user.pk == self.user_a_id else self.user_a

    def __str__(self):
        return f"{self.user_a.username} ↔ {self.user_b.username}"


class DirectMessage(models.Model):
    """Shaxsiy chat xabari."""

    conversation = models.ForeignKey(
        DirectConversation, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="direct_messages",
    )
    text = models.TextField()
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Shaxsiy xabar"
        verbose_name_plural = "Shaxsiy xabarlar"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username}: {self.text[:40]}"
