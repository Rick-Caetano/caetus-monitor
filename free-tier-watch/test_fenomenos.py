"""Testes dos fenômenos (sinais.py, fenomenos.py, semanal.py).

Unitários (sem rede) sempre rodam. Os de integração rodam contra a branch `testes` do Neon
quando `DATABASE_URL_TESTE` existe; sem ela, são pulados.

    python -m unittest free-tier-watch/test_fenomenos.py   (a partir da raiz)
"""
import json
import os
import sys
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fenomenos  # noqa: E402
import semanal  # noqa: E402
import sinais  # noqa: E402
import watch  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")

TRENDS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel>
<item><title>barragem</title><ht:approx_traffic>500,000+</ht:approx_traffic>
<ht:news_item><ht:news_item_title>Barragem rompe em MG</ht:news_item_title>
<ht:news_item_url>https://g1.globo.com/a</ht:news_item_url></ht:news_item></item>
<item><title>datafolha</title><ht:approx_traffic>10000+</ht:approx_traffic></item>
</channel></rss>"""

TRENDS24 = ("<h3 class=title>1</h3><ol class=trend-card__list>"
            "<li><span class=trend-name><a href=x class=trend-link>#Brumadinho</a></span></li>"
            "<li><span class=trend-name><a href=x class=trend-link>Vale</a></span></li></ol>"
            "<h3 class=title>2</h3><ol class=trend-card__list>"
            "<li><span class=trend-name><a href=x class=trend-link>#Brumadinho</a></span></li>"
            "<li><span class=trend-name><a href=x class=trend-link>Flamengo &amp; Cia</a></span></li></ol>")

BLUESKY = json.dumps({"trends": [{"displayName": "Dam collapse in Brazil", "postCount": 2400,
                                  "link": "/profile/x/feed/1", "description": "A dam failed"}]})

HN = json.dumps({"hits": [{"objectID": "41", "title": "Computer use, a new Claude", "points": 1454,
                           "url": "https://anthropic.com/news"}]})


def sinal(fonte, nome, valor, mercado="BR"):
    s = {"fonte": fonte, "termo": sinais.termo(nome), "nome": nome, "mercado": mercado, "valor": valor,
         "rotulo": f"{fonte}: {valor}", "manchete": "", "link": f"https://x/{sinais.termo(nome)}"}
    s["pontos"] = sinais.pontos(s)
    return s


class Ligacoes(unittest.TestCase):
    """Rodadas de 04 e 05/12 caíram com 'ON CONFLICT DO UPDATE command cannot affect row a second
    time': o mesmo (fenômeno, fonte, termo) entrou duas vezes no mesmo lote."""

    def test_ligacao_repetida_vira_uma_linha_com_o_maior(self):
        class Db:
            def lote(self, comandos):
                self.comandos = comandos
        db = Db()
        fraco, forte = sinal("x", "Vale", 3), sinal("x", "Vale", 9)
        outra = sinal("trends", "Vale", 50000)
        fenomenos._ligar(db, [(7, fraco), (7, forte), (7, outra), (8, fraco)], date(2026, 12, 5))
        linhas = json.loads(db.comandos[0][1][0])
        chaves = [(l["fenomeno_id"], l["fonte"], l["termo"]) for l in linhas]
        self.assertEqual(len(chaves), len(set(chaves)))
        self.assertEqual(len(linhas), 3)
        vale7 = next(l for l in linhas if l["fenomeno_id"] == 7 and l["fonte"] == "x")
        self.assertEqual(vale7["pontos"], forte["pontos"])
        self.assertEqual(vale7["valor"], 9)


class EfeitosComTicker(unittest.TestCase):
    def test_efeito_de_mercado_guarda_o_ticker_para_a_leitura_do_mercado(self):
        d = {"mercado": [{"ativo": "Vale", "ticker": "vale3", "direcao": "baixa", "efeito": "multas"},
                         {"ativo": "Ouro", "ticker": "nome por extenso", "direcao": "alta", "efeito": "refúgio"}]}
        efeitos = sinais.ler_efeitos(d, set())
        self.assertEqual(efeitos[0]["ticker"], "VALE3.SA")
        self.assertNotIn("ticker", efeitos[1])


