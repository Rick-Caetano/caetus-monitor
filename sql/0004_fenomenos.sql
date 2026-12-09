-- Fenômenos e cards "Meus negócios" (docs/PLANO-F3B-FENOMENOS.md).

-- O que a pessoa tem ou acompanha. A IA usa a descrição e "do que depende" para ligar cada
-- fenômeno ao card certo.
create table acompanhamentos (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  tipo text not null check (tipo in ('negocio', 'investimento', 'interesse')),
  nome text not null,
  descricao text,
  mercado text not null default 'BR' check (mercado in ('BR', 'US', 'global')),
  dependencias text,
  radar_id bigint references radares(id) on delete set null,
  ativo boolean not null default true,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now(),
  unique (usuario_id, nome)
);

-- Acontecimento grande (ou candidato). Descartado fica guardado para não voltar à IA.
create table fenomenos (
  id bigserial primary key,
  usuario_id bigint not null references usuarios(id) on delete cascade,
  titulo text not null,
  categoria text not null check (categoria in ('guerra', 'catastrofe', 'economia', 'tecnologia', 'outro')),
  estado text not null check (estado in ('verificando', 'fenomeno', 'descartado')),
  motivo text,
  resumo text,
  cadeia text,
  efeitos jsonb not null default '[]'::jsonb,
  forca numeric(3,1) not null default 0,
  links jsonb not null default '[]'::jsonb,
  primeiro_em timestamptz not null default now(),
  ultimo_sinal_em timestamptz not null default now(),
  confirmado_em timestamptz,
  avisado_em timestamptz,
  atualizado_em timestamptz not null default now()
);

create index fenomenos_usuario_estado on fenomenos (usuario_id, estado, ultimo_sinal_em desc);

-- Cada evidência de atenção, por dia: "Google Trends BR: 200 mil+ buscas".
create table fenomeno_sinais (
  fenomeno_id bigint not null references fenomenos(id) on delete cascade,
  fonte text not null,
  termo text not null,
  dia date not null,
  pontos smallint not null,
  valor numeric,
  rotulo text not null,
  link text,
  visto_em timestamptz not null default now(),
  primary key (fenomeno_id, fonte, termo, dia)
);

create index fenomeno_sinais_termo on fenomeno_sinais (termo);

create table envio_fenomenos (
  envio_id bigint not null references envios(id) on delete cascade,
  fenomeno_id bigint not null references fenomenos(id) on delete cascade,
  primary key (envio_id, fenomeno_id)
);
