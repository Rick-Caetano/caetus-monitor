# Plataforma de Assuntos: desenho (sem código)

Status: **desenho para decisão do dono**, 09/12/2026. Nada disso está implementado. Só começa a ser
construído depois que a F5 (analista de segunda ordem) passar **60 dias sem falha** (decisão do dono,
08/12). Base: conselho de 08/12 (`empresas/caetus_systems/memoria/conselho/2026-12-08-caetus-monitor-redesenho.md`)
e `PRODUCT.md`. Protótipo navegável: `docs/prototipos/plataforma-assuntos.html`.

## 1. Em uma frase

Qualquer pessoa escreve, do jeito dela, o que quer acompanhar ("tenho Bitcoin e quero saber quando
algo ameaça a segurança dele"); o monitor transforma a frase num **Assunto**, mostra na hora como o
e-mail vai chegar, e daí em diante só escreve quando algo importa, já dizendo o que aquilo provoca.

## 2. O que já está decidido

| Tema | Decisão | De quem |
|---|---|---|
| Conceito para o usuário | Um só: **Assunto**. Interesse, vigia e fonte são coisas de dentro | Conselho, 4 de 4 |
| Quando abrir | Só depois de 60 dias sem falha | Dono, 08/12 |
| "Oportunidade" | Só nos e-mails do dono. Para terceiros, a palavra sai | Dono e conselho |
| Régua de sucesso | "Não fui pego de surpresa" | Conselho, rodada 2 |
| Simplicidade | Configurar falando; ver o e-mail antes de salvar | Pedido do dono |

## 3. O Assunto

A pessoa vê uma lista curta de Assuntos. Cada um nasce de uma frase e vira uma **ficha** que a IA
monta e a pessoa confere:

```json
{
  "nome": "Meu Bitcoin",
  "frase": "Tenho Bitcoin e quero saber quando algo ameaça a segurança dele",
  "por_que_importa": "Tenho posição em Bitcoin; me afeta tudo que ameaça a criptografia ou derruba o preço",
  "vigias": [
    {"tipo": "serie",  "alvo": "BTC-USD", "regra": "movimento fora do normal (|z| ≥ 2,5)"},
    {"tipo": "tema",   "alvo": "criptografia quebrada, computação quântica, ECDSA"},
    {"tipo": "tema",   "alvo": "regulação de criptomoedas no Brasil e nos EUA"},
    {"tipo": "agenda", "alvo": "decisões do Fed (juros)"}
  ],
  "intensidade": "so_o_grande",
  "entrega": "email"
}
```

- **Catálogo fechado de vigias** (a IA só escolhe entre estes; nunca inventa fonte):
  - `serie`: preço ou índice (Yahoo), com o z-score que a F5 já usa.
  - `tema`: notícias e sinais de atenção (Google Notícias, HN, X, Bluesky, Trends) sobre termos.
  - `pagina`: uma página que muda (preço e limite de serviço; é o free-tier-watch de hoje).
  - `agenda`: data marcada (Copom, Fed, balanço, eleição, jogo). Avisa antes e lê o resultado.
- **Intensidade**, três posições e nenhuma outra: `so_o_grande` (alerta só para fenômeno confirmado),
  `semanal` (entra no resumo da segunda), `tudo` (alerta + semanal). Padrão: `so_o_grande`.
- **Fonte compartilhada**: cada fonte (um ticker, uma busca, uma página, um calendário) é lida uma
  vez por rodada para todo mundo. Mil pessoas com Bitcoin = uma leitura do BTC-USD.

## 4. Criar um Assunto (o fluxo inteiro)

1. A pessoa escreve a frase (no painel ou para uma IA pelo MCP).
2. A IA monta a ficha usando só o catálogo, e roda `testar_fonte` em cada vigia nova (sem gravar).
3. **Prévia "o e-mail vai chegar assim"**: o monitor repassa os últimos 30 dias guardados pela ficha
   e mostra o que a pessoa teria recebido. Ex.: "Nos últimos 30 dias você teria recebido 1 alerta
   (05/12, criptografia e Bitcoin) e 4 semanais". Zero e-mail em 30 dias também é resposta útil.
4. A pessoa ajusta falando ("menos regulação, mais segurança") ou toca em Salvar.

Editar é o mesmo fluxo. Pausar e apagar ficam a um toque.

## 5. Como fica por dentro

```
fontes        (id, tipo serie|tema|pagina|agenda, chave única, saúde, última leitura)   compartilhada
vigias        (id, assunto_id, fonte_id, regra jsonb)                                   por pessoa
assuntos      (id, usuario_id, nome, frase, por_que_importa, intensidade, estado)        por pessoa
fenomenos     detecção GLOBAL (uma triagem para todos), como hoje
ligacoes      (fenomeno_id, assunto_id, efeito, direcao)                                 por pessoa
```

- **A detecção é global; a personalização é barata.** A triagem e o foco rodam uma vez por rodada
  para o mundo, não por pessoa. Por pessoa só há a ligação "este fenômeno toca este Assunto", feita
  primeiro por regra (o ticker ou o termo da vigia aparece no fenômeno) e, quando a regra não decide,
  por uma chamada curta de IA. Sem isso a conta de IA cresce com o número de pessoas e o plano grátis
  (hoje uma Groq com 8 mil tokens por minuto) não aguenta nem dez.
- **Migração do que existe:** cards (`acompanhamentos`) viram Assuntos do dono; radares viram vigias
  de `tema` ou `pagina`; a lista da leitura do mercado vira fontes `serie`; os serviços do
  free-tier-watch viram vigias de `pagina`. O dono não perde nada nem refaz nada.

## 6. O e-mail: resumo do resumo

Três camadas, e a pessoa para na que quiser:

1. **Assunto do e-mail** já diz o fato e o Assunto tocado: `Meu Bitcoin · criptografia em risco, BTC −26,9% em 3 dias`.
2. **Três linhas**: o que aconteceu; o que isso provoca (quem perde, quem ganha); como o mercado leu.
3. **Detalhe** (abre no painel): a cadeia completa, as notícias com link e o que invalida a hipótese.

Para o **dono**, a camada 2 inclui "Oportunidade" com risco e o que invalida, como a F5 já faz. Para
**terceiros**, a mesma informação vira **"Quem pode ganhar"**, no nível de setor (segurança digital,
quem vende a solução), sem ticker e sem "caiu demais" (avaliar preço é recomendação). Proposta a confirmar.

## 7. Retorno da pessoa

O conselho divergiu (botões "importou / não me mande" x só "silenciar"). Proposta que concilia:

- Em cada alerta, um toque: **"Não me mande isso"** (silencia aquele tipo naquele Assunto).
- Toda segunda, uma pergunta só, no fim da semanal: **"Algo te pegou de surpresa esta semana?"**
  (sim, com uma frase / não). É a régua de sucesso medida direto. Cada "sim" vira caso de teste
  congelado, como o `casos/cripto-0512.json`.

## 8. Quando abrir: os 60 dias

Conta a partir do dia em que a F5 entrar em produção. O contador zera com qualquer uma destas falhas:

- **Cegueira**: mais de 12 h sem rodada concluída (a tabela `rodadas` já mede).
- **Alarme falso**: fenômeno confirmado que o dono marca como não sendo.
- **Surpresa**: o dono responde "sim" à pergunta da semanal, e o monitor tinha os dados para avisar.
- **Avaliação vermelha**: `avaliar.py` reprovando um caso congelado depois de mudança de prompt ou modelo.

O painel mostra "dias limpos: N de 60". Passados os 60: piloto com 3 pessoas de perfis diferentes
(investidor, torcedor, cidadão), sugestão da cadeira do ChatGPT. Abrir geral só depois do piloto.

## 9. Custos e limites que travam a abertura

- **IA**: hoje só a Groq responde (OpenRouter perdeu o modelo grátis, a chave da Mistral está com
  limite 0). Antes do piloto: segunda fonte de IA funcionando de verdade, testada por chamada real.
- **Agendador**: minutos do GitHub Actions acabam (pendência do dono). A leitura do mercado 2x/dia
  gasta ~2 min/dia; com terceiros, o agendador precisa sair do Actions (o conselho sugeriu cron de
  Cloudflare Worker para as séries).
- **Login**: hoje senha única. Para terceiros: login por link no e-mail (já previsto em 22/10).

## 10. Fases

| Fase | O que entra | Quando |
|---|---|---|
| F5 | Analista de segunda ordem, mercado 2x/dia, cegueira, avaliação | Agora (feito em 09/12) |
| P1 | Assunto só para o dono: migração dos cards, tela de Assuntos, ficha | Depois de 30 dias da F5 sem falha |
| P2 | Prévia "o e-mail vai chegar assim" e pergunta da surpresa | Junto com P1 ou logo depois |
| P3 | Piloto com 3 pessoas | Depois dos 60 dias limpos |
| P4 | Aberto | Depois do piloto, com login por link e agendador fora do Actions |

## 11. Fora deste desenho

Preço, nome comercial, app nativo, WhatsApp como canal (o canal é e-mail), futebol ao vivo
(corretoras e SofaScore já avisam na hora).
