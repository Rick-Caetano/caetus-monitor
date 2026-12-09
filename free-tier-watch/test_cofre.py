"""Testes do cofre de chaves (cofre.py).

Unitários sempre rodam. Integração na branch `testes` do Neon quando `DATABASE_URL_TESTE` existe.

    python -m unittest free-tier-watch/test_cofre.py   (a partir da raiz)
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco  # noqa: E402
import cofre  # noqa: E402
import resumir  # noqa: E402
import watch  # noqa: E402
from neon import Neon  # noqa: E402

watch.carregar_env()
URL_TESTE = os.environ.get("DATABASE_URL_TESTE")
FALSA = "gsk_" + "a" * 40
APIFY = "apify_api_" + "z" * 30

ENV = f"""# Gerado à mão
OPENROUTER_API_KEY=sk-or-v1-{"o" * 40}
CLOUDFLARE_API_TOKEN={"c" * 40}
CLOUDFLARE_ACCOUNT_ID=conta123
DATABASE_URL=postgres://nao-e-chave
####################
# Conta conta1
####################
GROQ_API_KEY="{FALSA},gsk_{"b" * 40}"
# NVIDIA_API_KEY=nvapi-{"d" * 40}
MISTRAL_API_KEY=curta
TOKEN_APIFY={APIFY}
HEALTHCHECKS_PING_URL=https://hc-ping.com/{"e" * 36}
GITHUB_TOKEN_CRON_JOB_ORG=github_pat_{"f" * 40}
COFRE_CHAVE=nao-e-chave-do-cofre
"""


def env_temporario(pasta):
    arq = Path(pasta) / ".env"
    arq.write_text(ENV, encoding="utf-8")
    return arq


class Unitarios(unittest.TestCase):
    def test_provedor_pelo_prefixo_ou_pela_variavel(self):
        self.assertEqual(cofre.provedor_de("gsk_x"), "groq")
        self.assertEqual(cofre.provedor_de("AQ.Ab12"), "gemini")
        self.assertEqual(cofre.provedor_de("apify_api_x"), "apify")
        self.assertEqual(cofre.provedor_de("re_123"), "resend")
        self.assertEqual(cofre.provedor_de("semprefixo", "MISTRAL_API_KEY"), "mistral")
        self.assertEqual(cofre.provedor_de("semprefixo", "VERCEL_TOKEN"), "vercel")
        self.assertEqual(cofre.provedor_de("semprefixo", "TOKEN_APIFY"), "apify")
        self.assertEqual(cofre.provedor_de("eyJsemprefixo", "KILO_CODE"), "kilo")
        self.assertEqual(cofre.provedor_de("semprefixo", "CRONJOB_API_KEY"), "cronjob")
        self.assertIsNone(cofre.provedor_de("conta123", "CLOUDFLARE_ACCOUNT_ID"))
        self.assertIsNone(cofre.provedor_de("semprefixo", "OUTRA_COISA"))

    def test_ler_env_com_conta_da_secao_e_id_da_cloudflare(self):
        with tempfile.TemporaryDirectory() as d:
            achadas = cofre.ler_env(env_temporario(d))
        resumo = [(c["provedor"], c["rotulo"]) for c in achadas]
        self.assertEqual(resumo, [("openrouter", None), ("cloudflare", None), ("groq", "conta1"), ("groq", "conta1"),
                                  ("apify", "conta1"), ("healthchecks", "conta1"), ("github", "conta1")])
        self.assertEqual(achadas[1]["conta_id"], "conta123")

    def test_ambiente_usa_a_mais_saudavel_de_cada_provedor(self):
        amb = cofre.ambiente([{"provedor": "resend", "valor": "re_1"}, {"provedor": "resend", "valor": "re_2"},
                              {"provedor": "cloudflare", "valor": "cf", "conta_id": "c9"}])
        self.assertEqual(amb, {"RESEND_API_KEY": "re_1", "CLOUDFLARE_API_TOKEN": "cf", "CLOUDFLARE_ACCOUNT_ID": "c9"})

    def test_ambiente_pula_a_ilegivel(self):
        amb = cofre.ambiente([{"provedor": "resend", "valor": None}, {"provedor": "resend", "valor": "re_2"}])
        self.assertEqual(amb, {"RESEND_API_KEY": "re_2"})


@unittest.skipUnless(URL_TESTE, "sem DATABASE_URL_TESTE")
class Integracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Neon(URL_TESTE)
        banco.migrar(cls.db)
        cls.db.consultar("delete from chaves")

    def tearDown(self):
        self.db.consultar("delete from chaves")
        resumir.usar_chaves([])
        resumir.uso.clear()
        for var in ["COFRE_CHAVE", cofre.CONTA_CLOUDFLARE, *cofre.AMBIENTE.values()]:  # ativar() mexe no ambiente
            os.environ.pop(var, None)

    def test_cadastra_cifrado_sem_repetir_e_registra_saude(self):
        novas = [{"provedor": "groq", "valor": FALSA, "rotulo": "conta1"}, {"provedor": "apify", "valor": APIFY}]
        self.assertEqual(cofre.cadastrar(self.db, "senha-teste", novas), 2)
        # repetida não entra, mas ganha a etiqueta que faltava
        self.assertEqual(cofre.cadastrar(self.db, "senha-teste", [{"provedor": "apify", "valor": APIFY, "rotulo": "conta2"}]), 0)
        # a mesma chave duas vezes no lote (dois .env) entra uma vez, sem quebrar o upsert
        self.assertEqual(cofre.cadastrar(self.db, "senha-teste", [{"provedor": "kilo", "valor": "k" * 20}] * 2), 1)
        self.db.consultar("delete from chaves where provedor = 'kilo'")
        bruto = self.db.consultar("select encode(segredo, 'escape') as s, final, rotulo from chaves order by provedor")
        self.assertNotIn(FALSA, bruto[1]["s"])
        self.assertEqual([(b["final"], b["rotulo"]) for b in bruto], [("zzzz", "conta2"), ("aaaa", "conta1")])

        os.environ["COFRE_CHAVE"] = "senha-teste"
        chaves, relato = cofre.ativar(self.db)
        self.assertIn("groq 1", relato)
        self.assertEqual(os.environ["APIFY_TOKEN"], APIFY)  # o que não é IA vai para o ambiente
        self.assertEqual([p[2] for p in resumir._COFRE], [FALSA])  # o token do Apify não vira IA

        gid = next(int(c["id"]) for c in chaves if c["provedor"] == "groq")
        cofre.registrar(self.db, {gid: "groq respondeu HTTP 401"})
        cofre.registrar(self.db, {gid: "groq respondeu HTTP 429"})
        linha = self.db.consultar("select falhas, ultimo_erro, ultimo_ok_em from chaves where id = $1", [gid])[0]
        self.assertEqual((linha["falhas"], linha["ultimo_erro"], linha["ultimo_ok_em"]), (2, "groq respondeu HTTP 429", None))
        cofre.registrar(self.db, {gid: None})
        linha = self.db.consultar("select falhas, ultimo_ok_em from chaves where id = $1", [gid])[0]
        self.assertEqual(linha["falhas"], 0)
        self.assertIsNotNone(linha["ultimo_ok_em"])

    def test_importa_e_limpa_o_env_so_do_que_ja_esta_no_cofre(self):
        with tempfile.TemporaryDirectory() as d:
            arq = env_temporario(d)
            achadas = cofre.ler_env(arq)
            cofre.cadastrar(self.db, "s", [c for c in achadas if c["provedor"] != "github"])  # GitHub fica de fora
            tiradas = cofre.limpar(self.db, arq)
            sobrou = arq.read_text(encoding="utf-8")
        self.assertEqual(sorted(tiradas), sorted(["OPENROUTER_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID",
                                                  "GROQ_API_KEY", "TOKEN_APIFY", "HEALTHCHECKS_PING_URL"]))
        for fica in ("GITHUB_TOKEN_CRON_JOB_ORG=", "DATABASE_URL=", "COFRE_CHAVE=", "MISTRAL_API_KEY=curta", "# Conta conta1"):
            self.assertIn(fica, sobrou)
        conta = self.db.consultar("select conta_id from chaves where provedor = 'cloudflare'")[0]["conta_id"]
        self.assertEqual(conta, "conta123")

    def test_senha_errada_nao_derruba_a_rodada(self):
        cofre.cadastrar(self.db, "certa", [{"provedor": "groq", "valor": FALSA}])
        os.environ["COFRE_CHAVE"] = "errada"
        chaves, relato = cofre.ativar(self.db)
        self.assertEqual(chaves, [])
        self.assertIn("indisponível", relato)

    def test_chave_de_outra_senha_nao_tira_as_boas(self):
        cofre.cadastrar(self.db, "certa", [{"provedor": "groq", "valor": FALSA}])
        cofre.cadastrar(self.db, "antiga", [{"provedor": "apify", "valor": APIFY}])
        os.environ["COFRE_CHAVE"] = "certa"
        chaves, relato = cofre.ativar(self.db)
        self.assertEqual([c["provedor"] for c in chaves], ["groq"])
        self.assertIn("1 ilegível", relato)


if __name__ == "__main__":
    unittest.main()