class EntradaComMercado(unittest.TestCase):
    def test_candidato_de_mercado_vem_marcado_e_abertos_mostram_seus_ativos(self):
        cands = [{"nome": "Procter & Gamble", "rotulo": "Procter & Gamble −9,5% em 3 pregões (z −4,2)",
                  "manchete": "Procter & Gamble −9,5% em 3 pregões", "fonte": "mercado"},
                 {"nome": "novo modelo", "rotulo": "Hacker News: 900 pontos", "fonte": "hn"}]
        abertos = [{"id": 3, "estado": "verificando", "categoria": "economia", "titulo": "Tarifa sobre higiene",
                    "efeitos": [{"ativo": "P&G", "ticker": "PG", "direcao": "baixa"}], "itens": None}]
        e = fenomenos.entrada_ia(cands, abertos, [])
        self.assertIn("1. [MERCADO] Procter & Gamble | Procter & Gamble −9,5% em 3 pregões (z −4,2)", e)
        self.assertIn("2. novo modelo | Hacker News: 900 pontos", e)
        self.assertIn("- id 3 [verificando, economia] Tarifa sobre higiene (ativos: PG baixa)", e)


class Leitura(unittest.TestCase):
    def test_trends_le_trafego_manchete_e_link(self):
        s = sinais.ler_trends(TRENDS, "BR")
        self.assertEqual([x["valor"] for x in s], [500000, 10000])
        self.assertEqual(s[0]["manchete"], "Barragem rompe em MG")
        self.assertEqual(s[0]["link"], "https://g1.globo.com/a")
        self.assertIn("500 mil+", s[0]["rotulo"])

    def test_trafego_em_formatos_diferentes(self):
        self.assertEqual(sinais.numero_trafego("200K+"), 200000)
        self.assertEqual(sinais.numero_trafego("2M+"), 2000000)
        self.assertEqual(sinais.numero_trafego("lixo"), 0)

    def test_numeros_por_extenso_curto(self):
        self.assertEqual([sinais._milhar(n) for n in (2_000_000, 1_500_000, 500_000, 1454, 300)],
                         ["2 mi", "1,5 mi", "500 mil", "1.454", "300"])

    def test_trends24_conta_horas_no_topo(self):
        s = {x["nome"]: x["valor"] for x in sinais.ler_trends24(TRENDS24, "BR")}
        self.assertEqual(s["#Brumadinho"], 2)
        self.assertEqual(s["Vale"], 1)
        self.assertIn("Flamengo & Cia", s)

    def test_bluesky_e_hn(self):
        b = sinais.ler_bluesky(BLUESKY)[0]
        self.assertEqual((b["valor"], b["link"]), (2400, "https://bsky.app/profile/x/feed/1"))
        h = sinais.ler_hn(HN)[0]
        self.assertEqual((h["valor"], h["termo"]), (1454, "hn 41"))

    def test_termo_ignora_hashtag_acento_e_caixa(self):
        self.assertEqual(sinais.termo("#Rompimento da Barragem"), sinais.termo("rompimento da barragém"))


class Pontos(unittest.TestCase):
    def test_escadas_por_fonte(self):
        self.assertEqual(sinal("trends", "a", 10000)["pontos"], 1)      # dia comum no Brasil
        self.assertEqual(sinal("trends", "a", 500000)["pontos"], 4)
        self.assertEqual(sinal("trends", "a", 50000, "US")["pontos"], 2)
        self.assertEqual(sinal("x", "a", 14)["pontos"], 3)
        self.assertEqual(sinal("hn", "a", 1454)["pontos"], 3)
        self.assertEqual(sinal("bluesky", "a", 5000)["pontos"], 1)       # Bluesky só reforça

    def test_noticias_por_paises_ou_veiculos(self):
        s = sinais.sinal_de_assunto({"id": 9, "titulo": "Brent", "paises": 38, "veiculos": 40})
        self.assertEqual((sinais.pontos(s), s["termo"]), (3, "item 9"))
        s = sinais.sinal_de_assunto({"id": 9, "titulo": "Brent", "paises": None, "veiculos": 12})
        self.assertEqual(sinais.pontos(s), 1)

    def test_forca_soma_o_melhor_de_cada_fonte(self):
        lista = [sinal("trends", "a", 500000), sinal("trends", "b", 20000), sinal("x", "c", 14)]
        self.assertEqual(sinais.forca(lista), 7.0)

    def test_candidatos_precisam_de_pontos_e_ser_novos(self):
        lista = [sinal("trends", "barragem", 500000), sinal("trends", "datafolha", 10000), sinal("x", "vale", 14)]
        nomes = [c["nome"] for c in sinais.candidatos(lista, {"vale"})]
        self.assertEqual(nomes, ["barragem"])

    def test_uma_fonte_nao_ocupa_todas_as_vagas(self):
        lista = [sinal("x", f"hashtag {n}", 14) for n in range(20)] + [sinal("hn", "claude", 600, "global")]
        escolhidos = sinais.candidatos(lista, set(), por_fonte=6)
        self.assertEqual(len(escolhidos), 7)
        self.assertIn("claude", [c["nome"] for c in escolhidos])


