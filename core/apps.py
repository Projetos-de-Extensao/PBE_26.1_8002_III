from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = 'core'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        """
        Executado na inicialização da aplicação `core` para registrar os checks de deploy de produção,
        conectar os sinais de invalidação de cache dos indicadores e validar a configuração de e-mail.

        Recebe:
            Nada.
        Retorna:
            None.
        """
        from . import checks  # noqa: F401  (registra os avisos de produção)
        from .cache import conectar_sinais
        from .services.email_service import verificar_configuracao_email_startup
        conectar_sinais()
        verificar_configuracao_email_startup()
