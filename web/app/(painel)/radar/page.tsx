import Link from "next/link";
import { Activity, Plus, Server, Sparkles, TrendingUp } from "lucide-react";
import { dono, sql } from "@/lib/db";
import { quando } from "@/lib/formato";
import type { TipoRadar } from "./acoes";

const ABAS: { tipo: TipoRadar; rotulo: string; Icone: typeof Server; novo: string; vazio: string }[] = [
  { tipo: "servico", rotulo: "Serviços", Icone: Server, novo: "Vigiar um serviço",
    vazio: "Serviços que vocês usam e podem mudar preço ou limite (Gemini, Neon, Vercel…)." },
  { tipo: "interesse", rotulo: "Interesses", Icone: TrendingUp, novo: "Vigiar um tema",
    vazio: "Temas de mercado: petróleo, chips, Bitcoin, IA. As notícias deles alimentam o detector de fenômenos." },
  { tipo: "evento", rotulo: "Eventos", Icone: Activity, novo: "Acompanhar um evento",
    vazio: "Acontecimentos grandes para seguir até o fim: uma guerra, uma eleição, um desastre." },
];

type Linha = {
  id: string; nome: string; o_que_me_afeta: string | null; ativo: boolean; critico: boolean;
  palavras_chave: string[]; ativos: string[]; url: string | null; projetos: string[] | null;
  ultimo_retrato: string | null; estado: string | null;
};

const ESTADO: Record<string, string> = {
  ok: "Lendo",
  nao_verificavel: "Não lê a página",
  falha: "Falhou",
  sem_credencial: "Sem chave",
};

export default async function RadarPagina(props: PageProps<"/radar">) {
  const sp = await props.searchParams;
  const aba = ABAS.find((a) => a.tipo === sp.tipo) ?? ABAS[0];
  const eu = await dono();
  const radares = (await sql`
    select r.id, r.nome, r.o_que_me_afeta, r.ativo, r.critico, r.palavras_chave, r.ativos,
           r.config->>'url' as url, rt.atualizado_em as ultimo_retrato, rt.dados->>'estado' as estado,
           (select array_agg(p.nome order by p.nome) from radar_projetos rp
             join projetos p on p.id = rp.projeto_id where rp.radar_id = r.id) as projetos
    from radares r left join retratos rt on rt.radar_id = r.id
    where r.usuario_id = ${eu.id} and r.tipo = ${aba.tipo}
    order by r.ativo desc, r.critico desc, r.nome`) as Linha[];

  return (
    <>
      <div className="cabeca">
        <div>
          <h1>Radar</h1>
          <p>O que o monitor vigia para você.</p>
        </div>
      </div>

      <nav className="seletor" aria-label="Tipo de radar">
        {ABAS.map(({ tipo, rotulo, Icone }) => (
          <Link key={tipo} href={`/radar?tipo=${tipo}`} aria-current={tipo === aba.tipo ? "page" : undefined}>
            <Icone size={18} aria-hidden /> {rotulo}
          </Link>
        ))}
        <Link href="/radar/ia"><Sparkles size={18} aria-hidden /> IA</Link>
      </nav>

      {sp.salvo ? <p className="ok" role="status" style={{ marginBottom: 12 }}>Salvo: {sp.salvo}</p> : null}

      <div className="acao-fixa">
        <Link className="botao cheio" href={`/radar/novo?tipo=${aba.tipo}`}>
          <Plus size={20} aria-hidden /> {aba.novo}
        </Link>
      </div>

      {radares.length ? (
        <ul className="lista">
          {radares.map((r) => (
            <li key={r.id}>
              <Link className="cartao" href={`/radar/${r.id}`}>
                <div className="cartao-topo">
                  <h2>{r.nome}</h2>
                  {!r.ativo ? (
                    <span className="selo pausado">Pausado</span>
                  ) : r.critico ? (
                    <span className="selo critico">Crítico</span>
                  ) : aba.tipo === "servico" && r.estado ? (
                    <span className={`selo ${r.estado === "ok" ? "melhorou" : "conferir"}`}>{ESTADO[r.estado] ?? r.estado}</span>
                  ) : null}
                </div>
                {aba.tipo === "servico" ? (
                  <p className="apoio">
                    {r.url ? new URL(r.url).host : "via API"} · conferido {quando(r.ultimo_retrato)}
                  </p>
                ) : (
                  <p className="apoio">{[...r.palavras_chave, ...r.ativos].join(" · ")}</p>
                )}
                {aba.tipo === "servico" && r.o_que_me_afeta ? <p className="afeta">{r.o_que_me_afeta}</p> : null}
                {r.projetos?.length ? <div className="rodape">{r.projetos.join(" · ")}</div> : null}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="vazio">
          <aba.Icone size={36} aria-hidden />
          <h2>Nenhum radar aqui ainda</h2>
          <p>{aba.vazio}</p>
        </div>
      )}
    </>
  );
}
