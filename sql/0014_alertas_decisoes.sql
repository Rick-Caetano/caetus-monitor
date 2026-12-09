-- Base do monitor (conselho de 09/12): carteira e alertas de preço por regra fixa, registro das
-- decisões de cada rodada e as reações cruas da pessoa. Tudo pequeno: uma linha por regra, por
-- decisão ou por reação, sem cópia de notícia.

-- O que a pessoa tem de verdade (ação, fundo, cripto). Quantidade e preço médio são opcionais: só
-- servem para dizer quanto a posição andou; o alerta funciona sem eles.
create table if not exists posicoes (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  ticker text not null,
  nome text,
  quantidade numeric,
  preco_medio numeric,
  criado_em timestamptz not null default now(),
  unique (usuario_id, ticker)
);

-- Alerta de preço por regra fixa, conferido na leitura do mercado (2x por dia útil, sem IA).
-- abaixo/acima: preço; queda_dia/alta_dia: % no pregão; anormal: movimento fora do normal (z).
-- armado: avisa uma vez quando a condição passa a valer e só rearma quando ela deixa de valer.
create table if not exists alertas_preco (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  ticker text not null,
  regra text not null check (regra in ('abaixo', 'acima', 'queda_dia', 'alta_dia', 'anormal')),
  valor numeric,
  ativo boolean not null default true,
  armado boolean not null default true,
  disparado_em timestamptz,
  criado_em timestamptz not null default now(),
  check (regra = 'anormal' or valor is not null)
);
create index if not exists alertas_preco_ativos on alertas_preco (ticker) where ativo;

-- Por que a rodada fez o que fez (só cresce; nunca é editada). Serve para responder "por que não
-- me avisou?" e para medir os 60 dias sem falha antes de abrir a plataforma.
create table if not exists decisoes (
  id bigserial primary key,
  rodada text not null,
  usuario_id bigint references usuarios(id) on delete cascade,
  fenomeno_id bigint references fenomenos(id) on delete set null,
  card_id bigint references acompanhamentos(id) on delete set null,
  decisao text not null,
  motivo text,
  envio_id bigint,
  em timestamptz not null default now()
);
create index if not exists decisoes_em on decisoes (em);

-- A reação como a pessoa escreveu ("não me mande isso"), sem interpretar. Vira regra só depois.
create table if not exists reacoes (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  fenomeno_id bigint references fenomenos(id) on delete set null,
  texto text not null,
  em timestamptz not null default now()
);
