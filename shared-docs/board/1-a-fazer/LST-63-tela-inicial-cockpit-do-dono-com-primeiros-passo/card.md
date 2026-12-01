---
chave: LST-63
jira: https://adelecrm.atlassian.net/browse/LST-63
secao: MKT
status: a-fazer
especialista: engenheiro-frontend
---

# Tela inicial (cockpit do dono) com primeiros passos e estados vazios

**Por quê:** hoje o login cai num formulário e o dono não vê a empresa dele. A pesquisa (`docs/pesquisa/mercado-saas-pme.md`) põe o cockpit como P1. **Plano:** `docs/planos/plataforma-modular.md` (fase 1). **Depende de:** LST-61 e LST-62.

## Critérios de aceite

- [ ] Ao entrar, a tela inicial mostra os números principais das análises aprovadas, "precisa da sua atenção" (pendências de revisão, cargas com erro, cota perto do fim) e atalhos dos módulos ligados.
- [ ] Empresa nova vê um checklist de primeiros passos (conectar sistema ou subir planilha, primeira análise, convidar equipe), com o progresso.
- [ ] Todo módulo vazio tem estado vazio com explicação e a primeira ação.
- [ ] Os números da tela inicial batem com os painéis de origem (teste).
- [ ] QA em 375 e 1440 px, sem rolagem lateral e sem erro de console.
