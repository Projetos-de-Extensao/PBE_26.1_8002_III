import csv
import io
import zipfile

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APIClient

from core.enums import StatusProcesso, StatusRelatorio, Unidade
from core.models import Area, Coordenador, Curso, Exportacao, Relatorio

PDF = b"%PDF-1.4\n%conteudo de teste\n"


def _cliente(perfil):
    client = APIClient()
    client.force_authenticate(user=get_user_model().objects.get(pk=perfil.pk))
    return client


from core.armazenamento import armazenamento_remoto

# Alguns testes valem só para o modo local (link assinado pela própria API).
somente_local = pytest.mark.skipif(armazenamento_remoto(), reason="só no modo sem bucket")


def _baixar(client, url):
    """Abre o link: no modo local é uma rota da API; com bucket, é uma URL do S3."""
    if armazenamento_remoto():
        import urllib.error
        import urllib.request
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as erro:
            return erro.code, b""
    resp = client.get(url)
    return resp.status_code, b"".join(resp.streaming_content) if resp.status_code == 200 else b""


def _cabecalho_disposicao(url):
    if armazenamento_remoto():
        import urllib.request
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.headers.get("Content-Disposition", "")
    return APIClient().get(url)["Content-Disposition"]


@pytest.fixture
def contrato_pdf(contrato):
    contrato.arquivo = SimpleUploadedFile("contrato.pdf", PDF, content_type="application/pdf")
    contrato.save()
    return contrato


@pytest.fixture
def relatorio_pdf(processo):
    processo.status = StatusProcesso.EM_ANDAMENTO
    processo.save()
    return Relatorio.objects.create(
        processo_id=processo,
        arquivo=SimpleUploadedFile("relatorio.pdf", PDF, content_type="application/pdf"),
        status=StatusRelatorio.EM_ANALISE_COORDENACAO,
    )


# ── Download por link temporário ────────────────────────────────────────────

@pytest.mark.django_db
class TestDownloadPorLink:
    def test_api_devolve_link_e_nao_o_arquivo(self, aluno, contrato_pdf):
        resp = _cliente(aluno).get(f"/contrato/{contrato_pdf.id}/download/")
        assert resp.status_code == 200
        assert set(resp.data) == {"url", "expira_em"}
        assert resp["Content-Type"].startswith("application/json")

    def test_link_entrega_o_pdf(self, aluno, contrato_pdf):
        client = _cliente(aluno)
        url = client.get(f"/contrato/{contrato_pdf.id}/download/").data["url"]
        status, conteudo = _baixar(APIClient(), url)  # o link funciona sem login
        assert status == 200 and conteudo == PDF

    def test_modo_inline_para_pre_visualizacao(self, secretaria, contrato_pdf):
        url = _cliente(secretaria).get(f"/contrato/{contrato_pdf.id}/download/?modo=inline").data["url"]
        assert _cabecalho_disposicao(url).startswith("inline")

    def test_link_adulterado_nao_funciona(self, aluno, contrato_pdf):
        url = _cliente(aluno).get(f"/contrato/{contrato_pdf.id}/download/").data["url"]
        if armazenamento_remoto():
            # Assinatura do S3 alterada: o bucket recusa.
            adulterado = url.replace("X-Amz-Signature=", "X-Amz-Signature=0")
            assert _baixar(None, adulterado)[0] in (400, 403)
        else:
            assert APIClient().get(url[:-3] + "abc/").status_code == 404

    @somente_local
    def test_link_expira(self, aluno, contrato_pdf, settings):
        url = _cliente(aluno).get(f"/contrato/{contrato_pdf.id}/download/").data["url"]
        settings.STORAGE_LINK_EXPIRA = -1
        assert APIClient().get(url).status_code == 404

    def test_outro_aluno_nao_recebe_link(self, contrato_pdf, curso):
        outro = get_user_model().objects.get(pk=_criar_aluno(curso, "20269001", "52998224725").pk)
        assert _cliente(outro).get(f"/contrato/{contrato_pdf.id}/download/").status_code == 404

    def test_coordenacao_nao_baixa_contrato(self, coordenador, area, contrato_pdf):
        assert _cliente(coordenador).get(f"/contrato/{contrato_pdf.id}/download/").status_code == 404

    def test_relatorio_para_coordenacao_da_area(self, coordenador, area, relatorio_pdf):
        resp = _cliente(coordenador).get(f"/relatorio/{relatorio_pdf.id}/download/")
        assert resp.status_code == 200
        status, conteudo = _baixar(APIClient(), resp.data["url"])
        assert status == 200 and conteudo == PDF

    @somente_local
    def test_token_do_link_nao_aparece_no_log(self, aluno, contrato_pdf, caplog):
        import logging
        url = _cliente(aluno).get(f"/contrato/{contrato_pdf.id}/download/").data["url"]
        token = url.rstrip("/").rsplit("/", 1)[-1]
        with caplog.at_level(logging.INFO, logger="ibintern.requests"):
            APIClient().get(url)
        assert token not in caplog.text
        assert "/arquivos/[token]/" in caplog.text


