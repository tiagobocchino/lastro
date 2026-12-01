---
chave: LST-62
jira: https://adelecrm.atlassian.net/browse/LST-62
secao: MKT
status: a-fazer
especialista: engenheiro-frontend
---

# Casca nova do portal: menu por módulo, visual da marca, Configurações separadas e celular

**Por quê:** diagnóstico de 01/12 (`docs/ux/diagnostico-portal-dez.md`): a navegação mistura uso diário com configuração, a marca quase não aparece e o celular espreme o cabeçalho. **Plano:** `docs/planos/plataforma-modular.md` (fase 1). **Depende de:** LST-61.

## Critérios de aceite

- [ ] Menu lateral (e barra inferior no celular) montado com os módulos ligados da empresa e as permissões do papel.
- [ ] Configurações separadas do uso diário: módulos e cota, equipe e papéis, BI, chaves e conexões.
- [ ] Visual da marca (`BRAND.md`): ouro como acento das ações principais, ícones, envio de arquivo próprio (sem o botão nativo em inglês), temas claro e escuro.
- [ ] Linguagem de empresário na frente ("Análises" no lugar de "demandas"); a prova técnica fica recolhida e a um clique.
- [ ] QA em 375 e 1440 px, sem rolagem lateral e sem erro de console; Lighthouse acima de 90 em acessibilidade.
