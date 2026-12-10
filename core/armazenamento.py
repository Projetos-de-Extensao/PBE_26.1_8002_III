"""
Links temporários para baixar arquivos (contratos, relatórios e exportações).

A API não transmite os bytes dos PDFs. Ela devolve um link assinado e com validade curta:

- **Bucket S3** (produção, `STORAGE_BUCKET`): link pré-assinado do próprio bucket. O
  navegador baixa direto do bucket e nenhum processo da API fica ocupado com o download.
- **Disco local** (desenvolvimento): link assinado pela API (`/arquivos/<token>/`), servido
  por uma view simples. Só para uso local; em produção use o bucket.
"""
from datetime import timedelta
from functools import lru_cache
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_exempt

SALT_DOWNLOAD = "ibintern.download"


def armazenamento_remoto() -> bool:
    """
    Indica se a aplicação está configurada para salvar arquivos em um bucket S3 externo.
    Usada no fluxo de download para decidir entre gerar uma URL pré-assinada do S3 ou um link local da API.

    Recebe:
        Nada (consulta `settings.STORAGE_BUCKET`).
    Retorna:
        bool: `True` quando há bucket S3 configurado; `False` no modo de disco local.
    """
    return bool(getattr(settings, "STORAGE_BUCKET", ""))


@lru_cache(maxsize=1)
def _storage_para_links():
    """
    Devolve a instância de storage usada especificamente para assinar links de download no S3.
    Quando a API conversa com o bucket por uma rede interna (ex.: `http://s3:9000` no Docker),
    troca o endpoint pelo endereço público (`STORAGE_PUBLIC_ENDPOINT_URL`) para o navegador conseguir acessar.

    Recebe:
        Nada (lê `STORAGE_PUBLIC_ENDPOINT_URL` e `STORAGES['default']` das settings, com cache em memória).
    Retorna:
        Storage: `default_storage` ou uma instância `S3Storage` apontando para o endpoint público.
    """
    publico = getattr(settings, "STORAGE_PUBLIC_ENDPOINT_URL", "")
    if not publico:
        return default_storage
    from storages.backends.s3 import S3Storage

    opcoes = dict(settings.STORAGES["default"].get("OPTIONS", {}))
    opcoes["endpoint_url"] = publico
    return S3Storage(**opcoes)


def _disposicao(nome_download: str, modo: str) -> str:
    """
    Monta o cabeçalho HTTP `Content-Disposition` (padrão RFC 5987, compatível com acentos)
    embutido na URL pré-assinada do S3 para controlar se o navegador baixa ou exibe o PDF.

    Recebe:
        nome_download (str): Nome amigável sugerido para o arquivo (ex.: `contrato-12.pdf`).
        modo (str): `"inline"` para pré-visualização no navegador ou `"attachment"` para download.
    Retorna:
        str: Valor formatado do cabeçalho `Content-Disposition`.
    """
    tipo = "inline" if modo == "inline" else "attachment"
    # filename* (RFC 5987) aceita acentos no nome do arquivo.
    return f"{tipo}; filename*=UTF-8''{quote(nome_download)}"


def gerar_link(arquivo, nome_download: str, modo: str = "attachment", request=None) -> dict:
    """
    Gera um link temporário assinado para download ou visualização de contrato, relatório ou exportação,
    evitando que os processos da API precisem transmitir os bytes do arquivo em produção.

    Recebe:
        arquivo (FieldFile): Campo de arquivo do model (`Contrato.arquivo`, `Relatorio.arquivo` ou `Exportacao.arquivo`).
        nome_download (str): Nome do arquivo entregue ao cliente no momento do download.
        modo (str): `"attachment"` (força download) ou `"inline"` (abre no navegador/iframe).
        request (HttpRequest | None): Requisição atual, usada no modo local para montar URL absoluta.
    Retorna:
        dict: `{"url": str, "expira_em": str (ISO-8601)}`. Levanta `Http404` se `arquivo` estiver vazio.
    """
    if not arquivo:
        raise Http404
    expira = settings.STORAGE_LINK_EXPIRA
    expira_em = (timezone.now() + timedelta(seconds=expira)).isoformat()

    if armazenamento_remoto():
        url = _storage_para_links().url(
            arquivo.name,
            parameters={
                "ResponseContentDisposition": _disposicao(nome_download, modo),
                "ResponseContentType": "application/pdf" if nome_download.endswith(".pdf") else "application/octet-stream",
            },
            expire=expira,
        )
        return {"url": url, "expira_em": expira_em}

    token = signing.dumps(
        {"n": arquivo.name, "d": nome_download, "m": modo}, salt=SALT_DOWNLOAD, compress=True
    )
    caminho = reverse("arquivo_assinado", kwargs={"token": token})
    url = request.build_absolute_uri(caminho) if request is not None else caminho
    return {"url": url, "expira_em": expira_em}


# A pré-visualização do PDF no front usa <iframe>: a resposta precisa poder ser exibida nele.
@xframe_options_exempt
def servir_arquivo_assinado(request, token: str):
    """
    Entrega o arquivo correspondente a um token assinado pela própria API (usado apenas em desenvolvimento,
    sem bucket S3). Dispensa header JWT porque o token assinado já funciona como credencial temporária,
    e permite abertura em `<iframe>` para pré-visualização no front-end.

    Recebe:
        request (HttpRequest): Requisição HTTP `GET /arquivos/<token>/`.
        token (str): Token criptograficamente assinado por `gerar_link` contendo caminho, nome e modo.
    Retorna:
        FileResponse: Stream do arquivo com `Cache-Control: private, no-store`. Levanta `Http404` se o
        token for inválido/expirado ou se o arquivo não existir no storage local.
    """
    try:
        dados = signing.loads(token, salt=SALT_DOWNLOAD, max_age=settings.STORAGE_LINK_EXPIRA)
    except signing.BadSignature:
        raise Http404
    try:
        arquivo = default_storage.open(dados["n"], "rb")
    except (FileNotFoundError, OSError, KeyError):
        raise Http404
    resposta = FileResponse(arquivo, as_attachment=dados.get("m") != "inline", filename=dados.get("d"))
    resposta["Cache-Control"] = "private, no-store"
    return resposta
