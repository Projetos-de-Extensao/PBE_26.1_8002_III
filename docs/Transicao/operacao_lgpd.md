# Operação: logs, cache e LGPD

Este documento resume como a aplicação registra o que acontece, como ela aguenta picos de acesso e quais medidas de proteção de dados (LGPD) estão implementadas.

## Logs

Toda requisição à API gera **uma linha de log** com:

| Campo | Exemplo | Para que serve |
|-------|---------|----------------|
| `request_id` | `8175458ac20a4082…` | Identifica a requisição de ponta a ponta. Também volta no cabeçalho `X-Request-ID` da resposta. |
| `user_id` | `42` | Id interno do usuário (nunca nome, e-mail ou CPF). |
| `method`, `path`, `status` | `POST /relatorio/avaliar/ 201` | O que foi chamado e o resultado. |
| `duration_ms` | `38.2` | Tempo de resposta, para identificar lentidão. |
| `ip` | `200.x.x.x` | Segurança (tentativas de acesso indevido). |

- **Formato:** JSON (uma linha por evento) em produção; texto legível em desenvolvimento. Controle com `LOG_FORMAT=json|text` e `LOG_LEVEL`.
- **Destino:** saída padrão (o Render e o Docker já coletam). Para gravar também em arquivo com rotação, defina `LOG_FILE`.
- **Dados pessoais:** CPF, e-mails e tokens são mascarados automaticamente em qualquer mensagem de log.
- **Erros:** um erro inesperado devolve ao usuário apenas uma mensagem genérica com o código da requisição. O front mostra esse código ("código: 8175458a") para o suporte procurar no log.
- **Tarefas assíncronas (Celery):** cada task registra início, nova tentativa e falha, usando `task-<id>` como `request_id`.

### Auditoria

Além do log técnico, as operações relevantes ficam gravadas no banco (`RegistroAuditoria`, visível no Django Admin em modo somente leitura):

login, tentativa de login sem sucesso, logout, definição de senha, aceite dos termos, exportação de dados, cadastro e alteração de aluno, criação e alteração de processo, envio, alteração, avaliação e download de contrato, envio, alteração e avaliação de relatório.

Os registros não podem ser alterados nem apagados pela aplicação.

## Cache e picos de acesso

| Medida | Efeito |
|--------|--------|
| **Redis** como cache compartilhado (`REDIS_URL`) | Todos os processos da API e o worker usam o mesmo cache. Sem Redis, cada processo tem o seu cache em memória. |
| **Indicadores do dashboard em cache** | A consulta mais pesada da API. Medição local com os dados de teste: de 25 consultas ao banco e ~12 ms por requisição para nenhuma consulta e <1 ms. O cache é invalidado na hora em que qualquer aluno, processo, contrato, relatório ou avaliação muda; o tempo máximo é `CACHE_TTL_INDICADORES` (padrão 300 s). |
| **Limite de requisições** (throttling) | Usa o cache; com Redis o limite vale para a API inteira, não por processo. |
| **Feature flags** | Ficam em cache e passam a ser consistentes entre a API e o worker. |
| **Conexões com o banco reaproveitadas** (`DB_CONN_MAX_AGE`) | Menos tempo abrindo conexão a cada requisição. Com o pooler do Supabase em modo transaction (porta 6543), use `DB_TRANSACTION_POOLER=True`. |
| **Gunicorn com vários workers** (`WEB_CONCURRENCY`) | Atende requisições em paralelo. |
| **Front: cache das consultas por 30 s** e sem recarregar ao trocar de aba | Reduz requisições repetidas em momentos de muito uso. |

> Não foi feito teste de carga com tráfego real. Antes de um período de pico (ex.: prazo de entrega de relatórios), vale rodar um teste de carga contra o ambiente de homologação.

## LGPD

### O que está implementado

- **Aceite dos termos com registro de data e versão.** O usuário só usa o sistema depois de aceitar os Termos de Uso e a Política de Privacidade (página `/privacidade`). Ao publicar uma nova versão, altere `LGPD_VERSAO_TERMOS`: todos precisarão aceitar de novo.
- **Direito de acesso e portabilidade (art. 18):** em *Meu perfil → Baixar meus dados*, o titular baixa um JSON com cadastro, dados acadêmicos, processos, documentos, avaliações e histórico de acessos (`GET /auth/meus-dados/`).
- **Minimização no envio para IA:** CPF e e-mails são removidos do texto antes de enviá-lo ao Google Gemini.
- **Controle de acesso por perfil:** aluno vê só os próprios dados; Coordenação vê só os alunos da sua área; Secretaria vê todos.
- **Registro das operações** (art. 37) na trilha de auditoria.
- **Dados mascarados** nos logs e no Django Admin (CPF aparece parcial na listagem).
- **Senhas** apenas com hash Argon2. O campo de senha em texto que existia no modelo (e não era usado) foi removido.
- **Condição de PCD** (dado sensível) não é exposta nas listagens; é usada só na regra de duração do contrato.

### Pendências que dependem da instituição

Estes pontos não podem ser decididos pelo time de desenvolvimento e estão marcados na página `/privacidade`:

1. **Contato do encarregado de proteção de dados** da instituição.
2. **Prazo de guarda** dos dados e dos documentos após o fim do estágio (e o que fazer depois: excluir ou anonimizar).
3. **Contrato com o provedor de IA (Google)** cobrindo o tratamento e a transferência internacional dos dados.
4. **Criptografia do CPF no banco** (hoje protegido por controle de acesso e mascarado nas telas e logs, mas guardado em texto no banco).
