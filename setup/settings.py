import os
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')

from django.core.exceptions import ImproperlyConfigured

# Por segurança o padrão é DEBUG desligado; em desenvolvimento defina DEBUG=True no .env.
DEBUG = os.environ.get('DEBUG', 'False') == 'True'

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Defina DJANGO_SECRET_KEY (obrigatória com DEBUG=False).")
    SECRET_KEY = 'django-insecure-dev-only-key'

def _limpar_host(valor: str) -> str:
    host = valor.strip().replace('https://', '').replace('http://', '')
    return host.split('/')[0].strip()


ALLOWED_HOSTS = [_limpar_host(h) for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if _limpar_host(h)]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core.apps.CoreConfig',
    'rest_framework',
    'user_auth',
    'drf_spectacular',
    'django_filters',
    'corsheaders',
    'rest_framework_simplejwt.token_blacklist',
    'axes',
]

# Endereço do Django Admin. Em produção, use um caminho não óbvio (ex.: ADMIN_URL=gestao-7f3k/).
ADMIN_URL = os.environ.get('ADMIN_URL', 'admin/').strip('/') + '/'

# Documentação da API (Swagger/Redoc). Em produção fica fechada por padrão: o mapa completo
# das rotas ajuda quem tenta atacar a API. Libere com API_DOCS_PUBLICAS=True se precisar.
API_DOCS_PUBLICAS = os.environ.get('API_DOCS_PUBLICAS', 'True' if DEBUG else 'False') == 'True'

SPECTACULAR_SETTINGS = {
    'TITLE': 'IbIntern',
    'DESCRIPTION': 'Aplicação de gestão de estágios obrigatórios para IES',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    # Vários modelos têm um campo "status" com opções diferentes: nomes explícitos no schema.
    'ENUM_NAME_OVERRIDES': {
        'StatusProcessoEnum': 'core.enums.StatusProcesso',
        'StatusContratoEnum': 'core.enums.StatusContrato',
        'StatusRelatorioEnum': 'core.enums.StatusRelatorio',
        'StatusEmailEnum': 'core.enums.StatusEmail',
    },
}

MIDDLEWARE = [
    'core.observability.RequestLogMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    # Recusa uploads acima do limite antes de receber o corpo (core/limites.py).
    'core.limites.LimiteUploadMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Respostas de erro sem detalhes (400/401/404/409/429); ver core/respostas_seguras.py.
    # Fica por dentro de Security/XFrame/CORS para que as respostas reescritas também
    # levem os cabeçalhos de segurança.
    'core.respostas_seguras.RespostasSegurasMiddleware',
    'axes.middleware.AxesMiddleware',
]

ROOT_URLCONF = 'setup.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'core' / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'setup.wsgi.application'

AUTH_USER_MODEL = 'core.Usuario'

if os.environ.get('DATABASE_URL', '').strip():
    import dj_database_url
    DATABASES = {
        'default': dj_database_url.config(
            default=os.environ['DATABASE_URL'].strip(),
            # Reaproveita conexões entre requisições (menos latência em picos de acesso).
            conn_max_age=int(os.environ.get('DB_CONN_MAX_AGE', '60')),
            conn_health_checks=True,
        )
    }
    # Com o pooler do Supabase em modo "transaction" (porta 6543), cursores no servidor não funcionam.
    if os.environ.get('DB_TRANSACTION_POOLER', 'False') == 'True':
        DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'] = True
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            # SQLite (uso local): com acessos simultâneos, espera a vez em vez de
            # devolver "database is locked". Produção usa PostgreSQL.
            'OPTIONS': {
                'timeout': 20,
                'transaction_mode': 'IMMEDIATE',
                'init_command': 'PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;',
            },
        }
    }

# Cada requisição é uma transação: ou tudo é gravado, ou nada (ex.: avaliação + status do
# contrato + status do processo). E-mails e tarefas só saem depois do commit (core.transacoes).
DATABASES['default']['ATOMIC_REQUESTS'] = True

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

MEDIA_ROOT = BASE_DIR / 'media'
MEDIA_URL = '/media/'

LANGUAGE_CODE = 'pt-br'

TIME_ZONE = 'America/Sao_Paulo'

USE_I18N = True

USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}

