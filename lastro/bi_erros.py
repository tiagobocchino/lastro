"""Erros conhecidos ao ligar um BI ao Lastro (LST-49): a mensagem que a pessoa vê, a causa e a correção.

Cada item vem de um caso real (sessões do Tiago, notas da Caixa em `caixa/global/erros/` e `docs/memory/`) ou da
documentação oficial da ferramenta. A tela "Conectar ao BI" mostra os erros da ferramenta escolhida; a busca do portal
compara o texto colado com `mensagem` e `sinais`.
"""

from __future__ import annotations

import unicodedata

FERRAMENTAS = {"powerbi": "Power BI", "datastudio": "Data Studio", "postgres": "Postgres (avançado)"}

ERROS: list[dict] = [
    {
        "ferramenta": "powerbi",
        "mensagem": "Premium_ASWL_Error: Cloud data source setting is not allowed refresh through gateway",
        "sinais": ["premium_aswl", "refresh through gateway"],
        "causa": "O modelo mistura uma fonte de nuvem com o gateway (ou a fonte de nuvem ficou mapeada no gateway).",
        "correcao": "Use o projeto do Lastro por HTTPS (baixado no painel da demanda): ele não precisa de gateway. "
                    "No Serviço, deixe a fonte Web como conexão de nuvem, com autenticação Anônimo.",
        "origem": "caixa/global/erros/power-bi-servico-gateway-nuvem.md",
    },
    {
        "ferramenta": "powerbi",
        "mensagem": "Não foi possível autenticar com as credenciais fornecidas",
        "sinais": ["autenticar com as credenciais", "401"],
        "causa": "A chave do parâmetro ChaveLastro não é a chave ativa (cortada, sem o lst_ do começo, ou de antes de uma troca).",
        "correcao": "Copie a chave pelo botão do portal e cole inteira no parâmetro ChaveLastro. Na janela de credencial, "
                    "escolha Anônimo: quem autentica é a chave. Perdeu a chave? Gere outra aqui.",
        "origem": "docs/memory/power-bi-chave-de-leitura.md",
    },
    {
        "ferramenta": "powerbi",
        "mensagem": "No such host is known",
        "sinais": ["no such host", "host desconhecido"],
        "causa": "O servidor gravado no modelo não existe para o Serviço: endereço digitado errado ou antigo.",
        "correcao": "No projeto por HTTPS, confira o parâmetro de endereço com o do portal. No Postgres, copie o servidor e a porta pelos botões.",
        "origem": "caixa/global/erros/power-bi-servico-gateway-nuvem.md",
    },
    {
        "ferramenta": "powerbi",
        "mensagem": "A medida não pode ser criada porque já existe uma coluna com o mesmo nome",
        "sinais": ["já existe uma coluna", "mesmo nome"],
        "causa": "Projeto gerado antes da correção de 26/11: uma medida com o nome de uma coluna (o Power BI não diferencia maiúsculas).",
        "correcao": "Baixe o projeto de novo no painel da demanda. Se a medida foi criada à mão, dê a ela um nome que não seja de coluna.",
        "origem": "docs/memory/powerbi-medida-com-nome-de-coluna.md",
    },
    {
        "ferramenta": "powerbi",
        "mensagem": "A cadeia de certificados foi emitida por uma autoridade que não é confiável",
        "sinais": ["autoridade que não é confiável", "certificate chain", "not trusted"],
        "causa": "Conexão Postgres direta: o certificado do banco vem de uma autoridade própria do Supabase.",
        "correcao": "Prefira o projeto por HTTPS, que não usa certificado. Para o Postgres direto, importe o certificado do "
                    "Supabase no Windows (Autoridades de Certificação Raiz Confiáveis).",
        "origem": "docs/planos/bi-sem-atrito.md",
    },
    {
        "ferramenta": "datastudio",
        "mensagem": "O Data Studio pede o arquivo do certificado do servidor (conector PostgreSQL com SSL)",
        "sinais": ["certificado do servidor", "ssl", "certificate"],
        "causa": "O conector PostgreSQL do Data Studio exige o certificado do banco em cada fonte.",
        "correcao": "Use a planilha Google (botão conectar minha conta Google): sem certificado e sem senha de banco. "
                    "No Postgres, baixe o certificado em Supabase → Database → Settings → SSL Configuration.",
        "origem": "docs/infra/bi.md",
    },
    {
        "ferramenta": "datastudio",
        "mensagem": "Gráfico com erro de configuração depois de abrir o link do modelo",
        "sinais": ["erro de configuração", "campo inválido", "não existe"],
        "causa": "O relatório usa um campo que não está na aba da planilha (modelo de outro tipo, ou a aba mudou de colunas).",
        "correcao": "Gere o link pelo botão relatório no Looker Studio da demanda: o Lastro só oferece os modelos que têm todas "
                    "as colunas. Se a demanda mudou, envie a planilha de novo antes de abrir.",
        "origem": "lastro/looker.py",
    },
    {
        "ferramenta": "datastudio",
        "mensagem": "A planilha parou de atualizar ou as abas painel_* sumiram",
        "sinais": ["parou de atualizar", "sumiram", "aba"],
        "causa": "A conta Google foi desconectada ou a autorização foi revogada no Google.",
        "correcao": "Conecte a conta Google de novo e clique em enviar agora. As abas painel_* são regravadas a cada publicação: "
                    "não edite essas abas, crie as suas ao lado.",
        "origem": "lastro/planilha_bi.py",
    },
    {
        "ferramenta": "postgres",
        "mensagem": "password authentication failed for user",
        "sinais": ["password authentication failed", "autenticação de senha falhou"],
        "causa": "Senha errada ou trocada depois da configuração do BI.",
        "correcao": "A senha aparece uma vez só. Clique em trocar a senha, copie pelo botão e atualize no BI.",
        "origem": "lastro/bi.py",
    },
    {
        "ferramenta": "postgres",
        "mensagem": "permission denied for table",
        "sinais": ["permission denied", "permissão negada"],
        "causa": "O usuário do BI só lê as tabelas da própria empresa; escrita e outras empresas são bloqueadas de propósito.",
        "correcao": "Use as tabelas listadas na conferência, só para leitura. Para outro recorte, abra uma demanda no Lastro.",
        "origem": "lastro/bi.py",
    },
]


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def buscar(texto: str) -> list[dict]:
    """Erros cujo sinal aparece no texto colado (para "colei a mensagem, o que faço?")."""
    t = _norm(texto)
    if len(t.strip()) < 4:
        return []
    return [e for e in ERROS if _norm(e["mensagem"]) in t or any(_norm(s) in t for s in e["sinais"])]
