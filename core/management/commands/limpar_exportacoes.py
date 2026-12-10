"""
Apaga do armazenamento os arquivos de exportações vencidas e marca como falha as que
ficaram presas na fila (ex.: worker reiniciado no meio do trabalho).

Agende para rodar periodicamente (ex.: Cron Job do Render a cada hora):
    python manage.py limpar_exportacoes
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.exportacoes import expirar
from core.models import Exportacao


class Command(BaseCommand):
    help = "Apaga os arquivos de exportações vencidas."

    def handle(self, *args, **options):
        """
        Executa a rotina periódica de manutenção das exportações (via `manage.py limpar_exportacoes`):
        remove do bucket os arquivos de exportações concluídas já vencidas e destrava pedidos que ficaram
        presos em `pendente` ou `processando` há mais de 2 horas (ex.: queda do worker), marcando-os como `falhou`.

        Recebe:
            *args, **options: Argumentos padrão do `BaseCommand` do Django.
        Retorna:
            None: Escreve na saída padrão o resumo de exportações expiradas e presas tratadas.
        """
        vencidas = Exportacao.objects.filter(
            status=Exportacao.Status.CONCLUIDA, expira_em__lte=timezone.now()
        )
        total = sum(1 for exportacao in vencidas.iterator() if expirar(exportacao))
        presas = Exportacao.objects.filter(
            status__in=[Exportacao.Status.PENDENTE, Exportacao.Status.PROCESSANDO],
            criado_em__lte=timezone.now() - timedelta(hours=2),
        ).update(status=Exportacao.Status.FALHOU, concluido_em=timezone.now())
        self.stdout.write(f"{total} exportação(ões) expirada(s); {presas} presa(s) marcada(s) como falha.")
