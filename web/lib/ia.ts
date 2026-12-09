import "server-only";
import { sql } from "@/lib/db";

type ChaveIA = { provedor: string; valor: string | null };
type ProvedorBusca = "Groq" | "Gemini";
type ResultadoBusca = { texto: string; provedor: ProvedorBusca };

// O compound saiu do Groq (404 em 24/10/2026); a busca agora é a ferramenta browser_search do gpt-oss.
const modelosGroq = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] as const;
const modeloGemini = "gemini-flash-latest";
const timeoutBuscaMs = 45_000;

async function textoGroq(modelo: string, chave: string, prompt: string): Promise<string | null> {
  try {
    const resposta = await fetch("https://api.groq.com/openai/v1/chat/completions", {
      method: "POST",
      headers: {
        authorization: `Bearer ${chave}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({ model: modelo, tools: [{ type: "browser_search" }], messages: [{ role: "user", content: prompt }] }),
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutBuscaMs),
    });
    if (!resposta.ok) return null;
    const dado: unknown = await resposta.json();
    if (!dado || typeof dado !== "object") return null;
    const escolha = (dado as { choices?: Array<{ message?: { content?: unknown } }> }).choices?.[0];
    // A busca deixa marcas de citação (【1†L0-L3】) que quebrariam as URLs do JSON.
    const conteudo = typeof escolha?.message?.content === "string"
      ? escolha.message.content.replace(/【[^】]*】/g, "").trim()
      : "";
    return conteudo || null;
  } catch {
    return null;
  }
}

async function textoGemini(chave: string, prompt: string): Promise<string | null> {
  try {
    const resposta = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/${modeloGemini}:generateContent`,
      {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-goog-api-key": chave,
        },
        body: JSON.stringify({
          contents: [{ role: "user", parts: [{ text: prompt }] }],
          tools: [{ google_search: {} }],
        }),
        cache: "no-store",
        signal: AbortSignal.timeout(timeoutBuscaMs),
      },
    );
    if (!resposta.ok) return null;
    const dado: unknown = await resposta.json();
    if (!dado || typeof dado !== "object") return null;
    const candidatos = (dado as {
      candidates?: Array<{ content?: { parts?: Array<{ text?: unknown }> } }>;
    }).candidates ?? [];
    const texto = candidatos.flatMap((c) => c.content?.parts ?? [])
      .map((parte) => parte.text)
      .filter((parte): parte is string => typeof parte === "string")
      .join("\n")
      .trim();
    return texto || null;
  } catch {
    return null;
  }
}

async function buscar(prompt: string): Promise<ResultadoBusca | null> {
  const cofreChave = process.env.COFRE_CHAVE;
  if (!cofreChave || !prompt.trim()) return null;

  let chaves: ChaveIA[];
  try {
    chaves = await sql`
      select provedor, decifrar(segredo, ${cofreChave}) as valor
      from chaves
      where ativo and provedor = any(${["groq", "gemini"]}::text[])
      order by falhas, ultimo_ok_em desc nulls last` as ChaveIA[];
  } catch {
    return null;
  }

  const groq = chaves.filter((c) => c.provedor === "groq" && typeof c.valor === "string" && c.valor.trim());
  for (const modelo of modelosGroq) {
    for (const chave of groq) {
      const texto = await textoGroq(modelo, chave.valor!, prompt);
      if (texto) return { texto, provedor: "Groq" };
    }
  }

  const gemini = chaves.filter((c) => c.provedor === "gemini" && typeof c.valor === "string" && c.valor.trim());
  for (const chave of gemini) {
    const texto = await textoGemini(chave.valor!, prompt);
    if (texto) return { texto, provedor: "Gemini" };
  }
  return null;
}

export function perguntarComBusca(prompt: string): Promise<string | null>;
export function perguntarComBusca(prompt: string, aoResponder: (provedor: ProvedorBusca) => void): Promise<string | null>;
export async function perguntarComBusca(
  prompt: string,
  aoResponder?: (provedor: ProvedorBusca) => void,
): Promise<string | null> {
  const resultado = await buscar(prompt);
  if (resultado) aoResponder?.(resultado.provedor);
  return resultado?.texto ?? null;
}
