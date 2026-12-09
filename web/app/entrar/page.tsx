"use client";

import { useActionState } from "react";
import { Radar } from "lucide-react";
import { entrar } from "./acoes";

export default function Entrar() {
  const [erro, acao, enviando] = useActionState(entrar, null);
  return (
    <main className="moldura" style={{ maxWidth: 420, display: "grid", alignContent: "center" }}>
      <p className="marca">
        <Radar size={16} aria-hidden /> Caetus Monitor
      </p>
      <div className="cabeca">
        <div>
          <h1>Entrar</h1>
          <p>O que mudou e o que afeta você.</p>
        </div>
      </div>
      <form action={acao} className="form">
        <label className="campo">
          <span>Senha</span>
          <input type="password" name="senha" autoComplete="current-password" required autoFocus />
        </label>
        {erro ? <p className="erro" role="alert">{erro}</p> : null}
        <button className="botao cheio" disabled={enviando}>
          {enviando ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </main>
  );
}
