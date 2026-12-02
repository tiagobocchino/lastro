---
chave: LST-69
jira: https://adelecrm.atlassian.net/browse/LST-69
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Financeiro: contas a pagar e receber, fluxo de caixa, categorias e fechamento do mês

**Por quê:** grill de 01/12: quarto módulo. Cerca de 65% das PMEs controlam o financeiro em planilha (pesquisa, fonte secundária). **Plano:** `docs/planos/plataforma-modular.md` (fase 5). **Depende de:** LST-61, LST-62 e LST-64.

## Critérios de aceite

- [ ] Contas a pagar e a receber (vencimento, valor, categoria, cliente ou fornecedor, situação), com importação de planilha.
- [ ] Fluxo de caixa previsto e realizado por semana e por mês, com saldo projetado.
- [ ] Categorias configuráveis e DRE gerencial simples; fechamento do mês com comparação com o anterior e lista de pendências.
- [ ] Quem já tem ERP (Omie, Conta Azul, Bling) vê os mesmos números lidos do ERP, sem digitar de novo (só leitura, ADR 0002).
- [ ] Papéis (financeiro vê, operador não), cota grátis, isolamento entre empresas e QA em 375 e 1440 px.
