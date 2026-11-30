FROM python:3.12-slim

# Evita prompts interativos e bufferiza stdout/stderr
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

# Instala uv (gerenciador de pacotes) em versão fixa
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /uvx /usr/local/bin/

WORKDIR /app

# Copia arquivos de dependência primeiro (cache de camada Docker)
COPY pyproject.toml uv.lock ./

# Instala apenas as dependências de runtime (sem testes nem documentação)
RUN uv sync --frozen --no-default-groups --no-install-project

# Copia o restante do código da aplicação
COPY . .

RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

EXPOSE 8000

# Produção: gunicorn. O docker-compose sobrescreve com runserver para desenvolvimento.
CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn setup.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-3}"]
