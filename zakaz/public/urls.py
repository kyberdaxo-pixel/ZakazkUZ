from django.urls import path

from . import views

app_name = "public"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("register/", views.register, name="register"),
    path("login/", views.user_login, name="login"),
    path("logout/", views.user_logout, name="logout"),
    path("profile/<str:username>/", views.public_profile, name="profile"),
    path("order/<int:pk>/", views.order_detail, name="order_detail"),
]
