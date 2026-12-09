// Régua de 10 marcas, como a escala de um sismógrafo. Serve à magnitude dos assuntos (pico de
// volume x alcance, DESIGN-NEWSLETTER.md §6) e à força dos fenômenos (atenção somada por fonte,
// PLANO-F3B-FENOMENOS.md). As duas são números calculados sem IA.

const ALCANCE: Record<string, string> = {
  local: "local",
  nacional: "nacional",
  regional: "regional",
  global: "global",
};

export default function Regua({ magnitude, alcance, rotulo = "Magnitude" }: {
  magnitude: number;
  alcance?: string | null;
  rotulo?: string;
}) {
  const nivel = magnitude >= 7 ? "alto" : magnitude >= 4 ? "medio" : "baixo";
  const cheias = Math.round(magnitude);
  const legenda = alcance ? (ALCANCE[alcance] ?? alcance) : rotulo === "Magnitude" ? null : rotulo.toLowerCase();
  return (
    <div
      className="regua"
      data-nivel={nivel}
      role="img"
      aria-label={`${rotulo} ${magnitude.toFixed(1)} de 10${alcance ? `, alcance ${ALCANCE[alcance] ?? alcance}` : ""}`}
    >
      <div className="regua-numero">
        {rotulo === "Magnitude" ? magnitude.toFixed(1) : magnitude.toFixed(0)}
        {legenda ? <small>{legenda}</small> : null}
      </div>
      <div className="regua-escala" aria-hidden>
        {Array.from({ length: 10 }, (_, i) => (
          <span key={i} className={i < cheias ? "cheio" : undefined} />
        ))}
      </div>
    </div>
  );
}
