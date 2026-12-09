-- Cofre com todas as chaves do monitor, cada uma com a etiqueta da conta (docs/PLANO-F3C-FOCO-COFRE.md §1).
-- Ficam fora só DATABASE_URL e COFRE_CHAVE, que abrem o próprio cofre.
alter table chaves drop constraint chaves_provedor_check;
alter table chaves add constraint chaves_provedor_check check (provedor in
  ('groq', 'cerebras', 'nvidia', 'mistral', 'gemini', 'openrouter', 'xai', 'apify',
   'resend', 'cloudflare', 'vercel', 'huggingface', 'healthchecks', 'github'));
-- Etiqueta livre: a conta onde a chave foi criada (ex.: "conta-pessoal", "conta-da-empresa").
alter table chaves add column rotulo text;
-- Cloudflare precisa do ID da conta junto com o token.
alter table chaves add column conta_id text;