class Estados(unittest.TestCase):
    def test_estado_inicial(self):
        self.assertEqual(sinais.estado_inicial("fenomeno", "catastrofe", 4), "fenomeno")
        self.assertEqual(sinais.estado_inicial("fenomeno", "catastrofe", 2), "verificando")
        self.assertEqual(sinais.estado_inicial("fenomeno", "tecnologia", 9), "verificando")
        self.assertEqual(sinais.estado_inicial("nao", "outro", 9), "descartado")
        self.assertEqual(sinais.estado_inicial("verificar", "guerra", 10), "fenomeno")  # atenção já decidiu
        self.assertEqual(sinais.estado_inicial("verificar", "guerra", 4), "verificando")

    def test_verificacao_confirma_com_dias_e_forca(self):
        dias = [date(2026, 10, 20), date(2026, 10, 22), date(2026, 10, 24)]
        self.assertEqual(sinais.proximo_estado("verificando", dias, 3, date(2026, 10, 24)), "fenomeno")
        self.assertEqual(sinais.proximo_estado("verificando", dias, 2, date(2026, 10, 24)), "verificando")
        self.assertEqual(sinais.proximo_estado("verificando", dias[:2], 5, date(2026, 10, 24)), "verificando")

    def test_verificacao_esfria_sem_sinal(self):
        self.assertEqual(sinais.proximo_estado("verificando", [date(2026, 10, 1)], 2, date(2026, 10, 12)), "descartado")
        self.assertEqual(sinais.proximo_estado("fenomeno", [date(2026, 10, 1)], 2, date(2026, 10, 30)), "fenomeno")


class Classificacao(unittest.TestCase):
    def test_aceita_so_o_que_e_valido(self):
        bruto = "Aqui está:\n```json\n" + json.dumps([
            {"ns": [1, 2], "acao": "fenomeno", "categoria": "catastrofe", "titulo": "Barragem rompe em MG",
             "efeitos": [{"card": "Vale", "direcao": "baixa", "efeito": "multa e paralisação"},
                         {"card": "Inventado", "direcao": "alta", "efeito": "x"}]},
            {"ns": [2, 3], "acao": "nao", "categoria": "outro", "titulo": "Datafolha", "motivo": "eleição"},
            {"ns": [4], "acao": "mesmo", "mesmo_id": 99},
            {"ns": [5], "acao": "chutar", "titulo": "x"},
        ]) + "\n```"
        r = fenomenos.ler_classificacao(bruto, 5, abertos={7}, cards={"Vale"})
        self.assertEqual([d["ns"] for d in r], [[1, 2], [3]])  # 2 já foi usado; 99 não está aberto
        self.assertEqual(r[0]["efeitos"], [{"card": "Vale", "direcao": "baixa", "efeito": "multa e paralisação"}])

    def test_efeitos_no_mercado_alem_dos_cards(self):
        d = {"efeitos": [{"card": "Vale", "direcao": "baixa", "efeito": "x"}],
             "mercado": [{"ativo": "Vale (VALE3)", "direcao": "chutou", "efeito": "multas"}] * 5}
        r = sinais.ler_efeitos(d, {"Vale"})
        self.assertEqual(len(r), 4)  # 1 card + no máximo 3 do mercado
        self.assertEqual(r[1], {"ativo": "Vale (VALE3)", "direcao": "incerta", "efeito": "multas"})

    def test_resposta_sem_json_nao_quebra(self):
        self.assertEqual(fenomenos.ler_classificacao("não sei", 3, set(), set()), [])

    def test_efeito_em_chips_sem_sinal_de_chips_sai(self):
        # 09/12, avaliação real: a triagem de uma declaração sobre criptografia saiu "GPUs e chips em
        # alta, NVDA e AMD", sem nenhum sinal que falasse de chips. A trava é no código.
        cands = [{"fonte": "hn", "nome": "Joint statement on recent advances in cryptography", "rotulo": "HN"},
                 {"fonte": "mercado", "nome": "Bitcoin", "rotulo": "Bitcoin −26,9% em 3 pregões"}]
        decisao = {"ns": [1, 2], "acao": "fenomeno", "categoria": "tecnologia", "titulo": "Criptografia",
                   "efeitos": [{"ativo": "Nvidia", "ticker": "NVDA", "direcao": "alta", "efeito": "mais GPUs"},
                               {"card": "Chips e memória", "direcao": "alta", "efeito": "demanda por chips"},
                               {"ativo": "Bitcoin", "ticker": "BTC-USD", "direcao": "baixa", "efeito": "medo"}]}
        with mock.patch.object(fenomenos.resumir, "perguntar", return_value=([decisao], "teste")):
            decisoes, _ = fenomenos.classificar(cands, [], [])
        self.assertEqual([e.get("ticker") or e.get("card") for e in decisoes[0]["efeitos"]], ["BTC-USD"])

    def test_efeito_em_chips_com_sinal_de_chips_fica(self):
        cands = [{"fonte": "hn", "nome": "Nvidia unveils new data center GPU", "rotulo": "HN"}]
        decisao = {"ns": [1], "acao": "fenomeno", "categoria": "tecnologia", "titulo": "GPU nova",
                   "efeitos": [{"ativo": "Nvidia", "ticker": "NVDA", "direcao": "alta", "efeito": "vendas"}]}
        with mock.patch.object(fenomenos.resumir, "perguntar", return_value=([decisao], "teste")):
            decisoes, _ = fenomenos.classificar(cands, [], [])
        self.assertEqual(len(decisoes[0]["efeitos"]), 1)


