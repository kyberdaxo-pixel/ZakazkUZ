from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    ROLE_CHOICES = (
        ('client', 'Zakaz beruvchi'),
        ('executor', 'Zakaz oluvchi'),
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, null=True, blank=True)

    def is_client(self):
        return self.role == 'client'

    def is_executor(self):
        return self.role == 'executor'
