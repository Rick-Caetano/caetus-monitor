# O que já existe e vamos aproveitar (pesquisa de 22/10/2026)

Regra: não construir do zero o que já existe pronto e grátis. Cada linha diz **o que pegar** e **em qual fase**.

## Dentro de casa

| O quê | Onde | Aproveitar |
|---|---|---|
| Plano do "radar-tech" (13/09) | `.claude/skills/free-tier-watch/PLANO_AGENDAMENTO.md`, Fase 2 | Princípio "a IA nunca descobre notícia, só classifica o que veio com link"; fontes de tecnologia (changelogs oficiais, Hacker News, GitHub Trending); Tavily (1.000 créditos/mês) para busca complementar. **F3** |
| Resumo por IA com reserva | `free-tier-watch/resumir.py` | Mesma cadeia Mistral → Grok → Groq para avaliar notícias. **F3** |
| Skills de tela | `mobile-first-app`, `impeccable`, `ui-ux-pro-max`, `frontend-design` | Brief das telas (regra do dono: as quatro juntas). **F2** |
| `seo-research` | `.claude/skills/seo-research` | Mesma regra de proveniência (nada sem fonte). **F3** |

## Projetos abertos parecidos

| Projeto | O que é | Aproveitar | Não aproveitar |
|---|---|---|---|
| [World Monitor](https://github.com/koala73/worldmonitor) (AGPL-3.0, ~60 mil estrelas) | Painel de inteligência global: notícias, geopolítica, mercados, desastres; variante "finance" | **Lista de fontes** (`server/worldmonitor/news/v1/_feeds.ts`, 318 URLs auditadas em 16/10/2026): quase tudo é busca do Google News RSS (`site:reuters.com ... when:1d`), igual ao nosso plano. Pegamos as categorias finanças, energia, chips, cripto e commodities como semente. **Fontes de desastre e mercado** que eles usam, todas grátis: USGS, GDACS, CoinGecko, FRED. Ideia do índice de instabilidade por país (CII) | O código (AGPL e pesado demais: Redis, globo 3D). A API/MCP deles é paga (a partir de US$ 39,99/mês; plano grátis não tem API) |
| [auto-news](https://github.com/finaldie/auto-news), Nunti, RSSBrew, Condensit | Resumos de RSS por IA, auto-hospedados | Ideias de agrupar notícias iguais e de nota de relevância | Exigem servidor próprio (6 a 16 GB de RAM); nosso Actions + Neon já cobre |
| [changedetection.io](https://github.com/dgtlmoon/changedetection.io) (Apache-2.0) | Vigia mudanças em páginas | Referência se o tipo `pagina` do watch ficar fraco (filtros CSS/JSONPath) | Precisa de servidor ligado; o nosso já funciona sem |

## Fontes grátis que resolvem a "escala Richter" sem inventar

| Fonte | Dá | Uso |
|---|---|---|
| **GDELT DOC 2.0** (sem chave; pede ≥ 5 s entre chamadas) | Volume de cobertura ao longo do tempo (`timelinevol`), tom, países | **Pico** e **alcance** de um tema. **F3** |
| **GDACS** (ONU, sem chave) | Alerta verde/laranja/vermelho para terremoto, enchente, ciclone, vulcão, incêndio | Desastre já vem com gravidade oficial. **F5** |
| **USGS** (sem chave) | Terremotos M4.5+ a cada 5 min | Idem. **F5** |
| **CoinGecko** (grátis), **FRED** (chave grátis) | Preço de cripto, juros, petróleo, índices | Mostrar a **reação do mercado** junto da notícia (não é previsão). **F5** |
| **Google News RSS** (sem chave) | Busca por tema e por site, filtro `when:1d` | Base das fontes por interesse. **F3** |

## Servidores MCP prontos (pesquisa de fontes por IA, F6)

Em vez de construir a pesquisa de fontes, ligar no registro central (`~/.ai-agents/mcp-servers.json`):

- [GDELT MCP](https://glama.ai/mcp/servers) remoto, sem chave, só leitura: busca cobertura global, atenção e tom por país.
- [News Aggregator MCP](https://glama.ai/mcp/servers/kzkwavii2g): RSS + Hacker News + GDELT num servidor só.
- `rss-mcp` (local): ler e buscar em qualquer feed.

Assim o Claude, conversando, já consegue "achar fontes sobre X" e depois cadastrar pelo MCP do próprio monitor (F4).

## Para a interface na Vercel (F2/F4)

- MCP dentro de Next.js na Vercel: pacote oficial `mcp-handler` (antigo `@vercel/mcp-adapter`), sem escrever o protocolo à mão.
- Neon no Next.js: `@neondatabase/serverless` (a mesma API HTTP que o Python já usa).
