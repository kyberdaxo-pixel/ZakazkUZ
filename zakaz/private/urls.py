from django.contrib.auth.decorators import login_required
from django.urls import path

from public.views import order_detail

from . import views

app_name = "private"

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("orders/create/", views.create_order, name="create_order"),
    path("order/<int:pk>/", login_required(order_detail), name="order_detail"),
    path("notifications/", views.notifications, name="notifications"),
    path("profile/", views.private_profile, name="private_profile"),
]
