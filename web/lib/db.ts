import "server-only";
import { connection } from "next/server";
import { neon } from "@neondatabase/serverless";

// Mesma base do Actions (projeto Neon caetus-monitor). Ver sql/ na raiz do repo.
export const sql = neon(process.env.DATABASE_URL!);

export type Dono = { id: string; email: string; emails_destino: string[] };

// Uma pessoa só até a F6 (login por link no e-mail): o dono vem de PAINEL_EMAIL,
// o mesmo e-mail que o Actions usa como dono (AVISO_EMAIL_PARA).
export async function dono(): Promise<Dono> {
  // Todo dado do painel é lido na hora: sem isto, o build congela as páginas.
  await connection();
  const email = process.env.PAINEL_EMAIL!;
  const linhas = (await sql`
    insert into usuarios (email) values (${email})
    on conflict (email) do update set email = excluded.email
    returning id, email, emails_destino`) as Dono[];
  return linhas[0];
}

export function lista(texto: FormDataEntryValue | null): string[] {
  return String(texto ?? "")
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter(Boolean);
}
