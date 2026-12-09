# Plano F3: interesses com notícias, magnitude e semanal

Objetivo: os radares de **interesse** (e de evento) passam a colher notícia, medir o tamanho de
cada assunto sem IA, e toda segunda às 07:00 sai a newsletter com o que importou na semana.
Pronto quando: a newsletter semanal sai com 3 interesses reais (petróleo, chips/memória,
Bitcoin), cada assunto com link, magnitude e "o que afeta você".

## O que os testes de 22/10 mostraram
- **GDELT DOC 2.0:** a lista de artigos (`mode=artlist`, até 250 por chamada) responde e traz
  o **país da fonte** de cada artigo. Os modos de **linha do tempo** (`timelinevolraw`) voltam
  429 mesmo com 20 s entre chamadas. Conclusão: não depender do GDELT para volume.
- **Google News RSS** (`/rss/search?q=...+when:1d`) responde sempre, até 100 itens, título no
  formato "Manchete - Veículo".
- Petróleo num dia comum: 250 artigos no GDELT, 45 países, 202 domínios.

## Decisões
1. **Volume vem da nossa coleta**, não da linha do tempo do GDELT. Cada rodada (a cada 2 h)
   grava os artigos novos numa tabela leve `artigos` (sem repetir, por hash de link e
   título). Volume 24h = artigos coletados nas últimas 24 h; normal = média diária dos
   30 dias anteriores. Artigo bruto é apagado com 40 dias (só serve para contar).
2. **Item = assunto, não notícia.** As manchetes das últimas 24 h de cada radar são agrupadas
   por palavras em comum; os maiores grupos (até 3 por radar, com 3+ artigos) viram itens do
   tipo `noticia`, com a manchete mais representativa, o link dela e "N artigos, M países".
   Assim o Hoje e o e-mail mostram poucas coisas grandes, não 300 manchetes.
3. **Magnitude 0–10** (número, sem IA), soma de duas metades de 0 a 5:
   - **Pico** = volume 24h ÷ normal. 1× → 0; 20× → 5 (escala log). Com menos de 7 dias de
     histórico o pico conta como 1 (aquecendo): alarme falso é pior que silêncio.
   - **Alcance** = países distintos (do GDELT) nas 24 h: 1 → 0,5; 2–4 → 1,5; 5–14 → 3;
     15–29 → 4; 30+ → 5. Rótulo: até 1 país `nacional`, 2–5 `regional`, 6+ `global`.
     GDELT fora do ar no dia: alcance desconhecido, metade zero.
   - O **pico é do tema** (volume do radar inteiro) e o **alcance é do assunto** (países dos
     artigos daquele grupo). Visto na prévia de 22/10: com o alcance do tema, uma operação da
     PF contra pirâmide de cripto aparecia como "global" só porque Bitcoin saiu em 25 países.
4. **GDELT com educação:** uma chamada por radar por rodada, 10 s entre chamadas, uma nova
   tentativa após 30 s se vier 429. Falhou: a fonte soma falha (regra de ouro 6) e a rodada
   segue com o Google News.
5. **Consultas:** Google News em pt-BR e em en-US com `palavras_chave` unidas por OR; GDELT
   usa `config.gdelt` (consulta em inglês) ou, sem ela, as palavras-chave.
6. **Avaliação por IA só na semanal**, numa chamada só para todos os radares do usuário
   (economia de cota). Recebe os assuntos e o "o que me afeta"; devolve, por assunto,
   direção e uma frase "o que afeta você". Mesma cadeia de provedores do `resumir.py`.
   IA falhou: o e-mail sai com as manchetes cruas (regra de ouro 1).
7. **Semanal:** assuntos da semana ainda não enviados, por radar, maiores primeiro (até 5
   por radar). Grava `envios`/`envio_itens` só depois do envio (regra de ouro 2).

## Banco
- `sql/0003_noticias.sql`: tabela `artigos` (radar_id, hash, titulo, link, veiculo, pais,
  publicado_em, coletado_em) com índice por radar e data.

## Código (Python, só biblioteca padrão, em `free-tier-watch/`)
| Arquivo | Faz |
|---|---|
| `noticias.py` | Funções puras: ler RSS e GDELT, hash, agrupar manchetes, pico, alcance, magnitude |
| `coletar.py` | Rodada de 2 h: para cada radar de interesse/evento ativo, busca, grava artigos, mede, cria/atualiza assuntos e medidas, marca fontes |
| `semanal.py` | Segunda 07:00: monta, avalia com IA, envia por Resend e registra o envio |
| `test_noticias.py` | Testes das funções puras e do e-mail (sem rede) e de integração na branch `testes` |

## Workflow
`.github/workflows/radar-noticias.yml`: `schedule` a cada 2 h roda `coletar.py`; segunda
10:00 UTC (07:00 Brasília) roda `semanal.py`; `workflow_dispatch` com escolha da tarefa.

## Sementes
Três interesses do dono: Petróleo, Chips e memória, Bitcoin, com palavras-chave em
português e inglês e um "o que me afeta" provisório para o dono reescrever no painel.

## Limites conhecidos (para a F5, antes de ligar alerta)
- Assunto coberto só pelo Google News fica com alcance desconhecido: um acontecimento grande
  só do Brasil chega no máximo a 5 (só o pico). Revisar antes do alerta urgente (limiar 7).
- O mesmo assunto em línguas diferentes vira dois assuntos (o agrupamento é por palavras).

## Verificação
1. `python -m unittest` verde (unitários + integração na branch `testes`).
2. `coletar.py` local contra a branch `testes`: assuntos com magnitude aparecem.
3. Rodada no Actions grava na produção; o Hoje mostra os assuntos.
4. `semanal.py --teste` manda a newsletter para o dono; conferir no e-mail.
