import "server-only";
import { sql } from "@/lib/db";

// Catálogo de provedores de IA (sql/0012_catalogo_ia.sql). Mesma forma do JSON que o
// free-tier-watch/catalogo.py exporta para ~/.ai-agents/catalogo-ia.json.

export type Gratis = "sim" | "limitado" | "credito_inicial" | "nao" | "encerrado" | "nao_confirmado";
export type EstadoProvedor = "candidato" | "aprovado" | "recusado";

export type ProvedorIa = {
  id: string; nome: string; estado: EstadoProvedor; gratis: Gratis; conferido_em: string | null;
  dados: {
    site?: string; base_url?: string; limites?: string; observacao?: string; precisa_cartao?: boolean;
    capacidades?: string[]; modelos_gratis_destaque?: string[]; paginas_politica?: string[]; fonte?: string[];
    endpoint_modelos?: string; api_compativel_openai?: boolean; confiavel?: boolean;
  };
  modelos: { id: string; gratis: boolean | null }[];
};

export const GRATIS_ROTULO: Record<Gratis, string> = {
  sim: "Grátis",
  limitado: "Grátis com limite",
  credito_inicial: "Só crédito inicial",
  nao: "Pago",
  encerrado: "Grátis acabou",
  nao_confirmado: "Não confirmado",
};

export async function provedores(): Promise<ProvedorIa[]> {
  const [provs, mods] = await Promise.all([
    sql`select id, nome, estado, gratis, dados, conferido_em from provedores_ia order by nome`,
    sql`select provedor_id, modelo, gratis from modelos_ia where saiu_em is null order by modelo`,
  ]);
  return (provs as Omit<ProvedorIa, "modelos">[]).map((p) => ({
    ...p,
    modelos: mods.filter((m) => m.provedor_id === p.id).map((m) => ({ id: m.modelo as string, gratis: m.gratis as boolean | null })),
  }));
}

export async function mudancas(dias = 30) {
  return (await sql`
    select m.id, m.provedor_id, p.nome, m.tipo, m.detalhe, m.em from mudancas_ia m join provedores_ia p on p.id = m.provedor_id
    where m.em > now() - make_interval(days => ${dias}) order by m.em desc limit 40`) as
    { id: string; provedor_id: string; nome: string; tipo: string; detalhe: string; em: string }[];
}

// O que os outros projetos leem: aprovados valem para uso; candidatos só para saber.
export async function catalogoPublico() {
  const todos = await provedores();
  const linha = ({ estado: _e, dados, ...p }: ProvedorIa) => ({ ...p, ...dados });
  return {
    gerado_em: new Date().toISOString(),
    fonte: "caetus-monitor (tabela provedores_ia); só os aprovados pelo dono valem para uso",
    provedores: todos.filter((p) => p.estado === "aprovado").map(linha),
    candidatos: todos.filter((p) => p.estado === "candidato").map(linha),
  };
}
