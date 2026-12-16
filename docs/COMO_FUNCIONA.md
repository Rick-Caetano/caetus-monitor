# Como o caetus-monitor funciona (visão geral para pessoas e para outras IAs)

## Em uma frase
Toda semana o GitHub Actions confere os serviços gratuitos que os projetos da Caetus usam
(OpenRouter, Cloudflare, Neon, Vercel, Groq, Gemini...), compara com a semana anterior e,
**só se algo mudou**, manda um e-mail curto dizendo o que mudou. Uma IA barata escreve esse
resumo.

## O fluxo, passo a passo

```
cron-job.org (segunda 08:00 Brasília) ──┐
GitHub schedule (terça 09:00, reserva) ─┴─> .github/workflows/free-tier-watch.yml
                                              │
 1. restaura os "retratos" da semana passada (branch estado/free-tier-watch)
 2. watch.py          lê as APIs e as páginas, compara, gera resultado.json
 3. enviar_email.py   decide se manda e-mail
      └─ resumir.py   IA (Mistral > Grok > Groq) escreve 1 linha por serviço que mudou
      └─ Resend       envia o e-mail
 4. grava os retratos novos na branch de estado (só depois do e-mail)
 5. ping no healthchecks.io (opcional, hoje desligado)
```

Quem dispara é o **cron-job.org**, porque o `schedule` do GitHub atrasa e pode pular
execuções. O `schedule` na terça é só reserva. Rodar duas vezes na semana não duplica
e-mail, porque o que decide é a comparação com o retrato anterior.

## Fenômenos e leitura do mercado (F3 a F5)

```
mercado.yml (12h30 e 16h30 dias úteis; 12h30 fim de semana, só cripto)
 └─ mercado.py       Yahoo: z-score de 3 pregões de ~20 ativos + tickers dos fenômenos abertos
                     movimento anormal (|z| ≥ 2,5 e ≥ 3%) vira linha na tabela mercado
radar-noticias.yml (minuto 17 das horas pares UTC, 47 min depois de cada leitura)
 └─ fenomenos.py     sinais (Trends, X, Bluesky, HN) + movimentos do mercado -> triagem da IA
      ├─ movimento de ativo citado por fenômeno aberto = prova dele, sem IA
      ├─ verificação que o mercado confirmou (2+ pontos em 3 dias) vira fenômeno
      ├─ foco.py     análise de 2ª ordem: causa, consequências 1 a 3, oportunidade com risco
      │              e o que invalida, "como o mercado leu"
      └─ rodadas     cada rodada grava uma linha; buraco de 12 h vira aviso de cegueira
semanal.py (segunda 07h) seção "Mercado da semana" e aviso de cegueira
diario.yml (dias úteis 18h30, depois do fechamento)
 ├─ mercado.py       leitura de fechamento
 └─ diario.py        e-mail curto: bolsa do dia e por quê, setores que andaram (2% no dia, 4% no
      │              cripto ou fora do normal) e por quê, macro do Brasil, fenômenos de 24 h
      ├─ foco.url_busca  manchetes de 48 h por ativo + as da bolsa do país
      ├─ IA          só escolhe a manchete que explica; o código confere número, cópia e recomendação
      └─ macro.py    Banco Central (Selic, IPCA 12 m, PTAX, Focus) e Tesouro Direto, sem IA, sem banco
```

Curiosidade que só o Hacker News viu e cujos ativos não andaram (`semanal.so_curiosidade`) fica só
no painel: sai da semanal, do diário e do aviso imediato (decisão do dono, 16/12/2026).

Disparo: o agendador do GitHub atrasou e pulou rodadas (09-16/12: 9 de 84; a leitura das 12h30
saiu às 4h). O disparo principal é o cron-job.org (workflow_dispatch com o token
`GITHUB_TOKEN_CRON_JOB_ORG`, que precisa de Actions: leitura e escrita no repo); o `schedule` de
cada workflow fica como reserva.

A IA da triagem e a do foco pensam em nível médio (`reasoning_effort`); no alto, o gpt-oss gastava
todo o limite pensando e não respondia. A Groq grátis tem 8 mil tokens por minuto, somando entrada e
`max_tokens`: com 413 ("Limit 8000, Requested N") o `resumir.perguntar` refaz o pedido com o
`max_tokens` que cabe; com 429, espera o tempo pedido e tenta a mesma chave de novo, enquanto a soma
das esperas cabe em 75 s. Item ou efeito ligado a chips só fica se alguma notícia ou sinal dele fala
de chips (`foco.fala_de_chips`): o molde "IA → chips" voltava mesmo proibido no prompt.

