// Cookie de sessão assinado com HMAC (Web Crypto: roda no proxy e no servidor).
// Senha única (PAINEL_SENHA) até a F6; o segredo de assinatura é PAINEL_SEGREDO.

export const COOKIE = "monitor_sessao";
const VALIDADE_S = 60 * 60 * 24 * 30;

async function assinar(texto: string): Promise<string> {
  const chave = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(process.env.PAINEL_SEGREDO!),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const assinatura = await crypto.subtle.sign("HMAC", chave, new TextEncoder().encode(texto));
  return Array.from(new Uint8Array(assinatura), (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function criarSessao(): Promise<{ valor: string; maxAge: number }> {
  const expira = Math.floor(Date.now() / 1000) + VALIDADE_S;
  return { valor: `${expira}.${await assinar(String(expira))}`, maxAge: VALIDADE_S };
}

export async function sessaoValida(valor: string | undefined): Promise<boolean> {
  if (!valor || !process.env.PAINEL_SEGREDO) return false;
  const [expira, assinatura] = valor.split(".");
  if (!expira || !assinatura || Number(expira) < Date.now() / 1000) return false;
  return (await assinar(expira)) === assinatura;
}
