---
chave: LST-67
jira: https://adelecrm.atlassian.net/browse/LST-67
secao: NUC
status: em-andamento
especialista: engenheiro-backend
---

# CRM e vendas: clientes, contatos, funil em kanban, oportunidades e atividades

**Por quê:** grill de 01/12: segundo módulo de gestão. Cerca de 70% das pequenas empresas não têm CRM (Cetic.br 2025). **Plano:** `docs/planos/plataforma-modular.md` (fase 3). **Depende de:** LST-61 e LST-62.

## Critérios de aceite

- [ ] Clientes e contatos com campos personalizados por empresa, busca e importação de planilha.
- [ ] Funil em kanban com etapas configuráveis; oportunidade com valor, responsável, previsão e motivo de perda.
- [ ] Atividades (ligação, reunião, tarefa) ligadas ao cliente ou à oportunidade, com prazo.
- [ ] Papéis: operador vê e mexe só no que é dele; gestor vê a equipe; cota grátis no servidor (ex.: número de registros).
- [ ] Os dados do CRM viram fonte para Indicadores e Análises; isolamento entre empresas e QA em 375 e 1440 px.

## Grill (02/12, respondido pelo Tiago)

| Pergunta | Decisão |
|---|---|
| Etapas iniciais do funil | Novo → Qualificado → Proposta → Negociação, mais as colunas finais Ganho e Perdido. Admin e gestor renomeiam, reordenam e criam etapas. |
| Cota grátis (no servidor) | 200 clientes e 100 oportunidades abertas. Contatos e atividades não contam. Acima disso o cadastro para e o admin vê o aviso; nada é cobrado. |
| O que o operador vê | Só os clientes e as oportunidades em que é o responsável. Gestor e admin veem a equipe. |
| Importação de clientes | CSV ou Excel. O Lastro propõe o mapeamento das colunas e mostra uma prévia antes de gravar; repetidos (pelo documento ou e-mail) são avisados. |
| Campos personalizados | Texto, número, data e lista, até 10 por empresa, criados por admin ou gestor. |
| Motivo de perda | Lista editável (Preço, Concorrente, Sem resposta, Sem orçamento, Outro) mais uma observação. |
| Atividade vencida | Aparece em "Precisa da sua atenção" no Início do responsável, junto com as do dia. Não vira e-mail. |
| Indicadores | Quatro prontos, ativados com um clique: valor ganho no mês, valor em aberto no funil, taxa de conversão (ganhas ÷ fechadas) e novos clientes no mês. Contam na cota de 10. O CRM também vira fonte em Análises. |
