from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.throttling import ScopedRateThrottle
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.signals import user_logged_in
from .sessao import conta_liberada, emitir_tokens
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from django.contrib.auth import get_user_model
from django.conf import settings
from django.utils import timezone
from core import auditoria
from core.transacoes import enfileirar
from core.models import Aluno, Coordenador, Secretaria, RegistroAuditoria

from .serializers import (
    LoginRequestSerializer,
    LoginResponseSerializer,
    PrimeiroAcessoRequestSerializer,
    MessageResponseSerializer,
    LogoutRequestSerializer,
    AceiteTermosRequestSerializer,
    EsqueciSenhaRequestSerializer,
    RedefinirSenhaRequestSerializer,
    UserMeSerializer,
)

class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Login",
        description="Autentica com matrícula e senha. Retorna tokens JWT. Bloqueia após 5 tentativas incorretas consecutivas.",
        request=LoginRequestSerializer,
        responses={200: LoginResponseSerializer},
    )
    def post(self, request):
        """
        Autentica o usuário por matrícula e senha (`POST /auth/login/`), verificando bloqueio por tentativas
        no `django-axes`, ocultando a diferença entre aluno inativo e senha incorreta (ambos 401), exigindo
        troca de senha no primeiro acesso (400 `primeiro_acesso`) e emitindo JWTs vinculados à versão da senha.

        Recebe:
            request (Request): Corpo JSON com `username` (matrícula) e `password`.
        Retorna:
            Response: `200` com `access` e `refresh`, `400` se exigir primeiro acesso, `401` para credenciais
            inválidas/conta inativa, ou `429` se a combinação matrícula+IP estiver bloqueada.
        """
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        # UC-01: Verificar se a conta está bloqueada pelo django-axes antes de autenticar
        # As credenciais precisam ser informadas: sem elas o axes considera só o IP, e
        # 5 erros de UMA pessoa bloqueariam o login de todos na mesma rede (ex.: campus).
        from axes.utils import AxesProxyHandler
        if AxesProxyHandler.is_locked(request, credentials={"username": username}):
            return Response(
                {
                    "detail": "Conta bloqueada temporariamente após múltiplas tentativas incorretas. Tente novamente em 1 hora.",
                    "code": "account_locked",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = authenticate(request, username=username, password=password)
        if user is None:
            auditoria.registrar(
                request, RegistroAuditoria.Acao.LOGIN_FALHOU,
                usuario=get_user_model().objects.filter(matricula=username).first(),
            )
            return Response(
                {"detail": "Matrícula ou senha inválidos.", "code": "invalid_credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        aluno = Aluno.objects.filter(pk=user.pk).only('is_ativo').first()
        if aluno is not None and not aluno.is_ativo:
            # Mesma resposta de credenciais inválidas: não revela que a conta existe.
            return Response(
                {"detail": "Matrícula ou senha inválidos.", "code": "invalid_credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.precisa_redefinir_senha:
            return Response(
                {
                    "detail": "Você precisa redefinir sua senha antes de continuar.",
                    "code": "primeiro_acesso",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        refresh = emitir_tokens(user)
        # Atualiza last_login e zera o contador de tentativas erradas do axes.
        user_logged_in.send(sender=user.__class__, request=request, user=user)
        auditoria.registrar(request, RegistroAuditoria.Acao.LOGIN, usuario=user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_200_OK,
        )


class PrimeiroAcessoAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Primeiro acesso — redefinição de senha",
        description=(
            "Troca a senha temporária pela senha definitiva. "
            "Após isso, `precisa_redefinir_senha` é marcado como False "
            "e o usuário pode fazer login normalmente."
        ),
        request=PrimeiroAcessoRequestSerializer,
        responses={200: MessageResponseSerializer},
    )
    def post(self, request):
        """
        Conclui o fluxo de primeiro acesso (`POST /auth/primeiro-acesso/`), permitindo apenas a contas ativas
        que ainda estejam com `precisa_redefinir_senha=True` trocar a senha temporária por uma definitiva
        validada pela política de senhas do Django.

        Recebe:
            request (Request): Corpo JSON com `username`, `old_password` (temporária) e `new_password`.
        Retorna:
            Response: `200` confirmando a troca, `400` (`weak_password`) se a nova senha for fraca,
            ou `401` (`invalid_credentials`) se as credenciais não conferirem, a conta estiver inativa ou já ativada.
        """
        serializer = PrimeiroAcessoRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        old_password = serializer.validated_data["old_password"]
        new_password = serializer.validated_data["new_password"]

        user = authenticate(request, username=username, password=old_password)
        # Só vale para quem ainda está com a senha temporária e tem a conta ativa.
        if user is None or not user.precisa_redefinir_senha or not conta_liberada(user):
            return Response(
                {"detail": "Matrícula ou senha temporária inválidos.", "code": "invalid_credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            validate_password(new_password, user=user)
        except DjangoValidationError as erro:
            return Response(
                {"detail": " ".join(erro.messages), "new_password": erro.messages, "code": "weak_password"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.precisa_redefinir_senha = False
        user.save(update_fields=["password", "precisa_redefinir_senha"])
        auditoria.registrar(request, RegistroAuditoria.Acao.SENHA_DEFINIDA, usuario=user)

        return Response(
            {"detail": "Senha redefinida com sucesso. Faça login para continuar."},
            status=status.HTTP_200_OK,
        )


class LogoutAPIView(APIView):
    """Invalida o refresh token (blacklist). O próprio refresh token é a credencial."""
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Logout",
        description="Invalida o refresh token. Requer `refresh` no body.",
        request=LogoutRequestSerializer,
        responses={204: None},
    )
    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"detail": "Token de refresh não informado.", "code": "missing_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            auditoria.registrar(
                request, RegistroAuditoria.Acao.LOGOUT,
                usuario=get_user_model().objects.filter(pk=token.get("user_id")).first(),
            )
        except Exception:
            return Response(
                {"detail": "Token inválido ou já expirado.", "code": "invalid_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

def _buscar_usuario_dominio(user):
    if not user:
        return None
    if hasattr(user, 'cpf'):
        return user
    try:
        return user.aluno
    except Exception:
        pass
    try:
        return user.secretaria
    except Exception:
        pass
    try:
        return user.coordenador
    except Exception:
        pass
    return user

class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Dados do Usuário Logado",
        description="Retorna os dados do usuário autenticado e o seu papel (role).",
        responses={200: UserMeSerializer},
    )
    def get(self, request):
        usuario_dominio = _buscar_usuario_dominio(request.user)
        if not usuario_dominio:
            return Response(
                {"detail": "Usuário não encontrado.", "code": "user_not_found"},
                status=status.HTTP_404_NOT_FOUND
            )

        role = "DESCONHECIDO"
        if isinstance(usuario_dominio, Aluno):
            role = "ALUNO"
        elif isinstance(usuario_dominio, Secretaria):
            role = "SECRETARIA"
        elif isinstance(usuario_dominio, Coordenador):
            role = "COORDENADOR"

        serializer = UserMeSerializer({
            "id": usuario_dominio.id,
            "nome": usuario_dominio.nome,
            "email": usuario_dominio.email,
            "matricula": usuario_dominio.matricula,
            "role": role,
            "aceite_lgpd": _termos_aceitos(request.user),
            "aceite_lgpd_em": request.user.aceite_lgpd_em,
            "versao_termos": settings.LGPD_VERSAO_TERMOS,
        })
        return Response(serializer.data, status=status.HTTP_200_OK)


def _termos_aceitos(user) -> bool:
    """O aceite só vale para a versão vigente dos termos."""
    return bool(user.aceite_lgpd and user.versao_termos_aceita == settings.LGPD_VERSAO_TERMOS)


class AceiteTermosAPIView(APIView):
    """Registra o aceite dos Termos de Uso e da Política de Privacidade (LGPD, art. 7º e 8º)."""
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Aceitar termos de uso e política de privacidade",
        request=AceiteTermosRequestSerializer,
        responses={200: MessageResponseSerializer},
    )
    def post(self, request):
        serializer = AceiteTermosRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not serializer.validated_data["aceito"]:
            return Response(
                {"detail": "É preciso aceitar os termos para usar o sistema.", "code": "termos_recusados"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = request.user
        user.aceite_lgpd = True
        user.aceite_lgpd_em = timezone.now()
        user.versao_termos_aceita = settings.LGPD_VERSAO_TERMOS
        user.save(update_fields=["aceite_lgpd", "aceite_lgpd_em", "versao_termos_aceita"])
        auditoria.registrar(
            request, RegistroAuditoria.Acao.TERMOS_ACEITOS, versao=settings.LGPD_VERSAO_TERMOS,
        )
        return Response({"detail": "Termos aceitos."}, status=status.HTTP_200_OK)


class MeusDadosAPIView(APIView):
    """
    Direito de acesso e portabilidade do titular (LGPD, art. 18, II e V):
    devolve, em JSON, todos os dados pessoais que o sistema guarda sobre o usuário logado.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Exportar meus dados (LGPD)", responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        from core.services.meus_dados import exportar_dados_do_titular

        dados = exportar_dados_do_titular(request.user)
        auditoria.registrar(request, RegistroAuditoria.Acao.DADOS_EXPORTADOS)
        response = Response(dados, status=status.HTTP_200_OK)
        response["Content-Disposition"] = 'attachment; filename="meus-dados-ibintern.json"'
        return response


# ── Recuperação de senha ─────────────────────────────────────────────────────

MENSAGEM_ESQUECI_SENHA = (
    "Se a matrícula estiver cadastrada, enviamos um link para o e-mail institucional "
    "associado a ela. O link vale por 1 hora."
)


class EsqueciSenhaAPIView(APIView):
    """
    Envia por e-mail um link de uso único para criar uma nova senha.
    A resposta é sempre a mesma, exista ou não a matrícula (não revela quem tem conta).
    """
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "recuperar_senha"

    @extend_schema(
        summary="Esqueci minha senha",
        request=EsqueciSenhaRequestSerializer,
        responses={200: MessageResponseSerializer},
    )
    def post(self, request):
        serializer = EsqueciSenhaRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        matricula = serializer.validated_data["matricula"].strip()

        user = get_user_model().objects.filter(matricula=matricula, is_active=True).first()
        aluno_inativo = user is not None and Aluno.objects.filter(pk=user.pk, is_ativo=False).exists()
        if user is not None and user.email and not aluno_inativo:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/redefinir-senha?uid={uid}&token={token}"
            from core.services.email_service import EmailNotificationService
            EmailNotificationService.notificar_redefinicao_senha(
                email_destino=user.email,
                nome=user.nome,
                matricula=user.matricula,
                link=link,
            )
            auditoria.registrar(request, RegistroAuditoria.Acao.SENHA_RECUPERACAO_SOLICITADA, usuario=user)

        return Response({"detail": MENSAGEM_ESQUECI_SENHA}, status=status.HTTP_200_OK)


class RedefinirSenhaAPIView(APIView):
    """Define a nova senha a partir do link recebido por e-mail."""
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "recuperar_senha"

    @extend_schema(
        summary="Redefinir senha com o link do e-mail",
        request=RedefinirSenhaRequestSerializer,
        responses={200: MessageResponseSerializer},
    )
    def post(self, request):
        """
        Redefine a senha a partir do link temporário enviado por e-mail (`POST /auth/redefinir-senha/`).
        Ao atualizar o hash da senha, invalida automaticamente tanto o próprio link de recuperação quanto
        todos os tokens JWT abertos em outros dispositivos (via claim `sv`), além de limpar bloqueios do `axes`.

        Recebe:
            request (Request): Corpo JSON com `uid` (base64), `token` de recuperação e `new_password`.
        Retorna:
            Response: `200` ao salvar a nova senha, ou `400` com `code="link_invalido"` / `code="weak_password"`.
        """
        serializer = RedefinirSenhaRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dados = serializer.validated_data

        link_invalido = Response(
            {
                "detail": "Este link é inválido ou expirou. Peça um novo em “Esqueci minha senha”.",
                "code": "link_invalido",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
        try:
            pk = force_str(urlsafe_base64_decode(dados["uid"]))
            user = get_user_model().objects.get(pk=pk, is_active=True)
        except (TypeError, ValueError, OverflowError, get_user_model().DoesNotExist):
            return link_invalido
        if not default_token_generator.check_token(user, dados["token"]):
            return link_invalido

        try:
            validate_password(dados["new_password"], user=user)
        except DjangoValidationError as erro:
            return Response(
                {"detail": " ".join(erro.messages), "new_password": erro.messages, "code": "weak_password"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Trocar a senha invalida o token (ele depende do hash da senha): o link não pode ser reutilizado.
        user.set_password(dados["new_password"])
        user.precisa_redefinir_senha = False
        user.save(update_fields=["password", "precisa_redefinir_senha"])

        # As sessões abertas em outros dispositivos caem sozinhas: os tokens levam a
        # "versão da sessão", derivada do hash da senha (user_auth/sessao.py).

        # Libera um eventual bloqueio por tentativas de login erradas.
        from axes.utils import reset as axes_reset
        axes_reset(username=user.matricula)

        auditoria.registrar(request, RegistroAuditoria.Acao.SENHA_REDEFINIDA, usuario=user)
        return Response(
            {"detail": "Senha alterada. Entre com a nova senha."},
            status=status.HTTP_200_OK,
        )
