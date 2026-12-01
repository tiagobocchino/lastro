---
chave: LST-59
jira: https://adelecrm.atlassian.net/browse/LST-59
secao: NUC
status: feito
especialista: engenheiro-backend
---

# Bloquear o reenvio do grill e da execução da demanda (clique duplo com o servidor lento)

**Por quê:** em 01/12, com o servidor acordando no plano gratuito do Render, a demanda 26 teve o grill gravado **3 vezes** (13:37:44, 46 e 47) e foi **executada 2 vezes** (13:38:06 e 13:38:10). As requisições chegaram juntas e todas passaram pela checagem de status antes de a primeira gravar. Cada resposta do grill redesenhou a tela com um botão "rodar agentes" novo e habilitado.

## Critérios de aceite

- [x] Duas requisições simultâneas de grill ou de execução da mesma demanda: só uma roda; a outra recebe 409 com mensagem clara.
- [x] Depois que a primeira termina, uma nova tentativa é recusada pelo status (não roda de novo).
- [x] O botão "confirmar respostas" do grill fica desabilitado enquanto o pedido está em andamento, como o de "rodar agentes".
- [x] Teste com requisições simultâneas (threads) no SQLite e no Postgres.

**Limite:** a trava vale para um processo, que é o que o Render gratuito roda. Com mais de uma instância, a trava precisa ir para o banco (status `executando`, com migração).

## Entrega (01/12)

- **Servidor:** `lastro/servico.py` ganhou uma trava por demanda (empresa + id) no grill e na execução.
  - A segunda requisição simultânea recebe 409 na hora: "a demanda N já está rodando os agentes: aguarde terminar, sem clicar de novo".
  - Dentro da trava o status é relido, então quem chega depois que a primeira terminou recebe 409 pelo status ("demanda está em 'em_revisao'"). Antes, essa resposta era 400.
  - A trava é solta mesmo quando um agente quebra.
- **Portal:** o botão "confirmar respostas" do grill fica desabilitado e mostra "gravando as respostas…" enquanto espera. O "rodar agentes", que já se desabilitava, agora também ignora um segundo clique.
- **Testes:** `tests/test_reenvio.py`, com threads e uma barreira de largada e com os agentes deixados 0,4 s mais lentos para a corrida acontecer sempre.
  - 3 envios de grill simultâneos: 1 grava, os outros recebem 409.
  - 2 execuções simultâneas: 1 roda, a outra recebe 409; uma tentativa depois do fim também recebe 409.
  - Sem a trava, o teste falha como a produção (grill gravado 2 vezes).
  - O mesmo caso no Postgres, em `test_reenvio_simultaneo_no_postgres_roda_uma_vez`.
  - Suíte completa: 396 passando.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
