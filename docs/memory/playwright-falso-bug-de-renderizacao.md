---
type: armadilha
description: "Playwright que preenche um campo antes de a tela renderizar de novo perde o texto e parece bug do backend; conferir a API e esperar o estado antes de abrir bug"
---

# Falso bug: o roteiro Playwright preencheu antes da renderização

**Regra:** antes de abrir bug por "o que digitei não foi gravado", confira o que chegou na API e no rastro (`eventos`). No roteiro, espere o estado da tela (`expect(...).to_be_visible()` no elemento da versão nova) antes de `fill`.

**Why:** no teste em tela de 25/11, o parecer do revisor aparecia "(sem parecer)". O portal renderiza a demanda duas vezes. O roteiro preencheu o campo antes da segunda renderização, que trocou o campo por um vazio. O backend gravava certo. Virou o LST-28, fechado como falha do roteiro.

**How to apply:**
- Campo de texto no portal: espere a renderização final antes de preencher.
- Reproduza pela API (teste como `test_parecer_do_revisor_fica_gravado`) antes de mexer no backend.
- Ver também `qa-playwright-e-relatorio.md`: conferir o rastro, não só a tela.
