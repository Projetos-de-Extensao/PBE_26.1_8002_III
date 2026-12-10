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
    """
    Extrai o IP real do cliente considerando a quantidade exata de proxies confiáveis (`settings.NUM_PROXIES`),
    impedindo que um atacante burle throttling, bloqueio do `django-axes` ou auditoria forjando `X-Forwarded-For`.

    Recebe:
        request (HttpRequest | None): Requisição HTTP da qual serão lidos `HTTP_X_FORWARDED_FOR` e `REMOTE_ADDR`.
    Retorna:
        str | None: Endereço IP confiável do cliente, ou `None` quando não houver requisição/IP disponível.
    """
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
