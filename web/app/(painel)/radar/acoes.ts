"use server";

import { redirect } from "next/navigation";
import { dono, lista, sql } from "@/lib/db";
import { enderecoPublico } from "@/lib/rede";
import { perguntarComBusca } from "@/lib/ia";
import { lerSugestao, montarPrompt, type FonteSugerida, type SugestaoRadar } from "@/lib/sugestao";
import { gravarRadar, type FonteExtra, type TipoRadar } from "@/lib/operacoes";

export type { TipoRadar } from "@/lib/operacoes";

const erroBusca = "Nenhuma IA respondeu agora. Tente de novo em um minuto.";

export type ResultadoSugestaoRadar =
  | { ok: true; sugestao: SugestaoRadar; provedor: "Groq" | "Gemini" }
  | { ok: false; erro: string };

async function urlResponde(url: string): Promise<boolean> {
  if (!url.startsWith("https://") || !enderecoPublico(url)) return false;
  try {
    const resposta = await fetch(url, {
      method: "GET",
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    try {
      await resposta.body?.cancel();
    } catch {
      // O status já basta; não precisamos baixar o conteúdo da página.
    }
    return resposta.status >= 200 && resposta.status < 400;
  } catch {
    return false;
  }
}

async function filtrarFontes(fontes: FonteSugerida[]): Promise<FonteSugerida[]> {
  const resultados = await Promise.all(fontes.map(async (fonte) =>
    await urlResponde(fonte.endereco) ? fonte : null));
  return resultados.filter((fonte): fonte is FonteSugerida => fonte !== null);
}

export async function sugerirRadar(tipo: TipoRadar, nome: string, descricao: string): Promise<ResultadoSugestaoRadar> {
  await dono();
  if (!["servico", "interesse", "evento"].includes(tipo) || typeof nome !== "string" || !nome.trim() || typeof descricao !== "string") {
    return { ok: false, erro: "Digite um nome válido para o radar." };
  }

  try {
    let provedor: "Groq" | "Gemini" | null = null;
    const texto = await perguntarComBusca(montarPrompt(tipo, nome, descricao), (origem) => { provedor = origem; });
    if (!texto || !provedor) return { ok: false, erro: erroBusca };

    const lida = lerSugestao(texto);
    if (!lida) return { ok: false, erro: erroBusca };

    if (tipo === "servico") {
      const [url, fontesExtra] = await Promise.all([
        lida.url && await urlResponde(lida.url) ? lida.url : Promise.resolve(undefined),
        filtrarFontes(lida.fontes_extra ?? []),
      ]);
      const sugestao = {
        ...(lida.nome ? { nome: lida.nome } : {}),
        ...(url ? { url } : {}),
        ...(lida.o_que_me_afeta ? { o_que_me_afeta: lida.o_que_me_afeta } : {}),
        ...(fontesExtra.length ? { fontes_extra: fontesExtra } : {}),
      };
      if (!sugestao.url && !sugestao.o_que_me_afeta && !sugestao.fontes_extra?.length) {
        return { ok: false, erro: erroBusca };
      }
      return { ok: true, sugestao, provedor };
    }

    const sugestao = {
      ...(lida.palavras_chave ? { palavras_chave: lida.palavras_chave } : {}),
      ...(lida.ativos ? { ativos: lida.ativos } : {}),
    };
    if (!sugestao.palavras_chave && !sugestao.ativos) return { ok: false, erro: erroBusca };
    return { ok: true, sugestao, provedor };
  } catch {
    return { ok: false, erro: erroBusca };
  }
}

export async function salvarRadar(_: string | null, form: FormData): Promise<string | null> {
  const eu = await dono();
  const tipo = String(form.get("tipo")) as TipoRadar;
  let fontesExtra: FonteExtra[] = [];
  try {
    const dado: unknown = JSON.parse(String(form.get("fontes_extra") ?? "[]"));
    if (Array.isArray(dado)) {
      fontesExtra = dado.flatMap((item): FonteExtra[] => {
        if (!item || typeof item !== "object" || Array.isArray(item)) return [];
        const fonte = item as Record<string, unknown>;
        const tipoFonte = fonte.tipo;
        const endereco = typeof fonte.endereco === "string" ? fonte.endereco.trim() : "";
        if ((tipoFonte !== "pagina" && tipoFonte !== "rss" && tipoFonte !== "api") ||
            !endereco.startsWith("https://") || !enderecoPublico(endereco)) return [];
        return [{ tipo: tipoFonte, endereco }];
      });
    }
  } catch {
    fontesExtra = [];
  }
  const r = await gravarRadar(eu.id, {
    id: String(form.get("id") ?? "") || null,
    tipo,
    nome: String(form.get("nome") ?? ""),
    url: String(form.get("url") ?? ""),
    oQueMeAfeta: String(form.get("o_que_me_afeta") ?? ""),
    projetos: lista(form.get("projetos")),
    critico: form.get("critico") === "on",
    palavrasChave: lista(form.get("palavras_chave")),
    ativos: lista(form.get("ativos")),
    fontesExtra,
  });
  if (!r.ok) return r.erro;
  redirect(`/radar?tipo=${tipo}&salvo=${encodeURIComponent(r.nome)}`);
}

export async function alternarAtivo(form: FormData) {
  const eu = await dono();
  const id = String(form.get("id"));
  const [r] = await sql`
    update radares set ativo = not ativo, atualizado_em = now()
    where id = ${id} and usuario_id = ${eu.id} returning tipo`;
  redirect(`/radar?tipo=${r?.tipo ?? "servico"}`);
}
