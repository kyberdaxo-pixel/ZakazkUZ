"""Tizim sozlamalari, bloklangan foydalanuvchilar va kill-switch."""
from django.shortcuts import render

from .models import SystemSettings
from .rbac import get_profile, get_role


class SystemSettingsMiddleware:
    """Har bir so'rovga joriy tizim sozlamalarini biriktiradi."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.system_settings = SystemSettings.load()
        return self.get_response(request)


class SuspensionMiddleware:
    """Bloklangan foydalanuvchilarni tizimdan chetlab qo'yadi."""

    ALLOWED_PREFIXES = ("/logout/", "/admin/logout/", "/static/", "/media/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            profile = get_profile(request.user)
            if profile and profile.is_suspended:
                if not request.path.startswith(self.ALLOWED_PREFIXES):
                    return render(
                        request,
                        "core/suspended.html",
                        {"profile": profile},
                        status=403,
                    )
        return self.get_response(request)


class KillSwitchMiddleware:
    """Favqulodda to'xtatish (kill-switch) va texnik rejim.

    Muhim: texnik rejim **hech qachon** kirish/chiqish, admin va statik
    fayllarni bloklamaydi — aks holda hech kim tizimga kira olmaydi
    (lockout) va rejimni o'chirib bo'lmaydi.
    """

    #: Texnik rejimda ham doim ochiq qoladigan yo'llar.
    ALWAYS_ALLOWED = (
        "/login/",
        "/logout/",
        "/admin/",
        "/static/",
        "/media/",
        "/favicon.ico",
        "/robots.txt",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        config = getattr(request, "system_settings", None) or SystemSettings.load()
        path = request.path
        is_superadmin = request.user.is_authenticated and get_role(
            request.user
        ) == "superadmin"

        if config.maintenance_mode and not is_superadmin:
            if path.startswith(self.ALWAYS_ALLOWED):
                return self.get_response(request)
            return render(request, "core/maintenance.html", {"config": config}, status=503)

        blocked = None
        if not config.registration_enabled and path.startswith("/register/"):
            blocked = "Ro'yxatdan o'tish vaqtincha to'xtatilgan."
        elif not config.orders_enabled and (
            path.startswith("/private/orders/create/")
            or path.startswith("/order/")
            and request.method == "POST"
        ):
            blocked = "Yangi buyurtmalar vaqtincha to'xtatilgan."
        elif not config.withdrawals_enabled and path.startswith("/wallet/withdraw"):
            blocked = "Pul yechish vaqtincha to'xtatilgan."
        elif not config.api_enabled and path.startswith("/api/"):
            blocked = "API vaqtincha to'xtatilgan."

        if blocked:
            return render(
                request,
                "core/blocked.html",
                {"config": config, "title": "Vaqtincha to'xtatilgan", "message": blocked},
                status=503,
            )

        return self.get_response(request)
