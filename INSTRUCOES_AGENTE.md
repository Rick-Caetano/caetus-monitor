# Instruções para o agente que vai configurar o caetus-monitor

Regra de segurança para todas as etapas: **nunca escreva o valor de um token ou chave no
chat, em log, em commit ou em print.** Copie os valores direto do arquivo `.env` desta
pasta para o campo do painel. O `.env` nunca vai para o GitHub (está no `.gitignore`).

## Etapa 1: repositório no GitHub

1. Criar o repositório **privado** `Rick-Caetano/caetus-monitor`, vazio (sem README,
   sem .gitignore, sem licença). Precisa ser privado: repositório público tem o
   agendamento desligado depois de 60 dias sem atividade.
2. Nesta pasta, que já é um repositório git com o primeiro commit na branch `main`:
   ```bash
   git remote add origin https://github.com/Rick-Caetano/caetus-monitor.git
   git push -u origin main
   ```

## Etapa 2: secrets do repositório

Em `Settings > Secrets and variables > Actions > New repository secret`, criar só os secrets
que abrem o cofre. As demais chaves (IA, Resend, Healthchecks, Cloudflare, Vercel, Apify,
GitHub, cron-job.org) vão no cofre do painel, em `/ajustes/chaves`, com a conta de cada uma.

| Secret | Obrigatório | Observação |
|---|---|---|
| `DATABASE_URL` | Sim | Neon do monitor, string com pooler |
| `COFRE_CHAVE` | Sim | Senha-mestra do cofre (a mesma da Vercel) |
| `AVISO_EMAIL_DE` | Sim | Já está no `.env` |
| `AVISO_EMAIL_PARA` | Sim | E-mail que recebe os alertas. **Perguntar ao usuário** |

**Não** cadastrar `GITHUB_TOKEN_CRON_JOB_ORG` como secret: ele fica só no cron-job.org.

## Etapa 3: token para o cron-job.org

Só depois da Etapa 1, porque o token precisa apontar para o repositório já existente.

1. GitHub > Settings (do usuário) > Developer settings > Personal access tokens >
   **Fine-grained tokens** > Generate new token.
2. Nome: `cron-job-org caetus-monitor`. Expiração: 1 ano.
3. Resource owner: `Rick-Caetano`. Repository access: **Only select repositories** >
   `caetus-monitor`.
4. Permissions > Repository permissions > **Actions: Read and write**. Nada além disso
   (Metadata: Read-only entra sozinho).
5. Colar o token gerado na linha `GITHUB_TOKEN_CRON_JOB_ORG=` do `.env` desta pasta.
6. Conferir sem imprimir o token: a chamada abaixo deve responder `204` e aparecer uma
   rodada nova em Actions.
   ```bash
   set -a; . ./.env; set +a
   curl -s -o /dev/null -w "%{http_code}\n" -X POST \
     -H "Accept: application/vnd.github+json" \
     -H "Authorization: Bearer $GITHUB_TOKEN_CRON_JOB_ORG" \
     -H "X-GitHub-Api-Version: 2022-11-28" \
     https://api.github.com/repos/Rick-Caetano/caetus-monitor/actions/workflows/free-tier-watch.yml/dispatches \
     -d '{"ref":"main"}'
   ```

## Etapa 4 (recomendada): healthchecks.io

1. Criar um check chamado `caetus-monitor free-tier-watch`.
2. Period: **7 days**. Grace time: **1 day**.
3. Copiar a Ping URL (formato `https://hc-ping.com/<uuid>`) para o secret
   `HEALTHCHECKS_PING_URL`.
4. Em Integrations, deixar o e-mail do usuário ligado.

## Etapa 5: job no cron-job.org

Ver a seção "Job no cron-job.org" abaixo, que é a mesma configuração entregue ao
usuário.

## Etapa 6: primeira rodada e conferência

1. Disparar uma vez (pelo curl da Etapa 3 ou pelo botão "Run workflow" em Actions).
2. A rodada tem que terminar verde e:
   - criar a branch `estado/free-tier-watch` com um `.json` por serviço;
   - chegar o e-mail `[monitor] free-tier-watch ligado: 12 serviços, ...`.
3. Disparar de novo: verde, **nenhum** e-mail novo.
4. Se algo falhar, abrir o log do passo que ficou vermelho e reportar ao usuário o nome
   do passo e a mensagem de erro, sem valores de secret.

## Job no cron-job.org

| Campo | Valor |
|---|---|
| Title | `caetus-monitor free-tier-watch` |
| URL | `https://api.github.com/repos/Rick-Caetano/caetus-monitor/actions/workflows/free-tier-watch.yml/dispatches` |
| Execution schedule | Custom: toda **segunda-feira às 08:00** (minuto 0, hora 8, dia da semana Monday, todos os dias do mês e meses) |
| Time zone | `America/Sao_Paulo` |
| Request method (Advanced) | `POST` |
| Headers (Advanced) | `Accept: application/vnd.github+json`<br>`Authorization: Bearer <valor de GITHUB_TOKEN_CRON_JOB_ORG>`<br>`X-GitHub-Api-Version: 2022-11-28`<br>`Content-Type: application/json` |
| Request body (Advanced) | `{"ref":"main"}` |
| Timeout | 30 segundos (padrão) |
| Treat redirects as success | Não |
| Notifications | Ligar "execution of the cronjob fails" e "cronjob will be disabled because of too many failures" |
| Save responses | Ligado (ajuda a depurar) |

Resposta esperada: **HTTP 204** sem corpo. `401` = token errado ou expirado. `404` =
token sem acesso ao repositório ou nome do workflow errado. `422` = branch `main` não
existe no GitHub.

Use o botão "Test run" do cron-job.org ao salvar e confirme o 204.
