"""Foydalanuvchi va staff uchun platforma yadrosi view'lari."""
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from public.models import Order, Profile
from public.views import notify

from . import finance
from .finance import FinanceError
from .models import (
    AuditLog,
    Bid,
    DepositRequest,
    DirectConversation,
    DirectMessage,
    Dispute,
    EscrowHold,
    LedgerEntry,
    Milestone,
    Report,
    SupportTicket,
    SystemSettings,
    TicketMessage,
    WithdrawalRequest,
)
from .rbac import (
    admin_required,
    audit,
    can_assign_role,
    finance_required,
    get_profile,
    moderator_required,
    staff_required,
    superadmin_required,
    support_required,
)

User = get_user_model()


# ==========================================================================
# Hamyon va moliya (foydalanuvchi)
# ==========================================================================
@login_required
def wallet(request):
    wallet_obj = finance.get_wallet(request.user)
    context = {
        "wallet": wallet_obj,
        "ledger": wallet_obj.ledger_entries.all()[:60],
        "deposits": DepositRequest.objects.filter(user=request.user).order_by(
            "-created_at"
        )[:15],
        "withdrawals": WithdrawalRequest.objects.filter(
            user=request.user
        ).order_by("-created_at")[:15],
        "config": SystemSettings.load(),
    }
    return render(request, "core/wallet.html", context)


@require_POST
@login_required
def deposit_create(request):
    raw = request.POST.get("amount", "").replace(" ", "")
    try:
        amount = Decimal(raw)
        if amount <= 0:
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        messages.error(request, "Kiritish summasini to'g'ri kiriting.")
    else:
        DepositRequest.objects.create(
            user=request.user,
            amount=amount,
            method=request.POST.get("method", "").strip(),
            reference=request.POST.get("reference", "").strip(),
        )
        messages.success(
            request, "Kiritish so'rovi yuborildi. Moliya bo'limi tasdiqlaydi."
        )
    return redirect("core:wallet")


@require_POST
@login_required
def withdraw_create(request):
    raw = request.POST.get("amount", "").replace(" ", "")
    try:
        amount = Decimal(raw)
        finance.request_withdrawal(
            request.user,
            amount,
            method=request.POST.get("method", "").strip(),
            reference=request.POST.get("reference", "").strip(),
        )
        messages.success(
            request,
            "Yechish so'rovi yuborildi. Mablag' muzlatildi va moliya tomonidan ko'rib chiqiladi.",
        )
    except FinanceError as exc:
        messages.error(request, str(exc))
    except (InvalidOperation, ValueError):
        messages.error(request, "Yechish summasini to'g'ri kiriting.")
    return redirect("core:wallet")


# ==========================================================================
# Xususiy chatlar (faqat ikki foydalanuvchi)
# ==========================================================================
@login_required
def chat_list(request):
    conversations = (
        DirectConversation.objects.filter(
            Q(user_a=request.user) | Q(user_b=request.user)
        )
        .select_related("user_a", "user_b")
        .order_by("-updated_at")
    )
    chats = []
    for conversation in conversations:
        other = conversation.other_user(request.user)
        last = conversation.messages.order_by("-created_at").first()
        unread = (
            conversation.messages.filter(read=False)
            .exclude(sender=request.user)
            .count()
        )
        chats.append(
            {
                "conversation": conversation,
                "other": other,
                "last": last,
                "unread": unread,
            }
        )
    return render(request, "core/chat_list.html", {"chats": chats})


@login_required
def chat_detail(request, username):
    other = get_object_or_404(User, username=username)
    if other == request.user:
        raise PermissionDenied
    conversation = DirectConversation.between(request.user, other)
    if not conversation.has_participant(request.user):
        raise PermissionDenied

    if request.method == "POST":
        text = request.POST.get("text", "").strip()
        if text:
            DirectMessage.objects.create(
                conversation=conversation, sender=request.user, text=text
            )
            conversation.save(update_fields=["updated_at"])
            notify(
                other,
                f"{request.user.username} sizga xabar yozdi",
                f"/chat/{request.user.username}/",
            )
        return redirect("core:chat_detail", username=other.username)

    chat_messages = conversation.messages.select_related("sender").order_by(
        "created_at"
    )
    conversation.messages.filter(read=False).exclude(sender=request.user).update(
        read=True
    )
    return render(
        request,
        "core/chat_detail.html",
        {
            "other": other,
            "conversation": conversation,
            "chat_messages": chat_messages,
        },
    )


