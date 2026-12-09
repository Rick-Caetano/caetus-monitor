import Link from "next/link";
import { ChevronRight, KeyRound, LogOut } from "lucide-react";
import FormDestinos from "@/components/FormDestinos";
import { dono, sql } from "@/lib/db";
import { sair } from "../../entrar/acoes";

export default async function Ajustes() {
  const eu = await dono();
  const [cofre] = (await sql`
    select count(*) filter (where ativo) as ativas,
           count(*) filter (where ativo and falhas >= 3) as com_erro
    from chaves`) as { ativas: string; com_erro: string }[];
  return (
    <>
      <div className="cabeca">
        <div>
          <h1>Ajustes</h1>
          <p>Os serviços são conferidos toda segunda de manhã.</p>
        </div>
      </div>
      <FormDestinos emails={eu.emails_destino} padrao={eu.email} />
      <Link className="cartao link-ajuste" href="/ajustes/chaves" style={{ marginTop: 24 }}>
        <KeyRound size={22} aria-hidden />
        <div>
          <strong>Chaves e contas</strong>
          <span>
            {cofre.ativas} ativa{cofre.ativas === "1" ? "" : "s"}
            {Number(cofre.com_erro) ? ` · ${cofre.com_erro} com erro` : ""}
          </span>
        </div>
        <ChevronRight size={20} aria-hidden />
      </Link>
      <form action={sair} style={{ marginTop: 36 }}>
        <button className="botao secundario cheio">
          <LogOut size={20} aria-hidden /> Sair
        </button>
      </form>
    </>
  );
}
