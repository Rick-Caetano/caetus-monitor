-- E-mail de "análise completa" no fim do modo foco (docs/PLANO-F3C-FOCO-COFRE.md §3).
-- Tipo próprio: não conta no limite diário de alertas.
alter table envios drop constraint envios_tipo_check;
alter table envios add constraint envios_tipo_check check (tipo in ('servicos', 'alerta', 'analise', 'semanal', 'mensal', 'teste'));
