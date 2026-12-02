---
chave: LST-67
jira: https://adelecrm.atlassian.net/browse/LST-67
secao: NUC
status: em-revisao
especialista: engenheiro-backend
---

# CRM e vendas: clientes, contatos, funil em kanban, oportunidades e atividades

**Por quê:** grill de 01/12: segundo módulo de gestão. Cerca de 70% das pequenas empresas não têm CRM (Cetic.br 2025). **Plano:** `docs/planos/plataforma-modular.md` (fase 3). **Depende de:** LST-61 e LST-62.

## Critérios de aceite

- [x] Clientes e contatos com campos personalizados por empresa, busca e importação de planilha.
- [x] Funil em kanban com etapas configuráveis; oportunidade com valor, responsável, previsão e motivo de perda.
- [x] Atividades (ligação, reunião, tarefa) ligadas ao cliente ou à oportunidade, com prazo.
- [x] Papéis: operador vê e mexe só no que é dele; gestor vê a equipe; cota grátis no servidor (ex.: número de registros).
- [x] Os dados do CRM viram fonte para Indicadores e Análises; isolamento entre empresas e QA em 375 e 1440 px.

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

## Entrega (02/12)

- **Dados:** `lastro/crm.py` (`CrmRepo`, as mesmas consultas no SQLite e no Postgres) e a migração `0018_crm.sql`, já aplicada em produção. São 7 tabelas com RLS: o operador fica preso ao `responsavel`, admin e gestor veem a empresa, e a configuração só muda pela equipe. `crm_uso()` conta a cota da empresa inteira.
- **Cota no servidor:** 200 clientes e 100 oportunidades abertas (`modulos.py`). Reabrir uma oportunidade perdida também confere a cota. A importação grava só o que cabe e diz quantas linhas ficaram de fora.
- **API:** `/api/crm/*`. O cadastro de cliente devolve 409 para repetido, a não ser que venha "mesmo assim". Mover para Perdido exige o motivo. Importação em três passos: envio, prévia com mapeamento e confirmação.
- **Fonte e indicadores:** `lastro/crm_fonte.py`. A cada mudança grava `crm_oportunidades` e `crm_clientes` em Parquet; elas viram fontes em Análises sem gastar a cota de fontes. Os 4 indicadores prontos têm origem `crm`, são recalculados a cada mudança e contam na cota de 10.
- **Início:** as atividades vencidas e as do dia aparecem só para o responsável, e o clique abre a aba Atividades.
- **Portal:** módulo CRM e vendas com as abas Funil (kanban com arrastar e com a lista "mover para" em cada cartão; Perdido abre o diálogo de motivo), Clientes (busca, cadastro, ficha com contatos, oportunidades e atividades), Atividades, Importar e Ajustes. Ajustes, só para a equipe, tem etapas, motivos, campos e indicadores prontos.
- **Testes:** `tests/test_crm.py`, `tests/test_crm_api.py`, mais dois testes de CRM em `tests/test_postgres.py` (interface igual nos dois bancos; RLS do operador e de outra empresa). A suíte toda passa: 470 testes, 4 pulados.
- **QA:** 375 e 1440 px nas 6 telas, para admin, gestora e operador. Sem rolagem horizontal da página (o kanban rola dentro dele mesmo), axe WCAG A/AA sem violações e console sem erros. Os fluxos de perda com motivo, ganho, nova oportunidade, indicador ativado e importação de 4 linhas (2 entram, 1 repetida, 1 sem nome) foram conferidos. Capturas em `docs/ux/capturas/crm-lst67/`.
- **Para o Tiago testar:** ligue "CRM e vendas" em Configurações → Módulos; ele começa desligado.
