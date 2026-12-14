import os

from celery import Celery

from setup.infraestrutura import invocado_via_cli_celery, validar_infraestrutura_obrigatoria

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'setup.settings')

if invocado_via_cli_celery():
    validar_infraestrutura_obrigatoria(contexto="Celery")

# Instância do Celery. Responsável por gerenciar as filas de tarefas em background
# (como processamento de PDF via IA e envio de emails), melhorando o tempo de resposta da API.
app = Celery('setup')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
# - namespace='CELERY' means all celery-related configuration keys
#   should have a `CELERY_` prefix.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()



# ── Logs das tasks ───────────────────────────────────────────────────────────
# Cada task usa o próprio id como request_id nos logs, para rastrear a execução.
from celery.signals import beat_init, task_failure, task_prerun, task_retry, worker_init  # noqa: E402
import logging  # noqa: E402

_logger_tasks = logging.getLogger("ibintern.tasks")


@worker_init.connect
@beat_init.connect
def _validar_infra_worker(**kwargs):
    """Impede a subida do worker ou do beat do Celery sem toda a infraestrutura definida na env."""
    validar_infraestrutura_obrigatoria(contexto="Celery Worker")


@task_prerun.connect
def _definir_contexto_task(task_id=None, task=None, **kwargs):
    from core.observability import _request_id, _user_id
    _request_id.set(f"task-{task_id}")
    _user_id.set("-")
    _logger_tasks.info("task iniciada %s", getattr(task, "name", "?"), extra={"task": getattr(task, "name", "?")})


@task_retry.connect
def _logar_retry(request=None, reason=None, **kwargs):
    _logger_tasks.warning("task será reexecutada %s: %s", getattr(request, "task", "?"), reason)


@task_failure.connect
def _logar_falha(task_id=None, exception=None, sender=None, **kwargs):
    _logger_tasks.error(
        "task falhou %s: %s", getattr(sender, "name", "?"), exception,
        extra={"task": getattr(sender, "name", "?")},
    )
