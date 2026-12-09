#!/usr/bin/env python3
"""Cofre de chaves (docs/PLANO-F3C-FOCO-COFRE.md §1).

TODAS as chaves do monitor (IA, Apify, Resend, Cloudflare, Vercel, Hugging Face, Healthchecks,
GitHub, cron-job.org) ficam no banco, cifradas com `pgp_sym_encrypt`, cada uma com a etiqueta da conta onde
foi criada. Fora do cofre só ficam DATABASE_URL e COFRE_CHAVE, que abrem o próprio cofre.
A senha-mestra vive na Vercel, no GitHub e no .env local; a decifração é no SQL e o valor nunca
é impresso.

    python free-tier-watch/cofre.py listar                     # provedor, conta, final, saúde
    python free-tier-watch/cofre.py importar ARQUIVO.env ...   # cadastra as chaves de .env locais
    python free-tier-watch/cofre.py limpar ARQUIVO.env ...     # tira do .env o que já está no cofre
    python free-tier-watch/cofre.py exportar --github          # Actions: põe as chaves no $GITHUB_ENV

Uso pelo pipeline: `ativar(db)` no começo (chaves de IA na fila do resumir.py e as demais no
ambiente) e `registrar(db)` no fim (o que funcionou e o último erro de cada chave de IA).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resumir  # noqa: E402
from neon import Neon  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Provedor -> variável de ambiente que o resto do código (e o servicos.yaml) lê.
AMBIENTE = {
    "groq": "GROQ_API_KEY", "cerebras": "CEREBRAS_API_KEY", "nvidia": "NVIDIA_API_KEY",
    "mistral": "MISTRAL_API_KEY", "gemini": "GEMINI_API_KEY", "openrouter": "OPENROUTER_API_KEY",
    "xai": "XAI_API_KEY", "apify": "APIFY_TOKEN", "resend": "RESEND_API_KEY",
    "cloudflare": "CLOUDFLARE_API_TOKEN", "vercel": "VERCEL_TOKEN", "huggingface": "HUGGINGFACE_API_KEY",
    "healthchecks": "HEALTHCHECKS_PING_URL", "github": "GITHUB_TOKEN_CRON_JOB_ORG",
    "kilo": "KILO_API_KEY", "cronjob": "CRONJOB_API_KEY",
}
PROVEDORES = tuple(AMBIENTE)
IA = {"groq", "cerebras", "nvidia", "mistral", "gemini", "openrouter", "xai", "kilo"}
CONTA_CLOUDFLARE = "CLOUDFLARE_ACCOUNT_ID"

# Prefixo -> provedor. Sem prefixo (Mistral, Vercel, Kilo, cron-job.org), vale o nome da variável ou a escolha na tela.
PREFIXOS = (("gsk_", "groq"), ("csk-", "cerebras"), ("nvapi-", "nvidia"), ("AIza", "gemini"), ("AQ.", "gemini"),
            ("sk-or-", "openrouter"), ("xai-", "xai"), ("apify_api_", "apify"), ("re_", "resend"),
            ("hf_", "huggingface"), ("ghp_", "github"), ("github_pat_", "github"),
            ("https://hc-ping.com/", "healthchecks"))

# Nome da variável nos .env -> provedor (GEMINI_API_KEY_2, TOKEN_APIFY, VERCEL_TOKEN etc.).
_NOMES = {"GROQ": "groq", "CEREBRAS": "cerebras", "NVIDIA": "nvidia", "MISTRAL": "mistral", "GEMINI": "gemini",
          "OPENROUTER": "openrouter", "XAI": "xai", "APIFY": "apify", "RESEND": "resend", "CLOUDFLARE": "cloudflare",
          "VERCEL": "vercel", "HUGGINGFACE": "huggingface", "HEALTHCHECKS": "healthchecks", "GITHUB": "github",
          "KILO": "kilo", "CRONJOB": "cronjob"}
VARIAVEL = re.compile(r"^(?:TOKEN_)?(" + "|".join(_NOMES) + r")(?:_[A-Z]+)*(?:_\d+)?$")
NAO_SAO_CHAVES = {CONTA_CLOUDFLARE}
CONTA_NO_COMENTARIO = re.compile(r"^#\s*conta\s+(.+?)\s*$", re.I)


def provedor_de(valor: str, variavel: str | None = None) -> str | None:
    for prefixo, prov in PREFIXOS:
        if valor.startswith(prefixo):
            return prov
    m = VARIAVEL.match(variavel or "")
    return _NOMES[m.group(1)] if m and variavel not in NAO_SAO_CHAVES else None


def _senha() -> str | None:
    return (os.environ.get("COFRE_CHAVE") or "").strip() or None


def carregar(db: Neon, senha: str) -> list[dict[str, Any]]:
    """Chaves ativas, decifradas, as mais saudáveis primeiro dentro de cada provedor. A que a senha
    não abre volta com valor nulo, para não derrubar as outras."""
    return db.consultar(
        "select id, provedor, rotulo, conta_id, decifrar(segredo, $1) as valor, modelo from chaves where ativo "
        "order by falhas, ultimo_ok_em desc nulls last, id", [senha])


def ambiente(chaves: list[dict[str, Any]]) -> dict[str, str]:
    """Variável -> valor: a chave mais saudável de cada provedor (e o ID da conta da Cloudflare)."""
    saida: dict[str, str] = {}
    for c in chaves:
        var = AMBIENTE.get(c["provedor"])
        if var and var not in saida and c.get("valor") is not None:  # ilegível não toma o lugar da boa
            saida[var] = c["valor"]
            if c["provedor"] == "cloudflare" and c.get("conta_id"):
                saida[CONTA_CLOUDFLARE] = c["conta_id"]
    return saida


def ativar(db: Neon) -> tuple[list[dict[str, Any]], str]:
    """Chaves de IA na frente da fila do resumir.py e as demais no ambiente (o cofre manda: um
    valor antigo no ambiente é trocado). Sem senha-mestra ou com erro, segue com o ambiente."""
    senha = _senha()
    if not senha:
        return [], "cofre: COFRE_CHAVE ausente, só chaves do ambiente"
    try:
        todas = carregar(db, senha)
    except Exception as exc:  # tabela ainda não migrada
        return [], f"cofre indisponível ({type(exc).__name__}), só chaves do ambiente"
    chaves = [c for c in todas if c["valor"] is not None]
    ilegiveis = len(todas) - len(chaves)
    if todas and not chaves:
        return [], "cofre indisponível (a senha não abre nenhuma chave), só chaves do ambiente"
    resumir.usar_chaves([c for c in chaves if c["provedor"] in IA])
    os.environ.update(ambiente(chaves))
    por: dict[str, int] = {}
    for c in chaves:
        por[c["provedor"]] = por.get(c["provedor"], 0) + 1
    relato = "cofre: " + (", ".join(f"{p} {n}" for p, n in sorted(por.items())) or "vazio")
    return chaves, relato + (f"; {ilegiveis} ilegível(is), guarde de novo na tela" if ilegiveis else "")


def token(chaves: list[dict[str, Any]], provedor: str) -> str | None:
    return next((c["valor"] for c in chaves if c["provedor"] == provedor), None)


def registrar(db: Neon, uso: dict[int, str | None] | None = None) -> None:
    """Grava a saúde de cada chave usada na rodada: erro soma uma falha, sucesso zera as falhas."""
    uso = resumir.uso if uso is None else uso
    if not uso:
        return
    db.consultar(
        "update chaves c set "
        "ultimo_ok_em = case when x.erro is null then now() else c.ultimo_ok_em end, "
        "ultimo_erro_em = case when x.erro is null then c.ultimo_erro_em else now() end, "
        "ultimo_erro = coalesce(x.erro, c.ultimo_erro), "
        "falhas = case when x.erro is null then 0 else c.falhas + 1 end "
        "from jsonb_to_recordset($1::jsonb) as x(id bigint, erro text) where c.id = x.id",
        [json.dumps([{"id": i, "erro": (e[:200] if e else None)} for i, e in uso.items()], ensure_ascii=False)])
    uso.clear()


def cadastrar(db: Neon, senha: str, chaves: list[dict[str, Any]]) -> int:
    """Cadastra [{provedor, valor, rotulo?, conta_id?}]; a mesma chave não entra duas vezes, mas
    ganha a etiqueta e o ID de conta se ainda não tinha. Devolve quantas entraram."""
    # A mesma chave repetida no lote (dois .env, duas variáveis) entra uma vez só.
    unicas = {c["valor"]: c for c in reversed(chaves) if c.get("provedor") in PROVEDORES and c.get("valor")}
    linhas = [{"provedor": c["provedor"], "valor": c["valor"], "rotulo": c.get("rotulo"), "conta_id": c.get("conta_id")}
              for c in reversed(unicas.values())]
    if not linhas:
        return 0
    feitas = db.consultar(
        "insert into chaves (provedor, segredo, final, impressao, rotulo, conta_id) "
        "select x.provedor, pgp_sym_encrypt(x.valor, $2), right(x.valor, 4), digest(x.valor, 'sha256'), x.rotulo, x.conta_id "
        "from jsonb_to_recordset($1::jsonb) as x(provedor text, valor text, rotulo text, conta_id text) "
        "on conflict (impressao) do update set rotulo = coalesce(chaves.rotulo, excluded.rotulo), "
        "conta_id = coalesce(chaves.conta_id, excluded.conta_id) "
        "returning id, (xmax = 0) as nova", [json.dumps(linhas, ensure_ascii=False), senha])
    return sum(1 for f in feitas if f["nova"])


def _linhas_env(caminho: Path):
    """(número, nome, valor, conta da seção) de cada linha `NOME=valor` de um .env."""
    conta = None
    for n, linha in enumerate(caminho.read_text(encoding="utf-8", errors="replace").splitlines()):
        m = CONTA_NO_COMENTARIO.match(linha.strip())
        if m:
            conta = m.group(1)
            continue
        if "=" not in linha or linha.lstrip().startswith("#"):
            continue
        nome, valor = linha.split("=", 1)
        yield n, nome.strip().removeprefix("export ").strip(), valor.strip().strip('"').strip("'"), conta


def ler_env(caminho: Path) -> list[dict[str, Any]]:
    """Chaves de um .env, com a conta do comentário "# Conta X" que abre a seção. Valores
    separados por vírgula viram várias chaves; CLOUDFLARE_ACCOUNT_ID vai junto do token."""
    achadas, conta_cloudflare = [], None
    for _, nome, valor, conta in _linhas_env(caminho):
        if nome == CONTA_CLOUDFLARE:
            conta_cloudflare = valor or None
            continue
        if not VARIAVEL.match(nome) and not any(valor.startswith(p) for p, _ in PREFIXOS):
            continue
        for v in valor.split(","):
            v = v.strip()
            prov = provedor_de(v, nome)
            if prov and len(v) >= 16:
                achadas.append({"provedor": prov, "valor": v, "rotulo": conta, "variavel": nome})
    for c in achadas:
        if c["provedor"] == "cloudflare":
            c["conta_id"] = conta_cloudflare
    return achadas


def limpar(db: Neon, caminho: Path) -> list[str]:
    """Tira do .env as linhas cujas chaves TODAS já estão no cofre (conferido pela impressão
    sha256) e o CLOUDFLARE_ACCOUNT_ID, se o token guardou a conta. Devolve os nomes tirados."""
    impressoes = {l["h"] for l in db.consultar("select encode(impressao, 'hex') as h from chaves")}
    contas = {l["conta_id"] for l in db.consultar("select conta_id from chaves where conta_id is not null")}
    tirar, nomes = set(), []
    for n, nome, valor, _ in _linhas_env(caminho):
        partes = [v.strip() for v in valor.split(",") if v.strip()]
        guardadas = partes and all(hashlib.sha256(v.encode()).hexdigest() in impressoes for v in partes)
        if (provedor_de(partes[0] if partes else "", nome) and guardadas) or (nome == CONTA_CLOUDFLARE and valor in contas):
            tirar.add(n)
            nomes.append(nome)
    if tirar:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
        caminho.write_text("\n".join(l for i, l in enumerate(linhas) if i not in tirar) + "\n", encoding="utf-8")
    return nomes


def exportar_github(chaves: list[dict[str, Any]]) -> list[str]:
    """Actions: mascara cada valor no log e grava as variáveis no $GITHUB_ENV para os passos seguintes."""
    variaveis = ambiente(chaves)
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as saida:
        for var, valor in variaveis.items():
            print(f"::add-mask::{valor}")
            saida.write(f"{var}={valor}\n")
    return sorted(variaveis)


def main(argv: list[str] | None = None) -> int:
    from watch import carregar_env
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("comando", choices=["listar", "importar", "limpar", "exportar"])
    ap.add_argument("arquivos", nargs="*", type=Path)
    ap.add_argument("--github", action="store_true", help="exportar: grava no $GITHUB_ENV.")
    args = ap.parse_args(argv)
    carregar_env()
    senha, url = _senha(), os.environ.get("DATABASE_URL")
    if not (senha and url):
        raise SystemExit("Defina DATABASE_URL e COFRE_CHAVE.")
    db = Neon(url)
    if args.comando == "exportar":
        if not args.github:
            raise SystemExit("Use --github (só no Actions): o valor das chaves nunca vai para a tela.")
        print("cofre exportado:", ", ".join(exportar_github(carregar(db, senha))))
        return 0
    if args.comando == "importar":
        achadas = [c for a in args.arquivos for c in ler_env(a)]
        print(f"lidas {len(achadas)} chave(s); cadastradas {cadastrar(db, senha, achadas)} nova(s)")
    if args.comando == "limpar":
        for a in args.arquivos:
            print(f"{a}: tiradas {', '.join(limpar(db, a)) or 'nenhuma'}")
    for c in db.consultar("select provedor, rotulo, final, ativo, falhas, ultimo_ok_em, ultimo_erro, conta_id is not null as conta "
                          "from chaves order by provedor, id"):
        print(f"{c['provedor']:<12} {c['rotulo'] or '(sem conta)':<16} …{c['final']}  "
              f"{'ativa' if c['ativo'] else 'desligada'}{' +conta' if c['conta'] else ''}  falhas {c['falhas']}"
              f"  ok {str(c['ultimo_ok_em'] or '-')[:16]}  {('erro: ' + c['ultimo_erro'][:60]) if c['ultimo_erro'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