# ── Arquivos (contratos, relatórios e exportações) ──────────────────────────
# Em produção os PDFs ficam num bucket S3 privado (Supabase Storage, AWS S3 ou compatível).
# A API nunca transmite os bytes: ela gera um link temporário assinado e o navegador
# baixa direto do bucket, sem ocupar os processos da API.
# Sem STORAGE_BUCKET, os arquivos ficam em MEDIA_ROOT (uso local).
STORAGE_BUCKET = os.environ.get('STORAGE_BUCKET', '').strip()
# Validade dos links de download (segundos).
STORAGE_LINK_EXPIRA = int(os.environ.get('STORAGE_LINK_EXPIRA', '300'))
# Por quantas horas o arquivo de uma exportação fica disponível para download.
EXPORTACAO_VALIDADE_HORAS = int(os.environ.get('EXPORTACAO_VALIDADE_HORAS') or '24')
# Limites de exportação: pedidos em andamento por pessoa (fila do worker), cota diária
# por pessoa e máximo de itens gerados pelo worker num único arquivo.
EXPORTACAO_MAX_EM_ANDAMENTO = int(os.environ.get('EXPORTACAO_MAX_EM_ANDAMENTO') or '3')
EXPORTACAO_MAX_POR_DIA = int(os.environ.get('EXPORTACAO_MAX_POR_DIA') or '10')
EXPORTACAO_LIMITE_ITENS = int(os.environ.get('EXPORTACAO_LIMITE_ITENS') or '2000')
if STORAGE_BUCKET:
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': STORAGE_BUCKET,
            'endpoint_url': os.environ.get('STORAGE_ENDPOINT_URL') or None,
            'region_name': os.environ.get('STORAGE_REGION') or None,
            'access_key': os.environ.get('STORAGE_ACCESS_KEY') or None,
            'secret_key': os.environ.get('STORAGE_SECRET_KEY') or None,
            # Bucket privado: nada é público, todo acesso é por link assinado.
            'default_acl': None,
            'querystring_auth': True,
            'querystring_expire': STORAGE_LINK_EXPIRA,
            'file_overwrite': False,
            'signature_version': 's3v4',
            # Supabase Storage e buckets locais usam endereçamento por caminho.
            'addressing_style': os.environ.get('STORAGE_ADDRESSING_STYLE', 'path'),
            # URL pública do bucket para os links (útil quando o endpoint interno é outro, ex.: Docker).
            'custom_domain': None,
        },
    }
    if os.environ.get('STORAGE_PUBLIC_ENDPOINT_URL'):
        # Links assinados com o endereço que o navegador enxerga (ex.: http://localhost:9000 no Docker).
        STORAGE_PUBLIC_ENDPOINT_URL = os.environ['STORAGE_PUBLIC_ENDPOINT_URL'].rstrip('/')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Quantos proxies da nossa infraestrutura ficam na frente da API (Render: 1). Define de onde
# sai o IP do cliente no throttling, no bloqueio de login, na auditoria e nos logs.
# 0 = usa a conexão direta (REMOTE_ADDR), como no desenvolvimento local.
NUM_PROXIES = int(os.environ.get('NUM_PROXIES', '0' if DEBUG else '1'))

# Maior corpo de requisição aceito (uploads de PDF de até 5 MB + folga do multipart).
LIMITE_CORPO_REQUISICAO = int(os.environ.get('LIMITE_CORPO_REQUISICAO', str(6 * 1024 * 1024)))
FILE_UPLOAD_HANDLERS = [
    'core.limites.LimiteUploadHandler',
    'django.core.files.uploadhandler.MemoryFileUploadHandler',
    'django.core.files.uploadhandler.TemporaryFileUploadHandler',
]

REST_FRAMEWORK = {
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_AUTHENTICATION_CLASSES': [
        # JWT que também confere a senha atual e se a conta está ativa (user_auth/sessao.py).
        'user_auth.sessao.AutenticacaoJWT',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'EXCEPTION_HANDLER': 'core.observability.drf_exception_handler',
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    # Regra de Negócio/Segurança: Rate Limiting (Throttling)
    # Protege a API contra abuso. O limite anônimo é por IP e vale para o login de
    # toda a rede do campus, por isso não pode ser muito baixo; a força bruta de senha
    # já é bloqueada por usuário pelo django-axes.
    # IP do cliente atrás do proxy (ver NUM_PROXIES e core/rede.py).
    'NUM_PROXIES': NUM_PROXIES,
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.environ.get('THROTTLE_ANON', '300/hour'),
        'user': os.environ.get('THROTTLE_USER', '5000/hour'),
        # Pedidos de "esqueci minha senha" por IP (evita uso para spam de e-mails)
        'recuperar_senha': os.environ.get('THROTTLE_RECUPERAR_SENHA', '5/hour'),
    },
    # OPTIONS não descreve as rotas (o preflight do CORS é respondido antes, pelo corsheaders).
    'DEFAULT_METADATA_CLASS': None,
}
if not DEBUG:
    # Em produção a API só responde JSON (sem a interface navegável do DRF).
    REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = ['rest_framework.renderers.JSONRenderer']

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60), # Token de curta duração por segurança
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'AUTH_HEADER_TYPES': ('Bearer',),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True, # Invalida tokens antigos quando um novo é gerado
    'TOKEN_REFRESH_SERIALIZER': 'user_auth.sessao.RenovarTokenSerializer',
}

