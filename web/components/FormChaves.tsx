"use client";

import { useActionState, useState } from "react";
import { KeyRound } from "lucide-react";
import { adicionarChaves } from "@/app/(painel)/ajustes/chaves/acoes";
import { PROVEDORES } from "@/lib/chaves";

export default function FormChaves({ contas, servico = "" }: { contas: string[]; servico?: string }) {
  const [resposta, acao, guardando] = useActionState(adicionarChaves, null);
  const [provedor, setProvedor] = useState(servico);
  return (
    <form action={acao} className="form" autoComplete="off" id="guardar">
      <label className="campo">
        <span>Chaves novas</span>
        <textarea name="chaves" spellCheck={false} autoCapitalize="off" placeholder={"gsk_…\nnvapi-…\napify_api_…"}
          style={{ fontFamily: "var(--f-numero)" }} />
        <small>Uma por linha. O serviço é reconhecido pelo começo da chave; cada uma é testada ao guardar.</small>
      </label>
      <label className="campo">
        <span>Conta</span>
        <select name="rotulo" defaultValue="">
          <option value="">Sem conta</option>
          {contas.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <small>Onde as chaves foram criadas. Falta na lista? Crie em Contas, no topo.</small>
      </label>
      <label className="campo">
        <span>Serviço</span>
        <select name="provedor" value={provedor} onChange={(e) => setProvedor(e.target.value)}>
          <option value="">Reconhecer sozinho</option>
          {["IA", "Fontes", "Serviços"].map((g) => (
            <optgroup key={g} label={g}>
              {PROVEDORES.filter((p) => p.grupo === g).map((p) => (
                <option key={p.valor} value={p.valor}>{p.rotulo}</option>
              ))}
            </optgroup>
          ))}
        </select>
        <small>Mistral, Kilo Code, cron-job.org, Cloudflare e Vercel não têm começo fixo: escolha aqui.</small>
      </label>
      {provedor === "cloudflare" ? (
        <label className="campo">
          <span>ID da conta Cloudflare</span>
          <input type="text" name="conta_id" required spellCheck={false} style={{ fontFamily: "var(--f-numero)" }} />
        </label>
      ) : null}
      {resposta ? (
        <p className={resposta.tipo} role={resposta.tipo === "erro" ? "alert" : "status"}>{resposta.texto}</p>
      ) : null}
      <button className="botao cheio" disabled={guardando}>
        <KeyRound size={20} aria-hidden /> {guardando ? "Testando e guardando…" : "Guardar no cofre"}
      </button>
    </form>
  );
}
