from django.urls import path
from . import views
from .views import UploadContrato, AvaliarContratoAPIView, AvaliarRelatorioAPIView, UploadRelatorio, ReprovarContratoAPIView, DownloadContratoAPIView, AtualizarContratoAPIView, AtualizarRelatorioAPIView, MeuHistoricoAPIView
from .dashboard_views import DashboardIndicadoresAPIView
from .exportacao_views import ExportacaoDetalheAPIView, ExportacaoDownloadAPIView, ExportacoesAPIView

urlpatterns = [
    path('aluno/', views.AlunoAPIView.as_view()),
    path('aluno/grade/', views.AlunoGradeAPIView.as_view(), name='aluno_grade'),
    path('processo/', views.ProcessoAPIView.as_view()),
    path('processo/<int:id>/', views.ProcessoDetailAPIView.as_view()),
    path('processo/<int:id>/contrato/', UploadContrato.as_view(), name='upload_contrato'),
    path('processo/<int:id>/contrato/atualizar/', AtualizarContratoAPIView.as_view(), name='atualizar_contrato'),
    path('contrato/avaliar/', AvaliarContratoAPIView.as_view(), name='avaliar_contrato'),
    path('contrato/<int:id>/download/', DownloadContratoAPIView.as_view(), name='download_contrato'),
    path('processo/<int:id>/reprovar/', ReprovarContratoAPIView.as_view(), name='reprovar_contrato'),
    path('processo/<int:id>/relatorio/', UploadRelatorio.as_view(), name='upload_relatorio'),
    path('processo/<int:id>/relatorio/atualizar/', AtualizarRelatorioAPIView.as_view(), name='atualizar_relatorio'),
    path('relatorio/<int:id>/download/', views.DownloadRelatorioAPIView.as_view(), name='download_relatorio'),
    path('relatorio/avaliar/', AvaliarRelatorioAPIView.as_view(), name='avaliar_relatorio'),
    path('meu-historico/', MeuHistoricoAPIView.as_view(), name='meu_historico'),
    path('dashboard/indicadores/', DashboardIndicadoresAPIView.as_view(), name='dashboard_indicadores'),
    path('exportacoes/', ExportacoesAPIView.as_view(), name='exportacoes'),
    path('exportacoes/<uuid:id>/', ExportacaoDetalheAPIView.as_view(), name='exportacao_detalhe'),
    path('exportacoes/<uuid:id>/download/', ExportacaoDownloadAPIView.as_view(), name='exportacao_download'),
]
