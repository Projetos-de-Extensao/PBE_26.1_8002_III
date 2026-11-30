<h1 align="center">📄 IbIntern — Gestão de Documentação de Estágio Obrigatório</h1>

<p align="center">
  <em>Aplicação completa (API + front-end) para automatizar o fluxo de documentação de estágio do Ibmec</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Django-6.x-092E20?logo=django&logoColor=white" alt="Django">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" alt="React">
  <img src="https://img.shields.io/badge/PostgreSQL-Supabase-3FCF8E?logo=supabase&logoColor=white" alt="Supabase">
  <img src="https://img.shields.io/badge/Gemini_API-AI-8E75B2?logo=google&logoColor=white" alt="Gemini">
</p>

---

## 📋 Sobre o Projeto

Este projeto foi desenvolvido durante a disciplina de **Projeto Back-End 26.1** com o objetivo de solucionar os gargalos operacionais enfrentados pela **Secretaria** do Ibmec na gestão e na validação da documentação de estágio obrigatório.

Atualmente, o processo de estágio envolve diversas tarefas manuais, burocráticas e repetitivas, o que aumenta a incidência de erros e a necessidade de retrabalho. Nossa solução visa **automatizar esses fluxos** e **reduzir a complexidade** associada ao recebimento, versionamento e validação de documentos.

### Funcionalidades

| Perfil | O que pode fazer |
|--------|------------------|
| **Aluno** | Iniciar processo de estágio, enviar contrato (TCE) e relatório em PDF, acompanhar a linha do tempo das avaliações e cadastrar a grade horária. |
| **Secretaria** | Ver todos os processos, validar ou reprovar contratos, cadastrar alunos, consultar o histórico das próprias avaliações e acessar os **Dashboards**. |
| **Coordenação** | Ver os alunos e processos **da sua área**, avaliar relatórios, consultar o histórico das próprias avaliações e acessar os **Dashboards**. |

Também há automações com IA (Gemini): leitura dos dados do contrato, validação das regras da Lei do Estágio (11.788/08) e avaliação do relatório frente à ementa do curso. Elas são ativadas por *feature flags* no Django Admin.

### 📊 Dashboards (análise de dados dos alunos)

A tela **Dashboards** do front-end (`/dashboards`) mostra os indicadores calculados pela própria API, no endpoint `GET /dashboard/indicadores/`. Não há dependência de ferramenta externa de BI.

- % de alunos elegíveis (a partir do 3º período) com estágio em andamento
- Alunos estagiando por período, por unidade e por curso
- Processos abertos por mês (6, 12 ou 24 meses)
- Processos, contratos e relatórios por status
- Contratos e relatórios aguardando análise, contratos com conflito de grade e relatórios fora do prazo
- Duração média dos contratos aprovados e taxa de aprovação das avaliações
- Empresas com mais estagiários

A **Secretaria** vê todos os alunos; o **Coordenador** vê apenas os alunos dos cursos da sua área.

---

## 👥 Equipe

| Membro | Papel |
|--------|-------|
| Bernardo | Desenvolvedor |
| Caio | Desenvolvedor |
| Daniel | Desenvolvedor |
| Lucas | Desenvolvedor |
| Otto | Desenvolvedor |

**Cliente:** CASA e Secretaria do Ibmec

---

## 🛠️ Tecnologias

| Camada | Tecnologia |
|--------|------------|
| API | Python 3.12, Django 6, Django REST Framework, SimpleJWT, drf-spectacular (Swagger) |
| Tarefas assíncronas | Celery + RabbitMQ |
| Cache | Redis |
| Banco de dados | PostgreSQL (Supabase em produção; container local no Docker; SQLite sem configuração) |
| IA | Google Gemini |
| Front-end | React 19, TanStack Start/Router/Query, Tailwind CSS, shadcn/ui, Recharts |

---

## 📂 Estrutura do Repositório

```
.
├── core/                 # App principal da API (models, views, serializers, tasks, testes)
│   ├── dashboard_views.py    # Endpoint de indicadores do dashboard
│   └── services/indicadores.py
├── user_auth/            # Login, primeiro acesso, logout e /auth/me/
├── setup/                # Configurações do Django e do Celery
├── frontend/ibintern/    # Front-end React (Vite + TanStack Start)
├── docs/                 # Documentação do projeto (MkDocs)
├── docker-compose.yml    # Ambiente completo: API, worker, RabbitMQ, PostgreSQL e front
└── seed.py               # Dados de demonstração (não apaga nada; use --reset para limpar)
```

---

## 🚀 Como Executar

### Método 1: Docker Compose (recomendado)

Sobe tudo de uma vez: API Django, worker Celery, RabbitMQ, PostgreSQL local e o front-end.

**Pré-requisito:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado e rodando.

