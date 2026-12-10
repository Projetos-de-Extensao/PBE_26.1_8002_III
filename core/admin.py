from django.contrib import admin
from .models import (
    Aluno, Coordenador, Secretaria, Area, Curso,
    Processo, Contrato, Relatorio,
    HistoricoAvaliacaoRelatorio, HistoricoAvaliacaoContrato,
    FeatureFlag, EmailLog, RegistroAuditoria, Exportacao
)

# Register your models here.
admin.site.register(Coordenador)
admin.site.register(Secretaria)
admin.site.register(Area)
admin.site.register(Curso)
admin.site.register(Processo)
admin.site.register(Contrato)
admin.site.register(Relatorio)
admin.site.register(HistoricoAvaliacaoRelatorio)
admin.site.register(HistoricoAvaliacaoContrato)

class AlunoAdmin(admin.ModelAdmin):
    list_display = ('nome', 'matricula', 'cpf_mascarado', 'curso', 'periodo', 'is_ativo')
    list_filter = ('is_ativo', 'curso', 'unidade', 'periodo')
    search_fields = ('nome', 'matricula')
    exclude = ('password',)

    @admin.display(description="CPF")
    def cpf_mascarado(self, obj):
        # LGPD: a listagem não precisa exibir o CPF completo.
        return f"***.***.{obj.cpf[-5:]}" if obj.cpf else ""

admin.site.register(Aluno, AlunoAdmin)


class FeatureFlagAdmin(admin.ModelAdmin):
    list_display = ['name', 'is_enabled', 'updated_at', 'updated_by']
    readonly_fields = ['updated_at', 'updated_by']

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


admin.site.register(FeatureFlag, FeatureFlagAdmin)


class EmailLogAdmin(admin.ModelAdmin):
    list_display = ['assunto', 'destinatario', 'status', 'tentativas', 'criado_em', 'enviado_em']
    list_filter = ['status', 'criado_em']
    search_fields = ['destinatario', 'assunto']
    readonly_fields = [
        'destinatario', 'assunto', 'corpo_texto', 'corpo_html',
        'status', 'tentativas', 'erro', 'celery_task_id',
        'criado_em', 'enviado_em',
    ]
    ordering = ['-criado_em']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(EmailLog, EmailLogAdmin)


class RegistroAuditoriaAdmin(admin.ModelAdmin):
    """Trilha de auditoria: somente leitura."""
    list_display = ['criado_em', 'acao', 'usuario', 'recurso', 'recurso_id', 'ip']
    list_filter = ['acao', 'criado_em']
    search_fields = ['usuario__matricula', 'recurso_id', 'request_id']
    readonly_fields = [f.name for f in RegistroAuditoria._meta.fields]
    date_hierarchy = 'criado_em'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(RegistroAuditoria, RegistroAuditoriaAdmin)


class ExportacaoAdmin(admin.ModelAdmin):
    list_display = ['criado_em', 'tipo', 'status', 'solicitante', 'total_itens', 'expira_em']
    list_filter = ['tipo', 'status']
    readonly_fields = [f.name for f in Exportacao._meta.fields]

    def has_add_permission(self, request):
        """
        Impede a criação manual de pedidos de exportação pelo Django Admin, pois toda exportação
        precisa passar pelas validações de escopo, cotas e enfileiramento da API (`POST /exportacoes/`).

        Recebe:
            request (HttpRequest): Requisição atual no painel administrativo.
        Retorna:
            bool: Sempre `False`.
        """
        return False


admin.site.register(Exportacao, ExportacaoAdmin)
