-- Esquema do caetus-monitor v2 (todas as fases). Ver docs/DESIGN-NEWSLETTER.md, seção 5.
-- Toda tabela tem dono (usuario_id), mesmo usando um usuário só no começo.
-- Uma instrução por bloco terminado em ";" (a API HTTP do Neon roda uma por vez).

create table usuarios (
  id bigserial primary key,
  email text not null unique,
  nome text,
  fuso text not null default 'America/Sao_Paulo',
  semanal_dia smallint not null default 1,          -- 1 = segunda
  semanal_hora smallint not null default 7,
  alertas_por_dia smallint not null default 3,
  limiar_magnitude numeric(3,1) not null default 7,
  controle jsonb not null default '{}'::jsonb,       -- o antigo _email.json
  criado_em timestamptz not null default now()
);

create table projetos (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  nome text not null,
  descricao text,
  unique (usuario_id, nome)
);

-- servico: o que o free-tier-watch vigia (config = a entrada do servicos.yaml)
-- interesse: tema de mercado; evento: acompanhador aberto até ser encerrado
create table radares (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  tipo text not null check (tipo in ('servico', 'interesse', 'evento')),
  nome text not null,
  o_que_me_afeta text,
  palavras_chave text[] not null default '{}',
  ativos text[] not null default '{}',
  config jsonb not null default '{}'::jsonb,
  critico boolean not null default false,
  ativo boolean not null default true,
  encerrado_em timestamptz,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now(),
  unique (usuario_id, tipo, nome)
);

create table radar_projetos (
  radar_id bigint not null references radares(id) on delete cascade,
  projeto_id bigint not null references projetos(id) on delete cascade,
  primary key (radar_id, projeto_id)
);

create table fontes (
  id bigserial primary key,
  radar_id bigint not null references radares(id) on delete cascade,
  tipo text not null check (tipo in ('rss', 'gdelt', 'pagina', 'api')),
  endereco text not null,
  ativa boolean not null default true,
  ultima_leitura timestamptz,
  falhas_seguidas integer not null default 0,
  ultimo_erro text,
  unique (radar_id, tipo, endereco)
);

create table retratos (
  radar_id bigint primary key references radares(id) on delete cascade,
  dados jsonb not null,
  atualizado_em timestamptz not null default now()
);

-- Cada notícia ou mudança coletada. Só o essencial: título, link, trecho curto (limite de 1 GB).
create table itens (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  radar_id bigint references radares(id) on delete set null,
  tipo text not null check (tipo in ('mudanca', 'noticia')),
  titulo text not null,
  link text,
  fonte text,
  trecho text,
  dados jsonb not null default '{}'::jsonb,
  hash text not null,
  publicado_em timestamptz,
  coletado_em timestamptz not null default now(),
  unique (usuario_id, hash)
);

create index itens_usuario_data on itens (usuario_id, coletado_em desc);

create index itens_radar on itens (radar_id);

-- Tamanho do acontecimento, calculado sem IA (pico de volume x alcance em países).
create table medidas (
  item_id bigint primary key references itens(id) on delete cascade,
  volume_24h integer,
  media_30d numeric,
  pico numeric,
  paises integer,
  alcance text check (alcance in ('local', 'nacional', 'regional', 'global')),
  magnitude numeric(3,1),
  medido_em timestamptz not null default now()
);

create table avaliacoes (
  item_id bigint not null references itens(id) on delete cascade,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  direcao text check (direcao in ('piorou', 'melhorou', 'neutro', 'conferir')),
  setores text[] not null default '{}',
  ativos text[] not null default '{}',
  o_que_afeta text,
  urgente boolean not null default false,
  modelo text,
  avaliado_em timestamptz not null default now(),
  primary key (item_id, usuario_id)
);

create table envios (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  tipo text not null check (tipo in ('servicos', 'alerta', 'semanal', 'mensal', 'teste')),
  assunto text,
  enviado_em timestamptz not null default now()
);

create table envio_itens (
  envio_id bigint not null references envios(id) on delete cascade,
  item_id bigint not null references itens(id) on delete cascade,
  primary key (envio_id, item_id)
);

create table resumos (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  mes date not null,
  texto text not null,
  dados jsonb not null default '{}'::jsonb,
  criado_em timestamptz not null default now(),
  unique (usuario_id, mes)
);
