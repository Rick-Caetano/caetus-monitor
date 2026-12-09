"""Testes da leitura do mercado (mercado.py, docs/PLANO-F5-ANALISTA.md §1).

Unitários (sem rede) sempre rodam. A integração roda contra a branch `testes` do Neon quando
`DATABASE_URL_TESTE` existe.

    python -m unittest free-tier-watch/test_mercado.py   (a partir da raiz)
"""
import json
import math
import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mercado  # noqa: E402
import sinais  # noqa: E402
import watch  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")

# Bitcoin de 02 a 05/12/2026 (fechamentos reais) depois de 30 dias de oscilação de ~1,5% ao dia.
QUEDA = [58868.0, 52761.0, 45358.0, 43018.0]


def calmos(n=31, base=60000.0, passo=0.015):
    """Série que alterna +passo e −passo: volatilidade conhecida, sem tendência."""
    s, p = [], base
    for i in range(n):
        p *= (1 + passo) if i % 2 == 0 else (1 - passo)
        s.append(round(p, 2))
    return s


def yahoo(fechamentos, inicio=date(2026, 10, 20), preco_agora=None, moeda="USD"):
    ts = [int(datetime(inicio.year, inicio.month, inicio.day, 21, tzinfo=timezone.utc).timestamp()) + 86400 * i
          for i in range(len(fechamentos))]
    return json.dumps({"chart": {"result": [{
        "meta": {"regularMarketPrice": preco_agora or fechamentos[-1], "currency": moeda},
        "timestamp": ts, "indicators": {"quote": [{"close": fechamentos}]}}]}})


class Serie(unittest.TestCase):
    def test_le_fechamentos_e_ignora_buracos(self):
        corpo = yahoo([10.0, None, 12.0, 11.0])
        serie = mercado.ler_serie(corpo)
        self.assertEqual([c for _, c in serie], [10.0, 12.0, 11.0])
        self.assertEqual(serie[0][0], date(2026, 10, 20))

    def test_preco_da_hora_substitui_o_ultimo_fechamento_do_mesmo_dia(self):
        serie = mercado.ler_serie(yahoo([10.0, 11.0], preco_agora=11.5))
        self.assertEqual(serie[-1][1], 11.5)

    def test_corpo_sem_resultado_vira_lista_vazia(self):
        self.assertEqual(mercado.ler_serie(json.dumps({"chart": {"result": None}})), [])


class Medida(unittest.TestCase):
    def test_queda_do_bitcoin_e_anormal_com_z_muito_negativo(self):
        serie = [(date(2026, 11, 1) + timedelta(days=i), c) for i, c in enumerate(calmos() + QUEDA)]
        m = mercado.medir(serie)
        self.assertAlmostEqual(m["var3"], (43018 / 58868 - 1) * 100, places=1)
        self.assertLess(m["z3"], -5)
        self.assertTrue(mercado.anormal(m))
        self.assertEqual(m["dia"], serie[-1][0])

    def test_z_usa_a_volatilidade_dos_30_pregoes_anteriores(self):
        serie = [(date(2026, 11, 1) + timedelta(days=i), c) for i, c in enumerate(calmos(31, passo=0.01))]
        ultimo = serie[-1][1]
        serie += [(serie[-1][0] + timedelta(days=k), ultimo * (1 + 0.02 * k)) for k in (1, 2, 3)]
        m = mercado.medir(serie)
        retornos = [math.log(serie[i][1] / serie[i - 1][1]) for i in range(len(serie) - 33, len(serie) - 3)]
        media = sum(retornos) / len(retornos)
        desvio = math.sqrt(sum((r - media) ** 2 for r in retornos) / (len(retornos) - 1))
        esperado = math.log(serie[-1][1] / serie[-4][1]) / (desvio * math.sqrt(3))
        self.assertAlmostEqual(m["z3"], esperado, places=2)

    def test_movimento_pequeno_em_ativo_parado_nao_e_anormal(self):
        # Ativo quase parado: z alto com variação de 0,5% não deve gritar.
        serie = [(date(2026, 11, 1) + timedelta(days=i), 100 + (0.01 if i % 2 else 0)) for i in range(31)]
        serie += [(serie[-1][0] + timedelta(days=k), 100.5) for k in (1, 2, 3)]
        m = mercado.medir(serie)
        self.assertGreater(abs(m["z3"]), mercado.Z_ANORMAL)
        self.assertFalse(mercado.anormal(m))

    def test_serie_curta_nao_tem_z(self):
        serie = [(date(2026, 11, 1) + timedelta(days=i), 10.0 + i) for i in range(5)]
        m = mercado.medir(serie)
        self.assertIsNone(m["z3"])
        self.assertFalse(mercado.anormal(m))


