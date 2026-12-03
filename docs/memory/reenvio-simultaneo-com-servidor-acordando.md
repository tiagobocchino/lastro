---
type: armadilha
description: "Render grátis acordando junta cliques repetidos: todos passam pela checagem de status antes de a primeira gravar; trave por recurso e releia o status dentro da trava"
---

# Reenvio simultâneo com o servidor acordando

**Regra:** toda ação de POST que muda o status (grill, execução e afins) leva uma trava por recurso (empresa + id) em `lastro/servico.py`. **Releia o status dentro da trava** e responda 409 a quem chegar em segundo. No portal, o botão fica desabilitado e ignora o segundo clique enquanto o pedido está em andamento.

**Why:** em 01/12 (LST-59), com o Render acordando, a demanda 26 teve o grill gravado 3 vezes e foi executada 2 vezes em 4 s. As requisições chegaram juntas e todas leram o status antigo. Cada resposta do grill redesenhou a tela com um botão "rodar agentes" novo e habilitado. Um checar-e-depois-gravar sem trava não protege nada quando o servidor solta as requisições acumuladas de uma vez.

**How to apply:**
- O teste de corrida usa threads com uma barreira de largada e deixa o agente ~0,4 s mais lento para a corrida acontecer sempre (`tests/test_reenvio.py`). Rode-o também no Postgres. Sem a trava, o teste precisa falhar como a produção falhou.
- A trava é solta num `finally`, mesmo quando o agente quebra.
- **Limite:** a trava vale para um processo, que é o que o Render grátis roda. Com mais de uma instância ou mais de um worker, ela tem que ir para o banco (status `executando`, com migração).
