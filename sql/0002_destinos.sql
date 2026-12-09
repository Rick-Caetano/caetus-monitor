-- Para onde o e-mail vai, escolhido na tela de Ajustes. Vazio = usa o e-mail do usuário
-- (no workflow, o secret AVISO_EMAIL_PARA).
alter table usuarios add column emails_destino text[] not null default '{}';
