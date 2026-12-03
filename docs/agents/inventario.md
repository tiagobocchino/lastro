# Inventário de skills e agentes

Uma linha por item: quando usar. Skills em `.claude/skills/<nome>/SKILL.md`; agentes em `.claude/agents/<nome>.md`. Consulte antes de começar (regra 10 do AGENTS.md).

## Fluxo do card

| Skill | Quando usar |
| --- | --- |
| `fluxo-jira` | antes de criar, mover ou comentar card; modelo de card com `· prova:` |
| `po-secao` | criar, refinar ou priorizar cards de uma seção (NUC, INT, MKT, CON) |
| `gerente-secao` | tocar os cards Prontos de uma seção, alocar especialista, destravar |
| `qa-secao` | card em Em QA: reproduzir cada critério com evidência própria e decidir Feito |
| `harness` | rodar, retomar, avaliar ou liberar um card LST-n com provas (`python -m harness`) |
| `grill-with-docs` | entrevista antes de construir; grava ADR e glossário no caminho |
| `grilling` | estressar um plano ou decisão, sem gerar documento |
| `to-spec` | transformar a conversa em spec no card |
| `to-tickets` | quebrar spec em tickets com dependências (`issues/NN-*.md`) |
| `implement` | implementar um ticket (com `tdd` e `code-review`) |
| `handoff` | resumir a conversa para outro agente continuar |

## Engenharia

| Skill | Quando usar |
| --- | --- |
| `tdd` | escrever o teste antes do código (vermelho, verde, refatorar) |
| `code-review` | revisar mudanças desde um commit: padrões do repo e aderência à spec |
| `diagnosing-bugs` | bug difícil ou regressão de desempenho: reproduzir, isolar, corrigir |
| `codebase-design` | desenhar módulo profundo, interface e costura testável |
| `domain-modeling` | termo de domínio (`CONTEXT.md`) e ADR (`docs/adr/`) |
| `prototype` | protótipo descartável para responder uma dúvida de desenho |
| `research` | pesquisar em fonte primária e salvar o achado em Markdown |
| `wizard` | roteiro interativo para passos que só o Tiago faz (painel, credencial) |
| `writing-for-agents` | escrever ou editar skill, AGENTS.md ou CLAUDE.md |

## Agentes (especialistas)

| Agente | Quando usar |
| --- | --- |
| `engenheiro-backend` | API FastAPI, serviço de demandas, agentes do produto, autenticação e tenant |
| `engenheiro-de-dados` | pipelines DuckDB/Parquet, camadas Bronze/Silver/Gold, auditoria, conectores |
| `engenheiro-frontend` | portal (`lastro/web`) e site (`site/`): tela, fluxo, acessibilidade, responsivo |
| `pesquisador-de-apis` | mapear API de SaaS/ERP/CRM, conferir contrato, registrar armadilha |
| `redator-de-copy` | texto para o empresário: site, telas e mensagens |
| `designer-de-marca` | logo, símbolo e peças no Figma |

## Fontes de contexto (antes de qualquer tarefa)

- `docs/memory/README.md`: armadilhas de quem desenvolve, uma linha por nota.
- `uv run lastro buscar "<pergunta>"`: Caixa de Ferramentas (`caixa/global/`: erros, fontes, métodos, playbooks, trilhas).
- `CONTEXT.md` e `docs/adr/`: glossário e decisões.
