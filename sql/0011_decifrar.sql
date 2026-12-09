-- Uma chave cifrada com outra senha-mestra devolve nulo em vez de erro: sozinha, ela derrubava a
-- consulta inteira e a rodada ficava sem nenhuma chave (24/10, cron-job.org salvo com a senha antiga).
create or replace function decifrar(segredo bytea, senha text) returns text
language plpgsql immutable as $$
begin
  return pgp_sym_decrypt(segredo, senha);
exception when others then
  return null;
end $$;
