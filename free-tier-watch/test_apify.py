"""Testes das fontes sociais pelo Apify (apify.py e os leitores em sinais.py). Sem rede.

    python -m unittest free-tier-watch/test_apify.py   (a partir da raiz)
"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apify  # noqa: E402
import sinais  # noqa: E402

BRT = timezone(timedelta(hours=-3))


class BancoFalso:
    """Só a tabela `execucoes`, do jeito que apify.py a usa."""

    def __init__(self, linha=None):
        self.linha = linha

    def consultar(self, sql, params=()):
        if sql.startswith("select"):
            return [self.linha] if self.linha else []
        self.linha = {"ultima_em": datetime.now(timezone.utc).isoformat(), "relato": params[0],
                      "dados": __import__("json").loads(params[1])}
        return []


def pedir_falso(gasto=1.2, falha=None):
    chamadas = []

    def pedir(url, token, corpo=None, timeout=60):
        chamadas.append(url)
        if url.endswith("/users/me/limits"):
            return {"data": {"current": {"monthlyUsageUsd": gasto}}}
        if falha and falha in url:
            raise TimeoutError()
        if "tiktok" in url:
            return [{"hashtagName": "barragem", "rank": 1, "publishCnt": 52000},
                    {"hashtag_name": "fyp"}, {"name": ""}]
        return [{"topic": "Dam collapse", "rank": 1, "trending_reel_count": 1800}, {"keyword": "Halloween"}]
    pedir.chamadas = chamadas
    return pedir


class Leitores(unittest.TestCase):
    def test_tiktok_aceita_nomes_de_campo_diferentes_e_usa_a_ordem(self):
        s = sinais.ler_tiktok([{"hashtagName": "#Barragem", "rank": 2, "publishCnt": 52000}, {"hashtag_name": "fyp"}], "BR")
        self.assertEqual([(x["nome"], x["valor"], x["mercado"]) for x in s], [("#Barragem", 2, "BR"), ("#fyp", 2, "BR")])
        self.assertEqual(s[0]["rotulo"], "TikTok BR: 2º em alta, 52 mil vídeos")
        self.assertTrue(s[0]["link"].startswith("https://www.tiktok.com/tag/Barragem"))

    def test_instagram_e_pontos_pela_posicao(self):
        s = sinais.ler_instagram([{"topic": "Dam collapse", "rank": 1, "trending_reel_count": 1800,
                                   "url": "https://www.instagram.com/explore/search/keyword/?q=dam"}]
                                 + [{"topic": f"t{i}"} for i in range(11)])
        self.assertEqual(s[0]["rotulo"], "Instagram: 1º em alta, 1.800 reels")
        self.assertEqual([sinais.pontos(x) for x in s[:4]], [2, 2, 2, 1])
        self.assertEqual(sinais.pontos(s[-1]), 0)  # 12º: fora do top 10


class Leitura(unittest.TestCase):
    MEIO_DIA = datetime(2026, 10, 23, 12, 30, tzinfo=BRT)

    def test_le_uma_vez_por_dia_depois_do_meio_dia(self):
        self.assertFalse(apify.hora_de_ler(None, self.MEIO_DIA.replace(hour=9)))
        self.assertTrue(apify.hora_de_ler(None, self.MEIO_DIA))
        self.assertFalse(apify.hora_de_ler(self.MEIO_DIA - timedelta(minutes=10), self.MEIO_DIA + timedelta(hours=4)))
        self.assertTrue(apify.hora_de_ler(self.MEIO_DIA - timedelta(days=1), self.MEIO_DIA))

    def test_le_guarda_e_reaproveita_nas_rodadas_seguintes(self):
        db, pedir = BancoFalso(), pedir_falso()
        s, relato = apify.sinais_do_dia(db, "tok", self.MEIO_DIA, pedir)
        self.assertEqual({x["fonte"] for x in s}, {"instagram"})  # TikTok em espera: nenhum leitor funciona
        self.assertEqual(len(s), 2)
        self.assertIn("gasto do mês US$ 1.20", relato[-1])
        self.assertIn("maxItems=15", pedir.chamadas[1])
        de_novo, _ = apify.sinais_do_dia(db, "tok", self.MEIO_DIA + timedelta(hours=2), pedir)
        self.assertEqual(len(de_novo), 2)
        self.assertEqual(len(pedir.chamadas), 2)  # a segunda rodada não chamou o Apify

    def test_teto_de_gasto_pula_a_leitura(self):
        db, pedir = BancoFalso(), pedir_falso(gasto=4.3)
        s, relato = apify.sinais_do_dia(db, "tok", self.MEIO_DIA, pedir)
        self.assertEqual(s, [])
        self.assertIn("acima do teto", relato[0])
        self.assertEqual(len(pedir.chamadas), 1)

    def test_ator_com_falha_vira_aviso_no_relato(self):
        s, relato = apify.sinais_do_dia(BancoFalso(), "tok", self.MEIO_DIA, pedir_falso(falha="instagram"))
        self.assertEqual(s, [])
        self.assertIn("fonte com falha: Instagram", relato[0])

    def test_sem_token(self):
        s, relato = apify.sinais_do_dia(BancoFalso(), None, self.MEIO_DIA, pedir_falso())
        self.assertEqual(s, [])
        self.assertIn("sem token", relato[0])


if __name__ == "__main__":
    unittest.main()
