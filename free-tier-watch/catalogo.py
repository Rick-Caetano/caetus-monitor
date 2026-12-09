#!/usr/bin/env python3
"""Catálogo de provedores de IA com plano grátis (tabelas provedores_ia, modelos_ia, mudancas_ia).

O monitor mantém a lista; os outros projetos leem o JSON exportado. Provedor novo entra como
candidato e só passa a aprovado com o OK do dono na tela IA do painel.

    python free-tier-watch/catalogo.py listar
    python free-tier-watch/catalogo.py semear ARQUIVO.json     # carga inicial (pesquisa com fonte)
    python free-tier-watch/catalogo.py exportar [--saida CAMINHO]  # padrão: ~/.ai-agents/catalogo-ia.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from neon import Neon  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SAIDA_PADRAO = Path.home() / ".ai-agents" / "catalogo-ia.json"
GRATIS = {"sim", "limitado", "credito_inicial", "nao", "encerrado", "nao_confirmado"}
# Os que o monitor já usa (cofre e servicos.yaml) entram aprovados na semente; o resto espera o OK.
JA_USADOS = {"groq", "openrouter", "cerebras", "nvidia", "gemini", "mistral", "kilo", "xai", "cloudflare", "huggingface"}
# Campos de cada item que vão para `dados` (o resto do item é coluna ou é ignorado).
CAMPOS_DADOS = ["site", "api_compativel_openai", "base_url", "precisa_cartao", "limites", "modelos_gratis_destaque",
                "capacidades", "paginas_politica", "endpoint_modelos", "confiavel", "observacao", "fonte"]
APELIDOS = {"google-gemini": "gemini", "google": "gemini", "nvidia-nim": "nvidia", "cloudflare-workers-ai": "cloudflare",
            "hugging-face": "huggingface", "huggingface-inference": "huggingface", "kilo-code": "kilo", "mistral-ai": "mistral",
            "mistral-la-plateforme": "mistral", "huggingface-inference-providers": "huggingface", "nebius": "nebius-token-factory",
            "alibaba-cloud-international-model-studio": "alibaba-model-studio", "alibaba-cloud-model-studio": "alibaba-model-studio"}


def ident(texto: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")[:40]
    return APELIDOS.get(s, s)


def normalizar(item: dict[str, Any]) -> dict[str, Any] | None:
    """Item da pesquisa -> linha do catálogo. Sem id ou nome, não entra."""
    pid = ident(str(item.get("id") or item.get("nome") or ""))
    nome = str(item.get("nome") or "").strip()
    if not pid or not nome:
        return None
    gratis = str(item.get("gratis") or "nao_confirmado").strip().lower()
    return {
        "id": pid,
        "nome": nome[:80],
        "gratis": gratis if gratis in GRATIS else "nao_confirmado",
        "dados": {k: item[k] for k in CAMPOS_DADOS if item.get(k) not in (None, "", [])},
        "conferido_em": item.get("conferido_em"),
    }


def gravar(db: Neon, item: dict[str, Any], origem: str, estado: str = "candidato") -> str | None:
    """Insere ou atualiza um provedor sem mexer no estado decidido pelo dono. Registra em mudancas_ia
    o provedor novo e a troca de situação do grátis. Devolve 'novo', 'mudou' ou None."""
    p = normalizar(item)
    if not p:
        return None
    antes = db.consultar("select gratis from provedores_ia where id = $1", [p["id"]])
    db.consultar(
        "insert into provedores_ia (id, nome, estado, gratis, dados, origem, conferido_em) "
        "values ($1, $2, $3, $4, $5::jsonb, $6, coalesce($7::timestamptz, now())) "
        "on conflict (id) do update set nome = excluded.nome, gratis = excluded.gratis, "
        "dados = provedores_ia.dados || excluded.dados, conferido_em = excluded.conferido_em, atualizado_em = now()",
        [p["id"], p["nome"], estado, p["gratis"], json.dumps(p["dados"], ensure_ascii=False), origem, p["conferido_em"]])
    if not antes:
        db.consultar("insert into mudancas_ia (provedor_id, tipo, detalhe) values ($1, 'provedor_novo', $2)",
                     [p["id"], f"{p['nome']} entrou no catálogo ({origem}), grátis: {p['gratis']}"])
        return "novo"
    if antes[0]["gratis"] != p["gratis"] and p["gratis"] != "nao_confirmado":
        db.consultar("insert into mudancas_ia (provedor_id, tipo, detalhe) values ($1, 'gratis_mudou', $2)",
                     [p["id"], f"{p['nome']}: grátis {antes[0]['gratis']} -> {p['gratis']}"])
        return "mudou"
    return None


def semear(db: Neon, itens: list[dict[str, Any]]) -> dict[str, int]:
    conta = {"novo": 0, "mudou": 0, "igual": 0}
    for item in itens:
        p = normalizar(item)
        if not p:
            continue
        r = gravar(db, item, "semente", "aprovado" if p["id"] in JA_USADOS else "candidato")
        conta[r or "igual"] += 1
    return conta


def montar(db: Neon) -> dict[str, Any]:
    """O JSON que os outros projetos leem: aprovados com os modelos vistos, e candidatos à parte."""
    provs = db.consultar("select id, nome, estado, gratis, dados, conferido_em from provedores_ia "
                         "where estado <> 'recusado' order by estado, id")
    mods = db.consultar("select provedor_id, modelo, gratis from modelos_ia where saiu_em is null order by modelo")
    por: dict[str, list[dict[str, Any]]] = {}
    for m in mods:
        por.setdefault(m["provedor_id"], []).append({"id": m["modelo"], "gratis": m["gratis"]})

    def linha(p: dict[str, Any]) -> dict[str, Any]:
        dados = p["dados"] if isinstance(p["dados"], dict) else json.loads(p["dados"] or "{}")
        return {"id": p["id"], "nome": p["nome"], "gratis": p["gratis"], **dados,
                "modelos": por.get(p["id"], []), "conferido_em": str(p["conferido_em"] or "")[:10]}

    return {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fonte": "caetus-monitor (tabela provedores_ia); só os aprovados pelo dono valem para uso",
        "provedores": [linha(p) for p in provs if p["estado"] == "aprovado"],
        "candidatos": [linha(p) for p in provs if p["estado"] == "candidato"],
    }


def exportar(db: Neon, saida: Path = SAIDA_PADRAO) -> Path:
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp = saida.with_suffix(".tmp")
    tmp.write_text(json.dumps(montar(db), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(saida)
    return saida


def main(argv: list[str] | None = None) -> int:
    from watch import carregar_env
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("comando", choices=["listar", "semear", "exportar"])
    ap.add_argument("arquivo", nargs="?", type=Path)
    ap.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    args = ap.parse_args(argv)
    carregar_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Defina DATABASE_URL.")
    db = Neon(url)
    if args.comando == "semear":
        if not args.arquivo:
            raise SystemExit("Informe o JSON da pesquisa.")
        itens = json.loads(args.arquivo.read_text(encoding="utf-8"))
        print("semente:", semear(db, itens if isinstance(itens, list) else itens.get("provedores", [])))
    if args.comando == "exportar":
        print("catálogo gravado em", exportar(db, args.saida))
        return 0
    for p in db.consultar("select id, estado, gratis, conferido_em from provedores_ia order by estado, id"):
        print(f"{p['id']:<16} {p['estado']:<10} {p['gratis']:<16} {str(p['conferido_em'] or '-')[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
