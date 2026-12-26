from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from public.models import Notification, Order, Profile
from public.views import notify


def get_profile(user):
    """Foydalanuvchi profilini qaytaradi (bo'lmasa, yaratadi)."""
    profile, _ = Profile.objects.get_or_create(
        user=user, defaults={"role": Profile.Role.CLIENT}
    )
    return profile


@login_required
def dashboard(request):
    """Shaxsiy boshqaruv paneli — statistika, filtrlar va zakazlar."""
    profile = get_profile(request.user)

    orders = Order.objects.select_related("client", "executor")

    if request.user.is_superuser:
        pass  # superuser hamma zakazlarni ko'radi
    elif profile.is_client:
        orders = orders.filter(
            Q(status=Order.Status.OPEN) | Q(client=request.user)
        )
    elif profile.is_executor:
        orders = orders.filter(
            Q(status=Order.Status.OPEN) | Q(executor=request.user)
        )

    stats = {
        "open": orders.filter(status=Order.Status.OPEN).count(),
        "in_progress": orders.filter(status=Order.Status.IN_PROGRESS).count(),
        "completed": orders.filter(status=Order.Status.COMPLETED).count(),
        "unread": Notification.objects.filter(
            user=request.user, read=False
        ).count(),
    }

    # Filtrlash
    query = request.GET.get("q", "").strip()
    if query:
        orders = orders.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
        )

    status = request.GET.get("status", "")
    if status in Order.Status.values:
        orders = orders.filter(status=status)

    price_min = request.GET.get("price_min", "").strip()
    if price_min:
        try:
            orders = orders.filter(price__gte=Decimal(price_min))
        except (InvalidOperation, ValueError):
            pass

    price_max = request.GET.get("price_max", "").strip()
    if price_max:
        try:
            orders = orders.filter(price__lte=Decimal(price_max))
        except (InvalidOperation, ValueError):
            pass

    date_from = request.GET.get("date_from", "").strip()
    if date_from:
        try:
            parsed_date = datetime.strptime(date_from, "%Y-%m-%d").date()
            orders = orders.filter(created_at__date__gte=parsed_date)
        except ValueError:
            pass

    sort = request.GET.get("sort", "-created_at")
    if sort not in {"-created_at", "created_at", "-price", "price"}:
        sort = "-created_at"
    orders = orders.order_by(sort)

    paginator = Paginator(orders, 9)
    page_number = request.GET.get("page")
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    # Filtr holatini saqlash uchun GET parametrlari
    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "profile": profile,
        "stats": stats,
        "page_obj": page_obj,
        "orders": page_obj.object_list,
        "filters": {
            "q": query,
            "status": status,
            "price_min": price_min,
            "price_max": price_max,
            "date_from": date_from,
            "sort": sort,
        },
        "query_params": query_params.urlencode(),
    }
    return render(request, "dashboard.html", context)


@login_required
def create_order(request):
    """Mijoz uchun yangi zakaz yaratish."""
    profile = get_profile(request.user)

    if not profile.is_client:
        messages.error(
            request, "Yangi zakaz yaratish faqat zakaz beruvchilar uchun mavjud."
        )
        return redirect("private:dashboard")

    executors = (
        Profile.objects.filter(role=Profile.Role.EXECUTOR)
        .select_related("user")
        .order_by("-rating", "user__username")
    )

    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()
        raw_price = request.POST.get("price", "").replace(" ", "")
        executor_username = request.POST.get("executor", "").strip()

        try:
            price = Decimal(raw_price)
            if price <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            messages.error(request, "Narxni to'g'ri va musbat son bilan kiriting.")
        else:
            if len(title) < 5:
                messages.error(request, "Sarlavha kamida 5 ta belgidan iborat bo'lsin.")
            elif len(description) < 20:
                messages.error(
                    request, "Tavsifni batafsilroq yozing (kamida 20 ta belgi)."
                )
            else:
                executor = None
                if executor_username:
                    executor = (
                        Profile.objects.filter(
                            role=Profile.Role.EXECUTOR,
                            user__username=executor_username,
                        )
                        .select_related("user")
                        .first()
                    )

                order = Order.objects.create(
                    title=title,
                    description=description,
                    price=price,
                    client=request.user,
                    executor=executor.user if executor else None,
                    status=(
                        Order.Status.IN_PROGRESS
                        if executor
                        else Order.Status.OPEN
                    ),
                )

                if executor:
                    notify(
                        executor.user,
                        f"Sizga buyurtma topshirildi: “{order.title}”",
                        f"/private/order/{order.pk}/",
                    )
                    messages.success(
                        request,
                        f"Buyurtma {executor.user.username}ga yuborildi.",
                    )
                else:
                    messages.success(
                        request,
                        "Zakaz e'lon qilindi. Ijrochilar tez orada javob beradi.",
                    )
                return redirect("private:order_detail", pk=order.pk)

    context = {
        "executors": executors,
        "form_data": {
            "title": request.POST.get("title", ""),
            "description": request.POST.get("description", ""),
            "price": request.POST.get("price", ""),
            "executor": request.POST.get("executor", ""),
        },
    }
    return render(request, "order_create.html", context)


