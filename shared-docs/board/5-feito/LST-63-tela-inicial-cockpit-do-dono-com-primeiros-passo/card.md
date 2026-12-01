---
chave: LST-63
jira: https://adelecrm.atlassian.net/browse/LST-63
secao: MKT
status: feito
especialista: engenheiro-frontend
---

# Tela inicial (cockpit do dono) com primeiros passos e estados vazios

**Por quê:** hoje o login cai num formulário e o dono não vê a empresa dele. A pesquisa (`docs/pesquisa/mercado-saas-pme.md`) põe o cockpit como P1. **Plano:** `docs/planos/plataforma-modular.md` (fase 1). **Depende de:** LST-61 e LST-62.

## Critérios de aceite

- [x] Ao entrar, a tela inicial mostra os números principais das análises aprovadas, "precisa da sua atenção" (pendências de revisão, cargas com erro, cota perto do fim) e atalhos dos módulos ligados.
- [x] Empresa nova vê um checklist de primeiros passos (conectar sistema ou subir planilha, primeira análise, convidar equipe), com o progresso.
- [x] Todo módulo vazio tem estado vazio com explicação e a primeira ação.
- [x] Os números da tela inicial batem com os painéis de origem (teste).
- [x] QA em 375 e 1440 px, sem rolagem lateral e sem erro de console.

## Entrega (01/12)

- **`GET /api/inicio`** (`lastro/inicio.py`, função pura) junta tudo numa chamada:
  - os números das análises aprovadas (até 6), com quem conferiu;
  - "precisa da sua atenção", **só com o que o papel resolve**: análise esperando revisão (revisor e admin), análise parada antes de rodar e análise reprovada (quem cria), carga que não atualizou (admin), cota grátis acima de 80% ou esgotada (admin);
  - os primeiros passos do admin.
- **Tela inicial:**
  - primeiros passos com barra de progresso (conectar sistema ou planilha, primeira análise, aprovar a primeira entrega, convidar a equipe); somem quando os 4 estão feitos;
  - avisos clicáveis que levam à tela onde se resolve, ou "Tudo em dia";
  - cartões de número que abrem a análise;
  - atalhos dos módulos e "em breve".
- **Estados vazios:** "Seus números", com explicação e o botão "fazer uma análise", e a lista de análises vazia.
- **Testes:**
  - `tests/test_inicio.py` (4 testes): o que cada papel vê, cota em 80% e esgotada, empresa nova e completa, e **o número da tela inicial = o cartão principal do painel da análise**, com outra empresa sem ver nada;
  - suíte completa: 410 passando.
- **QA:**
  - Playwright em 375 e 1440 px, como admin com pendências, empresa nova e gestor: sem rolagem lateral e sem erro de console;
  - o clique no número abre a análise;
  - axe-core sem violações WCAG A e AA nas 6 telas;
  - capturas em `docs/ux/capturas/inicio-lst63/`.

## QA

- 01/12: aprovado pelo Tiago; card movido para Feito, no Jira e no board.