# ==========================================================================
# Ticketlar
# ==========================================================================
@login_required
def ticket_list(request):
    tickets = SupportTicket.objects.filter(user=request.user).order_by(
        "-created_at"
    )
    return render(request, "core/ticket_list.html", {"tickets": tickets})


@login_required
def ticket_create(request):
    if request.method == "POST":
        subject = request.POST.get("subject", "").strip()
        message = request.POST.get("message", "").strip()
        priority = request.POST.get("priority", SupportTicket.Priority.NORMAL)
        if priority not in SupportTicket.Priority.values:
            priority = SupportTicket.Priority.NORMAL
        if len(subject) < 5 or len(message) < 10:
            messages.error(request, "Mavzu va xabarni to'liqroq yozing.")
        else:
            ticket = SupportTicket.objects.create(
                user=request.user,
                subject=subject,
                message=message,
                priority=priority,
            )
            TicketMessage.objects.create(
                ticket=ticket, sender=request.user, message=message
            )
            messages.success(request, "Ticket ochildi. Jamoa tez orada javob beradi.")
            return redirect("core:ticket_detail", pk=ticket.pk)
    return render(request, "core/ticket_create.html")


@login_required
def ticket_detail(request, pk):
    ticket = get_object_or_404(SupportTicket, pk=pk)
    profile = get_profile(request.user)
    is_support = bool(profile and profile.is_support)
    if ticket.user != request.user and not is_support:
        raise PermissionDenied

    if request.method == "POST":
        message = request.POST.get("message", "").strip()
        if message:
            TicketMessage.objects.create(
                ticket=ticket,
                sender=request.user,
                message=message,
                is_internal=is_support and request.POST.get("internal") == "on",
            )
        if is_support:
            status = request.POST.get("status", ticket.status)
            if status in SupportTicket.Status.values:
                ticket.status = status
            priority = request.POST.get("priority", ticket.priority)
            if priority in SupportTicket.Priority.values:
                ticket.priority = priority
            ticket.assigned_to = request.user
            ticket.save()
            audit(
                request.user,
                "ticket_update",
                target=ticket,
                metadata={"status": ticket.status, "priority": ticket.priority},
                request=request,
            )
        else:
            ticket.status = SupportTicket.Status.PENDING
            ticket.save(update_fields=["status", "updated_at"])
        messages.success(request, "Xabar yuborildi.")
        return redirect("core:ticket_detail", pk=ticket.pk)

    return render(
        request,
        "core/ticket_detail.html",
        {
            "ticket": ticket,
            "ticket_messages": ticket.messages.select_related("sender").all(),
            "is_support": is_support,
        },
    )


# ==========================================================================
# Shikoyatlar
# ==========================================================================
@require_POST
@login_required
def report_create(request):
    target_type = request.POST.get("target_type", "")
    target_id = request.POST.get("target_id", "")
    reason = request.POST.get("reason", "").strip()
    if target_type not in Report.TargetType.values or not target_id:
        messages.error(request, "Shikoyat qilinadigan obyekt topilmadi.")
    elif len(reason) < 5:
        messages.error(request, "Shikoyat sababini to'liqroq yozing.")
    else:
        Report.objects.create(
            reporter=request.user,
            target_type=target_type,
            target_id=int(target_id),
            reason=reason,
        )
        messages.success(request, "Shikoyatingiz qabul qilindi.")
    return redirect(request.POST.get("next") or "public:landing")


