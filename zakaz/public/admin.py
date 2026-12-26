from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User

from .models import Message, Notification, Order, Profile, Review


admin.site.site_header = "Zakaz.uz"
admin.site.site_title = "Zakaz.uz — Boshqaruv paneli"
admin.site.index_title = "Boshqaruv paneli"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "phone", "rating", "created_at")
    list_filter = ("role",)
    search_fields = ("user__username", "user__email", "phone", "bio")
    list_editable = ("role",)
    list_select_related = ("user",)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("title", "client", "executor", "price", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("title", "description", "client__username", "executor__username")
    list_editable = ("status",)
    list_select_related = ("client", "executor")
    date_hierarchy = "created_at"
    list_per_page = 25


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("order", "reviewer", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("order__title", "reviewer__username", "comment")
    list_select_related = ("order", "reviewer")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("order", "sender", "created_at", "text")
    search_fields = ("order__title", "sender__username", "text")
    list_select_related = ("order", "sender")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "read", "created_at")
    list_filter = ("read",)
    search_fields = ("user__username", "message")
    list_select_related = ("user",)


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    verbose_name_plural = "Profil"


class UserAdmin(BaseUserAdmin):
    inlines = (ProfileInline,)
    list_display = ("username", "email", "is_staff", "is_superuser", "date_joined")
    list_filter = ("is_staff", "is_superuser", "is_active", "date_joined")


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
