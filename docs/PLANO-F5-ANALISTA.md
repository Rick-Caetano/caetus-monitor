# F5 — Analista de segunda ordem e leitura do mercado

Aprovado pelo dono em 08/12/2026 ("faça tudo em sequência"). Conselho:
`empresas/caetus_systems/memoria/conselho/2026-12-08-caetus-monitor-redesenho.md`.

## O problema (caso real)

Em 05/12 a Anthropic e a OpenAI publicaram que modelos ainda não lançados acharam fraquezas na
matemática de parte da criptografia da internet (sem ameaça imediata, segundo elas). A ordem dos
fatos importa, porque mostra o mercado precificando o medo antes da confirmação:

| Data | O que aconteceu |
|---|---|
| 30/11 | Primeiro sinal público: a Anthropic diz ter achado uma fraqueza teórica (NPR, Guardian) |
| 01/12 | Hacker News discute os achados (814 pontos) |
| 03/12 | A NSA recomenda migrar já para criptografia pós-quântica |
| 03 a 05/12 | Bitcoin de US$ 58,9 mil para US$ 43 mil (−26,9%); Ether −19,3% |
| 05/12 | Declaração conjunta: sem ameaça imediata, migração até 2027 |

A ligação entre a queda e a notícia é plausível e saiu na imprensa, mas continua sendo hipótese: o
monitor deve apresentá-la assim. A semanal de 07/12 abriu com
"Nada grande nesta semana" e ligou a declaração a "custos de segurança → NVDA, efeito incerto".
Todos os seis itens em verificação seguiram o mesmo molde: "IA → mais GPU → NVDA/AMD em alta".

O que o dono queria (palavras dele, resumidas): a IA tem de **raciocinar como o mercado**. Se a
criptografia está em risco, o mercado precifica o medo antes de qualquer coisa acontecer; quem depende
de criptografia sofre (cripto, bancos, pagamentos, sistemas); na crise alguém ganha e algo fica barato
demais. Isso é oportunidade, com risco. E ver oportunidades que ele não está vendo, no mercado todo.

Causas no código:
1. Triagem num lote só, `reasoning_effort: low`, prompt sem método de 2ª ordem: sai o molde genérico.
2. Tecnologia só vira fenômeno com 3 dias de atenção. O mercado reagindo não conta como prova. Sem
   fenômeno não há modo foco, e é o foco que escreve causas, consequências e oportunidades.
3. O prompt exclui "cotação do dia": um movimento enorme de mercado nunca vira assunto.
4. Duas rodadas caíram (04 e 05/12) por um bug de banco (corrigido em b902808) e o e-mail não avisou
   que o monitor tinha ficado cego.

## O que muda

### 1. Leitura do mercado, 2 vezes por dia (`mercado.py`, tabela `mercado`)
- Horários (decisão do dono): 1 a 2 h depois da abertura e pouco antes do fechamento. B3 abre 10h,
  NYSE 11h30 (horário de Brasília em dezembro) → **12h30**; fechamento B3 17h → **16h30**. Dias
  úteis. Cripto não fecha: sábado e domingo uma leitura às 12h30.
- Lista: índices e termômetros (Ibovespa, S&P 500, Nasdaq, VIX, dólar em reais, juros de 10 anos dos
  EUA, ouro, Brent, Bitcoin, Ether), representantes dos setores dos cards (bancos, seguros, celulose,
  elétricas, farmácias, tecnologia e chips dos EUA, TROW, PG, UNH) e todo ticker citado por um
  fenômeno aberto.
- Para cada ativo: variação de 1 e 3 pregões e o **z-score** do movimento de 3 pregões contra a
  volatilidade diária dos 30 anteriores (z = retorno 3d ÷ (desvio diário × √3)). Anormal = |z| ≥ 2,5
  e |variação| ≥ 3%. Sem IA.
- Movimento anormal vira **sinal** (fonte `mercado`) com pontos pela força do z (2,5 → 2; 3,5 → 3;
  5 → 4). A leitura roda às 15h30 e 19h30 UTC; a rodada de fenômenos seguinte (radar a cada 2 h,
  no minuto 17) pega os sinais 47 minutos depois. Não há gatilho entre os dois workflows: menos
  peças para quebrar, e 47 minutos não mudam nada para quem lê o e-mail.

### 2. O mercado conta como prova
- Sinal de mercado ligado a um fenômeno aberto (mesmo termo, ou a IA diz "mesmo" ao vê-lo como
  candidato) é evidência dele.
- Um fenômeno em verificação vira fenômeno quando o mercado reagiu (sinal de mercado com 2+
  pontos nos últimos 3 dias). Assim a declaração de 05/12 teria sido confirmada pela queda do
  Bitcoin, entrado em foco e saído com a análise completa.
