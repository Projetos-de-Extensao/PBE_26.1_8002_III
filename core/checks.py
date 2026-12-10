"""Avisos de configuração de produção (aparecem em `manage.py check --deploy`)."""
from django.conf import settings
from django.core.checks import Tags, Warning, register


@register(Tags.security, deploy=True)
def configuracao_de_producao(app_configs, **kwargs):
    """
    Verificação executada em `python manage.py check --deploy` para alertar sobre riscos operacionais
    antes do deploy em produção: Django Admin exposto no caminho padrão `/admin/` (`ibintern.W001`)
    e Celery em modo síncrono sem worker separado (`ibintern.W002`).

    Recebe:
        app_configs: Lista de apps inspecionadas pelo framework de checks do Django (ou `None` para todas).
        **kwargs: Parâmetros adicionais repassados pelo executor de checks do Django.
    Retorna:
        list[Warning]: Lista de avisos de segurança/configuração encontrados (vazia se tudo estiver seguro).
    """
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
