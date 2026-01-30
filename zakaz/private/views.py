from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from public.models import Order, Nofications
from django.db.models import Q
@login_required
def private_profile(request):
    profile = request.user.profile
    
    if request.method == 'POST':
        # Ma'lumotlarni yangilash
        profile.phone = request.POST.get('phone', profile.phone or '')
        profile.bio = request.POST.get('bio', profile.bio or '')
        
        if 'avatar' in request.FILES:
            profile.avatar = request.FILES['avatar']
        
        profile.save()
        
        # Parol o'zgartirish (ixtiyoriy)
        new_password = request.POST.get('new_password')
        confirm_password = request.POST.get('confirm_password')
        if new_password and new_password == confirm_password:
            request.user.set_password(new_password)
            request.user.save()
            messages.success(request, "Parol muvaffaqiyatli o'zgartirildi!")
        elif new_password:
            messages.error(request, "Parollar mos kelmadi!")
        
        messages.success(request, "Profil ma'lumotlari saqlandi!")
        return redirect('private:private_profile')
    
    context = {'profile': profile}
    return render(request, 'private_profile.html', context)

@login_required
def dashboard(request):
    orders = Order.objects.filter(status='open')
    if request.user.profile.role == 'client':
        orders = orders | Order.objects.filter(client=request.user)
    elif request.user.profile.role == 'executor':
        orders = orders | Order.objects.filter(executor=request.user)
    
    unread_nofications = Nofications.objects.filter(user=request.user, read=False).count()
    
    context = {
        'orders': orders,
        'unread_nofications': unread_nofications,
    }
    return render(request, 'dashboard.html', context)


# Order detail (chat va bildirishnoma)
@login_required
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk)
    
    # Faqat zakazning egasi yoki ijrochisi ko‘ra oladi va chat yozishi mumkin
    if request.user != order.client and request.user != order.executor:
        messages.error(request, "Bu zakaz sizga tegishli emas")
        return redirect('private:dashboard')
    
    chat_messages = Message.objects.filter(order=order).order_by('created_at')
    
    if request.method == 'POST':
        text = request.POST.get('text', '').strip()
        if text:
            Message.objects.create(
                order=order,
                sender=request.user,
                text=text
            )
            
            # Qarshi tomonga bildirishnoma
            recipient = order.executor if request.user == order.client else order.client
            if recipient:
                Nofications.objects.create(
                    user=recipient,
                    message=f'Zakaz "{order.title}" da yangi xabar: {request.user.username} yozdi'
                )
                messages.success(request, "Xabar yuborildi!")
            else:
                messages.warning(request, "Qarshi tomon hali tanlanmagan")
            
            return redirect('private:order_detail', pk=pk)
    
    context = {
        'order': order,
        'chat_messages': chat_messages,
    }
    return render(request, 'order_detail.html', context)


# Nofications sahifasi
@login_required
def nofications(request):
    nofications = Notification.objects.filter(user=request.user).order_by('-created_at')
    nofications.update(read=True)  # hammasini o‘qilgan deb belgilash
    
    context = {
        'nofications': nofications,
    }
    return render(request, 'nofications.html', context)
@login_required
def dashboard(request):
    # Barcha ochiq zakazlar + foydalanuvchining zakazlari
    orders = Order.objects.filter(status='open')
    
    if request.user.profile.role == 'client':
        orders = orders | Order.objects.filter(client=request.user)
    elif request.user.profile.role == 'executor':
        orders = orders | Order.objects.filter(executor=request.user)
    
    # Qidiruv va filtrlar
    query = request.GET.get('q', '')
    if query:
        orders = orders.filter(Q(title__icontains=query) | Q(description__icontains=query))
    
    price_min = request.GET.get('price_min')
    if price_min:
        try:
            orders = orders.filter(price__gte=float(price_min))
        except ValueError:
            pass
    
    price_max = request.GET.get('price_max')
    if price_max:
        try:
            orders = orders.filter(price__lte=float(price_max))
        except ValueError:
            pass
    
    date_from = request.GET.get('date_from')
    if date_from:
        orders = orders.filter(created_at__gte=date_from)
    
    # Yangi bildirishnomalar soni
    unread_nofications = Nofications.objects.filter(user=request.user, read=False).count()
    
    context = {
        'orders': orders,
        'unread_nofications': unread_nofications,
        'query': query,
    }
    return render(request, 'dashboard.html', context)


@login_required
def order_accept(request, pk):
    order = get_object_or_404(Order, pk=pk)
    
    # Ruxsat tekshiruvi
    if request.user.profile.role != 'executor':
        messages.error(request, "Faqat ijrochilar zakaz qabul qila oladi")
        return redirect('private:dashboard')
    
    if order.status != 'open':
        messages.error(request, "Bu zakaz ochiq emas")
        return redirect('private:dashboard')
    
    if order.executor:
        messages.error(request, "Bu zakaz allaqachon qabul qilingan")
        return redirect('private:dashboard')
    
    # Zakazni qabul qilish
    order.executor = request.user
    order.status = 'in_progress'
    order.save()
    
    # Bildirishnoma zakaz berganga
    Nofications.objects.create(
        user=order.client,
        message=f'Zakazingiz "{order.title}" qabul qilindi. Ijrochi: {request.user.username}'
    )
    
    messages.success(request, 'Zakaz muvaffaqiyatli qabul qilindi!')
    return redirect('private:dashboard')


@login_required
def nofications(request):
    notifs = Nofications.objects.filter(user=request.user).order_by('-created_at')
    notifs.update(read=True)  # hammasini o‘qilgan deb belgilash
    
    context = {'nofications': notifs}
    return render(request, 'nofications.html', context)

@login_required
def order_reject(request, pk):
    order = get_object_or_404(Order, pk=pk)
    
    if request.user != order.executor:
        messages.error(request, "Faqat ijrochi rad eta oladi")
        return redirect('private:dashboard')
    
    order.executor = None
    order.status = 'open'
    order.save()
    
    Notification.objects.create(
        user=order.client,
        message=f'Zakaz "{order.title}" rad etildi'
    )
    
    messages.success(request, 'Zakaz rad etildi')
    return redirect('private:dashboard')


@login_required
def order_complete(request, pk):
    order = get_object_or_404(Order, pk=pk)
    
    if request.user != order.executor:
        messages.error(request, "Faqat ijrochi bajarildi deb belgilay oladi")
        return redirect('private:dashboard')
    
    order.status = 'done'
    order.save()
    
    Notification.objects.create(
        user=order.client,
        message=f'Zakaz "{order.title}" bajarildi!'
    )
    
    messages.success(request, 'Zakaz bajarildi deb belgilandi')
    return redirect('private:dashboard')