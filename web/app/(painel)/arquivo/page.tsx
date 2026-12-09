import { Inbox } from "lucide-react";
import { dono, sql } from "@/lib/db";
import { quando } from "@/lib/formato";

const TIPO: Record<string, string> = {
  servicos: "Serviços",
  alerta: "Alerta",
  semanal: "Semanal",
  mensal: "Resumo do mês",
  teste: "Teste",
};

type Envio = { id: string; tipo: string; assunto: string | null; enviado_em: string; itens: string[] | null };

export default async function Arquivo() {
  const eu = await dono();
  const envios = (await sql`
    select e.id, e.tipo, e.assunto, e.enviado_em,
           (select array_agg(i.titulo order by i.id) from envio_itens ei
             join itens i on i.id = ei.item_id where ei.envio_id = e.id) as itens
    from envios e where e.usuario_id = ${eu.id}
    order by e.enviado_em desc limit 100`) as Envio[];

  return (
    <>
      <div className="cabeca">
        <div>
          <h1>Arquivo</h1>
          <p>Cada e-mail que o monitor mandou, com o que estava nele.</p>
        </div>
      </div>
      {envios.length ? (
        <ul className="lista">
          {envios.map((e) => (
            <li key={e.id}>
              <details className="cartao">
                <summary>
                  <span>
                    <strong style={{ display: "block" }}>{e.assunto ?? TIPO[e.tipo] ?? e.tipo}</strong>
                    <span className="apoio" style={{ margin: 0 }}>{quando(e.enviado_em)}</span>
                  </span>
                  <span className="selo">{e.itens?.length ?? 0} itens</span>
                </summary>
                {e.itens?.length ? (
                  <ul>{e.itens.map((t, i) => <li key={i}>{t}</li>)}</ul>
                ) : (
                  <p className="apoio">Prova de vida: nada tinha mudado.</p>
                )}
              </details>
            </li>
          ))}
        </ul>
      ) : (
        <div className="vazio">
          <Inbox size={36} aria-hidden />
          <h2>Nenhum e-mail guardado ainda</h2>
          <p>Os próximos envios aparecem aqui.</p>
        </div>
      )}
    </>
  );
}
