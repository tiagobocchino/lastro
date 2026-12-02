# 02: Plano: critérios de aceite viram criterios.json com prova

**What to build:** `planejar LST-n` lê os critérios do card e grava `criterios.json` com {id, texto, prova, passa: false, tentativas: 0, ultimo_motivo, depende_de}. Critério sem prova executável é recusado com mensagem clara, para não existir critério que só um LLM julga.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Card com 3 critérios e provas gera o JSON esperado
- [ ] Critério sem prova falha o plano com o id do critério
- [ ] Replanejar não zera `passa` de critérios inalterados
