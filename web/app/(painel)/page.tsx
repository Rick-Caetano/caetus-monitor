import Link from "next/link";
import { BriefcaseBusiness, Radar, Waves } from "lucide-react";
import FenomenoCartao, { type Fenomeno } from "@/components/FenomenoCartao";
import ItemCartao, { type Item } from "@/components/ItemCartao";
import { dono, sql } from "@/lib/db";
import { quando } from "@/lib/formato";

// Hoje: só fenômenos (e o que está em verificação) e mudanças nos serviços. As manchetes dos
// radares de interesse ficam na página de cada radar (docs/PLANO-F3B-FENOMENOS.md §9).
export default async function Hoje() {
  const eu = await dono();
  const [fenomenos, mudancas, estados] = await Promise.all([
    sql`
      select f.id, f.titulo, f.categoria, f.estado, f.resumo, f.cadeia, f.efeitos, f.forca, f.links, f.ultimo_sinal_em,
             f.foco_ate, f.analise,
             coalesce((select jsonb_agg(jsonb_build_object('fonte', s.fonte, 'rotulo', s.rotulo, 'pontos', s.pontos,
               'dia', s.dia) order by s.dia) from fenomeno_sinais s where s.fenomeno_id = f.id), '[]'::jsonb) as sinais
      from fenomenos f
      where f.usuario_id = ${eu.id} and f.estado in ('fenomeno', 'verificando')
        and f.ultimo_sinal_em > now() - interval '14 days'
      order by f.estado = 'fenomeno' desc, f.forca desc, f.ultimo_sinal_em desc`,
    sql`
      select i.id, i.tipo, i.titulo, i.link, i.fonte, i.trecho, i.coletado_em,
             r.nome as radar, null as magnitude, null as alcance, a.direcao, a.o_que_afeta
      from itens i
      left join radares r on r.id = i.radar_id
      left join avaliacoes a on a.item_id = i.id and a.usuario_id = i.usuario_id
      where i.usuario_id = ${eu.id} and i.tipo = 'mudanca' and i.coletado_em > now() - interval '7 days'
        and coalesce(a.direcao, '') <> 'neutro'
      order by i.coletado_em desc
      limit 30`,
    sql`
      select (select count(*) from fenomenos where usuario_id = ${eu.id} and estado = 'descartado'
               and primeiro_em > now() - interval '24 hours') as filtrados,
             (select count(*) from acompanhamentos where usuario_id = ${eu.id} and ativo) as cards,
             (select max(visto_em) from fenomeno_sinais s join fenomenos f on f.id = s.fenomeno_id
               where f.usuario_id = ${eu.id}) as ultima_rodada`,
  ]);
  const lista = fenomenos as Fenomeno[];
  const confirmados = lista.filter((f) => f.estado === "fenomeno");
  const verificando = lista.filter((f) => f.estado === "verificando");
  const estado = estados[0] as { filtrados: string; cards: string; ultima_rodada: string | null };

  return (
    <>
      <div className="cabeca">
        <div>
          <p className="marca">
            <Radar size={16} aria-hidden /> Caetus Monitor
          </p>
          <h1>Hoje</h1>
          <p>Só o que é grande: guerra, catástrofe, choque de mercado e virada de tecnologia.</p>
        </div>
      </div>

      <div className="estado">
        <div>
          <strong>{confirmados.length}</strong>
          <span>fenômenos em 14 dias</span>
        </div>
        <div>
          <strong>{estado.filtrados}</strong>
          <span>descartados em 24 h</span>
        </div>
        <div>
          <strong style={{ fontSize: 16 }}>{quando(estado.ultima_rodada)}</strong>
          <span>última rodada</span>
        </div>
      </div>

      <h2 className="secao">Fenômenos</h2>
      {confirmados.length ? (
        <ul className="lista">
          {confirmados.map((f) => (
            <FenomenoCartao key={f.id} f={f} />
          ))}
        </ul>
      ) : (
        <div className="vazio">
          <Waves size={36} aria-hidden />
          <h2>Nada grande agora</h2>
          <p>
            A cada 2 horas o monitor lê buscas do Google, X, Bluesky, Hacker News e notícias. Só aparece aqui o que
            passa pelos filtros de atenção e de tipo.
          </p>
          {Number(estado.cards) === 0 ? (
            <Link className="botao" href="/negocios/novo">
              <BriefcaseBusiness size={20} aria-hidden /> Cadastrar meus negócios
            </Link>
          ) : null}
        </div>
      )}

      {verificando.length ? (
        <>
          <h2 className="secao">Em verificação</h2>
          <ul className="lista">
            {verificando.map((f) => (
              <FenomenoCartao key={f.id} f={f} />
            ))}
          </ul>
        </>
      ) : null}

      {mudancas.length ? (
        <>
          <h2 className="secao">Serviços</h2>
          <ul className="lista">
            {(mudancas as Item[]).map((item) => (
              <ItemCartao key={item.id} item={item} />
            ))}
          </ul>
        </>
      ) : null}
    </>
  );
}