class Sinal(unittest.TestCase):
    def test_movimento_vira_sinal_de_mercado_com_pontos_pela_forca(self):
        m = {"dia": date(2026, 12, 5), "preco": 43018.0, "var1": -5.2, "var3": -26.9, "z3": -6.3}
        s = mercado.sinal(mercado.Ativo("BTC-USD", "Bitcoin", "global"), m)
        self.assertEqual(s["fonte"], "mercado")
        self.assertEqual(s["termo"], "bitcoin")
        self.assertIn("−26,9% em 3 pregões", s["rotulo"])
        self.assertIn("Bitcoin", s["manchete"])
        self.assertEqual(sinais.pontos({**s, "pontos": 0}), 4)

    def test_escada_de_pontos(self):
        self.assertEqual(sinais.pontos({"fonte": "mercado", "valor": 2.6, "mercado": "global"}), 2)
        self.assertEqual(sinais.pontos({"fonte": "mercado", "valor": 3.6, "mercado": "global"}), 3)
        self.assertEqual(sinais.pontos({"fonte": "mercado", "valor": 1.9, "mercado": "global"}), 0)

    def test_lista_tem_os_termometros_e_os_setores_dos_cards(self):
        tickers = {a.ticker for a in mercado.LISTA}
        for t in ("^BVSP", "^GSPC", "BTC-USD", "BRL=X", "GC=F", "ITUB4.SA", "TROW"):
            self.assertIn(t, tickers)

    def test_lista_do_dia_inclui_tickers_dos_fenomenos_e_so_cripto_no_fim_de_semana(self):
        sabado = datetime(2026, 12, 5, 12, 30, tzinfo=timezone(timedelta(hours=-3)))
        lista = mercado.lista_do_dia(sabado, {"VALE3.SA"})
        self.assertTrue(lista)
        self.assertTrue(all(a.cripto for a in lista))
        segunda = sabado + timedelta(days=2)
        tickers = {a.ticker for a in mercado.lista_do_dia(segunda, {"VALE3.SA"})}
        self.assertIn("VALE3.SA", tickers)
        self.assertIn("^BVSP", tickers)


def buscar_falso(url, headers=None):
    if "BTC-USD" in url:
        return 200, yahoo(calmos() + QUEDA, inicio=date(2026, 11, 1))
    if "finance.yahoo.com" in url:
        return 200, yahoo(calmos(34), inicio=date(2026, 11, 1))
    return 503, "fora do ar"


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import banco
        from neon import Neon
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)
        cls.db.consultar("delete from mercado")
        cls.db.consultar("delete from rodadas")

    def test_rodada_grava_leituras_marca_anormal_e_devolve_sinais(self):
        agora = datetime(2026, 12, 7, 12, 30, tzinfo=timezone(timedelta(hours=-3)))  # segunda
        relato = mercado.rodar(self.db, agora, buscar_falso)
        self.assertTrue(any("anormal" in r for r in relato), relato)
        linhas = self.db.consultar("select ticker, anormal, z3 from mercado where ticker = 'BTC-USD'")
        self.assertEqual(len(linhas), 1)
        self.assertTrue(linhas[0]["anormal"])
        sin = mercado.sinais_recentes(self.db)
        self.assertEqual([s["termo"] for s in sin], ["bitcoin"])
        self.assertEqual(sin[0]["pontos"], 4)
        # Segunda leitura no mesmo pregão atualiza a mesma linha, não duplica.
        mercado.rodar(self.db, agora + timedelta(hours=4), buscar_falso)
        self.assertEqual(len(self.db.consultar("select 1 from mercado where ticker = 'BTC-USD'")), 1)
        self.assertTrue(self.db.consultar("select 1 from rodadas where tipo = 'mercado'"))
        # O foco recebe os movimentos recentes como texto; o e-mail semanal, como lista.
        texto = mercado.texto_recente(self.db)
        self.assertIn("Bitcoin (BTC-USD): −", texto)
        semana = mercado.semana(self.db, datetime.now(timezone.utc) - timedelta(days=7), usuario_id=None)
        self.assertEqual([m["ticker"] for m in semana], ["BTC-USD"])
        self.assertIsNone(semana[0]["explicado"])


