"""Funções puras da coleta de notícias: ler as fontes, agrupar manchetes e medir o tamanho.

Nada aqui usa rede nem banco (isso é `coletar.py`). A magnitude é número, nunca opinião de IA
(docs/DESIGN-NEWSLETTER.md §6 e docs/PLANO-F3.md):

    magnitude = parte do pico (0 a 5) + parte do alcance (0 a 5)

- pico: volume das últimas 24 h ÷ média diária dos 30 dias anteriores; 1× vale 0, 20× vale 5
  (escala log). Com menos de 7 dias de histórico conta como 1: alarme falso é pior que silêncio.
- alcance: países distintos que noticiaram (o GDELT informa o país de cada fonte).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

DIAS_AQUECENDO = 7
PICO_TETO = 20

EDICOES = {
    "pt-BR": {"hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"},
    "en-US": {"hl": "en-US", "gl": "US", "ceid": "US:en"},
}

# Palavras que aparecem em qualquer manchete e não dizem o assunto.
_VAZIAS = set("""
    apos ante antes ainda aqui assim cada como contra desde diz dizem durante entre esta este
    isso mais menos muito nova novo para pela pelo pode quando sem sobre todo toda vale veja
    about after amid also could from have into more over says said than that their there these
    this what when where which while will with would year years news today week