def _criar_aluno(curso, matricula, cpf, unidade=Unidade.BARRA):
    from core.models import Aluno
    return Aluno.objects.create(
        matricula=matricula, nome=f"Aluno {matricula}", email=f"{matricula}@ibmec.edu.br",
        password=make_password("x"), cpf=cpf, unidade=unidade, periodo=5, curso=curso,
    )


# ── Exportação assíncrona ───────────────────────────────────────────────────

@pytest.mark.django_db
class TestExportacao:
    def test_pedido_responde_202_e_gera_zip_de_contratos(self, secretaria, contrato_pdf):
        client = _cliente(secretaria)
        resp = client.post("/exportacoes/", {"tipo": "contratos"}, format="json")
        assert resp.status_code == 202
        exportacao_id = resp.data["id"]

        # Nos testes a task roda na hora (CELERY_TASK_ALWAYS_EAGER); em produção vai para o worker.
        detalhe = client.get(f"/exportacoes/{exportacao_id}/").data
        assert detalhe["status"] == "concluida"
        assert detalhe["total_itens"] == 1

        url = client.get(f"/exportacoes/{exportacao_id}/download/").data["url"]
        status, conteudo = _baixar(APIClient(), url)
        assert status == 200
        with zipfile.ZipFile(io.BytesIO(conteudo)) as zf:
            nomes = zf.namelist()
            assert len(nomes) == 1 and nomes[0].endswith(f"contrato-{contrato_pdf.id}.pdf")
            assert zf.read(nomes[0]) == PDF

    def test_csv_de_processos(self, secretaria, processo):
        client = _cliente(secretaria)
        exportacao_id = client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json").data["id"]
        url = client.get(f"/exportacoes/{exportacao_id}/download/").data["url"]
        status, conteudo = _baixar(APIClient(), url)
        linhas = list(csv.reader(io.StringIO(conteudo.decode("utf-8-sig")), delimiter=";"))
        assert linhas[0][:3] == ["processo", "matricula", "aluno"]
        assert linhas[1][0] == str(processo.id)

    def test_coordenacao_exporta_so_a_propria_area(self, coordenador, area, relatorio_pdf, secretaria):
        outro_coord = Coordenador.objects.create(
            matricula="C2", nome="Outra", email="c2@ibmec.edu.br", password=make_password("x"), unidade=Unidade.BARRA,
        )
        curso_outro = Curso.objects.create(nome="Direito", areaId=Area.objects.create(nome="H", coordenador=outro_coord))
        aluno_outro = _criar_aluno(curso_outro, "20269002", "11144477735")
        from core.models import Processo
        p = Processo.objects.create(nome_empresa="X", status=StatusProcesso.EM_ANDAMENTO, aluno=aluno_outro,
                                    coordenacao=outro_coord, secretaria=secretaria)
        Relatorio.objects.create(processo_id=p, arquivo=SimpleUploadedFile("r.pdf", PDF), status=StatusRelatorio.PENDENTE)

        client = _cliente(coordenador)
        exportacao_id = client.post("/exportacoes/", {"tipo": "relatorios"}, format="json").data["id"]
        assert client.get(f"/exportacoes/{exportacao_id}/").data["total_itens"] == 1

        # Curso de outra área não pode ser usado como filtro.
        assert client.post("/exportacoes/", {"tipo": "relatorios", "curso": curso_outro.id}, format="json").status_code == 400

    def test_coordenacao_nao_exporta_contratos(self, coordenador, area):
        assert _cliente(coordenador).post("/exportacoes/", {"tipo": "contratos"}, format="json").status_code == 404

    def test_aluno_nao_exporta(self, aluno):
        assert _cliente(aluno).post("/exportacoes/", {"tipo": "processos_csv"}, format="json").status_code == 404

    def test_ninguem_ve_exportacao_de_outra_pessoa(self, secretaria, coordenador, area, processo):
        exportacao_id = _cliente(secretaria).post("/exportacoes/", {"tipo": "processos_csv"}, format="json").data["id"]
        assert _cliente(coordenador).get(f"/exportacoes/{exportacao_id}/").status_code == 404
        assert _cliente(coordenador).get(f"/exportacoes/{exportacao_id}/download/").status_code == 404

    def test_limite_de_pedidos_em_andamento(self, secretaria):
        for _ in range(3):
            Exportacao.objects.create(solicitante_id=secretaria.pk, tipo="processos_csv")  # ficam "pendente"
        resp = _cliente(secretaria).post("/exportacoes/", {"tipo": "processos_csv"}, format="json")
        assert resp.status_code == 409
        assert resp.data == {"detail": "Conflito."}

    def test_limites_configuraveis_por_settings(self, secretaria, processo, processo_concluido, settings):
        client = _cliente(secretaria)

        settings.EXPORTACAO_MAX_EM_ANDAMENTO = 1
        Exportacao.objects.create(solicitante_id=secretaria.pk, tipo="processos_csv")
        assert client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json").status_code == 409

        Exportacao.objects.all().delete()
        settings.EXPORTACAO_MAX_EM_ANDAMENTO = 5
        settings.EXPORTACAO_MAX_POR_DIA = 1
        settings.EXPORTACAO_LIMITE_ITENS = 1

        primeiro = client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json")
        assert primeiro.status_code == 202
        assert client.get(f"/exportacoes/{primeiro.data['id']}/").data["total_itens"] == 1

        segundo = client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json")
        assert segundo.status_code == 409

    def test_exportacao_vencida_some(self, secretaria, processo):
        from datetime import timedelta
        from django.utils import timezone
        client = _cliente(secretaria)
        exportacao_id = client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json").data["id"]
        Exportacao.objects.filter(pk=exportacao_id).update(expira_em=timezone.now() - timedelta(minutes=1))
        assert client.get(f"/exportacoes/{exportacao_id}/download/").status_code == 404
        assert client.get(f"/exportacoes/{exportacao_id}/").data["status"] == "expirada"

    def test_comando_de_limpeza(self, secretaria, processo):
        from datetime import timedelta
        from django.core.management import call_command
        from django.utils import timezone
        exportacao_id = _cliente(secretaria).post("/exportacoes/", {"tipo": "processos_csv"}, format="json").data["id"]
        Exportacao.objects.filter(pk=exportacao_id).update(expira_em=timezone.now() - timedelta(minutes=1))
        call_command("limpar_exportacoes")
        exportacao = Exportacao.objects.get(pk=exportacao_id)
        assert exportacao.status == "expirada" and not exportacao.arquivo

    def test_falha_vira_status_falhou_sem_detalhes(self, secretaria, monkeypatch):
        from core import exportacoes
        monkeypatch.setattr(exportacoes, "_montar_csv", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("segredo")))
        client = _cliente(secretaria)
        exportacao_id = client.post("/exportacoes/", {"tipo": "processos_csv"}, format="json").data["id"]
        detalhe = client.get(f"/exportacoes/{exportacao_id}/").data
        assert detalhe["status"] == "falhou"
        assert "segredo" not in str(detalhe)


