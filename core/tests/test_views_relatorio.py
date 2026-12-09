"""
Testes para Envio (Formulário JSON) e Avaliação Manual de Relatórios de Estágio.

Cobre os cenários:
- Envio de relatório via formulário estruturado (`form` com campos obrigatórios + `extras`)
- Abordagem B: campos obrigatórios (`atividades`, `percepcao_evolucao`, `qualidade_orientacao`, `bolsa`) aceitando texto ou bool
- Validação estrita de `extras`: apenas texto (`str`), chaves seguras e bloqueio de campos soltos fora de `extras`
- Segurança Anti-XSS / Script Injection (CWE-79) e Prototype Pollution (CWE-1321)
- Avaliação manual pelo Coordenador com `nota` inteira de 1 a 10
- Trava de reprovação: exige `nota < 5` e `justificativa` preenchida
"""

import logging

import pytest
from rest_framework import status

from core.models import Relatorio, HistoricoAvaliacaoRelatorio
from core.enums import StatusRelatorio, StatusContrato, Veredito, StatusProcesso
from core.observability import CODIGO_ERRO_VALIDACAO, MENSAGEM_ERRO_VALIDACAO


def _assert_erro_padronizado_generico(response):
    """
    Garante CWE-209: todo erro de validação/parsing retorna exatamente o mesmo
    envelope padronizado e genérico, sem refletir chaves arbitrárias nem expor tipos/filtros.
    """
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert set(response.data.keys()) == {"detail", "code", "request_id"}
    assert response.data["detail"] == MENSAGEM_ERRO_VALIDACAO
    assert response.data["code"] == CODIGO_ERRO_VALIDACAO
    assert response.data["request_id"] == response["X-Request-ID"]


def _form_valido(**overrides):
    base = {
        "atividades": "Desenvolvimento de APIs REST em Django e otimização de consultas.",
        "percepcao_evolucao": "Evoluí bastante na modelagem de dados e escrita de testes.",
        "qualidade_orientacao": "Excelente acompanhamento semanal",
        "bolsa": True,
        "extras": {
            "ferramentas": "Python, Django, PostgreSQL e Docker",
            "observacoes_finais": "Reduzi a latência média para < 50ms no 3º período.",
        },
    }
    base.update(overrides)
    return {"form": base}


def _ativar_processo(processo, contrato):
    contrato.status = StatusContrato.APROVADO
    contrato.save()
    processo.status = StatusProcesso.EM_ANDAMENTO
    processo.save()


# ── Envio de Relatório (Formulário JSON) ─────────────────────────────

