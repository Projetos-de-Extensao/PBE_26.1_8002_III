from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from drf_spectacular.utils import extend_schema
from core.models import Aluno, Coordenador, Secretaria

from .serializers import (
    LoginRequestSerializer,
    LoginResponseSerializer,
    PrimeiroAcessoRequestSerializer,
    MessageResponseSerializer,
    LogoutRequestSerializer,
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
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        # UC-01: Verificar se a conta está bloqueada pelo django-axes antes de autenticar
        from axes.utils import AxesProxyHandler
        if AxesProxyHandler.is_locked(request):
            return Response(
                {
                    "detail": "Conta bloqueada temporariamente após múltiplas tentativas incorretas. Tente novamente em 1 hora.",
                    "code": "account_locked",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response(
                {"detail": "Matrícula ou senha inválidos.", "code": "invalid_credentials"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        aluno = Aluno.objects.filter(pk=user.pk).only('is_ativo').first()
        if aluno is not None and not aluno.is_ativo:
            return Response(
                {"detail": "Cadastro de aluno inativo. Procure a Secretaria.", "code": "inactive_user"},
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.precisa_redefinir_senha:
            return Response(
                {
                    "detail": "Você precisa redefinir sua senha antes de continuar.",
                    "code": "primeiro_acesso",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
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
        serializer = PrimeiroAcessoRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data["username"]
        old_password = serializer.validated_data["old_password"]
        new_password = serializer.validated_data["new_password"]

        user = authenticate(request, username=username, password=old_password)
        if user is None:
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
            "role": role
        })
        return Response(serializer.data, status=status.HTTP_200_OK)