import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import FormNegocio from "@/components/FormNegocio";
import { dono, sql } from "@/lib/db";

export default async function NovoNegocio(props: PageProps<"/negocios/novo">) {
  const sp = await props.searchParams;
  const eu = await dono();
  const radares = (await sql`
    select id, nome from radares where usuario_id = ${eu.id} and tipo <> 'servico' and ativo order by nome`) as {
    id: string;
    nome: string;
  }[];
  const radar = radares.find((r) => r.id === sp.radar);
  return (
    <>
      <Link className="botao secundario" href={radar ? `/radar/${radar.id}` : "/negocios"} aria-label="Voltar"
        style={{ minWidth: 52, padding: 0 }}>
        <ArrowLeft size={22} aria-hidden />
      </Link>
      <div className="cabeca">
        <h1>Novo card</h1>
      </div>
      <FormNegocio radares={radares} card={{
        tipo: radar ? "interesse" : "negocio", nome: radar?.nome ?? "", descricao: null, mercado: "BR",
        dependencias: null, radar_id: radar?.id ?? null,
      }} />
    </>
  );
}
