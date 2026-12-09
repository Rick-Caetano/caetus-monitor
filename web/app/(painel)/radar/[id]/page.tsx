import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, CircleAlert, CircleCheck, Pause, Play, Plus } from "lucide-react";
import FormRadar, { type RadarEditavel } from "@/components/FormRadar";
import ItemCartao, { type Item } from "@/components/ItemCartao";
import { TIPOS } from "@/lib/negocios";
import { dono, sql } from "@/lib/db";
import { quando } from "@/lib/formato";
import { alternarAtivo, type TipoRadar } from "../acoes";

type Fonte = {
  id: string;
  tipo: string;
  endereco: string;
  ultima_leitura: string | null;
  falhas_seguidas: number;
  ultimo_erro: string | null;
};

function nomeFonte(f: Fonte): string {
  if (f.tipo === "gdelt") return "GDELT (mundo, com país de cada veículo)";
  if (f.endereco.includes("hl=pt-BR")) return "Google News em português";
  if (f.endereco.includes("hl=en-US")) return "Google News em inglês";
  return f.tipo.toUpperCase();
}

export default async function EditarRadar(props: PageProps<"/radar/[id]">) {
  const { id } = await props.params;
  if (!/^\d+$/.test(id)) notFound();
  const eu = await dono();
  const [r] = (await sql`
    select r.id, r.tipo, r.nome, r.o_que_me_afeta, r.palavras_chave, r.ativos, r.critico, r.ativo,
           r.config->>'url' as url,
           coalesce((select array_agg(p.nome order by p.nome) from radar_projetos rp
             join projetos p on p.id = rp.projeto_id where rp.radar_id = r.id), '{}') as projetos
    from radares r where r.id = ${id} and r.usuario_id = ${eu.id}`) as (RadarEditavel & {
    tipo: TipoRadar;
    ativo: boolean;
  })[];
  if (!r) notFound();
  const [fontes, cards, manchetes] = (await Promise.all([
    sql`select id, tipo, endereco, ultima_leitura, falhas_seguidas, ultimo_erro
        from fontes where radar_id = ${r.id} order by tipo desc, endereco`,
    sql`select id, tipo, nome, descricao from acompanhamentos
        where radar_id = ${r.id} and usuario_id = ${eu.id} and ativo order by nome`,
    sql`select i.id, i.tipo, i.titulo, i.link, i.fonte, i.trecho, i.coletado_em, null as radar,
               m.magnitude, m.alcance, null as direcao, null as o_que_afeta
        from itens i left join medidas m on m.item_id = i.id
        where i.radar_id = ${r.id} and i.tipo = 'noticia' and i.coletado_em > now() - interval '7 days'
        order by i.coletado_em desc limit 9`,
  ])) as [Fonte[], { id: string; tipo: string; nome: string; descricao: string | null }[], Item[]];

  return (
    <>
      <Link className="botao secundario" href={`/radar?tipo=${r.tipo}`} aria-label="Voltar ao radar" style={{ minWidth: 52, padding: 0 }}>
        <ArrowLeft size={22} aria-hidden />
      </Link>
      <div className="cabeca">
        <h1>{r.nome}</h1>
      </div>
      <FormRadar tipo={r.tipo} radar={r} />
      {r.tipo !== "servico" ? (
        <>
          <h2 className="secao">Negócios ligados</h2>
          <ul className="cards">
            {cards.map((c) => (
              <li key={c.id}>
                <Link className="cartao" href={`/negocios/${c.id}`}>
                  <span className={`selo tipo-${c.tipo}`}>{TIPOS.find((t) => t.valor === c.tipo)?.rotulo}</span>
                  <h2>{c.nome}</h2>
                  {c.descricao ? <p className="apoio corta">{c.descricao}</p> : null}
                </Link>
              </li>
            ))}
            <li>
              <Link className="cartao card-novo" href={`/negocios/novo?radar=${r.id}`}>
                <Plus size={32} aria-hidden />
                Ligar um card
              </Link>
            </li>
          </ul>

          <h2 className="secao">Manchetes do tema (7 dias)</h2>
          {manchetes.length ? (
            <ul className="lista">
              {manchetes.map((item) => (
                <ItemCartao key={item.id} item={item} />
              ))}
            </ul>
          ) : (
            <p className="apoio">Nenhum assunto com 3 ou mais veículos nos últimos 7 dias.</p>
          )}
          <p className="apoio">
            Manchete não é fenômeno: só vai para o Hoje e para o e-mail o que passa pelos filtros de atenção e de tipo.
          </p>

          <h2 className="secao">Fontes</h2>
          {fontes.length ? (
            <ul className="fontes">
              {fontes.map((f) => (
                <li key={f.id} data-falha={f.falhas_seguidas >= 3 ? "sim" : undefined}>
                  {f.falhas_seguidas ? <CircleAlert size={20} aria-hidden /> : <CircleCheck size={20} aria-hidden />}
                  <div>
                    <strong>{nomeFonte(f)}</strong>
                    <span>
                      {f.falhas_seguidas
                        ? `Falhou ${f.falhas_seguidas}× seguidas (${f.ultimo_erro ?? "erro"}) · `
                        : "Funcionando · "}
                      lida {quando(f.ultima_leitura)}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="apoio">As fontes aparecem depois da próxima rodada de notícias (a cada 2 horas).</p>
          )}
        </>
      ) : null}
      <form action={alternarAtivo} style={{ marginTop: 28 }}>
        <input type="hidden" name="id" value={r.id} />
        <button className={`botao cheio ${r.ativo ? "perigo" : "secundario"}`}>
          {r.ativo ? <Pause size={20} aria-hidden /> : <Play size={20} aria-hidden />}
          {r.ativo ? "Pausar este radar" : "Voltar a vigiar"}
        </button>
      </form>
    </>
  );
}
