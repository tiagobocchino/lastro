---
type: armadilha
description: "Regra CSS com display (flex/grid/block) vence o atributo hidden: o menu do usuário abria sozinho"
---

# `display` no CSS vence o `hidden`

**Regra:** no `lastro/web/` todo elemento que abre e fecha por `hidden` e tem `display` no CSS precisa da sua regra `[hidden]` (como `.menu-usuario[hidden] { display: none }` em `lastro/web/index.html`), ou de uma regra global `[hidden] { display: none !important; }`. Outra saída é trocar uma classe em vez do atributo. Nunca confie só em `el.hidden = true` num elemento que tem `display` no CSS.

**Why:** no LST-62 (01/12), o menu do usuário abria sozinho ao carregar, e a coluna lateral não sumia no Início. O `hidden` do HTML é só um `display: none` da folha do navegador, e qualquer `display` do autor ganha dele. Os testes de Python não pegam isso, e só o QA no navegador viu.

**How to apply:** no QA com Playwright, depois de carregar cada tela, confira que os menus, diálogos e painéis marcados com `hidden` têm `offsetParent === null` (não aparecem), além de procurar rolagem lateral e erros de console.
