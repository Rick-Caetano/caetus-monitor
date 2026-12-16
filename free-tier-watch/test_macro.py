"""Testes do macro do Brasil (macro.py): Banco Central (SGS e Focus) e Tesouro Direto. Sem rede.

    python -m unittest free-tier-watch/test_macro.py   (a partir da raiz)
"""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import macro  # noqa: E402

HOJE = date(2026, 12, 16)


def sgs(pares):
    return json.dumps([{"data": d, "valor": v} for d, v in pares])


SELIC = sgs([("01/09/2026", "14.00"), ("16/09/2026", "14.00"), ("17/09/2026", "13.75"),
             ("16/12/2026", "13.75"), ("27/01/2027", "13.75")])  # a série 432 já traz datas futuras

TESOURO = "\n".join([
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Venda Manha;PU Base Manha",
    "Tesouro Selic;01/03/2031;14/12/2026;0,11;0,12;20417,59;20398,55;20398,55",
    "Tesouro Prefixado;01/01/2029;14/12/2026;13,80;13,92;768,60;766,55;766,55",
    "Tesouro Prefixado;01/01/2032;14/12/2026;14,40;14,52;509,88;506,93;506,93",
    "Tesouro IPCA+;15/05/2035;14/12/2026;7,50;7,62;2624,47;2598,40;2598,40",
    "Tesouro IPCA+;15/08/2050;14/12/2026;7,20;7,32;945,63;920,47;920,47",
    "Tesouro IPCA+ com Juros Semestrais;15/05/2060;14/12/2026;7,00;7,12;1,0;1,0;1,0",
    "Tesouro Prefixado;01/01/2032;11/12/2026;14,36;14,48;509,88;506,93;506,93",
    "Tesouro IPCA+;15/08/2050;11/12/2026;7,14;7,26;945,63;920,47;920,47",
    "Tesouro Prefixado;01/01/2035;31/12/2004;17,14;17,24;849,02;847,13;895,37",  # título antigo, data velha
])

FOCUS = json.dumps({"value": [
    {"Indicador": "IPCA", "Data": "2026-12-11", "DataReferencia": "2026", "Mediana": 5.2},
    {"Indicador": "IPCA", "Data": "2026-12-11", "DataReferencia": "2027", "Mediana": 5.3188},
    {"Indicador": "IPCA", "Data": "2026-12-04", "DataReferencia": "2027", "Mediana": 5.25},
]})


class Sgs(unittest.TestCase):
    def test_ignora_datas_futuras_e_le_decimal(self):
        serie = macro.ler_sgs(SELIC, HOJE)
        self.assertEqual(serie[-1], (date(2026, 12, 16), 13.75))
        self.assertNotIn(date(2027, 1, 27), [d for d, _ in serie])

    def test_corpo_invalido_vira_lista_vazia(self):
        self.assertEqual(macro.ler_sgs("<html>erro</html>", HOJE), [])
        self.assertEqual(macro.ler_sgs(sgs([("xx", "1")]), HOJE), [])

    def test_ultima_mudanca(self):
        m = macro.ultima_mudanca(macro.ler_sgs(SELIC, HOJE))
        self.assertEqual(m, {"valor": 13.75, "desde": date(2026, 9, 17), "antes": 14.0})

    def test_ultima_mudanca_sem_historico_de_troca(self):
        m = macro.ultima_mudanca([(date(2026, 12, 1), 5.0), (date(2026, 12, 2), 5.0)])
        self.assertEqual(m, {"valor": 5.0, "desde": date(2026, 12, 1), "antes": None})


class Tesouro(unittest.TestCase):
    def test_pega_o_mais_longo_da_data_mais_recente_com_variacao(self):
        titulos = {t["tipo"]: t for t in macro.ler_tesouro(TESOURO)}
        self.assertEqual(set(titulos), {"Tesouro Prefixado", "Tesouro IPCA+"})
        pre = titulos["Tesouro Prefixado"]
        self.assertEqual((pre["vencimento"], pre["dia"], pre["taxa"]), (date(2032, 1, 1), date(2026, 12, 14), 14.40))
        self.assertAlmostEqual(pre["variacao"], 0.04)
        self.assertEqual(titulos["Tesouro IPCA+"]["vencimento"], date(2050, 8, 15))
        self.assertAlmostEqual(titulos["Tesouro IPCA+"]["variacao"], 0.06)

    def test_sem_dia_anterior_a_variacao_e_none(self):
        so_hoje = "\n".join(TESOURO.splitlines()[:6])
        self.assertIsNone({t["tipo"]: t for t in macro.ler_tesouro(so_hoje)}["Tesouro Prefixado"]["variacao"])

    def test_csv_quebrado_nao_derruba(self):
        self.assertEqual(macro.ler_tesouro("lixo;sem;cabecalho\n;;"), [])


