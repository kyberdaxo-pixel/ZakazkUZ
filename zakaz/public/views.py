from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from public.models import Nofications, Profile, Order, Review  # Modellar publicda
from django.db.models import Avg
from django.contrib.auth.models import User
from .models import Message
from .models import Nofications, Message, Order  # ← Notification ni ham qo'shing
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk)
    
    # Chat faqat zakazning client yoki executorlari uchun mavjud
    can_chat = request.user.is_authenticated and (request.user == order.client or request.user == order.executor)
    
    # Chat xabarlari (agar ruxsat bo‘lsa ko‘rsatiladi)
    chat_messages = Message.objects.filter(order=order).order_by('created_at') if can_chat else []
    
    if request.method == 'POST' and can_chat:
        text = request.POST.get('text', '').strip()
        if text:
            # Yangi xabar yaratish
            Message.objects.create(
                order=order,
                sender=request.user,
                text=text
            )
            
            # Bildirishnoma qarshi tomonga yuborish
            recipient = None
            if request.user == order.client:
                recipient = order.executor
            elif request.user == order.executor:
                recipient = order.client
            
            if recipient:
                Nofications.objects.create(
                    user=recipient,
                    message=f'Zakaz "{order.title}" da yangi xabar: {request.user.username} yozdi'
                )
                messages.success(request, "Xabar yuborildi! Bildirishnoma jo‘natildi.")
            else:
                messages.warning(request, "Qarshi tomon hali aniqlanmagan (executor/client yo‘q)")
            
            return redirect('order_detail', pk=pk)
    
    context = {
        'order': order,
        'chat_messages': chat_messages,
        'can_chat': can_chat,
    }
    return render(request, 'order_detail.html', context)
def landing(request):
    total_orders = Order.objects.count()
    total_executors = Profile.objects.filter(role='executor').count()
    context = {
        'total_orders': total_orders,
        'total_executors': total_executors,
    }
    return render(request, 'landing.html', context)  # ← loyiha templates

def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        role = request.POST.get('role')
        if form.is_valid() and role:
            user = form.save()
            Profile.objects.create(user=user, role=role)
            login(request, user)
            return redirect('private:dashboard')
        else:
            messages.error(request, 'Rol tanlanmagan yoki forma xato')
    else:
        form = UserCreationForm()
    return render(request, 'register.html', {'form': form})

def user_login(request):
    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('private:dashboard')
        else:
            messages.error(request, 'Xato login yoki parol')
    return render(request, 'login.html')

def user_logout(request):
    logout(request)
    return redirect('landing')

def public_profile(request, username):
    user = get_object_or_404(User, username=username)
    profile = get_object_or_404(Profile, user=user)
    completed_orders = Order.objects.filter(executor=user, status='completed').count()
    reviews = Review.objects.filter(order__executor=user).order_by('-created_at')
    average_rating = reviews.aggregate(Avg('rating'))['rating__avg'] or 0.0
    context = {
        'profile': profile,
        'completed_orders': completed_orders,
        'reviews': reviews,
        'average_rating': round(average_rating, 1),
    }
    return render(request, 'public_profile.html', context)

# ... Oldingi funksiyalar

def public_profile(request, username):
    user = get_object_or_404(User, username=username)
    profile = get_object_or_404(Profile, user=user)
    completed_orders = Order.objects.filter(executor=user, status='completed').count()
    reviews = Review.objects.filter(order__executor=user).order_by('-created_at')
    average_rating = reviews.aggregate(Avg('rating'))['rating__avg'] or 0.0
    
    if request.method == 'POST' and request.user.is_authenticated and request.user.profile.role == 'client':
        title = request.POST['title']
        description = request.POST['description']
        price = request.POST['price']
        new_order = Order.objects.create(title=title, description=description, price=price, client=request.user)
        new_order.executor = user  # Avtomatik executor sifatida belgilash (agar xohlasangiz)
        new_order.status = 'open'
        new_order.save()
        messages.success(request, 'Yangi zakaz berildi')
        return redirect('public_profile', username=username)
    
    context = {
        'profile': profile,
        'completed_orders': completed_orders,
        'reviews': reviews,
        'average_rating': round(average_rating, 1),
        'can_create_order': request.user.is_authenticated and request.user.profile.role == 'client'
    }
    return render(request, 'public_profile.html', context)