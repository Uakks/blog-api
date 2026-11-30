"""User registration endpoint; login and refresh use Simple JWT views."""

from rest_framework import generics, permissions
from django.contrib.auth import authenticate, get_user_model


from apps.auths.serializers import RegisterSerializer
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

User = get_user_model()

from apps.auths.constants import (
    ACCESS_TOKEN_HEADER, REFRESH_TOKEN_HEADER, INVALID_CREDENTIALS_MESSAGE
)
from apps.auths.serializers import (
    RegisterSerializer,
    UserProfileSerializer,
)

class UserViewSet(viewsets.ViewSet):
    permission_classes = (permissions.IsAuthenticated,)
    @action(
        detail=False,
        methods=["post"],
        permission_classes=[AllowAny],
    )
    def login(self, request):
        email = str(request.data.get("email", "")).strip().lower()
        password = request.data.get("password", "")
        
        user = User.objects.filter(email__iexact=email).first()

        authenticated_user = None 

        if user is not None and isinstance(password, str):
            authenticated_user = authenticate(
                request,
                email = user.email,
                password=password,
            )

        if authenticated_user is None or not authenticated_user.is_active:
            return Response(
                {"detail": INVALID_CREDENTIALS_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        refresh = RefreshToken.for_user(authenticated_user)

        return Response(
            {
                "id": authenticated_user.id,
                "email": authenticated_user.email,
                "first_name": authenticated_user.first_name,
                "last_name": authenticated_user.last_name,
            },
            status=status.HTTP_200_OK,
            headers={
                ACCESS_TOKEN_HEADER: str(refresh.access_token),
                REFRESH_TOKEN_HEADER: str(refresh),
            },
        )

    @action(
        detail=False,
        methods=["post"],
        permission_classes=[AllowAny],
    )
    def register(self, request):
        serializer = RegisterSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        return Response(
            UserProfileSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=False,
        methods=["get", "patch"],
        permission_classes=[IsAuthenticated],
    )
    def me(self, request):
        user = request.user

        if request.method == "GET":
            serializer = UserProfileSerializer(user)

            return Response(
                serializer.data,
                status=status.HTTP_200_OK,
            )

        serializer = UserProfileSerializer(
            user,
            data=request.data,
            partial=True,
        )

        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class HeaderTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)

        if response.status_code == status.HTTP_200_OK:
            access_token = response.data["access"]

            response[ACCESS_TOKEN_HEADER] = access_token
            response.data = {}

        return response


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = (permissions.AllowAny,)
