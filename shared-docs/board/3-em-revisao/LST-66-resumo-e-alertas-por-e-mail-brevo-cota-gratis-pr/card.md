---
chave: LST-66
jira: https://adelecrm.atlassian.net/browse/LST-66
secao: OPS
status: em-revisao
especialista: engenheiro-backend
---

# Resumo e alertas por e-mail (Brevo, cota grátis, preferências por usuário)

**Por quê:** o dono precisa receber os números sem abrir o app (pesquisa, P1). Grill de 01/12: Brevo no plano gratuito (300/dia); acima da cota o envio para, nunca cobra. **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-64.

## Critérios de aceite

- [x] Envio pela API da Brevo com a chave só no Render (o Tiago cria a conta); sem a chave, o resumo aparece só no portal.
- [x] Resumo diário ou semanal e alerta imediato, com preferência por usuário (receber ou não, frequência) e link para descadastrar.
- [x] Contador de envios por dia no servidor: perto da cota, para de enviar e avisa na tela inicial, sem custo.
- [x] E-mail com a marca, legível no celular, sem dado sensível além dos números da própria empresa.
- [x] Testes com a Brevo simulada (envio, cota, descadastro e isolamento entre empresas).

## Grill (01/12, respondido pelo Tiago)

| Pergunta | Decisão |
|---|---|
| Horário do resumo (Brasília) | Diário às 18h; semanal na sexta às 18h. Alertas saem na hora em que a carga recalcula. |
| Quem recebe por padrão | Admin e gestor: resumo semanal e alertas. Os outros papéis começam desligados e ligam se quiserem. |
| Cota da Brevo (300/dia, da conta do Lastro) | Resumos até 250 no dia; alertas até 290; depois nada sai e o admin vê o aviso na tela inicial. |
| Remetente | lixumlabs@gmail.com (validado na Brevo pelo Tiago). |

## Entrega (01/12)

- `lastro/emails.py`: Brevo pela API (`BREVO_API_KEY` só no Render; sem ela nada sai e o resumo fica em Minha conta), resumo diário 18h ou semanal sexta 18h (Brasília), alerta quando surge no último cálculo (não repete o que continua), descadastro por link assinado com confirmação e `List-Unsubscribe` de um clique.
- Cota global no servidor (`interno.envios_email`): resumos param em 250 no dia, alertas em 290; o admin da empresa afetada vê o aviso no início. Falha da Brevo não gasta cota.
- Preferência por usuário (`preferencias_email`, RLS: cada um só a própria); quem sai da equipe é desligado. Migração 0017 aplicada no Supabase de produção.
- E-mail sem dado sensível: só número agregado, rótulo do período e meta; texto de erro de cálculo não vai.
- Testes: `tests/test_emails.py` (16, Brevo simulada: envio, horários, cota, descadastro, isolamento, falha) e 2 no Postgres (mesma interface e RLS). Suíte completa: 452 passaram.
- QA 375 e 1440 px: sem rolagem horizontal, axe sem violação, sem erro de console. Capturas em `docs/ux/capturas/emails-lst66/`.
- Para ligar: `docs/infra/render-passo-a-passo.md`, passo 4b (conta Brevo, remetente validado, chave no Render).
