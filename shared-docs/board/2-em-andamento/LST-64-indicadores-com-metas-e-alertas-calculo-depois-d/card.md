---
chave: LST-64
jira: https://adelecrm.atlassian.net/browse/LST-64
secao: NUC
status: em-andamento
especialista: engenheiro-de-dados
---

# Indicadores com metas e alertas: cálculo depois de cada carga, histórico e tela

**Por quê:** é o que faz o dono abrir o app todo dia (pesquisa, P1). **Plano:** `docs/planos/plataforma-modular.md` (fase 2). **Depende de:** LST-61.

## Critérios de aceite

- [ ] Indicador = medida aprovada (de uma análise ou de um modelo) + período + meta opcional, guardado por empresa com RLS.
- [ ] O valor é recalculado depois de cada carga agendada e guardado em histórico (não recalcula o passado).
- [ ] Alerta quando o indicador sai da faixa (abaixo da meta, queda contra o período anterior); o alerta aparece na tela inicial.
- [ ] Tela de indicadores: cartão com valor, meta, variação e minigráfico; clique abre a prova (de onde vem o número).
- [ ] Testes do cálculo contra SQL direto e do isolamento entre empresas.
