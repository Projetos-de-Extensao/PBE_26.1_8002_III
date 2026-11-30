"""
Indicadores agregados do dashboard (substitui os dashboards do Metabase).

Todos os números são calculados no banco, a partir dos dados da própria API,
e respeitam o escopo de quem consulta:

- Secretaria  → todos os alunos e processos.
- Coordenador → apenas alunos dos cursos da área que ele coordena.
"""
from datetime import date

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth

from core.enums import (
    Periodo,
    StatusContrato,
    StatusProcesso,
    StatusRelatorio,
    Unidade,
    Veredito,
)
from core.permissions import perfil_coordenador
from core.models import (
    Aluno,
    Curso,
    Contrato,
    HistoricoAvaliacaoContrato,
    HistoricoAvaliacaoRelatorio,
    Processo,
    Relatorio,
)

# Regra de negócio: o estágio obrigatório só pode ser feito a partir do 3º período.
PERIODO_MINIMO_ESTAGIO = Periodo.TERCEIRO

STATUS_CONTRATO_EM_FILA = [StatusContrato.PENDENTE, StatusContrato.EM_ANALISE_SECRETARIA]
STATUS_RELATORIO_EM_FILA = [
    StatusRelatorio.AGUARDANDO_VALIDACAO,
    StatusRelatorio.PENDENTE,
    StatusRelatorio.EM_ANALISE_COORDENACAO,
]


def _percentual(parte: int, total: int) -> float:
    return round(parte * 100 / total, 1) if total else 0.0


def _contagem_por_choices(queryset, campo: str, choices) -> list[dict]:
    """Conta registros por valor do campo, devolvendo todas as opções (inclusive zeradas)."""
    totais = dict(queryset.values_list(campo).annotate(total=Count('id')).order_by())
    return [
        {'status': valor, 'label': label, 'total': totais.get(valor, 0)}
        for valor, label in choices.choices
    ]


def _taxa_aprovacao(historico_qs) -> dict:
    vereditos = dict(historico_qs.values_list('veredito').annotate(total=Count('id')).order_by())
    aprovados = vereditos.get(Veredito.APROVADO, 0)
    reprovados = vereditos.get(Veredito.REPROVADO, 0)
    total = aprovados + reprovados
    return {
        'avaliacoes': total,
        'aprovados': aprovados,
        'reprovados': reprovados,
        'taxa_aprovacao': _percentual(aprovados, total),
    }


def _meses_recentes(hoje: date, quantidade: int) -> list[date]:
    """Primeiro dia de cada um dos últimos `quantidade` meses, do mais antigo ao atual."""
    meses = []
    ano, mes = hoje.year, hoje.month
    for _ in range(quantidade):
        meses.append(date(ano, mes, 1))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return list(reversed(meses))


def cursos_visiveis(user):
    """Cursos que o usuário pode filtrar: todos (Secretaria) ou os da sua área (Coordenação)."""
    cursos = Curso.objects.all()
    if hasattr(user, 'coordenador') and not hasattr(user, 'secretaria'):
        cursos = cursos.filter(areaId__coordenador=perfil_coordenador(user))
    return cursos.order_by('nome')


