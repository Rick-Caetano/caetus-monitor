-- Contas onde as chaves são criadas (Google, Outlook...). Criadas uma vez na tela de chaves e
-- escolhidas por lista em cada chave; chaves.rotulo guarda o nome.
create table if not exists contas (
  nome text primary key check (length(nome) between 1 and 60),
  criado_em timestamptz not null default now()
);
insert into contas (nome) select distinct rotulo from chaves where rotulo is not null on conflict do nothing;