- Movimento anormal sem explicação conhecida vai à triagem como candidato ("Bitcoin −27% em 3
  pregões, z −4,1"). A IA decide se é choque de mercado e o modo foco procura o porquê.

### 3. A IA pensa em segunda ordem
- Triagem: método explícito antes da resposta. (a) O que o mercado vai temer ou esperar antes de o
  fato acontecer. (b) Quem depende disso, com a cadeia de dependência. (c) Quem perde e quem ganha.
  (d) O ativo central com ticker do Yahoo. Proibido o molde genérico ("lançamento de IA → GPUs")
  quando o fato não é sobre chips. `reasoning_effort` médio.
- Foco: nova seção do método, "como o mercado leu" (o que os preços já mostram = medo ou euforia
  precificados). Consequências de 1ª, 2ª e 3ª ordem. Oportunidades com **tese, risco e o que
  invalida**, inclusive fora dos cards e em ativos que caíram além do que o fato justifica.
  `reasoning_effort` médio (o alto foi testado em 09/12 e gastou todo o limite da Groq grátis
  pensando, sem resposta). Nunca "compre/venda" nem preço-alvo.
- A ordem de importância no e-mail segue o efeito sobre a carteira do dono e o tamanho do
  movimento de mercado.

### 4. E-mails
- Alerta e análise completa: oportunidades com risco e "o que invalida"; linha "como o mercado leu".
- Semanal: seção **Mercado da semana** (movimentos anormais, com o fenômeno ligado ou "sem causa
  conhecida"). O título nunca diz "nada grande" quando o mercado teve movimento anormal.
- **Cegueira**: tabela `rodadas` (cada rodada concluída grava uma linha). O e-mail diz quando o
  monitor ficou mais de 12 h sem rodar ("de 04/12 06h a 05/12 20h sem rodadas").

### 5. Prova
- Testes sem rede para o cálculo de z, a leitura do Yahoo, a ligação ao fenômeno, a confirmação pelo
  mercado, os novos campos da análise e os e-mails.
- `avaliar.py cripto-0512`: roda a triagem e o foco **com a IA de verdade** sobre o caso de 05/12
  (manchete, sinal do HN, preços de 02 a 05/12) e confere a rubrica: cripto/Bitcoin em baixa por medo;
  sistema financeiro, bancos ou pagamentos; quem ganha (segurança pós-quântica ou cibersegurança);
  oportunidade com risco e o que invalida; ativo central não é GPU. Aceite da F5 = rubrica passando.

### 6. Resultado da avaliação real (09/12)

Sete voltas com a IA de verdade (Groq, gpt-oss-120b), cada uma gastando a mesma cota da produção:

| Volta | Triagem | Foco (normal / difícil) | O que tinha mudado |
|---|---|---|---|
| 1 a 3 | 5/6 | 0/7 | (a avaliação pedia raciocínio alto, que a produção já não usava) |
| 4 | 6/6 | – / 6 de 7 | prompt: "quem depende, não só o ativo que já caiu" |
| 5 | 5/6 | 0/7 / 0/7 | régua aceita "pós‑quantum"; a 2ª chamada esbarrou no limite por minuto |
| 6 | 2/6 | 5/7 / 4/7 | avaliação chama as funções da produção; espera repetida até 75 s |
| 7 | 5/6 | **6/7 / 5/7** | trava de chips no código |

O que fez diferença, por ordem de peso:
1. **A avaliação testava outro caminho.** Ela tinha a própria cópia da pergunta do foco, com
   raciocínio alto; a produção já pedia médio. O alto gasta os 4.860 tokens pensando e não responde.
   Agora `avaliar.py` chama `fenomenos.classificar` e `foco.analisar`, as mesmas da produção, e um
   teste garante isso.
2. **Limite por minuto da Groq grátis (8 mil tokens, entrada + saída).** Uma pergunta do foco usa
   5,4 a 7,8 mil: cabe uma por minuto. O pedido grande demais encolhe o `max_tokens`; o 429 espera o
   tempo pedido e repete enquanto a soma das esperas cabe em 75 s (a Groq às vezes pede mais uns
   segundos depois da primeira espera).
3. **Molde de chips travado no código.** Item do foco ou efeito da triagem ligado a chips só fica se
   alguma notícia ou sinal dele fala de chips (`foco.fala_de_chips`). O prompt sozinho não segurava.

**O aceite não fechou por inteiro.** O que ainda falha: o foco cita bancos e pagamentos entre os que
perdem em só 1 de 4 voltas válidas, e a frase da cadeia da triagem às vezes ainda fala de chips (a
trava tira os efeitos, não reescreve a frase). Ficam para a próxima rodada de ajuste, com o mesmo
caso congelado.

**Capacidade de IA (vale para a produção):** hoje só a Groq responde. A OpenRouter tirou o
gpt-oss grátis (404, e o reserva escolhido pedia crédito: corrigido para nunca escolher modelo de
imagem) e a chave da Mistral está com limite 0 por minuto. Se a Groq cair, o monitor fica sem análise.

### Fora da F5
- Plataforma de Assuntos para outras pessoas: só depois de 60 dias sem falha (decisão do dono).
  Desenho em `docs/DESIGN-PLATAFORMA.md`, sem código.
- Minutos do GitHub Actions: pendência do dono. A leitura 2x/dia gasta pouco (~2 min/dia).
