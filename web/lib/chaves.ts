// Cofre de chaves (docs/PLANO-F3C-FOCO-COFRE.md §1). Mesmos prefixos do free-tier-watch/cofre.py.

export const PROVEDORES = [
  { valor: "groq", rotulo: "Groq", grupo: "IA" },
  { valor: "cerebras", rotulo: "Cerebras", grupo: "IA" },
  { valor: "nvidia", rotulo: "NVIDIA", grupo: "IA" },
  { valor: "mistral", rotulo: "Mistral", grupo: "IA" },
  { valor: "gemini", rotulo: "Gemini", grupo: "IA" },
  { valor: "openrouter", rotulo: "OpenRouter", grupo: "IA" },
  { valor: "xai", rotulo: "xAI (Grok)", grupo: "IA" },
  { valor: "kilo", rotulo: "Kilo Code", grupo: "IA" },
  { valor: "apify", rotulo: "Apify", grupo: "Fontes" },
  { valor: "resend", rotulo: "Resend (e-mail)", grupo: "Serviços" },
  { valor: "cloudflare", rotulo: "Cloudflare", grupo: "Serviços" },
  { valor: "vercel", rotulo: "Vercel", grupo: "Serviços" },
  { valor: "huggingface", rotulo: "Hugging Face", grupo: "Serviços" },
  { valor: "healthchecks", rotulo: "Healthchecks (endereço de ping)", grupo: "Serviços" },
  { valor: "github", rotulo: "GitHub", grupo: "Serviços" },
  { valor: "cronjob", rotulo: "cron-job.org", grupo: "Serviços" },
] as const;

export type Provedor = (typeof PROVEDORES)[number]["valor"];

const PREFIXOS: [string, Provedor][] = [
  ["gsk_", "groq"], ["csk-", "cerebras"], ["nvapi-", "nvidia"], ["AIza", "gemini"], ["AQ.", "gemini"],
  ["sk-or-", "openrouter"], ["xai-", "xai"], ["apify_api_", "apify"], ["re_", "resend"], ["hf_", "huggingface"],
  ["ghp_", "github"], ["github_pat_", "github"], ["https://hc-ping.com/", "healthchecks"],
];

// Sem estes o monitor para. Separados pela função que cumprem; a IA fica à parte (IA_ORDEM).
export const FUNCOES: { titulo: string; servicos: { provedor: Provedor; papel: string; semChave?: string }[] }[] = [
  { titulo: "Envio dos e-mails", servicos: [{ provedor: "resend", papel: "Manda a newsletter e os avisos" }] },
  { titulo: "Agendamento das rodadas", servicos: [
    { provedor: "cronjob", papel: "Marca a hora de cada rodada",
      semChave: "Já agenda pelo token do GitHub. A chave da API (Settings › API) só mostra a conta aqui." },
    { provedor: "github", papel: "Token que o cron-job.org usa para disparar" },
  ] },
  { titulo: "Vigia", servicos: [{ provedor: "healthchecks", papel: "Avisa quando uma rodada não acontece" }] },
  { titulo: "Fontes", servicos: [{ provedor: "apify", papel: "Lê os perfis do Instagram" }] },
];

// Ordem em que a rodada tenta a IA (resumir.ORDEM_COFRE). Sempre no plano grátis.
export const IA_ORDEM: { provedor: Provedor; nota?: string }[] = [
  { provedor: "groq", nota: "Principal" }, { provedor: "openrouter", nota: "Reserva" },
  { provedor: "cerebras" }, { provedor: "nvidia" }, { provedor: "gemini" },
  { provedor: "mistral", nota: "Limite curto" }, { provedor: "kilo" }, { provedor: "xai" },
];

// Usados só para vigiar as cotas desses serviços (free-tier-watch/servicos.yaml).
export const SO_COTAS: Provedor[] = ["cloudflare", "vercel", "huggingface"];

export function provedorDe(valor: string): Provedor | null {
  return PREFIXOS.find(([p]) => valor.startsWith(p))?.[1] ?? null;
}

export function rotulo(provedor: string): string {
  return PROVEDORES.find((p) => p.valor === provedor)?.rotulo ?? provedor;
}
