"""Atomik moliya operatsiyalari: escrow, komissiya, deposit/withdrawal."""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from public.models import Order

from .models import (
    CommissionRecord,
    DepositRequest,
    EscrowHold,
    LedgerEntry,
    SystemSettings,
    Wallet,
    WithdrawalRequest,
)


class FinanceError(Exception):
    """Moliya operatsiyasi amalga oshmadi."""


class InsufficientFunds(FinanceError):
    """Hamyonda mablag' yetarli emas."""


def get_wallet(user):
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


def _lock_wallet(user):
    wallet, _ = Wallet.objects.get_or_create(user=user, defaults={"balance": 0})
    return Wallet.objects.select_for_update().get(pk=wallet.pk)


def _write_ledger(wallet, entry_type, direction, amount, reference="", description=""):
    return LedgerEntry.objects.create(
        wallet=wallet,
        entry_type=entry_type,
        direction=direction,
        amount=amount,
        balance_after=wallet.balance,
        reference=reference,
        description=description,
    )


@transaction.atomic
def deposit_funds(user, amount, reference="", description=""):
    """Hamyonga pul qo'shadi (atomik)."""
    if amount <= 0:
        raise FinanceError("Miqdor musbat bo'lishi kerak.")
    wallet = _lock_wallet(user)
    wallet.balance += amount
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.DEPOSIT,
        LedgerEntry.Direction.CREDIT,
        amount,
        reference,
        description,
    )
    return wallet


@transaction.atomic
def withdraw_funds(user, amount, reference="", description=""):
    """Hamyondan pul yechadi (atomik, qatorni bloklaydi)."""
    if amount <= 0:
        raise FinanceError("Miqdor musbat bo'lishi kerak.")
    wallet = _lock_wallet(user)
    if wallet.balance < amount:
        raise InsufficientFunds("Hamyonda mablag' yetarli emas.")
    wallet.balance -= amount
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.WITHDRAWAL,
        LedgerEntry.Direction.DEBIT,
        amount,
        reference,
        description,
    )
    return wallet


@transaction.atomic
def hold_escrow(order, actor=None):
    """Mijoz balansidan escrow summasini yechib, band qiladi."""
    settings_obj = SystemSettings.load()
    if order.price < settings_obj.min_escrow:
        raise FinanceError(
            f"Minimal escrow summasi {settings_obj.min_escrow} so'm."
        )
    if order.price > settings_obj.max_escrow:
        raise FinanceError(
            f"Maksimal escrow summasi {settings_obj.max_escrow} so'm."
        )
    if order.executor_id is None:
        raise FinanceError("Ijrochi tanlanmagan.")

    wallet = _lock_wallet(order.client)
    if wallet.balance < order.price:
        raise InsufficientFunds("Escrow uchun mablag' yetarli emas.")

    wallet.balance -= order.price
    wallet.save(update_fields=["balance", "updated_at"])
    commission_amount = (
        order.price * settings_obj.commission_rate / Decimal("100")
    ).quantize(Decimal("0.01"))

    escrow = EscrowHold.objects.create(
        order=order,
        client=order.client,
        worker=order.executor,
        amount=order.price,
        commission_rate=settings_obj.commission_rate,
        commission_amount=commission_amount,
        status=EscrowHold.Status.HELD,
    )
    CommissionRecord.objects.create(
        escrow=escrow,
        rate=settings_obj.commission_rate,
        amount=commission_amount,
    )
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.ESCROW_HOLD,
        LedgerEntry.Direction.DEBIT,
        order.price,
        reference=f"escrow:{escrow.pk}",
        description=f"Escrow bandlash: {order.title}",
    )
    return escrow


