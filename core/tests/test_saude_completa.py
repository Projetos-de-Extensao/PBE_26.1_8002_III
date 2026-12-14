"""Testes de /saude/completa/ (rota do monitor de disponibilidade)."""
from unittest import mock

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from core import saude
from core.armazenamento import armazenamento_remoto


@pytest.fixture(autouse=True)
def _limpa_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestSaudeCompleta:
    def test_sem_fila_mostra_desligado(self, settings):
        settings.CELERY_TASK_ALWAYS_EAGER = True
        resp = APIClient().get("/saude/completa/")
        assert resp.status_code == 200
        assert resp.json() == {
            "status": "ok", "banco": "ok", "cache": "ok",
            "fila": "desligado", "worker": "desligado",
            # No job de integração do CI há um bucket S3 real, e ele precisa responder.
            "armazenamento": "ok" if armazenamento_remoto() else "desligado",
        }

    def test_componente_fora_do_ar_responde_503_sem_detalhes(self):
        with mock.patch.object(saude, "_banco", side_effect=RuntimeError("senha errada no host x")):
            resp = APIClient().get("/saude/completa/")
        assert resp.status_code == 503
        corpo = resp.json()
        assert corpo["status"] == "falha" and corpo["banco"] == "falha"
        assert "senha" not in resp.content.decode()

    def test_worker_parado_e_detectado(self, settings):
        settings.CELERY_TASK_ALWAYS_EAGER = False
        with mock.patch.object(saude, "_fila", return_value="ok"), \
                mock.patch("setup.celery.app.control.ping", return_value=[]):
            resp = APIClient().get("/saude/completa/")
        assert resp.status_code == 503
        assert resp.json()["worker"] == "falha"

    def test_resultado_fica_em_cache(self):
        with mock.patch.object(saude, "_banco", return_value="ok") as banco:
            APIClient().get("/saude/completa/")
            APIClient().get("/saude/completa/")
        assert banco.call_count == 1

    def test_saude_simples_continua_leve(self):
        with mock.patch.object(saude, "_worker") as worker:
            assert APIClient().get("/saude/").status_code == 200
        worker.assert_not_called()
