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
    return bool(getattr(settings, "STORAGE_BUCKET", ""))


@lru_cache(maxsize=1)
def _storage_para_links():
    """
    Storage usado só para assinar links. Quando a API fala com o bucket por um endereço
    interno (ex.: http://minio:9000 no Docker), o link precisa ser assinado com o endereço
    que o navegador enxerga (STORAGE_PUBLIC_ENDPOINT_URL).
    """
    publico = getattr(settings, "STORAGE_PUBLIC_ENDPOINT_URL", "")
    if not publico:
        return default_storage
    from storages.backends.s3 import S3Storage

    opcoes = dict(settings.STORAGES["default"].get("OPTIONS", {}))
    opcoes["endpoint_url"] = publico
    return S3Storage(**opcoes)


def _disposicao(nome_download: str, modo: str) -> str:
    tipo = "inline" if modo == "inline" else "attachment"
    # filename* (RFC 5987) aceita acentos no nome do arquivo.
    return f"{tipo}; filename*=UTF-8''{quote(nome_download)}"


def gerar_link(arquivo, nome_download: str, modo: str = "attachment", request=None) -> dict:
    """
    Gera um link temporário para `arquivo` (um FieldFile).

    `modo`: "attachment" (baixar) ou "inline" (abrir no navegador, ex.: pré-visualização).
    Retorna {"url": ..., "expira_em": ISO-8601}.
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
    View do modo local: entrega o arquivo de um link assinado e ainda válido.
    Não exige login (o próprio link é a credencial, como no S3) e expira em STORAGE_LINK_EXPIRA.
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
