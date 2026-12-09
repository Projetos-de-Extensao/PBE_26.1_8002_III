import json
import logging
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from core.enums import StatusProcesso
from core.models import Processo, RegistroAuditoria
from core.observability import JsonFormatter, MascararDadosFilter, mascarar


def _cliente(perfil):
    client = APIClient()
    client.force_authenticate(user=get_user_model().objects.get(pk=perfil.pk))
    return client


@pytest.fixture(autouse=True)
def _limpar_cache():
    cache.clear()
    yield
    cache.clear()


# ── Logs ─────────────────────────────────────────────────────────────────────

class TestMascaramento:
    def test_mascara_cpf_email_e_token(self):
        texto = "aluno 123.456.789-09 / 12345678909 joao@ibmec.edu.br token eyJhbGciOi.eyJzdWIiOjF9.assinatura"
        resultado = mascarar(texto)
        assert "123.456.789-09" not in resultado
        assert "12345678909" not in resultado
        assert "joao@" not in resultado and "@ibmec.edu.br" in resultado
        assert "eyJ" not in resultado

    def test_cnpj_nao_e_mascarado(self):
        assert mascarar("CNPJ 12.345.678/0001-99 e 12345678000199") == "CNPJ 12.345.678/0001-99 e 12345678000199"

    def test_filtro_aplica_mascara_no_registro(self):
        registro = logging.makeLogRecord({"msg": "CPF %s", "args": ("123.456.789-09",)})
        MascararDadosFilter().filter(registro)
        assert registro.getMessage() == "CPF [cpf]"

    def test_formatter_json(self):
        registro = logging.makeLogRecord({"msg": "ok", "levelname": "INFO", "name": "x", "status": 200})
        dados = json.loads(JsonFormatter().format(registro))
        assert dados["msg"] == "ok" and dados["status"] == 200 and "ts" in dados


@pytest.mark.django_db
class TestRequestId:
    def test_resposta_tem_request_id(self, secretaria):
        resp = _cliente(secretaria).get('/dashboard/indicadores/')
        assert len(resp['X-Request-ID']) >= 8

    def test_request_id_recebido_e_reaproveitado(self, secretaria):
        resp = _cliente(secretaria).get('/dashboard/indicadores/', HTTP_X_REQUEST_ID='abc12345-front')
        assert resp['X-Request-ID'] == 'abc12345-front'

    def test_log_de_acesso(self, secretaria, caplog):
        with caplog.at_level(logging.INFO, logger="ibintern.requests"):
            _cliente(secretaria).get('/dashboard/indicadores/')
        registro = next(r for r in caplog.records if r.name == "ibintern.requests")
        assert registro.status == 200 and registro.path == '/dashboard/indicadores/'
        assert registro.user_id == str(secretaria.pk)

    def test_erro_inesperado_vira_json_com_request_id(self, secretaria):
        with patch('core.dashboard_views.calcular_indicadores', side_effect=RuntimeError("boom")):
            resp = _cliente(secretaria).get('/dashboard/indicadores/')
        assert resp.status_code == 500
        corpo = json.loads(resp.content)
        assert corpo['request_id'] == resp['X-Request-ID']
        assert 'boom' not in corpo['detail']

    def test_erro_validacao_e_json_malformado_ocultam_infraestrutura_e_logam(self, coordenador, relatorio, caplog):
        client = _cliente(coordenador)
        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            resp_validacao = client.post(
                '/relatorio/avaliar/',
                {'relatorio_id': {'invalido': 'objeto'}, 'veredito': 'aprovado', 'nota': 99},
                format='json',
            )
            resp_json_quebrado = client.post(
                '/relatorio/avaliar/',
                data='{json_malformado',
                content_type='application/json',
            )

        for resp in (resp_validacao, resp_json_quebrado):
            assert resp.status_code == 400
            assert set(resp.data.keys()) == {'detail', 'code', 'request_id'}
            assert resp.data['code'] == 'invalid_input'
            assert resp.data['request_id'] == resp['X-Request-ID']
            assert 'Expecting' not in resp.data['detail']
            assert 'dict' not in resp.data['detail'].lower()

        registros = [r for r in caplog.records if r.name == "ibintern.errors"]
        assert len(registros) >= 2
        assert all(r.user_id == str(coordenador.pk) for r in registros)


# ── Cache ────────────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestCacheIndicadores:
    def test_segunda_chamada_usa_cache(self, secretaria):
        client = _cliente(secretaria)
        with patch('core.dashboard_views.calcular_indicadores', wraps=__import__(
                'core.services.indicadores', fromlist=['x']).calcular_indicadores) as calc:
            client.get('/dashboard/indicadores/')
            client.get('/dashboard/indicadores/')
        assert calc.call_count == 1

    def test_alteracao_nos_dados_invalida_o_cache(self, secretaria, processo):
        client = _cliente(secretaria)
        antes = client.get('/dashboard/indicadores/').data['processos']['por_status']
        processo.status = StatusProcesso.EM_ANDAMENTO
        processo.save()
        depois = client.get('/dashboard/indicadores/').data['processos']['por_status']
        assert {s['status']: s['total'] for s in antes}['em_andamento'] == 0
        assert {s['status']: s['total'] for s in depois}['em_andamento'] == 1

    def test_cache_separado_por_escopo(self, secretaria, coordenador, area, processo):
        assert _cliente(secretaria).get('/dashboard/indicadores/').data['escopo'] == 'geral'
        assert _cliente(coordenador).get('/dashboard/indicadores/').data['escopo'] == 'area'


