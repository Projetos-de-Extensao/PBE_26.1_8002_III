"""
Exportação dos dados pessoais do titular (LGPD, art. 18, II e V).

Monta um JSON com tudo o que o sistema guarda sobre o usuário logado:
cadastro, perfil, processos, documentos enviados, avaliações e histórico de acessos.
Senha e tokens nunca são incluídos.
"""
from django.conf import settings
from django.utils import timezone

from core.models import Aluno, Coordenador, HistoricoAvaliacaoContrato, HistoricoAvaliacaoRelatorio, Processo, Secretaria


def _data(valor):
    return valor.isoformat() if valor else None


def _cadastro(usuario):
    return {
        "nome": usuario.nome,
        "matricula": usuario.matricula,
        "email": usuario.email,
        "unidade": usuario.unidade,
        "aceite_termos": usuario.aceite_lgpd,
        "aceite_termos_em": _data(usuario.aceite_lgpd_em),
        "versao_termos_aceita": usuario.versao_termos_aceita,
        "ultimo_login": _data(usuario.last_login),
        "cadastrado_em": _data(usuario.date_joined),
    }


def _processos_do_aluno(aluno):
    processos = (
        Processo.objects.filter(aluno=aluno)
        .prefetch_related("contrato_set__historicoavaliacaocontrato_set", "relatorio_set__historicoavaliacaorelatorio_set")
        .order_by("id")
    )
    resultado = []
    for p in processos:
        resultado.append({
            "id": p.id,
            "empresa": p.nome_empresa,
            "status": p.status,
            "criado_em": _data(p.data_criacao),
            "contratos": [
                {
                    "id": c.id,
                    "enviado_em": _data(c.data_upload),
                    "status": c.status,
                    "empresa": c.nome_empresa,
                    "cnpj_empresa": c.cnpj_empresa,
                    "inicio": _data(c.data_inicio),
                    "termino": _data(c.data_termino),
                    "apolice_seguro": c.apolice_seguro,
                    "avaliacoes": [
                        {"data": _data(h.data_avaliacao), "veredito": h.veredito,
                         "observacoes": h.observacoes, "justificativa": h.justificativa}
                        for h in c.historicoavaliacaocontrato_set.all()
                    ],
                }
                for c in p.contrato_set.all()
            ],
            "relatorios": [
                {
                    "id": r.id,
                    "enviado_em": _data(r.data_upload),
                    "status": r.status,
                    "form": r.form,
                    "fora_do_prazo": r.fora_do_prazo,
                    "avaliacoes": [
                        {"data": _data(h.data_avaliacao), "veredito": h.veredito, "nota": h.nota,
                         "observacoes": h.observacoes, "justificativa": h.justificativa}
                        for h in r.historicoavaliacaorelatorio_set.all()
                    ],
                }
                for r in p.relatorio_set.all()
            ],
        })
    return resultado


def exportar_dados_do_titular(usuario) -> dict:
    dados = {
        "gerado_em": timezone.now().isoformat(),
        "versao_termos_vigente": settings.LGPD_VERSAO_TERMOS,
        "cadastro": _cadastro(usuario),
    }

    aluno = Aluno.objects.filter(pk=usuario.pk).select_related("curso").first()
    if aluno:
        dados["perfil"] = "aluno"
        dados["dados_academicos"] = {
            "cpf": aluno.cpf,
            "curso": aluno.curso.nome,
            "periodo": aluno.periodo,
            "ativo": aluno.is_ativo,
            "pcd": aluno.is_pcd,
            "grade_horaria": [{"dia": h.dia, "turno": h.turno} for h in aluno.grade.all().order_by("id")],
        }
        dados["processos"] = _processos_do_aluno(aluno)
    elif Secretaria.objects.filter(pk=usuario.pk).exists():
        dados["perfil"] = "secretaria"
        dados["avaliacoes_realizadas"] = HistoricoAvaliacaoContrato.objects.filter(avaliador_id=usuario.pk).count()
    elif Coordenador.objects.filter(pk=usuario.pk).exists():
        dados["perfil"] = "coordenador"
        dados["avaliacoes_realizadas"] = HistoricoAvaliacaoRelatorio.objects.filter(avaliador_id=usuario.pk).count()

    dados["historico_de_acessos"] = [
        {"data": _data(r.criado_em), "acao": r.get_acao_display()}
        for r in usuario.registros_auditoria.all()[:200]
    ]
    return dados
