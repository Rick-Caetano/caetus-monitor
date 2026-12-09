import Link from "next/link";
import { ArrowLeft, Plus, Power, RefreshCw, Trash2, X } from "lucide-react";
import FormChaves from "@/components/FormChaves";
import FormConta from "@/components/FormConta";
import Marca from "@/components/Marca";
import SelectConta from "@/components/SelectConta";
import { dono, sql } from "@/lib/db";
import { FUNCOES, IA_ORDEM, SO_COTAS, rotulo } from "@/lib/chaves";
import { quando } from "@/lib/formato";
import { alternarChave, removerChave, removerConta, testarChave } from "./acoes";

type Chave = {
  id: string; provedor: string; rotulo: string | null; final: string; ativo: boolean; falhas: number;
  ultimo_ok_em: string | null; ultimo_erro_em: string | null; ultimo_erro: string | null;
};
type Nivel = "ok" | "atencao" | "erro" | "nova";

function saude(c: Chave): { nivel: Nivel; texto: string } {
  if (!c.ativo) return { nivel: "nova", texto: "Desligada" };
  const erroDepois = c.ultimo_erro_em && (!c.ultimo_ok_em || c.ultimo_erro_em > c.ultimo_ok_em);
  if (erroDepois) return { nivel: c.falhas >= 3 ? "erro" : "atencao", texto: `Erro ${quando(c.ultimo_erro_em)}: ${c.ultimo_erro}` };
  if (c.ultimo_ok_em) return { nivel: "ok", texto: `Funcionou ${quando(c.ultimo_ok_em)}` };
  if (c.provedor === "healthchecks") return { nivel: "nova", texto: "Não testada: um teste contaria como ping" };
  return { nivel: "nova", texto: "Ainda não usada" };
}

// O serviço está bem quando ao menos uma chave ligada responde; sem chave ligada, falta.
function situacao(daqui: Chave[], semChave?: string): { nivel: Nivel; texto: string } {
  const ligadas = daqui.filter((c) => c.ativo);
  if (!ligadas.length) return { nivel: semChave ? "atencao" : "erro", texto: semChave ?? "Falta a chave" };
  const saudes = ligadas.map(saude);
  return saudes.find((x) => x.nivel === "ok") ?? saudes.find((x) => x.nivel === "nova") ?? saudes[0];
}

function Adicionar({ provedor }: { provedor: string }) {
  return (
    <Link className="botao secundario" href={`?servico=${provedor}#guardar`} scroll={false}>
      <Plus size={18} aria-hidden /> Adicionar
    </Link>
  );
}

function Chaves({ lista, contas }: { lista: Chave[]; contas: string[] }) {
  return (
    <ul className="chaves-do-servico">
      {lista.map((c) => {
        const s = saude(c);
        return (
          <li key={c.id} data-nivel={s.nivel}>
            <div className="chave-linha">
              <code>…{c.final}</code>
              <SelectConta id={c.id} final={c.final} atual={c.rotulo} contas={contas} />
              <div className="chave-botoes">
                <form action={testarChave}>
                  <input type="hidden" name="id" value={c.id} />
                  <button className="icone" aria-label={`Testar a chave …${c.final}`} title="Testar"><RefreshCw size={18} aria-hidden /></button>
                </form>
                <form action={alternarChave}>
                  <input type="hidden" name="id" value={c.id} />
                  <button className="icone" aria-label={`${c.ativo ? "Desligar" : "Religar"} a chave …${c.final}`}
                    title={c.ativo ? "Desligar" : "Religar"}><Power size={18} aria-hidden /></button>
                </form>
                <form action={removerChave}>
                  <input type="hidden" name="id" value={c.id} />
                  <button className="icone perigo" aria-label={`Remover a chave …${c.final}`} title="Remover"><Trash2 size={18} aria-hidden /></button>
                </form>
              </div>
            </div>
            <small>{s.texto}</small>
          </li>
        );
      })}
    </ul>
  );
}

// IA e vigia de cotas: grade solta de marcas; tocar abre as chaves daquele serviço.
function Grade({ itens, chaves, contas, aberto }: {
  itens: { provedor: string; nota?: string }[]; chaves: Chave[]; contas: string[]; aberto?: string;
}) {
  return (
    <ul className="grade-servicos">
      {itens.map(({ provedor, nota }) => {
        const lista = chaves.filter((c) => c.provedor === provedor);
        const s = situacao(lista);
        const conta = lista.length ? `${lista.length} chave${lista.length > 1 ? "s" : ""}` : "Sem chave";
        return (
          <li key={provedor} data-nivel={lista.length ? s.nivel : "vazio"}>
            <details open={aberto === provedor || undefined}>
              <summary>
                <Marca provedor={provedor} tamanho={36} />
                <span className="grade-nome">
                  <strong>{rotulo(provedor)}</strong>
                  <small>{nota ? `${nota}, ${conta.toLowerCase()}` : conta}</small>
                </span>
                <span className="luz" aria-hidden />
              </summary>
              {lista.length ? <Chaves lista={lista} contas={contas} /> : <div className="servico-falta"><Adicionar provedor={provedor} /></div>}
            </details>
          </li>
        );
      })}
    </ul>
  );
}

