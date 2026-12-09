"""Rubrica da avaliação com IA real (avaliar.py): sem rede, só as regras de nota."""

import unittest

import avaliar

CASO = avaliar.carregar_caso("cripto-0512")


def _n(ticker):
    """Número do candidato [MERCADO] de um ticker no caso fixo."""
    return next(i for i, c in enumerate(CASO["triagem"]["candidatos"], 1) if c.get("ticker") == ticker)


def _nota(criterios, nome):
    return next(ok for n, ok, _ in criterios if n == nome)


class CasoFixo(unittest.TestCase):
    def test_caso_tem_a_declaracao_e_as_quedas(self):
        cands = CASO["triagem"]["candidatos"]
        self.assertIn("cryptography", cands[CASO["triagem"]["alvo"] - 1]["nome"])
        self.assertLess(cands[_n("BTC-USD") - 1]["var3"], -20)
        self.assertTrue(CASO["foco"]["noticias"])

    def test_movimentos_em_texto_como_o_monitor_escreve(self):
        texto = avaliar.movimentos_texto(CASO)
        self.assertIn("Bitcoin (BTC-USD): −26,9% em 3 pregões até 05/12, z −7,6", texto)

    def test_modo_dificil_tira_as_manchetes_que_ja_ligam_a_cripto(self):
        todas = CASO["foco"]["noticias"]
        dificeis = avaliar.noticias(CASO, dificil=True)
        self.assertLess(len(dificeis), len(todas))
        self.assertFalse([n for n in dificeis if "itcoin" in n["titulo"] or "Coins" in n["titulo"]])
        self.assertEqual([n["n"] for n in dificeis], list(range(1, len(dificeis) + 1)))


class RubricaTriagem(unittest.TestCase):
    def test_resposta_boa_passa(self):
        decisoes = [{"ns": [1, _n("BTC-USD"), _n("ETH-USD")], "acao": "verificar", "categoria": "tecnologia",
                     "titulo": "IA acha fraqueza na criptografia da internet",
                     "cadeia": "Fraqueza na criptografia -> medo de quebra de carteiras e de bancos -> "
                               "cripto e pagamentos perdem; segurança pós-quântica ganha",
                     "efeitos": [{"ativo": "Bitcoin", "ticker": "BTC-USD", "direcao": "baixa", "efeito": "medo"}]}]
        criterios = avaliar.rubrica_triagem(decisoes, CASO)
        self.assertTrue(all(ok for _, ok, _ in criterios), criterios)

    def test_molde_de_chips_e_descarte_reprovam(self):
        decisoes = [{"ns": [1], "acao": "verificar", "categoria": "tecnologia", "titulo": "Declaração",
                     "cadeia": "Criptografia -> chips de segurança -> demanda por GPUs",
                     "efeitos": [{"ativo": "Nvidia", "ticker": "NVDA", "direcao": "incerta", "efeito": "chips"}]},
                    {"ns": [_n("BTC-USD"), _n("ETH-USD")], "acao": "nao", "categoria": "economia",
                     "titulo": "Cotação do dia"}]
        criterios = avaliar.rubrica_triagem(decisoes, CASO)
        self.assertTrue(_nota(criterios, "declaração não descartada"))
        self.assertFalse(_nota(criterios, "queda das cripto ligada ao fato"))
        self.assertFalse(_nota(criterios, "cripto em baixa nos efeitos"))
        self.assertFalse(_nota(criterios, "bancos ou pagamentos na cadeia"))
        self.assertFalse(_nota(criterios, "sem molde de chips"))
        self.assertFalse(_nota(criterios, "[MERCADO] nunca 'nao'"))

    def test_continuacao_de_aberto_nao_cobra_efeitos(self):
        decisoes = [{"ns": [1, _n("BTC-USD"), _n("ETH-USD")], "acao": "mesmo", "mesmo_id": 929,
                     "categoria": "tecnologia", "efeitos": []}]
        criterios = avaliar.rubrica_triagem(decisoes, CASO)
        self.assertTrue(_nota(criterios, "queda das cripto ligada ao fato"))
        self.assertIsNone(_nota(criterios, "cripto em baixa nos efeitos"))

    def test_sem_resposta_reprova_tudo(self):
        self.assertFalse(any(ok for _, ok, _ in avaliar.rubrica_triagem(None, CASO)))


