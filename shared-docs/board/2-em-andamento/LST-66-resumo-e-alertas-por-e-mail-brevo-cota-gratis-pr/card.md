---
chave: LST-66
jira: https://adelecrm.atlassian.net/browse/LST-66
secao: OPS
status: em-andamento
especialista: engenheiro-backend
---

# Resumo e alertas por e-mail (Brevo, cota grátis, preferências por usuário)

**Por quê:** o dono precisa receber os números sem abrir o app (pesquisa, P1). Grill de 01/12: Brevo no plano gratuito (300/dia); acima da cota o envio para, nunca cobra. **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-64.

## Critérios de aceite

- [ ] Envio pela API da Brevo com a chave só no Render (o Tiago cria a conta); sem a chave, o resumo aparece só no portal.
- [ ] Resumo diário ou semanal e alerta imediato, com preferência por usuário (receber ou não, frequência) e link para descadastrar.
- [ ] Contador de envios por dia no servidor: perto da cota, para de enviar e avisa na tela inicial, sem custo.
- [ ] E-mail com a marca, legível no celular, sem dado sensível além dos números da própria empresa.
- [ ] Testes com a Brevo simulada (envio, cota, descadastro e isolamento entre empresas).
