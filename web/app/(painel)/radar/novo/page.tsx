import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import FormRadar from "@/components/FormRadar";
import type { TipoRadar } from "../acoes";

const TITULO: Record<TipoRadar, string> = {
  servico: "Vigiar um serviço",
  interesse: "Vigiar um tema",
  evento: "Acompanhar um evento",
};

export default async function NovoRadar(props: PageProps<"/radar/novo">) {
  const sp = await props.searchParams;
  const tipo = (["servico", "interesse", "evento"].includes(String(sp.tipo)) ? sp.tipo : "servico") as TipoRadar;
  return (
    <>
      <Link className="botao secundario" href={`/radar?tipo=${tipo}`} aria-label="Voltar ao radar" style={{ minWidth: 52, padding: 0 }}>
        <ArrowLeft size={22} aria-hidden />
      </Link>
      <div className="cabeca">
        <h1>{TITULO[tipo]}</h1>
      </div>
      <FormRadar tipo={tipo} />
    </>
  );
}
