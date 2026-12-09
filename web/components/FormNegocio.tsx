"use client";

import { useActionState } from "react";
import { Trash2 } from "lucide-react";
import { removerNegocio, salvarNegocio } from "@/app/(painel)/negocios/acoes";
import { MERCADOS, TIPOS, type Mercado, type TipoCard } from "@/lib/negocios";

export type NegocioEditavel = {
  id?: string;
  tipo: TipoCard;
  nome: string;
  descricao: string | null;
  mercado: Mercado;
  dependencias: string | null;
  radar_id: string | null;
};

export default function FormNegocio({ card, radares }: {
  card: NegocioEditavel;
  radares: { id: string; nome: string }[];
}) {
  const [erro, acao, salvando] = useActionState(salvarNegocio, null);
  return (
    <>
      <form action={acao} className="form">
        {card.id ? <input type="hidden" name="id" value={card.id} /> : null}

        <div className="campo">
          <span id="rotulo-tipo">Tipo</span>
          <div className="opcoes" role="radiogroup" aria-labelledby="rotulo-tipo">
            {TIPOS.map((t) => (
              <label key={t.valor}>
                <input type="radio" name="tipo" value={t.valor} defaultChecked={card.tipo === t.valor} required />
                {t.rotulo}
              </label>
            ))}
          </div>
        </div>

        <label className="campo">
          <span>Nome</span>
          <input type="text" name="nome" required defaultValue={card.nome} placeholder="Vale, Caetus Systems, Petróleo…" />
        </label>

        <label className="campo">
          <span>Como funciona ou o que você tem</span>
          <textarea name="descricao" required defaultValue={card.descricao ?? ""}
            placeholder={TIPOS.find((t) => t.valor === card.tipo)?.exemplo} />
          <small>A IA usa este texto para ligar cada fenômeno ao card.</small>
        </label>

        <div className="campo">
          <span id="rotulo-mercado">Mercado</span>
          <div className="opcoes" role="radiogroup" aria-labelledby="rotulo-mercado">
            {MERCADOS.map((m) => (
              <label key={m.valor}>
                <input type="radio" name="mercado" value={m.valor} defaultChecked={card.mercado === m.valor} required />
                {m.rotulo}
              </label>
            ))}
          </div>
        </div>

        <label className="campo">
          <span>Do que depende</span>
          <textarea name="dependencias" defaultValue={card.dependencias ?? ""}
            placeholder="Deixe em branco: a IA escreve na próxima rodada e você corrige." />
          <small>Insumos, fornecedores, moeda, clientes, países. É por aqui que a IA acha o caminho até você.</small>
        </label>

        <label className="campo">
          <span>Ligado ao radar</span>
          <select name="radar_id" defaultValue={card.radar_id ?? ""}>
            <option value="">Nenhum</option>
            {radares.map((r) => (
              <option key={r.id} value={r.id}>{r.nome}</option>
            ))}
          </select>
        </label>

        {erro ? <p className="erro" role="alert">{erro}</p> : null}
        <button className="botao cheio" disabled={salvando}>{salvando ? "Salvando…" : "Salvar card"}</button>
      </form>

      {card.id ? (
        <form action={removerNegocio} style={{ marginTop: 12 }}
          onSubmit={(e) => { if (!confirm(`Remover o card "${card.nome}"?`)) e.preventDefault(); }}>
          <input type="hidden" name="id" value={card.id} />
          <button className="botao cheio perigo">
            <Trash2 size={20} aria-hidden /> Remover card
          </button>
        </form>
      ) : null}
    </>
  );
}
