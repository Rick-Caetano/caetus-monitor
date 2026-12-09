import { siCloudflare, siGithub, siGooglegemini, siHuggingface, siMistralai, siNvidia, siOpenrouter, siResend, siVercel,
  type SimpleIcon } from "simple-icons";
import { rotulo } from "@/lib/chaves";

// Logotipo oficial (simple-icons) quando existe; senão a inicial, sem inventar marca.
const ICONES: Record<string, SimpleIcon> = {
  cloudflare: siCloudflare, github: siGithub, gemini: siGooglegemini, huggingface: siHuggingface, mistral: siMistralai,
  nvidia: siNvidia, openrouter: siOpenrouter, resend: siResend, vercel: siVercel,
};
const INICIAIS: Record<string, string> = { cronjob: "cj", xai: "xAI", kilo: "K", healthchecks: "hc" };

export default function Marca({ provedor, tamanho = 40 }: { provedor: string; tamanho?: number }) {
  const icone = ICONES[provedor];
  // Marca preta some no tema escuro: essas seguem a cor do texto.
  const escura = icone && parseInt(icone.hex.slice(0, 2), 16) + parseInt(icone.hex.slice(2, 4), 16) < 80;
  return (
    <span className="marca-servico" style={{ width: tamanho, height: tamanho }} aria-hidden>
      {icone ? (
        <svg viewBox="0 0 24 24" width={tamanho * 0.55} height={tamanho * 0.55} fill={escura ? "currentColor" : `#${icone.hex}`}>
          <path d={icone.path} />
        </svg>
      ) : (
        <span>{INICIAIS[provedor] ?? rotulo(provedor).slice(0, 1)}</span>
      )}
    </span>
  );
}
