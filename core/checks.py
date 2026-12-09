"""Avisos de configuração de produção (aparecem em `manage.py check --deploy`)."""
from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def configuracao_de_producao(app_configs, **kwargs):
    avisos = []
    if settings.ADMIN_URL == "admin/":
        avisos.append(Warning(
            "O Django Admin está no caminho padrão /admin/.",
            hint="Defina ADMIN_URL com um caminho difícil de adivinhar.",
            id="ibintern.W001",
        ))
    if settings.CELERY_TASK_ALWAYS_EAGER:
        avisos.append(Warning(
            "Celery em modo síncrono: e-mails e exportações rodam dentro da requisição.",
            hint="Suba um worker (celery -A setup worker) e defina CELERY_TASK_ALWAYS_EAGER=False.",
            id="ibintern.W002",
        ))
    return avisos
