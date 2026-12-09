import { createHash, timingSafeEqual } from "node:crypto";
import { catalogoPublico } from "@/lib/catalogo";

// GET /api/catalogo-ia: o catálogo de provedores de IA em JSON, para os outros projetos.
// Mesma chave do MCP (Authorization: Bearer MCP_CHAVE).
const resumo = (s: string) => createHash("sha256").update(s).digest();

export async function GET(req: Request) {
  const chave = process.env.MCP_CHAVE;
  const enviado = req.headers.get("authorization")?.replace(/^Bearer\s+/i, "") ?? "";
  if (!chave || !timingSafeEqual(resumo(enviado), resumo(chave))) {
    return Response.json({ erro: "chave ausente ou errada" }, { status: 401, headers: { "WWW-Authenticate": "Bearer" } });
  }
  return Response.json(await catalogoPublico(), { headers: { "Cache-Control": "no-store" } });
}
