"use client";

import { trocarConta } from "@/app/(painel)/ajustes/chaves/acoes";

// Trocar a conta na lista já salva; sem botão extra.
export default function SelectConta({ id, final, atual, contas }: { id: string; final: string; atual: string | null; contas: string[] }) {
  return (
    <form action={trocarConta} className="select-conta">
      <input type="hidden" name="id" value={id} />
      <label>
        <span className="sr-only">Conta da chave …{final}</span>
        <select name="rotulo" defaultValue={atual ?? ""} onChange={(e) => e.currentTarget.form?.requestSubmit()}
          data-vazia={atual ? undefined : ""}>
          <option value="">Sem conta</option>
          {contas.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
    </form>
  );
}
