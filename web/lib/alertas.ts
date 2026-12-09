// Alerta de preço por regra fixa (conselho de 09/12). Quem confere é o mercado.py, na leitura de
// 2x por dia útil, sem IA; aqui só o que o MCP precisa para gravar e responder. O texto da promessa
// é o mesmo de free-tier-watch/mercado.py (promessa): mude os dois juntos.

export const REGRAS = ["abaixo", "acima", "queda_dia", "alta_dia", "anormal"] as const;
export type Regra = (typeof REGRAS)[number];

const CRIPTOS = new Set(["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "BNB", "LTC", "DOT", "AVAX", "LINK"]);

/** Como o Yahoo lê: PETR4 -> PETR4.SA, BTC -> BTC-USD; o resto fica como veio (AAPL, ^BVSP). */
export function normalizar(ticker: string): string {
  const t = ticker.trim().toUpperCase();
  if (/^[A-Z]{4}\d{1,2}$/.test(t)) return `${t}.SA`;
  if (CRIPTOS.has(t)) return `${t}-USD`;
  return t;
}

export const curto = (ticker: string) => ticker.replace(/\.SA$/, "").replace(/-USD$/, "");

const num = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2).replace(".", ","));

export function regraTexto(regra: Regra, valor: number | null): string {
  const v = num(Math.abs(valor ?? 0));
  return {
    abaixo: `ficar abaixo de ${v}`,
    acima: `passar de ${v}`,
    queda_dia: `cair ${v}% ou mais no dia`,
    alta_dia: `subir ${v}% ou mais no dia`,
    anormal: "fizer um movimento fora do normal (3 pregões, bem além da oscilação de 30 dias)",
  }[regra];
}

export function promessa(ticker: string, regra: Regra, valor: number | null): string {
  return (
    `Vou te escrever quando ${curto(ticker)} ${regraTexto(regra, valor)}. Leio o preço às 12h30 e 16h30 ` +
    "(Brasília) nos dias úteis e, cripto, também às 12h30 no fim de semana: não é tempo real, um toque " +
    "rápido no meio do pregão pode passar sem aviso. Aviso uma vez e só de novo depois que a condição " +
    "deixar de valer."
  );
}

/** Preço atual no Yahoo, para conferir o ticker. null = não existe; undefined = não deu para ver agora. */
export async function precoAgora(ticker: string): Promise<number | null | undefined> {
  try {
    const r = await fetch(
      `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(ticker)}?range=5d&interval=1d`,
      { headers: { "User-Agent": "Mozilla/5.0" }, signal: AbortSignal.timeout(6000) },
    );
    if (r.status === 404) return null;
    if (!r.ok) return undefined;
    const dado = await r.json();
    const preco = dado?.chart?.result?.[0]?.meta?.regularMarketPrice;
    return typeof preco === "number" ? preco : dado?.chart?.result ? undefined : null;
  } catch {
    return undefined;
  }
}