```bash
git clone https://github.com/Projetos-de-Extensao/PBE_26.1_8002_III.git
cd PBE_26.1_8002_III
cp .env.example .env        # opcional: preencha GEMINI_API_KEY para as automações de IA
docker compose up --build
```

| Serviço | Endereço |
|---------|----------|
| Front-end | http://localhost:5173 |
| API / Swagger | http://localhost:8000/api/docs/ |
| RabbitMQ | http://localhost:15672 (guest / guest) |

O banco é populado automaticamente com usuários de teste (senha `senha123`):

| Perfil | Matrícula |
|--------|-----------|
| Secretaria | `sec01` |
| Coordenação | `coord01` |
| Aluno | `aluno01`, `aluno02`, `aluno03` |

> Para usar o **Supabase** em vez do PostgreSQL local, defina `DATABASE_URL` no `.env`.
> O seed só cria o que falta; ele **não apaga** dados. Para não rodar o seed, use `SEED_ON_START=False`.

### Método 2: Execução local (desenvolvimento)

**Pré-requisitos:** [uv](https://docs.astral.sh/uv/), Node.js 22+ e, opcionalmente, RabbitMQ (sem ele, use `CELERY_TASK_ALWAYS_EAGER=True`).

**API:**

```bash
uv sync                                   # instala dependências (inclui testes e docs)
cp .env.example .env                      # DEBUG=True; sem DATABASE_URL usa SQLite
uv run python manage.py migrate
uv run python seed.py                     # dados de demonstração
uv run python manage.py runserver         # http://localhost:8000/api/docs/
uv run celery -A setup worker -l info     # (outro terminal, se CELERY_TASK_ALWAYS_EAGER=False)
```

**Front-end:**

```bash
cd frontend/ibintern
cp .env.example .env                      # VITE_API_BASE_URL=http://localhost:8000
npm ci
npm run dev                               # http://localhost:5173
```

### Testes e verificações

```bash
uv run pytest                             # testes da API

cd frontend/ibintern
npm run lint && npx tsc --noEmit          # qualidade e tipos do front
npm test                                  # testes unitários do front (Vitest)
npm run build                             # build de produção
```

**Testes de ponta a ponta (Playwright):** com a API rodando com o `seed.py` e o front em `npm run dev`:

```bash
cd frontend/ibintern
npx playwright install chromium           # uma vez (ou use um navegador já instalado: PW_CHANNEL=msedge)
npm run test:e2e
```

O GitHub Actions roda tudo isso, inclusive os testes de ponta a ponta, em todo push e pull request para `main` e `develop`.

### Documentação (MkDocs)

```bash
uv run mkdocs serve
```

---

## 🔎 Logs, cache e LGPD

- **Logs:** uma linha por requisição (JSON em produção) com `request_id`, usuário, rota, status e tempo. CPF, e-mail e tokens são mascarados. O código da requisição aparece para o usuário em caso de erro.
- **Auditoria:** login, envios, avaliações, downloads e exportações ficam registrados no banco (Django Admin → Registros de auditoria).
- **Cache:** Redis (`REDIS_URL`) para os indicadores do dashboard, o limite de requisições e as feature flags; o cache é invalidado a cada alteração nos dados.
- **LGPD:** aceite dos termos com data e versão, página `/privacidade`, exportação dos dados do titular em *Meu perfil*, e CPF/e-mail removidos antes do envio ao Gemini.

Detalhes e pendências que dependem da instituição: [docs/Transicao/operacao_lgpd.md](docs/Transicao/operacao_lgpd.md).

---

## ☁️ Deploy

- **API (Render):** build command `./build.sh`; start command `gunicorn setup.wsgi:application --bind 0.0.0.0:$PORT`; health check `/saude/`.
  Variáveis obrigatórias: `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL`, `CORS_ALLOWED_ORIGINS` (URL do front) e `GEMINI_API_KEY`.
  Recomendadas para pico de acesso: `REDIS_URL` e `WEB_CONCURRENCY`; com o pooler do Supabase (porta 6543), `DB_TRANSACTION_POOLER=True`.
- **Imagem Docker da API:** o `Dockerfile` roda `migrate` e `gunicorn` (com arquivos estáticos servidos pelo WhiteNoise).
- **Front-end:** é um servidor Node com renderização no servidor (SSR). `npm run build` gera a pasta `.output/` e `npm start` sobe o site (porta `PORT`, padrão 3000).
  Defina `VITE_API_BASE_URL` com a URL pública da API **antes do build** e inclua a URL do front em `CORS_ALLOWED_ORIGINS` e `FRONTEND_URL` da API.
  Com Docker: `docker build --target prod --build-arg VITE_API_BASE_URL=https://sua-api -t ibintern-front frontend/ibintern`.