@pytest.mark.django_db
class TestUploadRelatorio:

    def test_envio_relatorio_form_valido(self, api_client, processo, contrato):
        """Envio de formulário válido com campos obrigatórios e extras de texto retorna 201."""
        _ativar_processo(processo, contrato)

        payload = _form_valido()
        response = api_client.post(
            f"/processo/{processo.id}/relatorio/",
            payload,
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        relatorio = Relatorio.objects.get(processo_id=processo)
        assert relatorio.status == StatusRelatorio.AGUARDANDO_VALIDACAO
        assert relatorio.form["bolsa"] is True
        assert relatorio.form["extras"]["ferramentas"] == "Python, Django, PostgreSQL e Docker"
        # Garante que texto técnico legítimo com '<' e 'º' é preservado
        assert "< 50ms" in relatorio.form["extras"]["observacoes_finais"]
        assert "3º período" in relatorio.form["extras"]["observacoes_finais"]

    def test_envio_relatorio_sem_extras_assume_dict_vazio(self, api_client, processo, contrato):
        """Campo `extras` é opcional e assume `{}` quando omitido; campos principais aceitam bool ou texto."""
        _ativar_processo(processo, contrato)

        payload = {
            "form": {
                "atividades": "Implementação de rotinas de backend.",
                "percepcao_evolucao": True,
                "qualidade_orientacao": "Boa",
                "bolsa": "Sim, auxílio transporte e bolsa",
            }
        }
        response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        relatorio = Relatorio.objects.get(processo_id=processo)
        assert relatorio.form["extras"] == {}
        assert relatorio.form["percepcao_evolucao"] is True

    def test_envio_relatorio_processo_inexistente(self, api_client):
        """Envio para processo inexistente retorna 404."""
        response = api_client.post("/processo/99999/relatorio/", _form_valido(), format="json")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_envio_relatorio_processo_inativo(self, api_client, processo, contrato):
        """Envio de relatório para processo com status inativo (ex: REPROVADO) retorna 400."""
        processo.status = StatusProcesso.REPROVADO
        processo.save()

        response = api_client.post(f"/processo/{processo.id}/relatorio/", _form_valido(), format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize("campo_faltante", [
        "atividades", "percepcao_evolucao", "qualidade_orientacao", "bolsa"
    ])
    def test_campos_obrigatorios_do_form(self, api_client, processo, contrato, campo_faltante):
        """Ausência de qualquer um dos 4 campos obrigatórios retorna 400."""
        _ativar_processo(processo, contrato)
        payload = _form_valido()
        del payload["form"][campo_faltante]

        response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")
        _assert_erro_padronizado_generico(response)
        assert campo_faltante not in str(response.data)

    def test_rejeita_campo_extra_solto_fora_de_extras(self, api_client, processo, contrato, caplog):
        """Qualquer campo extra enviado fora de `extras` é rejeitado com 400 genérico e logado internamente."""
        _ativar_processo(processo, contrato)
        payload = _form_valido(campo_solto="valor qualquer")

        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        assert "campo_solto" not in str(response.data)
        assert any("campos_nao_permitidos" in r.getMessage() for r in caplog.records)

    @pytest.mark.parametrize("valor_nao_texto", [123, 45.6, True, False, ["item"], {"aninhado": "x"}, None])
    def test_extras_aceita_estritamente_texto(self, api_client, processo, contrato, valor_nao_texto, caplog):
        """Campos dentro de `extras` devem ser estritamente `str`, sem expor tipos internos ao cliente."""
        _ativar_processo(processo, contrato)
        payload = _form_valido(extras={"pergunta_extra": valor_nao_texto})

        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        assert "dict" not in str(response.data) and "string" not in str(response.data)
        assert any("tipo_invalido" in r.getMessage() for r in caplog.records)


# ── Segurança Anti-XSS / Script Injection (CWE-79 / CWE-1321) ────────

@pytest.mark.django_db
class TestSegurancaFormRelatorio:

    @pytest.mark.parametrize("payload_malicioso", [
        "<script>alert('xss')</script>",
        "<img src=x onerror=alert(1)>",
        "<svg/onload=alert(1)>",
        "javascript:alert(document.cookie)",
        "java\n\tscript:alert(1)",
        "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
        "&lt;script&gt;alert(1)&lt;/script&gt;",
        "＜script＞alert(1)＜/script＞",
        "Texto com onclick=alert(1) embutido",
        "Texto com null byte \x00 escondido",
    ])
    def test_bloqueia_scripts_maliciosos_em_extras_e_campos_principais(
        self, api_client, processo, contrato, payload_malicioso, caplog
    ):
        """ABUSE CASE (CWE-79): Stored XSS / Script Injection deve ser rejeitado com 400."""
        _ativar_processo(processo, contrato)

        # 1. Tentativa em `extras`
        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            resp_extra = api_client.post(
                f"/processo/{processo.id}/relatorio/",
                _form_valido(extras={"comentario": payload_malicioso}),
                format="json",
            )
        _assert_erro_padronizado_generico(resp_extra)

        # 2. Tentativa em campo obrigatório (`atividades`)
        resp_principal = api_client.post(
            f"/processo/{processo.id}/relatorio/",
            _form_valido(atividades=payload_malicioso),
            format="json",
        )
        _assert_erro_padronizado_generico(resp_principal)
        assert resp_extra.data.keys() == resp_principal.data.keys()
        assert resp_extra.data["detail"] == resp_principal.data["detail"]
        assert not Relatorio.objects.filter(processo_id=processo).exists()
        assert any(r.name == "ibintern.errors" for r in caplog.records)

    @pytest.mark.parametrize("chave_maliciosa", [
        "__proto__",
        "constructor",
        "prototype",
        "__dunder",
        "<script>",
        "chave com espaco",
        "chave.ponto",
    ])
    def test_bloqueia_chaves_maliciosas_em_extras(
        self, api_client, processo, contrato, chave_maliciosa, caplog
    ):
        """
        ABUSE CASE (CWE-1321 / CWE-209): Prototype Pollution e chaves inválidas em `extras`
        retornam 400 genérico sem refletir a chave maliciosa nem revelar a regra de segurança,
        registrando o código real no log do servidor.
        """
        _ativar_processo(processo, contrato)
        payload = _form_valido(extras={chave_maliciosa: "Texto válido"})

        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        assert chave_maliciosa not in str(response.data)
        assert "segurança" not in str(response.data).lower()
        assert any(
            getattr(r, "codigo_validacao", None) in ("chave_extra_proibida", "chave_extra_invalida")
            for r in caplog.records
        )

    def test_previne_log_injection_em_chaves_maliciosas(self, api_client, processo, contrato, caplog):
        """ABUSE CASE (CWE-117): Quebras de linha enviadas por atacante não forjam novas linhas no log."""
        _ativar_processo(processo, contrato)
        payload = _form_valido(extras={"linha1\n2026-12-08 INFO LOG_FORJADO": "Texto válido"})

        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post(f"/processo/{processo.id}/relatorio/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        mensagens = [r.getMessage() for r in caplog.records if r.name == "ibintern.errors"]
        assert mensagens
        assert all("\n" not in msg and "\r" not in msg for msg in mensagens)


# ── Avaliação de Relatório pelo Coordenador ──────────────────────────

@pytest.mark.django_db
class TestAvaliarRelatorio:

    @pytest.mark.parametrize("nota_aprovacao", [1, 4, 7, 10])
    def test_aprovar_relatorio_com_qualquer_nota_de_1_a_10(
        self, api_client, relatorio, coordenador, nota_aprovacao
    ):
        """Na aprovação, qualquer nota inteira de 1 a 10 é aceita sem alterar o veredito."""
        api_client.force_authenticate(user=coordenador)
        payload = {
            "observacoes": "Relatório completo e adequado.",
            "veredito": Veredito.APROVADO.value,
            "nota": nota_aprovacao,
            "relatorio_id": relatorio.id,
        }
        response = api_client.post("/relatorio/avaliar/", payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED

        relatorio.refresh_from_db()
        assert relatorio.status == StatusRelatorio.APROVADO
        assert relatorio.processo_id.status == StatusProcesso.CONCLUIDO
        historico = HistoricoAvaliacaoRelatorio.objects.get(relatorio_id=relatorio)
        assert historico.nota == nota_aprovacao

    @pytest.mark.parametrize("nota_reprovacao", [1, 2, 3, 4])
    def test_reprovar_relatorio_com_nota_menor_que_5(
        self, api_client, relatorio, coordenador, nota_reprovacao
    ):
        """Reprovação com nota < 5 (1 a 4) e justificativa atualiza status para REPROVADO."""
        api_client.force_authenticate(user=coordenador)
        payload = {
            "observacoes": "Horas insuficientes.",
            "justificativa": "Falta detalhamento das atividades técnicas.",
            "veredito": Veredito.REPROVADO.value,
            "nota": nota_reprovacao,
            "relatorio_id": relatorio.id,
        }
        response = api_client.post("/relatorio/avaliar/", payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED

        relatorio.refresh_from_db()
        assert relatorio.status == StatusRelatorio.REPROVADO
        historico = HistoricoAvaliacaoRelatorio.objects.get(relatorio_id=relatorio)
        assert historico.nota == nota_reprovacao

    @pytest.mark.parametrize("nota_invalida_reprovacao", [5, 6, 8, 10])
    def test_reprovar_relatorio_com_nota_maior_ou_igual_a_5_falha(
        self, api_client, relatorio, coordenador, nota_invalida_reprovacao, caplog
    ):
        """Em caso de reprovação, nota >= 5 retorna 400 genérico e loga o motivo real."""
        api_client.force_authenticate(user=coordenador)
        payload = {
            "observacoes": "Incompatível.",
            "justificativa": "Relatório insuficiente.",
            "veredito": Veredito.REPROVADO.value,
            "nota": nota_invalida_reprovacao,
            "relatorio_id": relatorio.id,
        }
        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post("/relatorio/avaliar/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        assert any("nota_incompativel_reprovacao" in r.getMessage() for r in caplog.records)

    @pytest.mark.parametrize("nota_fora_faixa", [0, -1, 11, 8.5, True, "abc", None])
    def test_avaliar_relatorio_com_nota_invalida_falha(
        self, api_client, relatorio, coordenador, nota_fora_faixa, caplog
    ):
        """Nota fora do intervalo inteiro 1..10 (ou não inteira/booleana/nula) retorna 400 genérico."""
        api_client.force_authenticate(user=coordenador)
        payload = {
            "observacoes": "Teste",
            "veredito": Veredito.APROVADO.value,
            "nota": nota_fora_faixa,
            "relatorio_id": relatorio.id,
        }
        with caplog.at_level(logging.WARNING, logger="ibintern.errors"):
            response = api_client.post("/relatorio/avaliar/", payload, format="json")

        _assert_erro_padronizado_generico(response)
        assert any(r.name == "ibintern.errors" for r in caplog.records)

    def test_nao_permite_reavaliar_relatorio_ja_avaliado(self, api_client, relatorio, coordenador):
        """Um relatório já avaliado pelo coordenador não pode receber segunda avaliação."""
        api_client.force_authenticate(user=coordenador)
        payload = {
            "observacoes": "Aprovado.",
            "veredito": Veredito.APROVADO.value,
            "nota": 9,
            "relatorio_id": relatorio.id,
        }
        assert api_client.post("/relatorio/avaliar/", payload, format="json").status_code == status.HTTP_201_CREATED
        segunda = api_client.post("/relatorio/avaliar/", payload, format="json")
        assert segunda.status_code == status.HTTP_400_BAD_REQUEST

    def test_avaliar_relatorio_sem_dados(self, api_client, coordenador):
        """Avaliação sem dados obrigatórios retorna 400."""
        api_client.force_authenticate(user=coordenador)
        response = api_client.post("/relatorio/avaliar/", {})
        assert response.status_code == status.HTTP_400_BAD_REQUEST
