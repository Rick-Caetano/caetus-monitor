-- Sinais do Apify (1 leitura por dia) ficam guardados para as rodadas de 2 h do mesmo dia.
alter table execucoes add column dados jsonb;
