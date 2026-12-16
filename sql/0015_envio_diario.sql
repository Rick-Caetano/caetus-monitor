-- E-mail diário curto (diario.py, decisão do dono em 16/12/2026): tipo próprio, um por dia.
alter table envios drop constraint envios_tipo_check;
alter table envios add constraint envios_tipo_check
  check (tipo in ('servicos', 'alerta', 'analise', 'semanal', 'mensal', 'teste', 'diario'));
