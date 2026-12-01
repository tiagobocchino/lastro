---
chave: LST-60
jira: https://adelecrm.atlassian.net/browse/LST-60
secao: INT
status: em-andamento
especialista: engenheiro-de-dados
---

# Tirar o nome GIMI do produto: empresa de teste, robô, simulador e documentos com nomes neutros

**Por quê:** pedido do Tiago (01/12): não usar o nome do cliente GIMI em lugar nenhum. A empresa de teste já tinha dados 100% sintéticos, mas o nome aparecia no portal, no robô, no simulador e nos documentos.

## Critérios de aceite

- [ ] Empresa de teste em produção renomeada para "Empresa Exemplo (dados simulados)"; robô com e-mail `robo@exemplo.lastro` (mesma senha).
- [ ] O portal mostra o nome da empresa, não o identificador interno; a planilha Google do BI ganha o título com o nome da empresa.
- [ ] Simulador, comando, testes, documentos e notas da Caixa sem o nome GIMI (`lastro/simulados/vendas.py`, `lastro simular-vendas`); o tipo de venda "GIMI" vira "INTERNO".
- [ ] Roteiros da etapa final sem GIMI.
- [ ] Suíte de testes verde.

**Fora do escopo:** o identificador interno da empresa (`gimi-teste`), que amarra pastas no Storage, segredos no Vault e o disco do Render. Trocá-lo é uma migração à parte. O histórico dos cards antigos também fica como está.
