---
type: armadilha
description: "Gemini grátis cai (429 de cota, 503 de demanda, modelo desligado) e o app usa palavras-chave em silêncio; use modelo reserva, motivo no rastro e a tela lendo o rastro"
---

# O Gemini cai sem avisar

**Regra:** a interpretação por LLM segue a ordem `gemini-flash-latest` → `gemini-flash-lite-latest` (reserva) → palavras-chave. Cada queda grava o motivo no rastro (`eventos.detalhe.motivo_llm`, nunca com a chave) e `interpretado_por`. **A tela mostra o que o rastro diz**, nunca o que se supõe.

**Why:**
- LST-54 (26/11): o Google desligou o `gemini-2.0-flash`, e o app caiu para as palavras-chave. Nome de modelo fixo envelhece; use o alias `-latest`.
- LST-57 (02/12): com a `GOOGLE_API_KEY` no Render, o pedido caiu para as palavras-chave por 429 (cota) e 503 (alta demanda). O rastro dizia `palavras-chave`, e a tela dizia "Gemini". O QA só achou a diferença lendo o rastro.

**How to apply:**
- Para saber por que caiu, leia o `motivo_llm` no rastro de produção antes de mexer na chave.
- Para validar o Gemini em produção, confira `interpretado_por = lastro` no rastro, não a tela.
- O Playwright em produção precisa de um login de QA próprio, porque as contas de teste estão trancadas (LST-56 e LST-73). Tranque esse login depois.
- Só a pergunta e os nomes das colunas vão ao provedor (LST-54 e ADR 0003).
