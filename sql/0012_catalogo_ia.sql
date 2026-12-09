-- Catálogo de provedores de IA com plano grátis, mantido pelo monitor e lido pelos outros projetos
-- (~/.ai-agents/catalogo-ia.json, /api/catalogo-ia e a ferramenta catalogo_ia do MCP).
-- É de todos os projetos, não de um usuário. Provedor novo entra como candidato e só vira
-- aprovado com o OK do dono no painel (tela IA).
create table if not exists provedores_ia (
  id text primary key check (id ~ '^[a-z0-9-]{1,40}$'),
  nome text not null,
  estado text not null default 'candidato' check (estado in ('candidato', 'aprovado', 'recusado')),
  gratis text not null default 'nao_confirmado'
    check (gratis in ('sim', 'limitado', 'credito_inicial', 'nao', 'encerrado', 'nao_confirmado')),
  dados jsonb not null default '{}'::jsonb,
  origem text,
  conferido_em timestamptz,
  decidido_em timestamptz,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);

-- Modelos vistos na lista de cada provedor; saiu_em marca quando sumiu da lista.
create table if not exists modelos_ia (
  provedor_id text not null references provedores_ia(id) on delete cascade,
  modelo text not null,
  gratis boolean,
  visto_primeiro_em timestamptz not null default now(),
  visto_ultimo_em timestamptz not null default now(),
  saiu_em timestamptz,
  primary key (provedor_id, modelo)
);

-- O que mudou, para o painel e o e-mail semanal (avisado_em preenchido depois de ir no e-mail).
create table if not exists mudancas_ia (
  id bigserial primary key,
  provedor_id text not null references provedores_ia(id) on delete cascade,
  tipo text not null check (tipo in ('provedor_novo', 'modelo_entrou', 'modelo_saiu', 'gratis_mudou', 'politica_mudou')),
  detalhe text not null,
  em timestamptz not null default now(),
  avisado_em timestamptz
);
create index if not exists mudancas_ia_em on mudancas_ia (em desc);
