"""Rol bo'yicha kirish nazorati (RBAC) va audit yozuvlari."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from public.models import Profile

from .models import AuditLog


def get_profile(user):
    """Foydalanuvchi profilini qaytaradi (yo'q bo'lsa, yaratadi)."""
    if not user or not user.is_authenticated:
        return None
    profile, _ = Profile.objects.get_or_create(
        user=user, defaults={"role": Profile.Role.CLIENT}
    )
    return profile


def get_role(user):
    profile = get_profile(user)
    if profile is None:
        return "guest"
    # Django superuser har doim superadmin huquqiga ega.
    if profile._is_root:
        return Profile.Role.SUPERADMIN
    return profile.role


def has_role(user, *roles):
    return get_role(user) in roles


def is_staff(user):
    return has_role(user, *Profile.STAFF_ROLES)


def can_manage_users(user):
    return has_role(user, *Profile.ADMIN_ROLES)


def can_assign_role(actor, target_role, target_user=None):
    """Privilege escalation blokirovkasi.

    - superadmin hamma narsani;
    - admin superadmin rolini bera olmaydi va superadminni o'zgartira olmaydi;
    - boshqa rollar hech kimni rol bera olmaydi.
    """
    actor_role = get_role(actor)
    if actor_role == Profile.Role.SUPERADMIN:
        return True
    if actor_role != Profile.Role.ADMIN:
        return False
    if target_role == Profile.Role.SUPERADMIN:
        return False
    if target_user is not None:
        target_role_value = get_role(target_user)
        if target_role_value == Profile.Role.SUPERADMIN:
            return False
        if target_user == actor and target_role == Profile.Role.SUPERADMIN:
            return False
    return target_role in {
        Profile.Role.MODERATOR,
        Profile.Role.FINANCE_ADMIN,
        Profile.Role.SUPPORT_AGENT,
        Profile.Role.ADMIN,
    }


def role_required(*roles):
    """Faqat ko'rsatilgan rollarga ruxsat beruvchi decorator."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not has_role(request.user, *roles):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


def staff_required(view_func):
    return role_required(*Profile.STAFF_ROLES)(view_func)


def admin_required(view_func):
    return role_required(*Profile.ADMIN_ROLES)(view_func)


def superadmin_required(view_func):
    return role_required(Profile.Role.SUPERADMIN)(view_func)


def moderator_required(view_func):
    return role_required(*Profile.MODERATOR_ROLES)(view_func)


def finance_required(view_func):
    return role_required(*Profile.FINANCE_ROLES)(view_func)


def support_required(view_func):
    return role_required(*Profile.SUPPORT_ROLES)(view_func)


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def audit(actor, action, target=None, metadata=None, request=None):
    """Audit yozuvini yaratadi (hash-chain bilan)."""
    target_type = ""
    target_id = ""
    if target is not None:
        target_type = target.__class__.__name__
        target_id = str(getattr(target, "pk", "") or "")
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        ip_address=get_client_ip(request) if request else None,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:1000] if request else "",
        metadata=metadata or {},
    )


def revoke_tokens(profile):
    """Rol yoki bloklash o'zgarganda eski JWT tokenlarni bekor qiladi."""
    profile.token_version += 1
    profile.save(update_fields=["token_version"])
