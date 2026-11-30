from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    AceiteTermosAPIView,
    LoginAPIView,
    LogoutAPIView,
    MeAPIView,
    MeusDadosAPIView,
    EsqueciSenhaAPIView,
    RedefinirSenhaAPIView,
    PrimeiroAcessoAPIView,
)

urlpatterns = [
    path("login/", LoginAPIView.as_view(), name="login"),
    path("primeiro-acesso/", PrimeiroAcessoAPIView.as_view(), name="primeiro-acesso"),
    path("logout/", LogoutAPIView.as_view(), name="logout"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("me/", MeAPIView.as_view(), name="user-me"),
    path("aceite-termos/", AceiteTermosAPIView.as_view(), name="aceite-termos"),
    path("meus-dados/", MeusDadosAPIView.as_view(), name="meus-dados"),
    path("esqueci-senha/", EsqueciSenhaAPIView.as_view(), name="esqueci-senha"),
    path("redefinir-senha/", RedefinirSenhaAPIView.as_view(), name="redefinir-senha"),
]