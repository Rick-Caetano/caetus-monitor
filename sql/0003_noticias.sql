-- Artigos brutos dos radares de interesse e evento (docs/PLANO-F3.md). Servem para contar o
-- volume e agrupar manchetes em assuntos; o assunto vira item. Apagados com 40 dias.
create table artigos (
  radar_id bigint not null references radares(id) on delete cascade,
  hash text not null,
  titulo text not null,
  link text not null,
  veiculo text,
  pais text,
  publicado_em timestamptz,
  coletado_em timestamptz not null default now(),
  primary key (radar_id, hash)
);

create index artigos_radar_data on artigos (radar_id, coletado_em desc);
