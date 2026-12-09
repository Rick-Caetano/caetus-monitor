import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import FormNegocio, { type NegocioEditavel } from "@/components/FormNegocio";
import { dono, sql } from "@/lib/db";

export default async function EditarNegocio(props: PageProps<"/negocios/[id]">) {
  const { id } = await props.params;
  if (!/^\d+$/.test(id)) notFound();
  const eu = await dono();
  const [linhas, radares] = (await Promise.all([
    sql`select id, tipo, nome, descricao, mercado, dependencias, radar_id::text as radar_id
        from acompanhamentos where id = ${id} and usuario_id = ${eu.id}`,
    sql`select id, nome from radares where usuario_id = ${eu.id} and tipo <> 'servico' order by nome`,
  ])) as [NegocioEditavel[], { id: string; nome: string }[]];
  const card = linhas[0];
  if (!card) notFound();
  return (
    <>
      <Link className="botao secundario" href="/negocios" aria-label="Voltar aos negócios" style={{ minWidth: 52, padding: 0 }}>
        <ArrowLeft size={22} aria-hidden />
      </Link>
      <div className="cabeca">
        <h1>{card.nome}</h1>
      </div>
      <FormNegocio card={card} radares={radares} />
    </>
  );
}
