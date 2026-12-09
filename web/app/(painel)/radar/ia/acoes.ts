"use server";

import { refresh } from "next/cache";
import { dono, sql } from "@/lib/db";

// O OK do dono: só um provedor aprovado entra na lista que os outros projetos usam.
export async function decidirProvedor(form: FormData) {
  await dono();
  const estado = String(form.get("estado"));
  if (!["aprovado", "recusado", "candidato"].includes(estado)) return;
  await sql`update provedores_ia set estado = ${estado}, decidido_em = now(), atualizado_em = now()
            where id = ${String(form.get("id"))}`;
  refresh();
}
