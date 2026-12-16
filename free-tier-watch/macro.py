#!/usr/bin/env python3
"""Macro do Brasil para o e-mail diário, só de fontes oficiais e grátis, sem IA e sem chave.

- Banco Central, SGS: Selic meta (série 432), IPCA em 12 meses (13522) e dólar PTAX de venda (1).
- Banco Central, Focus: a mediana do IPCA esperado para o ano que vem.
- Tesouro Transparente: as taxas do Tesouro Direto (Prefixado e IPCA+), o título mais longo de cada.

Nada é gravado no banco: as séries oficiais já guardam o histórico (pedido do dono de não pesar o banco).

    python free-tier-watch/macro.py      (mostra as linhas de hoje)
"""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.parse
from datetime import date, datetime, timedelta
from typing import Any, Callable

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SELIC, IPCA12, DOLAR = 432, 13522, 1
URL_TESOURO = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/"
               "resource/796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")
TIPOS_TESOURO = ("Tesouro Prefixado", "Tesouro IPCA+")
NOVIDADE_DIAS = 3  # Selic que mudou ou IPCA que saiu há até 3 dias vira destaque
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def url_sgs(serie: int, inicio: date, fim: date) -> str:
    return (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados?formato=json"
            f"&dataInicial={inicio:%d/%m/%Y}&dataFinal={fim:%d/%m/%Y}")


def url_focus() -> str:
    filtro = urllib.parse.quote("Indicador eq 'IPCA'")
    return ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
            f"?$top=20&$filter={filtro}&$orderby=Data%20desc&$format=json&$select=Indicador,Data,DataReferencia,Mediana")


# --- leitura (funções puras) ----------------------------------------------------

def _dia(texto: str) -> date | None:
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except (ValueError, AttributeError):
        return None


