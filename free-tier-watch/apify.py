"""Fontes sociais pagas pelo Apify (docs/PLANO-F3C-FOCO-COFRE.md §4): Instagram (TikTok em espera).

O token fica no cofre (provedor apify). Para caber nos US$ 5 mensais da conta grátis:
  - lê 1 vez por dia, na primeira rodada depois das 12:00 de Brasília, e guarda o resultado em
    `execucoes` para as rodadas de 2 h seguintes (o sinal vale por 24 h);
  - antes de ler, confere o gasto do mês; com US$ 4 ou mais, pula e avisa no relato;
  - pede poucos itens (`maxItems`), porque cada resultado é cobrado.
Facebook não tem leitor de assuntos em alta, nem pago.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from typing import Any, Callable

import sinais

API = "https://api.apify.com/v2"
HORA_DA_LEITURA = 12
TETO_MENSAL_USD = 4.0

# (nome mostrado, ator, entrada, máximo de itens, leitor)
# TikTok fora em 23/10/2026: o clockworks/tiktok-trends-scraper é barrado pelo TikTok ("No data
# received") e o datapeak/tiktok-creative-center volta vazio para BR e US. sinais.ler_tiktok fica
# pronto para quando um leitor voltar a funcionar.
ATORES: list[tuple[str, str, dict[str, Any], int, Callable[[list[dict[str, Any]]], list[dict[str, Any]]]]] = [
    ("Instagram", "s-r~instagram-trending-scraper", {"maxKeywords": 15}, 15, sinais.ler_instagram),
]


def _pedir(url: str, token: str, corpo: dict[str, Any] | None = None, timeout: int = 60) -> Any:
    req = urllib.request.Request(
        url, data=json.dumps(corpo).encode() if corpo is not None else None, method="POST" if corpo is not None else "GET",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def gasto_do_mes(token: str, pedir: Callable = _pedir) -> float:
    d = pedir(f"{API}/users/me/limits", token)["data"]
    return float((d.get("current") or {}).get("monthlyUsageUsd") or 0)


def ler_ator(token: str, ator: str, entrada: dict[str, Any], maximo: int, pedir: Callable = _pedir
             ) -> list[dict[str, Any]]:
    url = f"{API}/acts/{ator}/run-sync-get-dataset-items?maxItems={maximo}&timeout=240"
    itens = pedir(url, token, entrada, 300)
    return itens if isinstance(itens, list) else []


def hora_de_ler(ultima: datetime | None, agora_local: datetime) -> bool:
    """Uma leitura por dia, a partir do meio-dia de Brasília."""
    if agora_local.hour < HORA_DA_LEITURA:
        return False
    return ultima is None or ultima.astimezone(agora_local.tzinfo).date() < agora_local.date()


def sinais_do_dia(db, token: str | None, agora_local: datetime, pedir: Callable = _pedir
                  ) -> tuple[list[dict[str, Any]], list[str]]:
    """Sinais do TikTok e do Instagram das últimas 24 h, lendo de novo quando é hora."""
    linha = (db.consultar("select ultima_em, dados from execucoes where fonte = 'apify'") or [None])[0]
    ultima = datetime.fromisoformat(str(linha["ultima_em"]).replace("Z", "+00:00")) if linha else None
    guardados = (linha or {}).get("dados") or []
    if not token:
        return [], ["Apify: sem token no cofre (Ajustes › Chaves)"]
    if not hora_de_ler(ultima, agora_local):
        recentes = ultima and agora_local - ultima.astimezone(agora_local.tzinfo) < timedelta(hours=24)
        return (guardados if recentes else []), []
    try:
        gasto = gasto_do_mes(token, pedir)
    except (urllib.error.URLError, KeyError, ValueError) as exc:
        return guardados, [f"Apify: não deu para ver o gasto do mês ({type(exc).__name__}); leitura pulada"]
    if gasto >= TETO_MENSAL_USD:
        _gravar(db, guardados, f"pulado: gasto do mês US$ {gasto:.2f}")
        return [], [f"Apify: gasto do mês em US$ {gasto:.2f}, acima do teto de US$ {TETO_MENSAL_USD:.0f}; leitura pulada"]
    todos, relato = [], []
    for nome, ator, entrada, maximo, ler in ATORES:
        try:
            achados = ler(ler_ator(token, ator, entrada, maximo, pedir))
            if not achados:
                raise ValueError("resposta sem itens")
            todos += achados
        except Exception as exc:  # ator fora do ar, mudou de formato ou estourou o tempo
            relato.append(f"fonte com falha: {nome}: {str(exc)[:80] or type(exc).__name__}")
    _gravar(db, todos, f"{len(todos)} sinais; gasto antes da leitura US$ {gasto:.2f}")
    return todos, relato + [f"Apify: {len(todos)} sinais das redes (gasto do mês US$ {gasto:.2f})"]


def _gravar(db, dados: list[dict[str, Any]], relato: str) -> None:
    db.consultar(
        "insert into execucoes (fonte, ultima_em, relato, dados) values ('apify', now(), $1, $2::jsonb) "
        "on conflict (fonte) do update set ultima_em = now(), relato = excluded.relato, dados = excluded.dados",
        [relato, json.dumps(dados, ensure_ascii=False)])
