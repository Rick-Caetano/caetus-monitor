"""Testes do modo foco (foco.py) e da análise nos e-mails. Sem rede.

    python -m unittest free-tier-watch/test_foco.py   (a partir da raiz)
"""
import json
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foco  # noqa: E402
import semanal  # noqa: E402

RSS = """<rss><channel>
<item><title>Brent passa de US$ 110 com ataque na Arábia Saudita - Reuters</title><link>https://n/1</link>
<source url="https://reuters.com">Reuters</source><pubDate>Thu, 22 Oct 2026 14:00:00 GMT</pubDate></item>
<item><title>Petrobras sobe na B3 &amp; dólar cai</title><link>https://n/2</link></item>
</channel></rss>"""


def item(tipo="consequencia", direcao="alta", ticker=None, provas=(), card=None, ordem=1):
    return {"tipo": tipo, "ordem": ordem, "texto": "x", "alvo": "Petróleo", "ticker": ticker, "card": card,
            "direcao": direcao, "horizonte": "dias", "provas": list(provas)}


class Noticias(unittest.TestCase):
    def test_le_rss_tira_a_fonte_do_titulo(self):
        n = foco.ler_google_news(RSS)
        self.assertEqual(n[0]["titulo"], "Brent passa de US$ 110 com ataque na Arábia Saudita")
        self.assertEqual(n[0]["fonte"], "Reuters")
        self.assertTrue(n[0]["em"].startswith("2026-10-22T14:00"))
        self.assertEqual(n[1]["titulo"], "Petrobras sobe na B3 & dólar cai")

    def test_numero_da_noticia_nunca_muda_e_repetida_nao_entra(self):
        guardadas = [{"n": 1, "titulo": "A", "link": "https://a"}, {"n": 2, "titulo": "B", "link": "https://b"}]
        todas, novas = foco.juntar_noticias(guardadas, [{"titulo": "a", "link": "https://outro"},
                                                        {"titulo": "C", "link": "https://c"},
                                                        {"titulo": "D", "link": "https://b"}])
        self.assertEqual(novas, 1)
        self.assertEqual([(n["n"], n["titulo"]) for n in todas], [(1, "A"), (2, "B"), (3, "C")])

    def test_busca_por_mercado(self):
        self.assertIn("hl=pt-BR", foco.url_busca("Vale barragem", "BR"))
        self.assertIn("hl=en-US", foco.url_busca("Vale dam", "US"))
        self.assertIn("when%3A2d", foco.url_busca("x", "BR"))


class Precos(unittest.TestCase):
    def test_ticker_da_b3_ganha_sa_e_lixo_cai(self):
        self.assertEqual(foco.normalizar_ticker("vale3"), "VALE3.SA")
        self.assertEqual(foco.normalizar_ticker("BZ=F"), "BZ=F")
        self.assertEqual(foco.normalizar_ticker("^BVSP"), "^BVSP")
        self.assertIsNone(foco.normalizar_ticker("Petrobras e Vale"))

    def test_preco_antes_do_primeiro_sinal_e_atual(self):
        dia = lambda d: int(datetime(2026, 10, d, 20, tzinfo=timezone.utc).timestamp())  # noqa: E731
        corpo = json.dumps({"chart": {"result": [{"meta": {"regularMarketPrice": 110.0, "currency": "USD"},
                                                  "timestamp": [dia(19), dia(20), dia(21), dia(22)],
                                                  "indicators": {"quote": [{"close": [95.0, 100.0, None, 108.0]}]}}]}})
        p = foco.ler_preco(corpo, date(2026, 10, 21))
        self.assertEqual((p["inicio"], p["atual"], p["var"]), (100.0, 110.0, 10.0))
        self.assertIsNone(foco.ler_preco(corpo, date(2026, 10, 19)))  # sem pregão antes: sem comparação


