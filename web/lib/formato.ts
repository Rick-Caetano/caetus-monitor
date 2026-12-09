const FUSO = "America/Sao_Paulo";

export function quando(data: string | Date | null): string {
  if (!data) return "nunca";
  const d = new Date(data);
  const dias = Math.floor((Date.now() - d.getTime()) / 86_400_000);
  const hora = d.toLocaleTimeString("pt-BR", { timeZone: FUSO, hour: "2-digit", minute: "2-digit" });
  if (dias < 1 && new Date().toDateString() === d.toDateString()) return `hoje, ${hora}`;
  if (dias < 7) return d.toLocaleDateString("pt-BR", { timeZone: FUSO, weekday: "long" }) + `, ${hora}`;
  return d.toLocaleDateString("pt-BR", { timeZone: FUSO, day: "2-digit", month: "short", year: "numeric" });
}

export function dataCurta(data: string | Date): string {
  return new Date(data).toLocaleDateString("pt-BR", { timeZone: FUSO, day: "2-digit", month: "short" });
}
