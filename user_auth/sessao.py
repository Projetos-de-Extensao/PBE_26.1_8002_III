"""
Sessões (JWT) ligadas à senha e à situação da conta.

Cada token leva o claim `sv` ("versão da sessão"), derivado do hash da senha. Trocar ou
redefinir a senha muda o hash e invalida na hora todos os tokens já emitidos, inclusive
refresh tokens que já foram renovados. Aluno desativado (`is_ativo=False`) perde o acesso
na requisição seguinte, mesmo com token válido.
"""
from django.utils.crypto import constant_time_compare, salted_hmac
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

CLAIM = "sv"


def versao_sessao(user) -> str:
    return salted_hmac("ibintern.sessao", user.password).hexdigest()[:16]


def conta_liberada(user) -> bool:
    """Conta ativa no Django e, se for aluno, ativa no cadastro."""
    if user is None or not user.is_active:
        return False
    from core.models import Aluno

    return not Aluno.objects.filter(pk=user.pk, is_ativo=False).exists()


def sessao_valida(user, token) -> bool:
    versao = token.get(CLAIM)
    return bool(versao) and constant_time_compare(versao, versao_sessao(user)) and conta_liberada(user)


def emitir_tokens(user) -> RefreshToken:
    refresh = RefreshToken.for_user(user)
    refresh[CLAIM] = versao_sessao(user)  # copiado também para o access token
    return refresh


class AutenticacaoJWT(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if not sessao_valida(user, validated_token):
            raise AuthenticationFailed("Sessão encerrada.", code="sessao_encerrada")
        return user


class RenovarTokenSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        refresh = self.token_class(attrs["refresh"])
        from django.contrib.auth import get_user_model

        user = (
            get_user_model()
            .objects.filter(**{api_settings.USER_ID_FIELD: refresh.get(api_settings.USER_ID_CLAIM)})
            .first()
        )
        if not sessao_valida(user, refresh):
            raise InvalidToken("Sessão encerrada.")
        return super().validate(attrs)


# Documentação (Swagger): o esquema é o mesmo Bearer JWT do SimpleJWT.
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme  # noqa: E402


class AutenticacaoJWTScheme(SimpleJWTScheme):
    target_class = "user_auth.sessao.AutenticacaoJWT"
