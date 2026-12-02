---
chave: LST-68
jira: https://adelecrm.atlassian.net/browse/LST-68
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# Tarefas e ações: responsável, prazo, origem (manual ou alerta) e lembretes

**Por quê:** grill de 01/12: terceiro módulo. O número só vale se virar ação (pesquisa, P2). **Plano:** `docs/planos/plataforma-modular.md` (fase 4). **Depende de:** LST-61 e LST-64.

## Critérios de aceite

- [ ] Tarefa com título, responsável, prazo, situação e origem: manual, alerta de indicador, CRM ou análise (com link para a origem).
- [ ] De um alerta, "criar ação" abre a tarefa já preenchida.
- [ ] Listas "minhas tarefas", "da equipe" (gestor) e "atrasadas"; as atrasadas aparecem na tela inicial e no resumo por e-mail.
- [ ] Papéis e cota grátis no servidor; isolamento entre empresas.
- [ ] QA em 375 e 1440 px.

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
