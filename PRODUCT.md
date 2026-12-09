# Product

<!-- impeccable:product-schema 1 -->

> Escrito em 09/12/2026 a partir das decisões do dono e do conselho de 08/12, sem entrevista (o dono
> pediu "faça tudo em sequência, não pare"). O que não foi dito por ele está marcado **(inferido)**.

## Platform

web

## Users

- **Hoje, um usuário só: o dono.** Investe e tem negócios no Brasil; acompanha mercado, tecnologia e
  os serviços gratuitos que os projetos dele usam. Lê o e-mail no celular, quase sempre fora do
  computador, e configura pelo painel ou falando com uma IA (MCP).
- **Depois de 60 dias sem falha (decisão do dono, 08/12):** outras pessoas, cada uma com os próprios
  assuntos. Perfis prováveis, ainda não testados: investidor, torcedor, cidadão (sugestão da cadeira
  do ChatGPT no conselho) **(inferido)**.

## Product Purpose

Interpretar acontecimentos a partir do que importa para a pessoa, não listar notícias. O monitor
vigia fontes (notícias, sinais de atenção, preços), percebe quando algo grande acontece e responde
três perguntas por e-mail: o que aconteceu, o que isso provoca em quem depende disso, e o que fazer
com essa informação.

Sucesso, na régua do conselho: **"não fui pego de surpresa"**. O caso que define o produto é o de
05/12: a criptografia da internet em risco, o Bitcoin −27% em 3 dias, e o monitor falando de chips.

## Positioning

Pensa como o mercado pensa, em segunda ordem: o mercado precifica o medo antes de o fato acontecer;
quem depende da coisa em risco perde; alguém ganha; algo fica barato demais. Cruza sinais que um
portal de notícias não cruza (atenção + preço + os interesses da pessoa) e mostra o mercado se mexendo
mesmo quando ninguém explicou o porquê.

## Operating Context

- Motor em GitHub Actions (Python, só biblioteca padrão) gravando no Neon; painel Next.js na Vercel;
  configuração por IA pelo endpoint MCP.
- Ritmo: leitura do mercado 2x por dia, triagem a cada 2 h, alerta na hora para fenômeno confirmado,
  semanal na segunda às 7h, análise completa quando um fenômeno fecha.
- Minutos do GitHub Actions são escassos (pendência futura do dono: trocar de conta ou de agendador).

## Capabilities and Constraints

- Conceito único para o usuário: **Assunto** (por dentro: interesse, vigia de catálogo fechado,
  fonte compartilhada). Decisão do conselho, 08/12.
- Nunca "compre", "venda" ou "manter"; nunca preço-alvo nem data cravada.
- **"Oportunidade"** aparece só nos e-mails do dono (decisão dele, 08/12). Para terceiros a palavra
  sai (risco CVM); o desenho da plataforma precisa de outra forma de dizer "quem ganha".
- Toda hipótese de causa é rotulada como hipótese; o monitor diz quando ficou cego (sem rodar).
- Chaves só do próprio projeto, guardadas cifradas no cofre do painel.
- Undecided: agendador fora do Actions; nome da plataforma para terceiros; preço.

## Brand Commitments

- Nome: Caetus Monitor. Direção visual já existente: "sala de monitoramento sísmico, não jornal"
  (`docs/DESIGN-NEWSLETTER.md` §7, tokens em `web/app/globals.css`).
- Voz: português do Brasil simples, frases curtas, sem jargão de analista; diz o mecanismo, não manda.
- Mobile first, cara de app: botões grandes, pouco texto (preferência do dono para todo painel).

## Evidence on Hand

- Caso real congelado `free-tier-watch/casos/cripto-0512.json` (manchetes, sinais do HN, movimentos do
  mercado de 02 a 05/12) e a avaliação `free-tier-watch/avaliar.py`.
- Não existem usuários externos, depoimentos, métricas de uso nem preço. Não inventar.

## Product Principles

1. Interpretar antes de informar: cada aviso diz o mecanismo (quem perde, quem ganha), não só o fato.
2. O preço é evidência: o mercado se mexendo conta como prova e como pergunta.
3. Honestidade sobre o que não se sabe: hipótese rotulada, o que invalida a tese, e aviso de cegueira.
4. Silêncio vale mais que alarme falso; resumo do resumo, nunca enxurrada.
5. Simples para quem configura: fala o que quer em linguagem natural e vê o e-mail que vai receber.

## Accessibility & Inclusion

Leitura no celular sob sol e à noite: contraste dos dois temas pelos tokens, toques de 44 px, nada
só por cor (seta ▲▼ junto da cor de alta e baixa) **(inferido das regras do painel)**.
