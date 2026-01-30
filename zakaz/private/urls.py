from django.urls import path
from . import views

app_name = 'private'

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('order/<int:pk>/accept/', views.order_accept, name='order_accept'),
    path('order/<int:pk>/', views.order_detail, name='order_detail'),
    path('nofications/', views.nofications, name='nofications'),
    path('profile/settings/', views.private_profile, name='private_profile'),
    # Boshqa URL'lar oldingidek
    path('order/<int:pk>/reject/', views.order_reject, name='order_reject'),
    path('order/<int:pk>/complete/', views.order_complete, name='order_complete'),
]