class Ligacao(unittest.TestCase):
    """F5 §2: movimento de um ativo que um fenômeno aberto cita vira evidência dele, sem IA."""

    def test_liga_ao_fenomeno_que_cita_o_ativo_na_mesma_direcao_ou_incerta(self):
        s = {"termo": "procter", "ticker": "PG", "direcao": "baixa", "pontos": 3}
        abertos = [{"id": 7, "efeitos": [{"ativo": "P&G", "ticker": "PG", "direcao": "baixa"}], "itens": None},
                   {"id": 8, "efeitos": [{"ativo": "P&G", "ticker": "PG", "direcao": "alta"}], "itens": None},
                   {"id": 9, "efeitos": "[]", "itens": [{"ticker": "PG", "direcao": "incerta"}]},
                   {"id": 10, "efeitos": [{"ativo": "Vale", "ticker": "VALE3.SA", "direcao": "baixa"}], "itens": None}]
        self.assertEqual([fid for fid, _ in mercado.ligar_aos_abertos([s], abertos)], [7, 9])

    def test_direcoes_que_se_contradizem_viram_incerta(self):
        f = {"efeitos": [{"ticker": "PG", "direcao": "alta"}],
             "itens": [{"ticker": "PG", "direcao": "baixa"}, {"ticker": None, "direcao": "alta"}]}
        self.assertEqual(mercado.tickers_de(f), {"PG": "incerta"})


class Confirmacao(unittest.TestCase):
    """F5 §2: a reação do mercado conta como prova de que a verificação virou fenômeno."""
    HOJE = date(2026, 12, 5)

    def test_movimento_forte_confirma_sozinho(self):
        self.assertTrue(sinais.confirmado_pelo_mercado({date(2026, 12, 4): [{"fonte": "mercado", "pontos": 3}]}, self.HOJE))

    def test_movimento_moderado_precisa_de_atencao_de_outra_fonte(self):
        so_mercado = {date(2026, 12, 5): [{"fonte": "mercado", "pontos": 2}]}
        self.assertFalse(sinais.confirmado_pelo_mercado(so_mercado, self.HOJE))
        com_noticia = {**so_mercado, date(2026, 12, 2): [{"fonte": "hn", "pontos": 3}]}
        self.assertTrue(sinais.confirmado_pelo_mercado(com_noticia, self.HOJE))

    def test_movimento_antigo_nao_confirma(self):
        self.assertFalse(sinais.confirmado_pelo_mercado({date(2026, 11, 30): [{"fonte": "mercado", "pontos": 4}]}, self.HOJE))


class Cegueira(unittest.TestCase):
    """F5 §4: o e-mail avisa quando o monitor ficou mais de 12 horas sem rodar."""
    UTC = timezone.utc

    def test_buraco_maior_que_12_horas_aparece(self):
        antes = [datetime(2026, 11, 20, 12, tzinfo=self.UTC) + timedelta(hours=2 * i) for i in range(6)]
        depois = [datetime(2026, 11, 30, 10, tzinfo=self.UTC) + timedelta(hours=2 * i) for i in range(30)]
        buracos = mercado.lacunas(antes + depois, desde=datetime(2026, 11, 23, tzinfo=self.UTC),
                                  ate=datetime(2026, 12, 2, 21, tzinfo=self.UTC))
        self.assertEqual(buracos, [(antes[-1], depois[0])])

    def test_parado_ate_agora_vai_ate_o_fim(self):
        ultima = datetime(2026, 12, 1, 10, tzinfo=self.UTC)
        fim = datetime(2026, 12, 2, 10, tzinfo=self.UTC)
        self.assertEqual(mercado.lacunas([ultima], desde=datetime(2026, 11, 28, tzinfo=self.UTC), ate=fim),
                         [(ultima, fim)])

    def test_sem_registro_nenhum_nao_acusa(self):
        self.assertEqual(mercado.lacunas([], desde=datetime(2026, 11, 28, tzinfo=self.UTC),
                                         ate=datetime(2026, 12, 2, tzinfo=self.UTC)), [])

    def test_buraco_antes_da_semana_fica_de_fora_e_o_que_entra_nela_aparece(self):
        m = [datetime(2026, 11, 1, tzinfo=self.UTC), datetime(2026, 11, 2, 6, tzinfo=self.UTC),
             datetime(2026, 11, 2, 14, tzinfo=self.UTC), datetime(2026, 11, 2, 22, tzinfo=self.UTC),
             datetime(2026, 11, 3, 2, tzinfo=self.UTC)]
        self.assertEqual(mercado.lacunas(m, desde=datetime(2026, 11, 2, 12, tzinfo=self.UTC),
                                         ate=datetime(2026, 11, 3, 4, tzinfo=self.UTC)), [])
        # parado de 01/11 até 03/11: o buraco começou antes, mas cobre o começo da semana
        atravessa = [m[0], datetime(2026, 11, 3, tzinfo=self.UTC)]
        self.assertEqual(mercado.lacunas(atravessa, desde=datetime(2026, 11, 2, 12, tzinfo=self.UTC),
                                         ate=datetime(2026, 11, 3, 4, tzinfo=self.UTC)), [tuple(atravessa)])


if __name__ == "__main__":
    unittest.main()