# ── Respostas de erro padronizadas ──────────────────────────────────────────

@pytest.mark.django_db
class TestRespostasSeguras:
    def test_validacao_nao_diz_qual_campo_falhou(self, secretaria, curso):
        resp = _cliente(secretaria).post("/aluno/", {"nome": "X"}, format="json")
        assert resp.status_code == 400
        assert resp.json() == {"detail": "Requisição inválida."}

    def test_duplicado_nao_e_revelado(self, secretaria, aluno, curso):
        resp = _cliente(secretaria).post("/aluno/", {
            "nome": "Outro", "email": "outro@ibmec.edu.br", "matricula": aluno.matricula, "senha": "Senha-forte-123",
            "cpf": aluno.cpf, "unidade": "barra", "periodo": 3, "curso": curso.id,
        }, format="json")
        assert resp.status_code == 400
        assert resp.json() == {"detail": "Requisição inválida."}

    def test_sem_permissao_responde_como_inexistente(self, aluno, processo, curso):
        outro = _criar_aluno(curso, "20269003", "39053344705")
        existente = _cliente(outro).get(f"/processo/{processo.id}/")
        inexistente = _cliente(outro).get("/processo/999999/")
        assert existente.status_code == inexistente.status_code == 404
        assert existente.json() == inexistente.json() == {"detail": "Não encontrado."}

    def test_rota_inexistente_e_metodo_errado(self, secretaria):
        client = _cliente(secretaria)
        assert client.get("/nao-existe/").json() == {"detail": "Não encontrado."}
        assert client.delete("/dashboard/indicadores/").status_code == 404

    def test_token_invalido_nao_explica_o_motivo(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer abc.def.ghi")
        resp = client.get("/auth/me/")
        assert resp.status_code == 401
        assert resp.json() == {"detail": "Não autenticado."}

    def test_codigos_de_fluxo_de_conta_continuam(self, aluno):
        aluno.set_password("Senha-temporaria-1")
        aluno.precisa_redefinir_senha = True
        aluno.save()
        resp = APIClient().post("/auth/login/", {"username": aluno.matricula, "password": "Senha-temporaria-1"})
        assert resp.status_code == 400
        assert resp.json()["code"] == "primeiro_acesso"

    def test_aluno_inativo_recebe_a_mesma_resposta_de_senha_errada(self, aluno):
        aluno.set_password("Senha-certa-123")
        aluno.precisa_redefinir_senha = False
        aluno.is_ativo = False
        aluno.save()
        inativo = APIClient().post("/auth/login/", {"username": aluno.matricula, "password": "Senha-certa-123"})
        errada = APIClient().post("/auth/login/", {"username": aluno.matricula, "password": "errada"})
        assert inativo.status_code == errada.status_code == 401
        assert inativo.json() == errada.json()

    @override_settings(API_DOCS_PUBLICAS=False)
    def test_documentacao_fechada_em_producao(self):
        from importlib import reload
        from django.urls import clear_url_caches
        import setup.urls
        reload(setup.urls)
        clear_url_caches()
        try:
            assert APIClient().get("/api/schema/").status_code == 404
        finally:
            with override_settings(API_DOCS_PUBLICAS=True):
                reload(setup.urls)
                clear_url_caches()
