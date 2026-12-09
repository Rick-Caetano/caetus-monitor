import { ExternalLink } from "lucide-react";
import Regua from "./Regua";
import { dataCurta, quando } from "@/lib/formato";

type Sinal = { fonte: string; rotulo: string; pontos: number; dia: string };

export type Fenomeno = {
  id: string;
  titulo: string;
  categoria: "guerra" | "catastrofe" | "economia" | "tecnologia" | "outro";
  estado: "fenomeno" | "verificando";
  resumo: string | null;
  cadeia: string | null;
  efeitos: { card?: string; ativo?: string; direcao: "alta" | "baixa" | "incerta"; efeito: string }[];
  forca: string;
  links: { url: string; texto: string }[];
  ultimo_sinal_em: string;
  sinais: Sinal[];
  foco_ate?: string | null;
  analise?: Analise | null;
};

type ItemAnalise = {
  tipo: "causa" | "consequencia" | "oportunidade"; ordem: number; texto: string; alvo: string;
  ticker: string | null; card: string | null; direcao: "alta" | "baixa" | "incerta";
  provas: number[]; status: "confirmado" | "hipotese" | "contrario";
  risco?: string; invalida?: string;
};

type Analise = {
  grau: string | null;
  mercado_leu?: string | null;
  itens: ItemAnalise[];
  noticias: { n: number; titulo: string; link: string; fonte: string }[];
  precos: Record<string, { var: number }>;
};

const SECOES: [ItemAnalise["tipo"], number | null, string][] = [
  ["causa", null, "Causas"],
  ["consequencia", 1, "Consequências diretas"],
  ["consequencia", 2, "Consequências em cadeia"],
  ["oportunidade", null, "Oportunidades"],
];

const STATUS: Record<string, string> = {
  confirmado: "confirmado por dados",
  hipotese: "hipótese",
  contrario: "o preço foi contra",
};

