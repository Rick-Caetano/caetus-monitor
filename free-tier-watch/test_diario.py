"""Testes do e-mail diário (diario.py) e do corte das curiosidades (semanal.so_curiosidade). Sem rede.

    python -m unittest free-tier-watch/test_diario.py   (a partir da raiz)
"""
import json
import re
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diario  # noqa: E402
import enviar_email  # noqa: E402
import semanal  # noqa: E402

AGORA = datetime(2026, 12, 16, 18, 30, tzinfo=enviar_email.BRASILIA)


def linha(ticker, nome, var1, var3=0.0, z3=0.0, anormal=False, preco=100.0):
    return {"ticker": ticker, "nome": nome, "var1": var1, "var3": var3, "z3": z3, "anormal": anormal,
            "preco": preco, "dia": "2026-12-16"}


LINHAS = [
    linha("^BVSP", "Ibovespa", -1.8, preco=125000.0),
    linha("BRL=X", "Dólar em reais", 0.6, preco=5.79),
    linha("^GSPC", "S&P 500", 0.2, preco=6100.0),
    linha("BTC-USD", "Bitcoin", -3.0, preco=61000.0),
    linha("^VIX", "VIX (medo na bolsa dos EUA)", 9.0),
    linha("ITUB4.SA", "Itaú (bancos BR)", -2.1),
    linha("SUZB3.SA", "Suzano (celulose BR)", 0.5),
    linha("TROW", "T. Rowe Price (gestoras EUA)", -3.2, var3=-9.0, z3=-2.6, anormal=True),
    linha("PG", "Procter & Gamble (consumo EUA)", 1.0),
    linha("AAPL", "AAPL", 2.4),
]


class Escolha(unittest.TestCase):
    def test_anormal_primeiro_e_corte_por_tamanho(self):
        nomes = [m["ticker"] for m in diario.escolher(LINHAS)]
        self.assertEqual(nomes[0], "TROW")
        self.assertIn("ITUB4.SA", nomes)
        self.assertIn("AAPL", nomes)
        self.assertNotIn("SUZB3.SA", nomes)   # 0,5% é dia normal
        self.assertNotIn("^VIX", nomes)       # medo e juros são termômetro, não ativo
        self.assertNotIn("BTC-USD", nomes)    # cripto só a partir de 4% no dia

    def test_cripto_grande_entra(self):
        nomes = [m["ticker"] for m in diario.escolher([linha("BTC-USD", "Bitcoin", -6.0)])]
        self.assertEqual(nomes, ["BTC-USD"])

    def test_no_maximo_seis(self):
        muitos = [linha(f"X{i}", f"X{i}", 3.0 + i) for i in range(10)]
        self.assertEqual(len(diario.escolher(muitos)), diario.MAXIMO_MOVIMENTOS)


class Consulta(unittest.TestCase):
    def test_conhecido_e_desconhecido(self):
        self.assertEqual(diario.consulta("ITUB4.SA", "Itaú (bancos BR)"), ('"Itaú" ITUB4', "BR"))
        self.assertEqual(diario.consulta("TROW", "T. Rowe Price (gestoras EUA)"), ("T. Rowe Price TROW shares", "US"))
        self.assertEqual(diario.consulta("PETR4.SA", "PETROBRAS PN"), ('"PETROBRAS PN" PETR4', "BR"))
        self.assertEqual(diario.consulta("PETR4.SA", "PETR4"), ("PETR4 ações", "BR"))
        self.assertEqual(diario.consulta("AAPL", "Apple Inc."), ("Apple Inc. AAPL shares", "US"))
        self.assertEqual(diario.consulta("AAPL", "AAPL"), ("AAPL stock", "US"))

    def test_panorama_tem_busca_do_dia(self):
        self.assertEqual(diario.consulta("^BVSP", "Ibovespa"), ("Ibovespa hoje fechamento", "BR"))
        self.assertEqual(diario.consulta("^GSPC", "S&P 500"), ("stock market today S&P 500", "US"))


class Contexto(unittest.TestCase):
    def test_andou_com_o_mercado(self):
        m = linha("ITUB4.SA", "Itaú (bancos BR)", -2.1)
        self.assertEqual(diario.contexto(m, LINHAS), "o mercado inteiro caiu junto (Ibovespa −1,8%)")

    def test_andou_sozinho(self):
        m = linha("TROW", "T. Rowe Price (gestoras EUA)", -3.2)
        self.assertEqual(diario.contexto(m, LINHAS), "andou sozinho: o S&P 500 fez +0,2%")

    def test_sem_referencia(self):
        self.assertIsNone(diario.contexto(linha("BTC-USD", "Bitcoin", -6.0), LINHAS))


