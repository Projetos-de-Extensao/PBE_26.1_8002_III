"""Settings usados pelo pytest: garantem um ambiente de teste sem depender do .env."""
import os

os.environ.setdefault("DEBUG", "True")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production-0123456789")
os.environ.setdefault("GEMINI_API_KEY", "dummy-api-key-for-tests")

from .settings import *  # noqa: E402,F401,F403

# Testes não usam o banco remoto, mesmo que DATABASE_URL esteja no .env.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:", "ATOMIC_REQUESTS": True}}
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
