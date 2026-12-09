# caetus-monitor

Monitores que rodam sozinhos no GitHub Actions, sem nenhum computador ligado, e só
avisam quando existe algo para saber.

| Módulo | Status | O que faz |
|---|---|---|
| `free-tier-watch/` | Fase 1, pronto para ligar | Confere toda semana os serviços gratuitos de todos os projetos e manda e-mail quando algo muda |
| `radar-tech/` | Fase 2, planejado | Resumo semanal de notícias de tecnologia e oportunidades, sempre com link da fonte |

O plano completo e o porquê de cada decisão estão em
`.claude/skills/free-tier-watch/PLANO_AGENDAMENTO.md` do CaetusClaude.

> Visão geral completa (fluxo, chaves, testes, o que fazer se falhar): `docs/COMO_FUNCIONA.md`.

## Como roda

```
cron-job.org (segunda 08:00)          GitHub schedule (terça 09:00, reserva)
            \                                 /
             POST workflow_dispatch ----------
                          |
            .github/workflows/free-tier-watch.yml
                          |
  1. restaura retratos da branch estado/free-tier-watch
  2. watch.py check --json          compara com a rodada anterior
  3. enviar_email.py                Resend, só se algo mudou (ou prova de vida mensal)
  4. grava retratos novos na branch de estado
  5. ping no healthchecks.io        8 dias sem ping = "o monitor parou"
```

## E-mails que você pode receber

| Assunto | Quando |
|---|---|
| `[monitor] free-tier-watch ligado: ...` | Uma vez, na primeira rodada |
| `[CRÍTICO] free tier mudou: ...` | Piorou algo num serviço crítico (ou ele quebrou) |
| `[piorou] free tier mudou: ...` | Piorou algo num serviço não crítico |
| `[conferir] free tier mudou: ...` | Mudou preço/limite, efeito pouco claro |
| `[melhoria] free tier mudou: ...` | Só melhorias |
| `[monitor] resumo de MM/AAAA: ...` | Primeira rodada do mês sem nenhuma mudança (prova de vida) |

Quando algo mudou, o e-mail traz **um bloco curto por serviço** (título + detalhe) escrito por
uma IA barata (`free-tier-watch/resumir.py`), por exemplo "Armazenamento aumentou / Subiu de
0,5 GB para 1 GB por projeto". A IA também classifica o efeito: mudança sem efeito prático
não aparece, e só piora num serviço crítico é `[CRÍTICO]`. As chaves de IA (só plano grátis) ficam no cofre do painel
(`/ajustes/chaves`), com a conta de cada uma; ver `docs/COMO_FUNCIONA.md`. Se a IA falhar ou não houver chave, o e-mail sai com os dados brutos e
avisa que o resumo não funcionou: a IA nunca engole um alerta.

Semana sem mudança não gera e-mail. Sugestão de filtro no Gmail: assunto contém
`[CRÍTICO]`, marcar como importante e com estrela.

## Banco (Neon) e a versão 2

Desde 22/10/2026 a lista de serviços, os retratos e cada mudança também vivem no Neon
(projeto `caetus-monitor`). É a base da newsletter pessoal com interface e MCP:
design em `docs/DESIGN-NEWSLETTER.md`, fase atual em `docs/PLANO-F1.md`.
`free-tier-watch/banco.py` faz a ponte: `baixar` antes da checagem, `subir` depois do
e-mail. Sem o secret `DATABASE_URL`, tudo funciona como antes.

## Painel (web/)

https://caetus-monitor.vercel.app (projeto Vercel `caetus-monitor`, conta caetussystems). Next.js 16 em
`web/`, lê e grava o mesmo Neon. Telas: Hoje, Radar (cadastrar/pausar serviços, interesses e eventos),
Arquivo (e-mails enviados) e Ajustes (para onde o e-mail vai). Entrada por senha única até a F6.
Variáveis (local em `web/.env.local`, na Vercel com o mesmo nome): `DATABASE_URL`, `PAINEL_EMAIL`
(= `AVISO_EMAIL_PARA`), `PAINEL_SENHA`, `PAINEL_SEGREDO`. Publicar: `cd web && vercel deploy --prod`.

Desde a F2, **o banco é a lista que vale**: serviço cadastrado ou editado pela tela entra na rodada
seguinte. `importar-servicos` sobrescreve a config de quem também está no `servicos.yaml`.

## Vigiar um serviço novo

Acrescente uma entrada em `free-tier-watch/servicos.yaml` e rode
`python free-tier-watch/banco.py importar-servicos` (o banco é a lista que vale quando
`DATABASE_URL` existe). Se ela usa chave, cadastre o
secret com o mesmo nome e repasse no passo "Confere os serviços" do workflow.

## Rodar local

```bash
cp .env.example .env        # preencher
python free-tier-watch/watch.py check
python free-tier-watch/watch.py check --json > resultado.json
python free-tier-watch/enviar_email.py --resultado resultado.json --seco
```

Localmente os retratos ficam em `estado/`, que não é versionado.

## Configuração

Passo a passo para um agente cadastrar tudo: `INSTRUCOES_AGENTE.md`.
