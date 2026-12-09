"""Testes da coleta de notícias (noticias.py, coletar.py). A semanal está em test_fenomenos.py.

Unitários (sem rede) sempre rodam. Os de integração rodam contra a branch `testes` do Neon
quando `DATABASE_URL_TESTE` existe; sem ela, são pulados.

    python -m unittest free-tier-watch/test_noticias.py   (a partir da raiz)
"""
import json
import os
import sys
import unittest

from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import noticias  # noqa: E402
import watch  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")

RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>x</title>
<item><title>Petróleo Brent sobe 4% e supera US$ 113 - Valor Econômico</title>
<link>https://news.google.com/rss/articles/AAA?oc=5</link>
<pubDate>Wed, 22 Oct 2026 01:45:00 GMT</pubDate>
<source url="https://valor.globo.com">Valor Econômico</source></item>
<item><title>Sem veículo no fim</title><link>https://news.google.com/rss/articles/BBB</link>
<pubDate>Wed, 22 Oct 2026 02:00:00 GMT</pubDate></item>
<item><title>Item sem link - Fulano</title><pubDate>Wed, 22 Oct 2026 02:00:00 GMT</pubDate></item>
</channel></rss>"""

GDELT = json.dumps({"articles": [
    {"url": "https://www.reuters.com/a", "title": "Oil jumps as Hormuz tensions rise", "seendate": "20261022T014500Z",
     "domain": "reuters.com", "language": "English", "sourcecountry": "United Kingdom"},
    {"url": "https://exame.com/b", "title": "Petróleo dispara", "seendate": "20261022T020000Z",
     "domain": "exame.com", "language": "Portuguese", "sourcecountry": "Brazil"},
]})


def artigo(titulo, pais=None, link=None, veiculo=None):
    return {"titulo": titulo, "link": link or f"https://x/{abs(hash(titulo))}", "veiculo": veiculo or f"v{abs(hash(titulo))}",
            "pais": pais, "publicado_em": None, "hash": noticias.hash_artigo(titulo)}


class Leitura(unittest.TestCase):
    def test_google_news_separa_veiculo_e_ignora_item_sem_link(self):
        itens = noticias.ler_google_news(RSS)
        self.assertEqual(len(itens), 2)
        self.assertEqual(itens[0]["titulo"], "Petróleo Brent sobe 4% e supera US$ 113")
        self.assertEqual(itens[0]["veiculo"], "Valor Econômico")
        self.assertEqual(itens[0]["link"], "https://news.google.com/rss/articles/AAA?oc=5")
        self.assertEqual(itens[0]["publicado_em"], "2026-10-22T01:45:00+00:00")
        self.assertIsNone(itens[0]["pais"])
        self.assertEqual(itens[1]["titulo"], "Sem veículo no fim")

    def test_gdelt_traz_pais_e_data(self):
        itens = noticias.ler_gdelt(GDELT)
        self.assertEqual([i["pais"] for i in itens], ["United Kingdom", "Brazil"])
        self.assertEqual(itens[0]["veiculo"], "reuters.com")
        self.assertEqual(itens[0]["publicado_em"], "2026-10-22T01:45:00+00:00")

    def test_gdelt_com_aviso_de_limite_vira_erro_de_fonte(self):
        with self.assertRaises(noticias.ErroFonte):
            noticias.ler_gdelt("Please limit requests to one every 5 seconds")

    def test_limpa_titulo_do_gdelt(self):
        self.assertEqual(noticias.limpar_titulo("Sensex Falls 460 Points , Nifty Closes Below 22 , 700 ; IT Drags"),
                         "Sensex Falls 460 Points, Nifty Closes Below 22, 700; IT Drags")
        self.assertEqual(noticias.limpar_titulo("Brent crude hits highest since May on supply fears | Hindustan Times"),
                         "Brent crude hits highest since May on supply fears")
        self.assertEqual(noticias.limpar_titulo("Notícias sobre ETFs | ETFs de Bitcoin captam US$ 1 bilhão em três dias"),
                         "ETFs de Bitcoin captam US$ 1 bilhão em três dias")
        self.assertEqual(noticias.limpar_titulo("Strategy ( NASDAQ : STRC ) sobe $0 . 04"), "Strategy (NASDAQ: STRC) sobe $0.04")

    def test_hash_ignora_caixa_acento_e_pontuacao(self):
        self.assertEqual(noticias.hash_artigo("Petróleo SOBE 4%!"), noticias.hash_artigo("petroleo sobe 4"))
        self.assertNotEqual(noticias.hash_artigo("petróleo sobe"), noticias.hash_artigo("petróleo cai"))


class Consultas(unittest.TestCase):
    def test_google_news_une_palavras_com_or_e_janela_de_um_dia(self):
        url = noticias.url_google_news(["petróleo", "estreito de Ormuz"], "pt-BR")
        self.assertIn("hl=pt-BR", url)
        self.assertIn("ceid=BR%3Apt-419", url)
        self.assertIn("q=petr%C3%B3leo+OR+%22estreito+de+Ormuz%22+when%3A1d", url)

    def test_gdelt_usa_consulta_da_config_ou_as_palavras(self):
        self.assertIn("query=%28oil+OR+brent%29", noticias.url_gdelt({"gdelt": "(oil OR brent)"}, ["x"]))
        self.assertIn("query=%28bitcoin+OR+%22crypto+market%22%29",
                      noticias.url_gdelt({}, ["bitcoin", "crypto market"]))
        self.assertIn("query=bitcoin&", noticias.url_gdelt({}, ["bitcoin"]))


class Agrupar(unittest.TestCase):
    def test_junta_manchetes_do_mesmo_assunto_e_ignora_palavras_do_radar(self):
        artigos = [
            artigo("Brent sobe e supera US$ 113 com tensão em Ormuz"),
            artigo("Tensão em Ormuz faz Brent superar US$ 113"),
            artigo("Brent supera US$ 113 após tensão no estreito de Ormuz"),
            artigo("Petrobras anuncia novo diretor financeiro"),
            artigo("Petrobras troca diretor financeiro"),
            artigo("Opep mantém produção"),
        ]
        grupos = noticias.agrupar(artigos, ignorar=["petróleo", "Brent"], minimo=2)
        self.assertEqual([len(g["artigos"]) for g in grupos], [3, 2])
        self.assertIn("Ormuz", grupos[0]["representante"]["titulo"])

    def test_grupo_pequeno_demais_nao_vira_assunto(self):
        artigos = [artigo("Opep mantém produção"), artigo("Bitcoin cai 3%")]
        self.assertEqual(noticias.agrupar(artigos, minimo=3), [])

    def test_mesmo_veiculo_repetido_nao_vira_assunto(self):
        artigos = [artigo(f"Strategy anuncia dividendo das preferenciais STRC {n}", veiculo="blog.com") for n in range(9)]
        artigos += [artigo("Strategy anuncia dividendo das preferenciais", veiculo="outro.com")]
        self.assertEqual(noticias.agrupar(artigos, minimo=3), [])

    def test_ordem_pelo_numero_de_veiculos(self):
        repetido = [artigo(f"Relatório mercado semicondutores {n}", veiculo=f"rep{n % 3}") for n in range(9)]
        variado = [artigo(f"Micron derruba ações memória {n}") for n in range(4)]
        grupos = noticias.agrupar(repetido + variado, minimo=3)
        self.assertIn("Micron", grupos[0]["representante"]["titulo"])

    def test_pagina_de_cotacao_nao_e_noticia(self):
        self.assertTrue(noticias.e_lixo("DRAM Sep 2027 55.000 call (DRAM270917C00055000) stock price, news, quote and history"))
        self.assertTrue(noticias.e_lixo("DRAM Nov 2026 70.000 call (DRAM261113C00070000) interactive stock chart"))
        self.assertFalse(noticias.e_lixo("Ações de memória caem mais de 4% com Micron"))

    def test_no_maximo_tres_assuntos(self):
        artigos = [artigo(f"{t} assunto{n} palavra{n} termo{n}") for n in range(5) for t in ("A", "B", "C")]
        self.assertEqual(len(noticias.agrupar(artigos, minimo=3, maximo=3)), 3)


class Magnitude(unittest.TestCase):
    def test_pico_conta_como_normal_enquanto_aquece(self):
        self.assertEqual(noticias.pico(300, 30, dias_historico=3), 1.0)
        self.assertEqual(noticias.pico(300, 0, dias_historico=20), 1.0)
        self.assertEqual(noticias.pico(300, 30, dias_historico=20), 10.0)

    def test_alcance_por_numero_de_paises(self):
        self.assertEqual(noticias.alcance(None), (None, 0))
        self.assertEqual(noticias.alcance(1), ("nacional", 0.5))
        self.assertEqual(noticias.alcance(3), ("regional", 1.5))
        self.assertEqual(noticias.alcance(10), ("global", 3))
        self.assertEqual(noticias.alcance(45), ("global", 5))

    def test_magnitude_soma_pico_e_alcance(self):
        self.assertEqual(noticias.magnitude(1, 45), 5.0)      # dia normal de um tema global
        self.assertEqual(noticias.magnitude(20, 45), 10.0)    # 20x o normal no mundo todo
        self.assertEqual(noticias.magnitude(20, 1), 5.5)      # explode, mas só num país
        self.assertEqual(noticias.magnitude(0.5, None), 0.0)  # abaixo do normal, sem GDELT
        self.assertGreaterEqual(noticias.magnitude(4, 30), 7)  # 4x num tema global já alerta


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    """Coleta contra a branch `testes`, com as fontes externas simuladas."""

    @classmethod
    def setUpClass(cls):
        import banco
        import coletar
        from neon import Neon
        cls.coletar = coletar
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)
        cls.db.consultar("delete from usuarios where email = 'noticias@teste.local'")
        cls.uid = cls.db.consultar("insert into usuarios (email) values ('noticias@teste.local') returning id")[0]["id"]
        cls.rid = cls.db.consultar(
            "insert into radares (usuario_id, tipo, nome, palavras_chave, o_que_me_afeta) "
            "values ($1, 'interesse', 'Petróleo', '{petróleo,brent}', 'Tenho PETR4') returning id", [cls.uid])[0]["id"]

    @classmethod
    def tearDownClass(cls):
        cls.db.consultar("delete from usuarios where id = $1", [cls.uid])

    def _buscar_falso(self, url, headers=None, timeout=30):
        if "gdeltproject" in url:
            return 200, json.dumps({"articles": [
                {"url": f"https://g/{n}", "title": f"Brent supera US$ 113 com tensão em Ormuz, diz analista {n}",
                 "seendate": "20261022T014500Z", "domain": "g.com", "sourcecountry": pais}
                for n, pais in enumerate(["Brazil", "India", "United States", "Japan"])]})
        itens = "".join(
            f"<item><title>Brent supera US$ 113 com tensão em Ormuz {n} - Veículo{n}</title>"
            f"<link>https://news/{url[-5:]}{n}</link><pubDate>Wed, 22 Oct 2026 01:45:00 GMT</pubDate></item>"
            for n in range(3))
        return 200, f"<rss><channel>{itens}</channel></rss>"

    def test_coleta_grava_artigos_assunto_medida_e_fontes_e_nao_duplica(self):
        with mock.patch.object(self.coletar, "buscar", self._buscar_falso), \
                mock.patch.object(self.coletar.time, "sleep"):
            r1 = self.coletar.coletar(self.db, radar_ids=[self.rid])
            r2 = self.coletar.coletar(self.db, radar_ids=[self.rid])
        self.assertEqual(r1["artigos_novos"], 7)  # pt e en trazem as mesmas 3 manchetes (o hash corta) + 4 do GDELT
        self.assertEqual(r2["artigos_novos"], 0)
        itens = self.db.consultar(
            "select i.titulo, i.link, m.paises, m.alcance, m.magnitude from itens i join medidas m on m.item_id = i.id "
            "where i.radar_id = $1 and i.tipo = 'noticia'", [self.rid])
        self.assertEqual(len(itens), 1)  # a segunda rodada atualiza o mesmo assunto
        self.assertEqual(itens[0]["paises"], 4)
        self.assertEqual(itens[0]["alcance"], "regional")
        fontes = self.db.consultar("select tipo, falhas_seguidas from fontes where radar_id = $1 order by tipo", [self.rid])
        self.assertEqual([f["tipo"] for f in fontes], ["gdelt", "rss", "rss"])
        self.assertTrue(all(f["falhas_seguidas"] == 0 for f in fontes))

    def test_fonte_que_falha_soma_falhas(self):
        def falha(url, headers=None, timeout=30):
            if "gdeltproject" in url:
                return 429, "Please limit requests to one every 5 seconds"
            return self._buscar_falso(url)
        with mock.patch.object(self.coletar, "buscar", falha), mock.patch.object(self.coletar.time, "sleep"):
            self.coletar.coletar(self.db, radar_ids=[self.rid])
        gdelt = self.db.consultar("select falhas_seguidas, ultimo_erro from fontes where radar_id = $1 and tipo = 'gdelt'",
                                  [self.rid])[0]
        self.assertGreaterEqual(gdelt["falhas_seguidas"], 1)
        self.assertIn("429", gdelt["ultimo_erro"])


if __name__ == "__main__":
    unittest.main()
