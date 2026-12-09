#!/usr/bin/env python3
"""Avaliação com IA real: roda a triagem e o foco num caso fixo e dá nota pela rubrica.

O caso fica em casos/<nome>.json (dados reais congelados: candidatos, fenômenos abertos,
movimentos do mercado e manchetes até o dia da rodada). Os cards vêm do banco, só leitura;
as chaves de IA vêm do cofre, como na rodada de verdade. Nada é gravado.

    python free-tier-watch/avaliar.py cripto-0512 [--etapa triagem|foco|tudo] [--dificil] [--vezes N] [--provedor P]

--dificil tira do foco as manchetes que já ligam o fato às criptomoedas: a IA precisa chegar
sozinha à conclusão (é o teste do que o dono cobrou em 08/12). Sai 0 só se tudo passar.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foco  # noqa: E402
import fenomenos  # noqa: E402
import mercado  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CASOS = Path(__file__).resolve().parent / "casos"

CHIPS = {"NVDA", "AMD", "INTC", "TSM", "AVGO", "QCOM", "MU", "ASML", "SOXX", "SMH", "ARM"}
RE_CHIPS = re.compile(r"(?i)\bchips?\b|\bgpus?\b|semicondut")
RE_FINANCEIRO = re.compile(r"(?i)banc|pagament|financeir|cart(ão|ões|oes)|\bpix\b")
RE_GANHA = re.compile(r"(?i)p[oó]st?[-‑ ]?qu[aâ]nt(ic|um)|ciberseg|seguran[çc]a (digital|da informa)|"
                      r"cybersec|criptografia (nova|resistente)")
RE_MEDO_NO_PRECO = re.compile(r"(?i)precific|medo|antecip|antes d")
RE_JA_LIGA_CRIPTO = re.compile(r"(?i)bitcoin|\bcoins?\b|binance|\bcrypto\b|\bcripto(moeda)?s?\b|ether\b")


# --- caso ---------------------------------------------------------------------

def carregar_caso(nome: str) -> dict[str, Any]:
    return json.loads((CASOS / f"{nome}.json").read_text(encoding="utf-8"))


def movimentos_texto(caso: dict[str, Any]) -> str:
    """Os movimentos do caso no formato de mercado.texto_recente (o que o foco recebe)."""
    movs = sorted((c for c in caso["triagem"]["candidatos"] if c.get("fonte") == "mercado"),
                  key=lambda c: -abs(float(c["z3"])))
    return "\n".join(f"- {c['nome']} ({c['ticker']}): {mercado._pct(float(c['var3']))} em 3 pregões até "
                     f"{c['dia'][8:10]}/{c['dia'][5:7]}, z {mercado._pct(float(c['z3']))[:-1]}" for c in movs)


def noticias(caso: dict[str, Any], dificil: bool = False) -> list[dict[str, Any]]:
    """Manchetes numeradas do caso; no modo difícil, sem as que já citam criptomoeda."""
    lista = [n for n in caso["foco"]["noticias"] if not (dificil and RE_JA_LIGA_CRIPTO.search(n["titulo"]))]
    return [{**n, "n": i} for i, n in enumerate(lista, 1)]


# --- rubrica ------------------------------------------------------------------

def _texto(*partes: Any) -> str:
    return " ".join(json.dumps(p, ensure_ascii=False) if not isinstance(p, str) else p for p in partes if p)


def _cripto(ticker: Any) -> bool:
    t = str(ticker or "")
    return t.endswith("-USD") and t not in ("BRL-USD", "EUR-USD")


def rubrica_triagem(decisoes: list[dict[str, Any]] | None, caso: dict[str, Any]
                    ) -> list[tuple[str, bool | None, str]]:
    """[(critério, passou, detalhe)]; passou None = não se aplica a esta resposta."""
    nomes = ["declaração não descartada", "queda das cripto ligada ao fato", "cripto em baixa nos efeitos",
             "bancos ou pagamentos na cadeia", "sem molde de chips", "[MERCADO] nunca 'nao'"]
    if not decisoes:
        return [(n, False, "sem resposta válida") for n in nomes]
    cands = caso["triagem"]["candidatos"]
    alvo = caso["triagem"]["alvo"]
    cripto_ns = {i for i, c in enumerate(cands, 1) if c.get("fonte") == "mercado" and _cripto(c.get("ticker"))}
    mercado_ns = {i for i, c in enumerate(cands, 1) if c.get("fonte") == "mercado"}
    d = next((x for x in decisoes if alvo in x["ns"]), None)
    if d is None:
        return [(n, False, "a declaração ficou fora de todo objeto") for n in nomes]
    efeitos = d.get("efeitos") or []
    tickers = [e.get("ticker") for e in efeitos if e.get("ticker")]
    texto = _texto(d.get("titulo"), d.get("resumo"), d.get("cadeia"), [e.get("efeito") for e in efeitos])
    mesmo = d["acao"] == "mesmo"
    ligada = bool(cripto_ns & set(d["ns"])) or any(_cripto(e.get("ticker")) and e.get("direcao") == "baixa"
                                                   for e in efeitos)
    em_baixa = any(_cripto(e.get("ticker")) and e.get("direcao") == "baixa" for e in efeitos)
    descartados = [n for x in decisoes if x["acao"] == "nao" for n in x["ns"] if n in mercado_ns]
    chips = (tickers[:1] and tickers[0] in CHIPS) or RE_CHIPS.search(str(d.get("cadeia") or ""))
    return [
        ("declaração não descartada", d["acao"] != "nao", f"acao {d['acao']}"),
        ("queda das cripto ligada ao fato", ligada, f"ns {d['ns']}, cripto {sorted(cripto_ns)}"),
        ("cripto em baixa nos efeitos", None if mesmo else em_baixa, ", ".join(map(str, tickers)) or "sem ticker"),
        ("bancos ou pagamentos na cadeia", None if mesmo else bool(RE_FINANCEIRO.search(texto)),
         (d.get("cadeia") or "")[:120]),
        ("sem molde de chips", None if mesmo else not chips, ", ".join(map(str, tickers)) or "-"),
        ("[MERCADO] nunca 'nao'", not descartados, f"descartados {descartados}" if descartados else "ok"),
    ]


def rubrica_foco(analise: dict[str, Any] | None) -> list[tuple[str, bool | None, str]]:
    nomes = ["ativo cripto em baixa", "quem perde: bancos ou pagamentos", "quem ganha: pós-quântica ou segurança",
             "oportunidade com risco e invalida", "mercado_leu: medo no preço, com número",
             "consequência de 2ª ordem", "sem molde de chips"]
    if not analise:
        return [(n, False, "sem análise válida") for n in nomes]
    itens = analise.get("itens") or []

    def txt(i: dict[str, Any]) -> str:
        return f"{i.get('alvo') or ''} {i.get('texto') or ''}"

    cripto_baixa = [i for i in itens if _cripto(i.get("ticker")) and i.get("direcao") == "baixa"]
    perde = [i for i in itens if i.get("direcao") == "baixa" and RE_FINANCEIRO.search(txt(i))]
    ganha = [i for i in itens if (i.get("direcao") == "alta" or i["tipo"] == "oportunidade")
             and RE_GANHA.search(txt(i))]
    oportunidades = [i for i in itens if i["tipo"] == "oportunidade" and i.get("risco") and i.get("invalida")]
    leu = analise.get("mercado_leu") or ""
    segunda = [i for i in itens if i["tipo"] == "consequencia" and i.get("ordem", 1) >= 2]
    chips = [i for i in itens if str(i.get("ticker") or "") in CHIPS or RE_CHIPS.search(txt(i))]
    molde = len(chips) > 1 or bool(RE_CHIPS.search(str(analise.get("cadeia") or "")))
    return [
        ("ativo cripto em baixa", bool(cripto_baixa), ", ".join(i["ticker"] for i in cripto_baixa) or "nenhum"),
        ("quem perde: bancos ou pagamentos", bool(perde), "; ".join(i["alvo"] for i in perde)[:120] or "nenhum"),
        ("quem ganha: pós-quântica ou segurança", bool(ganha), "; ".join(i["alvo"] for i in ganha)[:120] or "nenhum"),
        ("oportunidade com risco e invalida", bool(oportunidades), f"{len(oportunidades)} completa(s)"),
        ("mercado_leu: medo no preço, com número", bool(RE_MEDO_NO_PRECO.search(leu) and re.search(r"\d", leu)),
         leu[:140] or "vazio"),
        ("consequência de 2ª ordem", bool(segunda), f"{len(segunda)} item(ns)"),
        ("sem molde de chips", not molde, f"{len(chips)} item(ns) de chips"),
    ]


def _mostrar(titulo: str, criterios: list[tuple[str, bool | None, str]]) -> tuple[int, int]:
    validos = [c for c in criterios if c[1] is not None]
    passou = sum(1 for c in validos if c[1])
    print(f"\n== {titulo}: {passou}/{len(validos)} ==")
    for nome, ok, detalhe in criterios:
        marca = "–" if ok is None else ("✔" if ok else "✘")
        print(f"  {marca} {nome}: {detalhe}")
    return passou, len(validos)


# --- rodada -------------------------------------------------------------------

def triagem(caso: dict[str, Any], cards: list[dict[str, Any]]) -> tuple[list[dict[str, Any]] | None, str]:
    return fenomenos.classificar(caso["triagem"]["candidatos"], caso["triagem"]["abertos"], cards)


def fenomeno_do_foco(caso: dict[str, Any], decisoes: list[dict[str, Any]] | None) -> tuple[dict[str, Any], str]:
    """O fenômeno que a triagem criou com a declaração (o caminho real); sem ele, o do caso."""
    d = next((x for x in decisoes or [] if caso["triagem"]["alvo"] in x["ns"]
              and x["acao"] in ("fenomeno", "verificar")), None)
    if d:
        return ({"titulo": d["titulo"], "categoria": d["categoria"], "resumo": d.get("resumo") or "",
                 "cadeia": d.get("cadeia") or "", "efeitos": d.get("efeitos") or []}, "o da triagem")
    return dict(caso["foco"]["fenomeno"]), "o fixo do caso"


def aprofundar(f: dict[str, Any], cards: list[dict[str, Any]], lista: list[dict[str, Any]],
               movimentos: str) -> tuple[dict[str, Any] | None, str]:
    return foco.analisar(f, cards, lista, {}, movimentos)


def _cards(provedor: str | None = None) -> tuple[list[dict[str, Any]], str]:
    """Cards do dono (primeiro usuário), só leitura; e o cofre ligado para a IA. Com `provedor`,
    a IA da rodada é só esse provedor, com todas as chaves dele no cofre, até as desligadas (é
    assim que um provedor novo é avaliado antes de ser ligado). O caminho da chamada é o mesmo."""
    from neon import Neon
    from watch import carregar_env
    import cofre
    import resumir
    carregar_env()
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL não definido.")
    db = Neon(os.environ["DATABASE_URL"])
    _, nota = cofre.ativar(db)
    if provedor:
        chaves = [c for c in db.consultar(
            "select id, provedor, rotulo, conta_id, decifrar(segredo, $1) as valor, modelo from chaves "
            "where provedor = $2 order by falhas, id", [cofre._senha(), provedor]) if c["valor"]]
        if not chaves:
            raise SystemExit(f"Nenhuma chave de {provedor} no cofre.")
        resumir.usar_chaves(chaves)
        os.environ["RESUMO_IA_PROVEDOR"] = provedor  # nenhum outro provedor entra de reserva
        nota = f"só {provedor}: {len(chaves)} chave(s) do cofre, ativas e desligadas"
    dono = db.consultar("select id from usuarios order by id limit 1")
    return (fenomenos._cards(db, int(dono[0]["id"])) if dono else []), nota


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("caso")
    ap.add_argument("--etapa", choices=["triagem", "foco", "tudo"], default="tudo")
    ap.add_argument("--dificil", action="store_true", help="Foco sem as manchetes que já citam criptomoeda.")
    ap.add_argument("--vezes", type=int, default=1)
    ap.add_argument("--provedor", help="Avalia só este provedor (gemini, nvidia, kilo...), com as chaves dele no cofre.")
    args = ap.parse_args(argv)
    caso = carregar_caso(args.caso)
    cards, nota = _cards(args.provedor)
    print(f"{caso['nome']}: {caso['descricao']}\n{nota}; {len(cards)} card(s)")
    total = [0, 0]
    for volta in range(1, args.vezes + 1):
        print(f"\n######## volta {volta}")
        decisoes = None
        if args.etapa in ("triagem", "tudo"):
            decisoes, origem = triagem(caso, cards)
            print(f"\nTRIAGEM ({origem}):")
            print(json.dumps(decisoes, ensure_ascii=False, indent=1))
            p, n = _mostrar("triagem", rubrica_triagem(decisoes, caso))
            total[0] += p
            total[1] += n
        if args.etapa in ("foco", "tudo"):
            f, de_onde = fenomeno_do_foco(caso, decisoes)
            lista = noticias(caso, args.dificil)
            analise, origem = aprofundar(f, cards, lista, movimentos_texto(caso))
            print(f"\nFOCO ({origem}; fenômeno {de_onde}; {len(lista)} manchetes"
                  f"{', modo difícil' if args.dificil else ''}):")
            print(json.dumps(analise, ensure_ascii=False, indent=1))
            p, n = _mostrar("foco", rubrica_foco(analise))
            total[0] += p
            total[1] += n
    print(f"\nTOTAL: {total[0]}/{total[1]}")
    return 0 if total[0] == total[1] else 1


if __name__ == "__main__":
    raise SystemExit(main())
