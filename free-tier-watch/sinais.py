"""Sinais de atenção e regras dos fenômenos: funções puras, sem rede nem banco.

Um sinal é "as pessoas estão olhando para isto agora", vindo de onde elas olham hoje
(docs/PLANO-F3B-FENOMENOS.md): buscas no Google, assuntos do X, Bluesky, Hacker News e o
alcance das notícias que os radares já coletam. Cada sinal vira pontos; só com pontos
suficientes um assunto chega à IA. Quem decide se é grande é o número, não a IA.

    sinal = {fonte, termo, mercado, valor, rotulo, manchete, link}
"""

from __future__ import annotations

import html
import json
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any

PONTOS_MINIMOS = 2          # um sinal precisa disto para o assunto ir à IA
FORCA_FENOMENO = 3          # guerra/catástrofe/economia nasce fenômeno com esta força
FORCA_CERTEZA = 6           # ...e com esta, mesmo se a IA pedir verificação: a atenção já decidiu
FORCA_TETO = 10
DIAS_VERIFICACAO = 3        # dias diferentes com sinal para confirmar quem está em verificação
INTERVALO_VERIFICACAO = 4   # entre o primeiro e o último sinal
DIAS_ESFRIAR = 10           # sem sinal: verificação vira descarte
DIAS_LEMBRAR_DESCARTE = 7   # descartado não volta à IA neste prazo
TOP_X = 10                  # posições do X que contam

FONTES = {
    "trends": "Google Trends",
    "x": "X (Twitter)",
    "bluesky": "Bluesky",
    "hn": "Hacker News",
    "noticias": "Notícias",
    "mercado": "Mercado",
}

_NS_TRENDS = {"ht": "https://trends.google.com/trending/rss"}


def termo(texto: str) -> str:
    """Forma comparável: sem acento, minúscula, sem # e sem pontuação."""
    sem = "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")
    return " ".join(re.findall(r"[a-z0-9]+", sem.lower()))


def _sinal(fonte: str, nome: str, mercado: str, valor: float, rotulo: str,
           manchete: str = "", link: str = "") -> dict[str, Any]:
    return {"fonte": fonte, "termo": termo(nome), "nome": nome.strip(), "mercado": mercado,
            "valor": valor, "rotulo": rotulo, "manchete": manchete.strip(), "link": link.strip()}


