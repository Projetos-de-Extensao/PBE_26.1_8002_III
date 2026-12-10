"""
Correções da revisão de segurança: sessões ligadas à senha, conta desativada, campos que
a equipe não pode alterar, matrículas da equipe ocultas, IP atrás de proxy, cabeçalhos
de segurança nos erros, limite de upload e cota de exportações.
"""
import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from rest_framework.test import APIClient

from core.enums import StatusProcesso
from core.models import Aluno, Exportacao, Processo
from core.rede import ip_do_cliente
from core.tests.test_controle_acesso import _cliente, outra_area  # noqa: F401 (fixture)

SENHA = "senha456"


def _entrar(aluno, senha=SENHA):
    aluno.precisa_redefinir_senha = False
    aluno.save(update_fields=["precisa_redefinir_senha"])
    resp = APIClient().post("/auth/login/", {"username": aluno.matricula, "password": senha})
    assert resp.status_code == 200, resp.data
    return resp.data


def _com_token(access):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


@pytest.mark.django_db
class TestSessao:
    def test_login_atualiza_ultimo_acesso(self, aluno):
        _entrar(aluno)
        assert get_user_model().objects.get(pk=aluno.pk).last_login is not None

    def test_aluno_desativado_perde_o_acesso_com_token_valido(self, aluno):
        tokens = _entrar(aluno)
        assert _com_token(tokens["access"]).get("/processo/").status_code == 200

        Aluno.objects.filter(pk=aluno.pk).update(is_ativo=False)

        assert _com_token(tokens["access"]).get("/processo/").status_code == 401
        renovar = APIClient().post("/auth/token/refresh/", {"refresh": tokens["refresh"]})
        assert renovar.status_code == 401

    def test_trocar_a_senha_derruba_sessoes_ja_renovadas(self, aluno):
        tokens = _entrar(aluno)
        renovado = APIClient().post("/auth/token/refresh/", {"refresh": tokens["refresh"]}).data
        assert "refresh" in renovado

        usuario = get_user_model().objects.get(pk=aluno.pk)
        usuario.set_password("Outra-senha-forte-2026")
        usuario.save()

        assert _com_token(renovado["access"]).get("/processo/").status_code == 401
        assert APIClient().post("/auth/token/refresh/", {"refresh": renovado["refresh"]}).status_code == 401

    def test_token_sem_versao_da_sessao_e_recusado(self, aluno):
        from rest_framework_simplejwt.tokens import RefreshToken

        antigo = RefreshToken.for_user(aluno)  # emitido antes desta mudança
        assert _com_token(str(antigo.access_token)).get("/processo/").status_code == 401

    def test_primeiro_acesso_so_vale_com_senha_temporaria(self, aluno):
        aluno.precisa_redefinir_senha = False
        aluno.save(update_fields=["precisa_redefinir_senha"])
        resp = APIClient().post("/auth/primeiro-acesso/", {
            "username": aluno.matricula, "old_password": SENHA, "new_password": "Nova-senha-forte-2026",
        })
        assert resp.status_code == 401

    def test_primeiro_acesso_recusa_aluno_desativado(self, aluno):
        Aluno.objects.filter(pk=aluno.pk).update(is_ativo=False)
        resp = APIClient().post("/auth/primeiro-acesso/", {
            "username": aluno.matricula, "old_password": SENHA, "new_password": "Nova-senha-forte-2026",
        })
        assert resp.status_code == 401


