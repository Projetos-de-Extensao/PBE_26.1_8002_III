"""
Observabilidade da API: logs estruturados, ID de requisição e tratamento de erros.

- Cada requisição recebe um `X-Request-ID` (reaproveitado se vier do proxy/front) e
  gera uma linha de log com método, rota, status, duração e usuário.
- Todos os logs carregam `request_id` e `user_id`, para rastrear um problema ponta a ponta.
- Dados pessoais (CPF, e-mail) e tokens são mascarados nas mensagens (LGPD).
- Erros inesperados viram uma resposta JSON com o `request_id`, sem expor detalhes internos.
"""
import contextvars
import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone

from django.http import JsonResponse

_request_id = contextvars.ContextVar("request_id", default="-")
_user_id = contextvars.ContextVar("user_id", default="-")

logger_requisicoes = logging.getLogger("ibintern.requests")
logger_erros = logging.getLogger("ibintern.errors")

# Rotas que não precisam de log de acesso (ruído).
_ROTAS_SILENCIOSAS = ("/static/", "/favicon.ico", "/saude/")


def get_request_id() -> str:
    return _request_id.get()


# ── Máscara de dados pessoais ────────────────────────────────────────────────

_PADROES_SENSIVEIS = [
    # JWT (três blocos base64url separados por ponto)
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+\b"), "[token]"),
    # CPF formatado ou só dígitos (11 dígitos isolados; CNPJ tem 14 e não casa)
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), "[cpf]"),
    (re.compile(r"(?<!\d)\d{11}(?!\d)"), "[cpf]"),
    # E-mail: mantém só o domínio
    (re.compile(r"\b[\w.+-]+@([\w-]+\.[\w.-]+)\b"), r"***@\1"),
]


def mascarar(texto: str) -> str:
    for padrao, substituto in _PADROES_SENSIVEIS:
        texto = padrao.sub(substituto, texto)
    return texto


class ContextoFilter(logging.Filter):
    """Anexa request_id/user_id a todo registro de log."""

    def filter(self, record):
        record.request_id = _request_id.get()
        record.user_id = _user_id.get()
        return True


class MascararDadosFilter(logging.Filter):
    """Mascara CPF, e-mail e tokens na mensagem final do log."""

    def filter(self, record):
        try:
            mensagem = record.getMessage()
        except Exception:  # pragma: no cover - mensagem malformada não pode derrubar o log
            return True
        mascarada = mascarar(mensagem)
        if mascarada != mensagem:
            record.msg = mascarada
            record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    """Uma linha JSON por evento (fácil de filtrar no Render, Docker ou qualquer coletor)."""

    _CAMPOS_PADRAO = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}

    def format(self, record):
        dados = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
        }
        # Campos extras passados via logger.info(..., extra={...})
        for chave, valor in vars(record).items():
            if chave not in self._CAMPOS_PADRAO and chave not in dados and not chave.startswith("_"):
                dados[chave] = valor
        if record.exc_info:
            dados["exc"] = self.formatException(record.exc_info)
        return json.dumps(dados, ensure_ascii=False, default=str)


# ── Middleware ───────────────────────────────────────────────────────────────

def _ip_cliente(request) -> str:
    encaminhado = request.META.get("HTTP_X_FORWARDED_FOR")
    if encaminhado:
        return encaminhado.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


