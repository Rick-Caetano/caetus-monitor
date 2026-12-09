# Plano F3b: fenômenos no lugar de notícias do dia

Objetivo: o monitor de mercado deixa de mostrar notícia do dia e passa a entregar só
**fenômenos**: acontecimentos grandes (guerra, catástrofe, choque de mercado, virada de
tecnologia) com o **efeito** deles nos negócios e investimentos da pessoa, antes de o mercado
terminar de reagir. Pronto quando: a newsletter de teste sai no formato novo, com fenômenos
(ou "nada grande nesta semana"), assuntos em verificação e o caminho até os cards da pessoa.

## O que a simulação de 22/10 mostrou
- Visitas na Wikipédia no dia do acontecimento ÷ mês anterior: Hamas 729×, Brumadinho (Vale)
  365×, Venezuela 95×, DeepSeek 73×, Ucrânia 20×; dias comuns 0,9× a 1,9×. Mas a morte de um
  famoso (Matthew Perry) deu 1.594×: número sozinho não basta, precisa classificar o tipo.
- Tecnologia cresce devagar: ChatGPT 6× nos 3 primeiros dias e 8× sustentado por semanas;
  Claude mexendo no computador só 1,6× na Wikipédia, mas 1.454 pontos no Hacker News.
- IA sozinha classificando manchetes errou para mais (artigo de opinião, decisão técnica da
  Micron). A IA só decide depois que os números já mostraram que o assunto é grande.
- O dono pediu fontes que as pessoas usam hoje (redes sociais), não Wikipédia.

## Fontes de atenção (todas grátis, testadas em 22/10)
| Fonte | Como | O que mede |
|---|---|---|
| Google Trends BR e US | RSS `trends.google.com/trending/rss?geo=` | buscas aproximadas ("200,000+") |
| X (Twitter) BR e US | página pública `trends24.in/<pais>/` (listas de hora em hora) | horas no top 10 das últimas 24 h |
| Bluesky | `public.api.bsky.app/xrpc/app.bsky.unspecced.getTrendingTopics` | está ou não em alta (reforço) |
| Hacker News | `hn.algolia.com/api/v1/search?tags=front_page` | pontos da história (tecnologia) |
| Notícias (nossos radares) | assuntos que `coletar.py` já grava | países e veículos que noticiaram |

Fora por enquanto: Instagram, Facebook e TikTok (sem lista pública; só pago, via Apify),
Reddit (403 sem OAuth), YouTube em alta (precisa de chave Google, fica opcional para depois).

## Decisões
1. **Três filtros em sequência.**
   - *Atenção (número, sem IA)*: cada sinal vira pontos (tabela abaixo). Candidato só segue
     com 2+ pontos em alguma fonte. Hoje (22/10) nada do Trends passou de 10 mil buscas.
   - *Tipo (IA)*: guerra, catástrofe, economia (choque), tecnologia. Famoso, esporte,
     eleição do dia, cotação e crime local saem como `descartado`.
   - *Caminho (IA)*: cadeia até o mercado BR/EUA ou até os cards da pessoa.
2. **Pontos por sinal** (`sinais.pontos`):
   - Trends BR: 5 mil+ → 1, 20 mil+ → 2, 100 mil+ → 3, 500 mil+ → 4, 1 mi+ → 5.
     Trends US: 10 mil+ → 1, 50 mil+ → 2, 200 mil+ → 3, 1 mi+ → 4, 2 mi+ → 5.
   - X: 3 h+ no top 10 → 1, 6 h+ → 2, 12 h+ → 3, 18 h+ → 4.
   - Hacker News: 300+ → 1, 500+ → 2, 1.000+ → 3, 2.000+ → 4.
   - Notícias: 15+ países → 2, 30+ → 3, 60+ → 4; senão 10+ veículos → 1.
   - Bluesky: 1 (só reforça, nunca passa o filtro sozinho).
   - Força do fenômeno = soma, por fonte, dos maiores pontos das últimas 48 h (teto 10).
3. **Estados**: `verificando` → `fenomeno`, ou `descartado`.
   - Guerra, catástrofe ou economia que a IA chama de FENOMENO e com força 3+ já nasce
     `fenomeno`. Tecnologia e tudo que a IA marca VERIFICAR nasce `verificando`.
   - `verificando` vira `fenomeno` quando teve sinal em 3+ dias diferentes, num intervalo de
     4+ dias, e força máxima 3+; vira `descartado` ("esfriou") após 10 dias sem sinal.
   - Descartado guarda os termos: o mesmo assunto não volta à IA por 7 dias.
