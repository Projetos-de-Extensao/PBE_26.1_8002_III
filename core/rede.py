"""
IP real do cliente atrás de proxy.

O cabeçalho X-Forwarded-For pode ser escrito por qualquer um; só os itens acrescentados
pelos proxies da nossa infraestrutura são confiáveis. Com NUM_PROXIES=N, o IP do cliente é
o N-ésimo item a partir do fim (o que o proxy mais externo viu). Com 0, vale REMOTE_ADDR.

O mesmo critério é usado no throttling (DRF), no bloqueio de login (axes), na auditoria
e nos logs, para que ninguém escape dos limites trocando o cabeçalho.
"""
from django.conf import settings


def ip_do_cliente(request) -> str | None:
    if request is None:
        return None
    meta = getattr(request, "META", {})
    proxies = getattr(settings, "NUM_PROXIES", 0)
    encaminhado = meta.get("HTTP_X_FORWARDED_FOR", "")
    if proxies and encaminhado:
        itens = [i.strip() for i in encaminhado.split(",") if i.strip()]
        if itens:
            return itens[-min(proxies, len(itens))]
    return meta.get("REMOTE_ADDR") or None