// O valor da chave nunca sai do banco para a tela: só o serviço, a conta e os 4 últimos caracteres.
export default async function PaginaChaves({ searchParams }: { searchParams: Promise<{ servico?: string }> }) {
  await dono();
  const { servico } = await searchParams;
  const chaves = (await sql`
    select id, provedor, rotulo, final, ativo, falhas, ultimo_ok_em, ultimo_erro_em, ultimo_erro
    from chaves order by ativo desc, falhas, id`) as Chave[];
  const salvas = (await sql`select nome from contas order by lower(nome)`) as { nome: string }[];
  const contas = [...new Set([...salvas.map((c) => c.nome), ...chaves.flatMap((c) => c.rotulo ?? [])])];
  const semConta = chaves.filter((c) => !c.rotulo).length;

  return (
    <>
      <div className="cabeca">
        <div>
          <Link className="marca" href="/ajustes"><ArrowLeft size={16} aria-hidden /> Ajustes</Link>
          <h1>Chaves</h1>
          <p>Ficam cifradas. Quando uma falha, a próxima do mesmo serviço assume.</p>
        </div>
      </div>

      <section aria-labelledby="t-contas" className="contas">
        <h2 id="t-contas" className="secao">Contas</h2>
        {contas.length ? (
          <ul>
            {contas.map((nome) => {
              const n = chaves.filter((c) => c.rotulo === nome).length;
              return (
                <li key={nome}>
                  <span>{nome}</span>
                  <small>{n} chave{n === 1 ? "" : "s"}</small>
                  {n ? null : (
                    <form action={removerConta}>
                      <input type="hidden" name="nome" value={nome} />
                      <button className="icone" aria-label={`Apagar a conta ${nome}`} title="Apagar"><X size={16} aria-hidden /></button>
                    </form>
                  )}
                </li>
              );
            })}
          </ul>
        ) : null}
        <FormConta />
        {semConta ? <p className="apoio">{semConta} chave{semConta === 1 ? "" : "s"} sem conta: escolha na lista de cada uma.</p> : null}
      </section>

      <section aria-labelledby="t-essenciais">
        <h2 id="t-essenciais" className="secao">Para o sistema funcionar</h2>
        <div className="painel-funcoes">
          {FUNCOES.map((f) => (
            <section key={f.titulo} className="funcao" aria-label={f.titulo}>
              <h3>{f.titulo}</h3>
              {f.servicos.map((e) => {
                const lista = chaves.filter((c) => c.provedor === e.provedor);
                const s = situacao(lista, e.semChave);
                return (
                  <article key={e.provedor} className="servico" data-nivel={s.nivel}>
                    <div className="servico-topo">
                      <Marca provedor={e.provedor} />
                      <div>
                        <strong>{rotulo(e.provedor)}</strong>
                        <span>{e.papel}</span>
                      </div>
                      <span className="luz" role="img" aria-label={s.nivel === "ok" ? "Funcionando" : s.texto} />
                    </div>
                    {lista.length ? <Chaves lista={lista} contas={contas} /> : (
                      <div className="servico-falta"><small>{s.texto}</small><Adicionar provedor={e.provedor} /></div>
                    )}
                  </article>
                );
              })}
            </section>
          ))}
        </div>
      </section>

      <section aria-labelledby="t-ia">
        <h2 id="t-ia" className="secao">IA</h2>
        <p className="apoio">Só plano grátis. A rodada tenta nesta ordem e pula a que falhar.</p>
        <Grade itens={IA_ORDEM} chaves={chaves} contas={contas} aberto={servico} />
      </section>

      <section aria-labelledby="t-cotas">
        <h2 id="t-cotas" className="secao">Vigia de cotas</h2>
        <p className="apoio">Só conferem quanto da cota grátis desses serviços já foi usado.</p>
        <Grade itens={SO_COTAS.map((provedor) => ({ provedor }))} chaves={chaves} contas={contas} aberto={servico} />
      </section>

      <section aria-labelledby="t-guardar">
        <h2 id="t-guardar" className="secao">Guardar chave</h2>
        <FormChaves key={servico ?? ""} contas={contas} servico={servico ?? ""} />
      </section>
    </>
  );
}
