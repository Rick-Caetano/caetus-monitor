#!/usr/bin/env python3
"""free-tier-watch: vigia mudanças de disponibilidade e de política nos serviços de
camada gratuita de que qualquer projeto depende.

O problema
----------
Serviço gratuito muda embaixo do projeto sem avisar, e a descoberta acontece sempre do
pior jeito: no meio de um trabalho, quando alguma coisa para de funcionar. Já aconteceu
três vezes só neste projeto, e em três formas diferentes:

  * 2026-09-01  A Groq tirou um modelo do catálogo e um tier inteiro do ai-router ficou
                sem candidato vivo.
  * 2026-09-11  O Google descontinuou nomes de modelo Gemini para contas novas.
  * 2026-09-13  A conta do Gemini foi bloqueada para geração (403 PERMISSION_DENIED),
                a chave do OpenRouter estava com teto de gasto zero, e o token do
                Hugging Face tinha expirado. Os três casos respondiam 200 em qualquer
                consulta de metadados.

O que este script faz
---------------------
Tira um retrato do estado de cada serviço, compara com o retrato anterior e reporta o
que mudou. Nada de IA: é leitura, comparação e diff. Ver `servicos.yaml` para o
registro, que é o único arquivo que muda para vigiar um serviço novo.

Uso:
    python watch.py check                      # todos os serviços
    python watch.py check --servico openrouter-cota --servico ia-visao
    python watch.py check --tipo http_json     # só um tipo de checagem
    python watch.py check --so-criticos
    python watch.py status                     # último retrato, sem chamar nada
    python watch.py aviso                      # texto pronto para mandar no WhatsApp

Código de saída: 0 sem mudança, 1 com mudança em serviço crítico, 0 se só houve
mudança em serviço não crítico (a mudança aparece no relatório do mesmo jeito).

Só biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse
import difflib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Cópia de produção de `.claude/skills/free-tier-watch/scripts/watch.py` do CaetusClaude.
# caetus-monitor/free-tier-watch/watch.py -> raiz do caetus-monitor
RAIZ = Path(__file__).resolve().parents[1]
SKILL_DIR = Path(__file__).resolve().parent
# No workflow, `banco.py baixar` grava o registro vindo do Neon e aponta esta variável
# para ele; sem ela (ou rodando local), vale o servicos.yaml.
REGISTRO = Path(os.environ.get("FREE_TIER_WATCH_REGISTRO") or (SKILL_DIR / "servicos.yaml"))
ESTADO_DIR = Path(os.environ.get("FREE_TIER_WATCH_DIR") or (RAIZ / "estado"))
# Só existe quando o caetus-monitor roda dentro do CaetusClaude. No GitHub não existe.
AI_ROUTER = RAIZ.parent / ".claude" / "skills" / "ai-router" / "scripts" / "ai_router.py"

UA = "Mozilla/5.0 (compatible; caetusos-free-tier-watch/1.0)"


# ---------------------------------------------------------------------------
# .env e leitor de YAML mínimo (o registro é simples de propósito, sem dependência)
# ---------------------------------------------------------------------------

def carregar_cofre() -> None:
    """Chaves do cofre do painel (cofre.py) por cima do ambiente. Sem banco ou sem senha-mestra,
    segue com o que o ambiente tem: a checagem nunca depende do cofre para avisar."""
    if not (os.environ.get("DATABASE_URL") and os.environ.get("COFRE_CHAVE")):
        return
    import cofre
    from neon import Neon
    print(cofre.ativar(Neon(os.environ["DATABASE_URL"]))[1], file=sys.stderr)


def carregar_env() -> None:
    # Variável já definida (secret do GitHub) sempre vence o arquivo.
    env = RAIZ / ".env"
    if not env.exists():
        return
    for linha in env.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        if valor.strip():
            os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


def ler_registro(caminho: Path) -> list[dict[str, Any]]:
    """Leitor do subconjunto de YAML usado por `servicos.yaml`: lista de mapas, com
    valores escalares, listas em linha `[a, b]` e um nível de mapa aninhado (`auth`).

    Proposital não depender de PyYAML: esta skill precisa rodar em qualquer projeto,
    inclusive num runner de CI sem `pip install`.
    """
    if caminho.suffix == ".json":
        # Registro baixado do banco: já vem estruturado.
        return json.loads(caminho.read_text(encoding="utf-8"))
    servicos: list[dict[str, Any]] = []
    atual: dict[str, Any] | None = None
    bloco: str | None = None

    for bruta in caminho.read_text(encoding="utf-8").splitlines():
        linha = bruta.split("#")[0].rstrip() if not bruta.strip().startswith("#") else ""
        if not linha.strip():
            continue
        if linha.strip() == "servicos:":
            continue

        recuo = len(linha) - len(linha.lstrip())
        conteudo = linha.strip()

        if conteudo.startswith("- "):
            atual = {}
            bloco = None
            servicos.append(atual)
            conteudo = conteudo[2:].strip()
            if not conteudo:
                continue

        if atual is None or ":" not in conteudo:
            continue

        chave, _, valor = conteudo.partition(":")
        chave, valor = chave.strip(), valor.strip()

        if not valor:
            # Abre um mapa aninhado (hoje só `auth`).
            atual[chave] = {}
            bloco = chave
            continue

        alvo = atual[bloco] if (bloco and recuo >= 6 and isinstance(atual.get(bloco), dict)) else atual
        if alvo is atual:
            bloco = None
        alvo[chave] = _valor_yaml(valor)

    return [s for s in servicos if s.get("nome")]


def _valor_yaml(valor: str) -> Any:
    valor = valor.strip()
    if valor.startswith("[") and valor.endswith("]"):
        return [v.strip().strip('"').strip("'") for v in valor[1:-1].split(",") if v.strip()]
    if valor in ("true", "false"):
        return valor == "true"
    return valor.strip('"').strip("'")


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def buscar(url: str, headers: dict[str, str] | None = None, timeout: int = 30) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except Exception as exc:  # rede, DNS, TLS, timeout
        return 0, f"{type(exc).__name__}: {exc}"


def resolver_chave(env_nomes: list[str]) -> str | None:
    for nome in env_nomes:
        bruto = os.environ.get(nome)
        if bruto:
            # Mesma convenção do ai-router: várias chaves separadas por vírgula.
            return bruto.split(",")[0].strip()
    return None


def expandir_env(texto: str) -> str:
    return re.sub(r"\{([A-Z0-9_]+)\}", lambda m: os.environ.get(m.group(1), ""), texto)


def caminho_json(dado: Any, caminho: str) -> Any:
    """Lê `a.b.c` dentro de um JSON. `__contagem__.x` devolve o tamanho da lista em `x`,
    que é o jeito de vigiar "o catálogo mudou de tamanho" sem guardar o catálogo todo."""
    if caminho.startswith("__positivo__."):
        # "Ainda tem saldo?" sem guardar o saldo, que muda a cada uso e daria alarme falso
        # toda semana. None (sem teto) fica None.
        alvo = caminho_json(dado, caminho[len("__positivo__."):])
        return alvo > 0 if isinstance(alvo, (int, float)) and not isinstance(alvo, bool) else None
    if caminho.startswith("__contagem__."):
        alvo = caminho_json(dado, caminho[len("__contagem__."):])
        return len(alvo) if isinstance(alvo, (list, dict)) else None
    atual = dado
    for parte in caminho.split("."):
        if isinstance(atual, dict):
            atual = atual.get(parte)
        else:
            return None
    return atual


# ---------------------------------------------------------------------------
# Checagens
# ---------------------------------------------------------------------------

def checar_http_json(servico: dict[str, Any]) -> dict[str, Any]:
    auth = servico.get("auth") or {}
    headers: dict[str, str] = {}
    if auth:
        chave = resolver_chave(auth.get("env") or [])
        if not chave:
            return {"estado": "sem_credencial",
                    "detalhe": f"nenhuma das variáveis {auth.get('env')} está definida"}
        headers[auth["header"]] = auth.get("formato", "{chave}").replace("{chave}", chave)

    status, corpo = buscar(expandir_env(servico["url"]), headers)
    if status != 200:
        return {"estado": "falha", "http": status, "detalhe": corpo[:300]}
    try:
        dado = json.loads(corpo)
    except json.JSONDecodeError:
        return {"estado": "falha", "http": status, "detalhe": "resposta não é JSON"}

    valores = {campo: caminho_json(dado, campo) for campo in (servico.get("campos") or [])}
    return {"estado": "ok", "http": status, "valores": valores}


def checar_ai_router(servico: dict[str, Any]) -> dict[str, Any]:
    if not AI_ROUTER.exists():
        return {"estado": "indisponivel", "detalhe": f"ai-router não encontrado em {AI_ROUTER}"}
    try:
        proc = subprocess.run(
            [sys.executable, str(AI_ROUTER), "doctor", "--task", servico["task"],
             "--deep", "--ignore-cooldown", "--json"],
            capture_output=True, text=True, timeout=600, cwd=str(AI_ROUTER.parent),
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return {"estado": "falha", "detalhe": "doctor --deep estourou o tempo limite"}

    try:
        dado = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"estado": "falha", "detalhe": (proc.stdout or proc.stderr)[:300]}

    # Guarda o veredito por candidato: é isso que muda quando uma conta é bloqueada.
    por_candidato = {
        f"{i['provider']}:{i['model']}": i.get("status")
        for i in dado.get("relatorio", []) if i.get("provider")
    }
    return {
        "estado": "ok",
        "valores": {
            "disponiveis": dado.get("disponiveis"),
            "total": dado.get("total"),
            **por_candidato,
        },
    }


_TAG = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
_MARCACAO = re.compile(r"<[^>]+>")
_ESPACO = re.compile(r"[ \t]+")


def texto_da_pagina(bruto: str) -> str:
    limpo = _TAG.sub(" ", bruto)
    limpo = _MARCACAO.sub("\n", limpo)
    limpo = html.unescape(limpo)
    linhas = [_ESPACO.sub(" ", l).strip() for l in limpo.splitlines()]
    return "\n".join(l for l in linhas if l)


def checar_pagina(servico: dict[str, Any]) -> dict[str, Any]:
    status, corpo = buscar(servico["url"], timeout=45)
    if status != 200:
        # Página de marketing atrás de proteção antibot ou renderizada no cliente é
        # comum. Isso NÃO é mudança de política: é ausência de leitura. Confundir os
        # dois geraria alarme falso toda semana, que é o jeito mais rápido de um
        # monitor virar ruído e ser ignorado.
        return {"estado": "nao_verificavel", "http": status,
                "detalhe": "página não pôde ser lida (proteção antibot ou renderização no cliente)"}
    texto = texto_da_pagina(corpo)
    if len(texto) < 400:
        return {"estado": "nao_verificavel", "http": status,
                "detalhe": f"só {len(texto)} caracteres de texto: provavelmente renderizada no cliente"}
    return {"estado": "ok", "http": status, "texto": texto}


CHECADORES = {"http_json": checar_http_json, "ai_router": checar_ai_router, "pagina": checar_pagina}


# ---------------------------------------------------------------------------
# Retratos e comparação
# ---------------------------------------------------------------------------

def arquivo_retrato(nome: str) -> Path:
    return ESTADO_DIR / f"{nome}.json"


_MESES = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_DATAS = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?"
    rf"|\b{_MESES} \d{{1,2}}, \d{{4}}\b"
    r"|\b\d{1,2}/\d{1,2}/\d{4}\b"
)


def normalizar_texto(texto: str | None, inicio: str | None = None) -> str | None:
    """Prepara o texto de uma página para comparar sem alarme falso.

    Troca datas e horários por um marcador: muitas páginas de documentação carimbam a
    data de geração ou de "última atualização" (a da Vercel muda todo dia).

    `inicio` (opcional, do servicos.yaml) descarta tudo antes da primeira linha igual a
    ele, para ignorar banner de novidade do site (o da Neon troca toda semana). Se o
    marcador sumir, o texto inteiro é comparado: página reestruturada deve alertar, e
    não ser escondida.
    """
    if not texto:
        return texto
    if inicio:
        linhas = texto.splitlines()
        for i, linha in enumerate(linhas):
            if linha.strip() == inicio:
                texto = "\n".join(linhas[i:])
                break
    return _DATAS.sub("<data>", texto)


# Página de documentação carrega menu, índice e novidades que mudam toda semana. Só
# interessa linha que fale de preço, cota ou limite; o resto não é mudança de free tier.
_RELEVANTE = re.compile(
    r"\$|\bfree\b|gr[aá]tis|limit|quota|pric|\bplan|\bper\b|\b[KMGT]B\b|request|month|"
    r"\bdays?\b|\bhours?\b|minute|second|includ|unlimited|deprecat|sunset|retir|credit|"
    r"neuron|token|storage|bandwidth|egress|compute|\bCPU\b|concurren|\brate\b|project|seat",
    re.I)


def comparar(anterior: dict[str, Any] | None, atual: dict[str, Any], inicio: str | None = None) -> list[str]:
    """Devolve a lista de mudanças em texto. Vazia significa nada mudou."""
    if anterior is None:
        return []

    mudancas: list[str] = []
    if anterior.get("estado") != atual.get("estado"):
        mudancas.append(f"estado: {anterior.get('estado')} -> {atual.get('estado')}")

    # Só os campos vigiados hoje. Campo tirado do servicos.yaml não pode virar alarme de
    # "<ausente>"; campo que a API parou de mandar continua aparecendo, como None.
    antes_v, agora_v = anterior.get("valores") or {}, atual.get("valores") or {}
    for campo in sorted(agora_v):
        if campo not in antes_v:
            continue  # campo recém-vigiado: o retrato de agora vira a linha de base
        a, b = antes_v[campo], agora_v[campo]
        if a != b:
            mudancas.append(f"{campo}: {a!r} -> {b!r}")

    antes_t = normalizar_texto(anterior.get("texto"), inicio)
    agora_t = normalizar_texto(atual.get("texto"), inicio)
    if antes_t and agora_t and antes_t != agora_t:
        diff = [
            l for l in difflib.unified_diff(
                antes_t.splitlines(), agora_t.splitlines(), lineterm="", n=0)
            if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))
            and _RELEVANTE.search(l)
        ]
        if diff:
            # Amostra larga de propósito: o resumo por IA (resumir.py) precisa de contexto.
            # O e-mail de reserva e o relatório local cortam por conta própria.
            amostra = "; ".join(l.strip() for l in diff[:30])
            mudancas.append(f"texto de preço/limite mudou em {len(diff)} linha(s): {amostra[:2500]}")
    return mudancas


def cmd_check(args: argparse.Namespace) -> int:
    carregar_env()
    carregar_cofre()
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    servicos = ler_registro(REGISTRO)

    if args.servico:
        servicos = [s for s in servicos if s["nome"] in set(args.servico)]
    if args.tipo:
        servicos = [s for s in servicos if s["tipo"] in set(args.tipo)]
    if args.so_criticos:
        servicos = [s for s in servicos if s.get("critico")]

    if not servicos:
        print("Nenhum serviço bate com os filtros.")
        return 0

    linhas: list[dict[str, Any]] = []
    for servico in servicos:
        checador = CHECADORES.get(servico["tipo"])
        if checador is None:
            linhas.append({"nome": servico["nome"], "estado": "tipo_desconhecido",
                           "critico": bool(servico.get("critico")), "mudancas": []})
            continue

        try:
            atual = checador(servico)
        except Exception as exc:
            atual = {"estado": "falha", "detalhe": f"{type(exc).__name__}: {exc}"}
        atual["verificado_em"] = time.time()

        caminho = arquivo_retrato(servico["nome"])
        anterior = None
        if caminho.exists():
            try:
                anterior = json.loads(caminho.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                anterior = None

        mudancas = comparar(anterior, atual, servico.get("inicio"))
        primeiro = anterior is None
        if not args.seco:
            caminho.write_text(json.dumps(atual, ensure_ascii=False, indent=2), encoding="utf-8")

        linhas.append({
            "nome": servico["nome"], "tipo": servico["tipo"],
            "critico": bool(servico.get("critico")), "projetos": servico.get("projetos") or [],
            "estado": atual["estado"],
            "detalhe": atual.get("detalhe"), "valores": atual.get("valores"),
            "primeiro_retrato": primeiro, "mudancas": mudancas,
        })

    return _imprimir(linhas, args.json)


ICONES = {"ok": "OK ", "falha": "X  ", "sem_credencial": "-  ",
          "nao_verificavel": "?  ", "indisponivel": "-  ", "tipo_desconhecido": "?  "}


def _imprimir(linhas: list[dict[str, Any]], como_json: bool) -> int:
    com_mudanca = [l for l in linhas if l["mudancas"]]
    criticos_mexidos = [l for l in com_mudanca if l["critico"]]
    criticos_quebrados = [l for l in linhas if l["critico"] and l["estado"] in ("falha", "sem_credencial")]

    if como_json:
        print(json.dumps({
            "status": "sucesso", "verificados": len(linhas),
            "com_mudanca": len(com_mudanca),
            "criticos_com_mudanca": [l["nome"] for l in criticos_mexidos],
            "criticos_quebrados": [l["nome"] for l in criticos_quebrados],
            "servicos": linhas,
        }, ensure_ascii=False, indent=2))
        return 1 if (criticos_mexidos or criticos_quebrados) else 0

    print(f"free-tier-watch: {len(linhas)} serviço(s) verificado(s), {len(com_mudanca)} com mudança\n")
    print("-" * 84)
    for l in linhas:
        marca = "!" if l["critico"] else " "
        print(f"{ICONES.get(l['estado'], '?  ')}{marca} {l['nome']:<32} {l['estado']}")
        if l.get("detalhe"):
            print(f"       {str(l['detalhe'])[:140]}")
        if l["primeiro_retrato"]:
            print("       primeiro retrato gravado, nada para comparar ainda")
        for m in l["mudancas"]:
            print(f"       MUDOU  {m[:160]}")
        if l.get("valores") and not l["mudancas"]:
            resumo = ", ".join(f"{k}={v}" for k, v in list(l["valores"].items())[:4])
            print(f"       {resumo[:140]}")
    print("-" * 84)

    if criticos_quebrados:
        print("\nATENCAO: serviço crítico fora do ar ou sem credencial: "
              + ", ".join(l["nome"] for l in criticos_quebrados))
    if criticos_mexidos:
        print("\nATENCAO: serviço crítico mudou: " + ", ".join(l["nome"] for l in criticos_mexidos))
    if not criticos_quebrados and not criticos_mexidos:
        print("\nNenhuma mudança em serviço crítico.")
    return 1 if (criticos_mexidos or criticos_quebrados) else 0


def cmd_status(args: argparse.Namespace) -> int:
    """Lê os retratos já gravados, sem fazer nenhuma chamada de rede."""
    servicos = ler_registro(REGISTRO)
    linhas = []
    for servico in servicos:
        caminho = arquivo_retrato(servico["nome"])
        if not caminho.exists():
            linhas.append({"nome": servico["nome"], "estado": "sem_retrato", "critico": bool(servico.get("critico")),
                           "mudancas": [], "primeiro_retrato": False})
            continue
        dado = json.loads(caminho.read_text(encoding="utf-8"))
        idade = (time.time() - dado.get("verificado_em", 0)) / 3600
        linhas.append({
            "nome": servico["nome"], "tipo": servico["tipo"], "critico": bool(servico.get("critico")),
            "estado": dado.get("estado"), "detalhe": f"retrato de {idade:.1f}h atrás",
            "valores": dado.get("valores"), "mudancas": [], "primeiro_retrato": False,
        })
    return _imprimir(linhas, args.json)


def cmd_aviso(args: argparse.Namespace) -> int:
    """Monta o texto de aviso pronto para ser enviado (WhatsApp, e-mail, issue).

    Esta skill NÃO envia nada: quem envia é quem tem o canal (ex. caetus-bot-wap). Um
    monitor que também fosse cliente de WhatsApp deixaria de ser reutilizável em
    qualquer projeto, que é o ponto dele.
    """
    servicos = ler_registro(REGISTRO)
    problemas: list[str] = []
    for servico in servicos:
        caminho = arquivo_retrato(servico["nome"])
        if not caminho.exists():
            continue
        dado = json.loads(caminho.read_text(encoding="utf-8"))
        if dado.get("estado") in ("falha", "sem_credencial"):
            marca = "CRITICO" if servico.get("critico") else "aviso"
            problemas.append(f"[{marca}] {servico['nome']}: {str(dado.get('detalhe') or dado['estado'])[:120]}")

    if not problemas:
        print("Nada a avisar: nenhum serviço vigiado está em falha.")
        return 0
    print("Monitor de camada gratuita encontrou problema:\n")
    for p in problemas:
        print(" " + p)
    print("\nRode `free-tier-watch check` para o relatório completo.")
    return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Vigia disponibilidade e política dos serviços de camada gratuita.")
    sub = ap.add_subparsers(dest="comando", required=True)

    p_check = sub.add_parser("check", help="Verifica os serviços e compara com o retrato anterior.")
    p_check.add_argument("--servico", action="append", default=None, help="Só este serviço (repita a flag).")
    p_check.add_argument("--tipo", action="append", default=None, choices=list(CHECADORES),
                         help="Só este tipo de checagem (repita a flag).")
    p_check.add_argument("--so-criticos", action="store_true")
    p_check.add_argument("--seco", action="store_true", help="Não grava o retrato novo, só compara e reporta.")
    p_check.add_argument("--json", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_status = sub.add_parser("status", help="Mostra o último retrato gravado, sem chamada de rede.")
    p_status.add_argument("--json", action="store_true")
    p_status.set_defaults(func=cmd_status)

    p_aviso = sub.add_parser("aviso", help="Texto pronto de aviso, para outra skill enviar.")
    p_aviso.set_defaults(func=cmd_aviso)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
