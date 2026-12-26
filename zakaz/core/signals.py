"""Platforma signallari.

`public` ilovasi foydalanuvchi uchun `Profile` yaratadi, bu yerda esa
har bir foydalanuvchi uchun `Wallet` avtomatik yaratiladi — shunda
moliya oqimi hech qachon "hamyon yo'q" holatiga tushmaydi.
"""
from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Wallet


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_wallet(sender, instance, created, **kwargs):
    if created:
        Wallet.objects.get_or_create(user=instance)
