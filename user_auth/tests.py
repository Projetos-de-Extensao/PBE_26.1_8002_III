import re

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from core.models import EmailLog, FeatureFlag, RegistroAuditoria

SENHA_FORTE = "Estagio-Ibmec-2026"


@pytest.fixture(autouse=True)
def _limpar_cache_e_ativar_email():
    # O limite de requisições usa o cache; garante a feature flag de e-mail ativa nos testes de recuperação.
    cache.clear()
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.EMAIL_FLAG,
        defaults={"is_enabled": True},
    )
    yield
    cache.clear()


def _pedir_link(client, matricula):
    return client.post("/auth/esqueci-senha/", {"matricula": matricula})


def _link_do_email():
    corpo = mail.outbox[-1].body
    uid = re.search(r"uid=([\w-]+)", corpo).group(1)
    token = re.search(r"token=([\w-]+)", corpo).group(1)
    return uid, token


@pytest.mark.django_db
class TestEsqueciSenha:
    def test_envia_link_para_o_email_cadastrado(self, aluno):
        resp = _pedir_link(APIClient(), aluno.matricula)
        assert resp.status_code == 200
        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == [aluno.email]
        assert "/redefinir-senha?uid=" in mail.outbox[0].body
        assert RegistroAuditoria.objects.filter(
            acao=RegistroAuditoria.Acao.SENHA_RECUPERACAO_SOLICITADA, usuario_id=aluno.pk
        ).exists()

    def test_link_nao_fica_gravado_no_log_de_emails(self, aluno):
        _pedir_link(APIClient(), aluno.matricula)
        _, token = _link_do_email()
        log = EmailLog.objects.get()
        assert token not in log.corpo_html and token not in log.corpo_texto
        assert "[link omitido]" in log.corpo_html

    def test_matricula_inexistente_tem_a_mesma_resposta(self, aluno):
        existente = _pedir_link(APIClient(), aluno.matricula)
        inexistente = _pedir_link(APIClient(), "nao-existe")
        assert inexistente.status_code == 200
        assert inexistente.data == existente.data
        assert len(mail.outbox) == 1

    def test_aluno_inativo_nao_recebe_link(self, aluno):
        aluno.is_ativo = False
        aluno.save()
        _pedir_link(APIClient(), aluno.matricula)
        assert len(mail.outbox) == 0

    def test_limite_de_pedidos(self, aluno):
        client = APIClient()
        respostas = [_pedir_link(client, aluno.matricula).status_code for _ in range(6)]
        assert respostas[:5] == [200] * 5
        assert respostas[5] == 429


@pytest.mark.django_db
class TestRedefinirSenha:
    def test_fluxo_completo(self, aluno):
        client = APIClient()
        _pedir_link(client, aluno.matricula)
        uid, token = _link_do_email()

        resp = client.post("/auth/redefinir-senha/", {"uid": uid, "token": token, "new_password": SENHA_FORTE})
        assert resp.status_code == 200
        aluno.refresh_from_db()
        assert aluno.check_password(SENHA_FORTE)
        assert aluno.precisa_redefinir_senha is False
        assert RegistroAuditoria.objects.filter(acao=RegistroAuditoria.Acao.SENHA_REDEFINIDA).exists()

    def test_link_so_funciona_uma_vez(self, aluno):
        client = APIClient()
        _pedir_link(client, aluno.matricula)
        uid, token = _link_do_email()
        client.post("/auth/redefinir-senha/", {"uid": uid, "token": token, "new_password": SENHA_FORTE})
        segunda = client.post(
            "/auth/redefinir-senha/", {"uid": uid, "token": token, "new_password": "Outra-Senha-2026"}
        )
        assert segunda.status_code == 400
        assert segunda.data["code"] == "link_invalido"

    def test_token_invalido(self, aluno):
        resp = APIClient().post(
            "/auth/redefinir-senha/", {"uid": "MQ", "token": "abc-123", "new_password": SENHA_FORTE}
        )
        assert resp.status_code == 400

    def test_senha_fraca_e_recusada(self, aluno):
        client = APIClient()
        _pedir_link(client, aluno.matricula)
        uid, token = _link_do_email()
        resp = client.post("/auth/redefinir-senha/", {"uid": uid, "token": token, "new_password": "123"})
        assert resp.status_code == 400
        assert resp.data["code"] == "weak_password"

    def test_encerra_sessoes_abertas(self, aluno):
        aluno.set_password("senha-antiga-123")
        aluno.precisa_redefinir_senha = False
        aluno.save()
        client = APIClient()
        login = client.post("/auth/login/", {"username": aluno.matricula, "password": "senha-antiga-123"})
        refresh_antigo = login.data["refresh"]

        _pedir_link(client, aluno.matricula)
        uid, token = _link_do_email()
        client.post("/auth/redefinir-senha/", {"uid": uid, "token": token, "new_password": SENHA_FORTE})

        assert client.post("/auth/token/refresh/", {"refresh": refresh_antigo}).status_code == 401


@pytest.mark.django_db
class TestBloqueioPorTentativas:
    def _preparar(self, usuario, senha):
        usuario.set_password(senha)
        usuario.precisa_redefinir_senha = False
        usuario.save()

    def test_bloqueio_de_um_usuario_nao_afeta_outro_no_mesmo_ip(self, aluno, secretaria):
        self._preparar(aluno, "senha-do-aluno-1")
        self._preparar(secretaria, "senha-da-sec-1")
        client = APIClient()
        for _ in range(6):
            client.post("/auth/login/", {"username": secretaria.matricula, "password": "errada"})

        bloqueado = client.post("/auth/login/", {"username": secretaria.matricula, "password": "senha-da-sec-1"})
        assert bloqueado.status_code == 429
        assert bloqueado.data["code"] == "account_locked"

        # Outra pessoa na mesma rede (mesmo IP) continua conseguindo entrar.
        outro = client.post("/auth/login/", {"username": aluno.matricula, "password": "senha-do-aluno-1"})
        assert outro.status_code == 200, (outro.status_code, getattr(outro, "data", outro.content))
