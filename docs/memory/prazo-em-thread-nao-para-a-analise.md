---
type: armadilha
description: "Prazo com thread e Event.wait não cancela a análise: a vaga da fila e o apagamento da sessão só podem acontecer quando a thread termina de verdade"
---

# Prazo estourado não para a thread

**Regra:** na demonstração (`lastro/demo.py`), o prazo de 60 s só decide a resposta (504). A vaga do `BoundedSemaphore(1)` e o apagamento da sessão ficam no fim da própria thread, não no ponto em que o prazo estoura.

**Why:**
- Em Python não dá para matar uma thread. `fim.wait(prazo)` voltar `False` não para a análise: ela continua lendo arquivo e gravando na pasta da sessão.
- Liberar a vaga no estouro deixaria duas análises ao mesmo tempo no Render gratuito (512 MB).
- Apagar a pasta no estouro deixaria a análise recriar arquivos depois do apagamento, inclusive na leitura (LST-42, 25/11).

**How to apply:**
- Qualquer prazo novo com thread: liberar recurso e limpar no `finally` da thread, nunca no chamador.
- Teste com prazo estourado na análise e na leitura: a vaga só volta no fim e nada sobra no disco.
- No Render, o IP do visitante é o primeiro item de `X-Forwarded-For`; guardar só o hash com sal do processo.
