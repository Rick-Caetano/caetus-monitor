import Link from "next/link";
import { ArrowLeft, Check, ExternalLink, RotateCcw, Sparkles, X } from "lucide-react";
import Marca from "@/components/Marca";
import { dono } from "@/lib/db";
import { GRATIS_ROTULO, mudancas, provedores, type Gratis, type ProvedorIa } from "@/lib/catalogo";
import { quando } from "@/lib/formato";
import { decidirProvedor } from "./acoes";

const SELO: Record<Gratis, string> = {
  sim: "melhorou", limitado: "melhorou", credito_inicial: "conferir", nao: "piorou", encerrado: "piorou", nao_confirmado: "pausado",
};

function Decidir({ id, nome, para, Icone, rotulo, classe }: {
  id: string; nome: string; para: string; Icone: typeof Check; rotulo: string; classe: string;
}) {
  return (
    <form action={decidirProvedor}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="estado" value={para} />
      <button className={`botao ${classe}`} aria-label={`${rotulo}: ${nome}`}><Icone size={18} aria-hidden /> {rotulo}</button>
    </form>
  );
}

function Provedor({ p, children }: { p: ProvedorIa; children?: React.ReactNode }) {
  const d = p.dados;
  const site = d.site ?? d.paginas_politica?.[0];
  return (
    <article className="cartao provedor-ia">
      <div className="cartao-topo">
        <div className="provedor-ia-nome">
          <Marca provedor={p.id} tamanho={36} />
          <h3>{p.nome}</h3>
        </div>
        <span className={`selo ${SELO[p.gratis]}`}>{GRATIS_ROTULO[p.gratis]}</span>
      </div>
      {d.limites ? <p className="apoio">{d.limites}</p> : null}
      {d.observacao ? <p className="apoio">{d.observacao}</p> : null}
      {p.modelos.length || d.modelos_gratis_destaque?.length ? (
        <details className="provedor-ia-modelos">
          <summary>{p.modelos.length ? `${p.modelos.length} modelos na lista` : "Modelos grátis em destaque"}</summary>
          <ul>{(p.modelos.length ? p.modelos.map((m) => m.id) : d.modelos_gratis_destaque ?? []).map((m) => <li key={m}><code>{m}</code></li>)}</ul>
        </details>
      ) : null}
      <div className="rodape">
        <span>Conferido {quando(p.conferido_em)}</span>
        {site ? <a href={site} target="_blank" rel="noreferrer">Site <ExternalLink size={14} aria-hidden /></a> : null}
      </div>
      {children ? <div className="provedor-ia-acoes">{children}</div> : null}
    </article>
  );
}

export default async function PaginaIa() {
  await dono();
  const [todos, recentes] = await Promise.all([provedores(), mudancas()]);
  const candidatos = todos.filter((p) => p.estado === "candidato");
  const aprovados = todos.filter((p) => p.estado === "aprovado");
  const recusados = todos.filter((p) => p.estado === "recusado");

  return (
    <>
      <Link className="botao secundario" href="/radar" aria-label="Voltar ao radar" style={{ minWidth: 52, padding: 0 }}>
        <ArrowLeft size={22} aria-hidden />
      </Link>
      <div className="cabeca">
        <div>
          <h1>Provedores de IA</h1>
          <p>Quem ainda dá IA grátis. Os outros projetos usam só os aprovados.</p>
        </div>
      </div>

      {candidatos.length ? (
        <section aria-labelledby="t-candidatos">
          <h2 id="t-candidatos" className="secao">Esperando seu OK</h2>
          <ul className="lista">
            {candidatos.map((p) => (
              <li key={p.id}>
                <Provedor p={p}>
                  <Decidir id={p.id} nome={p.nome} para="aprovado" Icone={Check} rotulo="Aprovar" classe="" />
                  <Decidir id={p.id} nome={p.nome} para="recusado" Icone={X} rotulo="Recusar" classe="secundario" />
                </Provedor>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {recentes.length ? (
        <section aria-labelledby="t-mudancas">
          <h2 id="t-mudancas" className="secao">Mudou nos últimos 30 dias</h2>
          <ul className="mudancas-ia">
            {recentes.map((m) => (
              <li key={m.id} data-tipo={m.tipo}>
                <Marca provedor={m.provedor_id} tamanho={28} />
                <span>{m.detalhe}</span>
                <small>{quando(m.em)}</small>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section aria-labelledby="t-aprovados">
        <h2 id="t-aprovados" className="secao">Aprovados</h2>
        {aprovados.length ? (
          <ul className="lista">
            {aprovados.map((p) => <li key={p.id}><Provedor p={p} /></li>)}
          </ul>
        ) : (
          <div className="vazio">
            <Sparkles size={36} aria-hidden />
            <h2>Nenhum provedor aprovado ainda</h2>
            <p>A primeira carga vem da pesquisa do monitor. Depois, provedor novo aparece em “Esperando seu OK”.</p>
          </div>
        )}
      </section>

      {recusados.length ? (
        <details className="recusados-ia">
          <summary className="secao">Recusados ({recusados.length})</summary>
          <ul className="lista">
            {recusados.map((p) => (
              <li key={p.id}>
                <Provedor p={p}>
                  <Decidir id={p.id} nome={p.nome} para="candidato" Icone={RotateCcw} rotulo="Rever" classe="secundario" />
                </Provedor>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </>
  );
}
