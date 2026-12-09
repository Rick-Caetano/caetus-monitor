#!/usr/bin/env python3
"""Rodada de notícias (a cada 2 h no Actions): busca, grava, mede e agrupa em assuntos.

Para cada radar de interesse ou evento ativo:
  1. busca o Google News (pt-BR e en-US) e o GDELT com as palavras-chave;
  2. grava os artigos novos em `artigos` (sem repetir) e o estado de cada fonte em `fontes`;
  3. mede volume 24 h, normal dos 30 dias e países, e calcula a magnitude (noticias.py);
  4. agrupa as manchetes das últimas 24 h; os maiores grupos viram itens `noticia` (assuntos),
     cada um com a medida em `medidas`. Assunto que já existia é atualizado, não duplicado.

    python free-tier-watch/coletar.py [--radar ID ...]

Conexão em `DATABASE_URL`. Fonte que falha não derruba a rodada: soma falha e aparece na tela
(regra de ouro 6). Só biblioteca padrão.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import noticias  # noqa: E402
from neon import Neon  # noqa: E402
from watch import buscar, carregar_env  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# O GDELT pede uma chamada a cada 5 s e, na prática, bloqueia bem antes disso.
GDELT_INTERVALO_S = 10
GDELT_ESPERA_429_S = 30
DIAS_GUARDA_ARTIGOS = 40

_ultimo_gdelt = 0.0


def _ler_rss(url: str) -> list[dict[str, Any]]:
    status, corpo = buscar(url)
    if status != 200:
        raise noticias.ErroFonte(f"HTTP {status}")
    try:
        return noticias.ler_google_news(corpo)
    except ET.ParseError:
        raise noticias.ErroFonte("RSS ilegível") from None


def _ler_gdelt(url: str) -> list[dict[str, Any]]:
    global _ultimo_gdelt
    for tentativa in range(2):
        time.sleep(max(0.0, GDELT_INTERVALO_S - (time.monotonic() - _ultimo_gdelt)))
        status, corpo = buscar(url, timeout=40)
        _ultimo_gdelt = time.monotonic()
        try:
            if status != 200:
                raise noticias.ErroFonte(f"HTTP {status}")
            return noticias.ler_gdelt(corpo)
        except noticias.ErroFonte:
            if tentativa:
                raise
            time.sleep(GDELT_ESPERA_429_S)
    return []


def _registrar_fontes(db: Neon, radar_id: int, estados: list[tuple[str, str, str | None]]) -> None:
    db.lote([
        ("insert into fontes (radar_id, tipo, endereco, ultima_leitura, falhas_seguidas, ultimo_erro) "
         "values ($1, $2, $3, now(), case when $4::text is null then 0 else 1 end, $4) "
         "on conflict (radar_id, tipo, endereco) do update set ultima_leitura = now(), ultimo_erro = $4, "
         "falhas_seguidas = case when $4::text is null then 0 else fontes.falhas_seguidas + 1 end",
         [radar_id, tipo, endereco, erro])
        for tipo, endereco, erro in estados
    ] + [
        # Palavras-chave mudaram: a consulta antiga deixa de existir em vez de ficar "com problema".
        ("delete from fontes where radar_id = $1 and tipo in ('rss', 'gdelt') "
         "and endereco not in (select jsonb_array_elements_text($2::jsonb))",
         [radar_id, json.dumps([e for _, e, _ in estados])]),
    ])


def _gravar_artigos(db: Neon, radar_id: int, artigos: list[dict[str, Any]]) -> int:
    unicos: dict[str, dict[str, Any]] = {}
    for a in artigos:  # mesma manchete pelas duas fontes: fica a que sabe o país
        if a["hash"] not in unicos or (a["pais"] and not unicos[a["hash"]]["pais"]):
            unicos[a["hash"]] = a
    if not unicos:
        return 0
    linhas = db.consultar(
        "insert into artigos (radar_id, hash, titulo, link, veiculo, pais, publicado_em) "
        "select $1, a.hash, left(a.titulo, 300), a.link, a.veiculo, a.pais, a.publicado_em "
        "from jsonb_to_recordset($2::jsonb) as a(hash text, titulo text, link text, veiculo text, "
        "pais text, publicado_em timestamptz) "
        "on conflict (radar_id, hash) do update set pais = excluded.pais "
        "where artigos.pais is null and excluded.pais is not null "
        "returning (xmax = 0) as novo",
        [radar_id, json.dumps(list(unicos.values()), ensure_ascii=False)])
    return sum(1 for r in linhas if r["novo"])


def _medir(db: Neon, radar_id: int, gdelt_ok: bool) -> dict[str, Any]:
    r = db.consultar(
        "select count(*) filter (where coletado_em > now() - interval '24 hours')::int as volume, "
        "count(distinct pais) filter (where coletado_em > now() - interval '24 hours')::int as paises, "
        "count(*) filter (where coletado_em <= now() - interval '24 hours' "
        "  and coletado_em > now() - interval '31 days')::int as anteriores, "
        "coalesce(extract(epoch from now() - min(coletado_em)) / 86400, 0)::float as dias "
        "from artigos where radar_id = $1", [radar_id])[0]
    dias = min(30.0, max(0.0, r["dias"] - 1))
    media = r["anteriores"] / dias if dias >= 1 else 0.0
    paises = r["paises"] if (r["paises"] or gdelt_ok) else None
    pico = noticias.pico(r["volume"], media, dias)
    rotulo, _ = noticias.alcance(paises)
    return {"volume_24h": r["volume"], "media_30d": round(media, 2), "pico": pico, "paises": paises,
            "alcance": rotulo, "magnitude": noticias.magnitude(pico, paises)}


def _gravar_assuntos(db: Neon, radar: dict[str, Any], medida: dict[str, Any]) -> int:
    recentes = db.consultar(
        "select hash, titulo, link, veiculo, pais from artigos "
        "where radar_id = $1 and coletado_em > now() - interval '24 hours'", [radar["id"]])
    grupos = noticias.agrupar(recentes, ignorar=[*radar["palavras"], radar["nome"]])
    if not grupos:
        return 0
    existentes = db.consultar(
        "select id, dados from itens where radar_id = $1 and tipo = 'noticia' "
        "and coletado_em > now() - interval '36 hours'", [radar["id"]])

    for g in grupos:
        rep, artigos = g["representante"], g["artigos"]
        hashes = {a["hash"] for a in artigos}
        veiculos = sorted({a["veiculo"] for a in artigos if a["veiculo"]})
        paises = len({a["pais"] for a in artigos if a["pais"]})
        mesmo = next((e for e in existentes
                      if len(hashes & set(e["dados"].get("hashes") or [])) >= min(3, len(hashes))), None)
        if mesmo:
            hashes |= set(mesmo["dados"].get("hashes") or [])
        dados = {
            "hashes": sorted(hashes), "artigos": len(hashes), "veiculos": veiculos[:12],
            "outros": [{"titulo": a["titulo"], "link": a["link"], "veiculo": a["veiculo"]}
                       for a in artigos if a is not rep][:5],
        }
        trecho = (f"{len(hashes)} artigos em {len(veiculos)} veículos"
                  + (f", {paises} {'país' if paises == 1 else 'países'}" if paises else ""))
        params = [radar["usuario_id"], radar["id"], rep["titulo"], rep["link"], rep["veiculo"], trecho,
                  json.dumps(dados, ensure_ascii=False)]
        if mesmo:
            item_id = db.consultar(
                "update itens set titulo = $3, link = $4, fonte = $5, trecho = $6, dados = $7::jsonb "
                "where id = $8 and usuario_id = $1 and radar_id = $2 returning id", params + [mesmo["id"]])[0]["id"]
        else:
            item_id = db.consultar(
                "insert into itens (usuario_id, radar_id, tipo, titulo, link, fonte, trecho, dados, hash) "
                "values ($1, $2, 'noticia', $3, $4, $5, $6, $7::jsonb, $8) "
                "on conflict (usuario_id, hash) do update set titulo = excluded.titulo, link = excluded.link, "
                "fonte = excluded.fonte, trecho = excluded.trecho, dados = excluded.dados returning id",
                params + [f"assunto:{radar['id']}:{rep['hash']}"])[0]["id"]
            existentes.append({"id": item_id, "dados": dados})
        # Pico é do tema (o volume do radar inteiro); alcance é do assunto: uma operação da PF
        # não vira "global" só porque o tema Bitcoin saiu em 25 países. Sem artigo do GDELT no
        # grupo, o alcance do assunto é desconhecido. Fica a medida do pico do assunto: ela não
        # encolhe quando o dia acalma.
        paises_assunto = paises or None
        rotulo, _ = noticias.alcance(paises_assunto)
        db.consultar(
            "insert into medidas (item_id, volume_24h, media_30d, pico, paises, alcance, magnitude) "
            "values ($1, $2, $3, $4, $5, $6, $7) on conflict (item_id) do update set "
            "volume_24h = excluded.volume_24h, media_30d = excluded.media_30d, pico = excluded.pico, "
            "paises = excluded.paises, alcance = excluded.alcance, magnitude = excluded.magnitude, "
            "medido_em = now() where medidas.magnitude is null or excluded.magnitude >= medidas.magnitude",
            [item_id, medida["volume_24h"], medida["media_30d"], medida["pico"], paises_assunto,
             rotulo, noticias.magnitude(medida["pico"], paises_assunto)])
    return len(grupos)


def coletar(db: Neon, radar_ids: list[int] | None = None) -> dict[str, Any]:
    filtro = " and id in (select (jsonb_array_elements_text($1::jsonb))::bigint)" if radar_ids else ""
    radares = db.consultar(
        "select id, usuario_id, nome, to_jsonb(palavras_chave) as palavras, config from radares "
        "where tipo in ('interesse', 'evento') and ativo and encerrado_em is null" + filtro + " order by id",
        [json.dumps(radar_ids)] if radar_ids else [])

    resumo: dict[str, Any] = {"radares": 0, "artigos_novos": 0, "assuntos": 0, "falhas": []}
    for radar in radares:
        palavras = [p for p in radar["palavras"] if p.strip()]
        if not palavras:
            continue
        radar["palavras"] = palavras
        fontes = [("rss", noticias.url_google_news(palavras, e), _ler_rss) for e in noticias.EDICOES]
        fontes.append(("gdelt", noticias.url_gdelt(radar["config"] or {}, palavras), _ler_gdelt))

        artigos, estados, gdelt_ok = [], [], False
        for tipo, url, ler in fontes:
            try:
                artigos += ler(url)
                estados.append((tipo, url, None))
                gdelt_ok = gdelt_ok or tipo == "gdelt"
            except noticias.ErroFonte as exc:
                estados.append((tipo, url, str(exc)[:300]))
                resumo["falhas"].append(f"{radar['nome']}/{tipo}: {exc}")
        _registrar_fontes(db, radar["id"], estados)

        resumo["artigos_novos"] += _gravar_artigos(db, radar["id"], artigos)
        medida = _medir(db, radar["id"], gdelt_ok)
        resumo["assuntos"] += _gravar_assuntos(db, radar, medida)
        resumo["radares"] += 1
        print(f"{radar['nome']}: {len(artigos)} lidos, magnitude {medida['magnitude']} "
              f"(volume {medida['volume_24h']}, pico {medida['pico']}x, {medida['paises']} países)")

    db.consultar(f"delete from artigos where coletado_em < now() - interval '{DIAS_GUARDA_ARTIGOS} days'")
    return resumo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--radar", type=int, action="append", help="Só este radar (pode repetir).")
    args = ap.parse_args(argv)
    carregar_env()
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL não definido.")
    resumo = coletar(Neon(os.environ["DATABASE_URL"]), args.radar)
    print(json.dumps(resumo, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
