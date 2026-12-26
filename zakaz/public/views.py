import re
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


from .models import Message, Notification, Order, Profile, Review

USERNAME_RE = re.compile(r"^[\w.@+-]{3,150}$")

# Ochiq ro'yxatdan o'tishda faqat shu rollar tanlanishi mumkin.
PUBLIC_ROLES = {Profile.Role.CLIENT, Profile.Role.WORKER}


def notify(user, message, link=""):
    """Foydalanuvchiga bildirishnoma yaratadi."""
    if user is None:
        return
    Notification.objects.create(user=user, message=message, link=link)


def landing(request):
    """Bosh sahifa — statistika, ijrochilar va ochiq zakazlar."""
    stats = {
        "total_orders": Order.objects.count(),
        "total_executors": Profile.objects.filter(
            role=Profile.Role.WORKER
        ).count(),
        "completed_orders": Order.objects.filter(
            status=Order.Status.COMPLETED
        ).count(),
    }

    top_executors = (
        Profile.objects.filter(role=Profile.Role.WORKER)
        .annotate(
            completed=Count(
                "user__executor_orders",
                filter=Q(user__executor_orders__status=Order.Status.COMPLETED),
                distinct=True,
            ),
            avg_rating=Avg(
                "user__executor_orders__review__rating", distinct=True
            ),
        )
        .order_by("-rating", "-completed")[:4]
    )

    latest_orders = (
        Order.objects.filter(status=Order.Status.OPEN)
        .select_related("client")
        .order_by("-created_at")[:6]
    )

    context = {
        "stats": stats,
        "top_executors": top_executors,
        "latest_orders": latest_orders,
    }
    return render(request, "landing.html", context)


def register(request):
    """Yangi foydalanuvchi ro'yxatdan o'tkazadi."""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        password2 = request.POST.get("password2", "")
        role = request.POST.get("role", "")

        if not USERNAME_RE.match(username):
            messages.error(
                request,
                "Username 3–150 belgidan iborat bo'lib, faqat harf, raqam va . @ + - _ "
                "belgilarini olishi mumkin.",
            )
        elif User.objects.filter(username__iexact=username).exists():
            messages.error(request, "Bu username band. Boshqa nom tanlang.")
        elif len(password) < 8:
            messages.error(request, "Parol kamida 8 ta belgidan iborat bo'lishi kerak.")
        elif password != password2:
            messages.error(request, "Parollar mos kelmadi.")
        elif role not in PUBLIC_ROLES:
            # Xavfsizlik: ochiq ro'yxatdan o'tishdan faqat mijoz yoki ijrochi
            # bo'lish mumkin. Staff rollari faqat administrator tomonidan beriladi.
            messages.error(request, "Iltimos, rolni tanlang.")
        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
            )
            # Signal allaqachon profil yaratgan bo'lishi mumkin — rolni yangilaymiz.
            Profile.objects.update_or_create(
                user=user, defaults={"role": role}
            )
            login(request, user)
            messages.success(
                request,
                f"Xush kelibsiz, {user.username}! Hisobingiz tayyor.",
            )
            return redirect("private:dashboard")

        return render(
            request,
            "register.html",
            {
                "form_data": {
                    "username": username,
                    "email": email,
                    "role": role,
                }
            },
        )

    return render(request, "register.html")


def user_login(request):
    """Foydalanuvchini tizimga kiritadi."""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)

        if user is not None:
            if not user.is_active:
                messages.error(request, "Hisobingiz faol emas.")
            else:
                login(request, user)
                next_url = request.POST.get("next") or request.GET.get("next")
                if next_url and url_has_allowed_host_and_scheme(
                    next_url, allowed_hosts={request.get_host()}
                ):
                    return redirect(next_url)
                messages.success(request, f"Xush kelibsiz, {user.username}!")
                return redirect("private:dashboard")
        else:
            messages.error(request, "Username yoki parol noto'g'ri.")

    return render(
        request,
        "login.html",
        {"next": request.GET.get("next", "")},
    )


@require_POST
def user_logout(request):
    """Tizimdan chiqaradi."""
    logout(request)
    messages.success(request, "Hisobingizdan chiqdingiz.")
    return redirect("public:landing")


def public_profile(request, username):
    """Ijrochi yoki mijozning ochiq profili."""
    profile = get_object_or_404(
        Profile.objects.select_related("user"), user__username=username
    )
    user = profile.user

    completed_orders = Order.objects.filter(
        executor=user, status=Order.Status.COMPLETED
    ).count()
    reviews = (
        Review.objects.filter(order__executor=user)
        .select_related("order", "reviewer")
        .order_by("-created_at")
    )
    average_rating = reviews.aggregate(value=Avg("rating"))["value"] or 0

    can_create_order = (
        request.user.is_authenticated
        and request.user.profile.is_client
        and request.user != user
        and profile.is_executor
    )

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect("public:login")
        if not request.user.profile.is_client:
            messages.error(request, "Faqat zakaz beruvchilar buyurtma bera oladi.")
        elif request.user == user:
            messages.error(request, "O'zingizga buyurtma bera olmaysiz.")
        else:
            title = request.POST.get("title", "").strip()
            description = request.POST.get("description", "").strip()
            raw_price = request.POST.get("price", "").replace(" ", "")
            try:
                price = Decimal(raw_price)
                if price <= 0:
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                messages.error(request, "Narxni to'g'ri kiriting.")
            else:
                if not title or not description:
                    messages.error(request, "Sarlavha va tavsifni to'ldiring.")
                else:
                    order = Order.objects.create(
                        title=title,
                        description=description,
                        price=price,
                        client=request.user,
                        executor=user,
                        status=Order.Status.IN_PROGRESS,
                    )
                    notify(
                        user,
                        f"Sizga yangi buyurtma keldi: “{order.title}”",
                        f"/private/order/{order.pk}/",
                    )
                    messages.success(
                        request,
                        "Buyurtma yuborildi. Ijrochi siz bilan bog'lanadi.",
                    )
                    return redirect("private:order_detail", pk=order.pk)

    context = {
        "profile": profile,
        "completed_orders": completed_orders,
        "reviews": reviews,
        "average_rating": round(average_rating, 1),
        "can_create_order": can_create_order,
    }
    return render(request, "public_profile.html", context)


