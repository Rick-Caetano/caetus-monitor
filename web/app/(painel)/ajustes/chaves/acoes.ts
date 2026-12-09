"use server";

import { refresh } from "next/cache";
import { sql } from "@/lib/db";
import { PROVEDORES, provedorDe, type Provedor } from "@/lib/chaves";

// Teste leve de cada provedor: só responde 200 com chave válida. NVIDIA lista modelos sem
// chave, então ali (e no Kilo) o teste é um pedido de 1 token. Healthchecks não é testado: um GET no
// endereço de ping conta como ping e bagunçaria o histórico da checagem semanal.
async function testar(provedor: Provedor, chave: string, contaId: string | null): Promise<string | null> {
  const bearer = { Authorization: `Bearer ${chave}` };
  const pedidos: Record<Provedor, [string, RequestInit] | null> = {
    groq: ["https://api.groq.com/openai/v1/models", { headers: bearer }],
    cerebras: ["https://api.cerebras.ai/v1/models", { headers: bearer }],
    mistral: ["https://api.mistral.ai/v1/models", { headers: bearer }],
    xai: ["https://api.x.ai/v1/models", { headers: bearer }],
    openrouter: ["https://openrouter.ai/api/v1/key", { headers: bearer }],
    gemini: ["https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", { headers: { "x-goog-api-key": chave } }],
    apify: ["https://api.apify.com/v2/users/me", { headers: bearer }],
    nvidia: ["https://integrate.api.nvidia.com/v1/chat/completions", {
      method: "POST",
      headers: { ...bearer, "Content-Type": "application/json" },
      body: JSON.stringify({ model: "openai/gpt-oss-20b", max_tokens: 1, messages: [{ role: "user", content: "oi" }] }),
    }],
    kilo: ["https://api.kilo.ai/api/gateway/chat/completions", {
      method: "POST",
      headers: { ...bearer, "Content-Type": "application/json" },
      body: JSON.stringify({ model: "kilo-auto/free", max_tokens: 1, messages: [{ role: "user", content: "oi" }] }),
    }],
    cronjob: ["https://api.cron-job.org/jobs", { headers: bearer }],
    // Chave do Resend só de envio responde 401 "restricted" aqui, e isso prova que ela existe.
    resend: ["https://api.resend.com/domains", { headers: bearer }],
    cloudflare: ["https://api.cloudflare.com/client/v4/user/tokens/verify", { headers: bearer }],
    vercel: ["https://api.vercel.com/v2/user", { headers: bearer }],
    huggingface: ["https://huggingface.co/api/whoami-v2", { headers: bearer }],
    github: ["https://api.github.com/user", { headers: { ...bearer, "User-Agent": "caetus-monitor" } }],
    healthchecks: null,
  };
  const pedido = pedidos[provedor];
  if (!pedido) return null;
  try {
    const r = await fetch(pedido[0], { ...pedido[1], signal: AbortSignal.timeout(15000), cache: "no-store" });
    if (r.ok) return null;
    // Token criado na conta (não no usuário) só se confere pelo endereço da conta.
    if (provedor === "cloudflare" && contaId) {
      const conta = await fetch(`https://api.cloudflare.com/client/v4/accounts/${encodeURIComponent(contaId)}/tokens/verify`,
        { headers: bearer, signal: AbortSignal.timeout(15000), cache: "no-store" });
      if (conta.ok) return null;
    }
    if (provedor === "resend" && r.status === 401 && (await r.text()).includes("restricted")) return null;
    // Token de organização do GitHub pode não ler /user, mas ainda autentica.
    if (provedor === "github" && r.status === 403) return null;
    // O Kilo devolve 429 em rajada só depois de aceitar a chave.
    if (provedor === "kilo" && r.status === 429) return null;
    return `HTTP ${r.status}`;
  } catch (e) {
    return e instanceof Error ? e.name : "falhou";
  }
}

async function gravarTeste(id: string, erro: string | null) {
  await sql`
    update chaves set
      ultimo_ok_em = case when ${erro}::text is null then now() else ultimo_ok_em end,
      ultimo_erro_em = case when ${erro}::text is null then ultimo_erro_em else now() end,
      ultimo_erro = case when ${erro}::text is null then null else ${erro} end,
      falhas = case when ${erro}::text is null then 0 else falhas + 1 end
    where id = ${id}`;
}

export type Resposta = { tipo: "erro" | "ok"; texto: string } | null;

const erro = (texto: string): Resposta => ({ tipo: "erro", texto });
const etiqueta = (v: FormDataEntryValue | null) => String(v ?? "").trim().slice(0, 60) || null;

