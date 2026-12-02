---
chave: LST-60
jira: https://adelecrm.atlassian.net/browse/LST-60
secao: INT
status: feito
especialista: engenheiro-de-dados
---

# Tirar o nome do cliente do produto: empresa de teste, robô, simulador e documentos com nomes neutros

**Por quê:** pedido do Tiago (01/12): não usar o nome do cliente em lugar nenhum. A empresa de teste já tinha dados 100% sintéticos, mas o nome aparecia no portal, no robô, no simulador e nos documentos.

## Critérios de aceite

- [x] Empresa de teste em produção renomeada para "Empresa Exemplo (dados simulados)"; robô com e-mail `robo@exemplo.lastro` (mesma senha).
- [x] O portal mostra o nome da empresa, não o identificador interno; a planilha Google do BI ganha o título com o nome da empresa.
- [x] Simulador, comando, testes, documentos e notas da Caixa sem o nome do cliente (`lastro/simulados/vendas.py`, `lastro simular-vendas`); o tipo de venda com o nome do cliente vira "INTERNO".
- [x] Roteiros da etapa final sem o nome do cliente.
- [x] Suíte de testes verde.

**Fora do escopo:** o identificador interno da empresa (`gimi-teste`), que amarra pastas no Storage, segredos no Vault e o disco do Render. Trocá-lo é uma migração à parte. O histórico dos cards antigos também fica como está.

## Entrega (01/12)

- **Produção (Supabase):** numa transação, a empresa passou a se chamar "Empresa Exemplo (dados simulados)" e o robô, `robo@exemplo.lastro` (mesma senha). Nenhuma tabela depende do e-mail do usuário.
- **Portal:** o login devolve `empresa` (nome de exibição), e o cabeçalho e a tela da conta mostram esse nome, não o identificador interno.
- **Planilha Google:** o título passa a ser "Lastro · BI · <nome da empresa>" e é atualizado também na planilha que já existe, no próximo envio.
- **Código e documentos:**
  - `lastro/simulados/vendas.py`, com o comando `lastro simular-vendas`;
  - testes `test_base_simulada.py` e `test_avaliacao_simulada.py`;
  - `docs/testes/agentes-base-simulada.md`, `docs/planos/relatorios-empresa-exemplo.md` e `docs/memory/empresa-exemplo-nomes-no-banco.md`;
  - o tipo de venda com o nome do cliente virou "INTERNO", e as notas da Caixa falam em "API real de um cliente".
  - busca pelo nome do cliente fora de `shared-docs/` (histórico dos cards): **0 resultados**.
- **Roteiros:** `docs/roteiros/etapa-final-gratis.md` usa a empresa de exemplo e diz como entrar.
- **Testes:** título da planilha e nome da empresa no login, novos; suíte completa com Postgres local: 398 passando.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
