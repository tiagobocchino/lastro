---
chave: LST-65
jira: https://adelecrm.atlassian.net/browse/LST-65
secao: NUC
status: em-andamento
especialista: engenheiro-de-dados
---

# Modelos do setor comércio e serviços e tela de configuração livre com aviso de risco

**Por quê:** grill de 01/12: modelos prontos por setor, começando por comércio e serviços; quem não quiser modelo configura sozinho, com aviso de risco. **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-64.

## Critérios de aceite

- [ ] Biblioteca de modelos do setor comércio e serviços: indicadores (faturamento, ticket médio, novos clientes, conversão, inadimplência, contas a pagar da semana) com as colunas que cada um precisa.
- [ ] Ao conectar uma fonte, o Lastro propõe os modelos que cabem; o grill só confirma as regras (ADR 0011).
- [ ] Tela de configuração livre: o cliente monta o indicador sozinho, com aviso explícito de que fica por conta e risco dele e pode comprometer integrações; o aceite fica no rastro.
- [ ] Testes: os modelos rodam na base simulada e na planilha de exemplo com os totais conferidos.