class Analise(unittest.TestCase):
    def test_so_o_que_e_valido(self):
        bruto = "```json\n" + json.dumps({"busca": ["a", "b", "c", "d"], "grau": "médio", "itens": [
            {"tipo": "causa", "texto": "ataque", "ticker": "BZ=F", "direcao": "alta", "provas": [1, 9]},
            {"tipo": "consequencia", "ordem": "2", "texto": "frete", "ticker": "PETR4", "card": "Petróleo",
             "direcao": "alta", "provas": ["2"]},
            {"tipo": "opiniao", "texto": "compre"},
            {"tipo": "oportunidade", "texto": "carro elétrico", "card": "Inventado", "direcao": "talvez"}]}) + "\n```"
        a = foco.ler_analise(bruto, {1, 2}, {"Petróleo"})
        self.assertEqual(a["busca"], ["a", "b", "c"])
        self.assertEqual(a["grau"], "medio")
        causa, cons, opor = a["itens"]
        self.assertEqual((causa["ticker"], causa["direcao"], causa["provas"]), (None, "incerta", [1]))
        self.assertEqual((cons["ordem"], cons["ticker"], cons["card"], cons["provas"]), (2, "PETR4.SA", "Petróleo", [2]))
        self.assertEqual((opor["card"], opor["direcao"]), (None, "incerta"))
        self.assertIsNone(foco.ler_analise("não sei", set(), set()))

    def test_chips_sem_noticia_de_chips_sai(self):
        # 09/12, avaliação real: NVDA e AMD "em alta" com provas que só falavam do fato (troca de
        # criptografia). O prompt proíbe e o modelo repetiu; a trava é no código.
        bruto = json.dumps({"itens": [
            {"tipo": "consequencia", "texto": "Medo derruba o ativo", "alvo": "Bitcoin", "ticker": "BTC-USD",
             "direcao": "baixa", "provas": [1]},
            {"tipo": "consequencia", "ordem": 2, "texto": "Mais demanda por hardware e memória", "alvo": "Chips",
             "ticker": "NVDA", "direcao": "alta", "provas": [1, 2]},
            {"tipo": "oportunidade", "texto": "Fabricantes de chips avançados ganham", "alvo": "AMD",
             "ticker": "AMD", "direcao": "alta", "provas": [2], "risco": "r", "invalida": "i"}]})
        titulos = {1: "Big tech urges switch to stronger encryption", 2: "Migration to post-quantum by 2027"}
        a = foco.ler_analise(bruto, {1, 2}, set(), titulos)
        self.assertEqual([i["ticker"] for i in a["itens"]], ["BTC-USD"])

    def test_chips_com_noticia_de_chips_fica(self):
        bruto = json.dumps({"itens": [{"tipo": "consequencia", "texto": "Mais GPUs para treinar modelos",
                                       "alvo": "Nvidia", "ticker": "NVDA", "direcao": "alta", "provas": [1]}]})
        a = foco.ler_analise(bruto, {1}, set(), {1: "Nvidia sells out of data center GPUs"})
        self.assertEqual([i["ticker"] for i in a["itens"]], ["NVDA"])

    def test_selo_vem_dos_dados(self):
        precos = {"PETR4.SA": {"var": 4.0}, "VALE3.SA": {"var": 0.5}, "BZ=F": {"var": -3.0}}
        itens = foco.selar([item(ticker="PETR4.SA"), item(ticker="VALE3.SA"), item(ticker="VALE3.SA", provas=[1, 2]),
                            item(ticker="BZ=F"), item(direcao="incerta", ticker="PETR4.SA")], precos)
        self.assertEqual([i["status"] for i in itens], ["confirmado", "hipotese", "confirmado", "contrario", "hipotese"])

    def test_efeitos_para_os_cards_e_mercado(self):
        e = foco.efeitos_da_analise([item(tipo="causa", card="X"), item(card="Petróleo"), item(card="Petróleo"),
                                     item(ticker="PETR4.SA"), item(ticker="BZ=F", direcao="baixa")])
        self.assertEqual([x.get("card") or x["ativo"] for x in e], ["Petróleo", "Petróleo (PETR4)", "Petróleo (BZ=F)"])

    def test_foco_acaba_em_48h_ou_quando_esgota(self):
        agora = datetime(2026, 10, 23, 12, tzinfo=timezone.utc)
        fim = agora + timedelta(hours=20)  # começou há 28 h
        self.assertFalse(foco.deve_encerrar({"foco_ate": fim, "foco_sem_novidade": 1}, agora))
        self.assertTrue(foco.deve_encerrar({"foco_ate": fim, "foco_sem_novidade": 2}, agora))
        cedo = agora + timedelta(hours=40)  # começou há 8 h: ainda não encerra por falta de notícia
        self.assertFalse(foco.deve_encerrar({"foco_ate": cedo, "foco_sem_novidade": 5}, agora))
        self.assertTrue(foco.deve_encerrar({"foco_ate": agora.isoformat(), "foco_sem_novidade": 0}, agora))


