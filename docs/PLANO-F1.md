# Plano F1: o monitor passa a usar o Neon

Objetivo: o e-mail semanal de serviços sai igual hoje, mas lendo a lista de serviços e os
retratos do Neon e guardando cada mudança no banco (base do arquivo, da tela e do MCP).

Arquitetura: o miolo (`watch.py`, `enviar_email.py`) continua lendo e gravando arquivos na
pasta `estado/`. O banco entra nas duas pontas do workflow: `banco.py baixar` enche
`estado/` a partir do Neon antes da checagem; `banco.py subir` grava retratos, controle e
mudanças no Neon **depois** do e-mail (regra de ouro 2). A branch `estado/free-tier-watch`
continua como reserva durante a F1.

Restrições: só biblioteca padrão do Python (o runner não faz `pip install`). O Neon é
acessado pela API SQL por HTTP (`POST https://<host>/sql`, cabeçalho
`Neon-Connection-String`), que aceita uma consulta com parâmetros ou um lote numa
transação. Uma instrução por consulta: a migração é dividida em instruções.

## Arquivos

| Arquivo | Papel |
|---|---|
| `free-tier-watch/neon.py` | Cliente HTTP do Neon: `consultar(sql, params)` e `lote([(sql, params)])` |
| `sql/0001_inicial.sql` | Esquema completo (todas as fases) |
| `free-tier-watch/banco.py` | `migrar`, `importar-servicos`, `baixar`, `subir` |
| `free-tier-watch/test_banco.py` | Testes sem rede (cliente falso que registra as consultas) |
| `free-tier-watch/watch.py` | Aceita `FREE_TIER_WATCH_REGISTRO` apontando para um `.json` |
| `.github/workflows/free-tier-watch.yml` | Passos `baixar` (antes) e `subir` (depois do e-mail) |

## Tarefas

1. `neon.py` + testes: monta URL `https://<host>/sql`, manda parâmetros, devolve `rows`;
   erro HTTP vira `ErroNeon` com a mensagem do servidor, nunca com a conexão.
2. `sql/0001_inicial.sql` e `banco.py migrar`: tabela `schema_migracoes`; aplica cada
   arquivo `sql/NNNN_*.sql` ainda não aplicado, num lote só (transação).
3. `banco.py importar-servicos`: cria o usuário dono (`AVISO_EMAIL_PARA`), os projetos e um
   radar `servico` por entrada do `servicos.yaml` (upsert por nome; config = a entrada inteira).
4. `banco.py baixar --dir estado`: grava `registro.json` (radares de serviço ativos),
   `<nome>.json` (retratos) e `_email.json` (controle do usuário). `watch.py` lê o registro
   de `FREE_TIER_WATCH_REGISTRO` quando definido.
5. `banco.py subir --dir estado --resultado resultado.json`: upsert dos retratos; controle;
   um item `mudanca` por serviço que mudou (hash = nome + mudanças + semana, sem repetir);
   se `_email.json` registra envio novo, cria `envios` e liga os itens.
6. Workflow: `DATABASE_URL` como secret; `baixar` depois de restaurar a branch (banco vence);
   `subir` depois do commit da branch. Falha do banco não derruba o e-mail.
7. Rodar `migrar` + `importar-servicos` contra o Neon; rodar `baixar`/`check --seco` local
   e conferir que a lista é a mesma do yaml.
8. Atualizar `README.md` e `docs/COMO_FUNCIONA.md`.

Pronto quando: testes verdes, banco com os 12 serviços, e uma rodada do workflow com
`DATABASE_URL` cadastrado termina verde gravando retratos no Neon.
