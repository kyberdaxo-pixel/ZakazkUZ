# Zakaz.uz

**Zakaz.uz** — buyurtma beruvchilar (mijozlar) va professional ijrochilarni
bir platformada bog'lovchi zamonaviy onlayn bozor. Loyiha Django va
PostgreSQL asosida qurilgan.

---

## Asosiy imkoniyatlar

- Ikki rol: **Zakaz beruvchi** va **Zakaz oluvchi**
- Ro'yxatdan o'tish, tizimga kirish va profil sozlamalari
- Zakaz yaratish, qidirish, filtrash va sahifalash
- Ijrochini qabul qilish, rad etish va yakunlash
- Ijrochi uchun ochiq zakazlarni ko'rish va qabul qilish
- Zakaz bo'yicha ichki chat
- Bildirishnomalar (o'qilmaganlar soni bilan)
- Mijozlar tomonidan baholash va sharh qoldirish
- Ochiq ijrochi profillari, reyting va sharhlar
- Admin panel (foydalanuvchilar, profillar, zakazlar, sharhlar)
- JWT asosidagi REST API va Swagger hujjatlari
- To'liq qizil temali, mobil qurilmalarga mos professional dizayn

## Texnologiyalar

| Qatlam | Texnologiya |
| --- | --- |
| Backend | Python 3.11, Django 4.2 |
| Ma'lumotlar bazasi | **PostgreSQL 16** |
| API | Django REST Framework, SimpleJWT, drf-yasg |
| Frontend | HTML5, Bootstrap 5, Bootstrap Icons, vanilla JS |
| Konteyner | Docker, Docker Compose |

## Tez boshlash (Docker)

```bash
cd zakaz
docker compose up --build
```

Ilova `http://localhost:8000` manzilida ochiladi. Compose avtomatik ravishda
`migrate` va `seed` buyruqlarini bajaradi.

## Mahalliy ishga tushirish (PostgreSQL bilan)

```bash
cd zakaz
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # ma'lumotlarni o'zingizga moslang
# PostgreSQL'da ma'lumotlar bazasi yarating:
#   createdb zakazkuz
#   psql -c "CREATE USER zakaz WITH PASSWORD 'zakaz123';"
#   psql -c "GRANT ALL PRIVILEGES ON DATABASE zakazkuz TO zakaz;"

python manage.py migrate
python manage.py seed
python manage.py runserver 0.0.0.0:8000
```

Agar PostgreSQL o'rnatilmagan bo'lsa, uni Python orqali ishga tushirish mumkin:

```bash
pip install -r requirements-dev.txt
python -c "import pgserver; s=pgserver.get_server('/tmp/zakaz_pg'); print(s.get_uri('zakazkuz'))"
```

## Kirish ma'lumotlari

`seed` buyrug'i quyidagi hisoblarni yaratadi:

| Rol | Username | Parol |
| --- | --- | --- |
| **Superuser (admin)** | `xalilulloh` | `xalilulloh.2010` |
| Zakaz beruvchi | `aziza` | `aziza123` |
| Zakaz beruvchi | `sardor` | `sardor123` |
| Zakaz oluvchi | `jasur` | `jasur123` |
| Zakaz oluvchi | `malika` | `malika123` |
| Zakaz oluvchi | `nilufar` | `nilufar123` |

Admin panel: `http://localhost:8000/admin/`

## Loyiha tuzilishi

```
zakaz/
├── public/          # Bosh sahifa, auth, profillar, zakazlar, chat
│   ├── management/commands/seed.py
│   ├── models.py
│   ├── views.py
│   └── admin.py
├── private/         # Dashboard, profil sozlamalari, amallar
├── templates/       # Barcha HTML shablonlar
├── static/          # CSS va JS
├── zakaz/           # Django sozlamalari va URL'lar
├── docker-compose.yaml
└── requirements.txt
```

## Muhit o'zgaruvchilari

| O'zgaruvchi | Tavsif |
| --- | --- |
| `SECRET_KEY` | Django maxfiy kaliti |
| `DEBUG` | `True` / `False` |
| `DATABASE_URL` | PostgreSQL ulanish satri |
| `ALLOWED_HOSTS` | Ruxsat etilgan hostlar (vergul bilan) |
| `CSRF_TRUSTED_ORIGINS` | CSRF uchun ishonchli originlar |
| `SUPERUSER_USERNAME` | Seed yaratadigan superuser login |
| `SUPERUSER_PASSWORD` | Seed yaratadigan superuser paroli |

## Testlar

```bash
python manage.py test
```

---

**Developed by Cybger Genius**