# Segurança: O Argon2 é utilizado como hasher primário,
# pois é resistente a ataques de força bruta usando GPUs.
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.Argon2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
]

if not DEBUG:
    # Atrás do proxy do Render/Heroku o HTTPS termina no proxy.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    # Só desligue em ambiente interno de testes sem HTTPS (ex.: teste de carga no CI).
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True') == 'True'
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

def _parse_int_env(var_name: str, default: int | None = None) -> int | None:
    raw = os.environ.get(var_name)
    if raw is None:
        return default
    raw = raw.strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _parse_bool_env(var_name: str, default: bool = False) -> bool:
    raw = os.environ.get(var_name)
    if raw is None:
        return default
    return raw.strip().lower() in ('true', '1', 'yes')


EMAIL_ENABLED = _parse_bool_env('EMAIL_ENABLED', default=True)
EMAIL_FEATURE_FLAG_NAME = 'email_enabled'
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend').strip()
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'sandbox.smtp.mailtrap.io').strip()
EMAIL_PORT = _parse_int_env('EMAIL_PORT', 2525)
EMAIL_HOST_USER = os.environ.get('EMAIL_USER', '').strip()
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_PASSWORD', '').strip()
EMAIL_USE_TLS = _parse_bool_env('EMAIL_USE_TLS', default=True)
EMAIL_USE_SSL = _parse_bool_env('EMAIL_USE_SSL', default=False)
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'notificacoes@ibintern.com.br').strip()
SECRETARIA_DEFAULT_EMAIL = os.environ.get('SECRETARIA_DEFAULT_EMAIL', 'secretaria@ibmec.edu.br').strip()

CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'amqp://guest:guest@localhost:5672//')
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'rpc://')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
# Os logs do worker seguem a configuração LOGGING do Django (mesmo formato e máscaras).
CELERY_WORKER_HIJACK_ROOT_LOGGER = False

# Executa tasks Celery sincronamente (sem broker) por padrão para facilitar testes locais.
# Em modo síncrono, uma falha da IA ou do SMTP não deve virar erro 500 para o usuário.
CELERY_TASK_ALWAYS_EAGER = os.environ.get('CELERY_TASK_ALWAYS_EAGER', 'True') == 'True'
CELERY_TASK_EAGER_PROPAGATES = False

# CORS — apenas as origens do front-end configuradas (a autenticação é por JWT no header).
CORS_ALLOWED_ORIGINS = [
    o.strip().rstrip('/')
    for o in os.environ.get(
        'CORS_ALLOWED_ORIGINS',
        'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://localhost:3000',
    ).split(',')
    if o.strip().rstrip('/')
]
# O front lê o X-Request-ID para mostrar o código do erro ao usuário.
CORS_EXPOSE_HEADERS = ['X-Request-ID', 'Content-Disposition']
CSRF_TRUSTED_ORIGINS = [
    o.strip().rstrip('/') for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip().rstrip('/')
]

# Autenticação: Backend do django-axes DEVE vir antes do backend padrão
AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# UC-01 (Fazer Login): Bloqueio após 5 tentativas consecutivas incorretas
# Regra de Negócio documentada no caso de uso.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1  # Desbloqueia após 1 hora
# Bloqueia a combinação matrícula + IP: impede força bruta sem permitir que um atacante
# bloqueie a conta de um aluno a partir de outra rede.
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]
# O login da API recebe a matrícula no campo "username". Sem isto o axes procuraria o campo
# "matricula" (USERNAME_FIELD), gravaria as falhas sem usuário e bloquearia o IP inteiro.
AXES_USERNAME_FORM_FIELD = 'username'
# Mesmo IP do throttling: X-Forwarded-For forjado não escapa do bloqueio.
AXES_CLIENT_IP_CALLABLE = 'core.rede.ip_do_cliente'
AXES_RESET_ON_SUCCESS = True  # Reseta o contador quando o login é bem-sucedido
AXES_VERBOSE = True

# ── Cache ───────────────────────────────────────────────────────────────────
# Com REDIS_URL o cache é compartilhado entre todos os processos (gunicorn e Celery):
# necessário para o limite de requisições, as feature flags e o cache dos indicadores
# funcionarem de forma consistente em pico de acesso. Sem Redis, usa memória local.
REDIS_URL = os.environ.get('REDIS_URL', '')
if REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
            'KEY_PREFIX': 'ibintern',
            'TIMEOUT': 300,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'ibintern',
            'TIMEOUT': 300,
        }
    }

