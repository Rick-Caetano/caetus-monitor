#!/usr/bin/env python3
"""Leitura do mercado, 2 vezes por dia (docs/PLANO-F5-ANALISTA.md §1).

Lê no Yahoo Finance os termômetros do mercado, os setores dos cards e todo ticker citado por um
fenômeno aberto. Para cada um mede o movimento de 3 pregões contra a volatilidade dos 30 anteriores
(z-score). Movimento anormal vira sinal da fonte `mercado`, que a rodada de fenômenos usa como prova
(o mercado já está precificando) ou como candidato (algo grande mexeu e ninguém sabe por quê). Sem IA.

    python free-tier-watch/mercado.py [--seco]

Horários (decisão do dono, 08/12): 12h30 e 16h30 de Brasília nos dias úteis (1 a 2 h depois da
abertura e pouco antes do fechamento) e 12h30 no fim de semana, só cripto.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import sys
import urllib.parse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sinais  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

Z_ANORMAL = 2.5      # desvios da volatilidade de 30 dias
VAR_MINIMA = 3.0     # % em 3 pregões; abaixo disso não grita, mesmo com z alto (ativo parado)
JANELA = 30          # pregões usados para medir a volatilidade
PASSOS = 3           # pregões do movimento medido

NAVEGADOR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"}


@dataclass(frozen=True)
class Ativo:
    ticker: str
    nome: str
    mercado: str  # BR, US ou global
    cripto: bool = False


# Termômetros do mercado e um representante de cada setor dos cards do dono (ações por setor, não
# carteira). Ticker que o Yahoo parar de servir aparece no relato como falha de leitura.
LISTA: tuple[Ativo, ...] = (
    Ativo("^BVSP", "Ibovespa", "BR"),
    Ativo("^GSPC", "S&P 500", "US"),
    Ativo("^IXIC", "Nasdaq", "US"),
    Ativo("^VIX", "VIX (medo na bolsa dos EUA)", "US"),
    Ativo("BRL=X", "Dólar em reais", "BR"),
    Ativo("^TNX", "Juros de 10 anos dos EUA", "US"),
    Ativo("GC=F", "Ouro", "global"),
    Ativo("BZ=F", "Petróleo Brent", "global"),
    Ativo("BTC-USD", "Bitcoin", "global", cripto=True),
    Ativo("ETH-USD", "Ether", "global", cripto=True),
    Ativo("ITUB4.SA", "Itaú (bancos BR)", "BR"),
    Ativo("BBSE3.SA", "BB Seguridade (seguros BR)", "BR"),
    Ativo("SUZB3.SA", "Suzano (celulose BR)", "BR"),
    Ativo("CPLE3.SA", "Copel (elétricas BR)", "BR"),
    Ativo("RADL3.SA", "Raia Drogasil (farmácias BR)", "BR"),
    Ativo("XLK", "Tecnologia EUA (XLK)", "US"),
    Ativo("SOXX", "Chips EUA (SOXX)", "US"),
    Ativo("TROW", "T. Rowe Price (gestoras EUA)", "US"),
    Ativo("PG", "Procter & Gamble (consumo EUA)", "US"),
    Ativo("UNH", "UnitedHealth (saúde EUA)", "US"),
)


# --- funções puras ------------------------------------------------------------

def url(ticker: str) -> str:
    return (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
            "?range=3mo&interval=1d")


def ler_serie(corpo: str) -> list[tuple[date, float]]:
    """[(dia, fechamento)] em ordem; o último vira o preço da hora quando o pregão está aberto."""
    resultado = (json.loads(corpo).get("chart") or {}).get("result")
    if not resultado:
        return []
    r = resultado[0]
    fechamentos = (r.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    serie = [(datetime.fromtimestamp(t, timezone.utc).date(), float(c))
             for t, c in zip(r.get("timestamp") or [], fechamentos) if c]
    agora = (r.get("meta") or {}).get("regularMarketPrice")
    if serie and agora:
        serie[-1] = (serie[-1][0], float(agora))
    return serie


def nome_yahoo(corpo: str) -> str | None:
    """Nome curto da empresa no Yahoo ("Apple Inc."), para ativo que só chegou pelo ticker."""
    try:
        meta = ((json.loads(corpo).get("chart") or {}).get("result") or [{}])[0].get("meta") or {}
    except (ValueError, AttributeError, TypeError, IndexError):
        return None
    nome = str(meta.get("shortName") or meta.get("longName") or "").strip()
    return nome[:60] or None


def medir(serie: list[tuple[date, float]]) -> dict[str, Any]:
    """Preço, variação de 1 e 3 pregões (%) e z do movimento de 3 pregões."""
    precos = [p for _, p in serie]
    m: dict[str, Any] = {"dia": serie[-1][0], "preco": precos[-1], "var1": None, "var3": None, "z3": None}
    if len(precos) >= 2:
        m["var1"] = round((precos[-1] / precos[-2] - 1) * 100, 2)
    if len(precos) >= PASSOS + 1:
        m["var3"] = round((precos[-1] / precos[-1 - PASSOS] - 1) * 100, 2)
    if len(precos) >= JANELA + PASSOS + 1:
        base = precos[-(JANELA + PASSOS + 1):-PASSOS]  # 31 preços → 30 retornos antes do movimento
        retornos = [math.log(base[i] / base[i - 1]) for i in range(1, len(base))]
        media = sum(retornos) / len(retornos)
        desvio = math.sqrt(sum((r - media) ** 2 for r in retornos) / (len(retornos) - 1))
        if desvio > 0:
            m["z3"] = round(math.log(precos[-1] / precos[-1 - PASSOS]) / (desvio * math.sqrt(PASSOS)), 2)
    return m


def anormal(m: dict[str, Any]) -> bool:
    return (m.get("z3") is not None and abs(m["z3"]) >= Z_ANORMAL
            and m.get("var3") is not None and abs(m["var3"]) >= VAR_MINIMA)


def _pct(v: float) -> str:
    """-26.9 → "−26,9%" (sinal de menos de verdade, vírgula decimal)."""
    return ("−" if v < 0 else "+") + f"{abs(v):.1f}".replace(".", ",") + "%"


def sinal(a: Ativo, m: dict[str, Any]) -> dict[str, Any]:
    z = float(m["z3"])
    var3, var1 = float(m["var3"]), float(m["var1"] or 0)
    manchete = (f"{a.nome} {_pct(var3)} em 3 pregões ({_pct(var1)} no último): movimento "
                f"{abs(z):.1f}".replace(".", ",") + " vezes maior que a oscilação normal de 30 dias")
    return {"fonte": "mercado", "termo": sinais.termo(a.nome), "nome": a.nome, "mercado": a.mercado,
            "valor": round(abs(z), 1), "ticker": a.ticker, "direcao": "baixa" if var3 < 0 else "alta",
            "rotulo": f"{a.nome} {_pct(var3)} em 3 pregões (z {_pct(z)[:-1]})",
            "manchete": manchete, "link": f"https://finance.yahoo.com/quote/{urllib.parse.quote(a.ticker)}"}


def lista_do_dia(agora: datetime, extras: set[str]) -> list[Ativo]:
    """Dia útil: tudo. Fim de semana: só cripto (a bolsa está fechada e o preço não muda)."""
    conhecidos = {a.ticker for a in LISTA}
    todos = list(LISTA) + [Ativo(t, t.removesuffix(".SA"), "BR" if t.endswith(".SA") else "global",
                                 cripto=t.endswith("-USD"))
                           for t in sorted(extras) if t and t not in conhecidos]
    if agora.weekday() >= 5:
        return [a for a in todos if a.cripto]
    return todos


# --- alerta de preço por regra fixa (conselho 09/12, sem IA) ---------------------

CRIPTOS = {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "BNB", "LTC", "DOT", "AVAX", "LINK"}
_B3 = re.compile(r"[A-Z]{4}\d{1,2}")


def normalizar(ticker: str) -> str:
    """Como o Yahoo lê: PETR4 -> PETR4.SA, BTC -> BTC-USD; o resto fica como veio (AAPL, ^BVSP)."""
    t = ticker.strip().upper()
    if _B3.fullmatch(t):
        return t + ".SA"
    if t in CRIPTOS:
        return t + "-USD"
    return t


def _num(v: float) -> str:
    """30 -> "30"; 29.4 -> "29,40"."""
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}".replace(".", ",")


def _curto(ticker: str) -> str:
    return ticker.removesuffix(".SA").removesuffix("-USD")


def _regra(regra: str, valor: float | None) -> str:
    return {"abaixo": f"ficar abaixo de {_num(valor or 0)}", "acima": f"passar de {_num(valor or 0)}",
            "queda_dia": f"cair {_num(valor or 0)}% ou mais no dia", "alta_dia": f"subir {_num(valor or 0)}% ou mais no dia",
            "anormal": "fizer um movimento fora do normal (3 pregões, bem além da oscilação de 30 dias)"}[regra]


def condicao(alerta: dict[str, Any], m: dict[str, Any]) -> bool:
    regra, valor = alerta["regra"], alerta.get("valor")
    if regra == "anormal":
        return anormal(m)
    if regra in ("abaixo", "acima"):
        return m["preco"] <= float(valor) if regra == "abaixo" else m["preco"] >= float(valor)
    if m.get("var1") is None:
        return False
    return m["var1"] <= -abs(float(valor)) if regra == "queda_dia" else m["var1"] >= abs(float(valor))


def conferir_alertas(alertas: list[dict[str, Any]], medidas: dict[str, dict[str, Any]]
                     ) -> tuple[list[dict[str, Any]], list[int], list[int]]:
    """(alertas a avisar, ids a desarmar, ids a rearmar). Sem leitura do ativo, nada muda."""
    disparar, desarmar, rearmar = [], [], []
    for a in alertas:
        m = medidas.get(a["ticker"])
        if not m:
            continue
        vale = condicao(a, m)
        if vale and a["armado"]:
            disparar.append(a)
            desarmar.append(int(a["id"]))
        elif not vale and not a["armado"]:
            rearmar.append(int(a["id"]))
    return disparar, desarmar, rearmar


def texto_alerta(alerta: dict[str, Any], m: dict[str, Any]) -> str:
    """"PETR4 abaixo de 30: 29,40, −2,1% no dia (leitura de 09/12)"."""
    v = abs(float(alerta.get("valor") or 0))
    oque = {"abaixo": f"abaixo de {_num(v)}", "acima": f"acima de {_num(v)}",
            "queda_dia": f"caiu {_num(v)}% ou mais no dia", "alta_dia": f"subiu {_num(v)}% ou mais no dia",
            "anormal": "fez um movimento fora do normal"}[alerta["regra"]]
    dia = m["dia"].strftime("%d/%m") if hasattr(m["dia"], "strftime") else str(m["dia"])
    var = f", {_pct(m['var1'])} no dia" if m.get("var1") is not None else ""
    preco = f"{float(m['preco']):.2f}".replace(".", ",")
    return f"{_curto(alerta['ticker'])} {oque}: {preco}{var} (leitura de {dia})"


def promessa(ticker: str, regra: str, valor: float | None) -> str:
    """O que o MCP responde ao criar o alerta: quando escreve e o que não consegue vigiar."""
    return (f"Vou te escrever quando {_curto(ticker)} {_regra(regra, valor)}. Leio o preço às 12h30 e 16h30 "
            "(Brasília) nos dias úteis e, cripto, também às 12h30 no fim de semana: não é tempo real, um toque "
            "rápido no meio do pregão pode passar sem aviso. Aviso uma vez e só de novo depois que a condição "
            "deixar de valer.")


LIMITE_BANCO = 512 * 1024 ** 2  # plano grátis do Neon: 0,5 GB
AVISO_BANCO = 0.60


def aviso_banco(tamanho: int) -> str | None:
    fracao = tamanho / LIMITE_BANCO
    if fracao < AVISO_BANCO:
        return None
    return (f"O banco do monitor está em {fracao * 100:.0f}% do plano grátis ({tamanho / 1024 ** 2:.0f} MB de "
            "512 MB). Hora de apagar dado antigo (artigos e leituras velhas) antes de chegar no limite.")


# --- banco e rede -------------------------------------------------------------

def _tickers_dos_fenomenos(db) -> set[str]:
    linhas = db.consultar(
        "select distinct coalesce(i->>'ticker', '') as t from fenomenos f, "
        "jsonb_array_elements(coalesce(f.analise->'itens', '[]'::jsonb) || coalesce(f.efeitos, '[]'::jsonb)) i "
        "where f.estado <> 'descartado' and f.ultimo_sinal_em > now() - interval '30 days'")
    return {l["t"] for l in linhas if l["t"]}


def _tickers_da_carteira(db) -> set[str]:
    """Posições e alertas ativos de todo mundo: uma leitura por ativo, não por pessoa."""
    try:
        linhas = db.consultar("select ticker from posicoes union select ticker from alertas_preco where ativo")
    except Exception:  # tabela ainda não migrada
        return set()
    return {l["ticker"] for l in linhas}


def _enviar(para: list[str], assunto: str, texto: str, corpo_html: str) -> None:
    import enviar_email
    enviar_email.enviar(assunto, texto, corpo_html, para=para)


def _destinos(db, usuario_id: int) -> list[str]:
    u = db.consultar("select email, to_jsonb(emails_destino) as destinos from usuarios where id = $1", [usuario_id])
    return (_lista(u[0]["destinos"]) or [u[0]["email"]]) if u else []


def _ids(ids: list[int]) -> str:
    return "{" + ",".join(str(int(i)) for i in ids) + "}"


def avisar_alertas(db, medidas: dict[str, dict[str, Any]], enviar_fn: Callable, seco: bool = False) -> list[str]:
    """Confere os alertas de preço com as leituras desta rodada e manda um e-mail por pessoa. Só
    desarma depois que o e-mail saiu: se falhar, avisa na próxima leitura."""
    try:
        ativos = db.consultar("select id, usuario_id, ticker, regra, valor::float as valor, armado "
                              "from alertas_preco where ativo")
    except Exception:  # tabela ainda não migrada
        return []
    disparar, _, rearmar = conferir_alertas(ativos, medidas)
    relato = []
    if rearmar and not seco:
        db.consultar("update alertas_preco set armado = true where id = any($1::bigint[])", [_ids(rearmar)])
    por_pessoa: dict[int, list[dict[str, Any]]] = {}
    for a in disparar:
        por_pessoa.setdefault(int(a["usuario_id"]), []).append(a)
    for uid, lista in por_pessoa.items():
        linhas = [texto_alerta(a, medidas[a["ticker"]]) for a in lista]
        relato.append(f"alerta de preço: {'; '.join(linhas)}")
        if seco:
            continue
        assunto = f"[alerta] {linhas[0].split(':')[0]}" if len(linhas) == 1 else f"[alerta] {len(linhas)} alertas de preço"
        texto = "\n".join(["Caetus Monitor · alerta de preço", ""] + linhas +
                          ["", "Regra fixa que você pediu; leitura 2x por dia útil, não é tempo real."])
        corpo = ("<div style=\"font-family:system-ui,sans-serif;font-size:15px;line-height:1.5\">"
                 "<p><b>Caetus Monitor · alerta de preço</b></p>"
                 + "".join(f"<p>{html.escape(l)}</p>" for l in linhas)
                 + "<p style=\"color:#666;font-size:13px\">Regra fixa que você pediu; leitura 2x por dia útil, "
                   "não é tempo real.</p></div>")
        try:
            enviar_fn(_destinos(db, uid), assunto, texto, corpo)
        except Exception as exc:
            relato.append(f"  e-mail do alerta falhou ({type(exc).__name__}); avisa na próxima leitura")
            continue
        db.lote([
            ("update alertas_preco set armado = false, disparado_em = now() where id = any($1::bigint[])",
             [_ids([a["id"] for a in lista])]),
            ("insert into decisoes (rodada, usuario_id, decisao, motivo) values ('mercado', $1, 'alerta_preco_enviado', $2)",
             [uid, "; ".join(linhas)[:500]]),
        ])
    return relato


def conferir_banco(db, enviar_fn: Callable, seco: bool = False) -> list[str]:
    """Banco acima de 60% do plano grátis: avisa o dono por e-mail no máximo uma vez a cada 7 dias."""
    aviso = aviso_banco(int(db.consultar("select pg_database_size(current_database()) as b")[0]["b"]))
    if not aviso:
        return []
    relato = [f"banco: {aviso}"]
    try:
        ja = db.consultar("select 1 from decisoes where decisao = 'aviso_banco' and em > now() - interval '7 days'")
    except Exception:  # tabela ainda não migrada
        return relato
    if seco or ja:
        return relato
    dono = db.consultar("select id from usuarios order by id limit 1")
    if not dono:
        return relato
    try:
        enviar_fn(_destinos(db, int(dono[0]["id"])), "[monitor] banco perto do limite grátis", aviso,
                  f"<p style=\"font-family:system-ui,sans-serif\">{html.escape(aviso)}</p>")
    except Exception as exc:
        return relato + [f"  e-mail do aviso do banco falhou ({type(exc).__name__})"]
    db.consultar("insert into decisoes (rodada, usuario_id, decisao, motivo) values ('mercado', $1, 'aviso_banco', $2)",
                 [int(dono[0]["id"]), aviso])
    return relato


def rodar(db, agora: datetime | None = None, buscar_fn: Callable | None = None, seco: bool = False,
          enviar_fn: Callable | None = None) -> list[str]:
    from watch import buscar
    agora = agora or datetime.now(timezone.utc)
    buscar_fn = buscar_fn or buscar
    enviar_fn = enviar_fn or _enviar
    lidos, falhas, gritos, linhas = 0, [], [], []
    medidas: dict[str, dict[str, Any]] = {}
    for a in lista_do_dia(agora, _tickers_dos_fenomenos(db) | _tickers_da_carteira(db)):
        status, corpo = buscar_fn(url(a.ticker), headers=NAVEGADOR)
        try:
            serie = ler_serie(corpo) if status == 200 else []
        except (ValueError, KeyError, TypeError):
            serie = []
        if not serie:
            falhas.append(f"{a.ticker} (HTTP {status})" if status != 200 else a.ticker)
            continue
        m = medir(serie)
        medidas[a.ticker] = m
        lidos += 1
        if a.nome == a.ticker.removesuffix(".SA"):  # chegou só pelo ticker (carteira, fenômeno)
            a = Ativo(a.ticker, nome_yahoo(corpo) or a.nome, a.mercado, a.cripto)
        e_anormal = anormal(m)
        if e_anormal:
            gritos.append(sinal(a, m)["rotulo"])
        linhas.append({"ticker": a.ticker, "dia": m["dia"].isoformat(), "nome": a.nome, "preco": m["preco"],
                       "var1": m["var1"], "var3": m["var3"], "z3": m["z3"], "anormal": e_anormal})
    relato = [f"mercado: {lidos} lidos, {len(gritos)} anormal(is)" + (f": {'; '.join(gritos)}" if gritos else "")]
    if falhas:
        relato.append(f"mercado: sem leitura de {', '.join(falhas)}")
    relato += avisar_alertas(db, medidas, enviar_fn, seco)
    relato += conferir_banco(db, enviar_fn, seco)
    if seco or not linhas:
        return relato
    db.lote([
        ("insert into mercado (ticker, dia, nome, preco, var1, var3, z3, anormal) "
         "select x.ticker, x.dia, x.nome, x.preco, x.var1, x.var3, x.z3, x.anormal from jsonb_to_recordset($1::jsonb) "
         "as x(ticker text, dia date, nome text, preco numeric, var1 numeric, var3 numeric, z3 numeric, anormal boolean) "
         "on conflict (ticker, dia) do update set nome = excluded.nome, preco = excluded.preco, var1 = excluded.var1, "
         "var3 = excluded.var3, z3 = excluded.z3, anormal = excluded.anormal, lido_em = now()",
         [json.dumps(linhas, ensure_ascii=False)]),
        ("insert into rodadas (tipo, relato) values ('mercado', $1)", ["\n".join(relato)[:2000]]),
    ])
    return relato


def sinais_recentes(db, horas: int = 24) -> list[dict[str, Any]]:
    """Movimentos anormais lidos nas últimas `horas`, já como sinais com pontos (o mais recente por ativo)."""
    linhas = db.consultar(
        "select distinct on (ticker) ticker, nome, dia, preco, var1, var3, z3 from mercado "
        "where anormal and lido_em > now() - make_interval(hours => $1) order by ticker, dia desc", [horas])
    achados = []
    for l in linhas:
        cripto = str(l["ticker"]).endswith("-USD")
        a = next((x for x in LISTA if x.ticker == l["ticker"]),
                 Ativo(l["ticker"], l["nome"], "BR" if str(l["ticker"]).endswith(".SA") else "global", cripto))
        m = {"dia": l["dia"], "preco": float(l["preco"]), "var1": float(l["var1"] or 0),
             "var3": float(l["var3"]), "z3": float(l["z3"])}
        s = sinal(a, m)
        s["pontos"] = sinais.pontos(s)
        achados.append(s)
    return sorted(achados, key=lambda s: -s["valor"])


# --- ligação com os fenômenos e leitura para o e-mail ---------------------------

def _lista(v: Any) -> list[Any]:
    """jsonb chega como lista ou como texto, conforme o caminho."""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            return []
    return v if isinstance(v, list) else []


def tickers_de(f: dict[str, Any]) -> dict[str, str]:
    """ticker → direção que o fenômeno diz (efeitos da triagem e itens da análise do foco).
    Duas direções diferentes para o mesmo ativo viram "incerta"."""
    achados: dict[str, str] = {}
    for e in _lista(f.get("efeitos")) + _lista(f.get("itens")):
        if not isinstance(e, dict) or not e.get("ticker"):
            continue
        t, d = str(e["ticker"]), e.get("direcao") if e.get("direcao") in ("alta", "baixa") else "incerta"
        achados[t] = d if achados.get(t, d) == d else "incerta"
    return achados


def ligar_aos_abertos(movimentos: list[dict[str, Any]], abertos: list[dict[str, Any]]
                      ) -> list[tuple[int, dict[str, Any]]]:
    """(fenômeno, sinal) para cada movimento de um ativo que um fenômeno aberto cita na mesma
    direção (ou sem direção certa). Movimento contra o que o fenômeno disse não é prova dele."""
    ligados = []
    for f in abertos:
        citados = tickers_de(f)
        for s in movimentos:
            d = citados.get(s.get("ticker") or "")
            if d and d in (s["direcao"], "incerta"):
                ligados.append((int(f["id"]), s))
    return ligados


def texto_recente(db, dias: int = 7) -> str:
    """Movimentos fora do normal dos últimos `dias`, uma linha por ativo (o maior de cada um), para a IA."""
    linhas = db.consultar(
        "select distinct on (ticker) ticker, nome, dia, var3, z3 from mercado where anormal "
        "and dia > current_date - $1::int order by ticker, abs(z3) desc", [dias])
    linhas.sort(key=lambda l: -abs(float(l["z3"])))
    return "\n".join(f"- {l['nome']} ({l['ticker']}): {_pct(float(l['var3']))} em 3 pregões até "
                     f"{str(l['dia'])[8:10]}/{str(l['dia'])[5:7]}, z {_pct(float(l['z3']))[:-1]}" for l in linhas[:15])


def semana(db, desde: datetime, usuario_id: int | None) -> list[dict[str, Any]]:
    """Movimentos fora do normal desde `desde` (o maior de cada ativo) e o fenômeno que o explica,
    se algum fenômeno do usuário ligou esse movimento."""
    linhas = db.consultar(
        "select distinct on (ticker) ticker, nome, dia, var3::float as var3, z3::float as z3 from mercado "
        "where anormal and dia >= $1::date order by ticker, abs(z3) desc", [desde.date().isoformat()])
    explicados: dict[str, str] = {}
    if usuario_id is not None:
        for l in db.consultar(
                "select s.termo, f.titulo from fenomeno_sinais s join fenomenos f on f.id = s.fenomeno_id "
                "where f.usuario_id = $1 and s.fonte = 'mercado' and s.dia >= $2::date order by s.visto_em",
                [usuario_id, desde.date().isoformat()]):
            explicados[l["termo"]] = l["titulo"]
    achados = [{**l, "explicado": explicados.get(sinais.termo(l["nome"]))} for l in linhas]
    return sorted(achados, key=lambda m: -abs(m["z3"]))


def lacunas(momentos: list[datetime], desde: datetime, ate: datetime, horas: int = 12
            ) -> list[tuple[datetime, datetime]]:
    """Buracos de mais de `horas` entre rodadas que tocam o período [desde, ate]; o último vai até
    `ate` se o monitor parou de vez. Sem registro nenhum não acusa nada (tabela recém-criada)."""
    if not momentos:
        return []
    m = sorted(momentos) + [ate]
    limite = timedelta(hours=horas)
    return [(a, b) for a, b in zip(m, m[1:]) if b - a > limite and b > desde]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seco", action="store_true", help="Mede e mostra, sem gravar.")
    args = ap.parse_args(argv)
    from watch import carregar_env
    from neon import Neon
    carregar_env()
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL não definido.")
    db = Neon(os.environ["DATABASE_URL"])
    import cofre  # a chave do Resend (e-mail do alerta) vem do cofre
    print(cofre.ativar(db)[1])
    for linha in rodar(db, seco=args.seco):
        print(linha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