FEN = {"id": 1, "titulo": "Barragem rompe em MG", "categoria": "catastrofe", "estado": "fenomeno",
       "resumo": "Barragem da Vale rompeu.", "cadeia": "Rompimento -> multas -> Vale cai",
       "efeitos": [{"card": "Vale", "direcao": "baixa", "efeito": "multas e paralisação"}], "forca": 7.0,
       "links": [{"url": "https://g1.globo.com/a", "texto": "x"}], "novo": True,
       "sinais": [{"fonte": "trends", "rotulo": "Google Trends BR: 500 mil+ buscas", "pontos": 4, "dia": "2026-10-22"},
                  {"fonte": "x", "rotulo": "X BR: 14 h entre os assuntos do momento", "pontos": 3, "dia": "2026-10-22"}]}
VER = {**FEN, "id": 2, "titulo": "IA que mexe no computador", "categoria": "tecnologia", "estado": "verificando",
       "efeitos": [], "forca": 3.0, "sinais": [
           {"fonte": "hn", "rotulo": "Hacker News: 1,5 mil pontos", "pontos": 3, "dia": "2026-10-20"},
           {"fonte": "hn", "rotulo": "Hacker News: 600 pontos", "pontos": 2, "dia": "2026-10-22"}]}


class Newsletter(unittest.TestCase):
    AGORA = datetime(2026, 10, 26, 7, tzinfo=timezone.utc)

    def test_fenomeno_com_evidencias_caminho_e_efeito(self):
        assunto, texto, html = semanal.montar([FEN], [VER], self.AGORA)
        self.assertIn("1 fenômeno · Barragem rompe em MG", assunto)
        self.assertIn("Caminho: Rompimento -> multas -> Vale cai", texto)
        self.assertIn("▼ Vale (pressão de baixa)", texto)
        _, texto2, _ = semanal.montar([{**FEN, "efeitos": [{"ativo": "Vale (VALE3)", "direcao": "baixa", "efeito": "multas"}]}],
                                      [], self.AGORA)
        self.assertIn("Outros setores e ativos:\n   ▼ Vale (VALE3) (pressão de baixa): multas", texto2)
        self.assertIn("O que afeta você:\n   ▼ Vale (pressão de baixa)", texto)
        self.assertIn("Google Trends BR: 500 mil+ buscas · X BR", texto)
        self.assertLess(texto.index("Fenômenos da semana"), texto.index("Em verificação"))
        self.assertIn("Visto em 2 dias desde 20/10; força 3 → 2 (caindo).", texto)
        self.assertIn('href="https://g1.globo.com/a"', html)
        self.assertIn("não são recomendação", texto)

    def test_semana_calma(self):
        assunto, texto, _ = semanal.montar([], [VER], self.AGORA)
        self.assertIn("nada grande · 1 em verificação", assunto)
        self.assertIn("Nada grande nesta semana", texto)

    def test_secao_ia_agrupa_mudancas_e_mostra_candidatos(self):
        mudancas = [
            {"provedor_id": "groq", "provedor": "Groq", "tipo": "modelo_entrou", "detalhe": "llama-4"},
            {"provedor_id": "groq", "provedor": "Groq", "tipo": "modelo_saiu", "detalhe": "llama-3"},
            {"provedor_id": "nvidia", "provedor": "NVIDIA", "tipo": "modelo_entrou", "detalhe": "nemotron"},
        ]

        _, texto, corpo = semanal.montar([], [], self.AGORA, mudancas_ia=mudancas, candidatos_ia=2)

        self.assertIn("== IA: o que mudou ==", texto)
        self.assertIn("Groq", texto)
        self.assertIn("llama-4", texto)
        self.assertIn("llama-3", texto)
        self.assertIn("2 provedores esperando seu OK no painel (Radar > IA)", texto)
        self.assertIn("IA: o que mudou", corpo)
        self.assertIn("2 provedores esperando seu OK no painel (Radar &gt; IA)", corpo)

    def test_secao_ia_some_sem_mudancas_e_candidatos(self):
        _, texto, corpo = semanal.montar([], [], self.AGORA)
        self.assertNotIn("IA: o que mudou", texto)
        self.assertNotIn("IA: o que mudou", corpo)

    def test_html_escapa_o_que_vem_de_fora(self):
        _, _, html = semanal.montar([{**FEN, "titulo": "<script>x</script>"}], [], self.AGORA)
        self.assertNotIn("<script>", html)

    def test_mercado_da_semana_e_cegueira(self):
        movs = [{"ticker": "PG", "nome": "Procter & Gamble", "dia": date(2026, 10, 23), "var3": -9.5, "z3": -4.2,
                 "explicado": None},
                {"ticker": "VALE3.SA", "nome": "Vale", "dia": "2026-10-21", "var3": -8.0, "z3": -3.1,
                 "explicado": "Barragem rompe em MG"}]
        buracos = [(datetime(2026, 10, 20, 22, tzinfo=timezone.utc), datetime(2026, 10, 23, 10, tzinfo=timezone.utc))]
        assunto, texto, html = semanal.montar([], [], self.AGORA, mercado_semana=movs, buracos=buracos)
        self.assertNotIn("nada grande", assunto)
        self.assertIn("mercado fora do normal · Procter & Gamble −9,5%", assunto)
        self.assertNotIn("Nada grande nesta semana", texto)
        self.assertIn("== Mercado da semana ==", texto)
        self.assertIn("▼ Procter & Gamble −9,5% em 3 pregões (z −4,2), 23/10: nenhum fenômeno explica", texto)
        self.assertIn("▼ Vale −8,0% em 3 pregões (z −3,1), 21/10: ligado a Barragem rompe em MG", texto)
        self.assertIn("O monitor ficou sem rodar de 20/10 19h a 23/10 07h", texto)  # horário de Brasília
        self.assertLess(texto.index("O monitor ficou sem rodar"), texto.index("Fenômenos da semana"))
        self.assertIn("Mercado da semana", html)

    def test_semana_sem_mercado_nem_buraco_nao_muda(self):
        _, texto, _ = semanal.montar([FEN], [], self.AGORA, mercado_semana=[], buracos=[])
        self.assertNotIn("Mercado da semana", texto)
        self.assertNotIn("sem rodar", texto)

    def test_alerta(self):
        assunto, texto, _ = semanal.montar_alerta(FEN, self.AGORA)
        self.assertEqual(assunto, "[fenômeno] Catástrofe: Barragem rompe em MG · afeta Vale")
        self.assertIn("O que afeta você:\n   ▼ Vale", texto)
        self.assertIn("análise completa chega por e-mail", texto)


