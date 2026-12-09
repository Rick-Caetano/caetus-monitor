import { NextResponse, type NextRequest } from "next/server";
import { COOKIE, sessaoValida } from "@/lib/sessao";

// Tudo exige sessão, menos a tela de entrar, os arquivos estáticos e o MCP (que tem chave própria).
export async function proxy(request: NextRequest) {
  if (await sessaoValida(request.cookies.get(COOKIE)?.value)) return NextResponse.next();
  return NextResponse.redirect(new URL("/entrar", request.url));
}

export const config = {
  matcher: ["/((?!entrar|api/mcp|api/catalogo-ia|_next/static|_next/image|favicon.ico|icon.svg).*)"],
};