class Email(unittest.TestCase):
    F = {"id": 1, "titulo": "Ataque na Arábia Saudita", "categoria": "guerra", "estado": "fenomeno", "forca": 8.0,
         "resumo": "Refinarias atingidas.", "cadeia": "ataque -> menos oferta -> Brent sobe",
         "efeitos": [{"card": "Petróleo", "direcao": "alta", "efeito": "Brent mais caro"},
                     {"ativo": "Petrobras (PETR4)", "direcao": "alta", "efeito": "vende mais caro"}],
         "links": [], "sinais": [],
         "analise": {"grau": "alto", "noticias": [{"n": 1}, {"n": 2}], "precos": {"PETR4.SA": {"var": 4.2}},
                     "itens": [{**item(tipo="causa", direcao="incerta"), "texto": "drones atingiram Abqaiq",
                                "alvo": "", "status": "hipotese"},
                               {**item(ticker="PETR4.SA", provas=[1, 2], card="Petróleo"), "alvo": "Petrobras",
                                "texto": "petróleo mais caro", "status": "confirmado"},
                               {**item(tipo="consequencia", ordem=2), "alvo": "Alimentos", "texto": "diesel -> frete",
                                "status": "hipotese"},
                               {**item(tipo="oportunidade"), "alvo": "Carro elétrico", "texto": "gasolina cara",
                                "status": "contrario"}]}}

    def test_completo_mostra_secoes_selos_e_precos(self):
        assunto, texto, corpo = semanal.montar_completo(self.F, datetime(2026, 10, 24, 9))
        self.assertEqual(assunto, "[análise] Ataque na Arábia Saudita")
        self.assertIn("Destrinchado pela IA (2 notícias lidas, efeito alto no mercado)", texto)
        for parte in ("Causas:", "Consequências diretas:", "Consequências em cadeia:", "Oportunidades:"):
            self.assertIn(parte, texto)
        self.assertIn("▲ Petrobras: petróleo mais caro [confirmado por dados; PETR4 +4.2%, 2 notícias, card Petróleo]",
                      texto)
        self.assertIn("[o preço foi contra]", texto)
        self.assertIn("Quanto o mercado já andou desde o primeiro sinal: PETR4 +4.2%", texto)
        self.assertLess(texto.index("O que afeta você"), texto.index("Outros setores e ativos"))
        self.assertIn("confirmado por dados", corpo)

    def test_alerta_sem_analise_ainda(self):
        assunto, texto, _ = semanal.montar_alerta({**self.F, "analise": None}, datetime(2026, 10, 24, 9))
        self.assertEqual(assunto, "[fenômeno] Guerra: Ataque na Arábia Saudita · afeta Petróleo")
        self.assertNotIn("Destrinchado", texto)