def _num(texto: Any) -> float | None:
    try:
        return float(str(texto).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def ler_sgs(corpo: str, hoje: date) -> list[tuple[date, float]]:
    """[(dia, valor)] em ordem, sem datas futuras (a série da Selic meta já traz a próxima reunião)."""
    try:
        dados = json.loads(corpo)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(dados, list):
        return []
    serie = []
    for d in dados:
        dia, valor = _dia(d.get("data", "")) if isinstance(d, dict) else None, _num((d or {}).get("valor"))
        if dia and valor is not None and dia <= hoje:
            serie.append((dia, valor))
    return sorted(serie)


def ultima_mudanca(serie: list[tuple[date, float]]) -> dict[str, Any] | None:
    """Valor atual, o primeiro dia em que ele valeu e o valor de antes (None se nunca mudou na série)."""
    if not serie:
        return None
    valor = serie[-1][1]
    desde, antes = serie[0][0], None
    for (dia_a, v_a), (dia_b, v_b) in zip(serie, serie[1:]):
        if v_b != v_a:
            desde, antes = dia_b, v_a
    return {"valor": valor, "desde": desde, "antes": antes}


def ler_tesouro(texto: str, tipos: tuple[str, ...] = TIPOS_TESOURO) -> list[dict[str, Any]]:
    """O título mais longo de cada tipo no dia mais recente, com a variação da taxa contra o dia
    anterior (pontos percentuais). Taxa de compra: o que quem compra hoje recebe."""
    por_titulo: dict[tuple[str, date], dict[date, float]] = {}
    try:
        for r in csv.DictReader(io.StringIO(texto), delimiter=";"):
            tipo = (r.get("Tipo Titulo") or "").strip()
            if tipo not in tipos:
                continue
            venc, dia, taxa = _dia(r.get("Data Vencimento", "")), _dia(r.get("Data Base", "")), _num(r.get("Taxa Compra Manha"))
            if venc and dia and taxa is not None:
                por_titulo.setdefault((tipo, venc), {})[dia] = taxa
    except csv.Error:
        return []
    achados = []
    for tipo in tipos:
        titulos = {venc: dias for (t, venc), dias in por_titulo.items() if t == tipo}
        if not titulos:
            continue
        ultimo_dia = max(max(d) for d in titulos.values())
        vigentes = {venc: dias for venc, dias in titulos.items() if ultimo_dia in dias and dias[ultimo_dia] > 0}
        if not vigentes:
            continue
        venc = max(vigentes)
        dias = vigentes[venc]
        anteriores = [d for d in dias if d < ultimo_dia]
        variacao = round(dias[ultimo_dia] - dias[max(anteriores)], 2) if anteriores else None
        achados.append({"tipo": tipo, "vencimento": venc, "dia": ultimo_dia, "taxa": dias[ultimo_dia],
                        "variacao": variacao})
    return achados


def ler_focus(corpo: str, ano: int) -> dict[str, Any] | None:
    try:
        valores = json.loads(corpo).get("value") or []
    except (json.JSONDecodeError, AttributeError, TypeError):
        return None
    candidatos = [v for v in valores if str(v.get("DataReferencia")) == str(ano) and v.get("Mediana") is not None]
    if not candidatos:
        return None
    v = max(candidatos, key=lambda v: str(v.get("Data")))
    try:
        dia = date.fromisoformat(str(v["Data"])[:10])
    except ValueError:
        return None
    return {"ano": ano, "mediana": float(v["Mediana"]), "data": dia}


# --- texto ------------------------------------------------------------------------

def _pct(v: float, casas: int = 2) -> str:
    return f"{v:.{casas}f}".replace(".", ",") + "%"


def _sinal(v: float, casas: int = 1) -> str:
    return ("−" if v < 0 else "+") + f"{abs(v):.{casas}f}".replace(".", ",")


def linhas(dados: dict[str, Any], hoje: date) -> list[dict[str, Any]]:
    """[{texto, novo}] na ordem do e-mail. Dado que faltou não vira linha (o relato diz a falha)."""
    saida: list[dict[str, Any]] = []
    recente = hoje - timedelta(days=NOVIDADE_DIAS)
    s = dados.get("selic")
    if s:
        if s["antes"] is not None and s["desde"] >= recente:
            saida.append({"texto": f"Selic {_pct(s['valor'])} ao ano · mudou em {s['desde']:%d/%m} "
                                   f"(antes {_pct(s['antes'])})", "novo": True})
        else:
            antes = f" (antes {_pct(s['antes'])})" if s["antes"] is not None else ""
            saida.append({"texto": f"Selic {_pct(s['valor'])} ao ano · sem mudança desde {s['desde']:%d/%m}{antes}",
                          "novo": False})
    i = dados.get("ipca12")
    if i:
        mes = MESES[i["desde"].month - 1] if i["desde"] else "?"
        antes = f"; o mês anterior foi {_pct(i['antes'])}" if i["antes"] is not None else ""
        # A série mensal é datada no dia 1 do mês de referência: "novo" é a divulgação, que não temos;
        # por isso o IPCA nunca vira destaque sozinho.
        saida.append({"texto": f"IPCA em 12 meses {_pct(i['valor'])} ({mes}{antes})", "novo": False})
    d = dados.get("dolar") or []
    if len(d) >= 2:
        var = (d[-1][1] / d[-2][1] - 1) * 100
        valor = f"{d[-1][1]:.4f}".replace(".", ",")
        saida.append({"texto": f"Dólar (PTAX do Banco Central) R$ {valor} · {_sinal(var)}% no dia ({d[-1][0]:%d/%m})",
                      "novo": abs(var) >= 1.5})
    for t in dados.get("tesouro") or []:
        nome = f"{t['tipo']} {t['vencimento'].year}"
        taxa = f"IPCA + {_pct(t['taxa'])}" if t["tipo"] == "Tesouro IPCA+" else _pct(t["taxa"])
        var = (f" · {_sinal(t['variacao'], 2)} ponto no dia ({t['dia']:%d/%m})" if t["variacao"] is not None
               else f" ({t['dia']:%d/%m})")
        saida.append({"texto": f"{nome} paga {taxa} ao ano{var}",
                      "novo": t["variacao"] is not None and abs(t["variacao"]) >= 0.15})
    f = dados.get("focus")
    if f:
        saida.append({"texto": f"Focus: o mercado espera IPCA de {_pct(f['mediana'])} em {f['ano']} "
                               f"(pesquisa de {f['data']:%d/%m})", "novo": False})
    return saida


# --- rede -------------------------------------------------------------------------

def ler(buscar_fn: Callable, hoje: date) -> tuple[list[dict[str, Any]], list[str]]:
    """(linhas, falhas). Cada fonte falha sozinha; nenhuma derruba o e-mail."""
    dados: dict[str, Any] = {}
    falhas: list[str] = []

    def pegar(nome: str, url: str, timeout: int = 30) -> str | None:
        status, corpo = buscar_fn(url, timeout=timeout)
        if status != 200:
            falhas.append(f"{nome} ({'sem resposta' if status == 0 else f'HTTP {status}'})")
            return None
        return corpo

    for chave, serie, nome, dias in (("selic", SELIC, "Selic", 400), ("ipca12", IPCA12, "IPCA", 120),
                                     ("dolar", DOLAR, "Dólar PTAX", 10)):
        corpo = pegar(nome, url_sgs(serie, hoje - timedelta(days=dias), hoje))
        if corpo is None:
            continue
        valores = ler_sgs(corpo, hoje)
        if not valores:
            falhas.append(f"{nome} (resposta sem dados)")
            continue
        dados[chave] = valores if chave == "dolar" else ultima_mudanca(valores)
    corpo = pegar("Tesouro Direto", URL_TESOURO, timeout=120)
    if corpo is not None:
        dados["tesouro"] = ler_tesouro(corpo)
        if not dados["tesouro"]:
            falhas.append("Tesouro Direto (arquivo sem as taxas esperadas)")
    corpo = pegar("Focus", url_focus())
    if corpo is not None:
        dados["focus"] = ler_focus(corpo, hoje.year + 1)
    return linhas(dados, hoje), falhas


def main() -> int:
    from watch import buscar
    linhas_, falhas = ler(buscar, date.today())
    for l in linhas_:
        print(("* " if l["novo"] else "  ") + l["texto"])
    for f in falhas:
        print(f"falhou: {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
