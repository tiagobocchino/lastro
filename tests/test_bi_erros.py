"""LST-49: erros conhecidos da tela "Conectar ao BI" (mensagem real → causa → correção)."""

from pathlib import Path

from lastro import bi_erros

RAIZ = Path(__file__).resolve().parent.parent


def test_cada_ferramenta_tem_erros_e_cada_erro_esta_completo_e_com_origem_que_existe():
    assert {e["ferramenta"] for e in bi_erros.ERROS} == set(bi_erros.FERRAMENTAS)
    for e in bi_erros.ERROS:
        assert e["mensagem"] and e["causa"] and e["correcao"] and e["sinais"], e
        assert (RAIZ / e["origem"]).exists(), e["origem"]


def test_os_erros_que_custaram_tempo_ao_tiago_estao_no_catalogo():
    msgs = " ".join(e["mensagem"] for e in bi_erros.ERROS)
    assert "Premium_ASWL_Error" in msgs and "Não foi possível autenticar" in msgs and "não é confiável" in msgs


def test_busca_acha_pela_mensagem_colada_sem_ligar_para_acento_e_caixa():
    colado = "Erro: PREMIUM_ASWL_ERROR: Cloud data source setting is not allowed refresh through gateway (Request ID: x)"
    assert [e["ferramenta"] for e in bi_erros.buscar(colado)] == ["powerbi"]
    achados = bi_erros.buscar("nao foi possivel autenticar com as credenciais fornecidas")
    assert achados and "ChaveLastro" in achados[0]["correcao"]
    assert bi_erros.buscar("FATAL: password authentication failed for user \"bi_abc\"")[0]["ferramenta"] == "postgres"
    assert bi_erros.buscar("") == [] and bi_erros.buscar("ok") == []
