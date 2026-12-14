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


# ── Saúde completa (monitoramento) ───────────────────────────────────────────
# /saude/ fica leve (banco e cache) porque o balanceador consulta a todo momento e reinicia a
# API se falhar. /saude/completa/ confere também a fila, o worker, e o bucket: é a
# rota para o monitor de disponibilidade (UptimeRobot, Better Stack...) avisar a equipe.

CHAVE_CACHE_COMPLETA = "saude:completa"
CACHE_COMPLETA_SEGUNDOS = 30


def _verificar(nome, funcao, resultados):
    """
    Executa uma verificação isolada e registra "ok"/"falha"/"desligado" sem deixar a exceção escapar.

    Recebe:
        nome (str): Nome do componente (aparece na resposta).
        funcao (Callable[[], str]): Função que devolve "ok", "desligado" ou levanta exceção.
        resultados (dict): Dicionário onde o resultado é gravado.
    Retorna:
        None.
    """
    try:
        resultados[nome] = funcao()
    except Exception:
        logger.exception("Falha na verificação de saúde: %s", nome)
        resultados[nome] = "falha"


def _banco():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return "ok"


def _cache():
    cache.set("saude:ping", "1", timeout=10)
    return "ok" if cache.get("saude:ping") == "1" else "falha"


def _fila():
    from django.conf import settings

    if settings.CELERY_TASK_ALWAYS_EAGER:
        return "desligado"
    from setup.celery import app

    with app.connection_for_write() as conexao:
        conexao.ensure_connection(max_retries=1, timeout=3)
    return "ok"


def _worker():
    from django.conf import settings

    if settings.CELERY_TASK_ALWAYS_EAGER:
        return "desligado"
    from setup.celery import app

    return "ok" if app.control.ping(timeout=2) else "falha"


def _armazenamento():
    from core.armazenamento import armazenamento_remoto
    from django.core.files.storage import default_storage

    if not armazenamento_remoto():
        return "desligado"
    default_storage.exists("saude/ping")  # HEAD no bucket: falha se credencial ou rede estiverem erradas
    return "ok"


def saude_completa(request):
    """
    GET /saude/completa/ → 200 se todos os componentes configurados respondem; 503 se algum falhar.
    Mostra só "ok", "falha" ou "desligado" por componente, sem detalhes internos. O resultado fica
    30 s em cache para a rota não virar alvo de sobrecarga.

    Recebe:
        request (HttpRequest): Requisição HTTP (sem login).
    Retorna:
        JsonResponse: Situação de banco, cache, fila, worker e armazenamento.
    """
    resultados = None
    try:
        resultados = cache.get(CHAVE_CACHE_COMPLETA)
    except Exception:
        pass
    if resultados is None:
        resultados = {}
        for nome, funcao in (
            ("banco", _banco),
            ("cache", _cache),
            ("fila", _fila),
            ("worker", _worker),
            ("armazenamento", _armazenamento),
        ):
            _verificar(nome, funcao, resultados)
        try:
            cache.set(CHAVE_CACHE_COMPLETA, resultados, timeout=CACHE_COMPLETA_SEGUNDOS)
        except Exception:
            pass

    saudavel = all(v in ("ok", "desligado") for v in resultados.values())
    return JsonResponse(
        {"status": "ok" if saudavel else "falha", **resultados},
        status=200 if saudavel else 503,
    )
