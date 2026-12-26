from .models import DirectConversation, DirectMessage, SystemSettings


def core_context(request):
    """Navbar va sahifalar uchun umumiy kontekst."""
    settings_obj = getattr(request, "system_settings", None) or SystemSettings.load()
    unread_direct = 0
    if request.user.is_authenticated:
        unread_direct = DirectMessage.objects.filter(
            read=False,
            conversation__in=DirectConversation.objects.filter(
                user_a=request.user
            )
            | DirectConversation.objects.filter(user_b=request.user),
        ).exclude(sender=request.user).count()
    return {
        "system_settings": settings_obj,
        "unread_direct_messages": unread_direct,
    }
