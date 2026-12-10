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
    # Token de link assinado de download (vale como credencial enquanto não expira)
    (re.compile(r"/arquivos/[^/\s]+/"), "/arquivos/[token]/"),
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
        """
        Serializa um evento de log em uma única linha JSON estruturada, aplicando máscara de dados
        pessoais (CPF, e-mail, JWT e tokens de download) tanto nos campos extras quanto nos tracebacks.

        Recebe:
            record (logging.LogRecord): Registro de log emitido pela aplicação, DRF ou Celery.
        Retorna:
            str: Linha JSON pronta para stdout ou arquivo rotacionado.
        """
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
                dados[chave] = mascarar(valor) if isinstance(valor, str) else valor
        if record.exc_info:
            # Tracebacks podem trazer dados (ex.: "Key (cpf)=(...)" de um IntegrityError).
            dados["exc"] = mascarar(self.formatException(record.exc_info))
        return json.dumps(dados, ensure_ascii=False, default=str)


# ── Middleware ───────────────────────────────────────────────────────────────

def _ip_cliente(request) -> str:
    """
    Recupera o IP confiável do cliente para os logs de acesso HTTP usando a regra centralizada
    de `NUM_PROXIES` em `core.rede.ip_do_cliente`.

    Recebe:
        request (HttpRequest): Requisição HTTP registrada pelo middleware de log.
    Retorna:
        str: Endereço IP do cliente ou string vazia `""` quando indisponível.
    """
    from .rede import ip_do_cliente

    return ip_do_cliente(request) or ""


class RequestLogMiddleware:
    """
    Gera/propaga o X-Request-ID e registra uma linha de log por requisição.
    O usuário é identificado pelo id interno (nunca por nome, e-mail ou CPF).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        """
        Atribui ou propaga o cabeçalho `X-Request-ID` no contexto da requisição, mede a latência total
        e emite o log estruturado de acesso com o caminho mascarado (ocultando tokens de `/arquivos/<token>/`)
        e o ID interno do usuário autenticado.

        Recebe:
            request (HttpRequest): Requisição HTTP recebida.
        Retorna:
            HttpResponse: Resposta processada acrescida do cabeçalho `X-Request-ID`.
        """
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
            caminho = mascarar(request.path)
            logger_requisicoes.log(
                nivel,
                "%s %s %s %sms",
                request.method,
                caminho,
                response.status_code,
                duracao_ms,
                extra={
                    "method": request.method,
                    "path": caminho,
                    "status": response.status_code,
                    "duration_ms": duracao_ms,
                    "ip": _ip_cliente(request),
                },
            )
            _request_id.reset(token_req)
        _user_id.reset(token_user)
        return response


# ── Erros ────────────────────────────────────────────────────────────────────

def drf_exception_handler(exc, context):
    """Usa o handler padrão do DRF e registra erros inesperados com o request_id."""
    from rest_framework.views import exception_handler

    response = exception_handler(exc, context)
    if response is None:
        request = context.get("request")
        logger_erros.exception(
            "Erro não tratado em %s %s",
            getattr(request, "method", "?"),
            getattr(request, "path", "?"),
        )
        return JsonResponse(
            {
                "detail": "Erro interno. Se o problema continuar, informe o código ao suporte.",
                "request_id": get_request_id(),
            },
            status=500,
        )
    return response


def handler500(request, *args, **kwargs):
    """Erro 500 fora do DRF (ex.: admin): resposta JSON com o código para o suporte."""
    return JsonResponse(
        {
            "detail": "Erro interno. Se o problema continuar, informe o código ao suporte.",
            "request_id": getattr(request, "request_id", get_request_id()),
        },
        status=500,
    )