@require_POST
@login_required
def order_accept(request, pk):
    """Ijrochi zakazni qabul qiladi."""
    order = get_object_or_404(Order, pk=pk)
    profile = get_profile(request.user)

    if not profile.is_executor:
        messages.error(request, "Faqat ijrochilar zakaz qabul qila oladi.")
    elif order.status != Order.Status.OPEN or order.executor_id:
        messages.error(request, "Bu zakaz allaqachon band yoki yopiq.")
    else:
        order.executor = request.user
        order.status = Order.Status.IN_PROGRESS
        order.save(update_fields=["executor", "status", "updated_at"])
        notify(
            order.client,
            f'Zakazingiz "{order.title}" qabul qilindi. '
            f"Ijrochi: {request.user.username}",
            f"/private/order/{order.pk}/",
        )
        messages.success(request, "Zakaz sizga biriktirildi.")
        return redirect("private:order_detail", pk=order.pk)

    return redirect("private:dashboard")


@require_POST
@login_required
def order_reject(request, pk):
    """Ijrochi oldingiz zakazni rad etadi."""
    order = get_object_or_404(Order, pk=pk)

    if request.user != order.executor:
        messages.error(request, "Faqat tayinlangan ijrochi rad eta oladi.")
    elif order.status != Order.Status.IN_PROGRESS:
        messages.error(request, "Faqat jarayondagi zakazni rad etish mumkin.")
    else:
        order.executor = None
        order.status = Order.Status.OPEN
        order.save(update_fields=["executor", "status", "updated_at"])
        notify(
            order.client,
            f'Zakaz "{order.title}" ijrochi tomonidan rad etildi va qayta ochildi.',
            f"/private/order/{order.pk}/",
        )
        messages.success(request, "Zakaz rad etildi va ochiq holatga qaytdi.")

    return redirect("private:dashboard")


@require_POST
@login_required
def order_complete(request, pk):
    """Ijrochi zakazni yakunlaydi."""
    order = get_object_or_404(Order, pk=pk)

    if request.user != order.executor:
        messages.error(request, "Faqat tayinlangan ijrochi yakunlay oladi.")
    elif order.status != Order.Status.IN_PROGRESS:
        messages.error(request, "Faqat jarayondagi zakazni yakunlash mumkin.")
    else:
        order.status = Order.Status.COMPLETED
        order.save(update_fields=["status", "updated_at"])
        notify(
            order.client,
            f'Zakaz "{order.title}" bajarildi! Baho berishingiz mumkin.',
            f"/private/order/{order.pk}/",
        )
        messages.success(request, "Zakaz yakunlandi. Mijozga xabar yuborildi.")

    return redirect("private:order_detail", pk=order.pk)


@login_required
def notifications(request):
    """Bildirishnomalar ro'yxati."""
    items = list(
        Notification.objects.filter(user=request.user).order_by("-created_at")
    )
    unread_ids = {item.pk for item in items if not item.read}
    unread_count = len(unread_ids)

    for item in items:
        item.was_unread = item.pk in unread_ids

    Notification.objects.filter(user=request.user, read=False).update(
        read=True
    )

    context = {
        "notifications": items,
        "unread_count": unread_count,
    }
    return render(request, "nofications.html", context)


@login_required
def private_profile(request):
    """Profil ma'lumotlari va parolni boshqarish."""
    profile = get_profile(request.user)

    if request.method == "POST":
        profile.phone = request.POST.get("phone", "").strip()
        profile.bio = request.POST.get("bio", "").strip()

        if "avatar" in request.FILES:
            profile.avatar = request.FILES["avatar"]

        profile.save()

        new_password = request.POST.get("new_password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if new_password:
            if len(new_password) < 8:
                messages.error(
                    request, "Parol kamida 8 ta belgidan iborat bo'lishi kerak."
                )
            elif new_password != confirm_password:
                messages.error(request, "Parollar mos kelmadi.")
            else:
                request.user.set_password(new_password)
                request.user.save(update_fields=["password"])
                from django.contrib.auth import update_session_auth_hash

                update_session_auth_hash(request, request.user)
                messages.success(request, "Parol muvaffaqiyatli yangilandi.")

        messages.success(request, "Profil ma'lumotlari saqlandi.")
        return redirect("private:private_profile")

    context = {"profile": profile}
    return render(request, "private_profile.html", context)
