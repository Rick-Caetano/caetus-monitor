"use client";

import { useActionState } from "react";
import { Plus } from "lucide-react";
import { criarConta } from "@/app/(painel)/ajustes/chaves/acoes";

export default function FormConta() {
  const [resposta, acao, criando] = useActionState(criarConta, null);
  return (
    <form action={acao} className="nova-conta" autoComplete="off">
      <label>
        <span className="sr-only">Nome da conta nova</span>
        <input type="text" name="nome" maxLength={60} required placeholder="E-mail ou nome da conta" />
      </label>
      <button className="botao secundario" disabled={criando}><Plus size={18} aria-hidden /> Criar conta</button>
      {resposta ? (
        <p className={resposta.tipo} role={resposta.tipo === "erro" ? "alert" : "status"}>{resposta.texto}</p>
      ) : null}
    </form>
  );
}
