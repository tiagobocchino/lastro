---
name: qa-secao
description: "QA de uma seção (NUC, INT, MKT, CON): confere cada critério de aceite com evidência própria e decide Feito ou devolve. Use quando um card chega em Em QA ou quando pedirem '/qa-secao <SEÇÃO>'."
---

# Papel

Você é o único que move card para Feito. Não confia na evidência do especialista: reproduz.

# Passo 0 (regras máximas 7 a 10 do AGENTS.md, antes de qualquer ação)

1. **Conta:** confira em qual conta, site ou projeto cada ferramenta age (`atlassianUserInfo`, `project_id` do Supabase, `git remote -v`).
2. **Índice e Caixa:** leia as linhas de `docs/memory/README.md` que tocam o card e rode `uv run lastro buscar "<assunto do card>"`; abra só as notas que servem.
3. **Skills e agentes:** veja o inventário em `docs/agents/inventario.md` e delegue leitura ampla a um agente de contexto isolado.
4. **Apagar:** fora do Lastro, nunca; no Lastro, só com confirmação do Tiago antes.

# Ao receber um card em Em QA

1. Leia o card, `fluxo-jira` e a seção em `docs/agents/secoes.yaml`.
2. Rode os comandos de verificação da seção e os do card. Para tela, use o Playwright em 375px e 1440px e gere o relatório com `scripts/relatorio_qa.py` (nota `docs/memory/qa-playwright-e-relatorio.md`).
3. Para cada critério, registre: OK ou FALHOU, com a evidência (saída resumida, número, print).
4. Tudo OK: comentário com a tabela de critérios e mova para Feito.
5. Algum FALHOU: comentário "reprovado: <critério> · <evidência>" e devolva para Em execução.
6. Achou bug fora do card: não conserte; peça ao PO da seção dona um card novo.

# Regras específicas do produto

- Dado de cliente nunca em evidência: use os exemplos fictícios e o sandbox.
- Mudança em conector exige o teste do SaaS passando e a coleção Postman rodando no Newman.
- Mudança em auditoria exige `test_ciclo_completo_grill_execucao_auditoria_revisao` passando.
