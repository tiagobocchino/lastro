---
type: processo
description: "Toda entrega passa por QA com Playwright como avaliador e relatório de evidências e cobertura (scripts/relatorio_qa.py), anexado ao card do Jira; o relato de tela não substitui o rastro"
---

# QA com Playwright e relatório de evidências antes de entregar

**Regra:** antes de mover um card para revisão, o agente roda o QA em tela com Playwright (375 e 1440 px, console, axe, rastro) e gera o relatório em `docs/testes/<CARD>/relatorio.json` → `uv run --with python-docx python scripts/relatorio_qa.py docs/testes/<CARD>/relatorio.json`. O `.docx` é o entregável: vai anexado ao card do Jira (`uploadAttachmentToJiraIssue`, nome `<CARD>-relatorio-QA-<data>.docx`) com um comentário de resumo, e o JSON e as capturas ficam versionados. Estrutura: resumo, leitura e limites, situação (passou, falhou, inconclusivo, bloqueado, não executado), fontes, escopo; 1 testes feitos com captura; 2 sugestões; 3 mais testes e decisões; texto de encaminhamento.

**Why:** pedido do Tiago em 02/12/2026. No LST-57 a tela dizia "Interpretado pelo Gemini", e o Tiago aprovou por ela, mas o rastro de produção mostrava `palavras-chave`: o aviso era escolhido antes da chamada. Só a conferência contra o rastro achou o defeito.

**How to apply:** o agente assume o teste em tela, sem pedir ao Tiago para clicar; "passou" vale só para o alcance descrito; a validação no ar confere o rastro (`eventos`) e não só o texto da tela. Produção precisa de um login de QA (as contas de teste ficam trancadas fora da fase de testes).
