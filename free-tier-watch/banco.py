#!/usr/bin/env python3
"""Ponte entre a pasta `estado/` do free-tier-watch e o Neon.

O miolo (`watch.py`, `enviar_email.py`) continua lendo e gravando arquivos. Este script
entra nas duas pontas do workflow:

    python free-tier-watch/banco.py migrar               # aplica sql/NNNN_*.sql pendentes
    python free-tier-watch/banco.py importar-servicos    # servicos.yaml -> radares
    python free-tier-watch/banco.py baixar --dir estado  # ANTES da checagem
    python free-tier-watch/banco.py subir --dir estado --resultado resultado.json
                                                         # DEPOIS do e-mail (regra de ouro 2)

Conexão em `DATABASE_URL`; dono em `AVISO_EMAIL_PARA` (ou `--email`). Só biblioteca padrão.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from neon import ErroNeon, Neon  # noqa: E402
from watch import RAIZ, SKILL_DIR, carregar_env, ler_registro  # noqa: E402

PASTA_SQL = RAIZ / "sql"
REGISTRO_JSON = "registro.json"
CONTROLE = "_email.json"  # mesmo nome de enviar_email.ARQUIVO_CONTROLE
DESTINO = "_destino.json"  # lido por enviar_email.destinos()


def dividir_sql(texto: str) -> list[str]:
    """Uma instrução por item: a API HTTP do Neon roda uma por consulta.
    O `;` dentro de um corpo `$$ ... $$` (função) não corta a instrução."""
    sem_comentario = "\n".join(l.split("--")[0] for l in texto.splitlines())
    partes, atual = [], ""
    for i, trecho in enumerate(sem_comentario.split("$$")):
        if i % 2:  # dentro do corpo
            atual += "$$" + trecho + "$$"
            continue
        pedacos = trecho.split(";")
        pedacos[0] = atual + pedacos[0]
        partes += pedacos[:-1]
        atual = pedacos[-1]
    partes.append(atual)
    return [" ".join(p.split()) for p in partes if p.strip()]


def hash_mudanca(nome: str, mudancas: list[str], quando: date) -> str:
    """Mesma mudança na mesma semana = mesmo item (segunda e a reserva de terça, ou o
    e-mail que falhou e foi detectado de novo). Na semana seguinte, é item novo."""
    ano, semana, _ = quando.isocalendar()
    return hashlib.sha256(json.dumps([nome, mudancas, f"{ano}-W{semana}"], ensure_ascii=False).encode()).hexdigest()


def migrar(db: Neon, pasta: Path = PASTA_SQL) -> list[str]:
    db.consultar("create table if not exists schema_migracoes ("
                 "versao text primary key, aplicada_em timestamptz not null default now())")
    feitas = {r["versao"] for r in db.consultar("select versao from schema_migracoes")}
    aplicadas = []
    for arquivo in sorted(pasta.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        if arquivo.stem in feitas:
            continue
        instrucoes = [(s, []) for s in dividir_sql(arquivo.read_text(encoding="utf-8"))]
        db.lote(instrucoes + [("insert into schema_migracoes (versao) values ($1)", [arquivo.stem])])
        aplicadas.append(arquivo.stem)
    return aplicadas


def _usuario(db: Neon, email: str, criar: bool = False) -> dict[str, Any]:
    if criar:
        db.consultar("insert into usuarios (email) values ($1) on conflict (email) do nothing", [email])
    linhas = db.consultar("select id, controle, to_jsonb(emails_destino) as emails_destino from usuarios where email = $1", [email])
    if not linhas:
        raise ErroNeon(f"usuário {email} não existe no banco; rode importar-servicos")
    return linhas[0]


def importar_servicos(db: Neon, servicos: list[dict[str, Any]], email: str) -> int:
    uid = _usuario(db, email, criar=True)["id"]
    for s in servicos:
        projetos = list(s.get("projetos") or [])
        rid = db.consultar(
            "insert into radares (usuario_id, tipo, nome, critico, config) values ($1, 'servico', $2, $3, $4::jsonb) "
            "on conflict (usuario_id, tipo, nome) do update set critico = excluded.critico, "
            "config = excluded.config, atualizado_em = now() returning id",
            [uid, s["nome"], bool(s.get("critico")), json.dumps(s, ensure_ascii=False)],
        )[0]["id"]
        db.lote([
            ("insert into projetos (usuario_id, nome) select $1, jsonb_array_elements_text($2::jsonb) "
             "on conflict (usuario_id, nome) do nothing", [uid, json.dumps(projetos)]),
            ("delete from radar_projetos where radar_id = $1", [rid]),
            ("insert into radar_projetos (radar_id, projeto_id) select $1, id from projetos "
             "where usuario_id = $2 and nome in (select jsonb_array_elements_text($3::jsonb))",
             [rid, uid, json.dumps(projetos)]),
        ])
    return len(servicos)


def baixar(db: Neon, email: str, pasta: Path) -> int:
    usuario = _usuario(db, email)
    pasta.mkdir(parents=True, exist_ok=True)
    radares = db.consultar(
        "select r.nome, r.critico, r.config, r2.dados as retrato, "
        "coalesce((select jsonb_agg(p.nome order by p.nome) from radar_projetos rp "
        "join projetos p on p.id = rp.projeto_id where rp.radar_id = r.id), '[]'::jsonb) as projetos "
        "from radares r left join retratos r2 on r2.radar_id = r.id "
        "where r.usuario_id = $1 and r.tipo = 'servico' and r.ativo order by r.id",
        [usuario["id"]],
    )
    registro = []
    for r in radares:
        registro.append({**r["config"], "nome": r["nome"], "critico": r["critico"], "projetos": r["projetos"]})
        if r["retrato"] is not None:
            (pasta / f"{r['nome']}.json").write_text(
                json.dumps(r["retrato"], ensure_ascii=False, indent=2), encoding="utf-8")
    (pasta / REGISTRO_JSON).write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    # to_jsonb: a API HTTP do Neon devolve text[] vazio como [""], o JSON vem certo.
    if usuario["emails_destino"]:
        (pasta / DESTINO).write_text(json.dumps(usuario["emails_destino"], ensure_ascii=False), encoding="utf-8")
    if usuario["controle"]:
        (pasta / CONTROLE).write_text(json.dumps(usuario["controle"], ensure_ascii=False, indent=2), encoding="utf-8")
    return len(registro)


def subir(db: Neon, email: str, pasta: Path, resultado: dict[str, Any], hoje: date | None = None) -> dict[str, Any]:
    hoje = hoje or datetime.now(timezone.utc).date()
    usuario = _usuario(db, email)
    uid = usuario["id"]
    ids = {r["nome"]: r["id"] for r in db.consultar(
        "select id, nome from radares where usuario_id = $1 and tipo = 'servico'", [uid])}

    retratos = []
    for arquivo in sorted(pasta.glob("*.json")):
        if arquivo.name in (CONTROLE, REGISTRO_JSON, DESTINO) or arquivo.stem not in ids:
            continue
        retratos.append((
            "insert into retratos (radar_id, dados) values ($1, $2::jsonb) on conflict (radar_id) "
            "do update set dados = excluded.dados, atualizado_em = now()",
            [ids[arquivo.stem], arquivo.read_text(encoding="utf-8")],
        ))
    if retratos:
        db.lote(retratos)

    controle_novo = {}
    if (pasta / CONTROLE).exists():
        controle_novo = json.loads((pasta / CONTROLE).read_text(encoding="utf-8"))
        db.consultar("update usuarios set controle = $2::jsonb where id = $1",
                     [uid, json.dumps(controle_novo, ensure_ascii=False)])

    hashes, novos = [], 0
    for s in resultado.get("servicos", []):
        if not s.get("mudancas"):
            continue
        h = hash_mudanca(s["nome"], s["mudancas"], hoje)
        hashes.append(h)
        dados = {k: s.get(k) for k in ("mudancas", "estado", "critico", "projetos", "detalhe")}
        novos += len(db.consultar(
            "insert into itens (usuario_id, radar_id, tipo, titulo, trecho, dados, hash) "
            "values ($1, $2, 'mudanca', $3, $4, $5::jsonb, $6) on conflict (usuario_id, hash) do nothing returning id",
            [uid, ids.get(s["nome"]), f"{s['nome']} mudou", "\n".join(s["mudancas"])[:500],
             json.dumps(dados, ensure_ascii=False), h],
        ))

    envio = bool(controle_novo.get("ultimo_envio")) and \
        controle_novo.get("ultimo_envio") != (usuario["controle"] or {}).get("ultimo_envio")
    if envio:
        eid = db.consultar("insert into envios (usuario_id, tipo, enviado_em) values ($1, 'servicos', $2) returning id",
                           [uid, controle_novo["ultimo_envio"]])[0]["id"]
        if hashes:
            db.consultar("insert into envio_itens (envio_id, item_id) select $1, id from itens "
                         "where usuario_id = $2 and hash in (select jsonb_array_elements_text($3::jsonb))",
                         [eid, uid, json.dumps(hashes)])
    return {"retratos": len(retratos), "itens_novos": novos, "envio": envio}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("comando", choices=["migrar", "importar-servicos", "baixar", "subir"])
    ap.add_argument("--dir", type=Path, help="Pasta de estado (baixar/subir).")
    ap.add_argument("--resultado", type=Path, help="Saída de watch.py check --json (subir).")
    ap.add_argument("--email", help="Dono no banco (padrão: AVISO_EMAIL_PARA).")
    args = ap.parse_args(argv)

    carregar_env()
    url = os.environ.get("DATABASE_URL")
    email = args.email or os.environ.get("AVISO_EMAIL_PARA")
    if not url:
        raise SystemExit("DATABASE_URL não definido.")
    if args.comando != "migrar" and not email:
        raise SystemExit("Informe --email ou defina AVISO_EMAIL_PARA.")
    db = Neon(url)

    if args.comando == "migrar":
        print("Migrações aplicadas:", ", ".join(migrar(db)) or "nenhuma (banco em dia)")
    elif args.comando == "importar-servicos":
        print(importar_servicos(db, ler_registro(SKILL_DIR / "servicos.yaml"), email), "serviços importados")
    elif args.comando == "baixar":
        if not args.dir:
            raise SystemExit("Informe --dir.")
        print(baixar(db, email, args.dir), "serviços baixados do banco para", args.dir)
    else:
        if not args.dir or not args.resultado:
            raise SystemExit("Informe --dir e --resultado.")
        resultado = json.loads(args.resultado.read_text(encoding="utf-8"))
        print("Gravado no banco:", subir(db, email, args.dir, resultado))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
