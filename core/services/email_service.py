"""
Serviço de notificação por email.

Os e-mails só são enfileirados depois que a transação do banco é confirmada.

Delega o envio real para tasks Celery assíncronas,
garantindo que as views retornem imediatamente sem bloqueio.
"""


from core.transacoes import enfileirar


class EmailNotificationService:

    @staticmethod
    def notificar_novo_envio(email_destino, nome_aluno, nome_documento):
        """
        Notifica a secretaria/coordenação sobre um novo documento recebido.
        O envio é assíncrono via Celery.

        Args:
            email_destino: Email do destinatário (secretaria/coordenação).
            nome_aluno: Nome do aluno que enviou o documento.
            nome_documento: Tipo do documento (ex: 'Contrato de Estágio').
        """
        from core.email_tasks import enviar_email_novo_envio
        enfileirar(enviar_email_novo_envio, email_destino, nome_aluno, nome_documento)

    @staticmethod
    def notificar_avaliacao(email_destino, nome_aluno, status, observacoes=""):
        """
        Notifica o aluno sobre o resultado da avaliação do processo.
        O envio é assíncrono via Celery.

        Args:
            email_destino: Email do aluno.
            nome_aluno: Nome do aluno.
            status: Veredito da avaliação ('aprovado' ou 'reprovado').
            observacoes: Observações do avaliador (opcional).
        """
        from core.email_tasks import enviar_email_avaliacao
        enfileirar(
            enviar_email_avaliacao,
            email_destino, nome_aluno, str(status), observacoes
        )

    @staticmethod
    def notificar_grade_atualizada(email_destino, nome_aluno, matricula_aluno, grade_slots):
        """
        Notifica a secretaria sobre a atualização da grade horária do aluno.
        """
        from core.email_tasks import enviar_email_grade_atualizada
        enfileirar(
            enviar_email_grade_atualizada,
            email_destino, nome_aluno, matricula_aluno, grade_slots
        )
