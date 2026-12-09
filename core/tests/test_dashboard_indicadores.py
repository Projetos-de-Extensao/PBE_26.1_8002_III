from datetime import date

import pytest
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from core.enums import (
    Periodo,
    StatusContrato,
    StatusProcesso,
    StatusRelatorio,
    Unidade,
    Veredito,
)
from core.models import (
    Aluno,
    Area,
    Contrato,
    Coordenador,
    Curso,
    HistoricoAvaliacaoContrato,
    Processo,
    Relatorio,
)
from core.services.indicadores import calcular_indicadores

URL = reverse('dashboard_indicadores')


def _cliente(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _aluno(curso, matricula, cpf, periodo, unidade=Unidade.BOTAFOGO, ativo=True):
    return Aluno.objects.create(
        matricula=matricula,
        nome=f"Aluno {matricula}",
        email=f"{matricula}@alunos.ibmec.edu.br",
        password=make_password("senha"),
        cpf=cpf,
        is_ativo=ativo,
        unidade=unidade,
        periodo=periodo,
        curso=curso,
    )


def _processo(aluno, coordenador, secretaria, status, empresa="Empresa X", criado=None):
    return Processo.objects.create(
        nome_empresa=empresa,
        status=status,
        aluno=aluno,
        coordenacao=coordenador,
        secretaria=secretaria,
        data_criacao=criado or date(2026, 11, 10),
    )


def _contrato(processo, status, inicio=None, termino=None):
    return Contrato.objects.create(
        arquivo=SimpleUploadedFile("c.pdf", b"%PDF-1.4", content_type="application/pdf"),
        processoId=processo,
        status=status,
        data_inicio=inicio,
        data_termino=termino,
    )


@pytest.fixture
def cenario(aluno, coordenador, secretaria, curso):
    """
    Área "Exatas" (coordenador da fixture):
      - aluno (3º, Botafogo) com processo em andamento + contrato aprovado de 183 dias
      - aluno_b (5º, Barra) com processo em andamento + contrato aprovado de 365 dias
      - aluno_c (4º) sem processo
      - aluno_d (1º) sem processo → não elegível
      - aluno_e (6º) inativo → fora do denominador
    Área "Humanas" (outro coordenador):
      - aluno_h (3º) com processo em andamento → não aparece para o coordenador de Exatas
    """
    aluno_b = _aluno(curso, "20260002", "52998224725", Periodo.QUINTO, Unidade.BARRA)
    _aluno(curso, "20260003", "11144477735", Periodo.QUARTO)
    _aluno(curso, "20260004", "39053344705", Periodo.PRIMEIRO)
    _aluno(curso, "20260005", "15350946056", Periodo.SEXTO, ativo=False)

    p1 = _processo(aluno, coordenador, secretaria, StatusProcesso.EM_ANDAMENTO, "Empresa X")
    p2 = _processo(aluno_b, coordenador, secretaria, StatusProcesso.EM_ANDAMENTO, "Empresa X")
    _processo(aluno_b, coordenador, secretaria, StatusProcesso.REPROVADO, "Empresa Y",
              criado=date(2026, 9, 1))

    c1 = _contrato(p1, StatusContrato.APROVADO, date(2026, 6, 1), date(2026, 12, 1))
    _contrato(p2, StatusContrato.APROVADO, date(2026, 1, 1), date(2027, 1, 1))
    _contrato(p2, StatusContrato.PENDENTE)
    HistoricoAvaliacaoContrato.objects.create(
        observacoes="ok", veredito=Veredito.APROVADO, avaliador=secretaria, contrato_id=c1,
    )
    Relatorio.objects.create(processo_id=p1, status=StatusRelatorio.EM_ANALISE_COORDENACAO,
                             fora_do_prazo=True)

    outro_coord = Coordenador.objects.create(
        matricula="COORD0002", nome="Outro Coord", email="outro@ibmec.edu.br",
        password=make_password("x"), unidade=Unidade.BARRA,
    )
    curso_h = Curso.objects.create(
        nome="Direito", areaId=Area.objects.create(nome="Humanas", coordenador=outro_coord)
    )
    aluno_h = _aluno(curso_h, "20269999", "86288366757", Periodo.TERCEIRO)
    _processo(aluno_h, outro_coord, secretaria, StatusProcesso.EM_ANDAMENTO, "Empresa Z")
    return {'outro_coord': outro_coord}


@pytest.mark.django_db
class TestPermissoes:
    def test_aluno_recebe_404(self, aluno):
        assert _cliente(aluno).get(URL).status_code == 404  # sem permissão responde como "não encontrado"

    def test_anonimo_recebe_401(self):
        assert APIClient().get(URL).status_code == 401

    def test_secretaria_recebe_200(self, secretaria):
        resp = _cliente(secretaria).get(URL)
        assert resp.status_code == 200
        assert resp.data['escopo'] == 'geral'

    def test_coordenador_recebe_200_com_escopo_da_area(self, coordenador, area):
        resp = _cliente(coordenador).get(URL)
        assert resp.status_code == 200
        assert resp.data['escopo'] == 'area'

    @pytest.mark.parametrize('meses', ['0', '25', 'abc'])
    def test_parametro_meses_invalido_retorna_400(self, secretaria, meses):
        resp = _cliente(secretaria).get(URL, {'meses': meses})
        assert resp.status_code == 400


@pytest.mark.django_db
class TestIndicadores:
    def test_coordenador_ve_apenas_sua_area(self, cenario, coordenador):
        dados = calcular_indicadores(coordenador, hoje=date(2026, 11, 30))
        alunos = dados['alunos']

        assert alunos['total'] == 5
        assert alunos['ativos'] == 4
        assert alunos['elegiveis'] == 3          # 3º, 4º e 5º ativos
        assert alunos['estagiando'] == 2
        assert alunos['percentual_estagiando'] == 66.7
        assert dados['processos']['total'] == 3
        assert [e['empresa'] for e in dados['processos']['top_empresas']] == ['Empresa X']

    def test_secretaria_ve_todas_as_areas(self, cenario, secretaria):
        dados = calcular_indicadores(secretaria, hoje=date(2026, 11, 30))
        assert dados['alunos']['estagiando'] == 3
        assert dados['processos']['total'] == 4
        cursos = {c['curso']: c for c in dados['alunos']['por_curso']}
        assert cursos['Direito'] == {
            'curso': 'Direito', 'alunos': 1, 'estagiando': 1, 'percentual_estagiando': 100.0,
        }

    def test_distribuicoes(self, cenario, coordenador):
        dados = calcular_indicadores(coordenador, hoje=date(2026, 11, 30))

        por_periodo = {p['periodo']: p for p in dados['alunos']['por_periodo']}
        assert por_periodo[3]['estagiando'] == 1
        assert por_periodo[5]['estagiando'] == 1
        assert por_periodo[4] == {'periodo': 4, 'alunos': 1, 'estagiando': 0}
        assert 1 not in por_periodo  # ninguém do 1º período estagiando

        por_unidade = {u['unidade']: u['estagiando'] for u in dados['alunos']['por_unidade']}
        assert por_unidade == {'barra': 1, 'botafogo': 1}

        status = {s['status']: s['total'] for s in dados['processos']['por_status']}
        assert status['em_andamento'] == 2
        assert status['reprovado'] == 1
        assert status['cancelado'] == 0

    def test_contratos_e_relatorios(self, cenario, coordenador):
        dados = calcular_indicadores(coordenador, hoje=date(2026, 11, 30))
        contratos = dados['contratos']

        assert contratos['total'] == 3
        assert contratos['em_fila'] == 1
        assert contratos['contratos_com_vigencia'] == 2
        assert contratos['duracao_media_dias'] == round((183 + 365) / 2)
        assert contratos['avaliacoes'] == {
            'avaliacoes': 1, 'aprovados': 1, 'reprovados': 0, 'taxa_aprovacao': 100.0,
        }

        relatorios = dados['relatorios']
        assert relatorios['total'] == 1
        assert relatorios['em_fila'] == 1
        assert relatorios['fora_do_prazo'] == 1

    def test_serie_mensal(self, cenario, coordenador):
        dados = calcular_indicadores(coordenador, hoje=date(2026, 11, 30), meses=3)
        assert dados['processos']['por_mes'] == [
            {'mes': '2026-09', 'total': 1},
            {'mes': '2026-10', 'total': 0},
            {'mes': '2026-11', 'total': 2},
        ]

    def test_sem_dados_nao_quebra(self, secretaria):
        dados = calcular_indicadores(secretaria, hoje=date(2026, 11, 30))
        assert dados['alunos']['percentual_estagiando'] == 0.0
        assert dados['contratos']['duracao_media_dias'] is None
        assert dados['processos']['top_empresas'] == []


@pytest.mark.django_db
class TestFiltros:
    def test_filtro_por_curso(self, cenario, secretaria):
        direito = Curso.objects.get(nome="Direito")
        dados = calcular_indicadores(secretaria, hoje=date(2026, 11, 30), curso_id=direito.id)
        assert dados['alunos']['total'] == 1
        assert dados['alunos']['estagiando'] == 1
        assert dados['processos']['total'] == 1
        assert dados['filtros']['curso'] == direito.id

    def test_filtro_por_unidade(self, cenario, coordenador):
        dados = calcular_indicadores(coordenador, hoje=date(2026, 11, 30), unidade='barra')
        # Na área de Exatas, só o aluno do 5º período é da Barra.
        assert dados['alunos']['total'] == 1
        assert dados['alunos']['estagiando'] == 1
        assert dados['processos']['total'] == 2

    def test_cursos_disponiveis_respeitam_o_escopo(self, cenario, coordenador, secretaria):
        da_area = calcular_indicadores(coordenador)['filtros']['cursos_disponiveis']
        todos = calcular_indicadores(secretaria)['filtros']['cursos_disponiveis']
        assert [c['nome'] for c in da_area] == ['ADS']
        assert [c['nome'] for c in todos] == ['ADS', 'Direito']

    def test_coordenador_nao_filtra_curso_de_outra_area(self, cenario, coordenador):
        direito = Curso.objects.get(nome="Direito")
        resp = _cliente(coordenador).get(URL, {'curso': direito.id})
        assert resp.status_code == 400

    def test_filtros_invalidos_retornam_400(self, secretaria):
        client = _cliente(secretaria)
        assert client.get(URL, {'curso': 'abc'}).status_code == 400
        assert client.get(URL, {'unidade': 'centro'}).status_code == 400

    def test_filtro_pela_api_e_cache_separado(self, cenario, secretaria):
        client = _cliente(secretaria)
        geral = client.get(URL).data['alunos']['total']
        barra = client.get(URL, {'unidade': 'barra'}).data['alunos']['total']
        assert geral == 6
        assert barra == 1  # só o aluno do 5º período é da Barra
