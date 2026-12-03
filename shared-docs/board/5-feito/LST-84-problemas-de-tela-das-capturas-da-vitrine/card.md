---
chave: LST-84
jira: https://adelecrm.atlassian.net/browse/LST-84
secao: NUC
status: feito
especialista: engenheiro-frontend
---

# Corrigir os problemas de tela achados nas capturas da vitrine

**Origem:** capturas do portal numa base limpa de vitrine para a landing (LST-83, 03/12). Capturas em `docs/testes/LST-83/capturas-vitrine/` (branch LST-83). Nada corrigido ainda: só com o ok do Tiago.

## Problemas

1. Início no desktop: `.atencao button{width:100%}` (`lastro/web/index.html:137`) pega o botão "criar ação" (`.acao-ini`) e espreme o texto do alerta (`inicio-bug.png`).
2. Rótulo "VALOR ORCADO" sem cedilha.
3. Números dos KPIs do dashboard quebram no meio em 1440 px.
4. Comparação diz "sem dados de 2025" com filtro de ano.
5. Linha de 2027-03-01 (C00008) em `exemplos/orcamentos.csv` gera "2027 até mar -98,6%"; conferir se é proposital.
6. Barras do Pergunte fora de proporção.
7. Moeda inconsistente nos indicadores.
8. Análise 2 com `LIMIT 50` pode truncar.
9. "aprovada por rui" mostra o e-mail em vez do nome.
10. Blocos recolhidos desperdiçam espaço.
11. Kanban do CRM corta a coluna Ganho em 1440 px.
12. Mensagem do BI começa em minúscula.
13. Cota mensal do financeiro conta retroativos pela data de criação.

## Critérios de aceite

- [ ] Cada item corrigido ou descartado com motivo · prova: teste ou captura por item
- [ ] Início no desktop sem o alerta espremido em 1440 px · prova: `uv run python scripts/prova_qa.py LST-84 375 1440`
- [ ] Sem rolagem lateral em 375 e 1440 px, axe sem violações novas · prova: relatório QA anexado

## Revisão (03/12)

QA 53/53 (portal 14/14, landing 23/23, 508 testes). Itens 1 a 12 corrigidos; 13 descartado com motivo (cota de uso conta pela data de registro). Junto: logo oficial no rodapé e faixa de conectores com logos em carrossel. Relatório anexado no Jira. Branch LST-84; merge na main só com o aval do Tiago.

Aprovado pelo Tiago em 03/12. Merge na main (deploy no Render); conferência em produção em docs/testes/LST-84/producao/.
