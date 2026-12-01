# ADR 0012: Plataforma modular, cliente paga pelos módulos que usa, cota grátis sem custo para o Lastro

**Status:** aceito · 2026-12-01 · decidido pelo Tiago no grill da pesquisa de mercado (`docs/pesquisa/mercado-saas-pme.md`)

## Decisão

1. **O Lastro vira uma plataforma de módulos.** Além da análise de dados que já existe, ele passa a ter módulos de gestão (cockpit, indicadores com metas e alertas, CRM, cadastros, tarefas, financeiro, estoque, pessoas e outros), até um conjunto equivalente a um ERP/CRM completo.
2. **O cliente escolhe e paga pelo que usa.** Quer algo simples, contrata poucos módulos e paga menos. Quer o sistema completo, com analistas, administradores e operadores, contrata mais. Cada empresa tem uma lista de módulos ligados, e o portal só mostra o que está ligado.
3. **Papéis por empresa.** Além dos papéis de hoje (admin, demandante, revisor), entram papéis de operação (por exemplo, operador e gestor). Cada módulo diz o que cada papel vê e faz.
4. **Dado próprio do Lastro.** Os módulos guardam o que nasce neles (metas, ações, cadastros, pedidos) no banco do Lastro, isolado por empresa (ADR 0004). **A fonte do cliente continua só em leitura (ADR 0002):** o Lastro nunca escreve nos sistemas que ele lê.
5. **Cota grátis só onde não há custo para o Lastro.** Todo módulo pode ter uma cota gratuita, desde que ela não gere cobrança para o Lastro (infra gratuita, ADR 0006). Ferramenta que cobra por uso (WhatsApp da Meta, LLM pago, envio de e-mail acima da cota, mapas, assinatura eletrônica) só funciona **com a conta do próprio cliente**, e o custo é dele.
6. **Indicadores por modelos de setor, ou do jeito do cliente.** O Lastro traz modelos prontos por setor (indicadores, telas e regras). Quem não quiser modelo pode configurar tudo sozinho numa tela própria, com aviso claro de que fica por conta e risco do cliente e de que configurar errado pode comprometer integrações.

## Por quê

- A pesquisa mostrou que cerca de 70% das pequenas empresas não têm ERP/CRM e que quem tem usa vários sistemas que não conversam. Um app só de análise de bases não é o que a empresa compra no dia a dia.
- Módulos com cota grátis deixam qualquer empresa começar sem custo e crescer pagando só o que usa, sem expor o Lastro a cobranças de terceiros.

## Consequências

- O modelo de dados ganha módulos por empresa, papéis por módulo e tabelas próprias de cada módulo, todas com `tenant_id` e RLS.
- Os planos `consulta`, `pipeline` e `operacao` (`lastro/politica.py`) passam a ser combinações de módulos.
- O portal ganha uma casca nova: tela inicial (cockpit), menu por módulo e área de configuração separada do uso diário.
- Cada módulo nasce com teste de isolamento entre empresas e com o limite da cota grátis no servidor, não só na tela.