class Motivos(unittest.TestCase):
    ids = {1: 3, 2: 0}

    def test_aceita_motivo_com_noticia_valida(self):
        bruto = json.dumps([{"id": 1, "motivo": "Balanço abaixo do esperado.", "noticia": 2}])
        self.assertEqual(diario.ler_motivos(bruto, self.ids), {1: {"motivo": "Balanço abaixo do esperado.", "noticia": 2}})

    def test_recusa_noticia_inexistente_e_motivo_sem_noticia(self):
        bruto = json.dumps([{"id": 1, "motivo": "Inventado.", "noticia": 9},
                            {"id": 2, "motivo": "Sem fonte.", "noticia": None},
                            {"id": 7, "motivo": "Id que não existe.", "noticia": 1}])
        self.assertEqual(diario.ler_motivos(bruto, self.ids), {})

    def test_recusa_copia_da_manchete(self):
        titulos = {1: ["Apple (NASDAQ:AAPL) Stock Falls 1.5% - Here's What Happened", "b", "c"], 2: []}
        bruto = json.dumps([{"id": 1, "motivo": "Apple (NASDAQ:AAPL) Stock Falls 1.5% - Here's What Happened",
                             "noticia": 1}])
        self.assertEqual(diario.ler_motivos(bruto, self.ids, titulos), {})
        bruto = json.dumps([{"id": 1, "motivo": "Investidores venderam após o atraso no lançamento do iPhone.",
                             "noticia": 1}])
        self.assertIn(1, diario.ler_motivos(bruto, self.ids, titulos))

    def test_recusa_recomendacao(self):
        bruto = json.dumps([{"id": 1, "motivo": "Boa hora para comprar o papel.", "noticia": 1}])
        self.assertEqual(diario.ler_motivos(bruto, self.ids), {})

    def test_lixo_vira_vazio(self):
        self.assertEqual(diario.ler_motivos("não sei", self.ids), {})


def fen(fontes, efeitos=None, categoria="tecnologia"):
    return {"id": 1, "titulo": "Algo", "categoria": categoria, "estado": "verificando",
            "efeitos": efeitos or [], "sinais": [{"fonte": f, "rotulo": f, "pontos": 2, "dia": "2026-12-15"}
                                                 for f in fontes]}


class Curiosidade(unittest.TestCase):
    def test_so_hacker_news_sem_preco_e_curiosidade(self):
        self.assertTrue(semanal.so_curiosidade(fen(["hn"]), set()))

    def test_hacker_news_com_ativo_que_andou_fica(self):
        f = fen(["hn"], [{"ativo": "Apple", "ticker": "AAPL", "direcao": "baixa"}])
        self.assertFalse(semanal.so_curiosidade(f, {"AAPL"}))

    def test_outra_fonte_fica(self):
        self.assertFalse(semanal.so_curiosidade(fen(["hn", "trends"]), set()))

    def test_sem_sinal_nao_e_curiosidade(self):
        self.assertFalse(semanal.so_curiosidade(fen([]), set()))