class SegundaOrdem(unittest.TestCase):
    """F5: oportunidade com risco e o que invalida; consequência de 3ª ordem; como o mercado leu."""

    def test_le_risco_invalida_ordem_3_e_leitura_do_mercado(self):
        bruto = json.dumps({"busca": ["x"], "grau": "alto", "resumo": "r", "cadeia": "c",
                            "mercado_leu": "O ativo central já caiu 20%: o medo foi precificado antes do fato.",
                            "itens": [
                                {"tipo": "consequencia", "ordem": 3, "texto": "efeito de terceira ordem", "alvo": "x",
                                 "direcao": "baixa", "provas": []},
                                {"tipo": "oportunidade", "texto": "queda maior que o fato justifica", "alvo": "y",
                                 "ticker": "PG", "direcao": "alta", "risco": "o medo pode virar fato",
                                 "invalida": "se o problema for confirmado como imediato", "provas": []},
                                {"tipo": "causa", "texto": "causa", "risco": "não vale para causa", "provas": []}]})
        a = foco.ler_analise(bruto, set(), set())
        self.assertEqual(a["mercado_leu"][:9], "O ativo c")
        c3, op, causa = a["itens"]
        self.assertEqual(c3["ordem"], 3)
        self.assertEqual(op["risco"], "o medo pode virar fato")
        self.assertEqual(op["invalida"], "se o problema for confirmado como imediato")
        self.assertNotIn("risco", causa)

    def test_email_mostra_risco_invalida_e_leitura_do_mercado(self):
        f = {"analise": {"grau": "alto", "mercado_leu": "Medo precificado: o ativo central caiu antes do fato.",
                         "noticias": [], "precos": {},
                         "itens": [{"tipo": "oportunidade", "ordem": 1, "texto": "barato demais", "alvo": "Setor Y",
                                    "ticker": None, "card": None, "direcao": "alta", "provas": [], "status": "hipotese",
                                    "risco": "o medo pode virar fato", "invalida": "confirmação de ameaça imediata"},
                                   {"tipo": "consequencia", "ordem": 3, "texto": "terceira ordem", "alvo": "Z",
                                    "ticker": None, "card": None, "direcao": "baixa", "provas": [], "status": "hipotese"}]}}
        texto, corpo = semanal.analise_blocos(f)
        junto = chr(10).join(texto)
        self.assertIn("Como o mercado leu: Medo precificado", junto)
        self.assertIn("Risco: o medo pode virar fato", junto)
        self.assertIn("Invalida se: confirmação de ameaça imediata", junto)
        self.assertIn("terceira ordem", junto)
        self.assertIn("Risco:", corpo)


class PromptsHonestos(unittest.TestCase):
    """A avaliação usa o caso da criptografia de 05/12: ele não pode estar como exemplo nos prompts."""

    def test_prompts_nao_trazem_o_caso_da_avaliacao(self):
        import fenomenos
        for prompt in (fenomenos.PROMPT, foco.PROMPT):
            baixo = prompt.lower()
            for palavra in ("cripto", "bitcoin", "criptografia", "quântic", "quantum"):
                self.assertNotIn(palavra, baixo)

    def test_triagem_pede_segunda_ordem_e_proibe_o_molde_de_gpu(self):
        import fenomenos
        baixo = fenomenos.PROMPT.lower()
        self.assertIn("quem perde", baixo)
        self.assertIn("quem ganha", baixo)
        self.assertIn("antes de o fato acontecer", baixo)
        self.assertIn("molde", baixo)

    def test_quem_perde_vai_alem_do_ativo_que_ja_caiu(self):
        """Avaliação de 09/12, 3 de 3 voltas: a triagem parou no ativo que caiu e nunca chegou a
        quem mais depende da mesma coisa (no caso real, bancos e pagamentos)."""
        import fenomenos
        baixo = fenomenos.PROMPT.lower()
        self.assertIn("não só o ativo que já caiu", baixo)
        self.assertIn("quem perde", foco.PROMPT.lower())

    def test_lista_de_quem_depende_de_quase_tudo(self):
        """Conselho 09/12: a última mudança de prompt antes de contar os 60 dias. A triagem e o foco
        passam sempre pelos setores que dependem de quase tudo, em vez de parar no ativo que caiu."""
        import fenomenos
        for prompt in (fenomenos.PROMPT, foco.PROMPT):
            baixo = prompt.lower()
            for setor in ("bancos e meios de pagamento", "energia", "seguradoras", "transporte e logística",
                          "telecom e nuvem"):
                self.assertIn(setor, baixo)

    def test_molde_de_chips_vale_com_outras_palavras(self):
        """Primeiro foco real (09/12): o molde voltou como "hardware e memória" ligado à NVDA, com
        provas que só falavam do fato. A proibição precisa pegar os sinônimos e exigir a notícia."""
        baixo = foco.PROMPT.lower()
        for palavra in ("hardware", "memória", "gpu"):
            self.assertIn(palavra, baixo)
        self.assertIn("notícia numerada que fale de chips", baixo)