const semSA = (t: string) => t.replace(/\.SA$/, "");
const pct = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(1).replace(".", ",")}%`;

function AnaliseFoco({ a, emFoco }: { a: Analise; emFoco: boolean }) {
  const noticias = new Map(a.noticias.map((n) => [n.n, n]));
  const precos = Object.entries(a.precos ?? {});
  return (
    <details className="analise" open={emFoco}>
      <summary>
        {emFoco ? "Em foco: a IA está destrinchando" : "Destrinchado pela IA"}
        <small>{a.noticias.length} notícias{a.grau ? ` · efeito ${a.grau === "medio" ? "médio" : a.grau}` : ""}</small>
      </summary>
      {a.mercado_leu ? <p className="andou"><strong>Como o mercado leu:</strong> {a.mercado_leu}</p> : null}
      {SECOES.map(([tipo, ordem, titulo]) => {
        // "em cadeia" junta a 2ª e a 3ª ordem
        const lista = a.itens.filter((i) => i.tipo === tipo && (ordem === null || (i.ordem === 1) === (ordem === 1)));
        if (!lista.length) return null;
        return (
          <section key={titulo}>
            <h4>{titulo}</h4>
            <ul>
              {lista.map((i, k) => {
                const preco = i.ticker ? a.precos?.[i.ticker] : undefined;
                const fonte = i.provas.map((n) => noticias.get(n)).find(Boolean);
                return (
                  <li key={k} data-direcao={tipo === "causa" ? undefined : i.direcao}>
                    {tipo !== "causa" ? <span className="seta">{DIRECAO[i.direcao]?.seta}</span> : null}
                    {i.alvo ? <strong>{i.alvo}: </strong> : null}
                    {i.texto}{" "}
                    <span className={`status-${i.status}`}>{STATUS[i.status]}</span>
                    <small>
                      {[preco && i.ticker ? `${semSA(i.ticker)} ${pct(preco.var)}` : null,
                        i.provas.length ? `${i.provas.length} notícia${i.provas.length > 1 ? "s" : ""}` : null,
                        i.card ? `card ${i.card}` : null].filter(Boolean).join(" · ")}
                      {fonte ? <> · <a href={fonte.link} target="_blank" rel="noreferrer">ver notícia</a></> : null}
                    </small>
                    {i.risco || i.invalida ? (
                      <small className="tese">
                        {i.risco ? <><strong>Risco:</strong> {i.risco}</> : null}
                        {i.risco && i.invalida ? " · " : null}
                        {i.invalida ? <><strong>Invalida se:</strong> {i.invalida}</> : null}
                      </small>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
      {precos.length ? (
        <p className="andou">
          <strong>Quanto o mercado já andou:</strong> {precos.map(([t, p]) => `${semSA(t)} ${pct(p.var)}`).join(" · ")}
        </p>
      ) : null}
    </details>
  );
}

const CATEGORIA: Record<string, string> = {
  guerra: "Guerra",
  catastrofe: "Catástrofe",
  economia: "Economia",
  tecnologia: "Tecnologia",
  outro: "Outro",
};

const DIRECAO: Record<string, { seta: string; nome: string }> = {
  alta: { seta: "▲", nome: "pressão de alta" },
  baixa: { seta: "▼", nome: "pressão de baixa" },
  incerta: { seta: "◆", nome: "efeito incerto" },
};

// O melhor sinal de cada fonte, mais forte primeiro (mesma regra do e-mail, semanal.evidencias).
function evidencias(sinais: Sinal[]): string[] {
  const melhor = new Map<string, Sinal>();
  for (const s of sinais) {
    const atual = melhor.get(s.fonte);
    if (!atual || s.pontos > atual.pontos || (s.pontos === atual.pontos && s.dia >= atual.dia)) melhor.set(s.fonte, s);
  }
  return [...melhor.values()].sort((a, b) => b.pontos - a.pontos).map((s) => s.rotulo);
}

function verificacao(sinais: Sinal[]): string | null {
  const dias = [...new Set(sinais.map((s) => s.dia.slice(0, 10)))].sort();
  if (!dias.length) return null;
  return `Visto em ${dias.length} dia${dias.length > 1 ? "s" : ""} desde ${dataCurta(dias[0] + "T12:00:00Z")}. ` +
    "Vira fenômeno se a atenção seguir por 3 dias ou mais.";
}

export default function FenomenoCartao({ f }: { f: Fenomeno }) {
  const link = f.links?.[0]?.url;
  const provas = evidencias(f.sinais ?? []);
  // Primeiro o que atinge os cards da pessoa, depois o resto do mercado (igual ao e-mail).
  const grupos = ([
    ["O que afeta você", (f.efeitos ?? []).filter((e) => e.card)],
    ["Outros setores e ativos", (f.efeitos ?? []).filter((e) => !e.card)],
  ] as [string, Fenomeno["efeitos"]][]).filter(([, lista]) => lista.length);
  return (
    <li>
      <article className="cartao fenomeno" data-categoria={f.categoria}>
        <div className="cartao-topo">
          <h3>{f.titulo}</h3>
          <span className={`selo cat-${f.categoria}`}>{CATEGORIA[f.categoria]}</span>
        </div>
        <Regua magnitude={Number(f.forca)} rotulo="Força" />
        {f.resumo ? <p className="apoio">{f.resumo}</p> : null}
        {f.estado === "verificando" ? <p className="apoio">{verificacao(f.sinais ?? [])}</p> : null}
        {f.cadeia ? <p className="afeta"><strong>Caminho:</strong> {f.cadeia}</p> : null}
        {grupos.map(([titulo, lista]) => (
          <div key={titulo}>
            <h4 className="grupo-efeitos">{titulo}</h4>
            <ul className="efeitos">
              {lista.map((e) => (
                <li key={e.card ?? e.ativo} data-direcao={e.direcao}>
                  <strong>{DIRECAO[e.direcao]?.seta} {e.card ?? e.ativo}</strong>{" "}
                  <small>({DIRECAO[e.direcao]?.nome})</small> {e.efeito}
                </li>
              ))}
            </ul>
          </div>
        ))}
        {f.analise?.itens?.length ? (
          <AnaliseFoco a={f.analise} emFoco={!!f.foco_ate && new Date(f.foco_ate) > new Date()} />
        ) : null}
        {provas.length ? (
          <ul className="linhas" aria-label="Evidências de atenção">
            {provas.map((p) => (
              <li key={p} title={p}>{p}</li>
            ))}
          </ul>
        ) : null}
        <div className="rodape">
          <span>Último sinal {quando(f.ultimo_sinal_em)}</span>
          {link ? (
            <a href={link} target="_blank" rel="noreferrer">
              Abrir fonte <ExternalLink size={16} aria-hidden />
            </a>
          ) : null}
        </div>
      </article>
    </li>
  );
}