class Focus(unittest.TestCase):
    def test_mediana_mais_recente_do_ano(self):
        self.assertEqual(macro.ler_focus(FOCUS, 2027), {"ano": 2027, "mediana": 5.3188, "data": date(2026, 12, 11)})

    def test_ano_ausente(self):
        self.assertIsNone(macro.ler_focus(FOCUS, 2030))


class Linhas(unittest.TestCase):
    def dados(self):
        return {
            "selic": macro.ultima_mudanca(macro.ler_sgs(SELIC, HOJE)),
            "ipca12": macro.ultima_mudanca([(date(2026, 10, 1), 4.63), (date(2026, 11, 1), 4.82)]),
            "dolar": [(date(2026, 12, 14), 5.7686), (date(2026, 12, 15), 5.7868)],
            "tesouro": macro.ler_tesouro(TESOURO),
            "focus": macro.ler_focus(FOCUS, 2027),
        }

    def test_textos(self):
        textos = [l["texto"] for l in macro.linhas(self.dados(), HOJE)]
        self.assertIn("Selic 13,75% ao ano · sem mudança desde 17/09 (antes 14,00%)", textos)
        self.assertIn("IPCA em 12 meses 4,82% (nov; o mês anterior foi 4,63%)", textos)
        self.assertIn("Dólar (PTAX do Banco Central) R$ 5,7868 · +0,3% no dia (15/12)", textos)
        self.assertIn("Tesouro Prefixado 2032 paga 14,40% ao ano · +0,04 ponto no dia (14/12)", textos)
        self.assertIn("Tesouro IPCA+ 2050 paga IPCA + 7,20% ao ano · +0,06 ponto no dia (14/12)", textos)
        self.assertIn("Focus: o mercado espera IPCA de 5,32% em 2027 (pesquisa de 11/12)", textos)

    def test_mudanca_recente_da_selic_vira_novidade(self):
        d = self.dados()
        d["selic"] = {"valor": 13.5, "desde": date(2026, 12, 15), "antes": 13.75}
        selic = macro.linhas(d, HOJE)[0]
        self.assertTrue(selic["novo"])
        self.assertEqual(selic["texto"], "Selic 13,50% ao ano · mudou em 15/12 (antes 13,75%)")

    def test_ipca_novo_so_quando_saiu_ha_poucos_dias(self):
        d = self.dados()
        ipca = [l for l in macro.linhas(d, HOJE) if l["texto"].startswith("IPCA")][0]
        self.assertFalse(ipca["novo"])

    def test_falta_de_dado_some_sem_quebrar(self):
        textos = [l["texto"] for l in macro.linhas({"selic": None, "tesouro": [], "focus": None}, HOJE)]
        self.assertEqual(textos, [])


class Ler(unittest.TestCase):
    def test_falha_de_uma_fonte_vira_relato(self):
        def buscar(url, headers=None, timeout=30):
            if "tesourotransparente" in url:
                return 0, "TimeoutError"
            if "olinda" in url:
                return 200, FOCUS
            if "sgs.432" in url:
                return 200, SELIC
            if "sgs.13522" in url:
                return 200, sgs([("01/10/2026", "4.63"), ("01/11/2026", "4.82")])
            return 200, sgs([("14/12/2026", "5.7686"), ("15/12/2026", "5.7868")])
        linhas, falhas = macro.ler(buscar, HOJE)
        self.assertTrue(any(l["texto"].startswith("Selic") for l in linhas))
        self.assertEqual(falhas, ["Tesouro Direto (sem resposta)"])


if __name__ == "__main__":
    unittest.main()
