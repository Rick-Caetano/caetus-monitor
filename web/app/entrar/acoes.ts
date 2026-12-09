"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { COOKIE, criarSessao } from "@/lib/sessao";

export async function entrar(_: string | null, form: FormData): Promise<string | null> {
  const senha = String(form.get("senha") ?? "");
  if (!process.env.PAINEL_SENHA || senha !== process.env.PAINEL_SENHA) {
    return "Senha incorreta. Confira e tente de novo.";
  }
  const { valor, maxAge } = await criarSessao();
  (await cookies()).set(COOKIE, valor, { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge });
  redirect("/");
}

export async function sair() {
  (await cookies()).delete(COOKIE);
  redirect("/entrar");
}