def order_detail(request, pk):
    """Zakaz tafsilotlari, ichki chat va baholash."""
    order = get_object_or_404(
        Order.objects.select_related("client", "executor"), pk=pk
    )

    is_authenticated = request.user.is_authenticated
    is_participant = is_authenticated and request.user in (
        order.client,
        order.executor,
    )
    is_staff = is_authenticated and (
        request.user.is_superuser or request.user.is_staff
    )
    can_chat = is_participant or is_staff

    review = Review.objects.filter(order=order).select_related("reviewer").first()
    chat_messages = (
        Message.objects.filter(order=order).select_related("sender").order_by(
            "created_at"
        )
        if can_chat
        else []
    )

    if request.method == "POST" and is_authenticated:
        action = request.POST.get("action", "message")

        if action == "message" and can_chat:
            text = request.POST.get("text", "").strip()
            if text:
                Message.objects.create(
                    order=order, sender=request.user, text=text
                )
                recipient = (
                    order.executor
                    if request.user == order.client
                    else order.client
                )
                notify(
                    recipient,
                    f'Zakaz "{order.title}" bo\'yicha yangi xabar: '
                    f"{request.user.username}",
                    f"/private/order/{order.pk}/",
                )
                messages.success(request, "Xabar yuborildi.")
            else:
                messages.error(request, "Xabar matni bo'sh bo'lishi mumkin emas.")
            return redirect("private:order_detail", pk=order.pk)

        if action == "review" and request.user == order.client:
            if not order.is_completed:
                messages.error(
                    request, "Faqat yakunlangan zakazni baholash mumkin."
                )
            elif review:
                messages.warning(request, "Bu zakaz allaqachon baholangan.")
            else:
                try:
                    rating = int(request.POST.get("rating", ""))
                    if rating < 1 or rating > 5:
                        raise ValueError
                except ValueError:
                    messages.error(request, "Bahoni 1 dan 5 gacha tanlang.")
                else:
                    comment = request.POST.get("comment", "").strip()
                    Review.objects.create(
                        order=order,
                        reviewer=request.user,
                        rating=rating,
                        comment=comment,
                    )
                    if order.executor:
                        order.executor.profile.recalculate_rating()
                        notify(
                            order.executor,
                            f'Zakaz "{order.title}" uchun yangi sharh: '
                            f"{rating}/5",
                            f"/profile/{request.user.username}/",
                        )
                    messages.success(request, "Sharhingiz uchun rahmat!")
            return redirect("private:order_detail", pk=order.pk)

    # Eski to'g'ridan-to'g'ri qabul qilish oqimi o'chirildi — yangi tizimda
    # moliya faqat taklif (bid) va escrow orqali yuritiladi.
    can_accept = False
    can_reject = False
    can_complete = False

    bids = order.bids.select_related("worker").order_by("amount")
    user_bid = (
        bids.filter(worker=request.user).first() if is_authenticated else None
    )
    escrow = getattr(order, "escrow", None)
    milestones = order.milestones.all()
    dispute = getattr(order, "dispute", None)

    can_bid = (
        is_authenticated
        and request.user.profile.is_worker
        and order.is_open
        and order.client_id != request.user.id
        and user_bid is None
    )
    can_accept_bid = (
        is_authenticated and request.user == order.client and order.is_open
    )
    can_deliver = (
        is_authenticated
        and request.user == order.executor
        and order.status == Order.Status.IN_PROGRESS
    )
    can_approve = (
        is_authenticated
        and request.user == order.client
        and order.status == Order.Status.DELIVERED
    )
    can_dispute = (
        is_authenticated
        and request.user in (order.client, order.executor)
        and order.status
        in {Order.Status.IN_PROGRESS, Order.Status.DELIVERED}
        and dispute is None
    )
    can_create_milestone = (
        is_authenticated
        and request.user == order.client
        and order.status == Order.Status.IN_PROGRESS
    )
    can_review = (
        is_authenticated
        and request.user == order.client
        and order.is_completed
        and review is None
    )

    context = {
        "order": order,
        "chat_messages": chat_messages,
        "can_chat": can_chat,
        "is_participant": is_participant,
        "can_accept": can_accept,
        "can_reject": can_reject,
        "can_complete": can_complete,
        "can_review": can_review,
        "review": review,
        "bids": bids,
        "user_bid": user_bid,
        "escrow": escrow,
        "milestones": milestones,
        "dispute": dispute,
        "can_bid": can_bid,
        "can_accept_bid": can_accept_bid,
        "can_deliver": can_deliver,
        "can_approve": can_approve,
        "can_dispute": can_dispute,
        "can_create_milestone": can_create_milestone,
    }
    return render(request, "order_detail.html", context)
