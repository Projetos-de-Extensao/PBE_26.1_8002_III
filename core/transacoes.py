"""
Disparo de tarefas assíncronas só depois que a transação do banco é confirmada.

Cada requisição roda em uma transação (ATOMIC_REQUESTS). Se uma tarefa (e-mail, IA)
fosse enfileirada no meio da requisição e a requisição falhasse depois, o e-mail sairia
para algo que nunca foi gravado — ou o worker leria um registro que ainda não existe.
"""
from django.conf import settings
from django.db import transaction


def ao_confirmar(funcao, *args, **kwargs):
    """Executa `funcao(*args, **kwargs)` depois do commit da transação atual."""
    if getattr(settings, "EXECUTAR_APOS_COMMIT_IMEDIATAMENTE", False):
        # Nos testes cada caso roda dentro de uma transação que nunca é confirmada.
        funcao(*args, **kwargs)
        return
    transaction.on_commit(lambda: funcao(*args, **kwargs), robust=True)


def enfileirar(task, *args, **kwargs):
    """Enfileira uma task do Celery depois do commit."""
    ao_confirmar(task.delay, *args, **kwargs)
