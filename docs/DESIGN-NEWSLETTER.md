# Caetus Monitor v2: newsletter pessoal com radar de mercado

Status: **design para aprovação** (22/10/2026). Nenhum código escrito ainda.

## 1. Em uma frase

O monitor deixa de ser só "aviso de free tier" e vira um **radar pessoal**: vigia
serviços que a gente usa, temas de mercado que interessam e eventos grandes do mundo,
guarda tudo, mede o tamanho de cada acontecimento e, toda semana, manda uma newsletter
dizendo **o que mudou e o que afeta você**. Evento grande não espera a semana: vira
alerta na hora.

Não é recomendação de investimento. O objetivo é **entender** ação e reação
(guerra no Oriente Médio → petróleo; IA → memória RAM → fabricantes de chip;
rompimento de barragem → Vale), não prever preço.

## 2. Decisões já tomadas

| Tema | Decisão |
|---|---|
| Motor de coleta | GitHub Actions (Python atual, ampliado) grava no **Neon** |
| Interface | App na **Vercel** lendo/escrevendo o Neon + endpoint **MCP** |
| Fontes de notícia | **GDELT** (mundo todo, a cada 15 min, mede volume) + **RSS** (Google News por tema, portais BR) |
| Usuários | Banco já com dono em toda tabela; no começo só nós entramos (senha única). Login por link no e-mail depois |
| Frequência | **Semanal** + **alerta urgente** para evento grande + **resumo do mês** |

## 3. Três tipos de radar

| Radar | Exemplo | O que é "novidade" |
|---|---|---|
| **Serviço** | Gemini, Neon, Vercel, Groq | A página de preço/limite ou a API mudou (é o que existe hoje) |
| **Interesse** | Petróleo, chips/memória RAM, Bitcoin, Ibovespa, eleições BR | Notícia nova sobre o tema, com tamanho medido |
| **Evento** | "Guerra Irã–Israel", "Eleição 2026" | Acompanhador aberto: junta tudo o que sai sobre aquele acontecimento numa linha do tempo até ser encerrado |

Cada radar tem um texto livre **"o que me afeta"** escrito pela pessoa (ou com ajuda
da IA). Ex.: *"Uso Gemini Flash grátis no bot da CELD; me afeta corte de cota diária
ou fim do plano grátis."* / *"Tenho posição em PETR4 e acompanho Brent; me afeta
tudo que mexe na oferta de petróleo."* É esse texto que a IA usa para escrever
"o que afeta você".

Radares podem ser ligados a **projetos** (CELD, Passo a Passo, bot, VoltFlow...), para
o e-mail dizer *quem* é afetado.

## 4. Arquitetura

```
 cron-job.org ──► GitHub Actions (Python)                      Vercel (Next.js)
                    │  coletar.py   serviços / GDELT / RSS        │  páginas
                    │  medir.py     tamanho do acontecimento      │  /api/mcp  ◄── Claude, Codex, qualquer IA
                    │  avaliar.py   IA: direção + o que afeta     │
                    │  enviar.py    alerta / semanal / mensal     │
                    ▼                                             ▼
                 ──────────────────── Neon (Postgres) ────────────────────
                                         │
                                       Resend ──► e-mail
```

- **Por que o Actions continua coletando:** sem limite curto de tempo, o Python atual
  já está testado e as regras de ouro (seção 9) já moram nele.
- **Ritmo:** notícias a cada **2 horas**; serviços continuam **semanais**.
  Cada rodada leva ~1 min ≈ 360 min/mês. Repo privado tem 2.000 min grátis/mês, então cabe.
- **Vercel:** só interface e MCP. Nada pesado roda lá.

## 5. Banco (Neon)

Toda tabela tem `usuario_id` (multiusuário pronto, mesmo usando só um no começo).

| Tabela | Guarda |
|---|---|
| `usuarios` | e-mail de destino, fuso, dia/hora da semanal, limite de alertas por dia, limiar de urgência |
| `projetos` | nome e descrição curta |
| `radares` | tipo (servico/interesse/evento), nome, "o que me afeta", palavras-chave, ativos (PETR4, BTC, BRENT...), config de checagem (o mesmo formato do `servicos.yaml`), ativo/pausado |
| `radar_projetos` | liga radar ↔ projeto |
| `fontes` | rss / gdelt / pagina / api, URL ou consulta, de qual radar, última leitura, falhas seguidas |
| `itens` | cada notícia ou mudança coletada: título, link, fonte, data, hash para não repetir |
| `retratos` | último retrato de cada serviço (sai da branch `estado/` e vem para cá) |
| `medidas` | tamanho do item: volume, países, pico, **magnitude** e **alcance** |
| `avaliacoes` | por item e pessoa: direção (piora/melhora/neutro/conferir), setores e ativos afetados, "o que afeta você", urgente sim/não |
| `envios` | cada e-mail mandado e quais itens foram nele (o que não foi lido/enviado fica para a semanal e para o mês) |
| `resumos` | resumo do mês já escrito |

