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
    """
    Calcula um identificador curto (HMAC com `SECRET_KEY`) derivado do hash atual da senha do usuário.
    Gravado no claim `sv` do JWT para que qualquer troca ou redefinição de senha derrube todas as sessões ativas.

    Recebe:
        user (Usuario): Instância do usuário autenticado (usa `user.password`).
    Retorna:
        str: Assinatura hexadecimal de 16 caracteres representando a versão atual da senha.
    """
    return salted_hmac("ibintern.sessao", user.password).hexdigest()[:16]


def conta_liberada(user) -> bool:
    """
    Confere se o usuário continua autorizado a operar no sistema: precisa estar ativo no Django (`is_active`)
    e, caso seja um `Aluno`, também estar com `is_ativo=True` no cadastro acadêmico.

    Recebe:
        user (Usuario | None): Usuário dono da sessão/token.
    Retorna:
        bool: `True` se a conta estiver ativa e liberada; `False` se for nula ou estiver desativada.
    """
    if user is None or not user.is_active:
        return False
    from core.models import Aluno

    return not Aluno.objects.filter(pk=user.pk, is_ativo=False).exists()


def sessao_valida(user, token) -> bool:
    """
    Valida em tempo constante se um token JWT (access ou refresh) ainda corresponde à senha atual
    do usuário (claim `sv`) e se a conta dele permanece ativa no momento da requisição.

    Recebe:
        user (Usuario | None): Usuário identificado pelo token.
        token (Token | dict): Payload validado do JWT contendo os claims da sessão.
    Retorna:
        bool: `True` apenas quando o claim `sv` bate com a senha atual e `conta_liberada(user)` é verdadeiro.
    """
    versao = token.get(CLAIM)
    return bool(versao) and constant_time_compare(versao, versao_sessao(user)) and conta_liberada(user)


def emitir_tokens(user) -> RefreshToken:
    """
    Gera o par de tokens JWT (`refresh` e `access`) no login já carimbados com o claim `sv`
    da versão atual da sessão do usuário.

    Recebe:
        user (Usuario): Usuário recém-autenticado no login.
    Retorna:
        RefreshToken: Token de refresh do SimpleJWT (de onde também se extrai `refresh.access_token`).
    """
    refresh = RefreshToken.for_user(user)
    refresh[CLAIM] = versao_sessao(user)  # copiado também para o access token
    return refresh


class AutenticacaoJWT(JWTAuthentication):
    def get_user(self, validated_token):
        """
        Recupera o usuário a partir de um access token JWT em cada requisição autenticada da API
        e bloqueia imediatamente o acesso se a senha tiver mudado ou se o aluno tiver sido desativado.

        Recebe:
            validated_token (Token): Access token JWT já com assinatura e validade conferidas pelo SimpleJWT.
        Retorna:
            Usuario: Instância do usuário autenticado. Levanta `AuthenticationFailed` (401) se a sessão caiu.
        """
        user = super().get_user(validated_token)
        if not sessao_valida(user, validated_token):
            raise AuthenticationFailed("Sessão encerrada.", code="sessao_encerrada")
        return user


class RenovarTokenSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        """
        Valida o pedido de renovação de token (`POST /auth/refresh/`), garantindo que refresh tokens
        antigos não consigam gerar novos access tokens após troca de senha ou desativação do aluno.

        Recebe:
            attrs (dict): Dados enviados na requisição contendo a chave `"refresh"`.
        Retorna:
            dict: Novo `access` (e novo `refresh` rotacionado). Levanta `InvalidToken` (401) se a sessão foi invalidada.
        """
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
