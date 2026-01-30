from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib import messages
from .models import User

def register_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        email = request.POST.get('email')
        password = request.POST.get('password')
        password2 = request.POST.get('password2')
        role = request.POST.get('role')

        if not role:
            messages.error(request, "Iltimos, rolni tanlang!")
            return redirect('accounts:register')

        if password != password2:
            messages.error(request, "Parollar mos emas!")
            return redirect('accounts:register')

        if User.objects.filter(username=username).exists():
            messages.error(request, "Username allaqachon mavjud!")
            return redirect('accounts:register')

        user = User.objects.create_user(username=username, email=email, password=password, role=role)
        login(request, user)
        return redirect('private:dashboard')

    return render(request, 'accounts/register.html')

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('private:dashboard')
        else:
            messages.error(request, "Username yoki parol noto‘g‘ri!")
            return redirect('accounts:login')

    return render(request, 'accounts/login.html')

def logout_view(request):
    logout(request)
    return redirect('public:landing')
