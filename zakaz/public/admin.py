from django.contrib import admin
from .models import Profile, Order, Review, Message, Nofications

admin.site.register(Profile)
admin.site.register(Order)
admin.site.register(Review)
admin.site.register(Message)
admin.site.register(Nofications)