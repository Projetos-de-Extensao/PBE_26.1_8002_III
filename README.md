<h1 align="center">📄 IbIntern — Gestão de Documentação de Estágio Obrigatório</h1>

<p align="center">
  <em>API para automatizar o fluxo de documentação de estágio do Ibmec</em>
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
| Front-end (repositório próprio) | React 19, TanStack Start/Router/Query, Tailwind CSS, shadcn/ui, Recharts |

---

## 📂 Estrutura do Repositório

```
.
├── core/                 # App principal da API (models, views, serializers, tasks, testes)
│   ├── dashboard_views.py    # Endpoint de indicadores do dashboard
│   └── services/indicadores.py
├── user_auth/            # Login, primeiro acesso, logout e /auth/me/
├── setup/                # Configurações do Django e do Celery
├── docs/                 # Documentação do projeto (MkDocs)
├── scripts/              # Teste de carga
├── docker-compose.yml    # API, worker, RabbitMQ, PostgreSQL e Redis (+ front com --profile front)
└── seed.py               # Dados de demonstração (não apaga nada; use --reset para limpar)
```

## 🔗 Repositórios

| Repositório | Conteúdo |
|-------------|----------|
| [**PBE_26.1_8002_III**](https://github.com/Projetos-de-Extensao/PBE_26.1_8002_III) (este) | API Django |
| [**ibintern**](https://github.com/meus-projetos-com-lovable/ibintern) | Front-end React |

Para rodar tudo junto, clone os dois **lado a lado**:

```
pasta-de-projetos/
├── PBE_26.1_8002_III/
└── ibintern/
```

---

## 🚀 Como Executar

### Método 1: Docker Compose (recomendado)

Sobe a API Django, o worker Celery, RabbitMQ, Redis e PostgreSQL local — e, se quiser, o front-end do outro repositório.

**Pré-requisito:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado e rodando.

```bash
git clone https://github.com/Projetos-de-Extensao/PBE_26.1_8002_III.git
git clone https://github.com/meus-projetos-com-lovable/ibintern.git   # front, ao lado
cd PBE_26.1_8002_III
cp .env.example .env        # opcional: preencha GEMINI_API_KEY para as automações de IA

docker compose up --build                   # só a API
docker compose --profile front up --build   # API + front (usa ../ibintern ou FRONTEND_DIR)
```

| Serviço | Endereço |
|---------|----------|
| Front-end (com `--profile front`) | http://localhost:5173 |
| API / Swagger | http://localhost:8000/api/docs/ |
| RabbitMQ | http://localhost:15672 (guest / guest) |
| Bucket S3 local (RustFS) | http://localhost:9001 (ibinternlocal / ibinternlocal) |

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

**Front-end:** veja o README do [repositório do front](https://github.com/meus-projetos-com-lovable/ibintern).

### Testes e verificações

```bash
uv run pytest                             # testes da API
python scripts/teste_carga.py --help      # teste de carga e de estresse (--estresse)
```

O GitHub Actions roda, em todo push e pull request para `main` e `develop`:

- os testes da API e o `check --deploy`;
- **integração:** a mesma suíte contra PostgreSQL, Redis e um bucket S3 local (RustFS) reais;
- a API no Docker em configuração de produção, com migrations num banco limpo e teste de carga.

O **teste de estresse** (aumenta os usuários em etapas até a API quebrar) roda pela aba Actions → *Teste de estresse*. Os testes do front — inclusive os de ponta a ponta, que sobem esta API — rodam no repositório do front.

### Documentação (MkDocs)

```bash
uv run mkdocs serve
```

---

## 🔎 Logs, cache e LGPD

- **Logs:** uma linha por requisição (JSON em produção) com `request_id`, usuário, rota, status e tempo. CPF, e-mail e tokens são mascarados. O código da requisição aparece para o usuário em caso de erro.
- **Auditoria:** login, envios, avaliações, downloads e exportações ficam registrados no banco (Django Admin → Registros de auditoria).
- **Arquivos:** os PDFs ficam num bucket privado (Supabase Storage, AWS S3 ou qualquer serviço compatível) e são baixados por link temporário, direto do bucket, sem passar pela API. Exportações (CSV e ZIP) são geradas em segundo plano pelo Celery e ficam disponíveis por 24 horas.
- **Erros:** a API responde só `400`, `401`, `404`, `409` e `429`, sempre com mensagem genérica (sem permissão também é `404`). O detalhe fica no log, ligado ao `request_id`.
- **Cache:** Redis (`REDIS_URL`) para os indicadores do dashboard, o limite de requisições e as feature flags; o cache é invalidado a cada alteração nos dados.
- **LGPD:** aceite dos termos com data e versão, página `/privacidade`, exportação dos dados do titular em *Meu perfil*, e CPF/e-mail removidos antes do envio ao Gemini.

Detalhes e pendências que dependem da instituição: [docs/Transicao/operacao_lgpd.md](docs/Transicao/operacao_lgpd.md).

O que mudou na preparação para a entrega: [docs/Transicao/mudancas.md](docs/Transicao/mudancas.md). Plano de homologação e monitoramento: [docs/Transicao/deploy_homologacao.md](docs/Transicao/deploy_homologacao.md).

Monitoramento: `GET /saude/` (banco e cache, para o balanceador) e `GET /saude/completa/` (também fila, worker do Celery e bucket; 503 se algo configurado falhar).

---

## ☁️ Deploy

- **API (Render):** build command `./build.sh`; start command `gunicorn setup.wsgi:application --bind 0.0.0.0:$PORT`; health check `/saude/`.
  Variáveis obrigatórias: `DJANGO_SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL`, `CORS_ALLOWED_ORIGINS` (URL do front) e `GEMINI_API_KEY`.
  Recomendadas para pico de acesso: `REDIS_URL` e `WEB_CONCURRENCY`; com o pooler do Supabase (porta 6543), `DB_TRANSACTION_POOLER=True`.
  **Arquivos:** crie um bucket **privado** no Supabase (Storage → New bucket) e defina `STORAGE_BUCKET`, `STORAGE_ENDPOINT_URL`, `STORAGE_REGION`, `STORAGE_ACCESS_KEY` e `STORAGE_SECRET_KEY` (Project Settings → Storage → S3 Connection).
  **Segurança:** `ADMIN_URL` com um caminho difícil de adivinhar e `NUM_PROXIES=1` (proxy do Render).
  **Worker do Celery** (Background Worker no Render: `celery -A setup worker -l info`) com `CELERY_TASK_ALWAYS_EAGER=False` e `CELERY_BROKER_URL` (o Redis serve): sem ele, e-mails e exportações rodam dentro da requisição.
  **Cron Job** de hora em hora: `python manage.py limpar_exportacoes` (apaga exportações vencidas).
- **Imagem Docker da API:** o `Dockerfile` roda `migrate` e `gunicorn` (com arquivos estáticos servidos pelo WhiteNoise).
- **Front-end:** deploy feito pelo [repositório do front](https://github.com/meus-projetos-com-lovable/ibintern). Na API, inclua a URL pública do front em `CORS_ALLOWED_ORIGINS` e em `FRONTEND_URL` (usado no link de redefinição de senha).
