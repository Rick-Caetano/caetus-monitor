"use client";

import Link from "next/link";
import { Sparkles } from "lucide-react";
import { useActionState, useState } from "react";
import { salvarRadar, sugerirRadar, type TipoRadar } from "@/app/(painel)/radar/acoes";
import type { FonteSugerida, SugestaoRadar } from "@/lib/sugestao";

export type RadarEditavel = {
  id?: string;
  nome: string;
  url?: string | null;
  o_que_me_afeta: string | null;
  palavras_chave: string[];
  ativos: string[];
  projetos: string[];
  critico: boolean;
};

type ResultadoIA = { sugestao: SugestaoRadar; provedor: "Groq" | "Gemini" };

function CampoSugestao({ campo, valor, atual, usar }: { campo: string; valor?: string; atual: string; usar: () => void }) {
  if (!valor || valor.trim() === atual.trim()) return null;
  return (
    <div className="ia-campo-sugestao">
      <span><strong>Sugestão</strong> {valor}</span>
      <button type="button" className="botao secundario" aria-label={`Usar sugestão para ${campo}`} onClick={usar}>Usar</button>
    </div>
  );
}

export default function FormRadar({ tipo, radar }: { tipo: TipoRadar; radar?: RadarEditavel }) {
  const [erro, acao, salvando] = useActionState(salvarRadar, null);
  const [nome, setNome] = useState(radar?.nome ?? "");
  const [url, setUrl] = useState(radar?.url ?? "");
  const [palavrasChave, setPalavrasChave] = useState(radar?.palavras_chave.join(", ") ?? "");
  const [ativos, setAtivos] = useState(radar?.ativos.join(", ") ?? "");
  const [oQueMeAfeta, setOQueMeAfeta] = useState(radar?.o_que_me_afeta ?? "");
  const [buscando, setBuscando] = useState(false);
  const [erroIA, setErroIA] = useState<string | null>(null);
  const [resultadoIA, setResultadoIA] = useState<ResultadoIA | null>(null);
  const [fontesSelecionadas, setFontesSelecionadas] = useState<FonteSugerida[]>([]);

  const fontesSugeridas = resultadoIA?.sugestao.fontes_extra?.slice(0, 4) ?? [];

  async function procurarComIA() {
    if (!nome.trim() || buscando) return;
    setBuscando(true);
    setErroIA(null);
    setResultadoIA(null);
    setFontesSelecionadas([]);

    const descricao = tipo === "servico"
      ? oQueMeAfeta
      : [palavrasChave && `Palavras-chave: ${palavrasChave}`, ativos && `Ativos: ${ativos}`]
        .filter(Boolean)
        .join("\n");

    try {
      const resposta = await sugerirRadar(tipo, nome, descricao);
      if (!resposta.ok) {
        setErroIA(resposta.erro);
        return;
      }

      const sugestao = resposta.sugestao;
      setResultadoIA({ sugestao, provedor: resposta.provedor });
      if (!nome.trim() && sugestao.nome) setNome(sugestao.nome);
      if (tipo === "servico") {
        if (!url.trim() && sugestao.url) setUrl(sugestao.url);
        if (!oQueMeAfeta.trim() && sugestao.o_que_me_afeta) setOQueMeAfeta(sugestao.o_que_me_afeta);
        setFontesSelecionadas(sugestao.fontes_extra?.slice(0, 4) ?? []);
      } else {
        if (!palavrasChave.trim() && sugestao.palavras_chave) setPalavrasChave(sugestao.palavras_chave.join(", "));
        if (!ativos.trim() && sugestao.ativos) setAtivos(sugestao.ativos.join(", "));
      }
    } catch {
      setErroIA("Nenhuma IA respondeu agora. Tente de novo em um minuto.");
    } finally {
      setBuscando(false);
    }
  }

  function alternarFonte(fonte: FonteSugerida, marcada: boolean) {
    setFontesSelecionadas((atuais) => {
      const existe = (item: FonteSugerida) => item.tipo === fonte.tipo && item.endereco === fonte.endereco;
      return marcada
        ? atuais.some(existe) ? atuais : [...atuais, fonte]
        : atuais.filter((item) => !existe(item));
    });
  }

  return (
    <form action={acao} className="form">
      <input type="hidden" name="tipo" value={tipo} />
      <input type="hidden" name="fontes_extra" value={JSON.stringify(fontesSelecionadas.map(({ tipo: tipoFonte, endereco }) => ({ tipo: tipoFonte, endereco })))} />
      {radar?.id ? <input type="hidden" name="id" value={radar.id} /> : null}

      <div className="campo">
        <label htmlFor="radar-nome">Nome</label>
        <input id="radar-nome" type="text" name="nome" required value={nome} onChange={(e) => setNome(e.target.value)}
          placeholder={tipo === "servico" ? "google-gemini" : tipo === "interesse" ? "Petróleo" : "Guerra Irã–Israel"} />
        {tipo === "servico" ? <small>Vira um identificador curto, sem acento nem espaço.</small> : null}
        <CampoSugestao campo="Nome" valor={resultadoIA?.sugestao.nome} atual={nome} usar={() => setNome(resultadoIA?.sugestao.nome ?? nome)} />
      </div>

      <div className="ia-controle">
        <button type="button" className="botao secundario ia-procurar" disabled={!nome.trim() || buscando} onClick={procurarComIA}>
          <Sparkles size={19} aria-hidden="true" />
          {buscando ? "Procurando…" : "Procurar com IA"}
        </button>
        <small>A busca preenche o formulário; você confere antes de salvar.</small>
        {erroIA ? <p className="erro" role="alert">{erroIA}</p> : null}
        {resultadoIA ? <p className="ia-origem" role="status">Sugestão do {resultadoIA.provedor}</p> : null}
      </div>

      {tipo === "servico" ? (
        <div className="campo">
          <label htmlFor="radar-url">Página de preços ou limites</label>
          <input id="radar-url" type="url" name="url" required inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)}
            placeholder="https://ai.google.dev/gemini-api/docs/pricing" />
          <small>O monitor compara essa página toda semana.</small>
          <CampoSugestao campo="Página de preços ou limites" valor={resultadoIA?.sugestao.url} atual={url} usar={() => setUrl(resultadoIA?.sugestao.url ?? url)} />
        </div>
      ) : (
        <>
          <div className="campo">
            <label htmlFor="radar-palavras">Palavras-chave</label>
            <input id="radar-palavras" type="text" name="palavras_chave" required value={palavrasChave} onChange={(e) => setPalavrasChave(e.target.value)}
              placeholder="petróleo, Brent, OPEP, Ormuz" />
            <small>Separe por vírgula. Em português e inglês pega mais notícia.</small>
            <CampoSugestao campo="Palavras-chave" valor={resultadoIA?.sugestao.palavras_chave?.join(", ")} atual={palavrasChave}
              usar={() => setPalavrasChave(resultadoIA?.sugestao.palavras_chave?.join(", ") ?? palavrasChave)} />
          </div>
          <div className="campo">
            <label htmlFor="radar-ativos">Ativos ligados</label>
            <input id="radar-ativos" type="text" name="ativos" value={ativos} onChange={(e) => setAtivos(e.target.value)} placeholder="PETR4, BRENT" />
            <CampoSugestao campo="Ativos ligados" valor={resultadoIA?.sugestao.ativos?.join(", ")} atual={ativos}
              usar={() => setAtivos(resultadoIA?.sugestao.ativos?.join(", ") ?? ativos)} />
          </div>
        </>
      )}

      {tipo === "servico" ? (
        <>
          <div className="campo">
            <label htmlFor="radar-afeta">O que me afeta</label>
            <textarea id="radar-afeta" name="o_que_me_afeta" value={oQueMeAfeta} onChange={(e) => setOQueMeAfeta(e.target.value)}
              placeholder="Ex.: uso o plano grátis no bot da CELD; me afeta corte de cota ou fim do grátis." />
            <small>A IA usa este texto para dizer o que afeta você em cada mudança.</small>
            <CampoSugestao campo="O que me afeta" valor={resultadoIA?.sugestao.o_que_me_afeta} atual={oQueMeAfeta}
              usar={() => setOQueMeAfeta(resultadoIA?.sugestao.o_que_me_afeta ?? oQueMeAfeta)} />
          </div>

          {fontesSugeridas.length ? (
            <section className="ia-fontes" aria-label="Fontes extras sugeridas">
              <strong>Fontes extras</strong>
              {fontesSugeridas.map((fonte) => {
                const marcada = fontesSelecionadas.some((item) => item.tipo === fonte.tipo && item.endereco === fonte.endereco);
                return (
                  <label className="ia-fonte" key={`${fonte.tipo}:${fonte.endereco}`}>
                    <input type="checkbox" checked={marcada} onChange={(e) => alternarFonte(fonte, e.target.checked)} />
                    <span><strong>{fonte.motivo}</strong><small>{fonte.endereco}</small></span>
                  </label>
                );
              })}
            </section>
          ) : null}
        </>
      ) : (
        <p className="apoio">
          O que este tema muda para você fica nos cards de <Link href="/negocios">Meus negócios</Link>, ligados a este radar.
        </p>
      )}

      <label className="campo">
        <span>Projetos</span>
        <input type="text" name="projetos" defaultValue={radar?.projetos.join(", ")} placeholder="bot-celd, matricula-virtual" />
      </label>

      {tipo === "servico" ? (
        <label className="chave">
          <input type="checkbox" name="critico" defaultChecked={radar?.critico} />
          Crítico: se piorar, quebra algo em produção
        </label>
      ) : null}

      {erro ? <p className="erro" role="alert">{erro}</p> : null}
      <button className="botao cheio" disabled={salvando}>{salvando ? "Salvando…" : "Salvar radar"}</button>
    </form>
  );
}
