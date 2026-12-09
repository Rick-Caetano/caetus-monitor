"use client";

import { useActionState, useState } from "react";
import { salvarDestinos } from "@/app/(painel)/ajustes/acoes";

export default function FormDestinos({ emails, padrao }: { emails: string[]; padrao: string }) {
  const [salvo, setSalvo] = useState(false);
  const [erro, acao, salvando] = useActionState(async (anterior: string | null, form: FormData) => {
    const r = await salvarDestinos(anterior, form);
    setSalvo(r === null);
    return r;
  }, null);

  return (
    <form action={acao} className="form" onChange={() => setSalvo(false)}>
      <label className="campo">
        <span>Para onde o e-mail vai</span>
        <textarea name="emails" defaultValue={emails.join("\n")} placeholder={padrao} inputMode="email" autoCapitalize="off" />
        <small>Um e-mail por linha. Vazio: vai para {padrao}.</small>
      </label>
      {erro ? <p className="erro" role="alert">{erro}</p> : null}
      {salvo ? <p className="ok" role="status">Salvo. Vale a partir da próxima rodada.</p> : null}
      <button className="botao cheio" disabled={salvando}>{salvando ? "Salvando…" : "Salvar destinos"}</button>
    </form>
  );
}
