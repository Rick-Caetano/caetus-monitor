"""Testes do resumo por IA e do e-mail. Sem rede: a chamada à IA é trocada por um falso.

    python -m unittest free-tier-watch/test_resumir.py   (a partir da raiz)
    python free-tier-watch/test_resumir.py
"""
import io
import json
import os
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enviar_email  # noqa: E402
import resumir  # noqa: E402
import watch  # noqa: E402

AGORA = datetime(2026, 10, 5, 8, 0, tzinfo=timezone(timedelta(hours=-3)))


def serv(nome, mudancas, critico=False, estado="ok", **kw):
    return {"nome": nome, "critico": critico, "projetos": ["ai-router"], "estado": estado,
            "mudancas": mudancas, "primeiro_retrato": False, "detalhe": None, **kw}


class Resumo(unittest.TestCase):
    def setUp(self):
        for v in [p[1] for p in resumir.PROVEDORES.values()] + ["RESUMO_IA_PROVEDOR", "RESUMO_IA_MODELO"]:
            os.environ.pop(v, None)
        resumir.usar_chaves([])
        resumir.uso.clear()

    def test_sem_chave(self):
        r, motivo = resumir.resumir([serv("a", ["x"])])
        self.assertIsNone(r)
        self.assertIn("nenhuma chave", motivo)

    def test_ordem_e_forcado(self):
        os.environ["GROQ_API_KEY"] = "g"
        os.environ["XAI_API_KEY"] = "x"
        self.assertEqual(resumir.escolher_provedor()[0], "xai")
        os.environ["RESUMO_IA_PROVEDOR"] = "groq"
        self.assertEqual(resumir.escolher_provedor()[0], "groq")

    def test_resposta_boa_e_parcial(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        resp = ("<think>hum</think>\n- openrouter-cota | PIOROU | Cota caiu | O limite caiu de 50 para 20 por dia.\n"
                "- inventado | PIOROU | x | y\n")
        with mock.patch.object(resumir, "_chamar", return_value=resp):
            r, _ = resumir.resumir([serv("openrouter-cota", ["x"]), serv("groq-limites", ["y"])])
        self.assertEqual(r, {"openrouter-cota": {"classe": "PIOROU", "titulo": "Cota caiu",
                                                 "detalhe": "O limite caiu de 50 para 20 por dia."}})

    def test_negrito_neutro_e_classe_invalida(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        resp = ("- **neon-planos** | **melhorou** | Mais espaço | 1 GB\n"
                "- politica-vercel | NEUTRO | Só redação\n"
                "- b | TALVEZ | x | y\n")
        with mock.patch.object(resumir, "_chamar", return_value=resp):
            r, _ = resumir.resumir([serv("neon-planos", ["x"]), serv("politica-vercel", ["x"]), serv("b", ["x"])])
        self.assertEqual(r["neon-planos"]["classe"], "MELHOROU")
        self.assertEqual(r["politica-vercel"]["classe"], "NEUTRO")
        self.assertNotIn("b", r)  # classe fora da lista não vale

    def test_fora_do_formato_e_erro_http(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        with mock.patch.object(resumir, "_chamar", return_value="Claro! Aqui está um resumo."), \
                mock.patch.object(resumir, "_modelo_alternativo", return_value=None):
            r, motivo = resumir.resumir([serv("a", ["x"])])
        self.assertIsNone(r)
        self.assertIn("Claro! Aqui", motivo)  # o começo da resposta ajuda a diagnosticar
        erro = urllib.error.HTTPError("u", 429, "limite", {}, None)
        with mock.patch.object(resumir, "_chamar", side_effect=erro):
            r, motivo = resumir.resumir([serv("a", ["x"])])
        self.assertIsNone(r)
        self.assertIn("429", motivo)

    def test_modelo_sumiu_acha_outro(self):
        os.environ["GROQ_API_KEY"] = "g"
        usados = []

        def falso(url, chave, modelo, entrada):
            usados.append(modelo)
            if modelo == "openai/gpt-oss-120b":
                raise urllib.error.HTTPError(url, 404, "model_not_found", {}, None)
            return "- a | PIOROU | Mudou | mudou"
        with mock.patch.object(resumir, "_chamar", side_effect=falso), \
                mock.patch.object(resumir, "_modelo_alternativo", return_value="llama-3.1-8b-instant"):
            r, origem = resumir.resumir([serv("a", ["x"])])
        self.assertEqual(r["a"]["detalhe"], "mudou")
        self.assertEqual(usados, ["openai/gpt-oss-120b", "llama-3.1-8b-instant"])
        self.assertIn("llama-3.1-8b-instant", origem)

    def test_provedor_falhou_usa_o_proximo_com_chave(self):
        os.environ["MISTRAL_API_KEY"] = "SEGREDO_M"
        os.environ["GROQ_API_KEY"] = "g"
        usados = []

        def falso(url, chave, modelo, entrada):
            usados.append(url)
            if "mistral" in url:
                raise urllib.error.HTTPError(url, 429, "limite", {}, io.BytesIO(b'{"message":"quota SEGREDO_M"}'))
            return "- a | PIOROU | Caiu | o limite caiu"
        with mock.patch.object(resumir, "_chamar", side_effect=falso):
            r, origem = resumir.resumir([serv("a", ["x"])])
        self.assertEqual(r["a"]["classe"], "PIOROU")
        self.assertIn("groq", origem)
        self.assertIn("mistral respondeu HTTP 429", origem)
        self.assertNotIn("SEGREDO_M", origem)  # a chave nunca aparece, nem se o provedor a repetir
        self.assertEqual(len(usados), 2)

    def test_todos_falharam_junta_os_motivos(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        os.environ["GROQ_API_KEY"] = "g"
        erro = urllib.error.HTTPError("u", 429, "limite", {}, io.BytesIO(b"x"))
        with mock.patch.object(resumir, "_chamar", side_effect=erro):
            r, motivo = resumir.resumir([serv("a", ["x"])])
        self.assertIsNone(r)
        self.assertIn("mistral", motivo)
        self.assertIn("groq", motivo)

    def test_modelo_forcado_vale_so_para_o_preferido(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        os.environ["GROQ_API_KEY"] = "g"
        os.environ["RESUMO_IA_MODELO"] = "mistral-large-latest"
        self.assertEqual([p[3] for p in resumir.provedores_com_chave()],
                         ["mistral-large-latest", "openai/gpt-oss-120b"])

    def test_resposta_vazia_tenta_outro_modelo(self):
        os.environ["MISTRAL_API_KEY"] = "m"
        respostas = iter(["", "- a | PIOROU | Caiu | o limite caiu"])  # 1º modelo só "pensou" e devolveu nada
        with mock.patch.object(resumir, "_chamar", side_effect=lambda *a: next(respostas)), \
                mock.patch.object(resumir, "_modelo_alternativo", return_value="mistral-tiny"):
            r, quem = resumir.resumir([serv("a", ["x"])])
        self.assertEqual(r["a"]["detalhe"], "o limite caiu")
        self.assertTrue(quem.endswith("mistral-tiny"))

    def test_escolha_prefere_modelo_sem_raciocinio(self):
        lista = b'{"data":[{"id":"qwen/qwen3.8-27b"},{"id":"openai/gpt-oss-120b"},{"id":"llama-3.1-8b-instant"}]}'
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = lista
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertEqual(resumir._modelo_alternativo("https://x/v1/chat/completions", "k", "velho"),
                             "llama-3.1-8b-instant")

    def test_escolha_ignora_modelo_que_nao_e_de_texto(self):
        lista = b'{"data":[{"id":"whisper-large-v3"},{"id":"llama-guard-4"},{"id":"gpt-oss-120b"},{"id":"llama-3.1-8b-instant"}]}'
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = lista
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertEqual(resumir._modelo_alternativo("https://x/v1/chat/completions", "k", "velho"),
                             "llama-3.1-8b-instant")

    def test_escolha_ignora_modelo_que_gera_imagem(self):
        # OpenRouter, 09/12: sem o gpt-oss grátis, a escolha caiu num modelo de imagem (402).
        lista = (b'{"data":[{"id":"google/gemini-nano-banana-3","architecture":{"output_modalities":["image","text"]}},'
                 b'{"id":"meta-llama/llama-3.3-70b-instruct","architecture":{"output_modalities":["text"]}}]}')
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = lista
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertEqual(resumir._modelo_alternativo("https://x/v1/chat/completions", "k", "velho"),
                             "meta-llama/llama-3.3-70b-instruct")

    def test_escolha_no_catalogo_atual_da_groq_fica_com_gpt_oss(self):
        # Catálogo real de 22/10/2026: o llama-3.3 saiu e o allam (pequeno, de árabe) responde fora do formato.
        lista = (b'{"data":[{"id":"allam-2-7b"},{"id":"openai/gpt-oss-safeguard-20b"},{"id":"qwen/qwen3.8-27b"},'
                 b'{"id":"openai/gpt-oss-120b"},{"id":"openai/gpt-oss-20b"}]}')
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = lista
        with mock.patch("urllib.request.urlopen", return_value=resp):
            self.assertEqual(resumir._modelo_alternativo("https://x/v1/chat/completions", "k", "velho"),
                             "openai/gpt-oss-120b")

    def test_gpt_oss_pensa_pouco(self):
        enviados = []

        def falso(req, timeout=60):
            enviados.append(json.loads(req.data))
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
            return resp
        with mock.patch("urllib.request.urlopen", falso):
            resumir._chamar("https://x", "k", "openai/gpt-oss-120b", "e")
            resumir._chamar("https://x", "k", "mistral-small-latest", "e")
        self.assertEqual(enviados[0]["reasoning_effort"], "low")
        self.assertNotIn("reasoning_effort", enviados[1])

    def test_chave_nao_vaza_no_motivo(self):
        os.environ["MISTRAL_API_KEY"] = "SEGREDO123"
        with mock.patch.object(resumir, "_chamar", side_effect=RuntimeError("SEGREDO123")):
            _, motivo = resumir.resumir([serv("a", ["x"])])
        self.assertNotIn("SEGREDO123", motivo)


def ia(**linhas):
    """Resposta falsa da IA: nome=(classe, título, detalhe)."""
    return ({n: {"classe": c, "titulo": ti, "detalhe": d} for n, (c, ti, d) in linhas.items()}, "mistral/x")


class Email(unittest.TestCase):
    def res(self, *s):
        return {"servicos": list(s)}

    def test_bloco_com_titulo_detalhe_e_espaco(self):
        s = serv("politica-neon", ["x"], projetos=["crm-caetus"])
        assunto, corpo, html = enviar_email.montar(
            self.res(s), {}, AGORA, ia(**{"politica-neon": ("MELHOROU", "Armazenamento aumentou", "Subiu de 0,5 GB para 1 GB.")}))
        self.assertEqual(assunto, "[melhoria] free tier mudou: politica-neon")
        self.assertEqual(corpo, "🟢 MELHOROU · politica-neon\nArmazenamento aumentou\nSubiu de 0,5 GB para 1 GB.\nAfeta: crm-caetus")
        self.assertIn("Armazenamento aumentou", html)

    def test_critico_so_se_piorou_e_servico_critico(self):
        crit = serv("openrouter-cota", ["x"], critico=True)
        norm = serv("politica-neon", ["x"], critico=False)
        a, _, _ = enviar_email.montar(self.res(crit), {}, AGORA, ia(**{"openrouter-cota": ("PIOROU", "t", "d")}))
        self.assertTrue(a.startswith("[CRÍTICO]"))
        a, _, _ = enviar_email.montar(self.res(norm), {}, AGORA, ia(**{"politica-neon": ("PIOROU", "t", "d")}))
        self.assertTrue(a.startswith("[piorou]"))
        # serviço crítico que MELHOROU não é crítico
        a, _, _ = enviar_email.montar(self.res(crit), {}, AGORA, ia(**{"openrouter-cota": ("MELHOROU", "t", "d")}))
        self.assertTrue(a.startswith("[melhoria]"))

    def test_critico_sobrescreve_melhoria_e_vem_primeiro(self):
        bom = serv("politica-neon", ["x"])
        ruim = serv("openrouter-cota", ["x"], critico=True)
        a, corpo, _ = enviar_email.montar(
            self.res(bom, ruim), {}, AGORA,
            ia(**{"politica-neon": ("MELHOROU", "Mais", "d"), "openrouter-cota": ("PIOROU", "Acabou", "d")}))
        self.assertTrue(a.startswith("[CRÍTICO]"))
        self.assertLess(corpo.index("openrouter-cota"), corpo.index("politica-neon"))

    def test_sem_efeito_pratico_nao_entra_no_email(self):
        a, b = serv("politica-vercel", ["x"], critico=True), serv("politica-neon", ["x"])
        _, corpo, _ = enviar_email.montar(
            self.res(a, b), {}, AGORA,
            ia(**{"politica-vercel": ("NEUTRO", "", ""), "politica-neon": ("MELHOROU", "Mais", "d")}))
        self.assertNotIn("CRÍTICO", corpo)
        self.assertIn("Mudou sem efeito prático (ignorado): politica-vercel", corpo)

    def test_tudo_sem_efeito_nao_manda_email_no_mes_ja_avisado(self):
        a = serv("politica-vercel", ["x"], critico=True)
        r = enviar_email.montar(self.res(a), {"ultimo_resumo_mensal": "2026-10"}, AGORA,
                                ia(**{"politica-vercel": ("NEUTRO", "", "")}))
        self.assertIsNone(r)

    def test_ia_falhou_cai_no_bruto_com_criticidade_cadastrada(self):
        s = serv("neon-planos", ["texto de preço/limite mudou em 2 linha(s): +novo; -velho"], critico=True)
        assunto, corpo, _ = enviar_email.montar(self.res(s), {}, AGORA, (None, "mistral respondeu HTTP 429"))
        self.assertTrue(assunto.startswith("[CRÍTICO]"))
        self.assertIn("texto de preço", corpo)
        self.assertIn("resumo por IA falhou", corpo)

    def test_servico_que_a_ia_esqueceu_nao_some(self):
        a, b = serv("a", ["campo: 1 -> 2"]), serv("b", ["campo: 3 -> 4"])
        _, corpo, _ = enviar_email.montar(self.res(a, b), {}, AGORA, ia(a=("MELHOROU", "Mudou A", "d")))
        self.assertIn("Mudou A", corpo)
        self.assertIn("· b", corpo)
        self.assertIn("campo: 3 -> 4", corpo)

    def test_quebrado_aparece_curto_e_nao_duplica(self):
        q = serv("hf", ["estado: ok -> falha"], estado="falha", detalhe='{"error":"User Access Token \\"x\\" is expired"}')
        a = serv("a", ["x: 1 -> 2"])
        assunto, corpo, _ = enviar_email.montar(self.res(a, q), {}, AGORA, ia(a=("MELHOROU", "Mais", "d")))
        self.assertIn("Quebrado:\n- hf: a chave expirou", corpo)
        self.assertEqual(corpo.count("hf"), 1)
        self.assertTrue(assunto.startswith("[piorou]"))  # hf novo quebrado não crítico

    def test_sem_mudanca_sem_email_no_mes_ja_avisado(self):
        self.assertIsNone(enviar_email.montar(self.res(serv("a", [])), {"ultimo_resumo_mensal": "2026-10"}, AGORA))

    def test_prova_de_vida_e_primeira_rodada(self):
        assunto, c, _ = enviar_email.montar(self.res(serv("a", [])), {}, AGORA)
        self.assertEqual(c, "Monitor funcionando, nada mudou.")
        assunto, c, _ = enviar_email.montar(self.res(serv("a", [], primeiro_retrato=True)), {}, AGORA)
        self.assertIn("ligado", assunto)
        self.assertIn("- a: ok", c)


class Ruido(unittest.TestCase):
    """Casos do e-mail real de 05/10/2026, que veio cheio de alarme falso."""

    def test_saldo_do_openrouter_nao_e_mudanca(self):
        dado = {"data": {"limit": 5, "limit_remaining": 4.99}}
        outro = {"data": {"limit": 5, "limit_remaining": 4.98}}
        zerou = {"data": {"limit": 5, "limit_remaining": 0}}
        campo = "__positivo__.data.limit_remaining"
        self.assertEqual(watch.caminho_json(dado, campo), watch.caminho_json(outro, campo))
        self.assertIs(watch.caminho_json(zerou, campo), False)
        self.assertIsNone(watch.caminho_json({"data": {"limit_remaining": None}}, campo))

    def test_campo_novo_nao_alarma(self):
        ant = {"estado": "ok", "valores": {"data.limit": 5}}
        atu = {"estado": "ok", "valores": {"data.limit": 5, "novo": True}}
        self.assertEqual(watch.comparar(ant, atu), [])

    def test_menu_da_documentacao_nao_e_mudanca(self):
        ant = {"estado": "ok", "texto": "Workers\nPurging the cache\nOverview\nLimit 10 per day"}
        atu = {"estado": "ok", "texto": "Workers\nPurge and invalidate the cache\nAI Search\nLimit 10 per day"}
        self.assertEqual(watch.comparar(ant, atu), [])

    def test_preco_e_limite_continuam_alarmando(self):
        ant = {"estado": "ok", "texto": "Plans\n0.5 GB/project\nFree plan"}
        atu = {"estado": "ok", "texto": "Plans\n1 GB/project\nFree plan"}
        m = watch.comparar(ant, atu)
        self.assertEqual(len(m), 1)
        self.assertIn("-0.5 GB/project", m[0])
        self.assertIn("+1 GB/project", m[0])


class Perguntar(unittest.TestCase):
    PROVS = [("mistral", "u1", "k1", "m1"), ("groq", "u2", "k2", "m2")]

    def test_fora_do_formato_ganha_segunda_chance_no_mesmo_provedor(self):
        respostas = iter(["lixo", "[1]"])
        with mock.patch.object(resumir, "provedores_com_chave", return_value=self.PROVS),                 mock.patch.object(resumir, "_chamar", lambda *a, **k: next(respostas)):
            r, origem = resumir.perguntar("x", "p", lambda b: json.loads(b) if b.startswith("[") else None)
        self.assertEqual((r, origem), ([1], "mistral/m1"))

    def test_erro_http_passa_direto_para_o_proximo(self):
        chamados = []

        def chamar(url, *a, **k):
            chamados.append(url)
            if url == "u1":
                raise urllib.error.HTTPError(url, 429, "limite", {}, io.BytesIO(b""))
            return "[2]"
        with mock.patch.object(resumir, "provedores_com_chave", return_value=self.PROVS),                 mock.patch.object(resumir, "_chamar", chamar):
            r, origem = resumir.perguntar("x", "p", json.loads)
        self.assertEqual((r, origem, chamados), ([2], "groq/m2", ["u1", "u2"]))


class Cofre(unittest.TestCase):
    def setUp(self):
        for v in [p[1] for p in resumir.PROVEDORES.values()] + ["RESUMO_IA_PROVEDOR", "RESUMO_IA_MODELO"]:
            os.environ.pop(v, None)
        resumir.uso.clear()

    def tearDown(self):
        resumir.usar_chaves([])

    def test_cofre_vem_antes_do_ambiente_e_na_ordem_dos_rapidos(self):
        os.environ["MISTRAL_API_KEY"] = "env-m"
        resumir.usar_chaves([{"id": 1, "provedor": "gemini", "valor": "c-gem", "modelo": None},
                             {"id": 2, "provedor": "groq", "valor": "c-groq", "modelo": "outro"},
                             {"id": 3, "provedor": "mistral", "valor": "env-m", "modelo": None},
                             {"id": 4, "provedor": "kilo", "valor": "c-kilo", "modelo": None},
                             {"id": 5, "provedor": "openrouter", "valor": "c-or", "modelo": None}])
        provs = resumir.provedores_com_chave()
        # Groq lê primeiro, OpenRouter é o aliado; Mistral (429) e Kilo (lento) ficam no fim.
        self.assertEqual([(p[0], p[2]) for p in provs], [("groq", "c-groq"), ("openrouter", "c-or"), ("gemini", "c-gem"),
                                                         ("mistral", "env-m"), ("kilo", "c-kilo")])
        self.assertEqual(provs[0][3], "outro")

    def test_chave_que_falha_e_pulada_e_a_outra_do_mesmo_provedor_tenta(self):
        resumir.usar_chaves([{"id": 7, "provedor": "groq", "valor": "ruim", "modelo": None},
                             {"id": 8, "provedor": "groq", "valor": "boa", "modelo": None}])

        def chamar(url, chave, *a, **k):
            if chave == "ruim":
                raise urllib.error.HTTPError(url, 401, "chave", {}, io.BytesIO(b"invalid ruim"))
            return "[1]"
        with mock.patch.object(resumir, "_chamar", chamar):
            r, origem = resumir.perguntar("x", "p", json.loads)
        self.assertEqual(r, [1])
        self.assertIsNone(resumir.uso[8])
        self.assertIn("401", resumir.uso[7])
        self.assertNotIn("ruim", resumir.uso[7].split(":", 1)[1])  # a chave nunca vai para o registro


class Raciocinio(unittest.TestCase):
    """F5: triagem e foco pensam em nível médio; o resumo de serviços segue baixo."""

    def test_nivel_de_raciocinio_chega_ao_provedor(self):
        enviados = []

        def falso(req, timeout=60):
            enviados.append(json.loads(req.data))
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
            return resp
        with mock.patch("urllib.request.urlopen", falso):
            resumir._chamar("https://x", "k", "openai/gpt-oss-120b", "e", raciocinio="high")
            resumir._chamar("https://x", "k", "openai/gpt-oss-120b", "e")
        self.assertEqual([e["reasoning_effort"] for e in enviados], ["high", "low"])

    def test_perguntar_repassa_o_nivel(self):
        vistos = []

        def chamar(url, chave, modelo, entrada, prompt, max_tokens, **k):
            vistos.append(k.get("raciocinio", "low"))
            return "[1]"
        with mock.patch.object(resumir, "provedores_com_chave", return_value=[("groq", "u", "k", "openai/gpt-oss-120b")]), \
                mock.patch.object(resumir, "_chamar", chamar):
            resumir.perguntar("x", "p", json.loads, raciocinio="medium")
        self.assertEqual(vistos, ["medium"])


def _erro_429(espera: str | None) -> urllib.error.HTTPError:
    cabecalhos = {"retry-after": espera} if espera is not None else {}
    return urllib.error.HTTPError("https://x", 429, "Too Many Requests", cabecalhos, io.BytesIO(b'{"error":"rate"}'))


class Espera429(unittest.TestCase):
    """Groq grátis tem 8 mil tokens por minuto: a triagem gasta o minuto e o foco, logo depois,
    leva 429 com retry-after de segundos. Esperar e tentar a mesma chave de novo; os outros
    provedores (OpenRouter sem modelo grátis, Mistral com limite 0) não salvam a rodada."""

    def _rodar(self, respostas, provedores=(("groq", "u", "k1", "m"),)):
        chamadas, dormiu = [], []

        def chamar(url, chave, *a, **k):
            chamadas.append(chave)
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(resumir, "provedores_com_chave", return_value=list(provedores)), \
                mock.patch.object(resumir, "_chamar", chamar), \
                mock.patch.object(resumir, "_dormir", dormiu.append), \
                mock.patch.object(resumir, "_anotar"):
            resultado, origem = resumir.perguntar("x", "p", json.loads)
        return resultado, origem, chamadas, dormiu

    def test_espera_curta_tenta_a_mesma_chave_de_novo(self):
        resultado, origem, chamadas, dormiu = self._rodar([_erro_429("7"), "[1]"])
        self.assertEqual(resultado, [1])
        self.assertEqual(chamadas, ["k1", "k1"])
        self.assertEqual(dormiu, [8])

    def test_espera_longa_passa_para_o_proximo(self):
        resultado, _, chamadas, dormiu = self._rodar(
            [_erro_429("600"), "[2]"], provedores=(("groq", "u", "k1", "m"), ("mistral", "u", "k2", "m")))
        self.assertEqual(resultado, [2])
        self.assertEqual(chamadas, ["k1", "k2"])
        self.assertEqual(dormiu, [])

    def test_sem_retry_after_nao_espera(self):
        resultado, origem, chamadas, dormiu = self._rodar([_erro_429(None)])
        self.assertIsNone(resultado)
        self.assertEqual((chamadas, dormiu), (["k1"], []))
        self.assertIn("429", origem)

    def test_espera_de_novo_quando_a_groq_pede_mais_um_pouco(self):
        # Rodada real de 09/12 07h05: esperou os 13 s pedidos e a Groq ainda pediu mais 1,4 s
        # (a janela de 1 minuto anda aos poucos). Com uma espera só, o foco desistia ali.
        resultado, _, chamadas, dormiu = self._rodar([_erro_429("13"), _erro_429("2"), "[1]"])
        self.assertEqual(resultado, [1])
        self.assertEqual((chamadas, dormiu), (["k1", "k1", "k1"], [14, 3]))

    def test_esperas_somadas_tem_teto(self):
        resultado, origem, chamadas, dormiu = self._rodar([_erro_429("40"), _erro_429("40")])
        self.assertIsNone(resultado)
        self.assertEqual((chamadas, dormiu), (["k1", "k1"], [41]))
        self.assertIn("429", origem)


class SegundaChance(unittest.TestCase):
    """Fora do formato com modelo de raciocínio quase sempre é pensamento que comeu a saída
    (finish=length, conteúdo vazio). A segunda chance pensa um nível abaixo e, como cada pergunta
    do foco gasta quase o minuto inteiro da Groq grátis, também pode esperar o minuto."""

    def _rodar(self, respostas, raciocinio):
        niveis, dormiu = [], []

        def chamar(url, chave, modelo, entrada, prompt, tokens, **k):
            niveis.append(k.get("raciocinio", "low"))
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        aceitar = lambda b: json.loads(b) if b.startswith("[") else None  # noqa: E731
        with mock.patch.object(resumir, "provedores_com_chave", return_value=[("groq", "u", "k1", "m")]), \
                mock.patch.object(resumir, "_chamar", chamar), \
                mock.patch.object(resumir, "_dormir", dormiu.append), \
                mock.patch.object(resumir, "_anotar"):
            resultado, origem = resumir.perguntar("x", "p", aceitar, raciocinio=raciocinio)
        return resultado, niveis, dormiu

    def test_fora_do_formato_repete_pensando_menos(self):
        resultado, niveis, _ = self._rodar(["", "[1]"], "medium")
        self.assertEqual(resultado, [1])
        self.assertEqual(niveis, ["medium", "low"])

    def test_baixo_continua_baixo(self):
        _, niveis, _ = self._rodar(["", "[1]"], "low")
        self.assertEqual(niveis, ["low", "low"])

    def test_cada_tentativa_pode_esperar_o_minuto(self):
        resultado, _, dormiu = self._rodar([_erro_429("5"), "", _erro_429("5"), "[1]"], "medium")
        self.assertEqual(resultado, [1])
        self.assertEqual(dormiu, [6, 6])


def _erro_413(limite: int, pedido: int) -> urllib.error.HTTPError:
    corpo = json.dumps({"error": {"message": f"Request too large for model `openai/gpt-oss-120b` on tokens per "
                                             f"minute (TPM): Limit {limite}, Requested {pedido}, please reduce",
                                  "type": "tokens", "code": "rate_limit_exceeded"}}).encode()
    return urllib.error.HTTPError("https://x", 413, "Payload Too Large", {"retry-after": "23"}, io.BytesIO(corpo))


class Pedido413(unittest.TestCase):
    """Groq grátis soma entrada + max_tokens contra os 8 mil por minuto e recusa (413) o que não
    cabe. Refaz o pedido com o max_tokens que cabe, uma vez; se não sobra o mínimo, desiste."""

    def _rodar(self, respostas, max_tokens=8000):
        pedidos, dormiu = [], []

        def chamar(url, chave, modelo, entrada, prompt, tokens, **k):
            pedidos.append(tokens)
            r = respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(resumir, "provedores_com_chave", return_value=[("groq", "u", "k1", "m")]), \
                mock.patch.object(resumir, "_chamar", chamar), \
                mock.patch.object(resumir, "_dormir", dormiu.append), \
                mock.patch.object(resumir, "_anotar"):
            resultado, origem = resumir.perguntar("x", "p", json.loads, max_tokens=max_tokens)
        return resultado, origem, pedidos, dormiu

    def test_refaz_com_o_que_cabe(self):
        resultado, _, pedidos, dormiu = self._rodar([_erro_413(8000, 11025), "[1]"])
        self.assertEqual(resultado, [1])
        self.assertEqual(pedidos, [8000, 4775])  # 8000 - (11025 - 8000) - 200 de folga
        self.assertEqual(dormiu, [])

    def test_depois_de_encolher_ainda_espera_o_minuto(self):
        resultado, _, pedidos, dormiu = self._rodar([_erro_413(8000, 11025), _erro_429("40"), "[1]"])
        self.assertEqual(resultado, [1])
        self.assertEqual(pedidos, [8000, 4775, 4775])
        self.assertEqual(dormiu, [41])

    def test_429_de_pedido_que_nunca_cabe_encolhe_antes_de_esperar(self):
        """Logo depois da triagem a Groq responde 429 (não 413) com Used no meio; esperar não
        adianta enquanto o pedido for maior que o limite. Depois de encolher, a espera usa o
        'try again in' do corpo quando ele é maior que o retry-after."""
        def erro(usado, pedido, tente, cabecalho):
            corpo = json.dumps({"error": {"message": f"Rate limit reached for model `m` on tokens per minute "
                                                     f"(TPM): Limit 8000, Used {usado}, Requested {pedido}. "
                                                     f"Please try again in {tente}. Need more tokens?"}}).encode()
            return urllib.error.HTTPError("https://x", 429, "Too Many", {"retry-after": cabecalho}, io.BytesIO(corpo))
        resultado, _, pedidos, dormiu = self._rodar(
            [erro(6500, 11025, "1m10.2s", "70"), erro(6500, 7800, "47.3s", "10"), "[1]"])
        self.assertEqual(resultado, [1])
        self.assertEqual(pedidos, [8000, 4775, 4775])
        self.assertEqual(dormiu, [49])

    def test_nao_encolhe_abaixo_do_minimo(self):
        resultado, origem, pedidos, _ = self._rodar([_erro_413(8000, 14000)], max_tokens=7000)
        self.assertIsNone(resultado)
        self.assertEqual(pedidos, [7000])
        self.assertIn("413", origem)
        self.assertIn("Requested 14000", origem)  # o motivo continua legível depois de lido


if __name__ == "__main__":
    unittest.main()
