---
chave: LST-62
jira: https://adelecrm.atlassian.net/browse/LST-62
secao: MKT
status: feito
especialista: engenheiro-frontend
---

# Casca nova do portal: menu por módulo, visual da marca, Configurações separadas e celular

**Por quê:** diagnóstico de 01/12 (`docs/ux/diagnostico-portal-dez.md`): a navegação mistura uso diário com configuração, a marca quase não aparece e o celular espreme o cabeçalho. **Plano:** `docs/planos/plataforma-modular.md` (fase 1). **Depende de:** LST-61.

## Critérios de aceite

- [x] Menu lateral (e barra inferior no celular) montado com os módulos ligados da empresa e as permissões do papel.
- [x] Configurações separadas do uso diário: módulos e cota, equipe e papéis, BI, chaves e conexões.
- [x] Visual da marca (`BRAND.md`): ouro como acento das ações principais, ícones, envio de arquivo próprio (sem o botão nativo em inglês), temas claro e escuro.
- [x] Linguagem de empresário na frente ("Análises" no lugar de "demandas"); a prova técnica fica recolhida e a um clique.
- [x] QA em 375 e 1440 px, sem rolagem lateral e sem erro de console; Lighthouse acima de 90 em acessibilidade.

## Entrega (01/12)

- **Casca nova** (`lastro/web/app.js`):
  - o topo mostra a empresa e o menu do usuário (minha conta, sair);
  - o menu de módulos vem do `/api/me` (LST-61): lateral no computador, barra inferior no celular;
  - cada tela tem a sua rota (`#inicio`, `#analises`, `#conectores`, `#bi`, `#configuracoes`, `#conta`).
  - O gestor vê só Início, Análises e Conectores; o admin vê tudo.
- **Configurações fora do uso diário:**
  - Módulos e cota: liga e desliga com chave, barra de uso da cota e selo "em breve";
  - Equipe e papéis, com os papéis novos;
  - Chave de IA.
  - O BI virou um módulo próprio no menu, e a troca de senha foi para "minha conta".
- **Visual da marca:**
  - ações principais em ouro, item ativo do menu em ouro, ícones de traço;
  - envio de arquivo próprio ("escolher arquivo", sem o botão nativo em inglês);
  - temas claro e escuro pelos tokens.
- **Linguagem:** "Análises" no lugar de "demandas" em toda a tela. Os arquivos técnicos (`pipeline.py` e os SQL de BigQuery, Azure e Athena) ficaram recolhidos em "arquivos técnicos".
- **Início provisório:** saudação, atalhos dos módulos ligados e "em breve". O cockpit com números é o LST-63.
- **Achados no caminho:**
  - gestor e analista ficavam de fora da edição do painel no portal e da exportação de fontes; corrigido;
  - o menu do usuário abria sozinho (CSS vencia o `hidden`) e a coluna lateral não sumia no Início; corrigidos no QA.
- **QA:**
  - Playwright em 375 e 1440 px, como admin e gestor: sem rolagem lateral e sem erro de console;
  - **axe-core (regras WCAG A e AA, as mesmas do Lighthouse): zero violações em 10 telas**. As duas acusadas antes foram corrigidas: nome acessível do botão do usuário e tabelas com rolagem que recebem foco.
  - Capturas em `docs/ux/capturas/portal-lst62/`.
- **Testes:** suíte completa com Postgres local, 406 passando.

## QA

- 01/12: testado pelo Tiago em produção e aprovado; card movido para Feito, no Jira e no board.
