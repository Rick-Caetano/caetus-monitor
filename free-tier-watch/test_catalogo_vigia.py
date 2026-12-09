"""Testes do vigia do catálogo (sem rede nos unitários)."""

import io
import json
import os
import sys
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo_vigia  # noqa: E402
import watch  # noqa: E402
from neon import Neon  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")


class Resposta(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class Memoria:
    def __init__(self):
        self.modelos = {}
        self.mudancas = []

    def consultar(self, sql, params=None):
        params = params or []
        if "select modelo, saiu_em from modelos_ia" in sql:
            provedor = params[0]
            return [{"modelo": nome, "saiu_em": linha["saiu_em"]}
                    for nome, linha in self.modelos.get(provedor, {}).items()]
        if "insert into modelos_ia" in sql:
            provedor, nome, gratis = params
            self.modelos.setdefault(provedor, {})[nome] = {"gratis": gratis, "saiu_em": None}
            return []
        if "update modelos_ia set saiu_em = now()" in sql:
            provedor, nome = params
            self.modelos[provedor][nome]["saiu_em"] = True
            return []
        if "insert into mudancas_ia" in sql:
            self.mudancas.append({"provedor_id": params[0], "tipo": params[1], "detalhe": params[2]})
            return []
        if "select id from provedores_ia" in sql:
            return [{"id": "groq"}]
        raise AssertionError(f"SQL inesperado: {sql}")


class CatalogoVigia(unittest.TestCase):
    def test_groq_usa_bearer_e_le_ids(self):
        pedidos = []

        def falso(req, timeout=None):
            pedidos.append((req, timeout))
            return Resposta(json.dumps({"data": [{"id": "llama-4"}, {"id": "qwen"}]}).encode())

        with mock.patch("urllib.request.urlopen", falso):
            modelos = catalogo_vigia.ler_modelos("groq", "segredo", "https://groq.test/models")

        self.assertEqual(modelos, [("llama-4", None), ("qwen", None)])
        self.assertEqual(pedidos[0][0].get_header("Authorization"), "Bearer segredo")
        self.assertEqual(pedidos[0][1], 20)

    def test_gemini_filtra_generate_content_e_remove_prefixo(self):
        pedidos = []

        def falso(req, timeout=None):
            pedidos.append(req)
            return Resposta(json.dumps({"models": [
                {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding", "supportedGenerationMethods": ["embedContent"]},
            ]}).encode())

        with mock.patch("urllib.request.urlopen", falso):
            modelos = catalogo_vigia.ler_modelos("gemini", "chave-gemini")

        self.assertEqual(modelos, [("gemini-2.5-flash", None)])
        self.assertEqual(pedidos[0].get_header("X-goog-api-key"), "chave-gemini")
        self.assertIn("pageSize=1000", pedidos[0].full_url)

    def test_openrouter_marca_gratis_por_sufixo_ou_precos_zero_sem_auth(self):
        pedidos = []

        def falso(req, timeout=None):
            pedidos.append(req)
            return Resposta(json.dumps({"data": [
                {"id": "org/llama:free", "pricing": {"prompt": "0.1", "completion": "0.2"}},
                {"id": "org/zero", "pricing": {"prompt": "0", "completion": "0"}},
                {"id": "org/paid", "pricing": {"prompt": "0.1", "completion": "0.2"}},
            ]}).encode())

        with mock.patch("urllib.request.urlopen", falso):
            modelos = catalogo_vigia.ler_modelos("openrouter", None)

        self.assertEqual(modelos, [("org/llama:free", True), ("org/zero", True), ("org/paid", None)])
        self.assertIsNone(pedidos[0].get_header("Authorization"))

    def test_falha_http_devolve_none(self):
        def falso(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 503, "indisponível", {}, io.BytesIO())

        with mock.patch("urllib.request.urlopen", falso):
            self.assertIsNone(catalogo_vigia.ler_modelos("groq", "chave"))

    def test_descobrir_extrai_provedores_e_ignora_indice_e_avisos(self):
        readme = """# Free LLM API resources

## Table of Contents
[índice](https://example.test/index)

## Free Providers
### Groq
[Groq](https://groq.com)
### New Labs
Primeiro link: [site](https://new-labs.test), depois [docs](https://new-labs.test/docs)
### Warning
[aviso](https://example.test/warning)
## Notes
[notas](https://example.test/notes)
"""
        db = Memoria()
        gravados = []
        with mock.patch.object(catalogo_vigia, "_baixar_texto", return_value=readme), \
                mock.patch.object(catalogo_vigia.catalogo, "gravar",
                                  side_effect=lambda *args: gravados.append(args) or "novo"):
            quantidade = catalogo_vigia.descobrir(db)

        self.assertEqual(quantidade, 1)
        item, origem, estado = gravados[0][1:]
        self.assertEqual(item["id"], "new-labs")
        self.assertEqual(item["nome"], "New Labs")
        self.assertEqual(item["gratis"], "nao_confirmado")
        self.assertEqual(item["site"], "https://new-labs.test")
        self.assertEqual(item["fonte"], [catalogo_vigia.URL_README])
        self.assertEqual((origem, estado), ("free-llm-api-resources", "candidato"))

    def test_descobrir_com_falha_de_rede_nao_grava(self):
        db = Memoria()
        with mock.patch.object(catalogo_vigia, "_baixar_texto", return_value=None), \
                mock.patch.object(catalogo_vigia.catalogo, "gravar") as gravar:
            self.assertEqual(catalogo_vigia.descobrir(db), 0)
        gravar.assert_not_called()

    def test_garantir_politicas_cria_radar_com_primeira_url_e_projetos(self):
        class Radares:
            existe = False
            insercoes = []

            def consultar(self, sql, params=None):
                if "select id, dados from provedores_ia" in sql:
                    return [
                        {"id": "groq", "dados": {"paginas_politica": ["https://groq.test/policy",
                                                                           "https://groq.test/terms"]}},
                        {"id": "gemini", "dados": {"paginas_politica": []}},
                    ]
                if "insert into radares" in sql:
                    self.insercoes.append((sql, params))
                    if self.existe:
                        return []
                    self.existe = True
                    return [{"id": 42}]
                raise AssertionError(f"SQL inesperado: {sql}")

        db = Radares()

        self.assertEqual(catalogo_vigia.garantir_politicas(db, 7), 1)
        self.assertEqual(catalogo_vigia.garantir_politicas(db, 7), 0)
        nome, config_json = db.insercoes[0][1][1:]
        config = json.loads(config_json)
        self.assertEqual(nome, "politica-ia-groq")
        self.assertEqual(config["tipo"], "pagina")
        self.assertEqual(config["url"], "https://groq.test/policy")
        self.assertEqual(config["projetos"], ["ai-router"])
        self.assertIn("on conflict (usuario_id, tipo, nome) do nothing", db.insercoes[0][0])

    def test_falha_de_um_provedor_nao_interrompe_o_seguinte(self):
        class Provedores:
            def consultar(self, sql, params=None):
                if "select id, nome, dados from provedores_ia" in sql:
                    return [{"id": "groq", "nome": "Groq", "dados": {}},
                            {"id": "mistral", "nome": "Mistral", "dados": {}}]
                if "select id from provedores_ia" in sql:
                    return []
                raise AssertionError(f"SQL inesperado: {sql}")

        with mock.patch.object(catalogo_vigia.cofre, "ativar", return_value=([], "")), \
                mock.patch.object(catalogo_vigia.cofre, "token", side_effect=lambda _, provedor: provedor), \
                mock.patch.object(catalogo_vigia, "ler_modelos",
                                  side_effect=[RuntimeError("falha simulada"), []]) as ler, \
                mock.patch.object(catalogo_vigia, "_baixar_texto", return_value=None), \
                mock.patch.dict(os.environ, {"AVISO_EMAIL_PARA": ""}), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as saida:
            catalogo_vigia.rodar(Provedores())

        self.assertEqual([c.args[0] for c in ler.call_args_list], ["groq", "mistral"])
        self.assertIn("groq: falha na leitura (RuntimeError)", saida.getvalue())
        self.assertIn("descobertos: 0 candidatos", saida.getvalue())

    def test_primeira_leitura_e_linha_de_base_sem_mudancas(self):
        db = Memoria()

        resultado = catalogo_vigia.atualizar_modelos(db, "groq", [("llama-4", None), ("qwen", True)])

        self.assertEqual(resultado, {"entraram": 0, "sairam": 0})
        self.assertEqual(set(db.modelos["groq"]), {"llama-4", "qwen"})
        self.assertEqual(db.mudancas, [])

    def test_leitura_seguinte_registra_modelo_que_entrou_e_saiu(self):
        db = Memoria()
        catalogo_vigia.atualizar_modelos(db, "groq", [("llama-4", None), ("qwen", None)])

        resultado = catalogo_vigia.atualizar_modelos(db, "groq", [("qwen", True), ("deepseek", None)])

        self.assertEqual(resultado, {"entraram": 1, "sairam": 1})
        self.assertIsNotNone(db.modelos["groq"]["llama-4"]["saiu_em"])
        self.assertIsNone(db.modelos["groq"]["qwen"]["saiu_em"])
        self.assertEqual([(m["tipo"], m["detalhe"]) for m in db.mudancas],
                         [("modelo_entrou", "deepseek"), ("modelo_saiu", "llama-4")])

    def test_lista_vazia_ou_none_nao_altera_nada(self):
        db = Memoria()
        catalogo_vigia.atualizar_modelos(db, "groq", [("llama-4", None)])
        antes = json.dumps((db.modelos, db.mudancas), sort_keys=True)

        self.assertEqual(catalogo_vigia.atualizar_modelos(db, "groq", None), {"entraram": 0, "sairam": 0})
        self.assertEqual(catalogo_vigia.atualizar_modelos(db, "groq", []), {"entraram": 0, "sairam": 0})

        self.assertEqual(json.dumps((db.modelos, db.mudancas), sort_keys=True), antes)

    def test_delta_acima_de_vinte_gera_um_resumo_por_tipo_com_ate_dez_nomes(self):
        db = Memoria()
        catalogo_vigia.atualizar_modelos(db, "groq", [(f"old-{i}", None) for i in range(21)])

        resultado = catalogo_vigia.atualizar_modelos(db, "groq", [(f"new-{i}", None) for i in range(21)])

        self.assertEqual(resultado, {"entraram": 21, "sairam": 21})
        self.assertEqual(len(db.mudancas), 2)
        self.assertEqual({m["tipo"] for m in db.mudancas}, {"modelo_entrou", "modelo_saiu"})
        self.assertTrue(all("21 modelos" in m["detalhe"] for m in db.mudancas))
        self.assertTrue(all("+11" in m["detalhe"] for m in db.mudancas))


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import banco
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)

    def setUp(self):
        self.db.consultar("delete from provedores_ia where id = $1", ["vigia-teste"])
        self.db.consultar("insert into provedores_ia (id, nome, estado, gratis) "
                          "values ('vigia-teste', 'Vigia Teste', 'aprovado', 'sim')")

    def tearDown(self):
        self.db.consultar("delete from provedores_ia where id = $1", ["vigia-teste"])

    def test_upsert_e_mudancas_sao_persistidos(self):
        catalogo_vigia.atualizar_modelos(self.db, "vigia-teste", [("modelo-a", None), ("modelo-b", True)])
        self.assertEqual(self.db.consultar("select modelo, saiu_em from modelos_ia where provedor_id = $1 "
                                           "order by modelo", ["vigia-teste"]),
                         [{"modelo": "modelo-a", "saiu_em": None}, {"modelo": "modelo-b", "saiu_em": None}])

        catalogo_vigia.atualizar_modelos(self.db, "vigia-teste", [("modelo-b", True), ("modelo-c", None)])

        mudancas = self.db.consultar("select tipo, detalhe from mudancas_ia where provedor_id = $1 order by id",
                                     ["vigia-teste"])
        self.assertEqual([m["tipo"] for m in mudancas], ["modelo_entrou", "modelo_saiu"])
        self.assertEqual(self.db.consultar("select saiu_em is not null as saiu from modelos_ia "
                                           "where provedor_id = $1 and modelo = 'modelo-a'", ["vigia-teste"]),
                         [{"saiu": True}])


if __name__ == "__main__":
    unittest.main()
