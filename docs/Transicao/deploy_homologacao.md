# Deploy de homologação e monitoramento

Proposta para colocar o sistema no ar **para testes (homologação)** usando planos gratuitos, e o
que monitorar. É material para a call de deploy. Nada aqui ainda foi contratado ou configurado.

> Limites verificados nas páginas oficiais em 14/12/2026. Os planos gratuitos mudam com frequência:
> confira os links antes de decidir. Itens marcados como **a confirmar** não têm fonte oficial clara.

## Por que não o Render gratuito

O serviço gratuito hiberna após **15 minutos sem acesso** e leva **cerca de 1 minuto** para voltar.
O mês tem **750 horas** de instância por conta; ao acabar, os serviços ficam suspensos até o mês
seguinte. Também não há disco persistente e as portas SMTP ficam bloqueadas, e o Postgres grátis
**expira em 30 dias**. ([render.com/docs/free](https://render.com/docs/free))

Para homologação isso só atrapalha: cada teste começa com a API "acordando".

## O que o sistema precisa para rodar

| Componente | Para quê | Observação |
|---|---|---|
| API (gunicorn) | Rotas do sistema | `DEBUG=False`, `NUM_PROXIES`, `ADMIN_URL` |
| Worker do Celery | E-mails, IA e exportações | Sem ele, tudo roda dentro da requisição |
| Fila (broker) | Entrega das tarefas ao worker | RabbitMQ ou Redis |
| Redis | Cache, limite de requisições, flags | Compartilhado entre API e worker |
| PostgreSQL | Banco | Supabase ou container |
| Bucket S3 privado | PDFs e exportações | Supabase Storage ou S3 local |
| Antivírus (ClamAV) | Verificar os PDFs enviados | Em andamento (Caio) |
| Front | Site | Vercel ou container |
| Cron | `limpar_exportacoes` de hora em hora | Cron do sistema ou do provedor |

## Opção A: tudo numa VPS da Oracle (recomendada para homologação)

A VM **Ampere A1** do Always Free tem **2 OCPUs e 12 GB de RAM**, 200 GB de disco e 10 TB de saída
por mês ([docs da Oracle](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)).
Isso comporta o mesmo `docker compose` que o CI já testa: API, worker, Redis, RabbitMQ, bucket local
e o ClamAV, que é o componente mais pesado (pede **3 a 4 GB de RAM**;
[docs do ClamAV](https://docs.clamav.net/manual/Installing/Docker.html)). Na Ampere (ARM), use as
imagens `clamav/clamav:*-debian`: a `stable` (Alpine) só existe para amd64.

- **Vantagens:** sem cotas de comandos ou mensagens; mesma configuração do CI; um lugar só para olhar.
- **Riscos:**
    - A Oracle pode **recuperar instâncias ociosas**: se, em 7 dias, CPU (percentil 95), rede e memória
      ficarem abaixo de 20%. Uma homologação parada pode cair nisso. Converter a conta para
      *Pay As You Go* costuma afastar essa regra (**a confirmar** com a Oracle).
    - Uma máquina só: se ela cair, tudo cai. Aceitável para homologação, não para produção.
- **Falta implementar:** HTTPS (ex.: Caddy na frente da API), `docker-compose` de homologação com
  gunicorn e segredos fora do repositório, backup do banco, deploy automático a partir da `main`.

## Opção B: cada componente num serviço gratuito

| Componente | Serviço | Limites do plano gratuito |
|---|---|---|
| Banco | Supabase Free | 500 MB de banco, 2 projetos ativos, **pausa após 1 semana sem uso**, 60 conexões diretas / 200 no pooler ([preços](https://supabase.com/pricing), [compute](https://supabase.com/docs/guides/platform/compute-and-disk)) |
| Bucket | Supabase Storage | 1 GB, 5 GB de egress, até 50 MB por arquivo; **acesso S3 no plano Free: a confirmar** ([preços](https://supabase.com/pricing), [S3](https://supabase.com/docs/guides/storage/s3/compatibility)) |
| Redis | Upstash Free | 500 mil comandos/mês, 250 MB, 10 GB de banda ([preços](https://upstash.com/docs/redis/overall/pricing)) |
| Fila | CloudAMQP Little Lemur | 1 milhão de mensagens/mês, 20 conexões, 10 mil mensagens na fila; instância sem tráfego por 2 meses é apagada ([planos](https://www.cloudamqp.com/plans.html)) |
| Front | Vercel Hobby | 1 milhão de invocações, 100 GB de transferência; **uso pessoal ou não comercial** ([Hobby](https://vercel.com/docs/plans/hobby), [termos](https://vercel.com/legal/terms)) |
| API e worker | Oracle (VPS) | Ver opção A |

Pontos de atenção da opção B:

- **Upstash não serve de fila do Celery no gratuito.** O worker consulta o Redis o tempo todo,
  mesmo com a fila vazia, e a própria Upstash recomenda outro plano para Celery
  ([docs](https://upstash.com/docs/redis/integrations/celery)). 500 mil comandos por mês dão cerca de
  11 por minuto. Use o Upstash só para cache, se usar, e a fila no CloudAMQP ou na VPS.
- **Supabase pausa** o projeto após uma semana sem uso: a homologação precisa de acesso regular.
- **Vercel Hobby** é só para uso não comercial. Se o sistema for oferecido a uma empresa (ex.: proposta
  à Edux), isso precisa ser revisto.
- Mais serviços significa mais credenciais, mais painéis e mais pontos de falha.

## Monitoramento

O que já existe no código:

- **Logs** em JSON, uma linha por requisição, com `request_id`, usuário (id), rota, status e tempo;
  dados pessoais mascarados.
- **Auditoria** no banco (login, envios, avaliações, downloads, exportações).
- **Sentry** opcional (`SENTRY_DSN`), sem dados pessoais.
- **`/saude/`**: banco e cache. Leve, para o health check do balanceador.
- **`/saude/completa/`**: banco, cache, fila, worker do Celery e bucket. Responde 503 se algum
  componente configurado falhar e mostra só `ok`, `falha` ou `desligado`.
- `check --deploy` avisa sobre admin no caminho padrão e Celery sem worker.

O que falta configurar (sem custo):

| O quê | Como | Limite gratuito |
|---|---|---|
| Alerta de fora do ar | UptimeRobot consultando `/saude/completa/` | 50 monitores, a cada 5 min; uso comercial permitido ([preços](https://uptimerobot.com/pricing/), [termos](https://uptimerobot.com/terms/)) |
| Erros com stack trace | Sentry Developer (`SENTRY_DSN`) | 5 mil erros/mês, 1 usuário, 30 dias de retenção ([preços](https://sentry.io/pricing/)) |
| Busca nos logs | Better Stack (opcional) | 3 GB/mês com 3 dias de retenção, 10 monitores ([preços](https://betterstack.com/pricing)) |
| Cron | Heartbeat do UptimeRobot ou Sentry Cron no `limpar_exportacoes` | 1 cron monitor no Sentry Developer |

Sinais para acompanhar na homologação: tempo de resposta (p95) por rota nos logs, taxa de 5xx,
fila de exportações presas (o `limpar_exportacoes` marca como falha), uso de memória do ClamAV e
espaço do banco e do bucket perto dos limites do plano.

## Para decidir na call

1. Opção A (VPS única) ou B (serviços separados) para a homologação.
2. Banco e bucket no Supabase ou na própria VPS.
3. Domínio e HTTPS.
4. Quem recebe os alertas (e-mail, Slack, WhatsApp).
5. Onde fica a produção, caso o projeto siga para uma instituição: os planos gratuitos acima não
   servem para produção (pausas, cotas e restrição de uso comercial).
