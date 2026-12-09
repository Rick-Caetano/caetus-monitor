"""Testes do cliente Neon e do banco.py.

Unitários (sem rede) sempre rodam. Os de integração rodam contra a branch `testes` do
projeto Neon quando `DATABASE_URL_TESTE` existe (no .env local); sem ela, são pulados.

    python -m unittest free-tier-watch/test_banco.py   (a partir da raiz)
"""
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco  # noqa: E402
import neon  # noqa: E402
import watch  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")
URL_FALSA = "postgresql://dono:segredo123@ep-abc-pooler.c-2.sa-east-1.aws.neon.tech/neondb?sslmode=require"


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class ClienteNeon(unittest.TestCase):
    def test_consulta_vai_para_sql_do_host_com_parametros(self):
        pedidos = []

        def falso(req, timeout=None):
            pedidos.append(req)
            return _Resposta(json.dumps({"rows": [{"a": 1}]}).encode())

        with mock.patch("urllib.request.urlopen", falso):
            linhas = neon.Neon(URL_FALSA).consultar("select $1::int as a", [1])

        self.assertEqual(linhas, [{"a": 1}])
        req = pedidos[0]
        self.assertEqual(req.full_url, "https://ep-abc-pooler.c-2.sa-east-1.aws.neon.tech/sql")
        self.assertEqual(json.loads(req.data), {"query": "select $1::int as a", "params": [1]})
        self.assertEqual(req.get_header("Neon-connection-string"), URL_FALSA)

    def test_lote_devolve_linhas_de_cada_consulta(self):
        def falso(req, timeout=None):
            corpo = json.loads(req.data)
            self.assertEqual(len(corpo["queries"]), 2)
            return _Resposta(json.dumps({"results": [{"rows": [{"a": 1}]}, {"rows": []}]}).encode())

        with mock.patch("urllib.request.urlopen", falso):
            res = neon.Neon(URL_FALSA).lote([("select 1 as a", []), ("select 2", [])])
        self.assertEqual(res, [[{"a": 1}], []])

    def test_erro_http_mostra_mensagem_e_nunca_a_senha(self):
        def falso(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "Bad", {},
                                         io.BytesIO(b'{"message":"syntax error at or near \\"selec\\""}'))

        with mock.patch("urllib.request.urlopen", falso):
            with self.assertRaises(neon.ErroNeon) as ctx:
                neon.Neon(URL_FALSA).consultar("selec 1")
        self.assertIn("syntax error", str(ctx.exception))
        self.assertNotIn("segredo123", str(ctx.exception))


class Puros(unittest.TestCase):
    def test_dividir_sql_ignora_comentarios_e_vazios(self):
        texto = "-- cabeçalho\ncreate table a (x int);\n\n-- outro\ncreate index i on a (x);\n"
        self.assertEqual(banco.dividir_sql(texto), ["create table a (x int)", "create index i on a (x)"])

    def test_dividir_sql_nao_corta_corpo_de_funcao(self):
        texto = "create function f() returns int as $$ begin return 1; end $$;\nselect 2;"
        self.assertEqual(banco.dividir_sql(texto), ["create function f() returns int as $$ begin return 1; end $$", "select 2"])

    def test_hash_da_mudanca_repete_na_mesma_semana_e_muda_na_seguinte(self):
        seg, ter, prox = date(2026, 10, 19), date(2026, 10, 20), date(2026, 10, 26)
        a = banco.hash_mudanca("neon", ["limite: 0.5 -> 1"], seg)
        self.assertEqual(a, banco.hash_mudanca("neon", ["limite: 0.5 -> 1"], ter))
        self.assertNotEqual(a, banco.hash_mudanca("neon", ["limite: 0.5 -> 1"], prox))
        self.assertNotEqual(a, banco.hash_mudanca("neon", ["limite: 1 -> 2"], seg))

    def test_watch_le_registro_baixado_do_banco_em_json(self):
        servicos = [{"nome": "x", "tipo": "pagina", "auth": {"env": ["K"]}, "projetos": ["p"]}]
        with tempfile.TemporaryDirectory() as d:
            caminho = Path(d) / "registro.json"
            caminho.write_text(json.dumps(servicos), encoding="utf-8")
            self.assertEqual(watch.ler_registro(caminho), servicos)