def calcular_indicadores(
    user,
    hoje: date | None = None,
    meses: int = 12,
    curso_id: int | None = None,
    unidade: str | None = None,
) -> dict:
    """
    Calcula os indicadores no escopo do usuário, opcionalmente filtrados por curso
    e unidade. Os filtros valem para todos os números (alunos, processos e documentos).
    """
    hoje = hoje or date.today()

    alunos = Aluno.objects.all()
    processos = Processo.objects.all()
    escopo = 'geral'

    if hasattr(user, 'coordenador') and not hasattr(user, 'secretaria'):
        escopo = 'area'
        alunos = alunos.filter(curso__areaId__coordenador=perfil_coordenador(user))
        processos = processos.filter(aluno__curso__areaId__coordenador=perfil_coordenador(user))

    if curso_id:
        alunos = alunos.filter(curso_id=curso_id)
        processos = processos.filter(aluno__curso_id=curso_id)
    if unidade:
        alunos = alunos.filter(unidade=unidade)
        processos = processos.filter(aluno__unidade=unidade)

    contratos = Contrato.objects.filter(processoId__in=processos)
    relatorios = Relatorio.objects.filter(processo_id__in=processos)

    # ── Alunos ───────────────────────────────────────────────────────────
    alunos_ativos = alunos.filter(is_ativo=True)
    elegiveis = alunos_ativos.filter(periodo__gte=PERIODO_MINIMO_ESTAGIO)
    estagiando = alunos_ativos.filter(aluno__status=StatusProcesso.EM_ANDAMENTO).distinct()

    total_elegiveis = elegiveis.count()
    # Só conta no percentual quem é elegível, para o numerador nunca passar do denominador.
    elegiveis_estagiando = elegiveis.filter(aluno__status=StatusProcesso.EM_ANDAMENTO).distinct().count()

    estagiando_por_periodo = dict(
        estagiando.values_list('periodo').annotate(total=Count('id', distinct=True)).order_by()
    )
    elegiveis_por_periodo = dict(
        elegiveis.values_list('periodo').annotate(total=Count('id')).order_by()
    )
    por_periodo = [
        {
            'periodo': valor,
            'alunos': elegiveis_por_periodo.get(valor, 0) if valor >= PERIODO_MINIMO_ESTAGIO else 0,
            'estagiando': estagiando_por_periodo.get(valor, 0),
        }
        for valor, _ in Periodo.choices
        if valor >= PERIODO_MINIMO_ESTAGIO or estagiando_por_periodo.get(valor)
    ]

    estagiando_por_unidade = dict(
        estagiando.values_list('unidade').annotate(total=Count('id', distinct=True)).order_by()
    )
    elegiveis_por_unidade = dict(
        elegiveis.values_list('unidade').annotate(total=Count('id')).order_by()
    )
    por_unidade = [
        {
            'unidade': valor,
            'label': label,
            'alunos': elegiveis_por_unidade.get(valor, 0),
            'estagiando': estagiando_por_unidade.get(valor, 0),
        }
        for valor, label in Unidade.choices
    ]

    por_curso = [
        {
            'curso': linha['curso__nome'],
            'alunos': linha['alunos'],
            'estagiando': linha['estagiando'],
            'percentual_estagiando': _percentual(linha['estagiando'], linha['alunos']),
        }
        for linha in elegiveis.values('curso__nome')
        .annotate(
            alunos=Count('id', distinct=True),
            estagiando=Count(
                'id', distinct=True, filter=Q(aluno__status=StatusProcesso.EM_ANDAMENTO)
            ),
        )
        .order_by('-alunos', 'curso__nome')
    ]

    # ── Processos ────────────────────────────────────────────────────────
    contagem_mensal = dict(
        processos.filter(data_criacao__gte=_meses_recentes(hoje, meses)[0])
        .annotate(mes=TruncMonth('data_criacao'))
        .values_list('mes')
        .annotate(total=Count('id'))
        .order_by()
    )
    # TruncMonth pode devolver date ou datetime dependendo do banco.
    contagem_mensal = {
        (m.date() if hasattr(m, 'date') and callable(m.date) else m): t
        for m, t in contagem_mensal.items()
    }
    processos_por_mes = [
        {'mes': m.strftime('%Y-%m'), 'total': contagem_mensal.get(m, 0)}
        for m in _meses_recentes(hoje, meses)
    ]

    top_empresas = [
        {'empresa': linha['nome_empresa'], 'total': linha['total']}
        for linha in processos.filter(status=StatusProcesso.EM_ANDAMENTO)
        .values('nome_empresa')
        .annotate(total=Count('id'))
        .order_by('-total', 'nome_empresa')[:5]
    ]

    # ── Contratos ────────────────────────────────────────────────────────
    duracoes = [
        (termino - inicio).days
        for inicio, termino in contratos.filter(
            status=StatusContrato.APROVADO,
            data_inicio__isnull=False,
            data_termino__isnull=False,
        ).values_list('data_inicio', 'data_termino')
        if termino > inicio
    ]
    duracao_media = round(sum(duracoes) / len(duracoes)) if duracoes else None

    return {
        'escopo': escopo,
        'gerado_em': hoje.isoformat(),
        'filtros': {
            'meses': meses,
            'curso': curso_id,
            'unidade': unidade,
            'cursos_disponiveis': [
                {'id': c.id, 'nome': c.nome} for c in cursos_visiveis(user)
            ],
            'unidades_disponiveis': [
                {'id': valor, 'nome': label} for valor, label in Unidade.choices
            ],
        },
        'alunos': {
            'total': alunos.count(),
            'ativos': alunos_ativos.count(),
            'elegiveis': total_elegiveis,
            'estagiando': estagiando.count(),
            'elegiveis_estagiando': elegiveis_estagiando,
            'percentual_estagiando': _percentual(elegiveis_estagiando, total_elegiveis),
            'periodo_minimo': int(PERIODO_MINIMO_ESTAGIO),
            'por_periodo': por_periodo,
            'por_unidade': por_unidade,
            'por_curso': por_curso,
        },
        'processos': {
            'total': processos.count(),
            'por_status': _contagem_por_choices(processos, 'status', StatusProcesso),
            'por_mes': processos_por_mes,
            'top_empresas': top_empresas,
        },
        'contratos': {
            'total': contratos.count(),
            'por_status': _contagem_por_choices(contratos, 'status', StatusContrato),
            'em_fila': contratos.filter(status__in=STATUS_CONTRATO_EM_FILA).count(),
            'com_conflito_grade': contratos.filter(conflito_grade=True).count(),
            'duracao_media_dias': duracao_media,
            'contratos_com_vigencia': len(duracoes),
            'avaliacoes': _taxa_aprovacao(
                HistoricoAvaliacaoContrato.objects.filter(contrato_id__in=contratos)
            ),
        },
        'relatorios': {
            'total': relatorios.count(),
            'por_status': _contagem_por_choices(relatorios, 'status', StatusRelatorio),
            'em_fila': relatorios.filter(status__in=STATUS_RELATORIO_EM_FILA).count(),
            'fora_do_prazo': relatorios.filter(fora_do_prazo=True).count(),
            'avaliacoes': _taxa_aprovacao(
                HistoricoAvaliacaoRelatorio.objects.filter(relatorio_id__in=relatorios)
            ),
        },
    }