class RequestLogMiddleware:
    """
    Gera/propaga o X-Request-ID e registra uma linha de log por requisição.
    O usuário é identificado pelo id interno (nunca por nome, e-mail ou CPF).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        recebido = request.headers.get("X-Request-ID", "")
        request_id = recebido if re.fullmatch(r"[\w-]{8,64}", recebido or "") else uuid.uuid4().hex
        request.request_id = request_id
        token_req = _request_id.set(request_id)
        token_user = _user_id.set("-")
        inicio = time.perf_counter()
        try:
            response = self.get_response(request)
        finally:
            duracao_ms = round((time.perf_counter() - inicio) * 1000, 1)
            _request_id.reset(token_req)
        response["X-Request-ID"] = request_id

        if not request.path.startswith(_ROTAS_SILENCIOSAS):
            # O JWT é autenticado dentro da view do DRF; o usuário fica disponível em request.user depois dela.
            usuario = getattr(request, "user", None)
            user_id = getattr(usuario, "pk", None) if getattr(usuario, "is_authenticated", False) else None
            nivel = logging.ERROR if response.status_code >= 500 else (
                logging.WARNING if response.status_code >= 400 else logging.INFO
            )
            token_req = _request_id.set(request_id)
            _user_id.set(str(user_id) if user_id else "-")
            logger_requisicoes.log(
                nivel,
                "%s %s %s %sms",
                request.method,
                request.path,
                response.status_code,
                duracao_ms,
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": duracao_ms,
                    "ip": _ip_cliente(request),
                },
            )
            _request_id.reset(token_req)
        _user_id.reset(token_user)
        return response


# ── Erros ────────────────────────────────────────────────────────────────────

MENSAGEM_ERRO_VALIDACAO = "Dados inválidos na requisição."
CODIGO_ERRO_VALIDACAO = "invalid_input"

_PADRAO_CONTROLE_LOG = re.compile(r"[\x00-\x1f\x7f]+")


def sanitizar_para_log(valor, limite: int = 120) -> str:
    """
    Remove quebras de linha/caracteres de controle (prevenção de Log Injection - CWE-117)
    e limita o tamanho (prevenção de Log Flooding - CWE-400).
    """
    texto = _PADRAO_CONTROLE_LOG.sub(" ", str(valor)).strip()
    if len(texto) > limite:
        return f"{texto[:limite]}..."
    return texto


def _extrair_user_id(request) -> str:
    usuario = getattr(request, "user", None)
    user_id = getattr(usuario, "pk", None) if getattr(usuario, "is_authenticated", False) else None
    return str(user_id) if user_id else "-"


def registrar_erro_validacao(campo: str, codigo: str, detalhe: str = "", request=None) -> None:
    """Registra internamente o motivo real de falha de validação/segurança sem expô-lo ao cliente."""
    campo_limpo = sanitizar_para_log(campo, 64)
    codigo_limpo = sanitizar_para_log(codigo, 64)
    detalhe_limpo = sanitizar_para_log(detalhe, 240)

    token_user = None
    if request is not None and _user_id.get() == "-":
        token_user = _user_id.set(_extrair_user_id(request))
    try:
        logger_erros.warning(
            "Validação rejeitada em '%s' [%s]%s",
            campo_limpo,
            codigo_limpo,
            f": {detalhe_limpo}" if detalhe_limpo else "",
            extra={
                "campo": campo_limpo,
                "codigo_validacao": codigo_limpo,
            },
        )
    finally:
        if token_user is not None:
            _user_id.reset(token_user)


def drf_exception_handler(exc, context):
    """
    Trata exceções da API ocultando detalhes internos de infraestrutura/filtros (CWE-209):
    - Erros 400 (ValidationError / ParseError) são registrados em log com o motivo real e
      retornam ao cliente apenas um envelope padronizado e genérico com `request_id`.
    - Erros 500 inesperados são registrados com stack trace e retornam mensagem genérica.
    """
    from rest_framework.exceptions import ParseError, ValidationError as DRFValidationError
    from rest_framework.views import exception_handler

    request = context.get("request")
    metodo = getattr(request, "method", "?")
    caminho = getattr(request, "path", "?")

    token_user = None
    if request is not None and _user_id.get() == "-":
        token_user = _user_id.set(_extrair_user_id(request))

    try:
        response = exception_handler(exc, context)
        if response is None:
            logger_erros.exception(
                "Erro não tratado em %s %s",
                metodo,
                caminho,
            )
            return JsonResponse(
                {
                    "detail": "Erro interno. Se o problema continuar, informe o código ao suporte.",
                    "request_id": get_request_id(),
                },
                status=500,
            )

        if isinstance(exc, (DRFValidationError, ParseError)) or response.status_code == 400:
            codigos = exc.get_codes() if hasattr(exc, "get_codes") else getattr(exc, "default_code", "bad_request")
            detalhe_interno = sanitizar_para_log(getattr(exc, "detail", response.data), limite=300)
            logger_erros.warning(
                "Requisição inválida (400) em %s %s [%s]: %s",
                metodo,
                caminho,
                type(exc).__name__,
                detalhe_interno,
                extra={
                    "method": metodo,
                    "path": caminho,
                    "status": response.status_code,
                    "error_type": type(exc).__name__,
                    "error_codes": codigos,
                },
            )
            view = context.get("view")
            if isinstance(exc, ParseError) or getattr(view, "ocultar_detalhes_validacao", False):
                response.data = {
                    "detail": MENSAGEM_ERRO_VALIDACAO,
                    "code": CODIGO_ERRO_VALIDACAO,
                    "request_id": get_request_id(),
                }

        return response
    finally:
        if token_user is not None:
            _user_id.reset(token_user)


def handler500(request, *args, **kwargs):
    """Erro 500 fora do DRF (ex.: admin): resposta JSON com o código para o suporte."""
    return JsonResponse(
        {
            "detail": "Erro interno. Se o problema continuar, informe o código ao suporte.",
            "request_id": getattr(request, "request_id", get_request_id()),
        },
        status=500,
    )