# ── Auditoria ────────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestAuditoria:
    def test_login_e_login_falho_sao_registrados(self, aluno):
        aluno.set_password('senha-forte-123')
        aluno.precisa_redefinir_senha = False
        aluno.aceite_lgpd = True
        aluno.save()
        client = APIClient()
        client.post('/auth/login/', {'username': aluno.matricula, 'password': 'errada'})
        client.post('/auth/login/', {'username': aluno.matricula, 'password': 'senha-forte-123'})
        acoes = list(RegistroAuditoria.objects.filter(usuario_id=aluno.pk).values_list('acao', flat=True))
        assert RegistroAuditoria.Acao.LOGIN_FALHOU in acoes
        assert RegistroAuditoria.Acao.LOGIN in acoes

    def test_avaliacao_de_relatorio_registrada(self, coordenador, relatorio):
        Processo.objects.filter(pk=relatorio.processo_id_id).update(status=StatusProcesso.EM_ANDAMENTO)
        _cliente(coordenador).post('/relatorio/avaliar/', {
            'relatorio_id': relatorio.id, 'veredito': 'aprovado', 'nota': 9, 'observacoes': 'ok',
        })
        registro = RegistroAuditoria.objects.get(acao=RegistroAuditoria.Acao.RELATORIO_AVALIADO)
        assert registro.usuario_id == coordenador.pk
        assert registro.recurso == 'relatorio' and registro.recurso_id == str(relatorio.id)
        assert registro.detalhes == {'veredito': 'aprovado', 'nota': 9}
        assert registro.request_id

    def test_registro_nao_pode_ser_apagado(self, aluno):
        registro = RegistroAuditoria.objects.create(acao=RegistroAuditoria.Acao.LOGIN, usuario_id=aluno.pk)
        from django.db.models import ProtectedError
        with pytest.raises(ProtectedError):
            registro.delete()


# ── LGPD ─────────────────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestLGPD:
    def test_me_informa_que_termos_nao_foram_aceitos(self, aluno):
        resp = _cliente(aluno).get('/auth/me/')
        assert resp.data['aceite_lgpd'] is False
        assert resp.data['versao_termos']

    def test_aceitar_termos(self, aluno, settings):
        client = _cliente(aluno)
        assert client.post('/auth/aceite-termos/', {'aceito': True}).status_code == 200
        aluno.refresh_from_db()
        assert aluno.aceite_lgpd and aluno.aceite_lgpd_em
        assert aluno.versao_termos_aceita == settings.LGPD_VERSAO_TERMOS
        assert client.get('/auth/me/').data['aceite_lgpd'] is True
        assert RegistroAuditoria.objects.filter(acao=RegistroAuditoria.Acao.TERMOS_ACEITOS).exists()

    def test_nova_versao_dos_termos_exige_novo_aceite(self, aluno, settings):
        client = _cliente(aluno)
        client.post('/auth/aceite-termos/', {'aceito': True})
        settings.LGPD_VERSAO_TERMOS = '2099.1'
        assert client.get('/auth/me/').data['aceite_lgpd'] is False

    def test_recusar_termos_retorna_400(self, aluno):
        assert _cliente(aluno).post('/auth/aceite-termos/', {'aceito': False}).status_code == 400

    def test_exportar_meus_dados(self, aluno, processo, contrato):
        resp = _cliente(aluno).get('/auth/meus-dados/')
        assert resp.status_code == 200
        assert 'attachment' in resp['Content-Disposition']
        assert resp.data['perfil'] == 'aluno'
        assert resp.data['cadastro']['matricula'] == aluno.matricula
        assert resp.data['processos'][0]['contratos'][0]['id'] == contrato.id
        assert 'password' not in json.dumps(resp.data)
        assert RegistroAuditoria.objects.filter(acao=RegistroAuditoria.Acao.DADOS_EXPORTADOS).exists()

    def test_texto_enviado_para_ia_sem_cpf(self):
        from core.services.AI import lerContrato as modulo
        with patch.object(modulo.client.models, 'generate_content') as gerar:
            gerar.return_value.text = '{}'
            modulo.lerContrato("Estagiário: João, CPF 123.456.789-09, e-mail joao@ibmec.edu.br")
        enviado = gerar.call_args.kwargs['contents']
        assert '123.456.789-09' not in enviado and 'joao@' not in enviado


# ── Tarefas só depois do commit ──────────────────────────────────────────────

@pytest.mark.django_db
class TestDisparoAposCommit:
    def test_tarefa_so_roda_depois_do_commit(self, settings, django_capture_on_commit_callbacks):
        from core.transacoes import ao_confirmar
        settings.EXECUTAR_APOS_COMMIT_IMEDIATAMENTE = False
        chamadas = []
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            ao_confirmar(chamadas.append, "email")
            assert chamadas == []  # nada é enviado antes do commit
        for callback in callbacks:
            callback()
        assert chamadas == ["email"]


@pytest.mark.django_db
class TestSaude:
    def test_saude_ok_sem_login(self):
        resp = APIClient().get('/saude/')
        assert resp.status_code == 200
        assert json.loads(resp.content) == {"status": "ok", "banco": "ok", "cache": "ok"}

    def test_saude_indica_falha_do_cache(self):
        with patch('core.saude.cache.get', return_value=None):
            resp = APIClient().get('/saude/')
        assert resp.status_code == 503