def _milhar(n: float) -> str:
    """2.000.000 → "2 mi", 500.000 → "500 mil", 1.454 → "1.454"."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mi"
    if n >= 10_000:
        return f"{round(n / 1000)} mil"
    return f"{int(n):,}".replace(",", ".")


def numero_trafego(texto: str) -> int:
    """"200,000+", "200K+", "2M+", "10000+" → inteiro."""
    t = (texto or "").strip().upper().replace("+", "").replace(",", "").replace(".", "")
    mult = 1_000_000 if t.endswith("M") else 1000 if t.endswith("K") else 1
    t = t.rstrip("MK")
    return int(t) * mult if t.isdigit() else 0


def ler_trends(xml: str, mercado: str) -> list[dict[str, Any]]:
    sinais = []
    for item in ET.fromstring(xml).iter("item"):
        busca = (item.findtext("title") or "").strip()
        if not busca:
            continue
        valor = numero_trafego(item.findtext("ht:approx_traffic", "", _NS_TRENDS))
        noticia = item.find("ht:news_item", _NS_TRENDS)
        manchete = link = ""
        if noticia is not None:
            manchete = noticia.findtext("ht:news_item_title", "", _NS_TRENDS)
            link = noticia.findtext("ht:news_item_url", "", _NS_TRENDS)
        sinais.append(_sinal("trends", busca, mercado, valor,
                             f"Google Trends {mercado}: {_milhar(valor)}+ buscas", manchete, link))
    return sinais


def ler_trends24(pagina: str, mercado: str, listas: int = 24) -> list[dict[str, Any]]:
    """trends24.in publica o top do X de hora em hora; conta em quantas das últimas `listas`
    horas cada assunto esteve entre os `TOP_X` primeiros."""
    horas: dict[str, int] = {}
    nomes: dict[str, str] = {}
    for bloco in re.findall(r"<ol class=trend-card__list>(.*?)</ol>", pagina, re.S)[:listas]:
        for nome in re.findall(r"class=trend-link>([^<]+)</a>", bloco)[:TOP_X]:
            nome = html.unescape(nome).strip()
            t = termo(nome)
            if t:
                horas[t] = horas.get(t, 0) + 1
                nomes.setdefault(t, nome)
    return [_sinal("x", nomes[t], mercado, h, f"X {mercado}: {h} h entre os assuntos do momento",
                   link=f"https://x.com/search?q={nomes[t].replace('#', '%23').replace(' ', '%20')}")
            for t, h in horas.items()]


def ler_bluesky(texto: str) -> list[dict[str, Any]]:
    """`app.bsky.unspecced.getTrends`: assunto, descrição, posts e categoria."""
    sinais = []
    for t in json.loads(texto).get("trends") or []:
        nome = (t.get("displayName") or "").strip()
        if not nome:
            continue
        posts = int(t.get("postCount") or 0)
        link = f"https://bsky.app{t['link']}" if str(t.get("link", "")).startswith("/") else ""
        sinais.append(_sinal("bluesky", nome, "US", posts, f"Bluesky: {_milhar(posts)} posts em alta",
                             t.get("description") or "", link))
    return sinais


def _campo(d: dict[str, Any], *nomes: str) -> Any:
    for n in nomes:
        if d.get(n) not in (None, ""):
            return d[n]
    return None


def ler_tiktok(itens: list[dict[str, Any]], mercado: str) -> list[dict[str, Any]]:
    """Hashtags em alta do TikTok Creative Center (Apify clockworks/tiktok-trends-scraper).
    Os nomes dos campos variam entre versões do leitor; a posição vem da ordem se faltar."""
    sinais = []
    for pos, d in enumerate(itens, 1):
        nome = str(_campo(d, "hashtagName", "hashtag_name", "name", "title") or "").strip().lstrip("#")
        if not nome:
            continue
        rank = int(_campo(d, "rank", "position") or pos)
        posts = _campo(d, "publishCnt", "publish_cnt", "postCount", "videoCount")
        extra = f", {_milhar(int(posts))} vídeos" if str(posts or "").isdigit() else ""
        link = f"https://www.tiktok.com/tag/{urllib.parse.quote(nome)}"
        sinais.append(_sinal("tiktok", f"#{nome}", mercado, rank, f"TikTok {mercado}: {rank}º em alta{extra}", "", link))
    return sinais


def ler_instagram(itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Assuntos em alta do Instagram (Apify s-r/instagram-trending-scraper, página /popular/), sem
    país: na prática puxa para os EUA. Campos conferidos numa leitura real em 23/10/2026."""
    sinais = []
    for pos, d in enumerate(itens, 1):
        nome = str(_campo(d, "topic", "keyword", "name", "title", "term") or "").strip()
        if not nome:
            continue
        rank = int(_campo(d, "rank", "position") or pos)
        reels = _campo(d, "trending_reel_count", "reelCount", "reel_count", "reels")
        extra = f", {_milhar(int(reels))} reels" if str(reels or "").isdigit() else ""
        sinais.append(_sinal("instagram", nome, "global", rank, f"Instagram: {rank}º em alta{extra}", "",
                             str(_campo(d, "url", "link") or "")))
    return sinais


def ler_hn(texto: str) -> list[dict[str, Any]]:
    """Primeira página do Hacker News (Algolia `tags=front_page`)."""
    sinais = []
    for h in json.loads(texto).get("hits") or []:
        titulo = (h.get("title") or "").strip()
        if not titulo:
            continue
        pontos = int(h.get("points") or 0)
        s = _sinal("hn", titulo, "global", pontos, f"Hacker News: {_milhar(pontos)} pontos",
                   titulo, h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}")
        s["termo"] = f"hn {h.get('objectID')}"  # o título muda; o id não
        sinais.append(s)
    return sinais


