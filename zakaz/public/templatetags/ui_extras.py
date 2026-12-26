from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter(name="star_rating")
def star_rating(value):
    """Raqamli reytingni 5 ta yulduzcha HTMLiga aylantiradi."""
    try:
        rating = int(round(float(value or 0)))
    except (TypeError, ValueError):
        rating = 0
    rating = max(0, min(5, rating))
    filled = '<i class="bi bi-star-fill"></i>' * rating
    empty = '<i class="bi bi-star"></i>' * (5 - rating)
    return mark_safe(f'<span class="rating-stars">{filled}{empty}</span>')


@register.filter(name="initials_avatar")
def initials_avatar(profile):
    """Profil uchun bosh harflar bilan avatar qaytaradi."""
    if profile is None:
        return "Z"
    return getattr(profile, "initials", "Z")
