from .models import Notification


def unread_notifications(request):
    """Barcha sahifalarda navbar uchun o'qilmagan bildirishnomalar soni."""
    if not request.user.is_authenticated:
        return {"unread_notifications": 0}
    return {
        "unread_notifications": Notification.objects.filter(
            user=request.user, read=False
        ).count()
    }
