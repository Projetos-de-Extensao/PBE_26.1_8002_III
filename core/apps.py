from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = 'core'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        from . import checks  # noqa: F401  (registra os avisos de produção)
        from .cache import conectar_sinais
        from .services.email_service import verificar_configuracao_email_startup
        conectar_sinais()
        verificar_configuracao_email_startup()
