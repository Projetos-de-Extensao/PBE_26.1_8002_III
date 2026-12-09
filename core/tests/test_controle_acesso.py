"""
Testes de controle de acesso por perfil (RBAC / IDOR).

Diferente do fixture `api_client` (um usuário com os três perfis ao mesmo tempo),
aqui cada cliente autentica como um `Usuario` real com um único perfil, igual ao
que acontece em produção com o JWT.
"""
from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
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
    HistoricoAvaliacaoRelatorio,
    Processo,
    Relatorio,
)

PDF = b"%PDF-1.4\n%fake\n"


def _cliente(perfil):
    """Autentica como o `Usuario` base, exatamente como o JWT faz em produção."""
    client = APIClient()
    client.force_authenticate(user=get_user_model().objects.get(pk=perfil.pk))
    return client


@pytest.fixture
def outra_area(secretaria):
    coord = Coordenador.objects.create(
        matricula="COORD0002", nome="Coord Humanas", email="humanas@ibmec.edu.br",
        password=make_password("x"), unidade=Unidade.BARRA,
    )
    curso = Curso.objects.create(nome="Direito", areaId=Area.objects.create(nome="Humanas", coordenador=coord))
    aluno = Aluno.objects.create(
        matricula="20269999", nome="Maria Humanas", email="maria@alunos.ibmec.edu.br",
        password=make_password("x"), cpf="52998224725", unidade=Unidade.BARRA,
        periodo=Periodo.QUINTO, curso=curso,
    )
    processo = Processo.objects.create(
        nome_empresa="Escritório Z", status=StatusProcesso.EM_ANDAMENTO,
        aluno=aluno, coordenacao=coord, secretaria=secretaria,
    )
    relatorio = Relatorio.objects.create(processo_id=processo, status=StatusRelatorio.EM_ANALISE_COORDENACAO)
    return {'coordenador': coord, 'aluno': aluno, 'processo': processo, 'relatorio': relatorio}


@pytest.mark.django_db
class TestAluno:
    def test_lista_apenas_o_proprio_cadastro(self, aluno, outra_area):
        resp = _cliente(aluno).get('/aluno/')
        assert resp.status_code == 200
        assert [a['matricula'] for a in resp.data['results']] == [aluno.matricula]

    def test_nao_cadastra_alunos(self, aluno, curso):
        resp = _cliente(aluno).post('/aluno/', {
            'nome': 'Intruso', 'email': 'secretaria@ibmec.edu.br', 'matricula': '999',
            'senha': 'x', 'cpf': '11144477735', 'unidade': 'barra', 'periodo': 3, 'curso': curso.id,
        })
        assert resp.status_code == 404  # sem permissão responde como "não encontrado"

    def test_nao_ve_processo_de_outro_aluno(self, aluno, outra_area):
        resp = _cliente(aluno).get(f"/processo/{outra_area['processo'].id}/")
        assert resp.status_code == 404  # sem permissão responde como "não encontrado"

    def test_lista_apenas_os_proprios_processos(self, aluno, processo, outra_area):
        resp = _cliente(aluno).get('/processo/')
        assert [p['id'] for p in resp.data['results']] == [processo.id]

    def test_processo_criado_pelo_aluno_nasce_aberto(self, aluno, secretaria, coordenador, area):
        resp = _cliente(aluno).post('/processo/', {
            'nome_empresa': 'Empresa Nova', 'status': 'em_andamento',
            'matricula_secretaria': secretaria.matricula,
        })
        assert resp.status_code == 201
        processo = Processo.objects.get(nome_empresa='Empresa Nova')
        assert processo.status == StatusProcesso.ABERTO
        assert processo.aluno_id == aluno.pk
        # A coordenação é sempre a da área do curso do aluno.
        assert processo.coordenacao_id == coordenador.pk

    def test_status_do_contrato_nao_e_gravavel(self, aluno, processo):
        resp = _cliente(aluno).post(
            f'/processo/{processo.id}/contrato/',
            {'arquivo': SimpleUploadedFile('c.pdf', PDF, content_type='application/pdf'), 'status': 'aprovado'},
            format='multipart',
        )
        assert resp.status_code == 201
        assert Contrato.objects.get(processoId=processo).status == StatusContrato.PENDENTE

    def test_relatorio_precisa_ser_pdf(self, aluno, processo):
        processo.status = StatusProcesso.EM_ANDAMENTO
        processo.save()
        resp = _cliente(aluno).post(
            f'/processo/{processo.id}/relatorio/',
            {'arquivo': SimpleUploadedFile('r.html', b'<script>x</script>', content_type='text/html')},
            format='multipart',
        )
        assert resp.status_code == 400

    def test_nao_acessa_indicadores(self, aluno):
        assert _cliente(aluno).get('/dashboard/indicadores/').status_code == 404  # sem permissão responde como "não encontrado"


