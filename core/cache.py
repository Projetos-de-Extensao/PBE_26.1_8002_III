"""
Cache da aplicação.

Os indicadores do dashboard são as consultas mais pesadas da API e tendem a ser abertos
por muitas pessoas ao mesmo tempo. Eles ficam em cache por `CACHE_TTL_INDICADORES`
segundos e são invalidados imediatamente quando qualquer dado de origem muda: cada
alteração incrementa uma "versão", e as chaves antigas simplesmente deixam de ser usadas.
"""
from django.core.cache import cache

CHAVE_VERSAO_INDICADORES = "indicadores:versao"


def versao_indicadores() -> int:
    versao = cache.get(CHAVE_VERSAO_INDICADORES)
    if versao is None:
        cache.add(CHAVE_VERSAO_INDICADORES, 1, timeout=None)
        versao = cache.get(CHAVE_VERSAO_INDICADORES, 1)
    return versao


def invalidar_indicadores(**kwargs):
    """Receiver de sinais: qualquer alteração nos dados de origem invalida o cache."""
    try:
        cache.incr(CHAVE_VERSAO_INDICADORES)
    except ValueError:
        cache.set(CHAVE_VERSAO_INDICADORES, 2, timeout=None)


def conectar_sinais():
    from django.db.models.signals import post_delete, post_save

    from .models import (
        Aluno, Contrato, Curso, HistoricoAvaliacaoContrato, HistoricoAvaliacaoRelatorio, Processo, Relatorio,
    )

    for model in (Aluno, Curso, Processo, Contrato, Relatorio, HistoricoAvaliacaoContrato, HistoricoAvaliacaoRelatorio):
        post_save.connect(invalidar_indicadores, sender=model, dispatch_uid=f"cache-indicadores-save-{model.__name__}")
        post_delete.connect(invalidar_indicadores, sender=model, dispatch_uid=f"cache-indicadores-del-{model.__name__}")