# ==========================================================================
# Takliflar va zakaz hayoti
# ==========================================================================
@require_POST
@login_required
def bid_create(request, order_pk):
    profile = get_profile(request.user)
    order = get_object_or_404(Order, pk=order_pk)
    if not profile or not profile.is_worker:
        messages.error(request, "Taklif berish faqat ijrochilarga mavjud.")
    elif order.status != Order.Status.OPEN:
        messages.error(request, "Bu zakaz ochiq emas.")
    elif order.client_id == request.user.id:
        messages.error(request, "O'zingizning zakazingizga taklif bera olmaysiz.")
    elif Bid.objects.filter(order=order, worker=request.user).exists():
        messages.warning(request, "Siz bu zakazga allaqachon taklif bergansiz.")
    else:
        try:
            amount = Decimal(request.POST.get("amount", "").replace(" ", ""))
            if amount <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            messages.error(request, "Taklif narxini to'g'ri kiriting.")
        else:
            Bid.objects.create(
                order=order,
                worker=request.user,
                amount=amount,
                message=request.POST.get("message", "").strip(),
            )
            notify(
                order.client,
                f'Zakazingiz "{order.title}" uchun yangi taklif: {request.user.username}',
                f"/order/{order.pk}/",
            )
            messages.success(request, "Taklifingiz yuborildi.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def bid_accept(request, pk):
    bid = get_object_or_404(
        Bid.objects.select_related("order", "worker"), pk=pk
    )
    order = bid.order
    if request.user != order.client:
        raise PermissionDenied
    if bid.status != Bid.Status.PENDING or order.status != Order.Status.OPEN:
        messages.error(request, "Bu taklifni qabul qilib bo'lmaydi.")
        return redirect("public:order_detail", pk=order.pk)

    try:
        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(pk=order.pk)
            if locked_order.status != Order.Status.OPEN:
                raise FinanceError("Zakaz holati o'zgargan.")
            bid.status = Bid.Status.ACCEPTED
            bid.save(update_fields=["status"])
            Bid.objects.filter(order=locked_order).exclude(pk=bid.pk).update(
                status=Bid.Status.REJECTED
            )
            locked_order.executor = bid.worker
            locked_order.price = bid.amount
            locked_order.status = Order.Status.IN_PROGRESS
            locked_order.save(
                update_fields=["executor", "price", "status", "updated_at"]
            )
            finance.hold_escrow(locked_order, request.user)
    except FinanceError as exc:
        messages.error(request, str(exc))
        return redirect("public:order_detail", pk=order.pk)

    notify(
        bid.worker,
        f'Taklifingiz qabul qilindi: "{order.title}". Escrow band qilindi.',
        f"/private/order/{order.pk}/",
    )
    audit(
        request.user,
        "bid_accept",
        target=order,
        metadata={"bid": bid.pk, "worker": bid.worker.username, "amount": str(bid.amount)},
        request=request,
    )
    messages.success(request, "Taklif qabul qilindi va escrow band qilindi.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def deliver_order(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.user != order.executor:
        raise PermissionDenied
    if order.status != Order.Status.IN_PROGRESS:
        messages.error(request, "Faqat jarayondagi zakazni topshirish mumkin.")
    else:
        order.status = Order.Status.DELIVERED
        order.save(update_fields=["status", "updated_at"])
        notify(
            order.client,
            f'Zakaz "{order.title}" ijrochi tomonidan topshirildi.',
            f"/private/order/{order.pk}/",
        )
        audit(request.user, "deliver_order", target=order, request=request)
        messages.success(request, "Ish topshirildi. Mijoz tasdiqlashini kuting.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def approve_delivery(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.user != order.client:
        raise PermissionDenied
    if order.status != Order.Status.DELIVERED:
        messages.error(request, "Faqat topshirilgan zakazni tasdiqlash mumkin.")
    elif not hasattr(order, "escrow"):
        # Escrow'siz zakazlar (eski yoki bepul zakazlar) — oddiy yakunlash.
        order.status = Order.Status.COMPLETED
        order.save(update_fields=["status", "updated_at"])
        notify(
            order.executor,
            f'Zakaz "{order.title}" mijoz tomonidan tasdiqlandi.',
            f"/private/order/{order.pk}/",
        )
        audit(request.user, "approve_delivery", target=order, request=request)
        messages.success(request, "Zakaz yakunlandi.")
    else:
        try:
            finance.release_escrow(order, request.user)
        except FinanceError as exc:
            messages.error(request, str(exc))
        else:
            notify(
                order.executor,
                f'Zakaz "{order.title}" yakunlandi. Pullar hisobingizga o\'tkazildi.',
                f"/private/order/{order.pk}/",
            )
            audit(request.user, "approve_delivery", target=order, request=request)
            messages.success(request, "Zakaz yakunlandi va escrow yechib berildi.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def dispute_open(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.user not in (order.client, order.executor):
        raise PermissionDenied
    if order.status not in {Order.Status.IN_PROGRESS, Order.Status.DELIVERED}:
        messages.error(request, "Bu zakazda nizom ochib bo'lmaydi.")
    elif Dispute.objects.filter(order=order).exists():
        messages.warning(request, "Bu zakaz bo'yicha nizom allaqachon ochiq.")
    else:
        reason = request.POST.get("reason", "").strip()
        if len(reason) < 10:
            messages.error(request, "Nizom sababini batafsil yozing.")
        else:
            dispute = Dispute.objects.create(
                order=order, opened_by=request.user, reason=reason
            )
            order.status = Order.Status.DISPUTED
            order.save(update_fields=["status", "updated_at"])
            for admin in User.objects.filter(
                profile__role__in=Profile.ADMIN_ROLES
            ):
                notify(
                    admin,
                    f'Yangi nizom: "{order.title}" (#{dispute.pk})',
                    "/staff/disputes/",
                )
            audit(
                request.user,
                "dispute_open",
                target=order,
                metadata={"dispute": dispute.pk},
                request=request,
            )
            messages.success(request, "Nizom ochildi. Adminlar ko'rib chiqadi.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def milestone_create(request, order_pk):
    order = get_object_or_404(Order, pk=order_pk)
    if request.user != order.client:
        raise PermissionDenied
    title = request.POST.get("title", "").strip()
    if len(title) < 3:
        messages.error(request, "Bosqich nomini kiriting.")
    else:
        try:
            amount = Decimal(request.POST.get("amount", "0").replace(" ", ""))
            if amount < 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            messages.error(request, "Bosqich summasini to'g'ri kiriting.")
        else:
            Milestone.objects.create(
                order=order,
                title=title,
                description=request.POST.get("description", "").strip(),
                amount=amount,
                due_date=request.POST.get("due_date") or None,
            )
            messages.success(request, "Yangi bosqich qo'shildi.")
    return redirect("public:order_detail", pk=order.pk)


@require_POST
@login_required
def milestone_submit(request, pk):
    milestone = get_object_or_404(Milestone.objects.select_related("order"), pk=pk)
    if request.user != milestone.order.executor:
        raise PermissionDenied
    if milestone.status == Milestone.Status.PENDING:
        milestone.status = Milestone.Status.SUBMITTED
        milestone.save(update_fields=["status"])
        notify(
            milestone.order.client,
            f'Bosqich topshirildi: "{milestone.title}"',
            f"/private/order/{milestone.order.pk}/",
        )
        messages.success(request, "Bosqich topshirildi.")
    return redirect("public:order_detail", pk=milestone.order.pk)


@require_POST
@login_required
def milestone_approve(request, pk):
    milestone = get_object_or_404(Milestone.objects.select_related("order"), pk=pk)
    if request.user != milestone.order.client:
        raise PermissionDenied
    if milestone.status == Milestone.Status.SUBMITTED:
        milestone.status = Milestone.Status.APPROVED
        milestone.save(update_fields=["status"])
        messages.success(request, "Bosqich tasdiqlandi.")
    return redirect("public:order_detail", pk=milestone.order.pk)


# ==========================================================================
# Staff panel
# ==========================================================================
@staff_required
def staff_dashboard(request):
    profile = get_profile(request.user)
    context = {
        "profile": profile,
        "counts": {
            "reports": Report.objects.filter(
                status__in=[Report.Status.OPEN, Report.Status.REVIEWING]
            ).count(),
            "disputes": Dispute.objects.filter(
                status__in=[Dispute.Status.OPEN, Dispute.Status.UNDER_REVIEW]
            ).count(),
            "deposits": DepositRequest.objects.filter(
                status=DepositRequest.Status.PENDING
            ).count(),
            "withdrawals": WithdrawalRequest.objects.filter(
                status=WithdrawalRequest.Status.PENDING
            ).count(),
            "tickets": SupportTicket.objects.filter(
                status__in=[SupportTicket.Status.OPEN, SupportTicket.Status.PENDING]
            ).count(),
            "users": User.objects.count(),
            "escrows": EscrowHold.objects.filter(status=EscrowHold.Status.HELD).count(),
        },
    }
    return render(request, "core/staff/dashboard.html", context)


@admin_required
def staff_users(request):
    users = User.objects.select_related("profile").order_by("username")
    if request.method == "POST":
        try:
            target_pk = int(request.POST.get("user_id") or 0)
        except (TypeError, ValueError):
            target_pk = 0
        target = get_object_or_404(
            User.objects.select_related("profile"), pk=target_pk
        )
        role = request.POST.get("role", "")
        if role not in Profile.Role.values:
            messages.error(request, "Noto'g'ri rol.")
        elif not can_assign_role(request.user, role, target):
            messages.error(request, "Bu rolni tayinlashga ruxsatingiz yo'q.")
        else:
            profile = target.profile
            profile.role = role
            profile.is_verified = request.POST.get("is_verified") == "on"
            profile.is_suspended = request.POST.get("is_suspended") == "on"
            profile.save()
            audit(
                request.user,
                "user_role_update",
                target=target,
                metadata={
                    "role": role,
                    "is_verified": profile.is_verified,
                    "is_suspended": profile.is_suspended,
                },
                request=request,
            )
            messages.success(
                request,
                f"{target.username} profili yangilandi. Eski tokenlar bekor qilindi.",
            )
    return render(
        request,
        "core/staff/users.html",
        {"users": users, "roles": Profile.Role.choices},
    )


@moderator_required
def staff_reports(request):
    reports = Report.objects.select_related("reporter", "handled_by").all()
    if request.method == "POST":
        try:
            report_pk = int(request.POST.get("report_id") or 0)
        except (TypeError, ValueError):
            report_pk = 0
        report = get_object_or_404(Report, pk=report_pk)
        action = request.POST.get("action")
        if action in {"reviewing", "resolved", "dismissed"}:
            report.status = action
            report.handled_by = request.user
            report.resolution = request.POST.get("resolution", "").strip()
            report.save(update_fields=["status", "handled_by", "resolution"])
            audit(
                request.user,
                f"report_{action}",
                target=report,
                metadata={"resolution": report.resolution},
                request=request,
            )
            messages.success(request, "Shikoyat holati yangilandi.")
        elif action == "suspend" and report.target_type == Report.TargetType.USER:
            target = User.objects.select_related("profile").filter(
                pk=report.target_id
            ).first()
            if target and target.profile:
                target.profile.is_suspended = True
                target.profile.save()
                audit(
                    request.user,
                    "user_suspend",
                    target=target,
                    metadata={"report": report.pk},
                    request=request,
                )
                messages.success(request, f"{target.username} bloklandi.")
    return render(request, "core/staff/reports.html", {"reports": reports})


@admin_required
def staff_disputes(request):
    disputes = Dispute.objects.select_related(
        "order", "order__client", "order__executor", "opened_by", "resolved_by"
    ).all()
    if request.method == "POST":
        try:
            dispute_pk = int(request.POST.get("dispute_id") or 0)
        except (TypeError, ValueError):
            dispute_pk = 0
        dispute = get_object_or_404(Dispute, pk=dispute_pk)
        resolution = request.POST.get("resolution", "")
        try:
            if resolution == "release":
                finance.release_escrow(dispute.order, request.user)
                dispute.status = Dispute.Status.RESOLVED_RELEASE
            elif resolution == "refund":
                finance.refund_escrow(dispute.order, request.user)
                dispute.status = Dispute.Status.RESOLVED_REFUND
            elif resolution == "split":
                share = Decimal(request.POST.get("worker_share", "50"))
                finance.split_escrow(dispute.order, share, request.user)
                dispute.worker_share = share
                dispute.status = Dispute.Status.RESOLVED_SPLIT
            else:
                messages.error(request, "Noto'g'ri qaror turi.")
                return redirect("core:staff_disputes")
            dispute.resolution_note = request.POST.get("note", "").strip()
            dispute.resolved_by = request.user
            dispute.resolved_at = timezone.now()
            dispute.save()
            audit(
                request.user,
                "dispute_resolve",
                target=dispute,
                metadata={"resolution": resolution},
                request=request,
            )
            messages.success(request, "Nizom hal qilindi va moliya operatsiyasi bajarildi.")
        except FinanceError as exc:
            messages.error(request, str(exc))
        except (InvalidOperation, ValueError):
            messages.error(request, "Ijrochi ulushini to'g'ri kiriting.")
    return render(request, "core/staff/disputes.html", {"disputes": disputes})


@finance_required
def staff_finance(request):
    deposits = DepositRequest.objects.filter(
        status=DepositRequest.Status.PENDING
    ).select_related("user")
    withdrawals = WithdrawalRequest.objects.filter(
        status=WithdrawalRequest.Status.PENDING
    ).select_related("user")
    escrows = EscrowHold.objects.filter(status=EscrowHold.Status.HELD).select_related(
        "order", "client", "worker"
    )
    ledger = LedgerEntry.objects.select_related("wallet__user").order_by(
        "-created_at"
    )[:80]

    if request.method == "POST":
        kind = request.POST.get("kind")
        action = request.POST.get("action")
        obj_id = request.POST.get("object_id")
        note = request.POST.get("note", "").strip()
        try:
            if kind == "deposit":
                obj = get_object_or_404(DepositRequest, pk=obj_id)
                if action == "approve":
                    finance.approve_deposit(obj, request.user)
                elif action == "reject":
                    finance.reject_deposit(obj, request.user, note=note)
                audit(
                    request.user,
                    f"deposit_{action}",
                    target=obj,
                    metadata={"amount": str(obj.amount)},
                    request=request,
                )
            elif kind == "withdrawal":
                obj = get_object_or_404(WithdrawalRequest, pk=obj_id)
                if action == "approve":
                    finance.approve_withdrawal(obj, request.user)
                elif action == "reject":
                    finance.reject_withdrawal(obj, request.user, note=note)
                audit(
                    request.user,
                    f"withdrawal_{action}",
                    target=obj,
                    metadata={"amount": str(obj.amount)},
                    request=request,
                )
            messages.success(request, "Operatsiya bajarildi.")
        except FinanceError as exc:
            messages.error(request, str(exc))
    return render(
        request,
        "core/staff/finance.html",
        {
            "deposits": deposits,
            "withdrawals": withdrawals,
            "escrows": escrows,
            "ledger": ledger,
            "config": SystemSettings.load(),
        },
    )


@support_required
def staff_tickets(request):
    tickets = SupportTicket.objects.select_related("user", "assigned_to").all()
    if request.method == "POST":
        ticket = get_object_or_404(SupportTicket, pk=request.POST.get("ticket_id"))
        status = request.POST.get("status", ticket.status)
        priority = request.POST.get("priority", ticket.priority)
        if status in SupportTicket.Status.values:
            ticket.status = status
        if priority in SupportTicket.Priority.values:
            ticket.priority = priority
        ticket.assigned_to = request.user
        ticket.save()
        audit(
            request.user,
            "ticket_update",
            target=ticket,
            metadata={"status": ticket.status, "priority": ticket.priority},
            request=request,
        )
        messages.success(request, "Ticket yangilandi.")
    return render(request, "core/staff/tickets.html", {"tickets": tickets})


@superadmin_required
def staff_settings(request):
    config = SystemSettings.load()
    if request.method == "POST":
        try:
            commission = Decimal(request.POST.get("commission_rate", "10"))
            min_escrow = Decimal(request.POST.get("min_escrow", "10000"))
            max_escrow = Decimal(request.POST.get("max_escrow", "100000000"))
            withdrawal_limit = Decimal(
                request.POST.get("withdrawal_limit", "50000000")
            )
        except (InvalidOperation, ValueError):
            messages.error(request, "Raqamli maydonlarni to'g'ri kiriting.")
        else:
            config.site_name = request.POST.get("site_name", config.site_name).strip()
            config.maintenance_mode = request.POST.get("maintenance_mode") == "on"
            config.registration_enabled = (
                request.POST.get("registration_enabled") == "on"
            )
            config.orders_enabled = request.POST.get("orders_enabled") == "on"
            config.withdrawals_enabled = (
                request.POST.get("withdrawals_enabled") == "on"
            )
            config.api_enabled = request.POST.get("api_enabled") == "on"
            config.commission_rate = commission
            config.min_escrow = min_escrow
            config.max_escrow = max_escrow
            config.withdrawal_limit = withdrawal_limit
            config.save()
            audit(
                request.user,
                "system_settings_update",
                target=config,
                metadata={
                    "commission_rate": str(commission),
                    "maintenance_mode": config.maintenance_mode,
                },
                request=request,
            )
            messages.success(request, "Tizim sozlamalari saqlandi.")
    return render(request, "core/staff/settings.html", {"config": config})


@superadmin_required
def staff_audit(request):
    logs = AuditLog.objects.select_related("actor").order_by("-id")[:300]
    chain_valid = AuditLog.verify_chain()
    return render(
        request,
        "core/staff/audit.html",
        {"logs": logs, "chain_valid": chain_valid},
    )