""".split())


# Páginas que o Google News e o GDELT trazem como se fossem notícia: cotação e "relatório de mercado".
_LIXO = re.compile(r"stock price, news, quote|quote and history|stock chart|price today|cotação hoje|"
                   r"market size|tamanho do mercado|\(nasdaq\s*:|\(nyse\s*:|"
                   r"[A-Z]{1,6}\d{6}[CP]\d{8}", re.I)


def e_lixo(titulo: str) -> bool:
    return bool(_LIXO.search(titulo))


class ErroFonte(RuntimeError):
    """A fonte respondeu algo que não é a lista de artigos (limite, página de erro)."""


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _tokens(texto: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _sem_acento(texto).lower())


def limpar_titulo(titulo: str) -> str:
    """O GDELT devolve o título tokenizado ("Points , Nifty", "$0 . 04", "( NASDAQ : X )") e
    muitos sites penduram o nome do veículo ou da seção com " | ". Fica o pedaço mais longo."""
    if " | " in titulo:
        titulo = max(titulo.split(" | "), key=len)
    titulo = re.sub(r"(\d) \. (\d)", r"\1.\2", titulo)
    titulo = re.sub(r"\s+([,.;:!?%)])", r"\1", titulo)
    titulo = re.sub(r"\(\s+", "(", titulo)
    return " ".join(titulo.split())


def hash_artigo(titulo: str) -> str:
    """Pelo título normalizado, não pelo link: a mesma matéria chega com link do Google News
    e com o link original pelo GDELT."""
    return hashlib.sha1(" ".join(_tokens(titulo)).encode("utf-8")).hexdigest()[:20]


def _artigo(titulo: str, link: str, veiculo: str | None, pais: str | None, publicado: datetime | None) -> dict[str, Any]:
    return {"titulo": titulo, "link": link, "veiculo": veiculo, "pais": pais,
            "publicado_em": publicado.isoformat() if publicado else None, "hash": hash_artigo(titulo)}


def ler_google_news(xml: str) -> list[dict[str, Any]]:
    """Itens do RSS de busca do Google News. O título vem como "Manchete - Veículo"."""
    artigos = []
    for item in ET.fromstring(xml).iter("item"):
        titulo = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not titulo or not link:  # regra de ouro 4: sem link, não entra
            continue
        titulo = limpar_titulo(titulo)
        veiculo = (item.findtext("source") or "").strip() or None
        if veiculo and titulo.endswith(f" - {veiculo}"):
            titulo = titulo[: -len(veiculo) - 3].strip()
        elif not veiculo and " - " in titulo:
            titulo, veiculo = (p.strip() for p in titulo.rsplit(" - ", 1))
        try:
            publicado = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            publicado = None
        artigos.append(_artigo(titulo, link, veiculo, None, publicado))
    return artigos


def ler_gdelt(texto: str) -> list[dict[str, Any]]:
    """`mode=artlist` do GDELT DOC 2.0. Quando passa do limite ele responde texto, não JSON."""
    try:
        dado = json.loads(texto)
    except json.JSONDecodeError:
        raise ErroFonte(" ".join(texto.split())[:120] or "resposta vazia") from None
    artigos = []
    for a in dado.get("articles") or []:
        if not a.get("title") or not a.get("url"):
            continue
        try:
            publicado = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            publicado = None
        artigos.append(_artigo(limpar_titulo(a["title"]), a["url"], a.get("domain"), a.get("sourcecountry") or None, publicado))
    return artigos


def _consulta(palavras: list[str]) -> str:
    termos = [f'"{p}"' if " " in p else p for p in (p.strip() for p in palavras) if p]
    return " OR ".join(termos)


def url_google_news(palavras: list[str], edicao: str) -> str:
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": f"{_consulta(palavras)} when:1d", **EDICOES[edicao]})


def url_gdelt(config: dict[str, Any], palavras: list[str]) -> str:
    consulta = config.get("gdelt") or _consulta(palavras)
    if " OR " in consulta and not consulta.startswith("("):
        consulta = f"({consulta})"  # o GDELT exige OR entre parênteses
    return "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(
        {"query": consulta, "mode": "artlist", "maxrecords": 250, "timespan": "1d", "format": "json"})


def palavras_do_titulo(titulo: str, ignorar: set[str] = frozenset()) -> set[str]:
    return {t for t in _tokens(titulo) if len(t) >= 4 and t not in _VAZIAS and t not in ignorar}


def agrupar(artigos: list[dict[str, Any]], ignorar: list[str] = (), minimo: int = 3, maximo: int = 3
            ) -> list[dict[str, Any]]:
    """Junta manchetes do mesmo assunto. Duas manchetes são do mesmo assunto quando dividem
    pelo menos 2 palavras e metade das palavras da menor. As palavras do próprio radar
    ("petróleo") ficam de fora, senão tudo vira um assunto só.

    O tamanho é contado em VEÍCULOS diferentes, não em artigos: um site que repete a mesma
    nota 16 vezes não é um assunto. Devolve até `maximo` grupos com `minimo`+ veículos,
    maiores primeiro, cada um com o artigo que mais se parece com os outros como `representante`."""
    fora = {t for p in ignorar for t in _tokens(p)}
    grupos: list[dict[str, Any]] = []
    for a in artigos:
        palavras = palavras_do_titulo(a["titulo"], fora)
        if len(palavras) < 2 or e_lixo(a["titulo"]):
            continue
        for g in grupos:
            comum = len(palavras & g["semente"])
            if comum >= 2 and comum / min(len(palavras), len(g["semente"])) >= 0.5:
                g["artigos"].append((a, palavras))
                break
        else:
            grupos.append({"semente": palavras, "artigos": [(a, palavras)]})

    def veiculos(g: dict[str, Any]) -> int:
        return len({a.get("veiculo") or a["link"] for a, _ in g["artigos"]})

    resultado = []
    for g in sorted(grupos, key=lambda g: (-veiculos(g), -len(g["artigos"]))):
        if veiculos(g) < minimo or len(resultado) >= maximo:
            continue
        representante = max(g["artigos"], key=lambda ap: sum(len(ap[1] & o[1]) for o in g["artigos"]))[0]
        resultado.append({"representante": representante, "artigos": [a for a, _ in g["artigos"]]})
    return resultado


def pico(volume_24h: float, media_diaria: float, dias_historico: float) -> float:
    if dias_historico < DIAS_AQUECENDO or media_diaria <= 0:
        return 1.0
    return round(volume_24h / media_diaria, 2)


def alcance(paises: int | None) -> tuple[str | None, float]:
    """(rótulo, parte da magnitude). None = GDELT não respondeu: desconhecido, vale zero."""
    if paises is None:
        return None, 0
    rotulo = "nacional" if paises <= 1 else "regional" if paises <= 5 else "global"
    for limite, parte in ((30, 5), (15, 4), (5, 3), (2, 1.5), (1, 0.5)):
        if paises >= limite:
            return rotulo, parte
    return rotulo, 0


def magnitude(pico_atual: float, paises: int | None) -> float:
    parte_pico = 0.0 if pico_atual <= 1 else min(5.0, 5 * math.log(pico_atual) / math.log(PICO_TETO))
    return round(parte_pico + alcance(paises)[1], 1)