4. **Mesmo assunto em rodadas diferentes**: primeiro pelo termo (o mesmo termo do Trends ou do
   X já ligado a um fenômeno aberto entra direto, sem IA); depois a IA recebe a lista de
   fenômenos abertos e responde `mesmo: <id>` quando for continuação.
5. **Cards "Meus negócios"** (`acompanhamentos`): página própria, botão +, três tipos: meu
   negócio, meu investimento, negócio de interesse. Cada card tem descrição, mercado (BR, EUA,
   global), "do que depende" (a IA preenche na rodada seguinte; a pessoa corrige) e,
   opcional, o radar a que está ligado. O radar mostra seus cards e um + para ligar um novo.
   O campo "O que me afeta" sai dos radares de interesse e evento (fica só em serviço).
6. **Efeito**: para cada fenômeno a IA escreve a cadeia ("Venezuela para de exportar → menos
   petróleo → Brent sobe → Petrobras") e o efeito em cada card tocado, com a direção da
   pressão (alta, baixa, incerta). Nunca diz comprar, vender ou manter, nem crava preço.
7. **Aviso imediato**: quando um assunto vira `fenomeno`, sai um e-mail na hora (até
   `usuarios.alertas_por_dia`, padrão 3). É o que permite agir antes da segunda-feira.
8. **Semanal**: Fenômenos da semana (novos e que continuam), Em verificação (com dias vistos
   e força subindo ou caindo) e, sem nada, "Nada grande nesta semana". Antes de montar, uma
   chamada de IA aprimora cadeia e efeitos com os sinais da semana; IA fora do ar: sai o
   texto já gravado. Radares de interesse não mandam mais manchetes no e-mail.
9. **Radares de interesse viram lente**: continuam coletando (dão o sinal "Notícias" e o
   histórico), mas os assuntos deles só aparecem dentro da página do radar, não no Hoje.
   Novo radar de interesse "IA e tecnologia".

## Banco (`sql/0004_fenomenos.sql`)
- `acompanhamentos`: id, usuario_id, tipo (negocio/investimento/interesse), nome, descricao,
  mercado (BR/US/global), dependencias, radar_id, ativo, criado_em, atualizado_em.
- `fenomenos`: id, usuario_id, titulo, categoria, estado, resumo, cadeia, efeitos jsonb,
  forca, links jsonb, primeiro_em, ultimo_sinal_em, confirmado_em, avisado_em, atualizado_em.
- `fenomeno_sinais`: fenomeno_id, fonte, termo, dia, pontos, valor, rotulo, link, visto_em
  (chave: fenomeno_id + fonte + termo + dia).
- `envio_fenomenos`: envio_id, fenomeno_id.

## Código
| Arquivo | Faz |
|---|---|
| `free-tier-watch/sinais.py` | Puro: ler Trends, trends24, Bluesky, HN; pontos; termo normalizado; regras de estado |
| `free-tier-watch/fenomenos.py` | Rodada de 2 h: busca sinais, junta os assuntos dos radares, filtra, chama a IA, grava, promove/descarta, avisa, preenche "do que depende" |
| `free-tier-watch/semanal.py` | Reescrito para fenômenos + em verificação |
| `free-tier-watch/test_fenomenos.py` | Unitários (parsers, pontos, estados, e-mail) e integração na branch `testes` |
| `web/app/(painel)/negocios/*` | Cards com +, criar, editar, remover |
| `web/components/FenomenoCartao.tsx` | Cartão de fenômeno (evidências, cadeia, efeitos) |
| `web/app/(painel)/page.tsx` | Hoje: fenômenos, em verificação e mudanças de serviço |

## Verificação
1. `python -m unittest` verde.
2. `fenomenos.py` local contra a branch `testes` com sinais reais: candidatos, descartes e
   estados aparecem com as evidências.
3. Painel local: criar, editar e remover card; Hoje mostra fenômenos; tsc limpo.
4. Actions: rodada `coletar` grava fenômenos na produção; `semanal-teste` manda o e-mail novo.
