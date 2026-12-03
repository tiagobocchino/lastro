---
name: filtro-que-a-pergunta-cita
description: Quando a pergunta cita um valor de uma coluna categórica ('contratos fechados'), a resposta precisa desse filtro; sem ele o total soma todos os status
type: metodo
tags: [filtro, pergunta, status, categoria, recorte, fechado, total errado, grill, sugestão]
---

# O problema

- A pergunta "Quanto cada vendedor vendeu nos contratos fechados?" saiu com filtro "nenhum" ao aceitar as sugestões.
- O total (14.030.477,92) somou todos os status, e nada avisou.
- A palavra "fechados" estava na pergunta, mas o filtro só existe se alguém o ligar a um valor da coluna `status`.

# O que o agente faz

- O Explorador guarda os valores das colunas categóricas com até 30 categorias.
- Se a pergunta cita um desses valores (com ou sem plural, caixa ou acento), o grill sugere o filtro, por exemplo `status = 'Fechado'`.
- Sem valor citado, a sugestão continua "nenhum".
- O agente mostra o filtro na resposta. Se o valor citado bate em mais de uma coluna, ou em mais de um valor, ele pergunta em vez de escolher.
- Qual status conta como "fechado" é regra do cliente (ADR 0011): o agente sugere, o cliente confirma.

# Exemplo

- Pergunta: "vendas dos contratos fechados por vendedor".
- Coluna `status` com Fechado, Aberto, Cancelado.
- Sugestão do grill: `status = 'Fechado'`. Conferência: o total do painel é igual à soma direta só dos fechados no arquivo de origem (LST-27).