## Onde cada coisa mora
| Arquivo | Papel |
|---|---|
| `free-tier-watch/servicos.yaml` | **Lista dos serviços vigiados.** É o único arquivo que muda para vigiar algo novo. |
| `free-tier-watch/watch.py` | Busca, tira o retrato e compara. Sem IA. |
| `free-tier-watch/resumir.py` | Chama a IA para resumir. Só vê as mudanças, nunca a página inteira. |
| `free-tier-watch/enviar_email.py` | Monta o assunto/corpo e envia pelo Resend. |
| `free-tier-watch/test_resumir.py` | Testes automáticos (sem rede). |
| `.github/workflows/free-tier-watch.yml` | A rodada semanal. |
| `.github/workflows/teste-email.yml` | Botão que manda um e-mail `[TESTE]` para conferir tudo. |
| branch `estado/free-tier-watch` | Um `.json` por serviço com o último retrato. Não editar à mão. Reserva do banco durante a F1. |
| `free-tier-watch/banco.py` + `neon.py` | Ponte com o Neon: `baixar` (lista + retratos) antes da checagem, `subir` (retratos, controle, mudanças, envio) depois do e-mail. Só biblioteca padrão, pela API SQL HTTP do Neon. |
| `sql/NNNN_*.sql` | Esquema do banco. Aplicar com `python free-tier-watch/banco.py migrar`. |
| `free-tier-watch/mercado.py` + `.github/workflows/mercado.yml` | Leitura do mercado 2x/dia (sem IA). |
| `free-tier-watch/diario.py` + `macro.py` + `.github/workflows/diario.yml` | E-mail diário dos dias úteis: por quê de cada movimento e macro do Brasil. |
| `free-tier-watch/fenomenos.py`, `foco.py`, `sinais.py`, `semanal.py` | Triagem, análise de 2ª ordem, sinais e e-mail semanal. |
| `free-tier-watch/avaliar.py` + `casos/*.json` | Avaliação com a IA de verdade num caso real congelado, com rubrica. |

## Chaves e onde ficam
- **No cofre do painel** (`/ajustes/chaves`, tabela `chaves` cifrada no Neon): todas as chaves de
  IA e de serviço, cada uma com a conta onde foi criada. A rodada abre o cofre no começo
  (`cofre.py exportar --github`) e, quando uma chave falha, a próxima do mesmo serviço assume.
  A tela tem, de cima para baixo: as **contas** (criadas uma vez, tabela `contas`, e escolhidas
  na lista de cada chave), o que o sistema precisa para funcionar, separado por função (e-mails,
  agendamento, vigia, fontes), a grade de IA e a vigia de cotas.
- Só entram chaves do próprio monitor (`caetus-monitor/.env` ou criadas para ele). Nunca copiar
  chave de outro projeto (CELD, gestao-escolar): o que faltar, o dono cria.
- **No GitHub** (Settings > Secrets and variables > Actions) só fica o que abre o cofre:

| Secret | Para quê |
|---|---|
| `DATABASE_URL` | Neon do monitor (string com pooler) |
| `COFRE_CHAVE` | Senha-mestra que decifra o cofre (também na Vercel) |
| `AVISO_EMAIL_DE`, `AVISO_EMAIL_PARA` | Remetente e destino dos e-mails |

- **No seu computador:** `.env` só com esses mesmos itens, para rodar local.
- Banco fora do ar = a rodada falha antes de tudo, o ping não chega e o Healthchecks avisa.
- IA só no plano grátis. Ordem: Groq (leitora principal), OpenRouter, Cerebras, NVIDIA,
  Gemini, Mistral (limite apertado), Kilo Code, xAI.
- Cloudflare, Vercel e Hugging Face entram só para vigiar as cotas desses serviços.
- O cron-job.org agenda as rodadas e dispara pelo token do GitHub guardado lá; a chave da
  API dele vai no cofre só para mostrar a conta.

## Regras de ouro (não quebrar)
1. **A IA nunca pode engolir um alerta.** Se ela falhar, o e-mail sai com os dados brutos.
2. **Os retratos só são gravados depois do e-mail.** Se o envio falhar, a mudança é
   detectada de novo na próxima rodada.
