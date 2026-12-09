# Plano F2: telas na Vercel

Objetivo: abrir o monitor no celular, ver o que chegou, cadastrar/pausar radares e escolher
para onde o e-mail vai. Pronto quando: um serviço cadastrado pela tela aparece na rodada
seguinte do Actions e o e-mail sai para o destino escolhido na tela.

Arquitetura: Next.js (App Router, TypeScript) em `web/`, projeto Vercel `caetus-monitor`
(conta caetussystems). Lê e grava o Neon por `@neondatabase/serverless` com Server Actions.
Sem IA na interface. Entrada por senha única (`PAINEL_SENHA`) e cookie assinado
(`PAINEL_SEGREDO`); o dono é o usuário de `PAINEL_EMAIL`. Login por link no e-mail fica na F6.

## Banco
- `sql/0002_destinos.sql`: `usuarios.emails_destino text[]` (vazio = usa `email`).
- `banco.py baixar` grava `estado/_destino.json`; `enviar_email.py` usa essa lista quando existe
  (senão `AVISO_EMAIL_PARA`, como hoje).

## Telas (barra inferior com 4 destinos)
| Rota | Conteúdo |
|---|---|
| `/` Hoje | Itens dos últimos 7 dias, maiores primeiro; cartão com régua de magnitude ou selo de direção, "o que afeta você", link |
| `/radar` | Seletor Serviços / Interesses / Eventos; cartões com estado; botão fixo "Novo" |
| `/radar/novo`, `/radar/[id]` | Criar/editar: nome, endereço vigiado (serviço) ou palavras-chave e ativos (interesse), "o que me afeta", projetos, crítico, pausar |
| `/arquivo` | E-mails enviados, por data, com os itens de cada um |
| `/ajustes` | Destinos do e-mail, dia e hora da semanal, limiar e teto de alertas |
| `/entrar` | Senha |

Visual: tokens de `DESIGN-NEWSLETTER.md` §7, claro e escuro; Bricolage Grotesque / Source Sans 3 /
JetBrains Mono; ícones Lucide; checklist da skill `mobile-first-app` (alvos ≥ 48 px, ação embaixo).

## Verificação
`npm run build` sem erro; testes de `banco`/`enviar_email` verdes; capturas em 360, 390 e 1280 px
sem rolagem horizontal; deploy na Vercel e cadastro real de um serviço pela tela seguido de
`gh workflow run` mostrando o serviço novo baixado do banco.