class NivelDoFoco(unittest.TestCase):
    """Groq grátis (8 mil tokens por minuto): com raciocínio alto o gpt-oss gastou 4.798 tokens
    pensando e não escreveu nada (finish=length) no caso real de 05/12; com médio a análise saiu
    inteira em 6,6 mil tokens. O foco pede médio."""

    def test_foco_pede_raciocinio_medio(self):
        from unittest import mock
        vistos = {}

        def perguntar(entrada, prompt, aceitar, max_tokens=2000, raciocinio="low"):
            vistos.update(max_tokens=max_tokens, raciocinio=raciocinio)
            return None, "sem IA no teste"
        f = {"titulo": "Fraqueza na criptografia", "categoria": "tecnologia", "analise": {}, "efeitos": [],
             "primeiro_em": "2026-12-06T03:00:00+00:00", "resumo": "", "cadeia": ""}
        with mock.patch.object(foco.resumir, "perguntar", perguntar):
            foco.aprofundar(f, [], lambda url, headers=None: (500, ""),
                            datetime(2026, 12, 6, 4, tzinfo=timezone.utc))
        self.assertEqual(vistos["raciocinio"], "medium")


class ModoReduzido(unittest.TestCase):
    """Conselho 09/12: um modelo que ainda não passou no avaliar.py responde (melhor que ficar sem
    aviso), mas sem "oportunidade" e com o aviso no e-mail. Conta o modelo, não o provedor: o mesmo
    gpt-oss-120b na Groq, na Cerebras ou no OpenRouter é o modelo avaliado."""

    ANALISE = {"busca": [], "grau": "alto", "resumo": "r", "cadeia": "c", "mercado_leu": None,
               "itens": [{"tipo": "causa", "ordem": 1, "texto": "causa", "alvo": "", "ticker": None, "card": None,
                          "direcao": "incerta", "horizonte": None, "provas": []},
                         {"tipo": "oportunidade", "ordem": 1, "texto": "barato demais", "alvo": "Setor Y",
                          "ticker": None, "card": None, "direcao": "alta", "horizonte": None, "provas": [],
                          "risco": "o medo vira fato", "invalida": "ameaça confirmada"}]}

    def _aprofundar(self, origem):
        from unittest import mock
        f = {"titulo": "Fraqueza na criptografia", "categoria": "tecnologia", "analise": {}, "efeitos": [],
             "primeiro_em": "2026-12-06T03:00:00+00:00", "resumo": "", "cadeia": ""}
        with mock.patch.object(foco, "analisar", lambda *a, **k: (json.loads(json.dumps(self.ANALISE)), origem)):
            analise, _, _ = foco.aprofundar(f, [], lambda url, headers=None: (500, ""),
                                            datetime(2026, 12, 6, 4, tzinfo=timezone.utc))
        return analise

    def test_avaliado_conta_o_modelo_nao_o_provedor(self):
        import resumir
        self.assertTrue(resumir.avaliado("groq/openai/gpt-oss-120b"))
        self.assertTrue(resumir.avaliado("cerebras/gpt-oss-120b"))
        self.assertTrue(resumir.avaliado("openrouter/openai/gpt-oss-120b:free"))
        self.assertFalse(resumir.avaliado("nvidia/openai/gpt-oss-20b"))
        self.assertTrue(resumir.avaliado("gemini/gemini-flash-latest"))  # 23/26 em 09/12
        self.assertFalse(resumir.avaliado("kilo/kilo-auto/free"))
        self.assertFalse(resumir.avaliado("nenhuma chave de IA configurada"))

    def test_modelo_nao_avaliado_tira_a_oportunidade_e_marca(self):
        a = self._aprofundar("kilo/kilo-auto/free")
        self.assertEqual([i["tipo"] for i in a["itens"]], ["causa"])
        self.assertEqual(a["modo_reduzido"], "kilo/kilo-auto/free")

    def test_modelo_avaliado_fica_com_tudo(self):
        a = self._aprofundar("groq/openai/gpt-oss-120b")
        self.assertEqual([i["tipo"] for i in a["itens"]], ["causa", "oportunidade"])
        self.assertNotIn("modo_reduzido", a)

    def test_email_avisa_o_modo_reduzido(self):
        f = {"analise": dict(self.ANALISE, itens=[dict(self.ANALISE["itens"][0], status="hipotese")],
                             noticias=[], precos={}, modo_reduzido="kilo/kilo-auto/free")}
        texto, corpo = semanal.analise_blocos(f)
        self.assertIn("Modo reduzido", chr(10).join(texto))
        self.assertIn("kilo-auto/free", corpo)
        self.assertIn("sem oportunidades", corpo)


if __name__ == "__main__":
    unittest.main()