@transaction.atomic
def release_escrow(order, actor=None):
    """Escrow mablag'ini komissiya ushlab qolgan holda ijrochiga o'tkazadi."""
    escrow = (
        EscrowHold.objects.select_for_update()
        .filter(order=order, status=EscrowHold.Status.HELD)
        .first()
    )
    if escrow is None:
        raise FinanceError("Band qilingan escrow topilmadi.")
    if escrow.worker_id is None:
        raise FinanceError("Ijrochi belglanmagan.")

    payout = escrow.amount - escrow.commission_amount
    wallet = _lock_wallet(escrow.worker)
    wallet.balance += payout
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.ESCROW_RELEASE,
        LedgerEntry.Direction.CREDIT,
        payout,
        reference=f"escrow:{escrow.pk}",
        description=f"Escrow yechish: {order.title}",
    )
    escrow.status = EscrowHold.Status.RELEASED
    escrow.save(update_fields=["status", "updated_at"])
    order.status = Order.Status.COMPLETED
    order.save(update_fields=["status", "updated_at"])
    return escrow


@transaction.atomic
def refund_escrow(order, actor=None):
    """Escrow mablag'ini mijozga qaytaradi."""
    escrow = (
        EscrowHold.objects.select_for_update()
        .filter(order=order, status=EscrowHold.Status.HELD)
        .first()
    )
    if escrow is None:
        raise FinanceError("Band qilingan escrow topilmadi.")
    wallet = _lock_wallet(escrow.client)
    wallet.balance += escrow.amount
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.ESCROW_REFUND,
        LedgerEntry.Direction.CREDIT,
        escrow.amount,
        reference=f"escrow:{escrow.pk}",
        description=f"Escrow qaytarish: {order.title}",
    )
    escrow.status = EscrowHold.Status.REFUNDED
    escrow.save(update_fields=["status", "updated_at"])
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    return escrow


@transaction.atomic
def split_escrow(order, worker_share_percent, actor=None):
    """Escrow'ni ijrochi va mijoz o'rtasida foiz bo'yicha bo'ladi."""
    escrow = (
        EscrowHold.objects.select_for_update()
        .filter(order=order, status=EscrowHold.Status.HELD)
        .first()
    )
    if escrow is None:
        raise FinanceError("Band qilingan escrow topilmadi.")
    share = min(max(worker_share_percent, Decimal("0")), Decimal("100"))
    worker_amount = (escrow.amount * share / Decimal("100")).quantize(Decimal("0.01"))
    client_amount = escrow.amount - worker_amount

    if worker_amount > 0 and escrow.worker_id:
        worker_wallet = _lock_wallet(escrow.worker)
        worker_wallet.balance += worker_amount
        worker_wallet.save(update_fields=["balance", "updated_at"])
        _write_ledger(
            worker_wallet,
            LedgerEntry.EntryType.ESCROW_RELEASE,
            LedgerEntry.Direction.CREDIT,
            worker_amount,
            reference=f"escrow:{escrow.pk}",
            description=f"Escrow bo'lish: {order.title}",
        )
    if client_amount > 0:
        client_wallet = _lock_wallet(escrow.client)
        client_wallet.balance += client_amount
        client_wallet.save(update_fields=["balance", "updated_at"])
        _write_ledger(
            client_wallet,
            LedgerEntry.EntryType.ESCROW_REFUND,
            LedgerEntry.Direction.CREDIT,
            client_amount,
            reference=f"escrow:{escrow.pk}",
            description=f"Escrow qaytarish: {order.title}",
        )
    escrow.status = EscrowHold.Status.SPLIT
    escrow.save(update_fields=["status", "updated_at"])
    order.status = Order.Status.COMPLETED
    order.save(update_fields=["status", "updated_at"])
    return escrow


@transaction.atomic
def approve_deposit(request_obj, actor=None):
    request_obj = (
        DepositRequest.objects.select_for_update()
        .filter(pk=request_obj.pk, status=DepositRequest.Status.PENDING)
        .first()
    )
    if request_obj is None:
        raise FinanceError("Kutilayotgan kiritish so'rovi topilmadi.")
    deposit_funds(
        request_obj.user,
        request_obj.amount,
        reference=f"deposit:{request_obj.pk}",
        description="Kiritish tasdiqlandi",
    )
    request_obj.status = DepositRequest.Status.APPROVED
    request_obj.reviewed_by = actor
    request_obj.reviewed_at = timezone.now()
    request_obj.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    return request_obj


