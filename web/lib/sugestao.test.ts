import assert from "node:assert/strict";
import test from "node:test";
import { lerSugestao } from "./sugestao.ts";

test("lê JSON cercado por markdown mesmo com texto antes e depois", () => {
  const sugestao = lerSugestao(`Resultado da pesquisa:\n\`\`\`json
{
  "nome": "Gemini API",
  "url": "https://ai.google.dev/gemini-api/docs/pricing",
  "o_que_me_afeta": "Limites de uso e preços da API.",
  "fontes_extra": [{
    "tipo": "pagina",
    "endereco": "https://ai.google.dev/gemini-api/docs/models",
    "motivo": "Lista de modelos disponíveis."
  }]
}
\`\`\`
Fim da resposta.`);

  assert.deepEqual(sugestao, {
    nome: "Gemini API",
    url: "https://ai.google.dev/gemini-api/docs/pricing",
    o_que_me_afeta: "Limites de uso e preços da API.",
    fontes_extra: [{
      tipo: "pagina",
      endereco: "https://ai.google.dev/gemini-api/docs/models",
      motivo: "Lista de modelos disponíveis.",
    }],
  });
});

test("ignora texto sem um objeto JSON", () => {
  assert.equal(lerSugestao("A pesquisa não encontrou dados estruturados."), null);
});

test("descarta URLs sem HTTPS e endereços de rede privada", () => {
  const sugestao = lerSugestao(JSON.stringify({
    nome: "Serviço",
    url: "http://example.com/precos",
    fontes_extra: [
      { tipo: "rss", endereco: "https://localhost/feed.xml", motivo: "Feed local." },
      { tipo: "api", endereco: "https://example.com/api", motivo: "API pública." },
      { tipo: "pagina", endereco: "https://127.0.0.1/admin", motivo: "Endereço local." },
    ],
  }));

  assert.deepEqual(sugestao, {
    nome: "Serviço",
    fontes_extra: [{ tipo: "api", endereco: "https://example.com/api", motivo: "API pública." }],
  });
});

test("mantém somente campos válidos quando a resposta está incompleta", () => {
  assert.deepEqual(lerSugestao(JSON.stringify({
    palavras_chave: ["petróleo", " ", 42, "Brent"],
    ativos: [],
    extra: "não permitido",
  })), { palavras_chave: ["petróleo", "Brent"] });
});
