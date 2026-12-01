"""LST-66: resumo e alertas por e-mail com a Brevo simulada.

Grill de 01/12: diário às 18h ou semanal na sexta às 18h (Brasília); admin e gestor recebem o semanal e os alertas
por padrão; resumos param em 250 no dia e alertas em 290; descadastro por link; nada de uma empresa no e-mail da outra.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from lastro import emails
from lastro.banco import BancoSqlite

SEXTA_18H30 = datetime(2026, 12, 4, 18, 30, tzinfo=emails.FUSO)
SEXTA_17H = datetime(2026, 12, 4, 17, 17, tzinfo=emails.FUSO)
QUINTA_19H = datetime(2026, 12, 3, 19, 17, tzinfo=emails.FUSO)
SEGREDO = "s" * 40


class BrevoFalsa:
    """Guarda o que seria enviado. `falhar` simula a API fora do ar."""

    def __init__(self, falhar: bool = False):
        self.enviados: list[dict] = []
        self.falhar = falhar

    def __call__(self, corpo: dict) -> None:
        if self.falhar:
            raise RuntimeError("Brevo respondeu 500")
        self.enviados.append(corpo)

    def para(self, email: str) -> list[dict]:
        return [c for c in self.enviados if c["to"][0]["email"] == email]


def _snap(repo, ind_id: int, valor: float, alertas: list[dict] | None = None, em: float | None = None) -> None:
    repo.gravar_valor_indicador(ind_id, {"valor": valor, "anterior": None, "variacao": None, "ate": "2026-12-04",
                                         "rotulo": "01 a 04/dez vs 01 a 04/nov", "alertas": alertas or [], "em": em or SEXTA_18H30.timestamp()})


@pytest.fixture
def banco(tmp_path):
    b = BancoSqlite(tmp_path / "lastro.db")
    for t, nome in (("acme", "Acme"), ("outra", "Outra")):
        b.criar_tenant(t, nome)
        for papel in ("admin", "gestor", "leitor"):
            b.criar_usuario(t, f"{papel}@{t}", papel.title(), papel, "senha-longa-de-teste")
    for t, ind in (("acme", "Faturamento Acme"), ("outra", "Faturamento Outra")):
        r = b.repo(t)
        iid = r.criar_indicador(ind, None, {"coluna": "valor", "agregacao": "soma", "nome": "Valor", "formato": "moeda"},
                                "mes", 1000.0, "maior", f"admin@{t}", origem="livre", fonte_id=1)
        _snap(r, iid, 1234.5, em=SEXTA_18H30.timestamp() - 86400)
    return b


def _rodar(b, agora, brevo):
    return emails.rodar(b, "https://lastro.exemplo", SEGREDO, agora=agora, transporte=brevo)


def test_horarios_do_resumo():
    assert emails.chave_resumo("semanal", SEXTA_18H30) == "resumo:semanal:2026-S49"
    assert emails.chave_resumo("semanal", SEXTA_17H) is None  # antes das 18h
    assert emails.chave_resumo("semanal", QUINTA_19H) is None  # semanal só na sexta
    assert emails.chave_resumo("diario", QUINTA_19H) == "resumo:diario:2026-12-03"
    assert emails.chave_resumo("nenhum", SEXTA_18H30) is None
    utc = datetime(2026, 12, 4, 21, 17, tzinfo=emails.ZoneInfo("UTC"))  # o pg_cron roda em UTC: 21:17 UTC = 18:17 em Brasília
    assert emails.chave_resumo("diario", utc) == "resumo:diario:2026-12-04"


def test_padrao_por_papel_e_preferencia_guardada():
    assert emails.padrao("admin") == emails.padrao("gestor") == {"resumo": "semanal", "alertas": True}
    for papel in ("analista", "revisor", "demandante", "operador", "leitor"):
        assert emails.padrao(papel) == {"resumo": "nenhum", "alertas": False}
    assert emails.preferencia({"resumo": "diario", "alertas": 0}, "leitor") == {"resumo": "diario", "alertas": False}
    assert emails.preferencia({"resumo": None, "alertas": None}, "admin") == emails.padrao("admin")


def test_token_de_descadastro_assinado():
    tok = emails.token_descadastro(SEGREDO, "acme", "Ana@Acme")
    assert emails.ler_descadastro(SEGREDO, tok) == ("acme", "ana@acme")
    assert emails.ler_descadastro("outro" * 10, tok) is None
    _, assin = tok.split(".")
    falso = emails.token_descadastro(SEGREDO, "outra", "ana@acme").split(".")[0]
    assert emails.ler_descadastro(SEGREDO, f"{falso}.{assin}") is None  # trocar a empresa invalida a assinatura
    for lixo in ("", "abc", "a.b", "%%%.123"):
        assert emails.ler_descadastro(SEGREDO, lixo) is None


def test_resumo_semanal_vai_para_admin_e_gestor_de_cada_empresa_sem_misturar(banco):
    brevo = BrevoFalsa()
    r = _rodar(banco, SEXTA_18H30, brevo)
    assert r == {"enviado": 4, "cota": 0, "falhou": 0}
    assert {c["to"][0]["email"] for c in brevo.enviados} == {"admin@acme", "gestor@acme", "admin@outra", "gestor@outra"}
    acme = brevo.para("admin@acme")[0]
    assert acme["sender"] == {"name": "Lastro", "email": "lixumlabs@gmail.com"}
    assert "Faturamento Acme" in acme["htmlContent"] and "R$ 1.234,50" in acme["htmlContent"]
    assert "Outra" not in acme["htmlContent"] + acme["textContent"] + acme["subject"]  # isolamento entre empresas
    assert "Acme" not in brevo.para("admin@outra")[0]["htmlContent"]
    assert "/descadastrar?t=" in acme["headers"]["List-Unsubscribe"] and acme["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    tok = acme["headers"]["List-Unsubscribe"].split("t=")[1].rstrip(">")
    assert emails.ler_descadastro(SEGREDO, tok) == ("acme", "admin@acme")
    assert 'name="viewport"' in acme["htmlContent"] and "max-width:560px" in acme["htmlContent"]  # legível no celular
    # a próxima hora não repete; antes das 18h e fora da sexta, nada
    assert _rodar(banco, SEXTA_18H30.replace(hour=19), brevo) == {"enviado": 0, "cota": 0, "falhou": 0}
    assert len(brevo.enviados) == 4
    assert _rodar(banco, QUINTA_19H, BrevoFalsa()) == {"enviado": 0, "cota": 0, "falhou": 0}


def test_preferencia_do_usuario_liga_diario_e_desliga(banco):
    banco.repo("acme").definir_preferencia_email("leitor@acme", "diario", False)
    banco.repo("acme").definir_preferencia_email("admin@acme", "nenhum", False)
    brevo = BrevoFalsa()
    _rodar(banco, QUINTA_19H, brevo)
    assert [c["to"][0]["email"] for c in brevo.enviados] == ["leitor@acme"]
    assert "do dia" in brevo.enviados[0]["subject"]


def test_alerta_novo_sai_uma_vez_e_o_que_continua_nao_volta(banco):
    repo = banco.repo("acme")
    iid = repo.indicadores()[0]["id"]
    agora = SEXTA_17H  # fora do horário do resumo: só alerta
    _snap(repo, iid, 500.0, [{"tipo": "meta", "texto": "Faturamento Acme: abaixo da meta"},
                             {"tipo": "erro", "texto": "Faturamento Acme: não calculou (/srv/dados/segredo.csv)"}], em=agora.timestamp())
    brevo = BrevoFalsa()
    assert _rodar(banco, agora, brevo)["enviado"] == 2  # admin e gestor da Acme; ninguém da Outra
    corpo = brevo.para("gestor@acme")[0]
    assert "abaixo da meta" in corpo["htmlContent"] and "/srv/dados" not in corpo["htmlContent"] + corpo["textContent"]
    assert _rodar(banco, agora, brevo)["enviado"] == 0
    _snap(repo, iid, 480.0, [{"tipo": "meta", "texto": "Faturamento Acme: abaixo da meta"}], em=agora.timestamp() + 3600)
    assert _rodar(banco, agora.replace(hour=17, minute=59), brevo)["enviado"] == 0  # continua abaixo: não repete
    # alerta antigo (mais de 3 horas) não dispara no primeiro dia do recurso
    outra = banco.repo("outra")
    _snap(outra, outra.indicadores()[0]["id"], 1.0, [{"tipo": "meta", "texto": "x"}], em=agora.timestamp() - 5 * 3600)
    assert _rodar(banco, agora, BrevoFalsa())["enviado"] == 0


def test_cota_do_dia_para_os_resumos_em_250_e_os_alertas_em_290(banco, monkeypatch):
    monkeypatch.setattr(emails, "COTA_RESUMOS", 2)
    monkeypatch.setattr(emails, "COTA_ALERTAS", 3)
    brevo = BrevoFalsa()
    r = _rodar(banco, SEXTA_18H30, brevo)
    assert r == {"enviado": 2, "cota": 2, "falhou": 0} and len(brevo.enviados) == 2
    dia = emails.dia_local(SEXTA_18H30)
    assert banco.envios_no_dia(dia) == 2
    retida = "outra" if brevo.para("admin@acme") else "acme"
    aviso = emails.aviso_cota(banco, retida, SEXTA_18H30)
    assert aviso and "2 e-mails não saíram" in aviso["texto"] and "sem custo" in aviso["texto"]
    assert emails.aviso_cota(banco, "acme" if retida == "outra" else "outra", SEXTA_18H30) is None
    # alerta ainda tem folga até 3
    repo = banco.repo("acme")
    _snap(repo, repo.indicadores()[0]["id"], 1.0, [{"tipo": "meta", "texto": "Faturamento Acme: abaixo da meta"}], em=SEXTA_18H30.timestamp() + 60)
    r = _rodar(banco, SEXTA_18H30, brevo)
    assert r["enviado"] == 1 and r["cota"] == 1 and banco.envios_no_dia(dia) == 3


def test_sem_chave_nada_sai_e_nada_e_registrado(banco, monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    assert emails.rodar(banco, "https://x", SEGREDO, agora=SEXTA_18H30) == {"sem_chave": 1}
    assert banco.envios_no_dia(emails.dia_local(SEXTA_18H30)) == 0


def test_brevo_fora_do_ar_registra_falha_sem_derrubar(banco):
    r = _rodar(banco, SEXTA_18H30, BrevoFalsa(falhar=True))
    assert r == {"enviado": 0, "cota": 0, "falhou": 4}
    assert banco.envios_no_dia(emails.dia_local(SEXTA_18H30)) == 0  # falha não gasta cota


def test_transporte_brevo_chama_a_api_com_a_chave(monkeypatch):
    import httpx

    pedidos = []

    def responder(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        return httpx.Response(201, json={"messageId": "<x@brevo>"})

    t = emails.transporte_brevo("chave-de-teste", httpx.Client(transport=httpx.MockTransport(responder)))
    t({"to": [{"email": "a@b"}]})
    assert str(pedidos[0].url) == emails.URL_BREVO and pedidos[0].headers["api-key"] == "chave-de-teste"
    ruim = emails.transporte_brevo("k", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401))))
    with pytest.raises(RuntimeError):
        ruim({})
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    with pytest.raises(emails.SemChave):
        emails.transporte_brevo()


def test_formatos():
    moeda = {"medida": {"formato": "moeda"}}
    assert emails.formatar(1234.5, moeda) == "R$ 1.234,50" and emails.formatar(18659.13, moeda) == "R$ 18.659,13"
    assert emails.formatar(0.196, {"medida": {"formato": "pct"}}) == "19,6%"
    assert emails.formatar(1500000.0, {"medida": {}}) == "1.500.000" and emails.formatar(None, moeda) == "sem valor"


def test_quem_sai_da_equipe_para_de_receber(banco):
    assert banco.trancar_usuario("acme", "gestor@acme")
    brevo = BrevoFalsa()
    _rodar(banco, SEXTA_18H30, brevo)
    assert not brevo.para("gestor@acme") and brevo.para("admin@acme")


# ---- API: preferência, descadastro e tela inicial ------------------------------------------

@pytest.fixture
def portal(monkeypatch, tmp_path):
    import importlib

    from fastapi.testclient import TestClient

    monkeypatch.setenv("LASTRO_HOME", str(tmp_path))
    monkeypatch.delenv("LASTRO_BANCO_URL", raising=False)
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    import lastro.api as modulo

    modulo = importlib.reload(modulo)
    for t in ("acme", "outra"):
        modulo.banco.criar_tenant(t, f"Empresa {t}")
        for papel in ("admin", "gestor", "leitor"):
            modulo.banco.criar_usuario(t, f"{papel}@{t}", papel.title(), papel, "senha-longa-de-teste")
    c = TestClient(modulo.app)

    def cab(email: str) -> dict:
        return {"Authorization": "Bearer " + c.post("/api/login", json={"email": email, "senha": "senha-longa-de-teste"}).json()["token"]}

    return modulo, c, cab


def test_api_preferencia_e_de_cada_um(portal):
    modulo, c, cab = portal
    g = c.get("/api/conta/emails", headers=cab("gestor@acme")).json()
    assert (g["resumo"], g["alertas"], g["ligado"]) == ("semanal", True, False) and "diario" in g["frequencias"]
    assert c.get("/api/conta/emails", headers=cab("leitor@acme")).json()["resumo"] == "nenhum"
    assert c.put("/api/conta/emails", headers=cab("leitor@acme"), json={"resumo": "toda hora", "alertas": True}).status_code == 400
    r = c.put("/api/conta/emails", headers=cab("leitor@acme"), json={"resumo": "diario", "alertas": True}).json()
    assert (r["resumo"], r["alertas"]) == ("diario", True)
    assert c.get("/api/conta/emails", headers=cab("gestor@acme")).json()["resumo"] == "semanal"  # só a própria
    assert modulo.banco.repo("outra").preferencia_email("leitor@acme") is None


def test_api_descadastro_pede_confirmacao_e_desliga(portal):
    modulo, c, cab = portal
    tok = emails.token_descadastro(modulo.cfg.segredo, "acme", "gestor@acme")
    pag = c.get(f"/descadastrar?t={tok}")
    assert pag.status_code == 200 and "parar de receber" in pag.text and "noindex" in pag.headers["x-robots-tag"]
    assert c.get("/api/conta/emails", headers=cab("gestor@acme")).json()["resumo"] == "semanal"  # abrir o link não desliga
    feito = c.post(f"/descadastrar?t={tok}", data={"List-Unsubscribe": "One-Click"})
    assert feito.status_code == 200 and "não recebe mais" in feito.text
    g = c.get("/api/conta/emails", headers=cab("gestor@acme")).json()
    assert (g["resumo"], g["alertas"]) == ("nenhum", False)
    assert "inválido" in c.post("/descadastrar?t=abc.def").text
    falso = emails.token_descadastro("outro-segredo" * 3, "acme", "admin@acme")
    assert "inválido" in c.post(f"/descadastrar?t={falso}").text
    assert c.get("/api/conta/emails", headers=cab("admin@acme")).json()["resumo"] == "semanal"
    sem_usuario = emails.token_descadastro(modulo.cfg.segredo, "outra", "gestor@acme")  # e-mail de outra empresa
    assert "inválido" in c.post(f"/descadastrar?t={sem_usuario}").text


def test_inicio_do_admin_avisa_quando_a_cota_segurou_emails(portal):
    modulo, c, cab = portal
    dia = emails.dia_local(datetime.now(emails.FUSO))
    modulo.banco.registrar_envio("acme", "gestor@acme", "resumo", ["resumo:diario:x"], "cota", dia, "e1")
    atencao = c.get("/api/inicio", headers=cab("admin@acme")).json()["atencao"]
    item = next(a for a in atencao if "cota de e-mail" in a["texto"].lower())
    assert item["rota"] == "conta" and item["nivel"] == "erro"
    assert not [a for a in c.get("/api/inicio", headers=cab("admin@outra")).json()["atencao"] if "e-mail" in a["texto"]]
    assert not [a for a in c.get("/api/inicio", headers=cab("gestor@acme")).json()["atencao"] if "e-mail" in a["texto"]]


def test_tarefa_de_hora_em_hora_chama_os_emails(portal, monkeypatch):
    _, c, _ = portal
    monkeypatch.setenv("LASTRO_TAREFA_SEGREDO", "t" * 40)
    r = c.post("/tarefas/cargas", headers={"X-Lastro-Tarefa": "t" * 40}).json()
    assert r["emails"] == {"sem_chave": 1}
    chamado = {}
    monkeypatch.setenv("BREVO_API_KEY", "k" * 20)
    monkeypatch.setattr(emails, "rodar", lambda b, url, seg: chamado.update(url=url) or {"enviado": 0})
    assert c.post("/tarefas/cargas", headers={"X-Lastro-Tarefa": "t" * 40}).json()["emails"] == {"enviado": 0}
    assert chamado["url"] == "http://testserver"
