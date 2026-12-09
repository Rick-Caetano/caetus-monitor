import Link from "next/link";
import { Plus } from "lucide-react";
import { MERCADOS, TIPOS } from "@/lib/negocios";
import { dono, sql } from "@/lib/db";

type Card = {
  id: string; tipo: string; nome: string; descricao: string | null; mercado: string;
  dependencias: string | null; radar: string | null;
};

export default async function Negocios(props: PageProps<"/negocios">) {
  const sp = await props.searchParams;
  const eu = await dono();
  const cards = (await sql`
    select a.id, a.tipo, a.nome, a.descricao, a.mercado, a.dependencias, r.nome as radar
    from acompanhamentos a left join radares r on r.id = a.radar_id
    where a.usuario_id = ${eu.id} and a.ativo
    order by array_position(array['negocio','investimento','interesse'], a.tipo), a.nome`) as Card[];

  return (
    <>
      <div className="cabeca">
        <div>
          <h1>Meus negócios</h1>
          <p>O que você tem e o que acompanha. Cada fenômeno diz como chega até aqui.</p>
        </div>
      </div>

      {sp.salvo ? <p className="ok" role="status" style={{ marginBottom: 12 }}>Salvo: {sp.salvo}</p> : null}

      <ul className="cards">
        {cards.map((c) => (
          <li key={c.id}>
            <Link className="cartao" href={`/negocios/${c.id}`}>
              <span className={`selo tipo-${c.tipo}`}>{TIPOS.find((t) => t.valor === c.tipo)?.rotulo}</span>
              <h2>{c.nome}</h2>
              {c.descricao ? <p className="apoio corta">{c.descricao}</p> : null}
              <p className="depende">
                {c.dependencias ? <>Depende de: {c.dependencias}</> : "A IA escreve do que depende na próxima rodada."}
              </p>
              <div className="rodape">
                <span>{MERCADOS.find((m) => m.valor === c.mercado)?.rotulo ?? c.mercado}</span>
                {c.radar ? <span>Radar: {c.radar}</span> : null}
              </div>
            </Link>
          </li>
        ))}
        <li>
          <Link className="cartao card-novo" href="/negocios/novo">
            <Plus size={32} aria-hidden />
            Adicionar
          </Link>
        </li>
      </ul>
    </>
  );
}