@pytest.mark.django_db
class TestCamposProtegidos:
    def test_coordenador_nao_transfere_nem_conclui_processo(self, coordenador, processo, outra_area):  # noqa: F811
        resp = _cliente(coordenador).patch(f"/processo/?processo_id={processo.id}", {
            "nome_empresa": "Nova Empresa",
            "matricula_aluno": outra_area["aluno"].matricula,
            "status": "concluido",
        })
        assert resp.status_code == 200
        processo.refresh_from_db()
        assert processo.nome_empresa == "Nova Empresa"
        assert processo.aluno_id != outra_area["aluno"].pk
        assert processo.status != StatusProcesso.CONCLUIDO

    def test_coordenador_nao_define_senha_nem_aceite_lgpd_nem_cpf(self, coordenador, aluno):
        senha_antes = get_user_model().objects.get(pk=aluno.pk).password
        resp = _cliente(coordenador).patch(f"/aluno/?matricula_aluno={aluno.matricula}", {
            "senha": "123", "aceite_lgpd": True, "cpf": "52998224725", "periodo": 5,
        })
        assert resp.status_code == 200
        aluno.refresh_from_db()
        assert aluno.password == senha_antes
        assert not aluno.aceite_lgpd
        assert aluno.cpf == "12345678909"
        assert aluno.periodo == 5

    def test_coordenador_nao_descobre_aluno_de_outra_area(self, coordenador, secretaria, outra_area):  # noqa: F811
        cliente = _cliente(coordenador)
        de_outra_area = cliente.post("/processo/", {
            "nome_empresa": "X", "matricula_aluno": outra_area["aluno"].matricula,
        })
        inexistente = cliente.post("/processo/", {"nome_empresa": "X", "matricula_aluno": "00000000"})
        assert de_outra_area.status_code == inexistente.status_code == 400
        assert de_outra_area.data == inexistente.data
        assert not Processo.objects.filter(aluno=outra_area["aluno"], nome_empresa="X").exists()

    def test_aluno_nao_recebe_a_matricula_da_equipe(self, aluno, processo, secretaria, coordenador):
        resp = _cliente(aluno).get(f"/processo/{processo.id}/")
        assert resp.status_code == 200
        texto = str(resp.data)
        assert secretaria.matricula not in texto
        assert coordenador.matricula not in texto

    def test_cpf_mascarado_no_padrao(self, secretaria, aluno):
        resp = _cliente(secretaria).get("/aluno/")
        assert resp.data["results"][0]["cpf"] == "***.456.789-**"


class TestIpDoCliente:
    def _req(self, xff=None, remote="10.0.0.1"):
        extra = {"REMOTE_ADDR": remote}
        if xff:
            extra["HTTP_X_FORWARDED_FOR"] = xff
        return RequestFactory().get("/", **extra)

    def test_sem_proxy_usa_a_conexao(self, settings):
        settings.NUM_PROXIES = 0
        assert ip_do_cliente(self._req("6.6.6.6")) == "10.0.0.1"

    def test_cabecalho_forjado_nao_troca_o_ip(self, settings):
        settings.NUM_PROXIES = 1
        # O cliente inventa "6.6.6.6"; o proxy acrescenta o IP real ao final.
        assert ip_do_cliente(self._req("6.6.6.6, 200.1.2.3")) == "200.1.2.3"
        assert ip_do_cliente(self._req("7.7.7.7, 200.1.2.3")) == "200.1.2.3"


@pytest.mark.django_db
class TestRespostasEUploads:
    def test_erro_reescrito_mantem_cabecalhos_de_seguranca(self, aluno):
        resp = _cliente(aluno).get("/rota-que-nao-existe/")
        assert resp.status_code == 404
        assert resp["X-Content-Type-Options"] == "nosniff"
        assert resp["X-Frame-Options"] == "DENY"

    def test_upload_acima_do_limite_e_recusado_antes(self, aluno, processo, settings):
        settings.LIMITE_CORPO_REQUISICAO = 1024
        arquivo = SimpleUploadedFile("c.pdf", b"%PDF-1.4\n" + b"0" * 4096, content_type="application/pdf")
        resp = _cliente(aluno).post(f"/processo/{processo.id}/contrato/", {"arquivo": arquivo}, format="multipart")
        assert resp.status_code == 400
        assert resp.json() == {"detail": "Requisição inválida."}

    def test_caminho_do_arquivo_nao_identifica_o_aluno(self, aluno, processo):
        arquivo = SimpleUploadedFile("c.pdf", b"%PDF-1.4\n%teste\n", content_type="application/pdf")
        resp = _cliente(aluno).post(f"/processo/{processo.id}/contrato/", {"arquivo": arquivo}, format="multipart")
        assert resp.status_code == 201
        assert "arquivo" not in resp.data["data"]
        nome = processo.contrato_set.get().arquivo.name
        assert aluno.matricula not in nome and nome.startswith("contratos/")


@pytest.mark.django_db
def test_cota_diaria_de_exportacoes(secretaria):
    for _ in range(10):
        Exportacao.objects.create(
            solicitante_id=secretaria.pk, tipo=Exportacao.Tipo.PROCESSOS_CSV, status=Exportacao.Status.CONCLUIDA
        )
    resp = _cliente(secretaria).post("/exportacoes/", {"tipo": "processos_csv"})
    assert resp.status_code == 409
