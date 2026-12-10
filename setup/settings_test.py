"""Settings usados pelo pytest: garantem um ambiente de teste sem depender do .env."""
import os

os.environ.setdefault("DEBUG", "True")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production-0123456789")
os.environ.setdefault("GEMINI_API_KEY", "dummy-api-key-for-tests")

from .settings import *  # noqa: E402,F401,F403

# Testes de unidade: SQLite em memória e arquivos em memória.
# Testes de integração (CI): TEST_DATABASE_URL aponta para um PostgreSQL de verdade e
# STORAGE_BUCKET para um bucket S3 (ex.: o local do CI); nesse caso as configurações reais são usadas.
if os.environ.get("TEST_DATABASE_URL"):
    import dj_database_url
    DATABASES = {"default": dj_database_url.parse(os.environ["TEST_DATABASE_URL"])}
    DATABASES["default"]["ATOMIC_REQUESTS"] = True
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:", "ATOMIC_REQUESTS": True}}
if not STORAGE_BUCKET:  # noqa: F405
    STORAGES["default"] = {"BACKEND": "django.core.files.storage.InMemoryStorage"}  # noqa: F405
CELERY_TASK_ALWAYS_EAGER = True
# Os testes rodam dentro de uma transação que nunca é confirmada.
EXECUTAR_APOS_COMMIT_IMEDIATAMENTE = True

# Configuração padrão de e-mail para os testes (isolada do .env local).
EMAIL_ENABLED = True
EMAIL_HOST = "smtp.test.local"
EMAIL_PORT = 2525
EMAIL_HOST_USER = "test-user"
EMAIL_HOST_PASSWORD = "test-password"
DEFAULT_FROM_EMAIL = "notificacoes@ibintern.com.br"

# Limites padrão de exportação nos testes (isolados do .env local).
EXPORTACAO_MAX_EM_ANDAMENTO = 3
EXPORTACAO_MAX_POR_DIA = 10
EXPORTACAO_LIMITE_ITENS = 2000