class RubricaFoco(unittest.TestCase):
    BOA = {"mercado_leu": "Bitcoin −26,9% em 3 dias: o medo já foi precificado antes de qualquer quebra real.",
           "cadeia": "Fraqueza na criptografia -> medo -> cripto e bancos perdem -> segurança pós-quântica ganha",
           "itens": [
               {"tipo": "consequencia", "ordem": 1, "texto": "Medo de carteiras quebradas derruba a cripto",
                "alvo": "Bitcoin", "ticker": "BTC-USD", "direcao": "baixa"},
               {"tipo": "consequencia", "ordem": 2, "texto": "Bancos e pagamentos dependem da mesma criptografia",
                "alvo": "Bancos", "ticker": "ITUB4.SA", "direcao": "baixa"},
               {"tipo": "oportunidade", "ordem": 1, "texto": "Quem vende criptografia pós-quântica ganha contratos",
                "alvo": "Cibersegurança", "ticker": "", "direcao": "alta",
                "risco": "migração lenta", "invalida": "nova prova de que não há fraqueza"},
               {"tipo": "oportunidade", "ordem": 1, "texto": "Cripto caiu mais do que o risco imediato justifica",
                "alvo": "Bitcoin", "ticker": "BTC-USD", "direcao": "alta",
                "risco": "quebra real de carteiras", "invalida": "ataque comprovado"}]}

    def test_analise_boa_passa(self):
        criterios = avaliar.rubrica_foco(self.BOA)
        self.assertTrue(all(ok for _, ok, _ in criterios), criterios)

    def test_analise_antiga_de_chips_reprova(self):
        ruim = {"mercado_leu": None, "cadeia": "Criptografia -> custos -> chips de segurança -> GPUs",
                "itens": [{"tipo": "consequencia", "ordem": 1, "texto": "Chips de segurança têm demanda",
                           "alvo": "Nvidia", "ticker": "NVDA", "direcao": "alta"},
                          {"tipo": "consequencia", "ordem": 1, "texto": "GPUs para criptografia",
                           "alvo": "Chips", "ticker": "SOXX", "direcao": "alta"},
                          {"tipo": "oportunidade", "ordem": 1, "texto": "Fabricantes de chips",
                           "alvo": "AMD", "ticker": "AMD", "direcao": "alta"}]}
        notas = dict((n, ok) for n, ok, _ in avaliar.rubrica_foco(ruim))
        self.assertFalse(any(notas.values()), notas)

    def test_quem_ganha_aceita_pos_quantum_com_hifen_inseparavel(self):
        # 09/12: a IA real escreveu "pós‑quantum" (U+2011) e a régua só conhecia "pós-quântica".
        analise = {"itens": [{"tipo": "oportunidade", "ordem": 1, "alvo": "IBM", "ticker": "IBM",
                              "texto": "Empresas de segurança que oferecem soluções pós‑quantum ganham",
                              "direcao": "alta"}]}
        notas = dict((n, ok) for n, ok, _ in avaliar.rubrica_foco(analise))
        self.assertTrue(notas["quem ganha: pós-quântica ou segurança"])

    def test_sem_analise_reprova_tudo(self):
        self.assertFalse(any(ok for _, ok, _ in avaliar.rubrica_foco(None)))


class MesmoCaminhoDaProducao(unittest.TestCase):
    """09/12: a avaliação tinha a própria cópia da pergunta do foco, com raciocínio "high",
    enquanto a produção já pedia "medium". Quatro voltas reprovaram um caminho que a produção não
    usa. A avaliação precisa chamar as mesmas funções da produção."""

    def test_triagem_chama_a_funcao_da_producao(self):
        from unittest import mock
        caso = avaliar.carregar_caso("cripto-0512")
        with mock.patch.object(avaliar.fenomenos, "classificar", return_value=(None, "sem IA")) as m:
            avaliar.triagem(caso, [])
        m.assert_called_once()

    def test_foco_chama_a_funcao_da_producao(self):
        from unittest import mock
        f = {"titulo": "Fato", "categoria": "tecnologia", "resumo": "", "cadeia": "", "efeitos": []}
        lista = [{"n": 1, "titulo": "Manchete", "fonte": "Agência", "em": "2026-12-05"}]
        with mock.patch.object(avaliar.foco, "analisar", return_value=(None, "sem IA")) as m:
            avaliar.aprofundar(f, [], lista, "")
        m.assert_called_once_with(f, [], lista, {}, "")


if __name__ == "__main__":
    unittest.main()