def sinal_de_assunto(a: dict[str, Any]) -> dict[str, Any]:
    """Assunto de um radar (item `noticia`) como sinal: alcance em países e veículos."""
    paises, veiculos = int(a.get("paises") or 0), int(a.get("veiculos") or 0)
    rotulo = f"Notícias: {veiculos} veículos" + (f", {paises} países" if paises else "")
    s = _sinal("noticias", a["titulo"], "global", paises, rotulo, a["titulo"], a.get("link") or "")
    s["termo"] = f"item {a['id']}"
    s["veiculos"] = veiculos
    return s


def _escada(valor: float, degraus: tuple[tuple[float, int], ...]) -> int:
    for limite, pontos in degraus:
        if valor >= limite:
            return pontos
    return 0


def pontos(s: dict[str, Any]) -> int:
    v = float(s.get("valor") or 0)
    if s["fonte"] == "trends":
        if s["mercado"] == "US":
            return _escada(v, ((2_000_000, 5), (1_000_000, 4), (200_000, 3), (50_000, 2), (10_000, 1)))
        return _escada(v, ((1_000_000, 5), (500_000, 4), (100_000, 3), (20_000, 2), (5_000, 1)))
    if s["fonte"] == "x":
        return _escada(v, ((18, 4), (12, 3), (6, 2), (3, 1)))
    if s["fonte"] == "hn":
        return _escada(v, ((2000, 4), (1000, 3), (500, 2), (300, 1)))
    if s["fonte"] == "noticias":
        return _escada(v, ((60, 4), (30, 3), (15, 2))) or (1 if int(s.get("veiculos") or 0) >= 10 else 0)
    if s["fonte"] == "bluesky":
        return 1 if v >= 300 else 0
    if s["fonte"] in ("tiktok", "instagram"):  # aqui o valor é a posição na lista: menor é melhor
        return 2 if 1 <= v <= 3 else 1 if 1 <= v <= 10 else 0
    if s["fonte"] == "mercado":  # valor = |z| do movimento de 3 pregões (mercado.py)
        return _escada(v, ((5, 4), (3.5, 3), (2.5, 2)))
    return 0


def forca(sinais: list[dict[str, Any]]) -> float:
    """Soma, por fonte, do maior ponto (os sinais já vêm só da janela que conta)."""
    melhor: dict[str, int] = {}
    for s in sinais:
        melhor[s["fonte"]] = max(melhor.get(s["fonte"], 0), int(s["pontos"]))
    return float(min(FORCA_TETO, sum(melhor.values())))


def estado_inicial(acao: str, categoria: str, forca_atual: float) -> str:
    """Decisão da IA + número → estado. Tecnologia sempre passa pela verificação."""
    if acao == "nao":
        return "descartado"
    if categoria in ("guerra", "catastrofe", "economia") and (
            (acao == "fenomeno" and forca_atual >= FORCA_FENOMENO) or forca_atual >= FORCA_CERTEZA):
        return "fenomeno"
    return "verificando"


def proximo_estado(estado: str, dias_com_sinal: list[date], forca_maxima: float, hoje: date) -> str:
    """Promove ou esfria quem está em verificação. Fenômeno e descarte não mudam aqui."""
    if estado != "verificando" or not dias_com_sinal:
        return estado
    dias = sorted(set(dias_com_sinal))
    if (len(dias) >= DIAS_VERIFICACAO and (dias[-1] - dias[0]).days >= INTERVALO_VERIFICACAO
            and forca_maxima >= FORCA_FENOMENO):
        return "fenomeno"
    if hoje - dias[-1] >= timedelta(days=DIAS_ESFRIAR):
        return "descartado"
    return estado


