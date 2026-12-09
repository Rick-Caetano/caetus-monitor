"use server";

import { refresh } from "next/cache";
import { dono, lista, sql } from "@/lib/db";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export async function salvarDestinos(_: string | null, form: FormData): Promise<string | null> {
  const eu = await dono();
  const emails = [...new Set(lista(form.get("emails")).map((e) => e.toLowerCase()))];
  const invalido = emails.find((e) => !EMAIL.test(e));
  if (invalido) return `"${invalido}" não parece um e-mail.`;
  await sql`update usuarios set emails_destino = ${emails} where id = ${eu.id}`;
  refresh();
  return null;
}