@pytest.mark.django_db
class TestCoordenador:
    def test_lista_apenas_alunos_da_sua_area(self, coordenador, aluno, outra_area):
        resp = _cliente(coordenador).get('/aluno/')
        assert [a['matricula'] for a in resp.data['results']] == [aluno.matricula]

    def test_nao_altera_aluno_de_outra_area(self, coordenador, outra_area):
        resp = _cliente(coordenador).patch(
            f"/aluno/?matricula_aluno={outra_area['aluno'].matricula}", {'senha': 'tomada'}
        )
        assert resp.status_code == 404  # sem permissão responde como "não encontrado"

    def test_nao_edita_relatorio_de_outra_area(self, coordenador, outra_area):
        resp = _cliente(coordenador).patch(
            f"/processo/{outra_area['processo'].id}/relatorio/atualizar/", {'titulo': 'x'}
        )
        assert resp.status_code == 404  # sem permissão responde como "não encontrado"

    def test_nao_avalia_relatorio_de_outra_area(self, coordenador, outra_area):
        resp = _cliente(coordenador).post('/relatorio/avaliar/', {
            'relatorio_id': outra_area['relatorio'].id, 'veredito': 'aprovado', 'observacoes': 'ok',
        })
        assert resp.status_code == 404  # sem permissão responde como "não encontrado"
        assert not HistoricoAvaliacaoRelatorio.objects.exists()

    def test_avaliador_e_o_usuario_autenticado(self, coordenador, outra_area, relatorio):
        resp = _cliente(coordenador).post('/relatorio/avaliar/', {
            'relatorio_id': relatorio.id, 'veredito': 'aprovado', 'observacoes': 'ok',
            'avaliador': outra_area['coordenador'].pk,
        })
        assert resp.status_code == 201
        assert HistoricoAvaliacaoRelatorio.objects.get().avaliador_id == coordenador.pk

    def test_reprovar_relatorio_mantem_processo_em_andamento(self, coordenador, relatorio):
        processo = relatorio.processo_id
        processo.status = StatusProcesso.EM_ANDAMENTO
        processo.save()
        resp = _cliente(coordenador).post('/relatorio/avaliar/', {
            'relatorio_id': relatorio.id, 'veredito': 'reprovado', 'justificativa': 'refazer',
        })
        assert resp.status_code == 201
        processo.refresh_from_db()
        relatorio.refresh_from_db()
        assert relatorio.status == StatusRelatorio.REPROVADO
        assert processo.status == StatusProcesso.EM_ANDAMENTO


@pytest.mark.django_db
class TestSecretaria:
    def test_lista_todos_os_alunos(self, secretaria, aluno, outra_area):
        resp = _cliente(secretaria).get('/aluno/')
        assert {a['matricula'] for a in resp.data['results']} == {aluno.matricula, outra_area['aluno'].matricula}

    def test_avaliador_do_contrato_e_o_usuario_autenticado(self, secretaria, contrato):
        outra = type(secretaria).objects.create(
            matricula="SEC0002", nome="Outra", email="outra@ibmec.edu.br",
            password=make_password("x"), unidade=Unidade.BARRA,
        )
        resp = _cliente(secretaria).post('/contrato/avaliar/', {
            'contrato_id': contrato.id, 'veredito': 'aprovado', 'observacoes': 'ok', 'avaliador': outra.pk,
        })
        assert resp.status_code == 201
        assert HistoricoAvaliacaoContrato.objects.get().avaliador_id == secretaria.pk


@pytest.mark.django_db
class TestEntradasInvalidas:
    def test_contrato_id_invalido_retorna_400(self, secretaria):
        resp = _cliente(secretaria).post('/contrato/avaliar/', {'contrato_id': 'abc', 'veredito': 'aprovado'})
        assert resp.status_code == 400

    def test_processo_id_invalido_retorna_400(self, secretaria):
        resp = _cliente(secretaria).patch('/processo/?processo_id=abc', {'nome_empresa': 'x'})
        assert resp.status_code == 400

    def test_grade_com_item_invalido_retorna_400(self, aluno):
        resp = _cliente(aluno).patch('/aluno/grade/', ['segunda'], format='json')
        assert resp.status_code == 400

    def test_cadastro_de_aluno_sem_senha_retorna_400(self, secretaria, curso):
        resp = _cliente(secretaria).post('/aluno/', {
            'nome': 'Sem Senha', 'email': 'semsenha@ibmec.edu.br', 'matricula': '777',
            'cpf': '11144477735', 'unidade': 'barra', 'periodo': 3, 'curso': curso.id,
        })
        assert resp.status_code == 400
        assert resp.data == {'detail': 'Requisição inválida.'}  # sem dizer qual campo falhou

    def test_patch_aluno_altera_periodo_e_curso(self, secretaria, aluno, outra_area):
        novo_curso = outra_area['aluno'].curso
        resp = _cliente(secretaria).patch(
            f'/aluno/?matricula_aluno={aluno.matricula}', {'periodo': 6, 'curso': novo_curso.id}
        )
        assert resp.status_code == 200
        aluno.refresh_from_db()
        assert aluno.periodo == 6
        assert aluno.curso_id == novo_curso.id