class Montagem(unittest.TestCase):
    def montar(self, **extra):
        movs = diario.escolher(LINHAS)
        for m in movs:
            m["noticias"] = [{"titulo": "T. Rowe Price perde clientes", "link": "https://x.test/1", "fonte": "Reuters"}]
        movs[0]["motivo"] = {"motivo": "Saída de dinheiro dos fundos em novembro.", "noticia": 1}
        args = dict(agora=AGORA, linhas=LINHAS, movimentos=movs, panorama=[],
                    macro_linhas=[{"texto": "Selic 13,75% ao ano · sem mudança desde 17/09 (antes 14,00%)", "novo": False}],
                    fenomenos=[], falhas=[], nota_ia=None)
        args.update(extra)
        return diario.montar(**args)

    def test_assunto_resume_o_dia(self):
        assunto, _, _ = self.montar()
        self.assertTrue(assunto.startswith("[diário] 16/12: Ibovespa −1,8% · dólar R$ 5,79 · T. Rowe Price −3,2%"), assunto)

    def test_novidade_macro_vai_para_o_assunto(self):
        macro_linhas = [{"texto": "Selic 13,50% ao ano · mudou em 16/12 (antes 13,75%)", "novo": True}]
        assunto, _, _ = self.montar(macro_linhas=macro_linhas)
        self.assertIn("Selic 13,50%", assunto)

    def test_corpo_tem_porque_link_e_nada_de_recomendacao(self):
        _, texto, corpo = self.montar()
        self.assertIn("Por quê: Saída de dinheiro dos fundos em novembro.", texto)
        self.assertIn("https://x.test/1", corpo)
        self.assertIn("Macro do Brasil", texto)
        self.assertNotRegex(texto.lower(), r"\b(compre|venda|manter)\b")

    def test_ia_respondeu_sem_ligar_manchete_diz_que_nada_explica(self):
        _, texto, _ = self.montar()
        self.assertIn("Nenhuma notícia das últimas 48 h explica o movimento.", texto)
        self.assertNotIn("Manchete mais recente", texto)

    def test_ia_fora_do_ar_mostra_a_manchete(self):
        _, texto, _ = self.montar(nota_ia="groq respondeu HTTP 429")
        self.assertIn("Manchete mais recente (sem IA hoje para conferir): T. Rowe Price perde clientes", texto)

    def test_panorama_explica_o_dia_da_bolsa(self):
        ibov = dict(LINHAS[0], noticias=[{"titulo": "Ibovespa cai com ata do Copom", "link": "https://x.test/i",
                                           "fonte": "InfoMoney"}],
                    motivo={"motivo": "A ata do Copom e o petróleo pesaram.", "noticia": 1})
        _, texto, corpo = self.montar(panorama=[ibov])
        self.assertIn("Ibovespa: A ata do Copom e o petróleo pesaram.", texto)
        self.assertIn("https://x.test/i", corpo)

    def test_sem_noticia_diz_que_nao_achou(self):
        movs = diario.escolher(LINHAS)
        for m in movs:
            m["noticias"] = []
        _, texto, _ = self.montar(movimentos=movs)
        self.assertIn("Nenhuma notícia das últimas 48 h explica", texto)

    def test_dia_calmo(self):
        _, texto, _ = self.montar(movimentos=[])
        self.assertIn("Nenhum dos seus setores andou fora do normal hoje", texto)


class FakeDb:
    def __init__(self, ja_enviou=False):
        self.ja_enviou = ja_enviou
        self.gravados = []

    def consultar(self, sql, params=()):
        if "from usuarios" in sql:
            return [{"id": 1, "email": "dono@x.test", "destinos": []}]
        if "tipo = 'diario'" in sql and "select 1" in sql:
            return [{"?column?": 1}] if self.ja_enviou else []
        if "from mercado" in sql:
            return LINHAS
        if "insert into envios" in sql:
            self.gravados.append(params)
            return []
        return []

    def lote(self, consultas):
        for sql, params in consultas:
            self.consultar(sql, params)
        return []


class Rodar(unittest.TestCase):
    def rodar(self, db, **kw):
        enviados = []
        relato = diario.rodar(
            db, agora=AGORA, buscar_fn=lambda url, headers=None, timeout=30: (0, "sem rede"),
            enviar_fn=lambda para, assunto, texto, corpo: enviados.append((para, assunto)),
            perguntar_fn=lambda entrada, prompt, aceitar, **k: (None, "sem IA no teste"),
            macro_fn=lambda buscar_fn, hoje: ([], []), **kw)
        return relato, enviados

    def test_envia_e_registra(self):
        db = FakeDb()
        relato, enviados = self.rodar(db)
        self.assertEqual(len(enviados), 1)
        self.assertEqual(enviados[0][0], ["dono@x.test"])
        self.assertEqual(len(db.gravados), 1)
        self.assertIn("IA", " ".join(relato))

    def test_trava_de_um_por_dia(self):
        relato, enviados = self.rodar(FakeDb(ja_enviou=True))
        self.assertEqual(enviados, [])
        self.assertIn("já enviado hoje", relato[0])

    def test_teste_nao_registra(self):
        db = FakeDb(ja_enviou=True)
        _, enviados = self.rodar(db, teste=True)
        self.assertEqual(len(enviados), 1)
        self.assertEqual(db.gravados, [])

    def test_fim_de_semana_nao_envia(self):
        db = FakeDb()
        enviados = []
        relato = diario.rodar(db, agora=datetime(2026, 12, 19, 18, 30, tzinfo=enviar_email.BRASILIA),
                              buscar_fn=lambda *a, **k: (0, ""), enviar_fn=lambda *a: enviados.append(a),
                              perguntar_fn=lambda *a, **k: (None, ""), macro_fn=lambda b, h: ([], []))
        self.assertEqual(enviados, [])
        self.assertIn("fim de semana", relato[0])


if __name__ == "__main__":
    unittest.main()