class Destinos(unittest.TestCase):
    def test_lista_do_banco_vence_o_secret(self):
        import enviar_email
        with tempfile.TemporaryDirectory() as d,                 mock.patch.object(enviar_email, "ESTADO_DIR", Path(d)),                 mock.patch.dict(os.environ, {"AVISO_EMAIL_PARA": "secret@x.com"}):
            self.assertEqual(enviar_email.destinos(), ["secret@x.com"])
            (Path(d) / "_destino.json").write_text(json.dumps(["a@x.com", "b@x.com"]), encoding="utf-8")
            self.assertEqual(enviar_email.destinos(), ["a@x.com", "b@x.com"])
            (Path(d) / "_destino.json").write_text("[]", encoding="utf-8")
            self.assertEqual(enviar_email.destinos(), ["secret@x.com"])


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    EMAIL = "teste@caetus.local"

    @classmethod
    def setUpClass(cls):
        cls.db = neon.Neon(URL_TESTE)
        # Começa do zero: apaga tudo que as migrações criaram.
        cls.db.consultar("drop schema public cascade")
        cls.db.consultar("create schema public")
        banco.migrar(cls.db)

    def setUp(self):
        self.db.consultar("delete from usuarios where email = $1", [self.EMAIL])

    def servicos(self):
        return [
            {"nome": "neon-limites", "tipo": "pagina", "critico": True, "projetos": ["matricula-virtual"],
             "url": "https://neon.com/pricing"},
            {"nome": "groq-modelos", "tipo": "http_json", "critico": False, "projetos": ["ai-router", "bot"],
             "url": "https://api.groq.com/openai/v1/models", "auth": {"env": ["GROQ_API_KEY"]}},
        ]

    def test_migrar_duas_vezes_nao_reaplica(self):
        self.assertEqual(banco.migrar(self.db), [])

    def test_importar_e_baixar_devolve_o_mesmo_registro(self):
        self.assertEqual(banco.importar_servicos(self.db, self.servicos(), self.EMAIL), 2)
        self.assertEqual(banco.importar_servicos(self.db, self.servicos(), self.EMAIL), 2)  # upsert
        with tempfile.TemporaryDirectory() as d:
            n = banco.baixar(self.db, self.EMAIL, Path(d))
            registro = json.loads((Path(d) / "registro.json").read_text(encoding="utf-8"))
        self.assertEqual(n, 2)
        self.assertEqual(sorted(s["nome"] for s in registro), ["groq-modelos", "neon-limites"])
        groq = next(s for s in registro if s["nome"] == "groq-modelos")
        self.assertEqual(groq["auth"], {"env": ["GROQ_API_KEY"]})
        self.assertEqual(groq["projetos"], ["ai-router", "bot"])

    def test_baixar_grava_destinos_so_quando_escolhidos(self):
        banco.importar_servicos(self.db, self.servicos(), self.EMAIL)
        with tempfile.TemporaryDirectory() as d:
            banco.baixar(self.db, self.EMAIL, Path(d))
            self.assertFalse((Path(d) / "_destino.json").exists())
            self.db.consultar("update usuarios set emails_destino = $2::text[] where email = $1",
                              [self.EMAIL, "{eu@x.com,socio@x.com}"])
            banco.baixar(self.db, self.EMAIL, Path(d))
            self.assertEqual(json.loads((Path(d) / "_destino.json").read_text(encoding="utf-8")),
                             ["eu@x.com", "socio@x.com"])

    def test_subir_grava_retratos_mudancas_e_envio_sem_repetir(self):
        banco.importar_servicos(self.db, self.servicos(), self.EMAIL)
        resultado = {"servicos": [
            {"nome": "neon-limites", "estado": "ok", "critico": True, "projetos": ["matricula-virtual"],
             "mudancas": ["+ Storage 1 GB por projeto", "- Storage 0,5 GB por projeto"]},
            {"nome": "groq-modelos", "estado": "ok", "critico": False, "projetos": [], "mudancas": []},
        ]}
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / "neon-limites.json").write_text(json.dumps({"estado": "ok", "texto": "Storage 1 GB"}), encoding="utf-8")
            (pasta / "_email.json").write_text(json.dumps({"ultimo_envio": "2026-10-19T08:00:00-03:00",
                                                            "ultimo_resumo_mensal": "2026-10"}), encoding="utf-8")
            r1 = banco.subir(self.db, self.EMAIL, pasta, resultado, hoje=date(2026, 10, 19))
            r2 = banco.subir(self.db, self.EMAIL, pasta, resultado, hoje=date(2026, 10, 20))
            baixado = Path(d) / "baixado"
            banco.baixar(self.db, self.EMAIL, baixado)
            retrato = json.loads((baixado / "neon-limites.json").read_text(encoding="utf-8"))
            controle = json.loads((baixado / "_email.json").read_text(encoding="utf-8"))

        self.assertEqual(r1, {"retratos": 1, "itens_novos": 1, "envio": True})
        self.assertEqual(r2, {"retratos": 1, "itens_novos": 0, "envio": False})
        self.assertEqual(retrato["texto"], "Storage 1 GB")
        self.assertEqual(controle["ultimo_resumo_mensal"], "2026-10")
        itens = self.db.consultar(
            "select i.titulo, i.tipo, count(ei.envio_id) as envios from itens i "
            "left join envio_itens ei on ei.item_id = i.id group by i.id")
        self.assertEqual(itens, [{"titulo": "neon-limites mudou", "tipo": "mudanca", "envios": "1"}])


if __name__ == "__main__":
    unittest.main()
