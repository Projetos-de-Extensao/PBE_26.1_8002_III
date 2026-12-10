"""
Respostas de erro padronizadas e sem detalhes (segurança).

A API não revela, nas respostas de erro, se um registro existe, se está duplicado, qual
campo falhou ou por que um acesso foi negado. Isso dificulta enumerar alunos, matrículas,
CPFs e processos. Toda resposta 4xx é reescrita para:

| Situação                                   | Status | Corpo                                   |
|--------------------------------------------|--------|-----------------------------------------|
| Dados inválidos (validação, formato, tamanho) | 400 | {"detail": "Requisição inválida."}      |
| Sem sessão ou sessão expirada              | 401    | {"detail": "Não autenticado."}          |
| Não existe **ou** sem permissão (403 → 404) | 404   | {"detail": "Não encontrado."}           |
| Método não permitido (405 → 404)           | 404    | {"detail": "Não encontrado."}           |
| Conflito de estado                         | 409    | {"detail": "Conflito."}                 |
| Limite de requisições                      | 429    | {"detail": "Muitas requisições..."}     |

Exceções: alguns fluxos de conta precisam de um código para o front saber o que mostrar
(ex.: "primeiro_acesso"). Esses códigos estão em CODIGOS_PERMITIDOS e não carregam dados
de outros usuários. O detalhe original continua no log do servidor (com request_id).
"""
import json
import logging

from django.conf import settings
from django.http import JsonResponse

from core.observability import mascarar

logger = logging.getLogger("ibintern.respostas")

MENSAGENS = {
    400: "Requisição inválida.",
    401: "Não autenticado.",
    404: "Não encontrado.",
    409: "Conflito.",
    429: "Muitas requisições. Tente novamente mais tarde.",
}

# Status que viram outro antes de responder.
CONVERSOES = {
    403: 404,  # sem permissão: não confirma que o recurso existe
    405: 404,
    406: 400,
    413: 400,
    415: 400,
    422: 400,
}

# Códigos de fluxo de conta que o front precisa receber (mensagens próprias, sem dados).
CODIGOS_PERMITIDOS = {
    "invalid_credentials",   # login/primeiro acesso: matrícula ou senha inválidos
    "primeiro_acesso",       # precisa criar a senha definitiva
    "account_locked",        # bloqueio temporário por tentativas
    "weak_password",         # a senha nova não atende às regras
    "link_invalido",         # link de redefinição inválido ou expirado
    "termos_recusados",      # aceite dos termos é obrigatório
}


def _corpo_json(response):
    """
    Lê com segurança o conteúdo JSON de uma resposta HTTP de erro para verificar se há um
    código de fluxo permitido (`code`) antes do middleware reescrever a mensagem ao cliente.

    Recebe:
        response (HttpResponse): Resposta original produzida pela view ou pelo DRF.
    Retorna:
        dict | list | None: Objeto JSON decodificado, ou `None` se a resposta não for JSON válido.
    """
    if "application/json" not in response.get("Content-Type", ""):
        return None
    try:
        return json.loads(response.content or b"{}")
    except (ValueError, TypeError):
        return None


def _resumo_para_log(corpo) -> dict:
    """
    Extrai apenas os nomes dos campos que falharam na validação e o `code` da resposta original
    para registrar no log técnico, descartando os valores enviados (que podem conter CPF, senha ou e-mail).

    Recebe:
        corpo (Any): Corpo JSON decodificado da resposta de erro original.
    Retorna:
        dict: `{"campos": list[str], "code": str | None}`, ou `{}` se o corpo não for um dicionário.
    """
    if isinstance(corpo, dict):
        return {"campos": sorted(k for k in corpo.keys() if k not in ("detail", "code")), "code": corpo.get("code")}
    return {}


class RespostasSegurasMiddleware:
    def __init__(self, get_response):
        """
        Inicializa o middleware de padronização de erros 4xx e guarda o prefixo do Django Admin
        (cujas páginas HTML não devem ser convertidas em JSON).

        Recebe:
            get_response (Callable): Próximo middleware ou view do pipeline do Django.
        Retorna:
            None.
        """
        self.get_response = get_response
        self.prefixo_admin = "/" + getattr(settings, "ADMIN_URL", "admin/").lstrip("/")

    def __call__(self, request):
        """
        Intercepta todas as respostas 4xx da API para impedir enumeração de dados e vazamento de regras
        internas: converte 403/405 em 404 (não revela se o recurso existe) e substitui detalhes de validação
        por mensagens genéricas, preservando apenas códigos de fluxo de conta em `CODIGOS_PERMITIDOS`
        e o cabeçalho `Retry-After` em respostas 429, enquanto registra o motivo real no log do servidor.

        Recebe:
            request (HttpRequest): Requisição HTTP processada.
        Retorna:
            HttpResponse: Resposta original (para 2xx/3xx/5xx, Admin e `/static/`) ou `JsonResponse` padronizada.
        """
        response = self.get_response(request)
        status = response.status_code
        if status < 400 or status >= 500:
            return response  # 5xx já é genérica (core.observability)
        if request.path.startswith((self.prefixo_admin, "/static/")):
            return response  # telas do Django Admin (HTML)

        original = _corpo_json(response)
        novo_status = CONVERSOES.get(status, status)
        if novo_status not in MENSAGENS:
            novo_status = 400

        corpo = {"detail": MENSAGENS[novo_status]}
        codigo = original.get("code") if isinstance(original, dict) else None
        if codigo in CODIGOS_PERMITIDOS:
            corpo = {"detail": original.get("detail") or MENSAGENS[novo_status], "code": codigo}

        if status != novo_status or corpo != original:
            logger.info(
                "resposta %s padronizada para %s em %s %s",
                status, novo_status, request.method, mascarar(request.path),
                extra={"status_original": status, **_resumo_para_log(original)},
            )

        nova = JsonResponse(corpo, status=novo_status)
        nova.data = corpo  # mesmo atributo do Response do DRF (usado pelo cliente de testes)
        if novo_status == 429 and response.get("Retry-After"):
            nova["Retry-After"] = response["Retry-After"]
        return nova