def _buscar_falso(url, headers=None, timeout=30):
    if "geo=BR" in url:
        return 200, TRENDS
    if "trends24.in/brazil" in url:
        return 200, TRENDS24
    if "bsky" in url:
        return 200, BLUESKY
    if "algolia" in url:
        return 200, HN
    if "news.google.com" in url:
        return 200, NOTICIAS_RSS
    if "finance.yahoo.com" in url and "VALE3.SA" in url:
        return 200, PRECO_VALE
    return 503, "fora do ar"


NOTICIAS_RSS = """<rss><channel>
<item><title>Vale suspende operações após rompimento - G1</title><link>https://n/1</link><source>G1</source>
<pubDate>Thu, 22 Oct 2026 14:00:00 GMT</pubDate></item>
<item><title>Ações da Vale despencam na B3 - Valor</title><link>https://n/2</link><source>Valor</source>
<pubDate>Thu, 22 Oct 2026 15:00:00 GMT</pubDate></item>
</channel></rss>"""

PRECO_VALE = json.dumps({"chart": {"result": [{
    "meta": {"regularMarketPrice": 54.0, "currency": "BRL"},
    "timestamp": [int(time.time()) - 3 * 86400, int(time.time())],
    "indicators": {"quote": [{"close": [60.0, 54.0]}]}}]}})


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    """Rodada de fenômenos e semanal contra a branch `testes`, com fontes e IA simuladas."""

    @classmethod
    def setUpClass(cls):
        import banco
        from neon import Neon
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)
        cls.db.consultar("delete from usuarios")  # a rodada passa por todos os usuários da branch
        cls.db.consultar("delete from mercado")  # leitura de mercado de outro teste viraria candidato aqui
        cls.uid = cls.db.consultar("insert into usuarios (email) values ('fenomenos@teste.local') returning id")[0]["id"]
        cls.db.consultar("insert into acompanhamentos (usuario_id, tipo, nome, descricao) "
                         "values ($1, 'investimento', 'Vale', 'Tenho VALE3')", [cls.uid])

    @classmethod
    def tearDownClass(cls):
        cls.db.consultar("delete from usuarios where id = $1", [cls.uid])

    def _ia(self, entrada, prompt, aceitar, max_tokens=2000, **_):
        if prompt is fenomenos.foco.PROMPT:
            return aceitar(json.dumps({
                "busca": ["Vale barragem"], "grau": "alto", "resumo": "Barragem rompeu; Vale parou minas.",
                "itens": [
                    {"tipo": "causa", "texto": "Barragem de rejeitos rompeu", "alvo": "Vale", "provas": [1]},
                    {"tipo": "consequencia", "ordem": 1, "texto": "Multas e minas paradas", "alvo": "Vale",
                     "ticker": "VALE3", "card": "Vale", "direcao": "baixa", "provas": [1, 2]},
                    {"tipo": "oportunidade", "texto": "Concorrentes vendem mais minério", "alvo": "Minério",
                     "direcao": "alta", "provas": []}]})), "falsa/gpt-oss-120b"  # o modelo avaliado (sem modo reduzido)
        if prompt is fenomenos.PROMPT_DEPENDENCIAS:
            cid = self.db.consultar("select id from acompanhamentos where usuario_id = $1", [self.uid])[0]["id"]
            return aceitar(json.dumps([{"id": int(cid), "dependencias": "minério, China, dólar"}])), "falsa"
        linhas = entrada.split("CANDIDATOS:\n")[1].splitlines()
        respostas = []
        for n, l in enumerate(linhas, 1):
            if "Brumadinho" in l or "barragem" in l or "Dam collapse" in l:
                respostas.append({"ns": [n], "acao": "fenomeno", "categoria": "catastrofe", "titulo": "Barragem rompe em MG",
                                  "cadeia": "Rompimento -> multas -> Vale",
                                  "efeitos": [{"card": "Vale", "direcao": "baixa", "efeito": "multas"}]})
            elif "Claude" in l:
                respostas.append({"ns": [n], "acao": "verificar", "categoria": "tecnologia", "titulo": "IA no computador"})
        # junta as evidências da barragem num fenômeno só
        barragem = [r for r in respostas if r["titulo"] == "Barragem rompe em MG"]
        if len(barragem) > 1:
            barragem[0]["ns"] = [n for r in barragem for n in r["ns"]]
            respostas = [r for r in respostas if r not in barragem[1:]]
        return aceitar(json.dumps(respostas)), "falsa"

    def test_rodada_cria_fenomeno_verificacao_e_reaproveita_termos(self):
        agora = datetime(2026, 10, 22, 15, tzinfo=timezone.utc)
        with mock.patch.object(fenomenos.resumir, "perguntar", self._ia) as _:
            r1 = fenomenos.rodar(self.db, agora=agora, buscar_fn=_buscar_falso)
            r2 = fenomenos.rodar(self.db, agora=agora, buscar_fn=_buscar_falso)
        self.assertTrue(any("fonte com falha: Google Trends US" in l for l in r1))
        fen = self.db.consultar("select titulo, estado, categoria, forca::float as forca, efeitos from fenomenos "
                                "where usuario_id = $1 order by id", [self.uid])
        self.assertEqual([(f["titulo"], f["estado"]) for f in fen],
                         [("Barragem rompe em MG", "fenomeno"), ("IA no computador", "verificando")])
        self.assertGreaterEqual(fen[0]["forca"], 4)
        self.assertEqual(fen[0]["efeitos"][0]["card"], "Vale")
        self.assertTrue(any("0 candidato(s)" in l for l in r2))  # segunda rodada: tudo já conhecido
        # modo foco: a barragem confirmada ganhou foco e análise já na primeira rodada
        a = self.db.consultar("select analise, foco_ate is not null as em_foco, foco_sem_novidade from fenomenos "
                              "where usuario_id = $1 and estado = 'fenomeno'", [self.uid])[0]
        self.assertTrue(a["em_foco"])
        selos = {i["tipo"]: i["status"] for i in a["analise"]["itens"]}
        self.assertEqual(selos, {"causa": "hipotese", "consequencia": "confirmado", "oportunidade": "hipotese"})
        self.assertEqual(a["analise"]["precos"]["VALE3.SA"]["var"], -10.0)
        self.assertEqual(a["foco_sem_novidade"], 1)  # segunda rodada não trouxe notícia nova
        dep = self.db.consultar("select dependencias from acompanhamentos where usuario_id = $1", [self.uid])
        self.assertEqual(dep[0]["dependencias"], "minério, China, dólar")

        enviados = []
        with mock.patch.object(semanal, "enviar", lambda para, assunto, *a: enviados.append(assunto)), \
                mock.patch.object(semanal.resumir, "perguntar", return_value=(None, "sem IA")):
            fenomenos._avisar(self.db, {"id": self.uid, "email": "fenomenos@teste.local", "alertas_por_dia": 3}, agora)
            fenomenos._avisar(self.db, {"id": self.uid, "email": "fenomenos@teste.local", "alertas_por_dia": 3}, agora)
            semanal.rodar(self.db, emails=["fenomenos@teste.local"])
            semanal.rodar(self.db, emails=["fenomenos@teste.local"])
        self.assertEqual(enviados[0], "[fenômeno] Catástrofe: Barragem rompe em MG · afeta Vale")  # um aviso só
        self.assertEqual(len(enviados), 2)  # aviso + uma semanal (a segunda é barrada pela trava)
        self.assertIn("1 fenômeno", enviados[1])
        # Conselho 09/12: cada decisão da rodada fica registrada (responde "por que (não) me avisou?")
        dec = self.db.consultar("select decisao, fenomeno_id is not null as tem_fen, envio_id is not null as tem_envio "
                                "from decisoes where usuario_id = $1 order by id", [self.uid])
        tipos = [d["decisao"] for d in dec]
        self.assertIn("triagem:fenomeno", tipos)
        self.assertIn("triagem:verificar", tipos)
        self.assertEqual(tipos.count("aviso_enviado"), 1)
        # (outros testes da classe apagam o fenômeno deles: a decisão fica, com fenomeno_id nulo)
        self.assertTrue(all(d["tem_fen"] for d in dec if d["decisao"].startswith("triagem:") or d["decisao"] == "aviso_enviado"))
        self.assertTrue(next(d for d in dec if d["decisao"] == "aviso_enviado")["tem_envio"])

    def test_reacao_do_mercado_confirma_verificacao(self):
        fid = self.db.consultar(
            "insert into fenomenos (usuario_id, titulo, categoria, estado, ultimo_sinal_em) "
            "values ($1, 'Teste mercado confirma', 'economia', 'verificando', now()) returning id", [self.uid])[0]["id"]
        fid = int(fid)
        hoje = date(2026, 12, 5)
        try:
            fenomenos._ligar(self.db, [(fid, {"fonte": "hn", "termo": "teste-hn", "pontos": 3, "valor": 900,
                                              "rotulo": "Hacker News: 900 pontos"})], hoje - timedelta(days=2))
            fenomenos._ligar(self.db, [(fid, {"fonte": "mercado", "termo": "teste-pg", "pontos": 2, "valor": 2.6,
                                              "rotulo": "P&G −4,1% em 3 pregões (z −2,6)"})], hoje)
            mudancas = fenomenos._recalcular(self.db, self.uid, hoje)
            self.assertIn({"id": fid, "de": "verificando", "para": "fenomeno"}, mudancas)
        finally:
            self.db.consultar("delete from fenomenos where id = $1", [fid])

    def test_fim_do_foco_manda_analise_completa_uma_vez(self):
        fid = self.db.consultar(
            "insert into fenomenos (usuario_id, titulo, categoria, estado, confirmado_em, foco_ate, analise) "
            "values ($1, 'Teste foco', 'economia', 'fenomeno', now() - interval '3 days', now() - interval '1 hour', "
            "$2::jsonb) returning id",
            [self.uid, json.dumps({"itens": [{"tipo": "causa", "ordem": 1, "texto": "x", "alvo": "", "provas": [],
                                              "direcao": "incerta", "status": "hipotese"}]})])[0]["id"]
        enviados = []
        u = {"id": self.uid, "email": "fenomenos@teste.local", "alertas_por_dia": 3}
        with mock.patch.object(semanal, "enviar", lambda para, assunto, *a: enviados.append(assunto)):
            _, fim = fenomenos.foco.rodar(self.db, self.uid, [], datetime.now(timezone.utc), _buscar_falso)
            self.assertIn(int(fid), fim)
            fenomenos._avisar_completos(self.db, u, fim, datetime.now(timezone.utc))
            _, fim2 = fenomenos.foco.rodar(self.db, self.uid, [], datetime.now(timezone.utc), _buscar_falso)
        self.assertEqual(enviados, ["[análise] Teste foco"])
        self.assertNotIn(int(fid), fim2)
        tipo = self.db.consultar("select e.tipo from envios e join envio_fenomenos ef on ef.envio_id = e.id "
                                 "where ef.fenomeno_id = $1", [fid])
        self.assertEqual([t["tipo"] for t in tipo], ["analise"])
        self.db.consultar("delete from fenomenos where id = $1", [fid])

    def test_falha_no_envio_nao_marca_como_enviado(self):
        self.db.consultar("delete from envios where usuario_id = $1", [self.uid])
        with mock.patch.object(semanal, "enviar", side_effect=SystemExit("Resend recusou")), \
                mock.patch.object(semanal.resumir, "perguntar", return_value=(None, "sem IA")):
            with self.assertRaises(SystemExit):
                semanal.rodar(self.db, emails=["fenomenos@teste.local"])
        envios = self.db.consultar("select count(*)::int as n from envios where usuario_id = $1", [self.uid])
        self.assertEqual(envios[0]["n"], 0)

    def test_mudancas_ia_so_sao_marcadas_apos_envio_real(self):
        email_teste = "weekly-vigia@teste.local"
        self.db.consultar("delete from usuarios where email = $1", [email_teste])
        uid_teste = self.db.consultar("insert into usuarios (email) values ($1) returning id", [email_teste])[0]["id"]
        self.db.consultar("delete from provedores_ia where id in ('weekly-vigia', 'weekly-candidato')")
        self.db.consultar("insert into provedores_ia (id, nome, estado, gratis) values "
                          "('weekly-vigia', 'Weekly Vigia', 'aprovado', 'sim'), "
                          "('weekly-candidato', 'Weekly Candidato', 'candidato', 'nao_confirmado')")
        mid = self.db.consultar("insert into mudancas_ia (provedor_id, tipo, detalhe) "
                                "values ('weekly-vigia', 'modelo_entrou', 'modelo-novo') returning id")[0]["id"]
        enviados = []
        try:
            with mock.patch.object(semanal, "enviar", lambda para, assunto, texto, corpo:
                                   enviados.append((texto, corpo))), \
                    mock.patch.object(semanal.resumir, "perguntar", return_value=(None, "sem IA")):
                semanal.rodar(self.db, emails=[email_teste], teste=True, forcar=True)
                pendente = self.db.consultar("select avisado_em from mudancas_ia where id = $1", [mid])[0]
                self.assertIsNone(pendente["avisado_em"])
                semanal.rodar(self.db, emails=[email_teste], forcar=True)

            self.assertEqual(len(enviados), 2)
            self.assertIn("IA: o que mudou", enviados[0][0])
            self.assertIn("1 provedores esperando seu OK", enviados[0][0])
            marcado = self.db.consultar("select avisado_em from mudancas_ia where id = $1", [mid])[0]
            self.assertIsNotNone(marcado["avisado_em"])
        finally:
            self.db.consultar("delete from usuarios where id = $1", [uid_teste])
            self.db.consultar("delete from provedores_ia where id in ('weekly-vigia', 'weekly-candidato')")


if __name__ == "__main__":
    unittest.main()
