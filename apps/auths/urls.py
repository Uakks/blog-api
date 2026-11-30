"""Routes for registration and JWT token authentication."""

from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.auths.views import RegisterView

from apps.auths.views import (
    HeaderTokenRefreshView,
    UserViewSet,
)

router = SimpleRouter(trailing_slash=False)

router.register(
    "users",
    UserViewSet,
    basename="users",
)


urlpatterns = [
    path("token/refresh", TokenRefreshView.as_view(), name="token_refresh"),
]

urlpatterns += router.urls
