import os
import subprocess
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

from setup.infraestrutura import (
    VARIAVEIS_INFRA_OBRIGATORIAS,
    invocado_via_cli_celery,
    validar_infraestrutura_obrigatoria,
)


def _env_completa() -> dict[str, str]:
    return {
        "DEBUG": "False",
        "DJANGO_SECRET_KEY": "chave-forte-de-producao-para-teste-de-subida-0123456789",
        "ALLOWED_HOSTS": "api.ibintern.com.br",
        "CORS_ALLOWED_ORIGINS": "https://app.ibintern.com.br",
        "DATABASE_URL": "postgresql://ibintern:segredo@db:5432/ibintern",
        "REDIS_URL": "redis://redis:6379/0",
        "CELERY_BROKER_URL": "amqp://guest:guest@rabbitmq:5672//",
        "CELERY_TASK_ALWAYS_EAGER": "False",
        "STORAGE_BUCKET": "ibintern-prod",
        "STORAGE_ACCESS_KEY": "access-key-teste",
        "STORAGE_SECRET_KEY": "secret-key-teste",
    }


class TestValidacaoInfraestruturaStartup:
    def test_sobe_quando_toda_infraestrutura_esta_definida(self):
        validar_infraestrutura_obrigatoria(
            contexto="WSGI",
            argv=["gunicorn", "setup.wsgi:application"],
            environ=_env_completa(),
        )

    @pytest.mark.parametrize("variavel,_descricao", VARIAVEIS_INFRA_OBRIGATORIAS)
    def test_bloqueia_subida_se_faltar_qualquer_variavel_obrigatoria(self, variavel, _descricao):
        env = _env_completa()
        env[variavel] = "   "

        with pytest.raises(ImproperlyConfigured) as exc:
            validar_infraestrutura_obrigatoria(
                contexto="WSGI",
                argv=["gunicorn", "setup.wsgi:application"],
                environ=env,
            )

        assert variavel in str(exc.value)

    def test_bloqueia_subida_se_celery_estiver_em_modo_eager(self):
        env = _env_completa()
        env["CELERY_TASK_ALWAYS_EAGER"] = "True"

        with pytest.raises(ImproperlyConfigured) as exc:
            validar_infraestrutura_obrigatoria(
                contexto="Celery",
                argv=["celery", "-A", "setup", "worker"],
                environ=env,
            )

        assert "CELERY_TASK_ALWAYS_EAGER" in str(exc.value)

    def test_bloqueia_chave_secreta_de_exemplo_em_producao(self):
        env = _env_completa()
        env["DJANGO_SECRET_KEY"] = "change-me-to-a-random-secret-key"

        with pytest.raises(ImproperlyConfigured) as exc:
            validar_infraestrutura_obrigatoria(
                contexto="WSGI",
                argv=["gunicorn", "setup.wsgi:application"],
                environ=env,
            )

        assert "DJANGO_SECRET_KEY" in str(exc.value)

    def test_runserver_continua_liberado_sem_redis_fila_ou_s3(self):
        validar_infraestrutura_obrigatoria(
            contexto="WSGI",
            argv=["manage.py", "runserver", "0.0.0.0:8000"],
            environ={"DEBUG": "True"},
        )

    @pytest.mark.parametrize(
        "argv,esperado",
        [
            (["celery", "-A", "setup", "worker", "-l", "info"], True),
            (["/usr/local/bin/celery", "-A", "setup", "beat"], True),
            (["C:\\venv\\Scripts\\celery.exe", "-A", "setup", "worker"], True),
            (["C:\\venv\\Lib\\site-packages\\celery\\__main__.py", "-A", "setup", "worker"], True),
            (["manage.py", "runserver"], False),
            (["manage.py", "collectstatic", "--noinput"], False),
        ],
    )
    def test_deteccao_cli_celery(self, argv, esperado):
        assert invocado_via_cli_celery(argv) is esperado

    def test_wsgi_e_cli_celery_falham_no_boot_real_sem_infra(self):
        env = os.environ.copy()
        env.pop("DJANGO_SETTINGS_MODULE", None)
        for chave, _ in VARIAVEIS_INFRA_OBRIGATORIAS:
            env[chave] = ""
        env["DEBUG"] = "True"
        env["DJANGO_SECRET_KEY"] = "chave-dev"

        proc_wsgi = subprocess.run(
            [sys.executable, "-c", "import setup.wsgi"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc_wsgi.returncode != 0
        assert "ImproperlyConfigured" in proc_wsgi.stderr
        assert "REDIS_URL" in proc_wsgi.stderr
        assert "CELERY_BROKER_URL" in proc_wsgi.stderr

        proc_celery = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.argv = ['celery', '-A', 'setup', 'worker']; import setup.celery",
            ],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc_celery.returncode != 0
        assert "ImproperlyConfigured" in proc_celery.stderr
