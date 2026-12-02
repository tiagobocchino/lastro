---
chave: LST-68
jira: https://adelecrm.atlassian.net/browse/LST-68
secao: NUC
status: em-revisao
especialista: engenheiro-backend
---

# Tarefas e ações: responsável, prazo, origem (manual ou alerta) e lembretes

**Por quê:** grill de 01/12: terceiro módulo. O número só vale se virar ação (pesquisa, P2). **Plano:** `docs/planos/plataforma-modular.md` (fase 4). **Depende de:** LST-61 e LST-64.

## Critérios de aceite

- [x] Tarefa com título, responsável, prazo, situação e origem: manual, alerta de indicador, CRM ou análise (com link para a origem).
- [x] De um alerta, "criar ação" abre a tarefa já preenchida.
- [x] Listas "minhas tarefas", "da equipe" (gestor) e "atrasadas"; as atrasadas aparecem na tela inicial e no resumo por e-mail.
- [x] Papéis e cota grátis no servidor; isolamento entre empresas.
- [x] QA em 375 e 1440 px.

## Grill (02/12, respondido pelo Tiago)

| Pergunta | Decisão |
|---|---|
| Cota grátis (no servidor) | 300 tarefas abertas por empresa. Feitas e canceladas não contam. |
| Quem cria e para quem | Admin e gestor criam para qualquer pessoa da empresa. Operador e analista criam só para si. Leitor recebe e muda a situação só das suas. |
| Situações | A fazer, fazendo, feita e cancelada. "Atrasada" não é situação: sai do prazo. A cancelada sai das listas e fica no histórico. |
| Atividades do CRM | Continuam no CRM. A tarefa pode ter origem CRM, com link para o cliente ou a oportunidade. "Minhas tarefas" lista só tarefas; o Início mostra as duas. |
| Lembretes | Início, resumo diário por e-mail (LST-66) e um e-mail na véspera do prazo. O e-mail da véspera junta num só as tarefas da pessoa que vencem amanhã, respeita a preferência de alertas e a cota diária do Brevo. |
| "Criar ação" de um alerta | Formulário preenchido: título "Agir sobre: <indicador>", prazo em 7 dias, responsável é quem clicou, link para o indicador. Tudo editável antes de salvar. |
| Origens com link | Manual, alerta de indicador, análise aprovada, cliente ou oportunidade do CRM. |
| Recorrência | Entra agora: semanal e mensal. Ao concluir, a próxima ocorrência nasce com o novo prazo. |

## Entrega (02/12)

- **Dados:** `lastro/tarefas.py` (`TarefasRepo`, o mesmo código no SQLite e no Postgres) e a migração `0019_tarefas.sql`, já aplicada em produção. A RLS deixa a equipe (admin e gestor) ver tudo e os demais só o que está no nome deles. Ninguém apaga tarefa, e `tarefas_uso()` conta a cota da empresa inteira.
- **Regras do grill no servidor:** cota de 300 abertas, que também vale ao reabrir uma tarefa. A equipe atribui para qualquer pessoa; operador e analista criam só para si; o leitor só muda a situação das suas. As situações são a fazer, fazendo, feita e cancelada. Na recorrência semanal ou mensal, ao concluir, nasce a próxima (31/01 vira 28/02).
- **Criar ação:** botão no alerta do indicador (no Início e no cartão do indicador), na análise aprovada, na ficha do cliente e em cada oportunidade do CRM. O formulário abre preenchido: título, prazo em 7 dias, quem clicou como responsável, o texto do alerta e o link. O servidor confere se a origem existe e se a pessoa a enxerga.
- **Listas:** Minhas, Da equipe (só a equipe), Atrasadas e Concluídas. O link de origem leva de volta ao indicador, à análise ou ao cliente.
- **Lembretes:** no Início aparecem as atrasadas e as do dia. O resumo por e-mail inclui as atrasadas da pessoa e sai mesmo se a empresa não tiver indicador. O lembrete da véspera é um e-mail por pessoa a partir das 18h, sem repetir; respeita a preferência de alertas e a cota da Brevo.
- **Correção encontrada no QA:** a análise não dá mais erro no console quando a pessoa sai da tela antes de o painel terminar de carregar.
- **Testes:** `tests/test_tarefas.py`, `tests/test_tarefas_api.py` e 2 testes em `tests/test_postgres.py` (interface igual nos dois bancos; RLS de dono, sem DELETE, outra empresa). A suíte toda passa: 481 testes, 4 pulados.
- **QA:** 375 e 1440 px, com admin, operador e leitor. Sem rolagem horizontal, axe WCAG A/AA sem violações e console sem erros. Fluxos conferidos: criar ação do Início, concluir recorrente, editar, link de origem, criar ação do CRM e da análise. Capturas em `docs/ux/capturas/tarefas-lst68/`.
- **Para o Tiago testar:** ligue "Tarefas" em Configurações → Módulos; ele começa desligado. Os lembretes por e-mail dependem da `BREVO_API_KEY` no Render (LST-66).
