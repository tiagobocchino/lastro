"""LST-84 item 2: nome cru de coluna vira rótulo em português com acento ("valor_orcado" → "valor orçado")."""

from lastro.rotulos import legivel


def test_restaura_acento_das_palavras_comuns():
    assert legivel("valor_orcado") == "valor orçado"
    assert legivel("regiao_do_cliente") == "região do cliente"
    assert legivel("preco_medio_unitario") == "preço médio unitário"
    assert legivel("numero_de_comissoes") == "número de comissões"


def test_mantem_caixa_e_nao_mexe_no_que_nao_conhece():
    assert legivel("Valor_Orcado") == "Valor Orçado"
    assert legivel("company_id") == "company id"
    assert legivel("valor orçado") == "valor orçado"


def test_maiuscula_inicial_opcional():
    assert legivel("valor_orcado", inicial=True) == "Valor orçado"