# Tempo (s) que os indicadores do dashboard ficam em cache. Qualquer alteração em
# alunos, processos, contratos ou relatórios invalida o cache na hora.
CACHE_TTL_INDICADORES = int(os.environ.get('CACHE_TTL_INDICADORES', '300'))

# ── Recuperação de senha ────────────────────────────────────────────────────
# Endereço público do front-end, usado para montar o link enviado por e-mail.
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173').rstrip('/')
# Validade do link de redefinição de senha (segundos).
PASSWORD_RESET_TIMEOUT = int(os.environ.get('PASSWORD_RESET_TIMEOUT', '3600'))

# ── LGPD ────────────────────────────────────────────────────────────────────
# Ao publicar uma nova versão dos Termos de Uso e da Política de Privacidade,
# altere esta versão: todos os usuários precisarão aceitar novamente.
LGPD_VERSAO_TERMOS = os.environ.get('LGPD_VERSAO_TERMOS', '2026.1')

# ── Logs ────────────────────────────────────────────────────────────────────
# LOG_FORMAT=json (padrão em produção) gera uma linha JSON por evento; "text" é mais legível no terminal.
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
LOG_FORMAT = os.environ.get('LOG_FORMAT', 'text' if DEBUG else 'json')
LOG_FILE = os.environ.get('LOG_FILE', '')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'contexto': {'()': 'core.observability.ContextoFilter'},
        'mascarar': {'()': 'core.observability.MascararDadosFilter'},
    },
    'formatters': {
        'json': {'()': 'core.observability.JsonFormatter'},
        'text': {
            'format': '%(asctime)s %(levelname)-7s [%(request_id)s] [user=%(user_id)s] %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': LOG_FORMAT,
            'filters': ['contexto', 'mascarar'],
        },
    },
    'root': {'handlers': ['console'], 'level': LOG_LEVEL},
    'loggers': {
        # O log de acesso é feito pelo RequestLogMiddleware (com request_id e usuário).
        'django.server': {'level': 'WARNING'},
        'django.request': {'level': 'ERROR'},
        'django.db.backends': {'level': 'WARNING'},
        'ibintern': {'level': LOG_LEVEL},
        'core': {'level': LOG_LEVEL},
        'celery': {'level': 'INFO'},
        'axes': {'level': 'WARNING'},
    },
}
if LOG_FILE:
    LOGGING['handlers']['arquivo'] = {
        'class': 'logging.handlers.RotatingFileHandler',
        'filename': LOG_FILE,
        'maxBytes': 10 * 1024 * 1024,
        'backupCount': 5,
        'encoding': 'utf-8',
        'formatter': 'json',
        'filters': ['contexto', 'mascarar'],
    }
    LOGGING['root']['handlers'].append('arquivo')

# ── Monitoramento de erros (Sentry) ─────────────────────────────────────────
# Opcional: com SENTRY_DSN definido, erros da API e das tasks são enviados ao Sentry
# (ou a qualquer serviço compatível, como GlitchTip). Nenhum dado pessoal é enviado:
# sem IP, cookies ou corpo da requisição, e mensagens passam pela mesma máscara dos logs.
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    def _sentry_before_send(event, hint):
        """
        Higieniza qualquer evento de erro antes do envio externo ao Sentry/GlitchTip: mascara CPF,
        e-mail e tokens nas mensagens de exceção e de log, e remove o corpo (`data`) e os filtros
        da URL (`query_string`) para garantir conformidade com a LGPD.

        Recebe:
            event (dict): Payload do erro montado pelo SDK do Sentry.
            hint (dict): Metadados auxiliares da exceção capturada pelo SDK.
        Retorna:
            dict: O próprio `event` já sem dados pessoais sensíveis.
        """
        from core.observability import mascarar
        for excecao in (event.get('exception') or {}).get('values', []):
            if excecao.get('value'):
                excecao['value'] = mascarar(str(excecao['value']))
        if event.get('logentry', {}).get('message'):
            event['logentry']['message'] = mascarar(event['logentry']['message'])
        event.get('request', {}).pop('data', None)
        # Filtros da URL podem conter dados pessoais (ex.: ?cpf=).
        event.get('request', {}).pop('query_string', None)
        return event

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        environment=os.environ.get('SENTRY_ENVIRONMENT', 'producao' if not DEBUG else 'desenvolvimento'),
        traces_sample_rate=float(os.environ.get('SENTRY_TRACES_SAMPLE_RATE', '0.05')),
        send_default_pii=False,
        before_send=_sentry_before_send,
    )