export async function adicionarChaves(_: Resposta, form: FormData): Promise<Resposta> {
  const senha = process.env.COFRE_CHAVE;
  if (!senha) return erro("O cofre está sem a senha-mestra (COFRE_CHAVE) neste servidor.");
  const escolhido = String(form.get("provedor") ?? "");
  const conta = etiqueta(form.get("rotulo"));
  const contaId = etiqueta(form.get("conta_id"));
  const linhas = String(form.get("chaves") ?? "").split(/[\s,]+/).map((s) => s.trim()).filter(Boolean);
  if (!linhas.length) return erro("Cole pelo menos uma chave.");

  const novas: { provedor: Provedor; valor: string }[] = [];
  for (const valor of linhas) {
    const provedor = provedorDe(valor) ?? (PROVEDORES.some((p) => p.valor === escolhido) ? (escolhido as Provedor) : null);
    if (!provedor) return erro(`Não sei de qual serviço é a chave que termina em …${valor.slice(-4)}. Escolha o serviço acima.`);
    if (valor.length < 16) return erro(`A chave que termina em …${valor.slice(-4)} é curta demais.`);
    if (provedor === "cloudflare" && !contaId) return erro("Para a Cloudflare, informe também o ID da conta.");
    novas.push({ provedor, valor });
  }

  let repetidas = 0;
  const falhas: string[] = [];
  for (const n of novas) {
    const cid = n.provedor === "cloudflare" ? contaId : null;
    const linha = (await sql`
      insert into chaves (provedor, segredo, final, impressao, rotulo, conta_id)
      values (${n.provedor}, pgp_sym_encrypt(${n.valor}, ${senha}), right(${n.valor}, 4), digest(${n.valor}, 'sha256'),
        ${conta}, ${cid})
      on conflict (impressao) do nothing returning id`) as { id: string }[];
    if (!linha.length) {
      repetidas++;
      continue;
    }
    const problema = await testar(n.provedor, n.valor, cid);
    await gravarTeste(linha[0].id, problema);
    if (problema) falhas.push(`…${n.valor.slice(-4)} (${problema})`);
  }
  refresh();
  const guardadas = novas.length - repetidas;
  const partes = [`${guardadas} chave${guardadas === 1 ? "" : "s"} guardada${guardadas === 1 ? "" : "s"}`];
  if (repetidas) partes.push(`${repetidas} já estava${repetidas > 1 ? "m" : ""} no cofre`);
  if (falhas.length) partes.push(`não responderam ao teste: ${falhas.join(", ")}`);
  return { tipo: falhas.length ? "erro" : "ok", texto: partes.join("; ") + "." };
}

export async function trocarConta(form: FormData) {
  await sql`update chaves set rotulo = ${etiqueta(form.get("rotulo"))} where id = ${String(form.get("id"))}`;
  refresh();
}

export async function criarConta(_: Resposta, form: FormData): Promise<Resposta> {
  const nome = etiqueta(form.get("nome"));
  if (!nome) return erro("Escreva o nome da conta, por exemplo o e-mail onde as chaves foram criadas.");
  const nova = (await sql`insert into contas (nome) values (${nome}) on conflict do nothing returning nome`) as unknown[];
  refresh();
  return nova.length ? { tipo: "ok", texto: `Conta ${nome} criada.` } : erro(`A conta ${nome} já existe.`);
}

// Só some a conta que não tem chave; com chave, a lista de cada chave ficaria sem a opção dela.
export async function removerConta(form: FormData) {
  const nome = String(form.get("nome"));
  await sql`delete from contas where nome = ${nome} and not exists (select 1 from chaves where rotulo = ${nome})`;
  refresh();
}

export async function testarChave(form: FormData) {
  const senha = process.env.COFRE_CHAVE;
  const id = String(form.get("id"));
  if (!senha) return;
  const linha = (await sql`
    select provedor, conta_id, decifrar(segredo, ${senha}) as valor from chaves where id = ${id}`) as
    { provedor: Provedor; conta_id: string | null; valor: string | null }[];
  if (linha.length) {
    const { provedor, conta_id, valor } = linha[0];
    await gravarTeste(id, valor === null ? "Cifrada com outra senha: guarde a chave de novo" : await testar(provedor, valor, conta_id));
  }
  refresh();
}

export async function alternarChave(form: FormData) {
  await sql`update chaves set ativo = not ativo where id = ${String(form.get("id"))}`;
  refresh();
}

export async function removerChave(form: FormData) {
  await sql`delete from chaves where id = ${String(form.get("id"))}`;
  refresh();
}
