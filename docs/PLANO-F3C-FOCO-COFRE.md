# F3c: cofre de chaves, cards reais, modo foco e Apify

Aprovado pelo dono em 22/10/2026, depois da F3b. A F4 (MCP) vem logo depois.

## Entregas, nesta ordem

### 1. Cofre de chaves (Ajustes › Chaves)
- `sql/0005_cofre_foco.sql`: extensão `pgcrypto` e a tabela `chaves`, global e não por usuário:
  - colunas: provedor, segredo `bytea` (`pgp_sym_encrypt`), `final` (4 últimos caracteres), impressao `bytea` única (sha256), ativo, modelo opcional;
  - saúde: ultimo_ok_em, ultimo_erro_em, ultimo_erro, falhas.
- Senha-mestra `COFRE_CHAVE`. Fica na Vercel (produção) e no GitHub (secret), nunca no banco nem no log.
- Provedores:

  | Provedor | Uso |
  |---|---|
  | groq | IA |
  | cerebras | IA |
  | nvidia | IA |
  | mistral | IA |
  | gemini | IA (endpoint compatível com OpenAI) |
  | openrouter | IA |
  | xai | IA |
  | apify | token das fontes sociais |

- Painel: colar várias chaves de uma vez, uma por linha. O provedor é deduzido do prefixo (`gsk_`, `AIza`/`AQ.`, `nvapi-`, `csk-`, `sk-or-`, `xai-`, `apify_api_`); quando o prefixo não diz, a pessoa escolhe. Cada chave é testada na hora (GET /models, ou /users/me no Apify). Ações: remover, desligar e religar.
- Python, `cofre.py`:
  - `carregar(db)` decifra no SQL com a senha-mestra;
  - `resumir.usar_chaves(lista)` põe as chaves do cofre na frente das do ambiente, que viram reserva;
  - cada chave é uma tentativa própria, então a falha de uma pula só ela;
  - no fim da rodada, `cofre.registrar(db, resumir.uso)` grava ok e erro.
- Importar as chaves que já existem nos `.env` locais, sem imprimir valor e mostrando só a contagem.

### 2. Cards reais + aviso imediato ligado
- Trocar os 5 cards provisórios:
  - **negócio:** Caetus Systems;
  - **investimentos:**
    - Bitcoin;
    - Tesouro Direto;
    - setores BR: Seguros, Bancos, Energia elétrica, Autopeças, Celulose, Farmacêutico;
    - setores EUA: Tecnologia, Gestão de investimentos (T. Rowe Price), Higiene e cuidados pessoais (P&G), Saúde e planos de saúde (UnitedHealth);
  - **de interesse:** IA e tecnologia, Petróleo, Chips e memória.
- Variável `FENOMENO_AVISO=1` no repositório.
- O e-mail de urgência traz:
  - o que aconteceu e o caminho;
  - **o que afeta você**: os cards atingidos;
  - **outros setores e ativos**;
  - a primeira análise do foco, quando já houver;
  - a promessa da análise completa.

### 3. Modo foco
- Novas colunas em `fenomenos`:
  - `foco_ate`, `foco_rodadas`;
  - `analise jsonb`;
  - `analise_em`;
  - `completo_avisado_em`.
- Quando entra no foco:
  - quando o fenômeno é confirmado, ganha 48 h de foco;
  - no máximo 2 ao mesmo tempo; os outros esperam por ordem de força.
- O que cada rodada de 2 h faz com cada fenômeno em foco:
  1. **Notícias novas.** Google News RSS (pt-BR e en-US) com os termos de busca que a IA escolheu (`analise.busca`). Junta só o que ainda não foi visto, até 15 itens, e guarda os últimos 40.
  2. **Preços.** Yahoo Finance (`/v8/finance/chart/<ticker>`) dos tickers citados. Calcula a variação desde o fechamento anterior ao primeiro sinal.
  3. **IA.** Recebe o fenômeno, os cards, a análise anterior, as notícias numeradas e os preços. Devolve:
     - `causas[]`, `consequencias[]` (ordem 1 = direto, 2 = em cadeia) e `oportunidades[]`;
     - em cada item: setor ou ativo, ticker opcional, direção, horizonte, `provas` (números das notícias) e `card` (se atinge um card);
     - também `busca` (até 3 termos) e `grau` (baixo/médio/alto).
  4. **Prova com dados, regra no código e não na IA.** O item só fica "confirmado" com 2+ notícias citadas, ou com o preço do ticker andando na direção dita (±2%). Caso contrário fica "hipótese".
- O foco termina quando passam 48 h, ou com 24 h + 2 rodadas sem notícia nova. Nessa hora sai o e-mail "análise completa" (com `--avisar`).
- Painel e semanal mostram a análise: causa, consequência, oportunidade, o selo hipótese/confirmado e quanto o preço já andou.

### 4. Apify (TikTok e Instagram)
- Token no cofre (provedor apify).
- Roda 1 vez por dia, na primeira rodada depois das 12:00 de Brasília. A tabela `execucoes` guarda a última vez.
- Trava de custo: `GET /v2/users/me/limits`. Com uso no mês ≥ US$ 4, pula a leitura e avisa no relato.
- Fontes:
  - TikTok: hashtags em alta BR e US (Creative Center);
  - Instagram: assuntos em alta.
- Pontos por posição: top 3 = 2, top 10 = 1. Recalibrar depois de uma semana de dados.
- Facebook não tem leitor de assuntos em alta (nem pago).

### 5. F4: MCP
Seguir o `DESIGN-NEWSLETTER.md` §8, mais as ferramentas de cards e fenômenos (listar, foco).

## Verificação
- Testes unitários e de integração (branch Neon `testes`) para cada entrega.
- Rodada real em produção.
- E-mail de aviso de teste com o fenômeno histórico da prévia.
- Deploy na Vercel e um run do Actions.
