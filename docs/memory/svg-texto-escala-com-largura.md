---
type: armadilha
description: "texto dentro de SVG com viewBox escala com a largura: rótulo de eixo enorme em 1440 e ilegível em 375; ponha rótulos em HTML"
---

# Rótulo de gráfico fora do SVG

**Regra:** nos gráficos desenhados à mão (`<svg viewBox=… preserveAspectRatio="none">` em `lastro/painel.py`, `lastro/paineis.py`, `lastro/painel_html.py`), o SVG desenha só as marcas (barras, linhas, área). Rótulos de eixo, títulos e valores vão em HTML ao redor, com tamanho em `rem`.

**Why:** no LST-26, os textos do eixo do painel de operação estavam dentro do SVG. Como o viewBox estica para a largura do contêiner, a fonte cresceu no desktop e ficou minúscula no celular (com `preserveAspectRatio="none"` ela ainda deforma). O teste de unidade não pega isso; só o print em 375 e 1440 px mostrou.

**How to apply:** ao criar ou mexer num gráfico SVG, nada de `<text>` dentro do SVG. No QA com Playwright, compare o tamanho calculado da fonte do rótulo (`getComputedStyle`) em 375 e 1440 px: deve ser o mesmo.