## 6. A lógica de busca (o coração)

Quatro passos, nessa ordem. **Os dois primeiros não usam IA**, para a IA não decidir
sozinha o que é grande.

1. **Coletar.** Para cada interesse/evento: consulta GDELT (artigos + linha do tempo de
   volume) e Google News RSS com as palavras-chave; RSS fixos (InfoMoney, Valor,
   Reuters, etc.). Serviços: igual hoje. Repetidos saem por link canônico e título
   parecido.
2. **Medir o tamanho** (a "escala Richter" do acontecimento):
   - **Pico:** volume das últimas 24h comparado com a média dos últimos 30 dias do mesmo
     tema. 1× = normal, 5× = algo está acontecendo, 20× = acontecimento grande.
   - **Alcance:** em quantos países saiu notícia. 1 país = regional/nacional;
     muitos países e continentes = **global**.
   - **Magnitude 0–10** = combinação dos dois. Isso é número, não opinião.
3. **Avaliar com IA** (só o que passou do filtro, para gastar pouco): usando o
   "o que me afeta" de cada radar, a IA diz direção, ativos/setores tocados e escreve
   **uma frase "o que afeta você"**. Mesma reserva de hoje (Mistral → Grok → Groq).
   A IA nunca cria item nem link: só comenta o que já foi coletado.
4. **Decidir o envio:**
   - **Alerta urgente** se magnitude ≥ limiar (padrão 7) **e** casou com um interesse,
     no máximo 3 por dia. Alerta também abre (ou alimenta) um **evento** automático.
   - **Semanal:** tudo não enviado da semana, agrupado por radar, maiores primeiro.
   - **Mensal (dia 1):** o mais importante do mês, **o melhor e o pior**, por radar, e o
     que segue em aberto.

## 7. Interface (Vercel)

Mobile-first, cara de app (botões grandes, ícones, pouco texto), tema claro e escuro por tokens.

| Página | Para quê |
|---|---|
| **Hoje** | A newsletter na tela: alertas no topo, depois itens por radar, cada um com magnitude, link e "o que afeta você" |
| **Eventos** | Acompanhadores abertos, cada um com linha do tempo e gráfico de volume; botão encerrar |
| **Radar** | Serviços, interesses e projetos: criar, pausar, escrever "o que me afeta", ver fontes e se estão funcionando |
| **Arquivo** | Semanas e meses anteriores, com busca |
| **Configurações** | E-mail de destino, dia/hora da semanal, limiar e limite de alertas, botão "mandar e-mail de teste" |

**Direção visual (proposta):** referência de *sala de monitoramento sísmico*, não de
jornal. Elemento marcante: a **régua de magnitude**, uma faixa horizontal tipo sismógrafo
em cada item e no topo de cada evento, que mostra de relance se aquilo é tremor local
ou terremoto global. Resto da tela quieto.
- Cores: fundo névoa `#E9EDF0`, tinta `#14212B`, piora carmim `#B23A48`, melhora verde
  petróleo `#2F7D6D`, alerta âmbar `#E0A13A`, neutro `#6B7A86` (escuro equivalente).
- Letras: títulos *Bricolage Grotesque*, texto *Source Sans 3*, números e magnitude
  *JetBrains Mono*.

**Plataforma de Assuntos (protótipo de 09/12, `docs/prototipos/plataforma-assuntos.html`):** o mesmo
mundo, estendido. Registro do que o protótipo fixou:
- **Mesa de estações**: cada Assunto é uma linha da mesa (nome, a frase da pessoa em itálico, o que a
  estação escuta, estado e ações), separadas por linhas finas, sem cartões. No computador são 3
  colunas (identidade | traço | estado); no celular o traço sobe para logo depois da frase.