@transaction.atomic
def reject_deposit(request_obj, actor=None, note=""):
    request_obj = (
        DepositRequest.objects.select_for_update()
        .filter(pk=request_obj.pk, status=DepositRequest.Status.PENDING)
        .first()
    )
    if request_obj is None:
        raise FinanceError("Kutilayotgan kiritish so'rovi topilmadi.")
    request_obj.status = DepositRequest.Status.REJECTED
    request_obj.reviewed_by = actor
    request_obj.reviewed_at = timezone.now()
    request_obj.note = note
    request_obj.save(update_fields=["status", "reviewed_by", "reviewed_at", "note"])
    return request_obj


@transaction.atomic
def request_withdrawal(user, amount, method="", reference=""):
    """Yechish so'rovi: mablag' darhol muzlatiladi (hamyondan yechiladi)."""
    settings_obj = SystemSettings.load()
    if not settings_obj.withdrawals_enabled:
        raise FinanceError("Pul yechish vaqtincha to'xtatilgan.")
    if amount <= 0:
        raise FinanceError("Miqdor musbat bo'lishi kerak.")
    if amount > settings_obj.withdrawal_limit:
        raise FinanceError(
            f"Yechish limiti {settings_obj.withdrawal_limit} so'mdan oshmasligi kerak."
        )
    wallet = _lock_wallet(user)
    if wallet.balance < amount:
        raise InsufficientFunds("Hamyonda mablag' yetarli emas.")
    wallet.balance -= amount
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.WITHDRAWAL,
        LedgerEntry.Direction.DEBIT,
        amount,
        reference=reference,
        description="Yechish so'rovi (kutilmoqda)",
    )
    return WithdrawalRequest.objects.create(
        user=user,
        amount=amount,
        method=method,
        reference=reference,
        status=WithdrawalRequest.Status.PENDING,
    )


@transaction.atomic
def approve_withdrawal(request_obj, actor=None):
    request_obj = (
        WithdrawalRequest.objects.select_for_update()
        .filter(pk=request_obj.pk, status=WithdrawalRequest.Status.PENDING)
        .first()
    )
    if request_obj is None:
        raise FinanceError("Kutilayotgan yechish so'rovi topilmadi.")
    request_obj.status = WithdrawalRequest.Status.APPROVED
    request_obj.reviewed_by = actor
    request_obj.reviewed_at = timezone.now()
    request_obj.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    return request_obj


@transaction.atomic
def reject_withdrawal(request_obj, actor=None, note=""):
    request_obj = (
        WithdrawalRequest.objects.select_for_update()
        .filter(pk=request_obj.pk, status=WithdrawalRequest.Status.PENDING)
        .first()
    )
    if request_obj is None:
        raise FinanceError("Kutilayotgan yechish so'rovi topilmadi.")
    # Mablag'ni qaytaramiz.
    wallet = _lock_wallet(request_obj.user)
    wallet.balance += request_obj.amount
    wallet.save(update_fields=["balance", "updated_at"])
    _write_ledger(
        wallet,
        LedgerEntry.EntryType.ADJUSTMENT,
        LedgerEntry.Direction.CREDIT,
        request_obj.amount,
        reference=f"withdrawal:{request_obj.pk}",
        description="Yechish rad etildi, mablag' qaytarildi",
    )
    request_obj.status = WithdrawalRequest.Status.REJECTED
    request_obj.reviewed_by = actor
    request_obj.reviewed_at = timezone.now()
    request_obj.note = note
    request_obj.save(update_fields=["status", "reviewed_by", "reviewed_at", "note"])
    return request_obj
