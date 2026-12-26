from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from core.authentication import VersionedTokenObtainPairView
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.views import TokenRefreshView

schema_view = get_schema_view(
    openapi.Info(
        title="Zakaz.uz API",
        default_version="v1",
        description="Zakaz.uz — buyurtma berish va bajarish platformasi API",
        contact=openapi.Contact(email="info@zakaz.uz"),
    ),
    public=True,
    permission_classes=(AllowAny,),
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("public.urls", namespace="public")),
    path("private/", include("private.urls", namespace="private")),
    # JWT (token versiyasi bilan)
    path("api/token/", VersionedTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # Platforma yadrosi: wallet, chat, ticketlar, staff panel
    path("", include("core.urls", namespace="core")),
    # Swagger
    path(
        "swagger/",
        schema_view.with_ui("swagger", cache_timeout=0),
        name="schema-swagger-ui",
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