- **Traço**: variação diária dos últimos 30 dias em SVG, linha de base no meio, meia altura = 12%,
  linhas finas nas segundas (dias do resumo). Evento = linha carmim com rótulo à esquerda ("05/12
  alerta") e faixa carmim a 12% nos dias da queda. Parada ou sem fonte = linha tracejada neutra.
- **Estados**: escutando (ícone verde petróleo, texto em tinta); fonte com problema (ícone âmbar e
  caixa âmbar-fundo dizendo qual fonte caiu e que as outras seguem); pausada (texto suave).
- **Dias limpos**: régua de 60 marcas (maior a cada 10), verde petróleo nos dias limpos.
- **Movimento**: um só, na prévia do Novo assunto: a pena percorre os 30 dias em velocidade
  constante (clip-path, 2,4 s) e cada marca aparece quando a pena passa. Sem movimento com
  `prefers-reduced-motion`.
- Número em texto corrido usa a fonte do texto com algarismos tabulares; JetBrains Mono fica nas
  medidas dos traços (datas do eixo, rótulo do evento).

## 8. Configurar por IA (MCP)

Endpoint `/api/mcp` na Vercel, protegido por chave. Qualquer IA (Claude, Codex) liga e
configura falando. Ferramentas:

| Ferramenta | Faz |
|---|---|
| `listar_radares` / `listar_itens` | Ler o que existe e o que chegou |
| `adicionar_servico` | Ex.: "vigiar o Gemini": recebe nome, URL de preços/limites, "o que me afeta", projetos |
| `adicionar_interesse` | Tema + palavras-chave + ativos + "o que me afeta" |
| `abrir_evento` / `encerrar_evento` | Acompanhador de evento |
| `adicionar_fonte` / `testar_fonte` | Testar lê a fonte na hora e mostra o que viria, sem gravar |
| `ajustar_configuracao` | E-mail, horários, limiar |

Exemplo do fluxo: você diz no Claude "quero vigiar o Google Gemini"; o Claude acha a
página oficial de preços e limites, chama `testar_fonte`, mostra o resultado, e só
então `adicionar_servico`.

A interface não terá IA própria no começo. A ajuda para escrever "o que me afeta"
e a **pesquisa de fontes por IA** ficam para a fase 6.

## 9. Regras de ouro (herdadas e novas)

1. A IA nunca engole alerta: se falhar, vai o dado bruto.
2. Retrato/estado só é gravado depois do envio.
3. Alarme falso é pior que silêncio (vale para notícia também: limiar e teto diário).
4. Todo item tem link da fonte. Sem link, não entra.
5. Nunca imprimir chave em log, commit ou chat.
6. Fonte que falha 3 vezes seguidas aparece como "fonte com problema" na tela, nunca some calada.
7. Textos dizem "o que afeta", nunca "compre/venda".

## 10. Fases

| Fase | Entrega | Pronto quando |
|---|---|---|
| **F1** | Neon criado, `servicos.yaml` importado, Actions grava itens/retratos no banco (yaml vira reserva) | O e-mail semanal de serviços sai igual hoje, lendo do banco |
| **F2** | App na Vercel: Hoje, Radar, Arquivo, Configurações (só leitura + editar radares e e-mail) | Consigo cadastrar um serviço pela tela e ele aparece na rodada seguinte |
| **F3** | Interesses com GDELT + RSS, medida de magnitude, avaliação por IA, semanal com notícias | Newsletter semanal com 3 interesses reais (petróleo, chips, Bitcoin) |
| **F4** | MCP | "Vigiar o Gemini" feito só conversando com o Claude |
| **F5** | Alerta urgente, eventos com linha do tempo, resumo do mês | Um evento grande gera alerta e abre acompanhador sozinho |
| **F6** | Login por link no e-mail, ajuda da IA no "o que me afeta", pesquisa de fontes por IA | Outra pessoa usa com a conta dela |

## 11. Fora do escopo agora

Cotações em tempo real, gráficos de preço, carteira de ações, recomendação de compra e
venda, app nativo, WhatsApp.

## 12. Decidido em 22/10/2026

- Semanal: **segunda 07:00** (Brasília).
- Alertas: no máximo **3 por dia**, a partir da **magnitude 7**.
- Neon: projeto novo **`caetus-monitor`** (`super-shadow-43855228`, aws-sa-east-1), plano
  gratuito confirmado (até 100 projetos; 1 GB e 100 CU-hora por projeto). Conexão no `.env`
  local como `DATABASE_URL`; falta cadastrar como secret no GitHub e na Vercel.
- Repositório `Rick-Caetano/caetus-monitor` é **privado** (2.000 min/mês de Actions; o
  ritmo de 2 em 2 horas usa ~360).
- Cuidado com o 1 GB: guardar de cada notícia só título, link, fonte, data e trecho curto,
  nunca a página inteira; itens sem avaliação com mais de 180 dias são apagados.
