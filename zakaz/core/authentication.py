"""JWT autentifikatsiyasi — `token_version` bilan.

Har bir JWT ichida foydalanuvchi roli o'zgarganda oshib boradigan
`token_version` saqlanadi. Profil roli yoki blokirovkasi o'zgarganda bu
raqam oshadi va **barcha eski tokenlar avtomatik yaroqsiz bo'lib qoladi**.
"""
from rest_framework import serializers
from rest_framework_simplejwt.authentication import JWTAuthentication

from core.rbac import get_profile


class VersionedJWTAuthentication(JWTAuthentication):
    """`token_version` mos kelmasa, token rad etiladi."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        profile = get_profile(user)
        if not profile:
            raise serializers.ValidationError("Profil topilmadi.")
        if profile.is_suspended:
            raise serializers.ValidationError("Hisob bloklangan.")
        if validated_token.get("token_version") != profile.token_version:
            raise serializers.ValidationError("Token eskirgan. Qaytadan kiring.")
        return user


class VersionedTokenObtainPairSerializer(serializers.Serializer):
    """Kirishda JWT ichiga `token_version` qo'shadigan serializer."""

    username = serializers.CharField()
    password = serializers.CharField(
        style={"input_type": "password"}, write_only=True
    )

    username_field = "username"

    def get_token(self, user):
        from rest_framework_simplejwt.tokens import RefreshToken

        token = RefreshToken.for_user(user)
        token["token_version"] = user.profile.token_version
        token["role"] = user.profile.role
        return token

    def validate(self, attrs):
        from django.contrib.auth import authenticate

        request = self.context.get("request")
        user = authenticate(
            request=request,
            username=attrs.get("username"),
            password=attrs.get("password"),
        )
        if not user:
            raise serializers.ValidationError(
                "Login yoki parol noto'g'ri.", code="authorization"
            )
        if not user.is_active:
            raise serializers.ValidationError(
                "Hisob faol emas.", code="authorization"
            )
        if get_profile(user).is_suspended:
            raise serializers.ValidationError(
                "Hisob bloklangan. Qo'llab-quvvatlash bilan bog'laning.",
                code="authorization",
            )

        refresh = self.get_token(user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "token_version": user.profile.token_version,
            "role": user.profile.role,
        }


class VersionedTokenObtainPairView:
    """DRF viewsiz, oddiy Django view — katta import tsiklini oldini oladi."""

    @classmethod
    def as_view(cls, **initkwargs):
        from django.http import JsonResponse
        from django.views.decorators.csrf import csrf_exempt
        from django.views.decorators.http import require_POST

        @csrf_exempt
        @require_POST
        def view(request):
            import json

            try:
                payload = json.loads(request.body or b"{}")
            except json.JSONDecodeError:
                payload = {}
            if not payload:
                payload = request.POST.dict()
            serializer = VersionedTokenObtainPairSerializer(
                data=payload, context={"request": request}
            )
            if not serializer.is_valid():
                return JsonResponse(
                    {"detail": serializer.errors}, status=401
                )
            return JsonResponse(serializer.validated_data, status=200)

        return view
