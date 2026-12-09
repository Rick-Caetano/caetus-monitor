-- Kilo (gateway de IA, só modelos grátis) e cron-job.org (quem dispara as rodadas) no cofre.
alter table chaves drop constraint chaves_provedor_check;
alter table chaves add constraint chaves_provedor_check check (provedor in
  ('groq', 'cerebras', 'nvidia', 'mistral', 'gemini', 'openrouter', 'xai', 'kilo', 'apify',
   'resend', 'cloudflare', 'vercel', 'huggingface', 'healthchecks', 'github', 'cronjob'));
