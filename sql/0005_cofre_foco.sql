-- Cofre de chaves, modo foco e fontes pagas (docs/PLANO-F3C-FOCO-COFRE.md).

create extension if not exists pgcrypto;

-- Chaves de IA e de fontes (Apify), cifradas com a senha-mestra COFRE_CHAVE, que fica só na
-- Vercel e no GitHub. O banco guarda o segredo cifrado, os 4 últimos caracteres para a tela e a
-- impressão (sha256) para não cadastrar a mesma chave duas vezes.
create table chaves (
  id bigserial primary key,
  provedor text not null check (provedor in
    ('groq', 'cerebras', 'nvidia', 'mistral', 'gemini', 'openrouter', 'xai', 'apify')),
  segredo bytea not null,
  final text not null,
  impressao bytea not null unique,
  modelo text,
  ativo boolean not null default true,
  criado_em timestamptz not null default now(),
  ultimo_ok_em timestamptz,
  ultimo_erro_em timestamptz,
  ultimo_erro text,
  falhas int not null default 0
);

-- Modo foco: depois de confirmado, a IA destrincha o fenômeno por até 48 h.
alter table fenomenos
  add column foco_ate timestamptz,
  add column foco_rodadas int not null default 0,
  add column foco_sem_novidade int not null default 0,
  add column analise jsonb,
  add column analise_em timestamptz,
  add column completo_avisado_em timestamptz;

-- Última execução de fontes que não rodam a cada rodada (Apify, 1 vez por dia).
create table execucoes (
  fonte text primary key,
  ultima_em timestamptz not null default now(),
  relato text
);
