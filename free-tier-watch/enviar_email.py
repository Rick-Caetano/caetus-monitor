#!/usr/bin/env python3
"""Lê o resultado de `watch.py check --json` e decide se manda e-mail pelo Resend.

Quando há mudança, `resumir.py` pede a uma IA barata que CLASSIFIQUE o efeito de cada uma
(piorou, melhorou, sem efeito prático, conferir) e escreva um título curto e o detalhe. Se a
IA falhar, o e-mail sai com os dados brutos e a criticidade cadastrada: o aviso nunca se perde.

Regras do assunto (nesta ordem):
  1. Primeira rodada (nenhum retrato anterior): "[monitor] ligado", linha de base.
  2. PIOROU num serviço marcado crítico (ou serviço crítico que quebrou):   "[CRÍTICO] ..."
  3. PIOROU num serviço não crítico (ou não crítico que quebrou):            "[piorou] ..."
  4. Só CONFERIR (a IA não soube dizer se piora ou melhora):                 "[conferir] ..."
  5. Só MELHOROU:                                                            "[melhoria] ..."
  6. Só mudança sem efeito prático, ou nada mudou: sem e-mail, exceto a
     prova de vida da primeira rodada do mês.
Crítico sobrescreve melhoria: se há os dois, o assunto é [CRÍTICO] e a melhoria vem abaixo.
Sem a IA, tudo que mudou aparece, e o crítico volta a ser o cadastrado em servicos.yaml.

Falha fechado: sem RESEND_API_KEY, AVISO_EMAIL_DE ou AVISO_EMAIL_PARA o script sai com
erro MESMO quando não há nada a enviar. Um monitor sem canal de aviso configurado ficaria
calado para sempre, e o silêncio seria lido como "nada mudou".

Uso:
    python enviar_email.py --resultado resultado.json
    python enviar_email.py --resultado resultado.json --seco   # mostra, não envia

Só biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resumir import resumir  # noqa: E402
from watch import ESTADO_DIR, carregar_cofre, carregar_env  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BRASILIA = timezone(timedelta(hours=-3))
ARQUIVO_CONTROLE = "_email.json"
QUEBRADOS = ("falha", "sem_credencial")


# nível -> (emoji, rótulo no e-mail, etiqueta do assunto, cor no HTML). A ordem é a de gravidade.
NIVEIS = {
    "critico": ("🔴", "CRÍTICO", "[CRÍTICO]", "#c62828"),
    "piorou": ("🟠", "PIOROU", "[piorou]", "#e65100"),
    "conferir": ("🟡", "CONFERIR", "[conferir]", "#b58900"),
    "melhoria": ("🟢", "MELHOROU", "[melhoria]", "#2e7d32"),
}
Parte = tuple  # ("bloco", nivel, nome, titulo, detalhe, afeta) ou ("linha", texto)


def _bruto(s: dict[str, Any]) -> str:
    """Reserva sem IA: as mudanças como vieram, cortadas."""
    return "; ".join(m[:200].replace("__positivo__.", "") for m in s["mudancas"][:3])[:400]


def _afeta(s: dict[str, Any]) -> str:
    return ", ".join(s.get("projetos") or [])


def _itens(mudados: list[dict[str, Any]], resumo_ia: tuple[dict[str, dict[str, str]] | None, str] | None):
    """(blocos a mostrar, nomes que a IA julgou sem efeito prático).

    Serviço que a IA não cobriu, ou todos se ela falhou, aparece com a mudança bruta e a
    criticidade cadastrada: o que a IA não classificou nunca é descartado."""
    linhas = resumo_ia[0] if resumo_ia else None
    blocos, ignorados = [], []
    for s in mudados:
        ia = linhas.get(s["nome"]) if linhas else None
        if ia is None:
            blocos.append(("bloco", "critico" if s["critico"] else "conferir", s["nome"],
                           "Mudou (sem resumo da IA)", _bruto(s), _afeta(s)))
        elif ia["classe"] == "NEUTRO":
            ignorados.append(s["nome"])
        else:
            nivel = {"PIOROU": "critico" if s["critico"] else "piorou",
                     "MELHOROU": "melhoria", "CONFERIR": "conferir"}[ia["classe"]]
            blocos.append(("bloco", nivel, s["nome"], ia["titulo"] or "Mudou", ia["detalhe"], _afeta(s)))
    blocos.sort(key=lambda b: list(NIVEIS).index(b[1]))
    return blocos, ignorados


def _problema(s: dict[str, Any]) -> str:
    marca = "[CRÍTICO] " if s["critico"] else ""
    motivo = str(s.get("detalhe") or s["estado"]).replace("\n", " ")
    if "expired" in motivo.lower():
        motivo = "a chave expirou"
    elif s.get("http"):
        motivo = f"respondeu HTTP {s['http']}"
    else:
        motivo = motivo[:80]
    return f"- {marca}{s['nome']}: {motivo}"


def montar(resultado: dict[str, Any], controle: dict[str, Any], agora: datetime,
           resumo_ia: tuple[dict[str, dict[str, str]] | None, str] | None = None
           ) -> tuple[str, str, str] | None:
    """(assunto, texto, html) ou None quando não há o que mandar."""
    servicos = resultado["servicos"]
    mes = agora.strftime("%Y-%m")
    primeira = bool(servicos) and all(s.get("primeiro_retrato") for s in servicos)
    mudados = [s for s in servicos if s["mudancas"]]
    quebrados = [s for s in servicos if s["estado"] in QUEBRADOS]
    # Serviço que acabou de quebrar já aparece em "Quebrado"; a IA não precisa explicar.
    novos_quebrados = [s for s in mudados if s in quebrados]
    blocos, ignorados = _itens([s for s in mudados if s not in quebrados], resumo_ia)

    partes: list[Parte] = []
    if primeira:
        assunto = (f"[monitor] free-tier-watch ligado: {len(servicos)} serviços, "
                   f"{len(quebrados)} com problema")
        partes = [("linha", "Monitor ligado. Linha de base gravada:"), ("linha", "")]
        partes += [("linha", _problema(s) if s in quebrados else f"- {s['nome']}: ok") for s in servicos]
        return assunto, _texto(partes), _html(partes)

    niveis = [b[1] for b in blocos] + ["critico" if s["critico"] else "piorou" for s in novos_quebrados]
    if niveis:
        topo = min(niveis, key=list(NIVEIS).index)
        nomes = [b[2] for b in blocos] + [s["nome"] for s in novos_quebrados]
        assunto = f"{NIVEIS[topo][2]} free tier mudou: {', '.join(nomes)}"
    elif controle.get("ultimo_resumo_mensal") != mes:
        assunto = f"[monitor] resumo de {agora.strftime('%m/%Y')}: nada mudou"
        partes.append(("linha", "Monitor funcionando, nada mudou."))
    else:
        return None

    partes += blocos
    if resumo_ia and resumo_ia[0] is None:
        partes += [("linha", ""), ("linha", f"(resumo por IA falhou: {resumo_ia[1]})")]
    if quebrados:
        partes += [("linha", ""), ("linha", "Quebrado:")] + [("linha", _problema(s)) for s in quebrados]
    if ignorados:
        partes += [("linha", ""), ("linha", f"Mudou sem efeito prático (ignorado): {', '.join(ignorados)}")]
    return assunto, _texto(partes), _html(partes)


def _texto(partes: list[Parte]) -> str:
    saida: list[str] = []
    for p in partes:
        if p[0] == "bloco":
            _, nivel, nome, titulo, detalhe, afeta = p
            emoji, rotulo = NIVEIS[nivel][:2]
            saida += [f"{emoji} {rotulo} · {nome}", titulo]
            saida += [detalhe] if detalhe else []
            saida += [f"Afeta: {afeta}"] if afeta else []
            saida += ["", ""]  # duas linhas em branco separam um serviço do próximo
        else:
            saida.append(p[1])
    return re.sub(r"\n{4,}", "\n\n\n", "\n".join(saida)).strip("\n")


def _html(partes: list[Parte]) -> str:
    esc = html.escape
    h = ['<div style="font-family:-apple-system,Segoe UI,Arial,sans-serif;font-size:15px;'
         'line-height:1.45;color:#222;max-width:560px">']
    for p in partes:
        if p[0] == "bloco":
            _, nivel, nome, titulo, detalhe, afeta = p
            emoji, rotulo, _, cor = NIVEIS[nivel]
            h.append(
                f'<div style="border-left:5px solid {cor};padding:2px 0 2px 14px;margin:0 0 26px">'
                f'<div style="font-size:12px;font-weight:700;letter-spacing:.6px;color:{cor}">'
                f'{emoji} {rotulo} · {esc(nome)}</div>'
                f'<div style="font-size:18px;font-weight:700;margin:5px 0 3px">{esc(titulo)}</div>'
                + (f'<div>{esc(detalhe)}</div>' if detalhe else "")
                + (f'<div style="color:#777;font-size:13px;margin-top:6px">Afeta: {esc(afeta)}</div>' if afeta else "")
                + '</div>')
        else:
            h.append(f'<div style="color:#555;font-size:13px;min-height:8px">{esc(p[1]) or "&nbsp;"}</div>')
    h.append("</div>")
    return "".join(h)


def destinos() -> list[str]:
    """Quem recebe. A lista escolhida na tela (gravada por `banco.py baixar` em
    `_destino.json`) vence o secret; vazia ou ausente, vale `AVISO_EMAIL_PARA`."""
    arquivo = ESTADO_DIR / "_destino.json"
    if arquivo.exists():
        lista = [d.strip() for d in json.loads(arquivo.read_text(encoding="utf-8")) if d.strip()]
        if lista:
            return lista
    return [d.strip() for d in os.environ["AVISO_EMAIL_PARA"].split(",") if d.strip()]


def enviar(assunto: str, texto: str, corpo_html: str | None = None, para: list[str] | None = None) -> None:
    payload = json.dumps({
        "from": os.environ["AVISO_EMAIL_DE"], "to": para or destinos(),
        "subject": assunto, "text": texto, **({"html": corpo_html} if corpo_html else {}),
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.resend.com/emails", data=payload, method="POST",
        headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
                 "Content-Type": "application/json",
                 # Sem User-Agent o Cloudflare na frente do Resend pode recusar a chamada.
                 "User-Agent": "caetus-monitor/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"E-mail enviado: HTTP {resp.status} {resp.read().decode('utf-8', 'replace')}")
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"Resend recusou o envio: HTTP {exc.code} "
                         f"{exc.read().decode('utf-8', 'replace')[:300]}")


def resultado_de_teste() -> dict[str, Any]:
    """Reproduz a rodada real de 05/10/2026 (a que chegou densa demais), passando as linhas
    brutas pelo MESMO filtro que o watch.py usa hoje, mais UM caso inventado (OpenRouter). Serve para ver, sem esperar uma mudança
    de verdade, como o e-mail fica agora: o que era ruído some, o que importa fica."""
    from watch import _RELEVANTE

    base = {"primeiro_retrato": False, "detalhe": None, "valores": None}

    def pagina(nome, critico, projetos, linhas):
        uteis = [l for l in linhas if _RELEVANTE.search(l)]
        mud = ([f"texto de preço/limite mudou em {len(uteis)} linha(s): " + "; ".join(uteis)]
               if uteis else [])
        return {**base, "nome": nome, "critico": critico, "projetos": projetos, "estado": "ok", "mudancas": mud}

    return {"servicos": [
        # INVENTADO para o teste mostrar um caso crítico (não aconteceu de verdade): a cota
        # gratuita zera. Mostra que o crítico passa na frente das melhorias.
        {**base, "nome": "openrouter-cota", "critico": True, "projetos": ["ai-router", "vision-analyzer"],
         "estado": "ok", "mudancas": ["data.limit: 50 -> 0", "__positivo__.data.limit_remaining: True -> False"]},
        pagina("politica-cloudflare-workers-ai", True, ["ai-router", "caetus-bot-wap"], [
            "+@cf/cloudflare/clef", "+$0.240 per M input tokens", "+21818 neurons per M input tokens",
            "+@cf/cloudflare/clef-flash", "+$0.090 per M input tokens", "+8182 neurons per M input tokens"]),
        # Só menu e índice da documentação: o filtro descarta tudo.
        pagina("politica-cloudflare-workers", True, ["matricula-virtual"], [
            "+Programmatic configuration ↗︎", "+Artifacts integration", "-Purging the cache",
            "+Purge and invalidate the cache", "+AI Search ↗︎", "+Analytics SQL binding",
            "-Exporting OpenTelemetry Data", "-Overview"]),
        pagina("politica-neon", False, ["crm-caetus"], [
            "-0.5 GB/project", "+1 GB/project, 20 GB account total",
            "-: Prototypes, side projects, and small teams. Includes 100 projects, 100 CU-hours/project, "
            "0.5 GB storage per project, and 5 GB of egress per project.",
            "+: Prototypes, side projects, and small teams. Includes 100 projects, 100 CU-hours/project, "
            "1 GB Postgres storage per project (up to 20 GB total across projects)."]),
        pagina("politica-vercel", False, ["landings", "caetus-criador-conteudo"], [
            "-Public Beta", "+beta", "+Observability Plus", "+See the", "+Observability Plus limitations",
            "+section for the limits that apply to Observability Plus, which includes",
            "+Observability Query", "+."]),
        {**base, "nome": "huggingface-token", "critico": False, "projetos": ["ai-router"], "estado": "falha",
         "mudancas": [], "detalhe": '{"error":"User Access Token \\"caetus-os-teste\\" is expired"}'},
    ]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--resultado", help="Arquivo com a saída de watch.py check --json.")
    ap.add_argument("--seco", action="store_true", help="Mostra o e-mail sem enviar nem gravar controle.")
    ap.add_argument("--teste", action="store_true",
                    help="Manda um e-mail de teste com mudanças inventadas (assunto começa com [TESTE]).")
    args = ap.parse_args()

    carregar_env()
    carregar_cofre()
    faltando = [v for v in ("RESEND_API_KEY", "AVISO_EMAIL_DE", "AVISO_EMAIL_PARA") if not os.environ.get(v)]
    if faltando and not args.seco:
        raise SystemExit(f"Canal de aviso não configurado, faltam: {', '.join(faltando)}")

    if not args.resultado and not args.teste:
        raise SystemExit("Informe --resultado ARQUIVO ou --teste.")
    resultado = resultado_de_teste() if args.teste else json.loads(Path(args.resultado).read_text(encoding="utf-8"))
    controle_path = ESTADO_DIR / ARQUIVO_CONTROLE
    controle = json.loads(controle_path.read_text(encoding="utf-8")) if controle_path.exists() and not args.teste else {}

    agora = datetime.now(BRASILIA)
    # A IA só entra quando há mudança a explicar. Na linha de base e na prova de vida
    # mensal não há o que resumir, então nem gasta chamada.
    # Quem acabou de quebrar já sai em "Quebrado"; não gasta IA nem aparece duas vezes.
    mudados = [s for s in resultado["servicos"] if s["mudancas"] and s["estado"] not in QUEBRADOS]
    primeira = bool(resultado["servicos"]) and all(s.get("primeiro_retrato") for s in resultado["servicos"])
    resumo_ia = resumir(mudados) if mudados and not primeira else None
    if resumo_ia:
        print(f"Resumo por IA: {'ok, ' + resumo_ia[1] if resumo_ia[0] is not None else 'falhou, ' + resumo_ia[1]}")
    email = montar(resultado, controle, agora, resumo_ia)
    if email is None:
        print("Nada mudou e o resumo do mês já foi enviado: nenhum e-mail.")
        return 0

    assunto, texto, corpo_html = email
    if args.teste:
        assunto = "[TESTE] " + assunto
    if args.seco:
        print(f"ASSUNTO: {assunto}\n\n{texto}")
        return 0

    enviar(assunto, texto, corpo_html)
    if args.teste:
        return 0  # teste não conta como prova de vida do mês
    # Qualquer e-mail enviado conta como prova de vida do mês.
    controle["ultimo_resumo_mensal"] = agora.strftime("%Y-%m")
    controle["ultimo_envio"] = agora.isoformat(timespec="seconds")
    ESTADO_DIR.mkdir(parents=True, exist_ok=True)
    controle_path.write_text(json.dumps(controle, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
