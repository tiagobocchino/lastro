"""Rótulo legível a partir do nome cru de uma coluna (LST-84): "valor_orcado" → "valor orçado".

Nome de coluna vem sem acento (ERP, planilha, banco). A tela troca o "_" por espaço e devolve o acento só das palavras
deste dicionário; palavra desconhecida fica como veio. Mantém a caixa de cada palavra.
"""

from __future__ import annotations

import re

ACENTOS = {
    "orcado": "orçado", "orcados": "orçados", "orcada": "orçada", "orcadas": "orçadas", "orcamento": "orçamento",
    "orcamentos": "orçamentos", "regiao": "região", "regioes": "regiões", "mes": "mês", "preco": "preço",
    "precos": "preços", "servico": "serviço", "servicos": "serviços", "situacao": "situação", "codigo": "código",
    "numero": "número", "credito": "crédito", "debito": "débito", "comissao": "comissão", "comissoes": "comissões",
    "descricao": "descrição", "emissao": "emissão", "previsao": "previsão", "conversao": "conversão", "media": "média",
    "medio": "médio", "unitario": "unitário", "liquido": "líquido", "ultimo": "último", "ultima": "última",
    "periodo": "período", "negocio": "negócio", "negocios": "negócios", "analise": "análise", "razao": "razão",
    "endereco": "endereço", "area": "área", "cotacao": "cotação", "producao": "produção", "operacao": "operação",
    "transacao": "transação", "competencia": "competência", "lancamento": "lançamento", "lancamentos": "lançamentos",
    "vigencia": "vigência", "agencia": "agência", "familia": "família", "categoria": "categoria",
    "responsavel": "responsável", "usuario": "usuário", "funcionario": "funcionário", "salario": "salário",
    "horario": "horário", "inicio": "início", "termino": "término", "proximo": "próximo", "historico": "histórico",
    "indice": "índice", "porcentagem": "porcentagem", "meta": "meta", "minimo": "mínimo", "maximo": "máximo",
    "estoque": "estoque", "saida": "saída", "saidas": "saídas", "nao": "não", "obrigacao": "obrigação",
    "aprovacao": "aprovação", "aprovacoes": "aprovações", "reducao": "redução", "devolucao": "devolução",
}
_PALAVRA = re.compile(r"[A-Za-z]+")


def _acento(m: re.Match[str]) -> str:
    w = m.group(0)
    novo = ACENTOS.get(w.lower())
    if not novo:
        return w
    if w.isupper():
        return novo.upper()
    return novo[:1].upper() + novo[1:] if w[:1].isupper() else novo


def legivel(coluna: str, inicial: bool = False) -> str:
    t = _PALAVRA.sub(_acento, coluna.replace("_", " ").strip())
    return t[:1].upper() + t[1:] if inicial else t
