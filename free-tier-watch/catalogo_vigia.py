#!/usr/bin/env python3
"""Vigia semanal de modelos, provedores candidatos e páginas de política de IA."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo  # noqa: E402
import cofre  # noqa: E402
from neon import Neon  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

TIMEOUT = 20
URL_README = "https://raw.githubusercontent.com/raullenchai/free-llm-api-resources/main/README.md"
PUBLICOS = {"openrouter", "nvidia"}  # lista de modelos sem chave
ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/models",
    "mistral": "https://api.mistral.ai/v1/models",
    "cerebras": "https://api.cerebras.ai/v1/models",
    "xai": "https://api.x.ai/v1/models",
    "nvidia": "https://integrate.api.nvidia.com/v1/models",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
    "openrouter": "https://openrouter.ai/api/v1/models",
}
TITULOS_IGNORADOS = {
    "about", "additional resources", "changelog", "contents", "contributing", "disclaimer",
    "faq", "faq and support", "free provider", "free providers", "frequently asked questions",
    "index", "introduction", "license", "notes", "other resources", "other providers", "providers",
    "providers list", "readme", "table of contents", "updates", "warning", "warnings",
}
TITULO = re.compile(r"^\s*(#{2,3})\s+(.+?)\s*#*\s*$")
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?(https?://[^\s)>]+)" , re.I)
URL = re.compile(r"https?://[^\s<>\])]+", re.I)


def _baixar_json(url: str, cabecalhos: dict[str, str]) -> Any | None:
    # Sem User-Agent próprio o Groq responde 403 (bloqueia o "Python-urllib" padrão).
    req = urllib.request.Request(url, headers={"User-Agent": "caetus-monitor/1.0", **cabecalhos})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resposta:
        status = getattr(resposta, "status", None)
        if status is None and hasattr(resposta, "getcode"):
            status = resposta.getcode()
        if status is not None and not 200 <= int(status) < 300:
            return None
        return json.loads(resposta.read().decode("utf-8"))


def _baixar_texto(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "caetus-monitor/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resposta:
        status = getattr(resposta, "status", None)
        if status is None and hasattr(resposta, "getcode"):
            status = resposta.getcode()
        if status is not None and not 200 <= int(status) < 300:
            return None
        return resposta.read().decode("utf-8")


def _modelos_payload(provedor: str, payload: Any) -> list[tuple[str, bool | None]] | None:
    if not isinstance(payload, dict):
        return None
    campo = "models" if provedor == "gemini" else "data"
    linhas = payload.get(campo)
    if not isinstance(linhas, list):
        return None
    modelos: list[tuple[str, bool | None]] = []
    for linha in linhas:
        if not isinstance(linha, dict):
            continue
        if provedor == "gemini":
            metodos = linha.get("supportedGenerationMethods") or []
            if "generateContent" not in metodos:
                continue
            modelo = str(linha.get("name") or "")
            if modelo.startswith("models/"):
                modelo = modelo[len("models/"):]
            gratis = None
        else:
            modelo = str(linha.get("id") or "")
            gratis = None
            if provedor == "openrouter":
                precos = linha.get("pricing") or {}
                gratis = modelo.endswith(":free") or (
                    isinstance(precos, dict) and str(precos.get("prompt")) == "0"
                    and str(precos.get("completion")) == "0")
                gratis = True if gratis else None
        if modelo:
            modelos.append((modelo, gratis))
    return modelos


def ler_modelos(provedor: str, chave: str | None,
                endpoint_modelos: str | None = None) -> list[tuple[str, bool | None]] | None:
    """Lê IDs como o provedor espera recebê-los; falha de transporte não significa lista vazia."""
    provedor = provedor.lower()
    if provedor not in ENDPOINTS:
        return None
    if provedor not in PUBLICOS and not chave:
        return None
    url = endpoint_modelos or ENDPOINTS[provedor]
    if provedor == "gemini":
        cabecalhos = {"x-goog-api-key": chave or "", "Accept": "application/json"}
    elif not chave:
        cabecalhos = {"Accept": "application/json"}
    else:
        cabecalhos = {"Authorization": f"Bearer {chave}", "Accept": "application/json"}
    try:
        payload = _baixar_json(url, cabecalhos)
        if payload is None:
            return None
        return _modelos_payload(provedor, payload)
    except urllib.error.HTTPError as exc:
        exc.close()
        return None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


def _agrupar_mudanca(db: Neon, provedor_id: str, tipo: str, nomes: list[str]) -> None:
    if len(nomes) > 20:
        amostra = ", ".join(nomes[:10])
        restante = f" (+{len(nomes) - 10} outros)"
        detalhe = f"{len(nomes)} modelos {'entraram' if tipo == 'modelo_entrou' else 'saíram'}: {amostra}{restante}"
        db.consultar("insert into mudancas_ia (provedor_id, tipo, detalhe) values ($1, $2, $3)",
                     [provedor_id, tipo, detalhe])
        return
    for nome in nomes:
        db.consultar("insert into mudancas_ia (provedor_id, tipo, detalhe) values ($1, $2, $3)",
                     [provedor_id, tipo, nome])


def atualizar_modelos(db: Neon, provedor_id: str,
                      lista: list[tuple[str, bool | None]] | None) -> dict[str, int]:
    """Upsert do catálogo observado; a primeira leitura é uma linha de base silenciosa."""
    resultado = {"entraram": 0, "sairam": 0}
    if not lista:
        return resultado
    recebidos: dict[str, bool | None] = {}
    for modelo, gratis in lista:
        if modelo:
            recebidos[str(modelo)] = gratis
    if not recebidos:
        return resultado

    anteriores = db.consultar("select modelo, saiu_em from modelos_ia where provedor_id = $1", [provedor_id])
    ativos = {linha["modelo"] for linha in anteriores if linha.get("saiu_em") is None}
    primeira_leitura = not anteriores
    novos = [modelo for modelo in recebidos if modelo not in ativos]
    sairam = sorted(ativos - recebidos.keys())

    for modelo, gratis in recebidos.items():
        db.consultar(
            "insert into modelos_ia (provedor_id, modelo, gratis, visto_ultimo_em, saiu_em) "
            "values ($1, $2, $3, now(), null) on conflict (provedor_id, modelo) do update set "
            "gratis = excluded.gratis, visto_ultimo_em = now(), saiu_em = null",
            [provedor_id, modelo, gratis])
    for modelo in sairam:
        db.consultar("update modelos_ia set saiu_em = now() where provedor_id = $1 and modelo = $2 "
                     "and saiu_em is null", [provedor_id, modelo])

    if not primeira_leitura:
        if novos:
            _agrupar_mudanca(db, provedor_id, "modelo_entrou", novos)
        if sairam:
            _agrupar_mudanca(db, provedor_id, "modelo_saiu", sairam)
    resultado["entraram"] = 0 if primeira_leitura else len(novos)
    resultado["sairam"] = len(sairam)
    return resultado


def _titulo_limpo(texto: str) -> str:
    texto = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", texto)
    texto = re.sub(r"[`*_~]", "", texto)
    return re.sub(r"^\s*\d+[.)]\s*", "", html.unescape(texto)).strip()


def _primeiro_link(texto: str) -> str | None:
    for padrao in (LINK, URL):
        achado = padrao.search(texto)
        if achado:
            return achado.group(1) if padrao is LINK else achado.group(0)
    return None


def extrair_provedores(readme: str) -> list[tuple[str, str]]:
    """Extrai títulos de provedores e o primeiro link externo de cada seção Markdown."""
    linhas = readme.splitlines()
    secoes: list[tuple[int, int, str]] = []
    for i, linha in enumerate(linhas):
        match = TITULO.match(linha)
        if match:
            secoes.append((len(match.group(1)), i, _titulo_limpo(match.group(2))))
    resultado: list[tuple[str, str]] = []
    vistos: set[str] = set()
    for indice, (nivel, inicio, nome) in enumerate(secoes):
        titulo = nome.casefold().strip(" :.-")
        if (not nome or titulo in TITULOS_IGNORADOS or
                re.search(r"\b(?:warning|notice|disclaimer|index|contents)\b", titulo) or
                titulo.startswith(("note ", "important "))):
            continue
        fim = secoes[indice + 1][1] if indice + 1 < len(secoes) else len(linhas)
        link = _primeiro_link("\n".join(linhas[inicio + 1:fim]))
        ident = catalogo.ident(nome)
        if link and ident and ident not in vistos:
            resultado.append((nome, link))
            vistos.add(ident)
    return resultado


def descobrir(db: Neon) -> int:
    """Registra novos nomes como candidatos; nunca altera a aprovação do dono."""
    try:
        readme = _baixar_texto(URL_README)
    except urllib.error.HTTPError as exc:
        exc.close()
        return 0
    except (urllib.error.URLError, TimeoutError, OSError, UnicodeError, ValueError):
        return 0
    if not readme:
        return 0
    existentes = {catalogo.ident(str(linha["id"])) for linha in
                  db.consultar("select id from provedores_ia")}
    novos = 0
    for nome, site in extrair_provedores(readme):
        pid = catalogo.ident(nome)
        if not pid or pid in existentes:
            continue
        retorno = catalogo.gravar(db, {
            "id": pid,
            "nome": nome,
            "gratis": "nao_confirmado",
            "site": site,
            "fonte": [URL_README],
        }, "free-llm-api-resources", "candidato")
        if retorno == "novo":
            novos += 1
        existentes.add(pid)
    return novos


def _json_obj(valor: Any) -> dict[str, Any]:
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str):
        try:
            dados = json.loads(valor)
            return dados if isinstance(dados, dict) else {}
        except (json.JSONDecodeError, TypeError):
            return {}
    return {}


def garantir_politicas(db: Neon, usuario_id: Any) -> int:
    """Garante um radar de página para a primeira política de cada provedor aprovado."""
    provedores = db.consultar("select id, dados from provedores_ia where estado = 'aprovado'")
    criados = 0
    for provedor in provedores:
        paginas = _json_obj(provedor.get("dados")).get("paginas_politica") or []
        if isinstance(paginas, str):
            paginas = [paginas]
        if not isinstance(paginas, list) or not paginas or not paginas[0]:
            continue
        nome = f"politica-ia-{provedor['id']}"
        config = {"nome": nome, "tipo": "pagina", "url": str(paginas[0]), "critico": False,
                  "projetos": ["ai-router"]}
        linhas = db.consultar(
            "insert into radares (usuario_id, tipo, nome, critico, config) "
            "values ($1, 'servico', $2, false, $3::jsonb) "
            "on conflict (usuario_id, tipo, nome) do nothing returning id",
            [usuario_id, nome, json.dumps(config, ensure_ascii=False)])
        criados += len(linhas)
    return criados


def rodar(db: Neon) -> None:
    """Ativa o cofre, atualiza cada provedor aprovado, descobre candidatos e garante radares."""
    aprovados = db.consultar("select id, nome, dados from provedores_ia where estado = 'aprovado' order by id")
    try:
        chaves, _ = cofre.ativar(db)
    except Exception as exc:
        chaves = []
        print(f"cofre indisponível ({type(exc).__name__}); provedores sem chave serão pulados")

    for provedor in aprovados:
        pid = str(provedor["id"])
        if pid not in ENDPOINTS:
            continue
        try:
            dados = _json_obj(provedor.get("dados"))
            chave = cofre.token(chaves, pid)
            modelos = ler_modelos(pid, chave, dados.get("endpoint_modelos"))
            if modelos is None:
                print(f"{pid}: leitura indisponível")
                continue
            alteracoes = atualizar_modelos(db, pid, modelos)
            if alteracoes["entraram"] or alteracoes["sairam"]:
                entrou = f"{alteracoes['entraram']} entrou" if alteracoes["entraram"] == 1 else \
                    f"{alteracoes['entraram']} entraram"
                saiu = f"{alteracoes['sairam']} saiu" if alteracoes["sairam"] == 1 else \
                    f"{alteracoes['sairam']} saíram"
                print(f"{pid}: {entrou}, {saiu}")
        except Exception as exc:
            print(f"{pid}: falha na leitura ({type(exc).__name__})")

    try:
        print(f"descobertos: {descobrir(db)} candidatos")
    except Exception as exc:
        print(f"descoberta indisponível ({type(exc).__name__})")

    email = (os.environ.get("AVISO_EMAIL_PARA") or "").strip()
    if email:
        try:
            usuarios = db.consultar("select id from usuarios where email = $1", [email])
            if usuarios:
                print(f"políticas: {garantir_politicas(db, usuarios[0]['id'])} radares garantidos")
        except Exception as exc:
            print(f"políticas indisponíveis ({type(exc).__name__})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("comando", choices=["rodar"])
    args = ap.parse_args(argv)
    from watch import carregar_env
    carregar_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL não definido.")
    db = Neon(url)
    if args.comando == "rodar":
        rodar(db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