def confirmado_pelo_mercado(dias: dict[date, list[dict[str, Any]]], hoje: date) -> bool:
    """A reação do mercado nos últimos 3 dias prova a verificação (docs/PLANO-F5-ANALISTA.md §2):
    movimento forte (3+ pontos, z >= 3,5) basta sozinho; um anormal comum (2 pontos) precisa
    de atenção de outra fonte, senão um ativo agitado sem causa vira fenômeno sem fato."""
    recentes = [s for dia, lista in dias.items() if dia >= hoje - timedelta(days=2) for s in lista
                if s["fonte"] == "mercado"]
    outra_fonte = any(s["fonte"] != "mercado" for lista in dias.values() for s in lista)
    return any(s["pontos"] >= 3 or (s["pontos"] >= 2 and outra_fonte) for s in recentes)


def candidatos(sinais: list[dict[str, Any]], conhecidos: set[str], por_fonte: int = 6,
               limite: int = 30) -> list[dict[str, Any]]:
    """Sinais com pontos suficientes cujo termo ainda não está ligado a nenhum fenômeno.
    Cada fonte tem no máximo `por_fonte` vagas: o X sozinho enche a lista de hashtags."""
    passam = sorted((s for s in sinais if s["pontos"] >= PONTOS_MINIMOS and s["termo"] not in conhecidos),
                    key=lambda s: -s["pontos"])
    vagas: dict[str, int] = {}
    escolhidos = []
    for s in passam:
        chave = f"{s['fonte']} {s['mercado']}"
        if vagas.get(chave, 0) < por_fonte:
            vagas[chave] = vagas.get(chave, 0) + 1
            escolhidos.append(s)
    return escolhidos[:limite]


def ler_json_ia(bruto: str) -> list[dict[str, Any]]:
    """A IA às vezes cerca o JSON com texto ou ```; pega da primeira [ à última ]."""
    ini, fim = bruto.find("["), bruto.rfind("]")
    if ini < 0 or fim <= ini:
        return []
    try:
        dado = json.loads(bruto[ini:fim + 1])
    except json.JSONDecodeError:
        return []
    return [d for d in dado if isinstance(d, dict)]


TICKER = re.compile(r"^[\^A-Z0-9][A-Z0-9.\-=^]{0,14}$")


def normalizar_ticker(t: str) -> str | None:
    """Símbolo do Yahoo Finance ou None. B3 sem sufixo ganha .SA (VALE3 -> VALE3.SA)."""
    t = (t or "").strip().upper()
    if " " in t:  # nome por extenso ("Petrobras e Vale"), não símbolo
        return None
    if re.fullmatch(r"[A-Z]{4}\d{1,2}", t):
        t += ".SA"
    return t if TICKER.match(t) else None


def ler_efeitos(d: dict[str, Any], cards: set[str]) -> list[dict[str, str]]:
    """Efeitos de uma resposta da IA: nos cards (só os que existem) e em até 3 ativos do mercado.
    Cada um vira {card ou ativo, direcao, efeito}; o ativo de mercado leva o ticker quando a IA
    deu um símbolo válido (é por ele que a leitura do mercado liga o movimento ao fenômeno)."""
    def um(e: Any, chave: str) -> dict[str, str] | None:
        if not isinstance(e, dict) or not str(e.get(chave) or "").strip():
            return None
        direcao = e.get("direcao") if e.get("direcao") in ("alta", "baixa", "incerta") else "incerta"
        x = {chave: str(e[chave]).strip()[:60], "direcao": direcao, "efeito": str(e.get("efeito") or "")[:200]}
        ticker = normalizar_ticker(str(e.get("ticker") or "")) if chave == "ativo" else None
        if ticker:
            x["ticker"] = ticker
        return x

    nos_cards = [x for x in (um(e, "card") for e in d.get("efeitos") or []) if x and x["card"] in cards]
    no_mercado = [x for x in (um(e, "ativo") for e in d.get("mercado") or []) if x][:3]
    return nos_cards + no_mercado
