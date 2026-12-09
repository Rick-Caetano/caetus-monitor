"use server";

import { redirect } from "next/navigation";
import { dono, sql } from "@/lib/db";
import type { Mercado, TipoCard } from "@/lib/negocios";
import { gravarCard } from "@/lib/operacoes";

export async function salvarNegocio(_: string | null, form: FormData): Promise<string | null> {
  const eu = await dono();
  const r = await gravarCard(eu.id, {
    id: String(form.get("id") ?? "") || null,
    tipo: String(form.get("tipo")) as TipoCard,
    mercado: String(form.get("mercado")) as Mercado,
    nome: String(form.get("nome") ?? ""),
    descricao: String(form.get("descricao") ?? ""),
    dependencias: String(form.get("dependencias") ?? ""),
    radarId: String(form.get("radar_id") ?? ""),
  });
  if (!r.ok) return r.erro;
  redirect(`/negocios?salvo=${encodeURIComponent(r.nome)}`);
}

export async function removerNegocio(form: FormData) {
  const eu = await dono();
  await sql`delete from acompanhamentos where id = ${String(form.get("id"))} and usuario_id = ${eu.id}`;
  redirect("/negocios");
}
