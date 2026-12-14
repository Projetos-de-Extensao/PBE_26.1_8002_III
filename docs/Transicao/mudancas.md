# O que mudou na preparação para a entrega

Resumo das mudanças feitas a partir de novembro de 2026 para deixar o sistema pronto para subir.
Os detalhes técnicos estão nos pull requests citados.

## Visão geral

| Antes | Agora |
|---|---|
| Dashboards no Metabase (serviço à parte) | Tela de **Indicadores** no próprio sistema, com abas e filtros por curso, unidade e período |
| Front e API misturados num repositório | API neste repositório; front no [ibintern](https://github.com/meus-projetos-com-lovable/ibintern) |
| PDFs na pasta da API, baixados pela API | PDFs num **bucket S3 privado**; download por **link temporário** direto do bucket |
| Sem exportação em lote | **Exportação em segundo plano** (CSV de processos, ZIP de contratos e de relatórios) |
| Mensagens de erro detalhadas | Só **400, 401, 404, 409 e 429**, com texto genérico; detalhe só no log |
| Sem logs estruturados nem auditoria | Log por requisição com `request_id` e **trilha de auditoria** no banco |
| Sem cache | **Redis** para indicadores, limite de requisições e feature flags |
| Sem tratamento de LGPD | Aceite de termos, página de privacidade, exportação dos dados do titular, dados mascarados |
| Testes só com SQLite | Testes de **integração** (PostgreSQL, Redis, bucket), **e2e** no front, **carga e estresse** |

## Por área

### Funcionalidades

- **Indicadores** no lugar do Metabase: alunos estagiando, processos por situação, empresas,
  prazos de relatório. A Coordenação vê só os cursos da sua área. (#254)
- **Exportações**: botão *Exportar* na tela de Indicadores. O pedido volta na hora, o arquivo é
  gerado pelo Celery e fica disponível por 24 h. (#258, front #4)
- **Download de relatórios**, além dos contratos. (#258)
- **Recuperação de senha** por e-mail e troca obrigatória no primeiro acesso. (#254)
- **Feature flag de e-mail** na variável de ambiente e no banco. (#255)

### Segurança

- Controle de acesso por perfil revisado: aluno só vê o que é seu; Coordenação só a sua área;
  recurso de outra pessoa e recurso inexistente recebem a mesma resposta (404). (#254, #258)
- Bloqueio de login após 5 tentativas por matrícula e limite de requisições por IP e por usuário,
  com o IP real atrás do proxy. (#254, #258)
- Sessões ligadas à senha: trocar ou redefinir a senha encerra todas as sessões; aluno desativado
  perde o acesso na hora. (#258)
- Status, aluno e responsáveis de um processo só mudam pelos fluxos de avaliação. (#258)
- Erros genéricos, documentação da API fechada em produção, admin em caminho configurável,
  limite de 6 MB por envio. (#258)
- Validação das variáveis de infraestrutura na subida dos servidores. (#259, em revisão)

### Operação

- Logs em JSON com dados pessoais mascarados, auditoria e Sentry opcional. (#254)
- `/saude/` (balanceador) e `/saude/completa/` (monitoramento: banco, cache, fila, worker e bucket).
- `check --deploy` avisa sobre admin no caminho padrão e Celery sem worker. (#258)
- Docker Compose com API, worker, PostgreSQL, Redis, RabbitMQ e bucket S3 local. (#254, #258)
- Plano de homologação e monitoramento: [Deploy de homologação](deploy_homologacao.md).

### Qualidade

- CI da API: testes, `check --deploy`, integração com infraestrutura real, imagem Docker e
  teste de carga a cada pull request.
- Teste de estresse sob demanda (aba Actions). Na primeira execução, num runner de 2 vCPUs, a API
  aguentou 200 usuários simultâneos sem erros; com 400, o tempo de resposta (p95) passou de 12 s.
- CI do front: lint, tipos, testes unitários, build, imagem de produção e testes de ponta a ponta
  contra a API.

## Em andamento

- Antivírus (ClamAV) para os PDFs enviados.
- Relatório em formulário com nota (#257 e front #3).
- Escolha do ambiente de homologação e configuração do monitoramento.
