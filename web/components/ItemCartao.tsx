import { ExternalLink } from "lucide-react";
import Regua from "./Regua";
import { quando } from "@/lib/formato";

export type Item = {
  id: string;
  tipo: "mudanca" | "noticia";
  titulo: string;
  link: string | null;
  fonte: string | null;
  trecho: string | null;
  coletado_em: string;
  radar: string | null;
  magnitude: string | null;
  alcance: string | null;
  direcao: "piorou" | "melhorou" | "neutro" | "conferir" | null;
  o_que_afeta: string | null;
};

const DIRECAO: Record<string, string> = {
  piorou: "Piorou",
  melhorou: "Melhorou",
  neutro: "Sem efeito",
  conferir: "Conferir",
};

export default function ItemCartao({ item }: { item: Item }) {
  const linhas = (item.trecho ?? "").split("\n").filter(Boolean).slice(0, 4);
  return (
    <li>
      <article className="cartao">
        <div className="cartao-topo">
          <h3>{item.titulo}</h3>
          {item.direcao ? (
            <span className={`selo ${item.direcao}`}>{DIRECAO[item.direcao]}</span>
          ) : (
            <span className="selo">{item.tipo === "mudanca" ? "Mudança" : "Notícia"}</span>
          )}
        </div>
        {item.magnitude !== null ? <Regua magnitude={Number(item.magnitude)} alcance={item.alcance} /> : null}
        {item.tipo === "noticia" && item.trecho ? (
          <p className="apoio">{[item.fonte, item.trecho].filter(Boolean).join(" · ")}</p>
        ) : null}
        {item.o_que_afeta ? <p className="afeta">{item.o_que_afeta}</p> : null}
        {item.tipo === "mudanca" && linhas.length ? (
          <ul className="linhas">
            {linhas.map((l, i) => (
              <li key={i} title={l}>{l}</li>
            ))}
          </ul>
        ) : null}
        <div className="rodape">
          {item.radar ? <span>{item.radar}</span> : null}
          <span>{quando(item.coletado_em)}</span>
          {item.link ? (
            <a href={item.link} target="_blank" rel="noreferrer">
              Abrir fonte <ExternalLink size={16} aria-hidden />
            </a>
          ) : null}
        </div>
      </article>
    </li>
  );
}
