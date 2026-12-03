---
type: armadilha
description: "HTML sem meta charset fica certo na prévia e quebra os acentos no Firebase e no arquivo aberto do disco"
---

# Todo HTML do Lastro declara `charset`

**Regra:** toda página ou arquivo HTML que o Lastro gera ou publica (site, portal, painel, relatório) começa o `<head>` com `<meta charset="utf-8">`.

**Why:** no LST-14, `site/index.html` não declarava charset. Na prévia do artifact os acentos apareciam certos, porque ela já serve em UTF-8. No Firebase e aberto do disco o navegador adivinhou outra codificação e o texto em português quebrou. O QA só olhava a prévia.

**How to apply:** no QA, abra o arquivo também por `file://` (Playwright) e procure `Ã`/`â€` no texto da página. Num gerador novo de HTML em `lastro/`, inclua um teste que confira `<meta charset="utf-8">` no começo da saída.
