---
chave: LST-59
jira: https://adelecrm.atlassian.net/browse/LST-59
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Bloquear o reenvio do grill e da execução da demanda (clique duplo com o servidor lento)

**Por quê:** em 01/12, com o servidor acordando no plano gratuito do Render, a demanda 26 teve o grill gravado **3 vezes** (13:37:44, 46 e 47) e foi **executada 2 vezes** (13:38:06 e 13:38:10). As requisições chegaram juntas e todas passaram pela checagem de status antes de a primeira gravar. Cada resposta do grill redesenhou a tela com um botão "rodar agentes" novo e habilitado.

## Critérios de aceite

- [ ] Duas requisições simultâneas de grill ou de execução da mesma demanda: só uma roda; a outra recebe 409 com mensagem clara.
- [ ] Depois que a primeira termina, uma nova tentativa é recusada pelo status (não roda de novo).
- [ ] O botão "confirmar respostas" do grill fica desabilitado enquanto o pedido está em andamento, como o de "rodar agentes".
- [ ] Teste com requisições simultâneas (threads) no SQLite e no Postgres.

**Limite:** a trava vale para um processo, que é o que o Render gratuito roda. Com mais de uma instância, a trava precisa ir para o banco (status `executando`, com migração).
