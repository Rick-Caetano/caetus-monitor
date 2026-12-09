import { createHash, timingSafeEqual } from "node:crypto";
import { createMcpHandler } from "mcp-handler";
import { z } from "zod";
import { dono, sql } from "@/lib/db";
import { gravarCard, gravarRadar } from "@/lib/operacoes";
import { catalogoPublico } from "@/lib/catalogo";
import { enderecoPublico } from "@/lib/rede";
import { curto, normalizar, precoAgora, promessa, REGRAS } from "@/lib/alertas";

// MCP do Caetus Monitor (F4, docs/DESIGN-NEWSLETTER.md §8): qualquer IA (Claude, Codex) configura o
// monitor conversando. Protegido pela chave MCP_CHAVE (cabeçalho Authorization: Bearer).
// Mesmas regras da tela: as gravações passam por lib/operacoes.ts.

type Conteudo = { content: { type: "text"; text: string }[]; isError?: boolean };

const texto = (dado: unknown): Conteudo => ({
  content: [{ type: "text", text: typeof dado === "string" ? dado : JSON.stringify(dado, null, 1) }],
});
const erro = (msg: string): Conteudo => ({ ...texto(msg), isError: true });

function textoDaPagina(corpo: string): { titulo: string | null; texto: string } {
  const titulo = corpo.match(/<title[^>]*>([^<]*)<\/title>/i)?.[1]?.trim() ?? null;
  const limpo = corpo
    .replace(/<(script|style|noscript)[\s\S]*?<\/\1>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/\s+/g, " ")
    .trim();
  return { titulo, texto: limpo };
}

