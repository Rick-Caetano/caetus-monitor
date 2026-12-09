-- F5 (docs/PLANO-F5-ANALISTA.md): leitura do mercado 2x/dia e registro de cada rodada concluída.

-- Uma linha por ativo e pregão: o fechamento (ou o preço da hora, no pregão aberto) e o tamanho do
-- movimento. z3 = retorno de 3 pregões dividido pela volatilidade diária dos 30 anteriores × raiz de 3.
create table if not exists mercado (
  ticker text not null,
  dia date not null,
  nome text not null,
  preco numeric not null,
  var1 numeric,
  var3 numeric,
  z3 numeric,
  anormal boolean not null default false,
  lido_em timestamptz not null default now(),
  primary key (ticker, dia)
);
create index if not exists mercado_anormal on mercado (lido_em) where anormal;

-- Cada rodada que terminou (fenomenos, mercado). Buraco grande entre duas = o monitor ficou cego.
create table if not exists rodadas (
  id bigserial primary key,
  tipo text not null,
  em timestamptz not null default now(),
  relato text
);
create index if not exists rodadas_em on rodadas (em);
