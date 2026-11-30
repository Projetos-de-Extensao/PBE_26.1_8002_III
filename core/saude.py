"""Verificação de saúde da API, usada pelo balanceador/Render e pelo CI."""
import logging

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger("ibintern.saude")


def saude(request):
    """
    GET /saude/ → 200 se banco e cache respondem; 503 caso contrário.
    Não exige login e não expõe detalhes internos.
    """
    verificacoes = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        verificacoes["banco"] = "ok"
    except Exception:
        logger.exception("Falha na verificação de saúde do banco")
        verificacoes["banco"] = "falha"
    try:
        cache.set("saude:ping", "1", timeout=10)
        verificacoes["cache"] = "ok" if cache.get("saude:ping") == "1" else "falha"
    except Exception:
        logger.exception("Falha na verificação de saúde do cache")
        verificacoes["cache"] = "falha"

    saudavel = all(v == "ok" for v in verificacoes.values())
    return JsonResponse(
        {"status": "ok" if saudavel else "falha", **verificacoes},
        status=200 if saudavel else 503,
    )