const handler = createMcpHandler(
  (server) => {
    server.registerTool(
      "resumo",
      {
        title: "Resumo do monitor",
        description: "O que está acontecendo agora: fenômenos confirmados e em foco, assuntos em verificação, " +
          "mudanças recentes nos serviços vigiados, quantos cards e radares existem e a saúde das chaves de IA.",
        inputSchema: z.object({}),
      },
      async () => {
        const eu = await dono();
        const [fen, mud, contas, chaves] = await Promise.all([
          sql`select id, titulo, categoria, estado, forca::float as forca, foco_ate > now() as em_foco, resumo
              from fenomenos where usuario_id = ${eu.id} and estado in ('fenomeno', 'verificando')
                and ultimo_sinal_em > now() - interval '14 days' order by estado = 'fenomeno' desc, forca desc`,
          sql`select i.titulo, r.nome as servico, i.coletado_em from itens i join radares r on r.id = i.radar_id
              where i.usuario_id = ${eu.id} and i.tipo = 'mudanca' and i.coletado_em > now() - interval '7 days'
              order by i.coletado_em desc limit 10`,
          sql`select (select count(*) from acompanhamentos where usuario_id = ${eu.id} and ativo)::int as cards,
                     (select count(*) from radares where usuario_id = ${eu.id} and ativo)::int as radares,
                     (select count(*) from fenomenos where usuario_id = ${eu.id} and estado = 'descartado'
                        and primeiro_em > now() - interval '24 hours')::int as descartados_24h`,
          sql`select provedor, count(*) filter (where ativo)::int as ativas,
                     count(*) filter (where ativo and falhas >= 3)::int as com_erro from chaves group by provedor`,
        ]);
        return texto({ fenomenos: fen, mudancas_servicos_7_dias: mud, ...contas[0], chaves });
      },
    );

    server.registerTool(
      "listar_fenomenos",
      {
        title: "Listar fenômenos",
        description: "Fenômenos por estado (fenomeno, verificando ou descartado) dos últimos N dias.",
        inputSchema: z.object({
          estado: z.enum(["fenomeno", "verificando", "descartado"]).optional(),
          dias: z.number().int().min(1).max(90).default(14),
        }),
      },
      async ({ estado, dias }) => {
        const eu = await dono();
        const linhas = await sql`
          select id, titulo, categoria, estado, forca::float as forca, motivo, resumo, cadeia, foco_ate > now() as em_foco,
                 primeiro_em, ultimo_sinal_em
          from fenomenos where usuario_id = ${eu.id} and (${estado ?? null}::text is null or estado = ${estado ?? null})
            and ultimo_sinal_em > now() - make_interval(days => ${dias})
          order by ultimo_sinal_em desc limit 50`;
        return texto(linhas);
      },
    );

    server.registerTool(
      "ver_fenomeno",
      {
        title: "Ver fenômeno",
        description: "Tudo de um fenômeno: caminho, efeitos nos cards, sinais de atenção e a análise do modo foco " +
          "(causas, consequências, oportunidades, notícias citadas e quanto o preço já andou).",
        inputSchema: z.object({ id: z.number().int() }),
      },
      async ({ id }) => {
        const eu = await dono();
        const [f] = await sql`
          select f.*, coalesce((select jsonb_agg(jsonb_build_object('fonte', s.fonte, 'rotulo', s.rotulo,
                   'pontos', s.pontos, 'dia', s.dia, 'link', s.link) order by s.dia) from fenomeno_sinais s
                   where s.fenomeno_id = f.id), '[]'::jsonb) as sinais
          from fenomenos f where f.id = ${id} and f.usuario_id = ${eu.id}`;
        return f ? texto(f) : erro(`Fenômeno ${id} não existe.`);
      },
    );

    server.registerTool(
      "listar_radares",
      {
        title: "Listar radares",
        description: "Radares de serviço (páginas de preço e limite vigiadas), de interesse (temas de notícia) e de evento.",
        inputSchema: z.object({ tipo: z.enum(["servico", "interesse", "evento"]).optional() }),
      },
      async ({ tipo }) => {
        const eu = await dono();
        const linhas = await sql`
          select id, tipo, nome, ativo, critico, o_que_me_afeta, palavras_chave, ativos, config->>'url' as url
          from radares where usuario_id = ${eu.id} and (${tipo ?? null}::text is null or tipo = ${tipo ?? null})
          order by tipo, nome`;
        return texto(linhas);
      },
    );

    server.registerTool(
      "testar_fonte",
      {
        title: "Testar fonte",
        description: "Lê uma página pública agora e mostra o título e o começo do texto, sem gravar nada. " +
          "Use antes de adicionar_servico para conferir que a página de preços ou limites é a certa.",
        inputSchema: z.object({ url: z.string().url() }),
      },
      async ({ url }) => {
        if (!enderecoPublico(url)) return erro("Só páginas públicas (http ou https, fora de rede interna).");
        try {
          const r = await fetch(url, {
            headers: { "User-Agent": "Mozilla/5.0 (caetus-monitor; testar_fonte)" },
            redirect: "follow",
            signal: AbortSignal.timeout(15000),
          });
          const { titulo, texto: corpo } = textoDaPagina(await r.text());
          return texto({ status: r.status, url_final: r.url, titulo, caracteres: corpo.length, comeco: corpo.slice(0, 2500) });
        } catch (e) {
          return erro(`Não deu para ler: ${e instanceof Error ? e.name : "falha"}`);
        }
      },
    );

    server.registerTool(
      "adicionar_servico",
      {
        title: "Vigiar um serviço",
        description: "Cria (ou, com id, edita) um radar de serviço: o monitor confere a página toda segunda e avisa " +
          "o que mudou em preço, cota ou limite. Ex.: vigiar o Gemini pela página oficial de preços.",
        inputSchema: z.object({
          id: z.number().int().optional().describe("Só para editar um radar existente."),
          nome: z.string().min(1).describe("Nome curto, vira slug: gemini-precos."),
          url: z.string().url().describe("Página oficial de preços, limites ou cotas."),
          o_que_me_afeta: z.string().optional().describe("O que importa para a pessoa nesse serviço."),
          projetos: z.array(z.string()).default([]).describe("Projetos que usam o serviço."),
          critico: z.boolean().default(false).describe("Piora num serviço crítico vira alerta."),
        }),
      },
      async (a) => {
        const eu = await dono();
        const r = await gravarRadar(eu.id, {
          id: a.id ? String(a.id) : null, tipo: "servico", nome: a.nome, url: a.url, oQueMeAfeta: a.o_que_me_afeta,
          projetos: a.projetos, critico: a.critico,
        });
        return r.ok ? texto(`Radar de serviço "${r.nome}" salvo (id ${r.id}). Entra na próxima checagem de segunda.`) : erro(r.erro);
      },
    );

    server.registerTool(
      "adicionar_interesse",
      {
        title: "Acompanhar um tema",
        description: "Cria (ou, com id, edita) um radar de interesse: o monitor junta notícias do tema a cada 2 horas. " +
          "O efeito no bolso da pessoa fica nos cards (salvar_card), não aqui.",
        inputSchema: z.object({
          id: z.number().int().optional(),
          nome: z.string().min(1),
          palavras_chave: z.array(z.string()).min(1).describe("Termos de busca, em português e inglês."),
          ativos: z.array(z.string()).default([]).describe("Tickers relacionados, ex.: PETR4, BZ=F."),
        }),
      },
      async (a) => {
        const eu = await dono();
        const r = await gravarRadar(eu.id, {
          id: a.id ? String(a.id) : null, tipo: "interesse", nome: a.nome, palavrasChave: a.palavras_chave, ativos: a.ativos,
        });
        return r.ok ? texto(`Tema "${r.nome}" salvo (id ${r.id}).`) : erro(r.erro);
      },
    );

    server.registerTool(
      "pausar_radar",
      {
        title: "Pausar ou religar radar",
        description: "Liga ou desliga um radar sem apagar o histórico.",
        inputSchema: z.object({ id: z.number().int(), ativo: z.boolean() }),
      },
      async ({ id, ativo }) => {
        const eu = await dono();
        const linhas = await sql`update radares set ativo = ${ativo}, atualizado_em = now()
                                 where id = ${id} and usuario_id = ${eu.id} returning nome`;
        return linhas.length ? texto(`Radar "${linhas[0].nome}" ${ativo ? "religado" : "pausado"}.`) : erro(`Radar ${id} não existe.`);
      },
    );

    server.registerTool(
      "listar_cards",
      {
        title: "Listar cards",
        description: "Os cards de Meus negócios: negócios, investimentos (setores) e negócios de interesse, com o que " +
          "a IA usa para ligar cada fenômeno a eles (descrição e do que depende).",
        inputSchema: z.object({}),
      },
      async () => {
        const eu = await dono();
        return texto(await sql`
          select a.id, a.tipo, a.nome, a.mercado, a.descricao, a.dependencias, a.radar_id, r.nome as radar
          from acompanhamentos a left join radares r on r.id = a.radar_id
          where a.usuario_id = ${eu.id} and a.ativo order by a.tipo, a.nome`);
      },
    );

    server.registerTool(
      "salvar_card",
      {
        title: "Criar ou editar card",
        description: "Cria (ou, com id, edita) um card de Meus negócios. Investimento em ações vai por setor, não por " +
          "empresa (ex.: \"Bancos (ações BR)\"). Deixe dependencias vazio para a IA escrever na próxima rodada.",
        inputSchema: z.object({
          id: z.number().int().optional(),
          tipo: z.enum(["negocio", "investimento", "interesse"]),
          nome: z.string().min(1),
          descricao: z.string().min(1).describe("Como funciona ou o que a pessoa tem."),
          mercado: z.enum(["BR", "US", "global"]),
          dependencias: z.string().optional(),
          radar_id: z.number().int().optional(),
        }),
      },
      async (a) => {
        const eu = await dono();
        const r = await gravarCard(eu.id, {
          id: a.id ? String(a.id) : null, tipo: a.tipo, nome: a.nome, descricao: a.descricao, mercado: a.mercado,
          dependencias: a.dependencias, radarId: a.radar_id ? String(a.radar_id) : null,
        });
        return r.ok ? texto(`Card "${r.nome}" salvo (id ${r.id}).`) : erro(r.erro);
      },
    );

    server.registerTool(
      "remover_card",
      {
        title: "Remover card",
        description: "Apaga um card de Meus negócios. Confirme com a pessoa antes.",
        inputSchema: z.object({ id: z.number().int() }),
      },
      async ({ id }) => {
        const eu = await dono();
        const linhas = await sql`delete from acompanhamentos where id = ${id} and usuario_id = ${eu.id} returning nome`;
        return linhas.length ? texto(`Card "${linhas[0].nome}" removido.`) : erro(`Card ${id} não existe.`);
      },
    );

    server.registerTool(
      "ajustar_destinos",
      {
        title: "Para onde vão os e-mails",
        description: "Troca a lista de e-mails que recebem avisos e a newsletter. Lista vazia volta para o e-mail do dono.",
        inputSchema: z.object({ emails: z.array(z.string().email()).max(10) }),
      },
      async ({ emails }) => {
        const eu = await dono();
        const lista = [...new Set(emails.map((e) => e.toLowerCase()))];
        await sql`update usuarios set emails_destino = ${lista} where id = ${eu.id}`;
        return texto(lista.length ? `E-mails: ${lista.join(", ")}.` : `Sem lista: vai para ${eu.email}.`);
      },
    );
    server.registerTool(
      "criar_alerta_preco",
      {
        title: "Alerta de preço",
        description: "Avisa por e-mail quando um ativo (ação da B3 ou dos EUA, fundo, cripto) cruza uma regra fixa: " +
          "abaixo de / acima de um preço, queda ou alta de X% no dia, ou movimento fora do normal. Sem IA: o " +
          "mercado é lido 2x por dia útil (12h30 e 16h30 de Brasília). Responda à pessoa com o texto que volta.",
        inputSchema: z.object({
          ticker: z.string().min(1).describe("PETR4, ITUB4, AAPL, BTC... (B3 e cripto são completados sozinhos)"),
          regra: z.enum(REGRAS),
          valor: z.number().positive().optional().describe("Preço (abaixo/acima) ou % (queda_dia/alta_dia). Vazio em anormal."),
        }),
      },
      async ({ ticker, regra, valor }) => {
        const eu = await dono();
        if (regra !== "anormal" && valor === undefined) return erro(`A regra "${regra}" precisa de um valor.`);
        const t = normalizar(ticker);
        const preco = await precoAgora(t);
        if (preco === null) return erro(`Não achei ${t} no Yahoo Finance. Confira o código do ativo.`);
        const [a] = await sql`insert into alertas_preco (usuario_id, ticker, regra, valor)
                              values (${eu.id}, ${t}, ${regra}, ${regra === "anormal" ? null : valor}) returning id`;
        const agora = preco === undefined ? " (não consegui ver o preço agora; a próxima leitura confere o ativo)"
          : ` Agora: ${preco.toFixed(2).replace(".", ",")}.`;
        return texto(`${promessa(t, regra, valor ?? null)}${agora} Alerta ${a.id}.`);
      },
    );

    server.registerTool(
      "salvar_posicao",
      {
        title: "Guardar uma posição da carteira",
        description: "Guarda um ativo que a pessoa tem (quantidade e preço médio são opcionais). A posição entra na " +
          "leitura do mercado; para receber aviso de preço, crie também um alerta.",
        inputSchema: z.object({
          ticker: z.string().min(1),
          nome: z.string().optional(),
          quantidade: z.number().positive().optional(),
          preco_medio: z.number().positive().optional(),
        }),
      },
      async ({ ticker, nome, quantidade, preco_medio }) => {
        const eu = await dono();
        const t = normalizar(ticker);
        if ((await precoAgora(t)) === null) return erro(`Não achei ${t} no Yahoo Finance. Confira o código do ativo.`);
        await sql`insert into posicoes (usuario_id, ticker, nome, quantidade, preco_medio)
                  values (${eu.id}, ${t}, ${nome ?? null}, ${quantidade ?? null}, ${preco_medio ?? null})
                  on conflict (usuario_id, ticker) do update set nome = coalesce(excluded.nome, posicoes.nome),
                    quantidade = coalesce(excluded.quantidade, posicoes.quantidade),
                    preco_medio = coalesce(excluded.preco_medio, posicoes.preco_medio)`;
        return texto(`${curto(t)} guardado na carteira. Entra na leitura do mercado (12h30 e 16h30 dos dias úteis). ` +
          "Quer um aviso? Peça um alerta de preço (por exemplo, queda de 5% no dia ou movimento fora do normal).");
      },
    );

    server.registerTool(
      "listar_carteira",
      {
        title: "Carteira e alertas de preço",
        description: "As posições guardadas e os alertas de preço (ativos, se já avisaram e quando), com a última leitura de cada ativo.",
        inputSchema: z.object({}),
      },
      async () => {
        const eu = await dono();
        const ultima = (t: string) => sql`select dia, preco::float as preco, var1::float as var1 from mercado
                                          where ticker = ${t} order by dia desc limit 1`;
        const [posicoes, alertas] = await Promise.all([
          sql`select id, ticker, nome, quantidade::float as quantidade, preco_medio::float as preco_medio
              from posicoes where usuario_id = ${eu.id} order by ticker`,
          sql`select id, ticker, regra, valor::float as valor, ativo, armado, disparado_em
              from alertas_preco where usuario_id = ${eu.id} order by ativo desc, ticker`,
        ]);
        const tickers = [...new Set([...posicoes, ...alertas].map((x) => String(x.ticker)))];
        const leituras = Object.fromEntries(await Promise.all(tickers.map(async (t) => [t, (await ultima(t))[0] ?? null])));
        return texto({ posicoes, alertas, ultima_leitura: leituras });
      },
    );

    server.registerTool(
      "remover_alerta_preco",
      {
        title: "Remover alerta de preço",
        description: "Apaga um alerta de preço (use o id de listar_carteira).",
        inputSchema: z.object({ id: z.number().int() }),
      },
      async ({ id }) => {
        const eu = await dono();
        const linhas = await sql`delete from alertas_preco where id = ${id} and usuario_id = ${eu.id} returning ticker`;
        return linhas.length ? texto(`Alerta ${id} (${curto(String(linhas[0].ticker))}) removido.`) : erro(`Alerta ${id} não existe.`);
      },
    );

    server.registerTool(
      "remover_posicao",
      {
        title: "Tirar uma posição da carteira",
        description: "Tira um ativo da carteira (use o id de listar_carteira). Os alertas dele continuam até serem removidos.",
        inputSchema: z.object({ id: z.number().int() }),
      },
      async ({ id }) => {
        const eu = await dono();
        const linhas = await sql`delete from posicoes where id = ${id} and usuario_id = ${eu.id} returning ticker`;
        return linhas.length ? texto(`${curto(String(linhas[0].ticker))} saiu da carteira.`) : erro(`Posição ${id} não existe.`);
      },
    );

    server.registerTool(
      "reagir",
      {
        title: "Guardar a reação a um aviso",
        description: "Guarda, do jeito que a pessoa disse, o que ela achou de um aviso (\"não me mande isso\", \"esse foi " +
          "útil\"). Não muda regra nenhuma: as reações são lidas depois para ajustar o monitor.",
        inputSchema: z.object({ texto: z.string().min(1).max(1000), fenomeno_id: z.number().int().optional() }),
      },
      async ({ texto: dito, fenomeno_id }) => {
        const eu = await dono();
        await sql`insert into reacoes (usuario_id, fenomeno_id, texto) values (${eu.id}, ${fenomeno_id ?? null}, ${dito})`;
        return texto("Anotado, do jeito que você disse.");
      },
    );

    server.registerTool(
      "catalogo_ia",
      {
        title: "Catálogo de provedores de IA",
        description: "Quem ainda dá IA grátis: provedores aprovados pelo dono (com limites, modelos vistos e páginas de " +
          "política) e os candidatos que esperam o OK. Use antes de escolher um provedor de IA num projeto.",
        inputSchema: z.object({}),
      },
      async () => {
        await dono();
        return texto(await catalogoPublico());
      },
    );
  },
  { serverInfo: { name: "caetus-monitor", version: "1.0.0" } },
);

const resumo = (s: string) => createHash("sha256").update(s).digest();

async function protegido(req: Request): Promise<Response> {
  const chave = process.env.MCP_CHAVE;
  const enviado = req.headers.get("authorization")?.replace(/^Bearer\s+/i, "") ?? "";
  if (!chave || !timingSafeEqual(resumo(enviado), resumo(chave))) {
    return new Response(JSON.stringify({ erro: "chave do MCP ausente ou errada" }), {
      status: 401,
      headers: { "Content-Type": "application/json", "WWW-Authenticate": "Bearer" },
    });
  }
  return handler(req);
}

export { protegido as GET, protegido as POST, protegido as DELETE };
