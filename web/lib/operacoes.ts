import "server-only";
import { sql } from "@/lib/db";
import type { Mercado, TipoCard } from "@/lib/negocios";

// Gravações usadas pela tela (server actions) e pelo MCP (/api/mcp): as regras ficam num lugar só.

export type TipoRadar = "servico" | "interesse" | "evento";
export type FonteExtra = { tipo: "pagina" | "rss" | "api"; endereco: string };
export type Resultado = { ok: true; id: string; nome: string } | { ok: false; erro: string };

// Serviço vira nome de arquivo no Actions (estado/<nome>.json): só letras, números e hífen.
export function slug(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60);
}

export type DadosRadar = {
  id?: string | null;
  tipo: TipoRadar;
  nome: string;
  url?: string;
  oQueMeAfeta?: string | null;
  projetos?: string[];
  critico?: boolean;
  palavrasChave?: string[];
  ativos?: string[];
  fontesExtra?: FonteExtra[];
};

export async function gravarRadar(usuarioId: string, d: DadosRadar): Promise<Resultado> {
  const id = d.id || null;
  const projetos = d.projetos ?? [];
  const critico = !!d.critico;
  const palavras = d.palavrasChave ?? [];
  const ativos = (d.ativos ?? []).map((a) => a.toUpperCase());
  const fontesExtra = d.fontesExtra ?? [];
  // "O que me afeta" só existe em serviço; nos temas, isso mora nos cards de Meus negócios.
  const afeta = d.tipo === "servico" ? d.oQueMeAfeta?.trim() || null : null;
  let nome = d.nome.trim();
  let config: Record<string, unknown> = {};

  if (!["servico", "interesse", "evento"].includes(d.tipo)) return { ok: false, erro: "Tipo de radar desconhecido." };
  if (!nome) return { ok: false, erro: "Dê um nome ao radar." };

  if (d.tipo === "servico") {
    const url = (d.url ?? "").trim();
    if (!/^https?:\/\/\S+\.\S+/.test(url)) {
      return { ok: false, erro: "Informe o endereço completo da página, começando com https://." };
    }
    nome = slug(nome);
    if (!nome) return { ok: false, erro: "Use letras ou números no nome." };
    // Mantém o que já existe na config (ex.: `inicio`, auth de serviços importados do yaml).
    const anterior = id
      ? ((await sql`select config from radares where id = ${id} and usuario_id = ${usuarioId}`)[0]?.config ?? {})
      : {};
    config = { ...anterior, nome, tipo: anterior.tipo ?? "pagina", url, critico, projetos };
  } else if (!palavras.length) {
    return { ok: false, erro: "Escreva pelo menos uma palavra-chave para o monitor procurar." };
  }

  let radarId = id;
  try {
    if (id) {
      const linhas = await sql`
        update radares set nome = ${nome},
          o_que_me_afeta = case when ${d.tipo} = 'servico' then ${afeta} else o_que_me_afeta end, palavras_chave = ${palavras},
          ativos = ${ativos}, critico = ${critico}, config = ${JSON.stringify(config)}::jsonb, atualizado_em = now()
        where id = ${id} and usuario_id = ${usuarioId} returning id`;
      if (!linhas.length) return { ok: false, erro: `Radar ${id} não existe.` };
    } else {
      const [novo] = await sql`
        insert into radares (usuario_id, tipo, nome, o_que_me_afeta, palavras_chave, ativos, critico, config)
        values (${usuarioId}, ${d.tipo}, ${nome}, ${afeta}, ${palavras}, ${ativos}, ${critico}, ${JSON.stringify(config)}::jsonb)
        returning id`;
      radarId = novo.id;
    }
  } catch (e) {
    if (String(e).includes("radares_usuario_id_tipo_nome_key")) return { ok: false, erro: `Já existe um radar chamado "${nome}".` };
    throw e;
  }

  await sql.transaction([
    sql`insert into projetos (usuario_id, nome) select ${usuarioId}, unnest(${projetos}::text[])
        on conflict (usuario_id, nome) do nothing`,
    sql`delete from radar_projetos where radar_id = ${radarId}`,
    sql`insert into radar_projetos (radar_id, projeto_id)
        select ${radarId}, id from projetos where usuario_id = ${usuarioId} and nome = any(${projetos}::text[])`,
    ...fontesExtra.map((fonte) => sql`
      insert into fontes (radar_id, tipo, endereco)
      values (${radarId}, ${fonte.tipo}, ${fonte.endereco})
      on conflict (radar_id, tipo, endereco) do nothing`),
  ]);
  return { ok: true, id: String(radarId), nome };
}

export type DadosCard = {
  id?: string | null;
  tipo: TipoCard;
  nome: string;
  descricao: string;
  mercado: Mercado;
  dependencias?: string | null;
  radarId?: string | null;
};

// Cards "Meus negócios" (docs/PLANO-F3B-FENOMENOS.md §5). A IA da rodada de fenômenos lê a
// descrição e "do que depende" para dizer o efeito de cada fenômeno no card.
export async function gravarCard(usuarioId: string, d: DadosCard): Promise<Resultado> {
  const nome = d.nome.trim();
  const descricao = d.descricao.trim() || null;
  const dependencias = d.dependencias?.trim() || null;
  const radarId = d.radarId && /^\d+$/.test(d.radarId) ? d.radarId : null;

  if (!["negocio", "investimento", "interesse"].includes(d.tipo)) return { ok: false, erro: "Escolha o tipo do card." };
  if (!["BR", "US", "global"].includes(d.mercado)) return { ok: false, erro: "Escolha o mercado." };
  if (!nome) return { ok: false, erro: "Dê um nome ao card." };
  if (!descricao) return { ok: false, erro: "Conte em poucas linhas como funciona ou o que você tem." };

  try {
    if (d.id) {
      const linhas = await sql`
        update acompanhamentos set tipo = ${d.tipo}, nome = ${nome}, descricao = ${descricao}, mercado = ${d.mercado},
          dependencias = ${dependencias}, atualizado_em = now(),
          radar_id = (select id from radares where id = ${radarId} and usuario_id = ${usuarioId})
        where id = ${d.id} and usuario_id = ${usuarioId} returning id`;
      if (!linhas.length) return { ok: false, erro: `Card ${d.id} não existe.` };
      return { ok: true, id: d.id, nome };
    }
    const [novo] = await sql`
      insert into acompanhamentos (usuario_id, tipo, nome, descricao, mercado, dependencias, radar_id)
      values (${usuarioId}, ${d.tipo}, ${nome}, ${descricao}, ${d.mercado}, ${dependencias},
        (select id from radares where id = ${radarId} and usuario_id = ${usuarioId}))
      returning id`;
    return { ok: true, id: String(novo.id), nome };
  } catch (e) {
    if (String(e).includes("acompanhamentos_usuario_id_nome_key")) return { ok: false, erro: `Já existe um card chamado "${nome}".` };
    throw e;
  }
}
