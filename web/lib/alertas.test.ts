import assert from "node:assert/strict";
import test from "node:test";
import { normalizar, promessa } from "./alertas.ts";

test("ticker como o Yahoo lê: B3 ganha .SA, cripto ganha -USD, o resto fica", () => {
  assert.equal(normalizar(" petr4 "), "PETR4.SA");
  assert.equal(normalizar("BTC"), "BTC-USD");
  assert.equal(normalizar("aapl"), "AAPL");
  assert.equal(normalizar("ITUB4.SA"), "ITUB4.SA");
});

test("a promessa é a mesma do mercado.py: quando escreve e o que não vigia", () => {
  assert.equal(
    promessa("PETR4.SA", "abaixo", 30),
    "Vou te escrever quando PETR4 ficar abaixo de 30. Leio o preço às 12h30 e 16h30 (Brasília) nos dias " +
      "úteis e, cripto, também às 12h30 no fim de semana: não é tempo real, um toque rápido no meio do " +
      "pregão pode passar sem aviso. Aviso uma vez e só de novo depois que a condição deixar de valer.",
  );
  assert.match(promessa("BTC-USD", "queda_dia", 5.5), /^Vou te escrever quando BTC cair 5,50% ou mais no dia\./);
});
