"""Testes do catálogo de provedores de IA (catalogo.py).

Unitários sempre rodam. Integração na branch `testes` do Neon quando `DATABASE_URL_TESTE` existe.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco  # noqa: E402
import catalogo  # noqa: E402
import watch  # noqa: E402
from neon import Neon  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")


class Puros(unittest.TestCase):
    def test_normaliza_id_apelido_e_gratis_desconhecido(self):
        p = catalogo.normalizar({"id": "Google Gemini", "nome": "Google Gemini", "gratis": "talvez", "limites": "",
                                 "site": "https://ai.google.dev", "inventado": 1})
        self.assertEqual((p["id"], p["gratis"]), ("gemini", "nao_confirmado"))
        self.assertEqual(p["dados"], {"site": "https://ai.google.dev"})  # vazio e campo estranho ficam de fora

    def test_sem_nome_nao_entra(self):
        self.assertIsNone(catalogo.normalizar({"id": "x"}))


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)

    def setUp(self):
        self.db.consultar("delete from provedores_ia")

    tearDown = setUp

    def test_semente_aprova_os_ja_usados_e_registra_novos(self):
        r = catalogo.semear(self.db, [{"id": "groq", "nome": "Groq", "gratis": "limitado"},
                                      {"id": "sambanova", "nome": "SambaNova", "gratis": "sim"}])
        self.assertEqual(r, {"novo": 2, "mudou": 0, "igual": 0})
        estados = {p["id"]: p["estado"] for p in self.db.consultar("select id, estado from provedores_ia")}
        self.assertEqual(estados, {"groq": "aprovado", "sambanova": "candidato"})

        # o dono recusou; nova pesquisa não desfaz a decisão, mas registra a piora do grátis
        self.db.consultar("update provedores_ia set estado = 'recusado' where id = 'sambanova'")
        r = catalogo.semear(self.db, [{"id": "sambanova", "nome": "SambaNova", "gratis": "encerrado"}])
        self.assertEqual(r["mudou"], 1)
        p = self.db.consultar("select estado, gratis from provedores_ia where id = 'sambanova'")[0]
        self.assertEqual((p["estado"], p["gratis"]), ("recusado", "encerrado"))
        tipos = [m["tipo"] for m in self.db.consultar("select tipo from mudancas_ia order by id")]
        self.assertEqual(tipos, ["provedor_novo", "provedor_novo", "gratis_mudou"])

    def test_exporta_aprovados_com_modelos_e_candidatos_a_parte(self):
        catalogo.semear(self.db, [{"id": "groq", "nome": "Groq", "gratis": "limitado", "base_url": "https://g"},
                                  {"id": "novo-x", "nome": "Novo X", "gratis": "sim"}])
        self.db.consultar("insert into modelos_ia (provedor_id, modelo, gratis) values ('groq', 'llama', true), "
                          "('groq', 'velho', true)")
        self.db.consultar("update modelos_ia set saiu_em = now() where modelo = 'velho'")
        with tempfile.TemporaryDirectory() as d:
            saida = catalogo.exportar(self.db, Path(d) / "sub" / "catalogo-ia.json")
            dado = json.loads(saida.read_text(encoding="utf-8"))
        self.assertEqual([p["id"] for p in dado["provedores"]], ["groq"])
        self.assertEqual(dado["provedores"][0]["modelos"], [{"id": "llama", "gratis": True}])
        self.assertEqual(dado["provedores"][0]["base_url"], "https://g")
        self.assertEqual([p["id"] for p in dado["candidatos"]], ["novo-x"])


if __name__ == "__main__":
    unittest.main()
