"""
Serviço de notificação por email e controle de ativação (feature flag na env + banco).

Os e-mails só são ativados quando:
1. A feature flag de ambiente `EMAIL_ENABLED` está habilitada (`True`);
2. Todos os dados obrigatórios de configuração de e-mail estão preenchidos na env/settings;
3. A `FeatureFlag` `'email_enabled'` no banco de dados está ativa.

Caso qualquer condição falhe, o motivo exato (env ou feature flag) é registrado no log
e nenhum e-mail é enfileirado ou enviado.
"""
import logging

from django.conf import settings

from core.transacoes import enfileirar

logger = logging.getLogger(__name__)

EMAIL_FEATURE_FLAG_NAME = "email_enabled"


def obter_dados_email_faltando() -> list[str]:
    """
    Verifica se há dados obrigatórios de configuração de e-mail ausentes ou inválidos.
    Retorna a lista com os nomes das variáveis de ambiente faltantes.
    """
    faltando: list[str] = []

    if not str(getattr(settings, "EMAIL_BACKEND", "") or "").strip():
        faltando.append("EMAIL_BACKEND")

    if not str(getattr(settings, "EMAIL_HOST", "") or "").strip():
        faltando.append("EMAIL_HOST")

    porta = getattr(settings, "EMAIL_PORT", None)
    porta_valida = False
    if not isinstance(porta, bool) and porta is not None and str(porta).strip() != "":
        try:
            porta_valida = int(porta) > 0
        except (TypeError, ValueError):
            porta_valida = False
    if not porta_valida:
        faltando.append("EMAIL_PORT")

    if not str(getattr(settings, "EMAIL_HOST_USER", "") or "").strip():
        faltando.append("EMAIL_USER")

    if not str(getattr(settings, "EMAIL_HOST_PASSWORD", "") or "").strip():
        faltando.append("EMAIL_PASSWORD")

    if not str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or "").strip():
        faltando.append("DEFAULT_FROM_EMAIL")

    return faltando


def verificar_configuracao_email_startup(logar: bool = True) -> bool:
    """
    Valida a feature flag de ambiente (`EMAIL_ENABLED`) e os dados de configuração de e-mail
    sem acessar o banco de dados (seguro para chamada no startup / `AppConfig.ready()`).
    """
    env_flag_ativa = bool(getattr(settings, "EMAIL_ENABLED", False))
    faltando = obter_dados_email_faltando()

    if not env_flag_ativa and faltando:
        if logar:
            logger.warning(
                "O envio de e-mails não está ativado por causa de feature flag na env "
                "(EMAIL_ENABLED=False) e dados faltando na env (%s).",
                ", ".join(faltando),
            )
        return False

    if not env_flag_ativa:
        if logar:
            logger.warning(
                "O envio de e-mails não está ativado por causa de feature flag na env (EMAIL_ENABLED=False)."
            )
        return False

    if faltando:
        if logar:
            logger.warning(
                "O envio de e-mails não está ativado por causa de env: dados de configuração faltando (%s).",
                ", ".join(faltando),
            )
        return False

    return True


def email_esta_ativo(destinatario: str | None = None, logar: bool = True) -> bool:
    """
    Verifica se o envio de e-mails está ativo considerando:
    - Feature flag baseada na env (`EMAIL_ENABLED`)
    - Dados obrigatórios de e-mail na env (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASSWORD`, etc.)
    - Feature flag no banco de dados (`FeatureFlag` `'email_enabled'`)
    - Destinatário válido (quando informado)

    Se não estiver ativo, registra no log se o bloqueio ocorreu por causa de env ou de feature flag.
    """
    if not verificar_configuracao_email_startup(logar=logar):
        return False

    from core.models import FeatureFlag

    flag_name = getattr(settings, "EMAIL_FEATURE_FLAG_NAME", EMAIL_FEATURE_FLAG_NAME)
    if not FeatureFlag.objects.is_active(flag_name):
        if logar:
            logger.warning(
                "O envio de e-mails não está ativado por causa de feature flag no banco ('%s' desativada).",
                flag_name,
            )
        return False

    if destinatario is not None and not str(destinatario).strip():
        if logar:
            logger.warning(
                "O envio de e-mails não foi ativado para este disparo: dados do destinatário faltando."
            )
        return False

    return True


class EmailNotificationService:

    @staticmethod
    def is_email_enabled(destinatario: str | None = None, logar: bool = True) -> bool:
        """Retorna se o envio de e-mail está habilitado (env + dados + feature flag no banco)."""
        return email_esta_ativo(destinatario=destinatario, logar=logar)

    @staticmethod
    def notificar_novo_envio(email_destino, nome_aluno, nome_documento) -> bool:
        """
        Notifica a secretaria/coordenação sobre um novo documento recebido.
        O envio é assíncrono via Celery caso o e-mail esteja ativo.
        """
        if not email_esta_ativo(destinatario=email_destino):
            return False

        from core.email_tasks import enviar_email_novo_envio
        enfileirar(enviar_email_novo_envio, email_destino, nome_aluno, nome_documento)
        return True

    @staticmethod
    def notificar_avaliacao(email_destino, nome_aluno, status, observacoes="") -> bool:
        """
        Notifica o aluno sobre o resultado da avaliação do processo.
        O envio é assíncrono via Celery caso o e-mail esteja ativo.
        """
        if not email_esta_ativo(destinatario=email_destino):
            return False

        from core.email_tasks import enviar_email_avaliacao
        enfileirar(
            enviar_email_avaliacao,
            email_destino, nome_aluno, str(status), observacoes
        )
        return True

    @staticmethod
    def notificar_grade_atualizada(email_destino, nome_aluno, matricula_aluno, grade_slots) -> bool:
        """
        Notifica a secretaria sobre a atualização da grade horária do aluno.
        """
        if not email_esta_ativo(destinatario=email_destino):
            return False

        from core.email_tasks import enviar_email_grade_atualizada
        enfileirar(
            enviar_email_grade_atualizada,
            email_destino, nome_aluno, matricula_aluno, grade_slots
        )
        return True

    @staticmethod
    def notificar_redefinicao_senha(email_destino, nome, matricula, link) -> bool:
        """
        Notifica o usuário com o link de uso único para redefinição de senha.
        """
        if not email_esta_ativo(destinatario=email_destino):
            return False

        from core.email_tasks import enviar_email_redefinicao_senha
        enfileirar(
            enviar_email_redefinicao_senha,
            email_destino, nome, matricula, link
        )
        return True
