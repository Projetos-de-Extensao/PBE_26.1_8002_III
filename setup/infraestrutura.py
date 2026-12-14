"""
Validação obrigatória das variáveis de ambiente de infraestrutura na subida da aplicação.

Fora do servidor local de desenvolvimento (`manage.py runserver`) e da suíte de testes (`pytest`),
nenhum processo de execução real — Gunicorn/WSGI, Uvicorn/ASGI ou worker/beat do Celery — pode
subir usando fallbacks locais (SQLite, cache em memória, pasta `media/` ou Celery síncrono).
"""
import os
import sys
from pathlib import Path, PurePosixPath

from django.core.exceptions import ImproperlyConfigured

VARIAVEIS_INFRA_OBRIGATORIAS = (
    ("DJANGO_SECRET_KEY", "chave criptográfica do Django"),
    ("ALLOWED_HOSTS", "hosts autorizados a acessar a API"),
    ("CORS_ALLOWED_ORIGINS", "origens autorizadas do front-end"),
    ("DATABASE_URL", "conexão com o banco de dados PostgreSQL"),
    ("REDIS_URL", "conexão com o Redis para cache, feature flags e throttling"),
    ("CELERY_BROKER_URL", "conexão com a fila/broker do Celery (RabbitMQ ou Redis)"),
    ("CELERY_TASK_ALWAYS_EAGER", "execução assíncrona via fila (deve ser False)"),
    ("STORAGE_BUCKET", "nome do bucket S3 privado de arquivos"),
    ("STORAGE_ACCESS_KEY", "chave de acesso do bucket S3"),
    ("STORAGE_SECRET_KEY", "chave secreta do bucket S3"),
)

_CHAVES_EXEMPLO_INSEGURAS = {
    "change-me-to-a-random-secret-key",
    "django-insecure-dev-only-key",
}


def em_modo_desenvolvimento_ou_teste(argv=None, environ=None) -> bool:
    """
    Identifica se o processo atual está rodando em `manage.py runserver` ou sob o `pytest`,
    únicos cenários de execução em que os fallbacks locais sem infraestrutura completa são aceitos.

    Recebe:
        argv (Sequence[str] | None): Argumentos de linha de comando (usa `sys.argv` quando omitido).
        environ (Mapping[str, str] | None): Variáveis de ambiente (usa `os.environ` quando omitido).
    Retorna:
        bool: `True` se estiver em `runserver` ou `pytest`; `False` nos servidores/workers reais.
    """
    args = list(sys.argv if argv is None else argv)
    env = os.environ if environ is None else environ

    if any(arg in ("runserver", "runserver_plus") for arg in args[1:]):
        return True

    if env.get("DJANGO_SETTINGS_MODULE") == "setup.settings_test":
        return True

    if args and Path(args[0]).stem.lower() in ("pytest", "py.test"):
        return True

    if argv is None and environ is None and "pytest" in sys.modules:
        return True

    return False


def invocado_via_cli_celery(argv=None) -> bool:
    """
    Detecta se o interpretador Python foi iniciado pelo executável/módulo de linha de comando do Celery
    (ex.: `celery -A setup worker` ou `python -m celery -A setup beat`), diferenciando-o de comandos
    do `manage.py` que apenas importam `setup/__init__.py`.

    Recebe:
        argv (Sequence[str] | None): Argumentos de linha de comando (usa `sys.argv` quando omitido).
    Retorna:
        bool: `True` quando o processo principal é a CLI do Celery; `False` caso contrário.
    """
    args = list(sys.argv if argv is None else argv)
    if not args or not args[0]:
        return False
    # Normaliza as barras: no Linux, `Path` não reconhece a barra invertida como separador, e um
    # caminho do Windows (pasta Scripts do venv) viraria um nome só e não seria reconhecido.
    caminho = PurePosixPath(args[0].replace("\\", "/"))
    if caminho.stem.lower() == "celery":
        return True
    partes = [p.lower() for p in caminho.parts]
    return caminho.name.lower() == "__main__.py" and "celery" in partes


def problemas_infraestrutura(environ=None, debug: bool | None = None) -> list[str]:
    """
    Inspeciona as variáveis de ambiente exigidas para operar a infraestrutura completa (rede/segurança,
    PostgreSQL, Redis, fila/worker do Celery e bucket S3) e lista todas as ausências ou valores inválidos.

    Recebe:
        environ (Mapping[str, str] | None): Dicionário de variáveis de ambiente (padrão `os.environ`).
        debug (bool | None): Indica se `DEBUG` está ativo (se `None`, interpreta `environ['DEBUG']`).
    Retorna:
        list[str]: Descrições objetivas de cada variável ausente ou mal configurada (vazia se tudo válido).
    """
    env = os.environ if environ is None else environ
    if debug is None:
        is_debug = env.get("DEBUG", "False").strip().lower() in ("true", "1", "yes")
    else:
        is_debug = debug

    problemas = []
    for nome, descricao in VARIAVEIS_INFRA_OBRIGATORIAS:
        valor = (env.get(nome) or "").strip()
        if not valor:
            problemas.append(f"- {nome}: não definida ({descricao}).")
            continue

        if nome == "DJANGO_SECRET_KEY" and not is_debug and valor in _CHAVES_EXEMPLO_INSEGURAS:
            problemas.append(f"- {nome}: usa valor padrão inseguro de exemplo com DEBUG=False.")
        elif nome in ("ALLOWED_HOSTS", "CORS_ALLOWED_ORIGINS"):
            itens = [item.strip() for item in valor.split(",") if item.strip()]
            if not itens:
                problemas.append(f"- {nome}: lista vazia ({descricao}).")
        elif nome == "CELERY_TASK_ALWAYS_EAGER":
            if valor.lower() not in ("false", "0", "no"):
                problemas.append(
                    "- CELERY_TASK_ALWAYS_EAGER: deve ser False fora do runserver para usar a fila e o worker do Celery."
                )

    return problemas


def validar_infraestrutura_obrigatoria(contexto: str = "servidor", argv=None, environ=None) -> None:
    """
    Impede a subida de processos reais (WSGI/Gunicorn, ASGI ou Celery worker/beat) caso falte qualquer
    variável de ambiente de infraestrutura obrigatória, mantendo liberados `manage.py runserver` e `pytest`.

    Recebe:
        contexto (str): Nome do ponto de entrada em inicialização (ex.: `"WSGI"`, `"ASGI"`, `"Celery"`).
        argv (Sequence[str] | None): Argumentos de linha de comando para verificação de modo (opcional).
        environ (Mapping[str, str] | None): Ambiente a validar (quando `None`, carrega `.env` via settings).
    Retorna:
        None: Não retorna valor; levanta `ImproperlyConfigured` bloqueando o boot se houver pendências.
    """
    if environ is None:
        from django.conf import settings

        # Força a avaliação das settings do Django (que executa load_dotenv no .env local, se existir).
        _ = settings.DEBUG

    if em_modo_desenvolvimento_ou_teste(argv=argv, environ=environ):
        return

    problemas = problemas_infraestrutura(environ=environ)
    if problemas:
        detalhes = "\n".join(problemas)
        raise ImproperlyConfigured(
            f"Subida bloqueada ({contexto}): variáveis de ambiente de infraestrutura ausentes ou inválidas.\n"
            f"Fora do 'manage.py runserver', defina toda a infraestrutura (Banco, Redis, Fila/Celery, S3 e Rede):\n"
            f"{detalhes}"
        )