3. **Alarme falso é pior que silêncio.** Por isso: saldo do OpenRouter vira "tem saldo?",
   datas viram `<data>`, e em páginas só contam linhas sobre preço/limite/cota
   (`_RELEVANTE` em `watch.py`). Página ilegível vira `nao_verificavel`, nunca "mudou".
4. **Nunca imprimir valor de chave** em log, commit ou chat.
5. O e-mail é para quem não tem tempo: um bloco curto por serviço (título + detalhe), sem regra, sem diff.
6. **A IA tem reserva.** Se o provedor preferido falhar (por exemplo Mistral com HTTP 429), o
   monitor tenta o próximo que tiver chave (Mistral > Grok > Groq). O log mostra
   `Resumo por IA: ok, groq/... (reserva; antes: mistral respondeu HTTP 429: ...)`.
7. **"Crítico" é efeito, não cadastro.** A IA classifica cada mudança (PIOROU, MELHOROU, NEUTRO,
   CONFERIR) em `resumir.py`. Só PIOROU num serviço com `critico: true` vira `[CRÍTICO]`.
   NEUTRO (sem efeito prático) não entra no e-mail, só numa linha final "ignorado".
   Sem IA, vale o `critico` cadastrado em `servicos.yaml` e tudo aparece.

## E-mails possíveis
| Assunto | Quando |
|---|---|
| `[CRÍTICO] free tier mudou: ...` | Piorou algo num serviço crítico (ou ele quebrou). Passa na frente de melhorias |
| `[piorou] free tier mudou: ...` | Piorou algo num serviço não crítico |
| `[conferir] free tier mudou: ...` | Mudou preço/limite e a IA não soube dizer se piora ou melhora |
| `[melhoria] free tier mudou: ...` | Só melhorias (mais cota, mais armazenamento...) |
| `[monitor] resumo de MM/AAAA: nada mudou` | Prova de vida: 1ª rodada do mês sem mudança |
| `[monitor] free-tier-watch ligado: ...` | Só na primeiríssima rodada |
| `[TESTE] ...` | Veio do botão `teste-email`; rodada de 05/10 + um caso crítico inventado |
| `[diário] DD/MM: Ibovespa ... · dólar ... · <ativo que mais andou>` | Dias úteis 18h30 (`diario.yml`), um por dia |
| `[monitor] Semana de DD/MM: ...` | Segunda 07h, a semanal |
| `[fenômeno] ...` / `[análise] ...` | Fenômeno confirmado / fim do modo foco |
| `[alerta] ...` | Alerta de preço que você pediu pelo MCP |

## Como testar
- **Na nuvem:** Actions > `teste-email` > Run workflow. Roda os testes e manda o e-mail
  `[TESTE]` passando pela IA de verdade. Não mexe nos retratos.
- **Local:** `python free-tier-watch/test_resumir.py` e
  `python free-tier-watch/enviar_email.py --teste --seco` (mostra sem enviar).
- **A IA pensa direito?** `python free-tier-watch/avaliar.py cripto-0512` roda triagem e foco
  com a IA de verdade no caso de 05/12 e dá nota pela rubrica (`--dificil` tira as manchetes que
  já citam cripto). Gasta a mesma cota de IA da produção; nada é gravado. Rode depois de mexer em
  prompt ou modelo. Ela chama `fenomenos.classificar` e `foco.analisar`, as funções da produção:
  nunca copie a pergunta para dentro dela (foi assim que quatro voltas testaram o caminho errado).

## Se algo der errado
- **E-mail sem resumo ("resumo por IA falhou: ...")**: chave da IA ausente/expirada ou
  limite do provedor. O alerta chegou mesmo assim. Cadastre/renove a chave.
- **Rodada vermelha em "Envia e-mail"**: Resend recusou (chave ou remetente). Os retratos
  não foram gravados de propósito; a próxima rodada reenvia.
- **Serviço `sem_credencial`/`falha`** aparece em "Quebrado:" até a chave ser arrumada.
- **Nada chega há semanas**: normal se nada mudou, mas o e-mail mensal de prova de vida
  deve chegar. Se nem ele chegar, o monitor parou: olhe a aba Actions e o job no
  cron-job.org.
