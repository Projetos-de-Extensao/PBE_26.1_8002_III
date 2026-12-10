from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from . import auditoria
from .armazenamento import gerar_link
from .enums import StatusProcesso, Unidade
from .exportacoes import expirar, gerar_exportacao
from .models import Exportacao, RegistroAuditoria
from .permissions import IsCoordenador, IsSecretaria
from .services.indicadores import cursos_visiveis
from .transacoes import enfileirar

def _max_em_andamento() -> int:
    # Pedidos em andamento por pessoa: evita que alguém encha a fila do worker.
    return int(getattr(settings, "EXPORTACAO_MAX_EM_ANDAMENTO", 3))


def _max_por_dia() -> int:
    # Cota diária por pessoa (cada pedido pode gerar um ZIP grande e ocupa o worker).
    return int(getattr(settings, "EXPORTACAO_MAX_POR_DIA", 10))


class PedidoExportacaoSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=Exportacao.Tipo.choices)
    status = serializers.ChoiceField(choices=StatusProcesso.choices, required=False)
    curso = serializers.IntegerField(required=False, min_value=1)
    unidade = serializers.ChoiceField(choices=Unidade.choices, required=False)


def _representar(exportacao: Exportacao, request) -> dict:
    expirar(exportacao)
    dados = {
        "id": str(exportacao.id),
        "tipo": exportacao.tipo,
        "tipo_label": exportacao.get_tipo_display(),
        "status": exportacao.status,
        "status_label": exportacao.get_status_display(),
        "filtros": exportacao.filtros,
        "total_itens": exportacao.total_itens,
        "criado_em": exportacao.criado_em,
        "concluido_em": exportacao.concluido_em,
        "expira_em": exportacao.expira_em,
    }
    return dados


class ExportacaoRespostaSerializer(serializers.Serializer):
    """Formato da resposta (só para a documentação da API)."""
    id = serializers.UUIDField()
    tipo = serializers.CharField()
    tipo_label = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    filtros = serializers.DictField()
    total_itens = serializers.IntegerField()
    criado_em = serializers.DateTimeField()
    concluido_em = serializers.DateTimeField(allow_null=True)
    expira_em = serializers.DateTimeField(allow_null=True)


class ExportacoesAPIView(APIView):
    """
    Pedidos de exportação (Secretaria e Coordenação).
    - POST: registra o pedido e responde 202; o arquivo é gerado em segundo plano.
    - GET: as últimas exportações do próprio usuário.
    """
    permission_classes = [IsSecretaria | IsCoordenador]

    @extend_schema(summary="Minhas exportações", responses={200: ExportacaoRespostaSerializer(many=True)})
    def get(self, request):
        exportacoes = Exportacao.objects.filter(solicitante=request.user)[:20]
        return Response([_representar(e, request) for e in exportacoes])

    @extend_schema(
        summary="Pedir exportação",
        request=PedidoExportacaoSerializer,
        responses={202: ExportacaoRespostaSerializer},
    )
    def post(self, request):
        serializer = PedidoExportacaoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dados = dict(serializer.validated_data)
        tipo = dados.pop("tipo")

        coordenacao = hasattr(request.user, "coordenador") and not hasattr(request.user, "secretaria")
        # A Coordenação não baixa contratos (regra já aplicada ao download individual).
        if coordenacao and tipo == Exportacao.Tipo.CONTRATOS:
            raise Http404
        if dados.get("curso") and not cursos_visiveis(request.user).filter(pk=dados["curso"]).exists():
            raise ValidationError({"curso": "inválido"})

        em_andamento = Exportacao.objects.filter(
            solicitante=request.user,
            status__in=[Exportacao.Status.PENDENTE, Exportacao.Status.PROCESSANDO],
        ).count()
        hoje = Exportacao.objects.filter(
            solicitante=request.user, criado_em__gte=timezone.now() - timedelta(days=1)
        ).count()
        if em_andamento >= _max_em_andamento() or hoje >= _max_por_dia():
            return Response({"detail": "Conflito."}, status=status.HTTP_409_CONFLICT)

        exportacao = Exportacao.objects.create(solicitante=request.user, tipo=tipo, filtros=dados)
        auditoria.registrar(
            request, RegistroAuditoria.Acao.EXPORTACAO_SOLICITADA, exportacao, tipo=tipo, filtros=dados
        )
        enfileirar(gerar_exportacao, str(exportacao.id))
        exportacao.refresh_from_db()
        return Response(_representar(exportacao, request), status=status.HTTP_202_ACCEPTED)


class ExportacaoDetalheAPIView(APIView):
    """Status de uma exportação do próprio usuário."""
    permission_classes = [IsSecretaria | IsCoordenador]

    @extend_schema(summary="Status da exportação", responses={200: ExportacaoRespostaSerializer})
    def get(self, request, id):
        exportacao = Exportacao.objects.filter(pk=id, solicitante=request.user).first()
        if exportacao is None:
            raise Http404
        return Response(_representar(exportacao, request))


class ExportacaoDownloadAPIView(APIView):
    """Link temporário para baixar uma exportação pronta."""
    permission_classes = [IsSecretaria | IsCoordenador]

    @extend_schema(
        summary="Link para baixar a exportação",
        responses={200: inline_serializer(
            name="LinkExportacao",
            fields={"url": serializers.CharField(), "expira_em": serializers.DateTimeField()},
        )},
    )
    def get(self, request, id):
        exportacao = Exportacao.objects.filter(pk=id, solicitante=request.user).first()
        if exportacao is None or expirar(exportacao) or exportacao.status != Exportacao.Status.CONCLUIDA:
            raise Http404
        extensao = "csv" if exportacao.tipo == Exportacao.Tipo.PROCESSOS_CSV else "zip"
        nome = f"ibintern-{exportacao.tipo}-{exportacao.concluido_em:%Y%m%d-%H%M}.{extensao}"
        link = gerar_link(exportacao.arquivo, nome, request=request)
        auditoria.registrar(request, RegistroAuditoria.Acao.EXPORTACAO_BAIXADA, exportacao)
        return Response(link)
