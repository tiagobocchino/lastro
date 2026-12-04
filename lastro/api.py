"""API HTTP e portal. Login próprio; cada token carrega o tenant e o papel do usuário."""

from __future__ import annotations

import hmac
import html
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import cargas, modulos
from .banco import (
    PAPEIS_QUE_DEMANDAM,
    PAPEIS_QUE_REVISAM,
    SenhaInvalida,
    abrir_banco,
    emitir_token,
    ler_token,
)
from .bi import AcessoBI, BIIndisponivel
from .cofre import abrir_cofre
from .conectores import EXTENSOES
from .config import carregar
from .espelho import abrir_espelho
from .limite_login import LimiteLogin
from .politica import PermissaoNegada
from .rotulos import eh_moeda, legivel
from .saas import oauth
from .servico import Plataforma
from .somente_leitura import EscritaBloqueada

cfg = carregar()
log = logging.getLogger("lastro")
banco = abrir_banco(cfg)
cofre = abrir_cofre(cfg, banco)
espelho = abrir_espelho()
WEB = Path(__file__).parent / "web"
app = FastAPI(title="Lastro", version="0.1.0")
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=1024)  # site, portal e painéis em HTML/JS comprimidos


CACHE_ESTATICO = (("/site/fontes/", "public, max-age=31536000, immutable"),  # woff2 nunca muda de conteúdo
                  ("/site/img/", "public, max-age=604800"), ("/site/marca/", "public, max-age=604800"))  # podem ser trocadas


@app.middleware("http")
async def cache_estatico(request, call_next):
    """Cache longo para fontes e imagens do site e do portal (LST-55: Lighthouse "uses-long-cache-ttl")."""
    resposta = await call_next(request)
    for prefixo, politica in CACHE_ESTATICO:
        if request.url.path.startswith(prefixo) and resposta.status_code == 200:
            resposta.headers["Cache-Control"] = politica
            break
    return resposta


LIMITE_JSON = 1_000_000  # LST-80: nenhum corpo JSON do Lastro chega perto disso (upload de arquivo é multipart)


@app.middleware("http")
async def limite_json(request, call_next):
    """Corpo JSON grande é recusado antes de ser lido (413), pelo Content-Length declarado."""
    if "json" in request.headers.get("content-type", ""):
        try:
            tamanho = int(request.headers.get("content-length", "0"))
        except ValueError:
            tamanho = 0
        if tamanho > LIMITE_JSON:
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "pedido grande demais"}, status_code=413)
    return await call_next(request)


def _politica_csp() -> str:
    """CSP do site, do portal e dos painéis (LST-79). Script só de arquivo da própria origem, mais o script fixo do painel
    pelo hash: o painel roda em iframe srcdoc com sandbox, que herda esta política. Estilo inline segue liberado
    (atributos style= nas telas), e as fontes do painel vêm do Google Fonts."""
    import base64
    import hashlib

    from .painel_html import _SCRIPT

    hash_painel = base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode()
    return "; ".join((
        "default-src 'self'",
        f"script-src 'self' 'sha256-{hash_painel}'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob:",
        "connect-src 'self'",
        "frame-src 'self' blob:",
        "frame-ancestors 'none'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ))


CABECALHOS_SEGURANCA = {
    "X-Frame-Options": "DENY",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
CSP = _politica_csp()
SEM_CSP = ("/docs", "/redoc")  # Swagger e ReDoc do FastAPI carregam script de CDN e inline


@app.middleware("http")
async def cabecalhos_seguranca(request, call_next):
    """Cinco cabeçalhos em toda resposta (LST-79); quem já definiu o seu (ex.: rota específica) mantém."""
    resposta = await call_next(request)
    for nome, valor in CABECALHOS_SEGURANCA.items():
        resposta.headers.setdefault(nome, valor)
    if not request.url.path.startswith(SEM_CSP):
        resposta.headers.setdefault("Content-Security-Policy", CSP)
    return resposta


NAO_MEDIR = ("/saude", "/web/", "/site", "/favicon", "/robots.txt", "/sitemap.xml")


def _gravar_metrica(status: int, ms: int, metodo: str, rota: str, tem_login: bool, caminho: str, erro: str | None) -> None:
    """Conta a requisição e, se for erro que alguém viu, guarda o erro. Falha ao gravar nunca derruba nada."""
    try:
        banco.registrar_metrica(status, ms)
        # erros que alguém viu (26/11): 401 de quem não está logado não conta
        sem_login = status == 401 and not tem_login and caminho != "/api/login"
        if status >= 400 and not sem_login and metodo != "HEAD":  # HEAD / é a verificação do Render
            banco.registrar_erro(metodo, rota, status, erro)
    except Exception as e:  # noqa: BLE001
        log.warning("métrica não gravada: %s", type(e).__name__)


@app.middleware("http")
async def medir(request, call_next):
    """Conta requisições, 4xx, 5xx e latência por hora (LST-26). A gravação vai depois da resposta (LST-78): no
    Postgres ela custava idas ao banco que o usuário esperava."""
    from starlette.background import BackgroundTask, BackgroundTasks
    from starlette.concurrency import run_in_threadpool

    inicio = time.perf_counter()
    medir_esta = not request.url.path.startswith(NAO_MEDIR)

    def dados(status: int) -> tuple:
        rota = getattr(request.scope.get("route"), "path", request.url.path)
        return (status, int((time.perf_counter() - inicio) * 1000), request.method, rota, "authorization" in request.headers,
                request.url.path, getattr(request.state, "erro", None))

    try:
        resposta = await call_next(request)
    except Exception as e:
        request.state.erro = f"{type(e).__name__}: {e}"
        if medir_esta:
            await run_in_threadpool(_gravar_metrica, *dados(500))
        raise
    if medir_esta:
        tarefa = BackgroundTask(_gravar_metrica, *dados(resposta.status_code))
        if resposta.background is None:
            resposta.background = tarefa
        else:
            junto = BackgroundTasks()
            junto.add_task(resposta.background.func, *resposta.background.args, **resposta.background.kwargs)
            junto.add_task(_gravar_metrica, *tarefa.args)
            resposta.background = junto
    return resposta


@app.exception_handler(HTTPException)
async def guardar_motivo(request, exc: HTTPException):  # noqa: ANN201
    """Guarda a mensagem devolvida ao usuário para o registro de erros; a resposta é a padrão do FastAPI."""
    from fastapi.exception_handlers import http_exception_handler

    request.state.erro = str(exc.detail)
    return await http_exception_handler(request, exc)


class Sessao(BaseModel):
    email: str
    tenant: str
    papel: str
    trocar_senha: bool = False


def sessao_para_troca(authorization: Annotated[str | None, Header()] = None) -> Sessao:
    """Aceita também quem está com senha provisória: só para trocar a senha e ver quem é."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "faça login")
    carga = ler_token(cfg.segredo, authorization[7:])
    if not carga:
        raise HTTPException(401, "sessão expirada")
    return Sessao(email=carga["e"], tenant=carga["t"], papel=carga["p"], trocar_senha=bool(carga.get("m")))


def sessao(s: Annotated[Sessao, Depends(sessao_para_troca)]) -> Sessao:
    if s.trocar_senha:  # senha provisória: nada além da troca (LST-32)
        raise HTTPException(403, "troque a senha provisória antes de continuar")
    return s


def plataforma(s: Annotated[Sessao, Depends(sessao)]):  # noqa: ANN201
    p = Plataforma(cfg, banco.repo(s.tenant, s.email, s.papel), espelho)
    yield p
    try:  # o que a requisição gravou vai para o Storage (plano B, ADR 0009)
        p.sincronizar()
    except Exception as e:  # noqa: BLE001
        log.error("espelho: falha ao sincronizar %s: %s", s.tenant, type(e).__name__)


def _papel(s: Sessao, permitidos: set[str]) -> None:
    if s.papel not in permitidos:
        raise HTTPException(403, f"papel '{s.papel}' não pode fazer isso")


@app.get("/saude")
def saude() -> dict:
    """Verificação de saúde do Cloud Run: sem login, sem detalhe interno."""
    try:
        banco.ping()
        estado = "ok"
    except Exception:  # noqa: BLE001
        estado = "erro"
    if estado != "ok":
        raise HTTPException(503, "banco indisponível")
    return {"estado": "ok", "versao": app.version, "banco": estado}


class Login(BaseModel):
    email: str
    senha: str


@app.get("/api/config")
def config_publica() -> dict:
    """O que a tela de login precisa saber antes de alguém entrar (LST-55, A5): contas de demonstração só fora de produção."""
    return {"contas_demo": os.environ.get("LASTRO_AMBIENTE", "local") != "producao"}


limite_login = LimiteLogin()


@app.post("/api/login")
def login(dados: Login, request: Request) -> dict:
    ip = _ip(request)
    espera = limite_login.espera(dados.email, ip)
    if espera:  # LST-76: barrado mesmo com a senha certa, e fica no rastro da empresa dona do e-mail
        tenant = banco.tenant_do_email(dados.email)
        if tenant:
            banco.repo(tenant, dados.email.lower(), "admin").registrar(dados.email.lower(), "login_barrado", {"ip": ip, "espera_s": espera})
        raise HTTPException(429, f"muitas tentativas; tente de novo em {espera} s", headers={"Retry-After": str(espera)})
    u = banco.autenticar(dados.email, dados.senha)
    if not u:
        limite_login.falhou(dados.email, ip)
        raise HTTPException(401, "e-mail ou senha inválidos")
    limite_login.acertou(dados.email)
    trocar = bool(u.get("trocar_senha"))
    return {"token": emitir_token(cfg.segredo, u["email"], u["tenant_id"], u["papel"], trocar_senha=trocar),
            "nome": u["nome"], "papel": u["papel"], "tenant": u["tenant_id"], "empresa": u.get("empresa") or u["tenant_id"],
            "trocar_senha": trocar}  # LST-60: a tela mostra o nome da empresa, não o identificador interno


# ---- Conta e equipe (LST-32) -------------------------------------------------------------

class TrocaSenha(BaseModel):
    atual: str
    nova: str


@app.post("/api/conta/senha")
def trocar_senha(dados: TrocaSenha, s: Annotated[Sessao, Depends(sessao_para_troca)]) -> dict:
    try:
        ok = banco.trocar_senha(s.email, dados.atual, dados.nova)
    except SenhaInvalida as e:
        raise HTTPException(400, str(e)) from e
    if not ok:
        raise HTTPException(403, "senha atual incorreta")
    banco.repo(s.tenant, s.email, s.papel).registrar(s.email, "trocou_senha", {})
    return {"token": emitir_token(cfg.segredo, s.email, s.tenant, s.papel), "trocar_senha": False}


class Convite(BaseModel):
    email: str
    nome: str
    papel: str = "demandante"


@app.get("/api/usuarios")
def listar_usuarios(s: Annotated[Sessao, Depends(sessao)]) -> list[dict]:
    _papel(s, {"admin"})
    return banco.usuarios(s.tenant)


@app.post("/api/usuarios")
def convidar(dados: Convite, s: Annotated[Sessao, Depends(sessao)]) -> dict:
    """Cria o usuário (ou gera nova senha provisória) na empresa do admin. A senha volta uma única vez."""
    _papel(s, {"admin"})
    email = dados.email.strip().lower()
    if dados.papel not in modulos.PAPEIS or "@" not in email or not dados.nome.strip():
        raise HTTPException(400, "e-mail, nome ou papel inválidos")
    try:
        senha = banco.senha_provisoria(s.tenant, email, dados.nome.strip(), dados.papel)
    except PermissionError as e:
        raise HTTPException(409, "este e-mail já está em uso") from e  # não diz em qual empresa
    banco.repo(s.tenant, s.email, s.papel).registrar(s.email, "gerou_senha_provisoria", {"usuario": email, "papel": dados.papel})
    return {"email": email, "papel": dados.papel, "senha_provisoria": senha}


# ---- Plataforma modular (LST-61, ADR 0012): módulos ligados, papéis e cota grátis -------------------

def _modulo(s: Sessao, p: Plataforma, modulo: str, acao: str) -> None:
    try:
        modulos.exigir(p.repo.modulos(), s.papel, modulo, acao)
    except PermissionError as e:
        raise HTTPException(403, str(e)) from e


def _analises_ligado(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> None:
    """LST-80: toda rota de demanda (leitura inclusive) exige o módulo Análises ligado."""
    _modulo(s, p, "analises", "ver")


ANALISES = [Depends(_analises_ligado)]


def _ler(s: Sessao, p: Plataforma, *alternativas: tuple[str, str]) -> None:
    """LST-80: leitura liberada se o papel puder (módulo, ação) em pelo menos uma alternativa do catálogo."""
    ultimo: HTTPException | None = None
    for modulo, acao in alternativas:
        try:
            _modulo(s, p, modulo, acao)
            return
        except HTTPException as e:
            ultimo = e
    assert ultimo is not None
    raise ultimo


def em_lote(f):  # noqa: ANN001, ANN201
    """Leituras de uma tela numa transação só do Postgres (LST-78). O endpoint precisa receber `p` (Plataforma)."""
    import functools

    @functools.wraps(f)
    def envolto(*a, **k):  # noqa: ANN002, ANN003, ANN202
        with k["p"].repo.lote():
            return f(*a, **k)

    return envolto


def _cota(p: Plataforma, modulo: str, recurso: str) -> None:
    try:
        modulos.conferir_cota(modulo, recurso, p.repo.uso_cota().get(recurso, 0))
    except modulos.CotaEsgotada as e:
        raise HTTPException(429, str(e)) from e


@app.get("/api/me")
@em_lote
def me(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """O que o portal precisa para montar o menu: empresa, papel e, por módulo ligado, o que este papel pode fazer."""
    return {"email": s.email, "papel": s.papel, "papel_texto": modulos.PAPEIS.get(s.papel, s.papel), "tenant": s.tenant,
            "empresa": _nome_empresa(s.tenant), "modulos": modulos.permissoes(escolhas := p.repo.modulos(), s.papel),
            "menu": modulos.menu(escolhas, s.papel), "em_breve": [{"id": m.id, "nome": m.nome, "icone": m.icone, "descricao": m.descricao}
                                                                for m in modulos.MODULOS.values() if m.estado != "disponivel"]}


@app.get("/api/inicio")
@em_lote
def tela_inicio(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Tela inicial do dono (LST-63): números das análises aprovadas, o que precisa de atenção (só o que o papel
    resolve) e os primeiros passos. Uma chamada só, montada sobre o que já existe."""
    from . import inicio

    _modulo(s, p, "inicio", "ver")
    escolhas = p.repo.modulos()
    demandas = p.repo.demandas() if modulos.ligados(escolhas)["analises"] else []
    cargas = p.repo.cargas() if s.papel == "admin" else []
    equipe = {u["email"]: u["nome"] for u in banco.usuarios(s.tenant)}
    alertas_ind = []
    if "indicadores" in modulos.permissoes(escolhas, s.papel):  # LST-64: alertas do último cálculo de cada indicador
        for ind in p.repo.indicadores():
            ult = p.repo.valores_indicador(ind["id"], 1)
            alertas_ind += [a | {"indicador": ind["id"]} for a in (ult[-1]["alertas"] if ult else [])]
    if "crm" in modulos.permissoes(escolhas, s.papel):  # LST-67: atividades vencidas e de hoje do próprio usuário
        alertas_ind += [a | {"indicador": "atividades", "rota": "crm"} for a in banco.crm(s.tenant, s.email, s.papel).atencao()]
    if "tarefas" in modulos.permissoes(escolhas, s.papel):  # LST-68: tarefas atrasadas e do dia do próprio usuário
        at = banco.tarefas(s.tenant, s.email, s.papel).atencao()
        if at["atrasadas"]:
            alertas_ind.append({"tipo": "tarefas", "nivel": "erro", "rota": "tarefas", "indicador": "atrasadas",
                                "texto": f"{at['atrasadas']} {'tarefa atrasada' if at['atrasadas'] == 1 else 'tarefas atrasadas'}"})
        if at["hoje"]:
            alertas_ind.append({"tipo": "tarefas", "nivel": "acao", "rota": "tarefas", "indicador": "minhas",
                                "texto": f"{at['hoje']} {'tarefa' if at['hoje'] == 1 else 'tarefas'} para hoje"})
        if "gerenciar" in modulos.permissoes(escolhas, s.papel)["tarefas"]:  # "criar ação" ao lado do alerta de indicador
            for a in alertas_ind:
                if isinstance(a.get("indicador"), int) and not a.get("rota"):
                    a["acao"] = {"origem": "indicador", "origem_id": a["indicador"]}
    if s.papel == "admin":  # LST-66: e-mails que a cota do dia segurou
        from . import emails

        aviso = emails.aviso_cota(banco, s.tenant)
        if aviso:
            alertas_ind.append(aviso | {"indicador": None, "rota": "conta"})
    r = inicio.montar(demandas, cargas, p.repo.uso_cota(), escolhas, s.papel, len(p.repo.fontes()),
                      len(equipe) if s.papel == "admin" else 0, alertas_ind)
    for n in r["numeros"]:  # o revisor é gravado pelo e-mail; a tela mostra o nome
        n["revisor"] = equipe.get(n["revisor"], n["revisor"])
    return r


# ---- Indicadores com metas e alertas (LST-64) ------------------------------------------------

def _indicador_publico(p: Plataforma, ind: dict) -> dict:
    hist = p.repo.valores_indicador(ind["id"], 12)
    atual = hist[-1] if hist else None
    med = ind["medida"]
    return {"id": ind["id"], "nome": ind["nome"], "demanda_id": ind["demanda_id"], "origem": ind.get("origem") or "analise",
            "fonte_id": ind.get("fonte_id"), "periodo": ind["periodo"], "meta": ind["meta"], "sentido": ind["sentido"], "medida": med.get("nome"),
            "razao": med.get("agregacao") == "razao" or med.get("formato") == "pct", "moeda": eh_moeda(med), "atual": atual, "historico": [h["valor"] for h in hist]}


@app.get("/api/indicadores")
@em_lote
def listar_indicadores(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _modulo(s, p, "indicadores", "ver")
    out: dict = {"indicadores": [_indicador_publico(p, i) for i in p.repo.indicadores()],
                 "pode_gerenciar": modulos.MODULOS["indicadores"].pode(s.papel, "gerenciar")}
    if out["pode_gerenciar"]:
        out["analises"] = [{"id": d["id"], "pergunta": d["pergunta"]} for d in p.repo.demandas() if d["status"] == "aprovada"]
        out["cota"] = next(c for c in modulos.catalogo(p.repo.modulos(), p.repo.uso_cota()) if c["id"] == "indicadores")["cotas"][0]
        out["fontes"] = [{"id": f["id"], "nome": f["nome"]} for f in p.repo.fontes()]
        out["pode_livre"] = s.papel == "admin"  # configuração livre: só o admin (grill de 01/12)
        if out["pode_livre"]:
            from .modelos_setor import AGREGACOES_LIVRES, AVISO_LIVRE

            out["aviso_livre"], out["agregacoes_livres"] = AVISO_LIVRE, list(AGREGACOES_LIVRES)
    return out


@app.get("/api/modelos")
def modelos_para_fonte(fonte_id: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """LST-65: os modelos do setor comércio e serviços que cabem nesta fonte, com as colunas sugeridas e as colunas dela."""
    from . import modelos_setor

    _modulo(s, p, "indicadores", "gerenciar")
    fontes = p.repo.fontes([fonte_id])
    if not fontes:
        raise HTTPException(404, "fonte não encontrada")
    try:
        cols = modelos_setor.colunas_de(fontes[0], p.pasta / "propostas" / str(fonte_id))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(409, f"não consegui ler a fonte: {e}") from e
    return {"setor": modelos_setor.SETOR, "modelos": modelos_setor.propor(cols),
            "colunas": [{"nome": c["nome"], "papel": c["papel"], "valores": c.get("valores", [])} for c in cols]}


class UsarModelo(BaseModel):
    fonte_id: int


@app.post("/api/modelos/{modelo_id}/usar")
def usar_modelo(modelo_id: str, dados: UsarModelo, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Abre a análise do modelo: a pergunta e as colunas vêm sugeridas; o grill confirma as regras (ADR 0011)."""
    from . import modelos_setor

    _modulo(s, p, "indicadores", "gerenciar")
    _papel(s, PAPEIS_QUE_DEMANDAM)
    _modulo(s, p, "analises", "criar")
    _cota(p, "analises", "analises_mes")
    m = modelos_setor.MODELOS.get(modelo_id)
    fontes = p.repo.fontes([dados.fonte_id])
    if not m or not fontes:
        raise HTTPException(404, "modelo ou fonte não encontrado")
    cols = modelos_setor.colunas_de(fontes[0], p.pasta / "propostas" / str(dados.fonte_id))
    if modelo_id not in {x["id"] for x in modelos_setor.propor(cols)}:
        raise HTTPException(409, f"a fonte não tem as colunas que o modelo {m.nome} precisa")
    try:
        return _resumo(p.abrir(s.email, m.pergunta, [dados.fonte_id], sementes=modelos_setor.sementes(modelo_id, cols)))
    except Exception as e:  # noqa: BLE001
        raise _erro(e) from e


class IndicadorLivre(BaseModel):
    fonte_id: int
    nome: str
    coluna: str
    agregacao: str = "soma"
    data: str | None = None
    filtro_coluna: str | None = None
    filtro_valor: str | None = None
    periodo: str = "total"
    meta: float | None = None
    sentido: str = "maior"
    aceite: bool = False


@app.post("/api/indicadores/livre")
def criar_indicador_livre(dados: IndicadorLivre, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Configuração livre (LST-65): só o admin, só com o aviso de risco aceito; o aceite fica no rastro."""
    from . import indicadores, modelos_setor

    _modulo(s, p, "indicadores", "gerenciar")
    _papel(s, {"admin"})
    if not dados.aceite:
        raise HTTPException(400, "aceite o aviso de risco para criar um indicador pela configuração livre")
    _cota(p, "indicadores", "indicadores")
    if dados.periodo not in indicadores.PERIODOS or dados.sentido not in indicadores.SENTIDOS:
        raise HTTPException(400, "período ou sentido inválido")
    nome = dados.nome.strip()[:80]
    if not nome:
        raise HTTPException(400, "dê um nome ao indicador")
    fontes = p.repo.fontes([dados.fonte_id])
    if not fontes:
        raise HTTPException(404, "fonte não encontrada")
    try:
        cols = modelos_setor.colunas_de(fontes[0], p.pasta / "propostas" / str(dados.fonte_id))
        medida = modelos_setor.medida_livre(cols, dados.coluna, dados.agregacao, dados.data or None, dados.filtro_coluna or None,
                                            dados.filtro_valor, dados.periodo, nome)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    iid = p.repo.criar_indicador(nome, None, medida, dados.periodo, dados.meta, dados.sentido, s.email, origem="livre", fonte_id=dados.fonte_id)
    p.repo.registrar(s.email, "aceitou_risco_config_livre", {"indicador": iid, "nome": nome, "fonte": fontes[0]["nome"],
                                                              "aviso": modelos_setor.AVISO_LIVRE, "config": medida["config"]}, None)
    ind = p.repo.indicador(iid)
    indicadores.atualizar(p, ind)
    return _indicador_publico(p, ind)


class NovoIndicador(BaseModel):
    demanda_id: int
    nome: str = ""
    periodo: str = "mes"
    meta: float | None = None
    sentido: str = "maior"


@app.post("/api/indicadores")
def criar_indicador(dados: NovoIndicador, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import indicadores, paineis

    _modulo(s, p, "indicadores", "gerenciar")
    _cota(p, "indicadores", "indicadores")
    if dados.periodo not in indicadores.PERIODOS or dados.sentido not in indicadores.SENTIDOS:
        raise HTTPException(400, "período ou sentido inválido")
    d = p.repo.demanda(dados.demanda_id)
    if not d:
        raise HTTPException(404, "análise não encontrada")
    if d["status"] != "aprovada":
        raise HTTPException(409, "o indicador nasce de análise aprovada")
    try:
        medida = indicadores.medida_da_analise(d, paineis.atual(p.pasta_demanda(d["id"])))
    except indicadores.IndicadorInvalido as e:
        raise HTTPException(409, str(e)) from e
    nome = dados.nome.strip()[:80] or medida["nome"]
    iid = p.repo.criar_indicador(nome, d["id"], medida, dados.periodo, dados.meta, dados.sentido, s.email)
    ind = p.repo.indicador(iid)
    indicadores.atualizar(p, ind)
    p.repo.registrar(s.email, "criou_indicador", {"indicador": iid, "nome": nome, "periodo": dados.periodo, "meta": dados.meta}, d["id"])
    return _indicador_publico(p, ind)


@app.post("/api/indicadores/{iid}/recalcular")
def recalcular_indicador(iid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import indicadores

    _modulo(s, p, "indicadores", "gerenciar")
    ind = p.repo.indicador(iid)
    if not ind:
        raise HTTPException(404, "indicador não encontrado")
    indicadores.atualizar(p, ind)
    return _indicador_publico(p, ind)


@app.delete("/api/indicadores/{iid}")
def remover_indicador(iid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _modulo(s, p, "indicadores", "gerenciar")
    if not p.repo.indicador(iid):
        raise HTTPException(404, "indicador não encontrado")
    p.repo.desativar_indicador(iid)  # o histórico fica; o indicador sai da tela
    p.repo.registrar(s.email, "removeu_indicador", {"indicador": iid})
    return {"removido": iid}


@app.get("/api/modulos")
def catalogo_modulos(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Catálogo com o que está ligado e o uso da cota grátis (tela Configurações → Módulos)."""
    _modulo(s, p, "configuracoes", "ver")
    return {"modulos": modulos.catalogo(p.repo.modulos(), p.repo.uso_cota()), "papeis": modulos.PAPEIS}


class EscolhaModulo(BaseModel):
    ligado: bool


@app.put("/api/modulos/{mid}")
def escolher_modulo(mid: str, dados: EscolhaModulo, s: Annotated[Sessao, Depends(sessao)],
                    p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _modulo(s, p, "configuracoes", "gerenciar")
    m = modulos.MODULOS.get(mid)
    if not m:
        raise HTTPException(404, "módulo desconhecido")
    if m.essencial:
        raise HTTPException(409, f"o módulo {m.nome} é essencial e fica sempre ligado")
    if m.estado != "disponivel" and dados.ligado:
        raise HTTPException(409, f"o módulo {m.nome} ainda não está disponível")
    p.repo.definir_modulo(mid, dados.ligado, s.email)
    p.repo.registrar(s.email, "ligou_modulo" if dados.ligado else "desligou_modulo", {"modulo": mid})
    return {"modulos": modulos.catalogo(p.repo.modulos(), p.repo.uso_cota())}


@app.get("/api/eu")
def eu(s: Annotated[Sessao, Depends(sessao_para_troca)]) -> Sessao:
    return s


@app.get("/api/fontes")
def listar_fontes(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _ler(s, p, ("conectores", "ver"), ("analises", "criar"))  # quem abre análise escolhe a fonte
    return [{k: f[k] for k in ("id", "nome", "tipo")} for f in p.repo.fontes()]


@app.post("/api/fontes")
async def enviar_fonte(
    s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], arquivo: UploadFile = File(...), nome: str = Form("")
) -> dict:
    _papel(s, {"admin"})
    _modulo(s, p, "conectores", "gerenciar")
    _cota(p, "conectores", "fontes")
    suf = Path(arquivo.filename or "").suffix.lower()
    if suf not in EXTENSOES:
        raise HTTPException(400, f"formato não suportado; use {sorted(EXTENSOES)}")
    nome = re.sub(r"[^a-z0-9_]+", "_", (nome or Path(arquivo.filename or "fonte").stem).lower()).strip("_") or "fonte"
    limite = int(os.environ.get("LASTRO_UPLOAD_MAX_MB", "50")) * 1024 * 1024
    conteudo = await arquivo.read(limite + 1)
    if len(conteudo) > limite:
        raise HTTPException(413, f"arquivo acima de {limite // (1024 * 1024)} MB; conecte o sistema de origem em vez de enviar o arquivo")
    destino = p.pasta / "fontes" / f"{nome}_{int(time.time())}{suf}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    fid = p.repo.adicionar_fonte(nome, "arquivo", str(destino))
    p.repo.registrar(s.email, "conectou_fonte", {"fonte": nome}, None)
    return {"id": fid, "nome": nome, "modelos": _modelos_da_fonte(p, fid)}


def _modelos_da_fonte(p: Plataforma, fid: int) -> list[dict]:
    """LST-65: ao conectar uma fonte, os modelos prontos que cabem nela. Melhor esforço: fonte ilegível não propõe nada."""
    from . import modelos_setor

    fontes = p.repo.fontes([fid])
    if not fontes:
        return []
    try:
        return modelos_setor.propor(modelos_setor.colunas_de(fontes[0], p.pasta / "propostas" / str(fid)))
    except Exception:  # noqa: BLE001
        return []


class NovaDemanda(BaseModel):
    pergunta: str
    fontes: list[int]


def _resumo(d: dict) -> dict:
    r = d.get("resultado") or {}
    return {
        "id": d["id"], "pergunta": d["pergunta"], "status": d["status"], "autor": d["autor"], "grill": d["grill"],
        "respostas": d["respostas"], "resposta": r.get("resposta"), "auditoria": r.get("auditoria"), "modelo": r.get("modelo"), "revisao": r.get("revisao"),
    } | _rotulos(r.get("resposta"))


def _rotulos(resp: dict | None) -> dict:
    """Nomes legíveis da resposta para a tela (LST-84): colunas cruas viram rótulo com acento; dinheiro sai com R$."""
    if not resp:
        return {}
    medida = resp.get("medida") or ""
    cols = {c: legivel(c[6:] if c.startswith("total_") else c, inicial=True) for c in resp.get("colunas") or []}
    return {"rotulos": {"medida": legivel(medida), "colunas": cols}, "moeda": bool(medida) and eh_moeda({"coluna": medida, "agregacao": "soma"})}


def _erro(e: Exception) -> HTTPException:
    if isinstance(e, (PermissaoNegada, EscritaBloqueada, PermissionError)):
        return HTTPException(403, str(e))
    if isinstance(e, LookupError):
        return HTTPException(404, str(e))
    from .servico import EmAndamento

    if isinstance(e, EmAndamento) or (isinstance(e, ValueError) and str(e).startswith("demanda está em")):
        return HTTPException(409, str(e))  # LST-59: reenvio ou demanda que já passou desta etapa
    return HTTPException(400, str(e))


@app.get("/api/demandas")
@em_lote
def listar(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _modulo(s, p, "analises", "ver")  # LST-80 dentro do lote do LST-78: uma ida, não uma transação à parte
    return [_resumo(d) for d in p.repo.demandas()]


@app.post("/api/demandas", dependencies=ANALISES)
def abrir(dados: NovaDemanda, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, PAPEIS_QUE_DEMANDAM)
    _modulo(s, p, "analises", "criar")
    _cota(p, "analises", "analises_mes")
    try:
        return _resumo(p.abrir(s.email, dados.pergunta, dados.fontes))
    except Exception as e:  # noqa: BLE001
        raise _erro(e) from e


@app.get("/api/demandas/{did}")
@em_lote
def ver(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _modulo(s, p, "analises", "ver")  # LST-80 dentro do lote do LST-78
    d = p.repo.demanda(did)
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    nomes = {u["email"]: u["nome"] for u in banco.usuarios(s.tenant)}  # revisor e eventos gravam o e-mail; a tela mostra o nome
    return _resumo(d) | {"eventos": p.repo.eventos(did), "nomes": nomes}


@app.post("/api/demandas/{did}/grill", dependencies=ANALISES)
def grill(did: int, respostas: dict[str, str], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, PAPEIS_QUE_DEMANDAM)
    try:
        return _resumo(p.responder_grill(did, s.email, respostas))
    except Exception as e:  # noqa: BLE001
        raise _erro(e) from e


@app.post("/api/demandas/{did}/executar", dependencies=ANALISES)
def executar(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, PAPEIS_QUE_DEMANDAM)
    try:
        return _resumo(p.executar(did, s.email))
    except Exception as e:  # noqa: BLE001
        raise _erro(e) from e


class Revisao(BaseModel):
    aprovado: bool
    parecer: str = ""


@app.post("/api/demandas/{did}/revisao", dependencies=ANALISES)
def revisar(did: int, dados: Revisao, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, PAPEIS_QUE_REVISAM)
    try:
        d = p.revisar(did, s.email, dados.aprovado, dados.parecer)
    except Exception as e:  # noqa: BLE001
        raise _erro(e) from e
    if dados.aprovado:  # o gold aprovado entra no BI da empresa (LST-33)
        _republicar(s.tenant, p.repo, p.pasta)
    return _resumo(d)


ARQUIVOS = {"relatorio": "relatorio.html", "notebook": "auditoria_colab.ipynb", "pipeline": "pipeline.py",
            "bigquery": "trilhas/pipeline_bigquery.sql", "azure": "trilhas/pipeline_azure_sql.sql", "athena": "trilhas/pipeline_athena.sql"}


@app.get("/api/demandas/{did}/arquivo/{tipo}", dependencies=ANALISES)
def arquivo(did: int, tipo: str, p: Annotated[Plataforma, Depends(plataforma)]) -> FileResponse:
    if tipo not in ARQUIVOS or not p.repo.demanda(did):
        raise HTTPException(404, "arquivo não encontrado")
    caminho = p.pasta_demanda(did) / ARQUIVOS[tipo]
    if not caminho.exists():
        raise HTTPException(404, "arquivo ainda não gerado")
    return FileResponse(caminho, filename=f"demanda{did}_{Path(ARQUIVOS[tipo]).name}")


@app.get("/api/caixa")
def buscar_caixa(q: str, p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    caixa = p.caixa()
    return {"indice": caixa.indice(), "achados": [t.__dict__ for t in caixa.buscar(q)]}


@app.get("/", response_class=HTMLResponse)
def portal() -> str:
    return (WEB / "index.html").read_text(encoding="utf-8")


app.mount("/web", StaticFiles(directory=WEB), name="web")
SITE = Path(__file__).parent.parent / "site"
if SITE.exists():  # site de apresentação servido pelo Render até existir domínio (LST-23, LST-43)
    app.mount("/site", StaticFiles(directory=SITE, html=True), name="site")


# ---- Conectores SaaS: catálogo, teste de conexão, importação, Postman e sandbox -------------

from datetime import date as _date  # noqa: E402
from datetime import datetime as _datetime
from zoneinfo import ZoneInfo as _ZoneInfo

_FUSO_SITE = _ZoneInfo("America/Sao_Paulo")

from fastapi import Request  # noqa: E402
from fastapi.responses import JSONResponse, Response  # noqa: E402

from .saas import servico as saas_servico  # noqa: E402
from .saas.motor import RelogioReal  # noqa: E402
from .saas.simulador import Simulador  # noqa: E402

_SIMULADORES: dict[str, Simulador] = {}


class TesteConexao(BaseModel):
    entidade: str
    credenciais: dict[str, str]
    variaveis: dict[str, str] = {}
    desde: str | None = None
    modo: str = "sandbox"
    importar: bool = False


@app.get("/api/saas")
def catalogo_saas(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _ler(s, p, ("conectores", "ver"))
    return saas_servico.resumo_catalogo()


# ---- OAuth2 (LST-9): o admin do cliente autoriza uma vez; o token vive só no cofre ----------

def _cliente_oauth() -> httpx.Client:  # trocado nos testes pelo transporte do simulador
    return httpx.Client(timeout=30)


@app.get("/robots.txt", include_in_schema=False)
def robots(request: Request) -> Response:
    """SEO do site (LST-55): só o site é indexável; API, portal e sandbox ficam fora."""
    base = _url_publica(request)
    corpo = (f"User-agent: *\nAllow: /site/\nDisallow: /api/\nDisallow: /web/\nDisallow: /sandbox/\nDisallow: /bi/\n\n"
             f"Sitemap: {base}/sitemap.xml\n")
    return Response(corpo, media_type="text/plain; charset=utf-8")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request) -> Response:
    """Uma URL por página do site; lastmod = data do arquivo publicado."""
    base = _url_publica(request)
    urls = []
    for pagina in sorted(SITE.glob("**/index.html")) if SITE.exists() else []:
        caminho = pagina.parent.relative_to(SITE).as_posix()
        loc = f"{base}/site/" + (f"{caminho}/" if caminho != "." else "")
        dia = _datetime.fromtimestamp(pagina.stat().st_mtime, tz=_FUSO_SITE).date().isoformat()
        urls.append(f"  <url><loc>{loc}</loc><lastmod>{dia}</lastmod></url>")
    corpo = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
             + "\n".join(urls) + "\n</urlset>\n")
    return Response(corpo, media_type="application/xml")


def _url_publica(request: Request) -> str:
    """Endereço público pelo próprio pedido (Host + X-Forwarded-Proto, que o Render envia): vale no Render e no
    domínio próprio. A variável LASTRO_URL_PUBLICA só entra se o pedido não trouxer Host (em 25/11 ela estava com
    um endereço que não existe e mandava o OAuth e o Power BI para o lugar errado)."""
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if not host:
        return (os.environ.get("LASTRO_URL_PUBLICA") or str(request.base_url)).rstrip("/")
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    return f"{proto}://{host}".rstrip("/")


def _contrato_oauth(saas: str) -> dict:
    from . import planilha_bi

    if saas == planilha_bi.SAAS:  # destino do BI (LST-48), não é fonte: fica fora do catálogo de conectores
        return planilha_bi.CONTRATO
    c = saas_servico.CAT.get(saas)
    if not c or c["auth"]["tipo"] != "oauth2_refresh":
        raise HTTPException(404, "sistema sem OAuth2 no catálogo")
    return c


@app.get("/api/saas/{saas}/oauth/iniciar")
def oauth_iniciar(saas: str, request: Request, s: Annotated[Sessao, Depends(sessao)]) -> dict:
    _papel(s, {"admin"})
    contrato = _contrato_oauth(saas)
    try:
        app_oauth = oauth.app_do_ambiente(contrato.get("app_oauth", saas), _url_publica(request))
    except oauth.Credencial as e:
        raise HTTPException(409, str(e)) from e
    state = oauth.emitir_state(cfg.segredo, s.tenant, saas, s.email)
    return {"url": oauth.url_autorizacao(contrato, app_oauth, state)}


@app.get("/oauth/retorno", include_in_schema=False)
def oauth_retorno(request: Request, state: str = "", code: str = "", error: str = "") -> Response:
    """O sistema do cliente volta aqui. O `state` assinado diz de qual empresa e de qual admin é a autorização."""
    try:
        carga = oauth.ler_state(cfg.segredo, state)
        if error or not code:
            raise oauth.Credencial(f"autorização não concedida ({error or 'sem código'})")
        saas = carga["s"]
        contrato = _contrato_oauth(saas)
        with _cliente_oauth() as http:
            tokens = oauth.trocar_codigo(contrato, oauth.app_do_ambiente(contrato.get("app_oauth", saas), _url_publica(request)), code, http)
        cofre.guardar(oauth.nome_no_cofre(carga["t"], saas), tokens.para_cofre())
    except (oauth.Credencial, HTTPException) as e:
        motivo = e.detail if isinstance(e, HTTPException) else str(e)
        return HTMLResponse(f"<p>Não foi possível concluir a autorização: {html.escape(str(motivo))}</p><p><a href='/'>voltar ao Lastro</a></p>", 400)
    banco.repo(carga["t"], carga["e"], "admin").registrar(carga["e"], "autorizou_conector", {"saas": saas})  # sem token
    if saas == "planilha_bi":  # primeira carga da planilha já na volta da autorização (LST-48)
        try:
            _enviar_planilha(carga["t"], carga["e"])
        except Exception as e:  # noqa: BLE001  (a autorização valeu; o envio aparece como erro na tela do BI)
            log.warning("planilha do BI: primeiro envio falhou para %s: %s", carga["t"], type(e).__name__)
    return RedirectResponse("/?autorizado=" + saas, status_code=303)


@app.post("/api/saas/{saas}/testar")
def testar_saas(saas: str, dados: TesteConexao, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    # Modo real: só admin, credencial do cliente (somente leitura), nada é guardado além do laudo.
    gerente = None
    try:
        desde = _date.fromisoformat(dados.desde) if dados.desde else None
        c = saas_servico.CAT.get(saas)
        if dados.modo == "real" and c and c["auth"]["tipo"] == "oauth2_refresh":
            try:
                http = _cliente_oauth()
                gerente = oauth.GerenteToken(c, oauth.app_do_ambiente(saas, ""), cofre, s.tenant, saas, http)
            except oauth.Credencial as e:
                raise HTTPException(409, str(e)) from e
        laudo = saas_servico.testar(
            saas, dados.entidade, dados.credenciais, dados.variaveis, desde, dados.modo, oauth=gerente,
            cliente=gerente.http if gerente else None,
        )
    except (LookupError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    p.repo.registrar(s.email, "testou_conector", {k: v for k, v in laudo.items() if k not in ("_extracao", "amostra")}, None)
    if laudo["ok"] and dados.importar:
        destino = saas_servico.importar_como_fonte(p.pasta, p.repo.tenant, laudo)
        fid = p.repo.adicionar_fonte(f"{saas}_{dados.entidade}", "arquivo", str(destino))
        laudo["fonte_id"] = fid
    laudo.pop("_extracao", None)
    return laudo


@app.get("/api/saas/{saas}/postman")
def postman(saas: str, request: Request, s: Annotated[Sessao, Depends(sessao)]) -> JSONResponse:
    if saas not in saas_servico.CAT:
        raise HTTPException(404, "SaaS fora do catálogo")
    base = str(request.base_url).rstrip("/")
    return JSONResponse(saas_servico.colecao_postman(saas, base), headers={"Content-Disposition": f'attachment; filename="lastro-{saas}.postman_collection.json"'})


# ---- Cargas agendadas (LST-7, plano Operação) ---------------------------------------------

class NovaCarga(BaseModel):
    fonte_id: int
    saas: str
    entidade: str
    variaveis: dict[str, str] = {}
    credenciais: dict[str, str] = {}
    modo: str = "real"
    hora: int = 6
    pacote: str | None = None
    cota_diaria: int | None = None
    chave: str = "id"


def _publica(c: dict, nomes: dict[int, str]) -> dict:
    return {k: c[k] for k in ("id", "fonte_id", "saas", "entidade", "modo", "hora", "cota_diaria", "marca_dagua",
                              "ultima_execucao", "ultimo_status", "ultimo_aviso", "chamadas_no_dia", "ativa")} | {"fonte": nomes.get(c["fonte_id"], "")}


@app.post("/api/cargas")
def criar_carga(dados: NovaCarga, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    if p.politica.plano != "operacao":
        raise HTTPException(403, "carga agendada é do plano Operação")
    contrato = saas_servico.CAT.get(dados.saas)
    if not contrato or dados.entidade not in contrato["entidades"] or dados.modo not in ("real", "sandbox") or not 0 <= dados.hora <= 23:
        raise HTTPException(400, "sistema, entidade, modo ou hora inválidos")
    try:
        cota = dados.cota_diaria or cargas.cota_do_contrato(dados.saas, dados.pacote)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if dados.modo == "real" and contrato["auth"]["tipo"] != "oauth2_refresh":
        if not dados.credenciais:
            raise HTTPException(400, "informe a credencial somente leitura do sistema")
        cofre.guardar(cargas.nome_credencial(s.tenant, dados.saas), json.dumps(dados.credenciais))  # só no cofre
    try:
        # a fonte acabou de ser importada inteira: a próxima carga já pede só o que mudou
        cid = p.repo.criar_carga(dados.fonte_id, dados.saas, dados.entidade, dados.variaveis, dados.chave, dados.modo,
                                 dados.hora, cota, marca_dagua=time.time())
    except PermissionError as e:
        raise HTTPException(404, "fonte não encontrada") from e
    p.repo.registrar(s.email, "agendou_carga", {"carga": cid, "saas": dados.saas, "entidade": dados.entidade, "hora": dados.hora, "cota_diaria": cota})
    nomes = {f["id"]: f["nome"] for f in p.repo.fontes()}
    return _publica(p.repo.carga(cid), nomes)


@app.get("/api/cargas")
def listar_cargas(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _ler(s, p, ("conectores", "ver"))
    nomes = {f["id"]: f["nome"] for f in p.repo.fontes()}
    return [_publica(c, nomes) for c in p.repo.cargas()]


@app.post("/tarefas/cargas", include_in_schema=False)
def tarefa_cargas(request: Request, x_lastro_tarefa: Annotated[str | None, Header()] = None) -> dict:
    """Chamado pelo Cloud Scheduler de hora em hora. Protegido por segredo próprio, não por login."""
    esperado = os.environ.get("LASTRO_TAREFA_SEGREDO", "")
    if len(esperado) < 32:
        raise HTTPException(503, "LASTRO_TAREFA_SEGREDO não configurado")
    if not x_lastro_tarefa or not hmac.compare_digest(x_lastro_tarefa, esperado):
        raise HTTPException(401, "tarefa não autorizada")
    feitas = cargas.executar_devidas(banco, cofre, cfg, cliente=_cliente_oauth, espelho=espelho)
    for tenant in sorted({f["tenant"] for f in feitas if f["status"] == "ok"}):  # fonte nova chega ao BI (LST-33)
        _republicar(tenant, banco.repo(tenant, "agendador@lastro", "admin"), cfg.pasta_tenant(tenant))
    return {"executadas": len(feitas), "por_status": {st: sum(f["status"] == st for f in feitas) for st in ("ok", "cota", "falhou")},
            "emails": _enviar_emails(_url_publica(request))}


def _enviar_emails(url: str) -> dict:
    """Depois das cargas (LST-66): alertas novos e resumos devidos. Falha vira log, nunca derruba a tarefa."""
    from . import emails

    try:
        return emails.rodar(banco, url, cfg.segredo)
    except Exception as e:  # noqa: BLE001
        log.error("emails: passada falhou: %s", type(e).__name__)
        return {"erro": 1}


@app.api_route("/sandbox/{saas}/{caminho:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def sandbox(saas: str, caminho: str, request: Request) -> Response:
    """API simulada, sem login do Lastro: é o alvo do Postman e de testes externos. Nada aqui toca dado real."""
    if saas not in saas_servico.CAT:
        return JSONResponse({"erro": "SaaS fora do catálogo"}, status_code=404)
    sim = _SIMULADORES.setdefault(saas, Simulador(saas, n=180, relogio=RelogioReal()))
    corpo = None
    if await request.body():
        try:
            corpo = await request.json()
        except ValueError:
            return JSONResponse({"erro": "corpo não é JSON"}, status_code=400)
    st, cab, resp = sim.responder(request.method, "/" + caminho, dict(request.query_params), dict(request.headers), corpo)
    if resp is None:
        return Response(status_code=st, headers=cab)
    return JSONResponse(resp, status_code=st, headers=cab)


# ---- BI self-service por empresa (LST-33) -------------------------------------------------

def _bi() -> AcessoBI:
    try:
        return AcessoBI(banco, os.environ.get("LASTRO_BANCO_URL", ""))
    except BIIndisponivel as e:
        raise HTTPException(409, str(e)) from e


def _republicar(tenant: str, repo: object, pasta: Path) -> None:
    """Atualiza o BI da empresa se ele estiver ligado. Falha vira log: nunca derruba a aprovação ou a carga."""
    try:
        bi = AcessoBI(banco, os.environ.get("LASTRO_BANCO_URL", ""))
        acesso = bi.acesso(tenant)
        if acesso and acesso["ativo"]:
            bi.publicar(tenant, repo, pasta)
            if _planilha_autorizada(tenant):  # LST-48: a planilha do Data Studio acompanha a aprovação e a carga
                _enviar_planilha(tenant)
    except BIIndisponivel:
        return
    except Exception as e:  # noqa: BLE001
        log.error("bi: falha ao republicar %s: %s", tenant, type(e).__name__)


def _estado_bi(bi: AcessoBI, tenant: str) -> dict:
    a = bi.acesso(tenant)
    if not a:
        return {"disponivel": True, "ligado": False}
    return {"disponivel": True, "ligado": a["ativo"], "conexao": bi.conexao(a["nome"]),
            "chave_ativa": a.get("chave_ativa", False),
            "planilha": {"autorizada": bool(cofre.ler(oauth.nome_no_cofre(tenant, "planilha_bi"))), "id": a.get("planilha_id"),
                         "url": f"https://docs.google.com/spreadsheets/d/{a['planilha_id']}/edit" if a.get("planilha_id") else None,
                         "enviada_em": a["planilha_enviada_em"].isoformat() if a.get("planilha_enviada_em") else None},
            "chave_criada_em": a["chave_criada_em"].isoformat() if a.get("chave_criada_em") else None,
            "chave_usada_em": a["chave_usada_em"].isoformat() if a.get("chave_usada_em") else None,
            "senha_trocada_em": a["senha_trocada_em"].isoformat(),
            "publicado_em": a["publicado_em"].isoformat() if a["publicado_em"] else None, "tabelas": a["tabelas"]}


@app.get("/api/bi")
def estado_bi(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    _modulo(s, p, "bi", "ver")
    try:
        bi = AcessoBI(banco, os.environ.get("LASTRO_BANCO_URL", ""))
    except BIIndisponivel as e:
        return {"disponivel": False, "motivo": str(e)}
    return _estado_bi(bi, s.tenant)


@app.get("/api/bi/conferencia")
def conferencia_bi(s: Annotated[Sessao, Depends(sessao)]) -> dict:
    """Tela "Conectar ao BI" (LST-49): total de controle por tabela publicada e os erros conhecidos por ferramenta."""
    from . import bi_erros

    _papel(s, {"admin"})
    bi = _bi()
    a = bi.acesso(s.tenant)
    if not a or not a["ativo"]:
        raise HTTPException(409, "ligue o BI da empresa para conferir as tabelas")
    return {"tabelas": bi.totais(a["nome"]), "ferramentas": bi_erros.FERRAMENTAS, "erros": bi_erros.ERROS}


@app.get("/api/bi/erros")
def buscar_erro_bi(texto: str, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Colei a mensagem do BI: o que faço? Devolve os erros conhecidos que batem com o texto."""
    _ler(s, p, ("bi", "ver"))
    from . import bi_erros

    return {"erros": bi_erros.buscar(texto[:2000])}


@app.post("/api/bi/credencial")
def credencial_bi(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Liga o BI ou troca a senha. A senha volta só nesta resposta."""
    _papel(s, {"admin"})
    bi = _bi()
    primeira = bi.acesso(s.tenant) is None
    cred = bi.gerar_credencial(s.tenant)
    p.repo.registrar(s.email, "gerou_credencial_bi" if primeira else "trocou_senha_bi", {"usuario": cred["usuario"]})
    publicado = bi.publicar(s.tenant, p.repo, p.pasta) if primeira else None
    teste = bi.testar(cred)  # entra como o BI entraria: confirma pooler, senha e só leitura
    p.repo.registrar(s.email, "testou_credencial_bi", {"ok": teste["ok"], "detalhe": teste["detalhe"]})
    return {"credencial": cred, "publicado": publicado, "teste": teste}


@app.post("/api/bi/publicar")
def publicar_bi(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    try:
        r = _bi().publicar(s.tenant, p.repo, p.pasta)
    except BIIndisponivel as e:
        raise HTTPException(409, str(e)) from e
    p.repo.registrar(s.email, "publicou_bi", {"tabelas": len(r["tabelas"]), "avisos": r["avisos"]})
    if _planilha_autorizada(s.tenant):  # a planilha do Data Studio acompanha cada publicação (LST-48)
        try:
            r["planilha"] = _enviar_planilha(s.tenant, s.email)
        except Exception as e:  # noqa: BLE001
            r["avisos"] = [*r["avisos"], f"planilha Google não foi atualizada: {e}"]
    return r


@app.post("/api/bi/chave")
def chave_bi(request: Request, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Chave de leitura do BI por HTTPS (LST-47). Gera ou troca; a chave volta só nesta resposta."""
    _papel(s, {"admin"})
    try:
        chave = _bi().gerar_chave(s.tenant)
    except BIIndisponivel as e:
        raise HTTPException(409, str(e)) from e
    p.repo.registrar(s.email, "gerou_chave_bi", {})
    return {"chave": chave, "cabecalho": CABECALHO_CHAVE, "base": f"{_url_publica(request)}/bi/v1/"}


@app.delete("/api/bi/chave")
def revogar_chave_bi(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    _bi().revogar_chave(s.tenant)
    p.repo.registrar(s.email, "revogou_chave_bi", {})
    return {"chave_ativa": False}


# ---- BI por HTTPS (LST-47): o Power BI lê as tabelas publicadas sem certificado do Supabase e sem gateway ----
CABECALHO_CHAVE = "X-Lastro-Chave"


def _pela_chave(chave: str | None, agente: str | None = None) -> tuple[AcessoBI, dict]:
    try:
        bi = _bi()
    except HTTPException:
        raise HTTPException(404, "BI por HTTPS indisponível neste servidor") from None
    dono = bi.pela_chave(chave or "", agente or "")
    if not dono:
        raise HTTPException(401, f"chave de leitura ausente ou inválida (cabeçalho {CABECALHO_CHAVE})")
    return bi, dono


@app.get("/bi/v1/", response_class=Response)
def bi_https_raiz() -> Response:
    """Sem chave e sem dado: o Power BI Service testa a URL base ao salvar a credencial 'Anônimo'."""
    return Response("Lastro · BI por HTTPS. Use /bi/v1/<tabela>.parquet com o cabeçalho X-Lastro-Chave.\n", media_type="text/plain")


@app.get("/bi/v1/tabelas")
def bi_https_tabelas(x_lastro_chave: Annotated[str | None, Header()] = None,
                     user_agent: Annotated[str | None, Header()] = None) -> dict:
    bi, dono = _pela_chave(x_lastro_chave, user_agent)
    return {"tabelas": bi.tabelas_publicadas(dono["nome"])}


@app.get("/bi/v1/{tabela}.parquet")
def bi_https_tabela(tabela: str, x_lastro_chave: Annotated[str | None, Header()] = None,
                    user_agent: Annotated[str | None, Header()] = None) -> Response:
    bi, dono = _pela_chave(x_lastro_chave, user_agent)
    try:
        dados = bi.parquet(dono["nome"], tabela)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    return Response(dados, media_type="application/vnd.apache.parquet",
                    headers={"Content-Disposition": f'attachment; filename="{tabela}.parquet"', "Cache-Control": "no-store"})


# ---- BI sem atrito C (LST-48): tabelas prontas numa planilha Google do cliente, para o Data Studio ----------

def _enviar_planilha(tenant: str, email: str = "lastro") -> dict:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from . import planilha_bi

    bi = _bi()
    a = bi.acesso(tenant)
    if not a or not a["ativo"]:
        raise BIIndisponivel("Ligue o BI da empresa antes de enviar para a planilha")
    http = _cliente_oauth()
    try:
        tabelas = {t: bi.linhas(a["nome"], t) for t in bi.tabelas_publicadas(a["nome"]) if t.startswith(planilha_bi.PREFIXO)}
        agora = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
        r = planilha_bi.enviar(_planilha_google(tenant, http), tabelas, a.get("planilha_id"), f"Lastro · BI · {_nome_empresa(tenant)}", agora)
    finally:
        http.close()
    bi.marcar_planilha(tenant, r["planilha_id"])
    banco.repo(tenant, email, "admin").registrar(email, "enviou_planilha_bi", {"abas": len(r["abas"]), "avisos": r["avisos"]})
    return r


def _nome_empresa(tenant: str) -> str:
    """Nome de exibição da empresa (LST-60): o identificador interno não aparece para o cliente."""
    return banco.nome_tenant(tenant) or tenant


def _planilha_google(tenant: str, http: Any) -> Any:
    """Cliente da Sheets API com o token da empresa (renova sozinho)."""
    from . import planilha_bi

    g = oauth.GerenteToken(planilha_bi.CONTRATO, oauth.app_do_ambiente(planilha_bi.CONTRATO["app_oauth"], ""),
                           cofre, tenant, planilha_bi.SAAS, http)

    def token(forcar: bool = False) -> str:
        if forcar:
            g.forcar_renovacao()
        return g.token()

    return planilha_bi.Planilha(http, token)


def _planilha_autorizada(tenant: str) -> bool:
    return bool(cofre.ler(oauth.nome_no_cofre(tenant, "planilha_bi")))


@app.post("/api/bi/planilha/autorizar")
def autorizar_planilha(request: Request, s: Annotated[Sessao, Depends(sessao)]) -> dict:
    """URL do consentimento do Google (escopo drive.file: só a planilha que o Lastro criar)."""
    _papel(s, {"admin"})
    return oauth_iniciar("planilha_bi", request, s)


@app.post("/api/bi/planilha/enviar")
def enviar_planilha(s: Annotated[Sessao, Depends(sessao)]) -> dict:
    from . import planilha_bi

    _papel(s, {"admin"})
    try:
        return _enviar_planilha(s.tenant, s.email)
    except (BIIndisponivel, oauth.Credencial) as e:
        raise HTTPException(409, str(e)) from e
    except planilha_bi.ErroPlanilha as e:
        raise HTTPException(502, str(e)) from e


@app.delete("/api/bi/planilha")
def desconectar_planilha(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Esquece a autorização e a planilha. A planilha continua no Drive do cliente (é dele)."""
    _papel(s, {"admin"})
    cofre.guardar(oauth.nome_no_cofre(s.tenant, "planilha_bi"), "")
    _bi().marcar_planilha(s.tenant, None)
    p.repo.registrar(s.email, "desconectou_planilha_bi", {})
    return {"autorizada": False}


@app.delete("/api/bi/credencial")
def desligar_bi(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, {"admin"})
    _bi().desligar(s.tenant)
    p.repo.registrar(s.email, "desligou_bi", {})
    return {"ligado": False}


@app.get("/api/fontes/{fid}/exportar")
def exportar_fonte(fid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)],
                   formato: str = "csv") -> FileResponse:
    """Cópia da fonte em CSV ou Parquet, para BI sem conector de banco. A fonte original não é tocada."""
    import tempfile

    import duckdb

    from .bi import _rel_arquivo, ident

    _papel(s, PAPEIS_QUE_DEMANDAM)
    if formato not in {"csv", "parquet"}:
        raise HTTPException(400, "formato deve ser csv ou parquet")
    fonte = p.repo.fontes([fid])
    if not fonte or fonte[0]["tipo"] != "arquivo" or not Path(fonte[0]["caminho"]).exists():
        raise HTTPException(404, "fonte não encontrada (só fontes de arquivo exportam)")
    destino = Path(tempfile.mkdtemp(prefix="lastro-exp-")) / f"{ident(fonte[0]['nome'], 'fonte')}.{formato}"
    con = duckdb.connect()
    try:
        rel = _rel_arquivo(Path(fonte[0]["caminho"]))(con)
        rel.write_csv(str(destino), header=True) if formato == "csv" else rel.write_parquet(str(destino))
    finally:
        con.close()
    p.repo.registrar(s.email, "exportou_fonte", {"fonte": fid, "formato": formato})
    tipo = "text/csv" if formato == "csv" else "application/vnd.apache.parquet"
    return FileResponse(destino, media_type=tipo, filename=destino.name)


# ---- Painel da demanda (LST-34): o agente monta e edita; HTML e Power BI saem da mesma especificação ----

def _painel_ctx(did: int, p: Plataforma) -> tuple[dict, Path, dict]:
    from . import paineis

    d = p.repo.demanda(did)
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    if d["status"] != "aprovada":
        raise HTTPException(409, "o painel nasce do gold aprovado: aprove a demanda antes")
    gold = p.pasta_demanda(did) / "gold"
    try:
        cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    except paineis.PedidoInvalido as e:
        raise HTTPException(409, str(e)) from e
    return d, gold, cat


def _salvar_painel(p: Plataforma, did: int, spec: dict, gold: Path) -> None:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from . import paineis

    pasta = p.pasta_demanda(did)
    paineis.gravar(pasta, spec)
    agora = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
    (paineis.pasta(pasta) / "painel.html").write_text(paineis.html_painel(spec, gold, agora), encoding="utf-8")


@app.get("/api/demandas/{did}/painel", dependencies=ANALISES)
def ver_painel(did: int, p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import paineis

    _, _, cat = _painel_ctx(did, p)
    pasta = p.pasta_demanda(did)
    return {"spec": paineis.atual(pasta), "versoes": paineis.versoes(pasta),
            "opcoes": {"colunas": cat["medidas"], "eixos": cat["dimensoes"] + cat["tempo"],
                       "agregacoes": sorted(paineis.AGREGACOES), "tipos": sorted(paineis.TIPOS)}}


@app.post("/api/demandas/{did}/painel", dependencies=ANALISES)
def criar_painel(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import paineis

    _papel(s, PAPEIS_QUE_DEMANDAM)
    d, gold, _ = _painel_ctx(did, p)
    if paineis.atual(p.pasta_demanda(did)):
        raise HTTPException(409, "esta demanda já tem painel: peça mudanças a ele")
    try:
        spec = paineis.inicial(d, gold)
    except paineis.PedidoInvalido as e:
        raise HTTPException(400, str(e)) from e
    _salvar_painel(p, did, spec, gold)
    p.repo.registrar("designer", "criou_painel", {"versao": 1, "visuais": [v["titulo"] for v in spec["visuais"]], "pedido_por": s.email}, did)
    return spec


class MudancaPainel(BaseModel):
    pedido: str | None = None  # em português: "adicione um gráfico de barras de valor vendido por estado"
    op: dict | None = None  # ou a operação já estruturada (formulário do portal)


@app.post("/api/demandas/{did}/painel/mudancas", dependencies=ANALISES)
def mudar_painel(did: int, dados: MudancaPainel, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import paineis

    _papel(s, PAPEIS_QUE_DEMANDAM)
    _, gold, cat = _painel_ctx(did, p)
    spec = paineis.atual(p.pasta_demanda(did))
    if not spec:
        raise HTTPException(409, "crie o painel antes de pedir mudanças")
    try:
        op = dados.op or paineis.interpretar(dados.pedido or "", spec, cat)
        novo, frase = paineis.mudar(spec, op, cat)
    except paineis.PedidoInvalido as e:
        p.repo.registrar("designer", "recusou_mudanca_painel", {"pedido": dados.pedido or dados.op, "motivo": str(e), "pedido_por": s.email}, did)
        raise HTTPException(400, str(e)) from e
    _salvar_painel(p, did, novo, gold)
    p.repo.registrar("designer", "alterou_painel", {"versao": novo["versao"], "mudanca": frase, "pedido": dados.pedido or op, "pedido_por": s.email}, did)
    return novo


PAPEIS_DA_PREVIA = ("revisor", "admin")


def _demanda_visivel(did: int, s: Sessao, p: Plataforma) -> dict:
    """Dashboard e 'Pergunte' (LST-57): aprovada para todos da empresa; em revisão, só revisor e admin (prévia)."""
    d = p.repo.demanda(did)  # o repo já é da empresa do login: outra empresa recebe 404
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    if d["status"] == "em_revisao":
        if s.papel not in PAPEIS_DA_PREVIA:
            raise HTTPException(403, "o dashboard aparece depois que o revisor de negócio aprovar a demanda")
    elif d["status"] != "aprovada":
        raise HTTPException(409, "o dashboard nasce do resultado conferido: rode a demanda antes")
    return d


def _nome_llm(tenant: str) -> str:
    return f"lastro:{tenant}:llm:gemini"


class Pergunta(BaseModel):
    pergunta: str = Field(max_length=300)


@app.post("/api/demandas/{did}/pergunte", dependencies=ANALISES)
def pergunte(did: int, dados: Pergunta, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Pedido em português → gráfico sobre os dados da demanda. A LLM só vê a pergunta e os nomes das colunas."""
    from . import paineis
    from . import pergunte as pg
    from .rapido import nucleo

    d = _demanda_visivel(did, s, p)
    gold = p.pasta_demanda(did) / "gold"
    try:
        cat = paineis.catalogo(gold, d["resultado"]["modelo"])
    except paineis.PedidoInvalido as e:
        raise HTTPException(409, str(e)) from e
    proprio = json.loads(cofre.ler(_nome_llm(s.tenant)) or "{}")
    try:
        r = pg.responder(did, gold, cat, dados.pergunta, proprio.get("chave") or None, proprio.get("modelo") or None)
    except nucleo.PlanoInvalido as e:
        raise HTTPException(400, str(e)) from e
    motivo = r.pop("motivo_llm", None)  # o motivo da queda do modelo fica no rastro, não na tela
    p.repo.registrar("analista", "pergunte", {"pergunta": dados.pergunta[:300], "titulo": r["titulo"], "interpretado_por": r["origem"],
                                             "pedido_por": s.email, **({"motivo_llm": motivo} if motivo else {})}, did)
    return r


class ModeloProprio(BaseModel):
    chave: str
    modelo: str | None = None


@app.get("/api/conta/llm")
def ver_llm(s: Annotated[Sessao, Depends(sessao)]) -> dict:
    """Se a empresa usa a própria chave de IA (LST-57). A chave nunca volta para a tela."""
    proprio = json.loads(cofre.ler(_nome_llm(s.tenant)) or "{}")
    return {"propria": bool(proprio.get("chave")), "modelo": proprio.get("modelo"), "lastro_disponivel": bool(os.environ.get("GOOGLE_API_KEY"))}


@app.put("/api/conta/llm")
def guardar_llm(dados: ModeloProprio, s: Annotated[Sessao, Depends(sessao)]) -> dict:
    _papel(s, {"admin"})
    chave = dados.chave.strip()
    if len(chave) < 20 or any(c.isspace() for c in chave):
        raise HTTPException(400, "isso não parece uma chave de API: confira e cole de novo")
    cofre.guardar(_nome_llm(s.tenant), json.dumps({"chave": chave, "modelo": (dados.modelo or "").strip() or None}))
    return {"propria": True, "modelo": (dados.modelo or "").strip() or None}


@app.delete("/api/conta/llm")
def apagar_llm(s: Annotated[Sessao, Depends(sessao)]) -> dict:
    _papel(s, {"admin"})
    cofre.guardar(_nome_llm(s.tenant), "")
    return {"propria": False}


# ---- CRM e vendas (LST-67) ----------------------------------------------------------------

def _crm(s: Sessao, p: Plataforma, acao: str = "ver"):  # noqa: ANN202  (CrmRepo)
    _modulo(s, p, "crm", acao)
    r = banco.crm(s.tenant, s.email, s.papel)
    if r.equipe:
        r.garantir_padroes()
    elif not r.etapas():
        banco.crm(s.tenant, "sistema@lastro", "admin").garantir_padroes()  # o 1º acesso pode ser de um operador
    return r


def _crm_erro(e: Exception) -> HTTPException:
    from . import crm

    if isinstance(e, crm.CrmCotaEsgotada):
        return HTTPException(429, str(e))
    if isinstance(e, crm.CrmNaoEncontrado):
        return HTTPException(404, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


def _crm_faz(s: Sessao, p: Plataforma, f: Any, acao: str = "gerenciar", evento: str | None = None) -> Any:
    """Roda uma escrita do CRM, traduz o erro e atualiza o instantâneo que alimenta Indicadores e Análises."""
    from . import crm

    r = _crm(s, p, acao)
    try:
        out = f(r)
    except (crm.CrmInvalido, crm.CrmCotaEsgotada, crm.CrmNaoEncontrado, PermissionError) as e:
        raise _crm_erro(e) from e
    if evento:
        p.repo.registrar(s.email, evento, {"id": out} if isinstance(out, int) else {})
    _crm_publicar(s.tenant, p)
    return out


def _crm_publicar(tenant: str, p: Plataforma) -> None:  # noqa: ARG001
    """Grava o CRM inteiro como fonte (instantâneo) e recalcula os indicadores que usam o CRM. Falha vira log."""
    from . import crm_fonte

    try:
        crm_fonte.publicar(banco, cfg, tenant)
    except Exception as e:  # noqa: BLE001
        log.error("crm: falha ao publicar o instantâneo de %s: %s", tenant, type(e).__name__)


@app.get("/api/crm")
def crm_inicio(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm

    r = _crm(s, p)
    equipe = [{"email": u["email"], "nome": u["nome"]} for u in banco.usuarios(s.tenant) if u["papel"] in crm.PAPEIS_CRM] if r.equipe else []
    return {"etapas": r.etapas(), "motivos": r.motivos(todos=r.equipe), "campos": r.campos(), "uso": r.uso(),
            "cota": {"crm_clientes": crm.COTA_CLIENTES, "crm_oportunidades": crm.COTA_OPORTUNIDADES}, "equipe": equipe,
            "pode_configurar": r.equipe, "eu": s.email, "tipos_campo": crm.TIPOS_CAMPO, "tipos_atividade": crm.TIPOS_ATIVIDADE,
            "max_campos": crm.MAX_CAMPOS}


@app.get("/api/crm/clientes")
def crm_clientes(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], busca: str = "") -> list[dict]:
    return _crm(s, p).clientes(busca[:80])


@app.post("/api/crm/clientes")
def crm_criar_cliente(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    r = _crm(s, p)
    rep = r.repetidos(dados.get("documento"), dados.get("email"))
    if rep and not dados.get("mesmo_assim"):
        raise HTTPException(409, f"já existe um cliente com este documento ou e-mail: {rep[0]['nome']}")
    cid = _crm_faz(s, p, lambda r: r.criar_cliente(dados), evento="crm_criou_cliente")
    return r.cliente(cid)


@app.get("/api/crm/clientes/{cid}")
def crm_cliente(cid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm

    r = _crm(s, p)
    try:
        c = r.cliente(cid)
    except crm.CrmNaoEncontrado as e:
        raise HTTPException(404, str(e)) from e
    return c | {"oportunidades": [o for o in r.oportunidades() if o["cliente_id"] == cid], "atividades": r.atividades(cliente_id=cid)}


@app.put("/api/crm/clientes/{cid}")
def crm_mudar_cliente(cid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _crm_faz(s, p, lambda r: r.atualizar_cliente(cid, dados))
    return crm_cliente(cid, s, p)


@app.post("/api/crm/clientes/{cid}/contatos")
def crm_contato(cid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _crm_faz(s, p, lambda r: r.adicionar_contato(cid, dados))
    return crm_cliente(cid, s, p)


@app.delete("/api/crm/clientes/{cid}/contatos/{kid}")
def crm_tirar_contato(cid: int, kid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _crm_faz(s, p, lambda r: r.remover_contato(cid, kid))
    return crm_cliente(cid, s, p)


@app.get("/api/crm/oportunidades")
def crm_oportunidades(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    return _crm(s, p).oportunidades()


@app.post("/api/crm/oportunidades")
def crm_criar_oportunidade(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    oid = _crm_faz(s, p, lambda r: r.criar_oportunidade(dados), evento="crm_criou_oportunidade")
    return _crm(s, p).oportunidade(oid)


@app.put("/api/crm/oportunidades/{oid}")
def crm_mudar_oportunidade(oid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _crm_faz(s, p, lambda r: r.atualizar_oportunidade(oid, dados))
    return _crm(s, p).oportunidade(oid)


@app.post("/api/crm/oportunidades/{oid}/mover")
def crm_mover(oid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    return _crm_faz(s, p, lambda r: r.mover(oid, int(dados.get("etapa_id") or 0), int(dados.get("motivo_id") or 0) or None, dados.get("motivo_obs")))


@app.get("/api/crm/atividades")
def crm_atividades(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], pendentes: bool = False) -> list[dict]:
    return _crm(s, p).atividades(pendentes=pendentes)


@app.post("/api/crm/atividades")
def crm_criar_atividade(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    aid = _crm_faz(s, p, lambda r: r.criar_atividade(dados))
    return next(a for a in _crm(s, p).atividades() if a["id"] == aid)


@app.post("/api/crm/atividades/{aid}/concluir")
def crm_concluir(aid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _crm_faz(s, p, lambda r: r.concluir_atividade(aid, bool(dados.get("feita", True))))
    return {"ok": True}


@app.put("/api/crm/etapas")
def crm_etapas(dados: list[dict[str, Any]], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    return _crm_faz(s, p, lambda r: r.salvar_etapas(dados), "configurar", "crm_mudou_etapas")


@app.post("/api/crm/motivos")
def crm_motivo(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _crm_faz(s, p, lambda r: r.salvar_motivo(dados.get("nome", ""), int(dados.get("id") or 0) or None, bool(dados.get("ativo", True))), "configurar")
    return _crm(s, p).motivos(todos=True)


@app.post("/api/crm/campos")
def crm_campo(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _crm_faz(s, p, lambda r: r.criar_campo(dados.get("entidade", ""), dados.get("nome", ""), dados.get("tipo", ""), dados.get("opcoes")),
             "configurar", "crm_criou_campo")
    return _crm(s, p).campos()


@app.delete("/api/crm/campos/{cid}")
def crm_tirar_campo(cid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _crm_faz(s, p, lambda r: r.remover_campo(cid), "configurar")
    return _crm(s, p).campos()


@app.post("/api/crm/importar/previa")
async def crm_importar_previa(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], arquivo: UploadFile = File(...)) -> dict:
    """Sobe a planilha, propõe o mapeamento e mostra o que vai acontecer. Nada é gravado no CRM aqui."""
    import secrets

    from . import crm

    r = _crm(s, p, "gerenciar")
    suf = Path(arquivo.filename or "").suffix.lower()
    if suf not in (".csv", ".xlsx"):
        raise HTTPException(400, "use CSV ou Excel (.xlsx)")
    conteudo = await arquivo.read(5 * 1024 * 1024 + 1)
    if len(conteudo) > 5 * 1024 * 1024:
        raise HTTPException(413, "planilha acima de 5 MB")
    token = secrets.token_hex(8)
    destino = p.pasta / "crm" / "importar" / f"{token}_{_dono_planilha(s)}{suf}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    try:
        colunas, linhas = crm.ler_planilha(destino)
        mapa = crm.propor_mapa(colunas, r.campos())
        prev = crm.previa_importacao(r, linhas, mapa) if "nome" in mapa.values() else None
    except crm.CrmInvalido as e:
        destino.unlink(missing_ok=True)
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001  (planilha ilegível)
        destino.unlink(missing_ok=True)
        raise HTTPException(400, "não consegui ler a planilha; confira se é CSV ou Excel") from e
    return {"token": destino.name, "colunas": colunas, "mapa": mapa, "alvos": crm.ALVOS, "previa": _sem_validos(prev)}


def _sem_validos(prev: dict | None) -> dict | None:
    return {k: v for k, v in prev.items() if k != "_validos"} if prev else None


def _dono_planilha(s: Sessao) -> str:
    """A planilha enviada só serve a quem enviou: o nome do arquivo leva um resumo do e-mail."""
    import hashlib

    return hashlib.sha256(s.email.encode()).hexdigest()[:10]


def _planilha_crm(p: Plataforma, s: Sessao, token: str) -> Path:
    nome = Path(token).name
    arq = p.pasta / "crm" / "importar" / nome
    if not re.fullmatch(rf"[0-9a-f]{{16}}_{_dono_planilha(s)}\.(csv|xlsx)", nome) or not arq.exists():
        raise HTTPException(404, "envie a planilha de novo")
    return arq


@app.post("/api/crm/importar/{token}/previa")
def crm_reprevia(token: str, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Refaz a prévia com o mapeamento que a pessoa ajustou."""
    from . import crm

    r = _crm(s, p, "gerenciar")
    try:
        _, linhas = crm.ler_planilha(_planilha_crm(p, s, token))
        return _sem_validos(crm.previa_importacao(r, linhas, dict(dados.get("mapa") or {}))) or {}
    except crm.CrmInvalido as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/crm/importar/{token}")
def crm_importar(token: str, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm

    arq = _planilha_crm(p, s, token)
    _, linhas = crm.ler_planilha(arq)
    out = _crm_faz(s, p, lambda r: crm.importar(r, linhas, dict(dados.get("mapa") or {})))
    arq.unlink(missing_ok=True)
    p.repo.registrar(s.email, "crm_importou_clientes", {"criados": out["criados"], "repetidos": out["n_repetidos"], "erros": out["n_erros"]})
    return out


@app.get("/api/crm/indicadores")
def crm_prontos(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm_fonte

    _modulo(s, p, "indicadores", "ver")
    _crm(s, p)
    return {"prontos": crm_fonte.prontos(p.repo), "pode_ativar": modulos.MODULOS["indicadores"].pode(s.papel, "gerenciar")}


@app.post("/api/crm/indicadores/{chave}")
def crm_ativar(chave: str, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Ativa com um clique um dos 4 indicadores prontos do CRM (conta na cota de indicadores)."""
    from . import crm_fonte

    _modulo(s, p, "indicadores", "gerenciar")
    _crm(s, p)
    try:
        iid = crm_fonte.ativar(banco, cfg, s.tenant, p.repo, chave, s.email)
    except modulos.CotaEsgotada as e:
        raise HTTPException(429, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    p.repo.registrar(s.email, "ativou_indicador_crm", {"indicador": iid, "pronto": chave})
    return {"id": iid, "prontos": crm_fonte.prontos(p.repo)}


# ---- Resumo e alertas por e-mail (LST-66) -------------------------------------------------

class PreferenciaEmail(BaseModel):
    resumo: str
    alertas: bool


def _preferencia_publica(s: Sessao, p: Plataforma) -> dict:
    from . import emails

    pref = emails.preferencia(p.repo.preferencia_email(s.email), s.papel)
    escolhas = p.repo.modulos()
    ve_ind = "indicadores" in modulos.permissoes(escolhas, s.papel)
    return pref | {"frequencias": emails.FREQUENCIAS, "padrao": emails.padrao(s.papel), "ligado": bool(os.environ.get("BREVO_API_KEY")),
                   "ve_indicadores": ve_ind, "previa": emails.resumo_da_empresa(p.repo) if ve_ind else []}


@app.get("/api/conta/emails")
def ver_emails(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """A preferência de e-mail de quem está logado e a prévia do resumo (sem a chave da Brevo, ele fica só aqui)."""
    return _preferencia_publica(s, p)


@app.put("/api/conta/emails")
def guardar_emails(dados: PreferenciaEmail, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import emails

    if dados.resumo not in emails.FREQUENCIAS:
        raise HTTPException(400, "frequência desconhecida")
    p.repo.definir_preferencia_email(s.email, dados.resumo, dados.alertas)
    p.repo.registrar(s.email, "mudou_emails", {"resumo": dados.resumo, "alertas": dados.alertas})
    return _preferencia_publica(s, p)


def _pagina_descadastro(titulo: str, texto: str, botao: str = "") -> HTMLResponse:
    corpo = (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<title>{html.escape(titulo)} · Lastro</title><link rel="stylesheet" href="/web/marca.css"></head>'
             f'<body style="background:var(--chao);color:var(--tinta);font-family:var(--f-texto);margin:0">'
             f'<main style="max-width:480px;margin:10vh auto;padding:24px 16px"><p style="font-family:var(--f-disp);font-weight:800;font-size:22px">lastro<span style="color:var(--ouro)">.</span></p>'
             f'<h1 style="font-family:var(--f-disp);font-size:24px">{html.escape(titulo)}</h1><p>{html.escape(texto)}</p>{botao}</main></body></html>')
    return HTMLResponse(corpo, headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


@app.get("/descadastrar", include_in_schema=False)
def descadastrar_pagina(t: str = "") -> HTMLResponse:
    """Confirmação antes de desligar: leitor de e-mail que abre o link sozinho não descadastra ninguém."""
    from . import emails

    if not emails.ler_descadastro(cfg.segredo, t):
        return _pagina_descadastro("Link inválido", "Este link de descadastro não é válido. Entre no portal e mude em Minha conta.")
    botao = (f'<form method="post" action="/descadastrar?t={html.escape(t)}"><button style="font:inherit;font-weight:600;padding:12px 18px;'
             f'border-radius:8px;border:0;background:var(--ouro);color:var(--sobre-ouro);cursor:pointer">parar de receber</button></form>')
    return _pagina_descadastro("Parar de receber os e-mails do Lastro?", "Você deixa de receber o resumo e os alertas. Os números continuam no portal.", botao)


@app.post("/descadastrar", include_in_schema=False)
def descadastrar(t: str = "") -> HTMLResponse:
    """Também atende o descadastro em um clique dos leitores de e-mail (List-Unsubscribe-Post)."""
    from . import emails

    dono = emails.ler_descadastro(cfg.segredo, t)
    if not dono or not banco.descadastrar_email(*dono):
        return _pagina_descadastro("Link inválido", "Este link de descadastro não é válido. Entre no portal e mude em Minha conta.")
    banco.repo(dono[0], dono[1]).registrar(dono[1], "descadastrou_emails", {})
    return _pagina_descadastro("Pronto, você não recebe mais", "Se mudar de ideia, ligue de novo em Minha conta, no portal.")


@app.get("/api/demandas/{did}/dashboard", dependencies=ANALISES, response_class=HTMLResponse)
def dashboard(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> str:
    """Dashboard da demanda no portal (LST-57): mesmo padrão do Streamlit, montado na hora a partir do gold da demanda.

    Aprovada: todos da empresa veem (a versão do painel, se alguém personalizou; senão a proposta inicial).
    Aguardando revisor: só revisor e admin, como prévia marcada (regra 2: nada sai antes das duas camadas)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from . import paineis

    d = _demanda_visivel(did, s, p)
    gold = p.pasta_demanda(did) / "gold"
    try:
        spec = (paineis.atual(p.pasta_demanda(did)) if d["status"] == "aprovada" else None) or paineis.inicial(d, gold)
    except paineis.PedidoInvalido as e:
        raise HTTPException(409, str(e)) from e
    if d["status"] == "em_revisao":
        spec = {**spec, "modo": "previa"}
    agora = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M") + " (Brasília)"
    return paineis.html_painel(spec, gold, agora)


@app.get("/api/demandas/{did}/painel/html", dependencies=ANALISES)
def painel_html(did: int, p: Annotated[Plataforma, Depends(plataforma)]) -> FileResponse:
    from . import paineis

    arq = paineis.pasta(p.pasta_demanda(did)) / "painel.html"
    if not p.repo.demanda(did) or not arq.exists():
        raise HTTPException(404, "painel não encontrado")
    return FileResponse(arq, media_type="text/html", filename=f"painel_demanda_{did}.html")


def _linhagem_ctx(did: int, s: Sessao, p: Plataforma) -> tuple[dict, dict, dict, str | None]:
    """Demanda, especificação do painel, valores do painel e a tabela pronta publicada (se o BI estiver ligado)."""
    from . import paineis

    d, gold, _ = _painel_ctx(did, p)
    spec = paineis.atual(p.pasta_demanda(did))
    if not spec:
        raise HTTPException(409, "crie o painel antes de gerar a linhagem")
    tabela = None
    try:
        bi = AcessoBI(banco, os.environ.get("LASTRO_BANCO_URL", ""))
        a = bi.acesso(s.tenant)
        if a and a["ativo"]:
            tabela = next((t for t in bi.tabelas_publicadas(a["nome"]) if t.startswith(f"painel_{did}_")), None)
    except BIIndisponivel:
        pass
    return d, spec, paineis.dados(spec, gold), tabela


@app.get("/api/demandas/{did}/painel/linhagem", dependencies=ANALISES)
def painel_linhagem(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> Response:
    """Linhagem do painel (LST-50) em Markdown com Mermaid: fonte → regras do grill → tabelas → cada visual."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from . import linhagem

    d, spec, valores, tabela = _linhagem_ctx(did, s, p)
    agora = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
    md = linhagem.markdown(d, spec, valores, tabela, agora)
    p.repo.registrar(s.email, "baixou_linhagem", {"versao": spec["versao"]}, did)
    return Response(md, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="linhagem_demanda_{did}.md"'})


@app.get("/api/demandas/{did}/painel/notebook", dependencies=ANALISES)
def painel_notebook(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> Response:
    """Notebook de conferência (LST-50): recalcula cada visual do painel com pandas a partir do gold."""
    from . import linhagem

    d, spec, valores, _ = _linhagem_ctx(did, s, p)
    nb = linhagem.notebook(d, spec, valores)
    p.repo.registrar(s.email, "baixou_notebook_conferencia", {"versao": spec["versao"]}, did)
    return Response(json.dumps(nb, ensure_ascii=False, indent=1), media_type="application/x-ipynb+json",
                    headers={"Content-Disposition": f'attachment; filename="conferencia_painel_{did}.ipynb"'})


@app.get("/api/demandas/{did}/painel/powerbi", dependencies=ANALISES)
def painel_powerbi(did: int, request: Request, s: Annotated[Sessao, Depends(sessao)],
                   p: Annotated[Plataforma, Depends(plataforma)], via: str = "https") -> Response:
    """Projeto aberto do Power BI (PBIP) num .zip. Padrão: lê o BI da empresa por HTTPS com a chave de leitura
    (LST-47, sem certificado nem gateway). via=postgres gera a conexão direta ao Postgres (LST-33)."""
    import io
    import zipfile

    from . import paineis

    _, gold, _ = _painel_ctx(did, p)
    spec = paineis.atual(p.pasta_demanda(did))
    if not spec:
        raise HTTPException(409, "crie o painel antes de baixar o projeto do Power BI")
    con = {"host": "SEU_SERVIDOR", "porta": 5432, "banco": "postgres", "esquema": "SEU_SCHEMA"}
    try:
        bi = AcessoBI(banco, os.environ.get("LASTRO_BANCO_URL", ""))
        a = bi.acesso(s.tenant)
        if a and a["ativo"]:
            c = bi.conexao(a["nome"])
            con = {"host": c["host"], "porta": c["porta"], "banco": c["banco"], "esquema": a["nome"]}
    except BIIndisponivel:
        pass
    if via != "postgres":
        con = {"via": "https", "api": _url_publica(request) + "/"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for caminho, conteudo in paineis.projeto_powerbi(spec, gold, con).items():
            z.writestr(caminho, conteudo)
    p.repo.registrar(s.email, "baixou_powerbi", {"versao": spec["versao"], "via": con.get("via", "postgres"),
                                                         "aponta_para_bi": con.get("via") == "https" or con["esquema"] != "SEU_SCHEMA"}, did)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="lastro_demanda_{did}_powerbi.zip"'})


@app.get("/api/demandas/{did}/relatorio/powerbi", dependencies=ANALISES)
def relatorio_powerbi(did: int, request: Request, s: Annotated[Sessao, Depends(sessao)],
                      p: Annotated[Plataforma, Depends(plataforma)]) -> Response:
    """Relatório Power BI de entrega (LST-52): várias páginas sobre a tabela pronta da demanda, lida por HTTPS com a chave."""
    import io
    import zipfile

    from . import relatorio_powerbi as rp
    from .agents.construtores import ident

    d = p.repo.demanda(did)
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    if d["status"] != "aprovada":
        raise HTTPException(409, "o relatório de entrega sai só de demanda aprovada")
    bi = _bi()
    a = bi.acesso(s.tenant)
    if not a or not a["ativo"]:
        raise HTTPException(409, "ligue o BI da empresa: o relatório lê a tabela pronta publicada nele")
    tabela = next((t for t in bi.tabelas_publicadas(a["nome"]) if t.startswith(f"painel_{did}_")), None)
    if not tabela:
        raise HTTPException(409, "a tabela pronta desta demanda ainda não foi publicada: clique em publicar no BI")
    medida = ((d.get("resultado") or {}).get("modelo") or {}).get("medida")
    colunas = rp.colunas_do_postgres(bi.colunas(a["nome"], tabela))
    distintos = bi.distintos(a["nome"], tabela, [c for c, tp in colunas.items() if tp == "string"])
    arqs = rp.projeto(did, d["pergunta"], tabela, colunas, ident(medida) if medida else None, _url_publica(request) + "/",
                      distintos=distintos)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for caminho, conteudo in arqs.items():
            z.writestr(caminho, conteudo)
    p.repo.registrar(s.email, "baixou_relatorio_powerbi", {"tabela": tabela}, did)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="lastro_relatorio_{did}_powerbi.zip"'})


# ---- Looker Studio por modelo (LST-53): link da Linking API para a aba da demanda na planilha do cliente ------

def _looker_ctx(did: int, s: Sessao, p: Plataforma) -> tuple[dict, dict, str, set[str]]:
    d = p.repo.demanda(did)
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    if d["status"] != "aprovada":
        raise HTTPException(409, "o relatório de entrega sai só de demanda aprovada")
    bi = _bi()
    a = bi.acesso(s.tenant)
    if not a or not a["ativo"]:
        raise HTTPException(409, "ligue o BI da empresa: o relatório lê a tabela pronta publicada nele")
    tabela = next((t for t in bi.tabelas_publicadas(a["nome"]) if t.startswith(f"painel_{did}_")), None)
    if not tabela:
        raise HTTPException(409, "a tabela pronta desta demanda ainda não foi publicada: clique em publicar no BI")
    return d, a, tabela, {c for c, _ in bi.colunas(a["nome"], tabela)}


@app.get("/api/demandas/{did}/relatorio/looker", dependencies=ANALISES)
def looker_modelos(did: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Modelos do Looker Studio que servem para a tabela pronta desta demanda e se a planilha do cliente está pronta."""
    from . import looker

    _, a, tabela, cols = _looker_ctx(did, s, p)
    return {"tabela": tabela, "modelos": looker.compativeis(cols),
            "planilha": {"autorizada": _planilha_autorizada(s.tenant), "enviada": bool(a.get("planilha_id"))}}


@app.post("/api/demandas/{did}/relatorio/looker", dependencies=ANALISES)
def looker_link(did: int, modelo: str, s: Annotated[Sessao, Depends(sessao)],
                p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Link que copia o modelo no Looker Studio de quem clica, já ligado à aba da demanda na planilha do cliente."""
    from . import looker, planilha_bi

    m = looker.MODELOS.get(modelo)
    if not m:
        raise HTTPException(404, "modelo desconhecido")
    _, a, tabela, cols = _looker_ctx(did, s, p)
    if faltam := m.faltam(cols):
        raise HTTPException(409, f"o modelo {m.titulo} usa colunas que esta tabela não tem: {', '.join(faltam)}")
    rid = m.report_id()
    if not rid:
        raise HTTPException(409, f"o modelo {m.titulo} ainda não foi cadastrado no Lastro ({m.variavel})")
    if not _planilha_autorizada(s.tenant) or not a.get("planilha_id"):
        raise HTTPException(409, "conecte a conta Google e envie as tabelas para a planilha (aba BI) antes de abrir no Looker")
    http = _cliente_oauth()
    try:
        abas = _planilha_google(s.tenant, http).abas(a["planilha_id"])
    except (oauth.Credencial, planilha_bi.ErroPlanilha) as e:
        raise HTTPException(502, str(e)) from e
    finally:
        http.close()
    if abas is None or tabela not in abas:
        raise HTTPException(409, "a aba desta demanda não está na planilha: clique em enviar agora na aba BI")
    url = looker.link(m, rid, a["planilha_id"], abas[tabela], f"Lastro · {m.titulo} · demanda {did}")
    p.repo.registrar(s.email, "abriu_looker", {"modelo": m.chave, "tabela": tabela}, did)
    return {"url": url, "modelo": m.chave, "aba": tabela}


# ---- Demonstração do site (LST-39, ADR 0010) ------------------------------------------------
# Pública e sem login. Desligada por padrão: LASTRO_DEMO=1 liga (produção só depois dos limites do LST-42).

_DEMOS = None


def _demos():
    global _DEMOS
    if os.environ.get("LASTRO_DEMO") != "1":
        raise HTTPException(404, "demonstração desligada")
    if _DEMOS is None:
        import threading

        from .demo import Demos

        _DEMOS = Demos(cfg, ao_evento=banco.registrar_demo)

        def varrer_sempre() -> None:
            while True:
                time.sleep(300)
                try:
                    _DEMOS.varrer()
                except Exception as e:  # noqa: BLE001
                    log.error("demo: varredura falhou: %s", type(e).__name__)

        threading.Thread(target=varrer_sempre, daemon=True, name="demo-varredura").start()
    return _DEMOS


def _erro_demo(e: Exception) -> HTTPException:
    from .demo import Demorou, LimiteIP, Ocupado

    if isinstance(e, Ocupado):
        return HTTPException(503, str(e), headers={"Retry-After": "10"})
    if isinstance(e, LimiteIP):
        return HTTPException(429, str(e))
    if isinstance(e, Demorou):
        return HTTPException(504, str(e))
    return HTTPException(404 if "sessão" in str(e) else 400, str(e))


def _ip(request: Request) -> str:
    """IP do visitante para os limites (login e demo), do mais confiável ao menos (LST-82).

    O começo do X-Forwarded-For é do visitante: ele escreve o que quiser e o proxy do Render só acrescenta no fim.
    Por isso: CF-Connecting-IP (a Cloudflare na frente do Render recusa a requisição que o traz forjado, erro 1000),
    depois o último X-Forwarded-For (o que o proxy viu) e, sem proxy (local), o socket. True-Client-IP não entra:
    em produção ele chega ao app como o visitante mandou (conferido em 03/12/2026)."""
    valor = request.headers.get("cf-connecting-ip", "").strip()
    if valor:
        return valor
    encaminhado = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
    if encaminhado:
        return encaminhado[-1]
    return request.client.host if request.client else "desconhecido"


@app.post("/api/demo/sessoes")
async def demo_abrir(request: Request, arquivo: UploadFile | None = File(None), exemplo: bool = Form(False)) -> dict:  # noqa: B008
    from starlette.concurrency import run_in_threadpool

    from .demo import MAX_BYTES, ErroDemo

    demos = _demos()
    conteudo, nome = None, None
    if arquivo is not None and not exemplo:
        conteudo = await arquivo.read(MAX_BYTES + 1)
        nome = arquivo.filename
    try:
        _, resposta = await run_in_threadpool(demos.abrir, nome, conteudo, None, _ip(request))
    except ErroDemo as e:
        raise _erro_demo(e) from e
    return resposta


@app.get("/api/demo/fila")
def demo_fila() -> dict:
    d = _demos()
    return {"esperando": d.esperando, "sessoes_abertas": d.abertas}


class RespostasDemo(BaseModel):
    respostas: dict[str, str] = {}


@app.post("/api/demo/sessoes/{sid}/painel")
def demo_painel(sid: str, dados: RespostasDemo) -> dict:
    from .demo import ErroDemo

    try:
        return _demos().responder(sid, dados.respostas)
    except ErroDemo as e:
        raise _erro_demo(e) from e


@app.delete("/api/demo/sessoes/{sid}")
def demo_apagar(sid: str) -> dict:
    from .demo import ErroDemo

    d = _demos()
    try:
        recibo = d.apagar(sid)
    except ErroDemo as e:
        raise HTTPException(404, str(e)) from e
    d.evento("desistiu")
    return {"recibo": recibo}


@app.post("/api/demo/sessoes/{sid}/apagar", include_in_schema=False)
def demo_apagar_ao_sair(sid: str) -> dict:
    """O navegador avisa (sendBeacon, só POST) quando o visitante sai da página no meio da análise."""
    from .demo import ErroDemo

    d = _demos()
    try:
        recibo = d.apagar(sid)
    except ErroDemo:
        return {"recibo": None}
    d.evento("desistiu")
    return {"recibo": recibo}


class CliqueDemo(BaseModel):
    visual: str | None = None


@app.post("/api/demo/contato", include_in_schema=False)
def demo_clicou_contato(dados: CliqueDemo) -> dict:
    """O visitante clicou para conversar depois do painel. Só o formato do painel, de lista fechada."""
    _demos().evento("clicou_contato", visual=dados.visual)
    return {"ok": True}


# ---- Conversa com os dados da demanda (LST-35) ----------------------------------------------------

def _conversa_arq(p: Plataforma, did: int) -> Path:
    return p.pasta_demanda(did) / "conversa.json"


def _ler_conversa(p: Plataforma, did: int) -> list[dict]:
    arq = _conversa_arq(p, did)
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []


class PerguntaConversa(BaseModel):
    pergunta: str = Field(max_length=300)


@app.get("/api/demandas/{did}/conversa", dependencies=ANALISES)
def ver_conversa(did: int, p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    if not p.repo.demanda(did):
        raise HTTPException(404, "demanda não encontrada")
    return _ler_conversa(p, did)


@app.post("/api/demandas/{did}/conversa", dependencies=ANALISES)
def conversar(did: int, dados: PerguntaConversa, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """O Intérprete responde com insights provados (camada 1); o turno espera o revisor (camada 2)."""
    from .agents.interprete import Interprete

    d = p.repo.demanda(did)
    if not d:
        raise HTTPException(404, "demanda não encontrada")
    if d["status"] != "aprovada":
        raise HTTPException(409, "a conversa usa o resultado aprovado: aprove a demanda antes")
    pergunta = dados.pergunta.strip()[:300]
    if not pergunta:
        raise HTTPException(400, "escreva uma pergunta")
    agente = Interprete(d, p.pasta_demanda(did))
    try:
        resposta = agente.responder(pergunta)
    finally:
        agente.fechar()
    conversa = _ler_conversa(p, did)
    turno = {"n": len(conversa) + 1, "autor": s.email, "em": time.time(), **resposta,
             "camada2": "aguardando revisor", "revisao": None}
    conversa.append(turno)
    _conversa_arq(p, did).write_text(json.dumps(conversa, ensure_ascii=False, default=str), encoding="utf-8")
    p.repo.registrar("interprete", "interpretou", {"pergunta": pergunta, "insights": len(resposta["insights"]),
                                                   "recusados": len(resposta["recusados"]), "autor": s.email}, did)
    for r in resposta["recusados"]:
        p.repo.registrar("auditor", "recusou_insight", r, did)
    return turno


class RevisaoConversa(BaseModel):
    aprovado: bool
    parecer: str = ""


@app.post("/api/demandas/{did}/conversa/{n}/revisao", dependencies=ANALISES)
def revisar_conversa(did: int, n: int, dados: RevisaoConversa, s: Annotated[Sessao, Depends(sessao)],
                     p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _papel(s, PAPEIS_QUE_REVISAM)
    conversa = _ler_conversa(p, did)
    turno = next((t for t in conversa if t["n"] == n), None)
    if not p.repo.demanda(did) or not turno:
        raise HTTPException(404, "turno não encontrado")
    turno["camada2"] = "aprovado" if dados.aprovado else "reprovado"
    turno["revisao"] = {"revisor": s.email, "aprovado": dados.aprovado, "parecer": dados.parecer[:500], "em": time.time()}
    _conversa_arq(p, did).write_text(json.dumps(conversa, ensure_ascii=False, default=str), encoding="utf-8")
    p.repo.registrar(s.email, "revisou_insights", {"turno": n, "aprovado": dados.aprovado, "parecer": dados.parecer[:500]}, did)
    return turno


# ---- Tarefas e ações (LST-68) -----------------------------------------------------------------

def _tarefas(s: Sessao, p: Plataforma, acao: str = "ver"):  # TarefasRepo
    _modulo(s, p, "tarefas", acao)
    return banco.tarefas(s.tenant, s.email, s.papel)


def _tarefa_erro(e: Exception) -> HTTPException:
    from . import tarefas

    if isinstance(e, tarefas.TarefaCotaEsgotada):
        return HTTPException(429, str(e))
    if isinstance(e, tarefas.TarefaNaoEncontrada):
        return HTTPException(404, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


def _tarefa_faz(f: Any) -> Any:
    from . import tarefas

    try:
        return f()
    except (tarefas.TarefaInvalida, tarefas.TarefaCotaEsgotada, tarefas.TarefaNaoEncontrada, PermissionError) as e:
        raise _tarefa_erro(e) from e


def _origem_da_tarefa(s: Sessao, p: Plataforma, origem: str, origem_id: int) -> dict:
    """Confere que a origem existe e que o usuário a enxerga; devolve o rótulo e o que preencher no "criar ação"."""
    from . import crm, tarefas

    escolhas = p.repo.modulos()
    perm = modulos.permissoes(escolhas, s.papel)
    if origem == "indicador":
        ind = p.repo.indicador(origem_id) if "indicadores" in perm else None
        if not ind:
            raise HTTPException(404, "indicador não encontrado")
        ult = p.repo.valores_indicador(origem_id, 1)
        alertas = ult[-1]["alertas"] if ult else []
        return {"rotulo": ind["nome"], "titulo": tarefas.titulo_acao(ind["nome"]),
                "descricao": " · ".join(a["texto"] for a in alertas) or None}
    if origem == "analise":
        d = p.repo.demanda(origem_id) if "analises" in perm else None
        if not d or d["status"] != "aprovada":
            raise HTTPException(404, "análise aprovada não encontrada")
        return {"rotulo": d["pergunta"][:120], "titulo": tarefas.titulo_acao(d["pergunta"][:80]), "descricao": None}
    if origem in ("crm_cliente", "crm_oportunidade"):
        if "crm" not in perm:
            raise HTTPException(403, "o CRM não está ligado ou o seu papel não usa o CRM")
        r = banco.crm(s.tenant, s.email, s.papel)
        try:
            alvo = r.cliente(origem_id)["nome"] if origem == "crm_cliente" else r.oportunidade(origem_id)["titulo"]
        except crm.CrmNaoEncontrado as e:
            raise HTTPException(404, str(e)) from e
        return {"rotulo": alvo, "titulo": f"Acompanhar: {alvo}", "descricao": None}
    raise HTTPException(400, "origem desconhecida")


@app.get("/api/tarefas")
@em_lote
def tarefas_lista(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], filtro: str = "minhas") -> dict:
    from . import tarefas

    r = _tarefas(s, p)
    lista = _tarefa_faz(lambda: r.lista(filtro))
    equipe = [{"email": u["email"], "nome": u["nome"]} for u in banco.usuarios(s.tenant)] if r.equipe else []
    return {"tarefas": lista, "uso": r.uso(), "cota": tarefas.COTA_ABERTAS, "equipe": equipe, "eu": s.email,
            "pode_criar": r.cria and "gerenciar" in modulos.permissoes(p.repo.modulos(), s.papel).get("tarefas", []),
            "pode_equipe": r.equipe, "situacoes": tarefas.SITUACOES, "origens": tarefas.ORIGENS, "recorrencias": tarefas.RECORRENCIAS,
            "hoje": _date.today().isoformat()}  # noqa: DTZ011


@app.get("/api/tarefas/acao")
def tarefas_acao(origem: str, origem_id: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """O formulário do "criar ação" já preenchido: título, prazo em 7 dias, quem clicou como responsável e o link."""
    from . import tarefas

    _tarefas(s, p, "gerenciar")
    o = _origem_da_tarefa(s, p, origem, origem_id)
    return {"titulo": o["titulo"], "descricao": o["descricao"], "prazo": tarefas.prazo_acao(), "responsavel": s.email,
            "origem": origem, "origem_id": origem_id, "origem_rotulo": o["rotulo"]}


@app.post("/api/tarefas")
def tarefas_criar(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    r = _tarefas(s, p, "gerenciar")
    origem = dados.get("origem") or "manual"
    rotulo = None
    if origem != "manual":
        try:
            oid = int(dados.get("origem_id") or 0)
        except (TypeError, ValueError) as e:
            raise HTTPException(400, "link de origem inválido") from e
        rotulo = _origem_da_tarefa(s, p, origem, oid)["rotulo"]
    tid = _tarefa_faz(lambda: r.criar(dados, rotulo))
    p.repo.registrar(s.email, "criou_tarefa", {"id": tid, "origem": origem})
    return r.tarefa(tid)


@app.put("/api/tarefas/{tid}")
def tarefas_atualizar(tid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    r = _tarefas(s, p)
    _tarefa_faz(lambda: r.atualizar(tid, dados))
    p.repo.registrar(s.email, "mudou_tarefa", {"id": tid})
    return r.tarefa(tid)


@app.post("/api/tarefas/{tid}/situacao")
def tarefas_situacao(tid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    r = _tarefas(s, p)
    out = _tarefa_faz(lambda: r.mudar_situacao(tid, str(dados.get("situacao") or "")))
    p.repo.registrar(s.email, "situacao_tarefa", {"id": tid, "situacao": dados.get("situacao"), **out})
    return {"tarefa": r.tarefa(tid), **out}


# ---- Financeiro (LST-69) ------------------------------------------------------------------

def _fin(s: Sessao, p: Plataforma, acao: str = "ver"):  # noqa: ANN202  (FinanceiroRepo)
    _modulo(s, p, "financeiro", acao)
    return banco.financeiro(s.tenant, s.email, s.papel)


def _fin_erro(e: Exception) -> HTTPException:
    from . import financeiro as fin

    if isinstance(e, fin.FinanceiroCotaEsgotada):
        return HTTPException(429, str(e))
    if isinstance(e, fin.FinanceiroNaoEncontrado):
        return HTTPException(404, str(e))
    if isinstance(e, (fin.MesFechado, fin.SoLeitura)):
        return HTTPException(409, str(e))
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(400, str(e))


def _fin_faz(s: Sessao, p: Plataforma, f: Any, acao: str = "gerenciar", evento: str | None = None, detalhe: dict | None = None,
             lancamento: bool = False) -> Any:
    """Roda uma escrita do Financeiro, traduz o erro, registra no rastro e atualiza o instantâneo (fonte e indicadores).
    `lancamento`: mexe em contas, o que o modo ERP (só leitura) não permite."""
    from . import financeiro as fin

    r = _fin(s, p, acao)
    try:
        if lancamento and r.config()["origem"] == "erp":
            raise fin.SoLeitura("no modo ERP as contas vêm do conector, só para leitura; lance e dê baixa no ERP")
        out = f(r)
    except (fin.FinanceiroInvalido, fin.FinanceiroCotaEsgotada, fin.FinanceiroNaoEncontrado, PermissionError) as e:
        raise _fin_erro(e) from e
    if evento:
        p.repo.registrar(s.email, evento, (detalhe or {}) | ({"ids": out} if isinstance(out, list) else {}))
    _fin_publicar(s.tenant)
    return out


def _fin_publicar(tenant: str) -> None:
    from . import financeiro_fonte

    try:
        financeiro_fonte.publicar(banco, cfg, tenant)
    except Exception as e:  # noqa: BLE001  (o lançamento valeu; o instantâneo sai na próxima mudança)
        log.error("financeiro: falha ao publicar o instantâneo de %s: %s", tenant, type(e).__name__)


def _fin_dados(s: Sessao, r: Any) -> dict:
    from . import financeiro_fonte

    return financeiro_fonte.carregar(banco, cfg, s.tenant, r)


@app.get("/api/financeiro")
def fin_inicio(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from datetime import date, timedelta

    from . import financeiro as fin

    r = _fin(s, p)
    d = _fin_dados(s, r)
    contas, conf = d["contas"], d["config"]
    hoje = date.today()  # noqa: DTZ011  (data local do servidor, como o CRM)
    h, semana = hoje.isoformat(), (hoje + timedelta(days=6)).isoformat()
    abertas = [c for c in contas if c["situacao"] == "aberta"]
    return {"config": conf, "origem": d["origem"], "avisos": d["avisos"], "uso": r.uso(), "cota": fin.COTA_MES,
            "pode_configurar": modulos.MODULOS["financeiro"].pode(s.papel, "configurar"), "hoje": h,
            "categorias": r.categorias(todas=True), "grupos": {g: {"nome": v[0], "tipos": list(v[2])} for g, v in fin.GRUPOS.items()},
            "tipos": fin.TIPOS, "situacoes": fin.SITUACOES, "modelos": {k: {"nome": v[0], "categorias": v[1]} for k, v in fin.MODELOS.items()},
            "max_parcelas": fin.MAX_PARCELAS, "meses_fechados": sorted(r.meses_fechados()),
            "resumo": {"saldo_hoje": fin.saldo_realizado([c for c in contas if c["situacao"] != "cancelada"], conf, h),
                       "saldo_30_dias": fin.saldo_projetado(contas, conf, 30, hoje),
                       "receber_vencido": round(sum(float(c["valor"]) for c in abertas if c["tipo"] == "receber" and c["vencimento"] < h), 2),
                       "pagar_semana": round(sum(float(c["valor"]) for c in abertas if c["tipo"] == "pagar" and c["vencimento"] <= semana), 2),
                       "receber_semana": round(sum(float(c["valor"]) for c in abertas if c["tipo"] == "receber" and h <= c["vencimento"] <= semana), 2)}}


@app.get("/api/financeiro/contas")
def fin_contas(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], tipo: str = "", filtro: str = "abertas",
               mes: str = "", busca: str = "") -> dict:
    from datetime import date

    r = _fin(s, p)
    h = date.today().isoformat()  # noqa: DTZ011  (idem)
    conds = {"abertas": lambda c: c["situacao"] == "aberta", "vencidas": lambda c: c["situacao"] == "aberta" and c["vencimento"] < h,
             "quitadas": lambda c: c["situacao"] == "quitada", "canceladas": lambda c: c["situacao"] == "cancelada", "todas": lambda c: True}
    if filtro not in conds or tipo not in ("", "pagar", "receber"):
        raise HTTPException(400, "filtro desconhecido")
    b = busca.strip().lower()[:80]
    lista = [c for c in _fin_dados(s, r)["contas"] if conds[filtro](c) and (not tipo or c["tipo"] == tipo) and (not mes or c["vencimento"][:7] == mes)
             and (not b or b in f"{c.get('descricao') or ''} {c.get('parceiro') or ''} {c.get('categoria') or ''}".lower())]
    if filtro == "quitadas":
        lista.sort(key=lambda c: c.get("pago_em") or "", reverse=True)
    return {"contas": lista[:500], "total": len(lista), "soma": round(sum(float(c["valor"]) for c in lista), 2), "hoje": h}


@app.post("/api/financeiro/contas")
def fin_criar(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    ids = _fin_faz(s, p, lambda r: r.criar(dados), evento="fin_lancou", detalhe={"tipo": dados.get("tipo"), "repeticao": dados.get("repeticao") or ""},
                   lancamento=True)
    return {"ids": ids}


@app.put("/api/financeiro/contas/{cid}")
def fin_mudar(cid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _fin_faz(s, p, lambda r: r.atualizar(cid, dados), evento="fin_mudou_conta", detalhe={"id": cid}, lancamento=True)
    return _fin(s, p).conta(cid)


@app.post("/api/financeiro/contas/{cid}/baixa")
def fin_baixa(cid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _fin_faz(s, p, lambda r: r.baixar(cid, dados.get("pago_em"), dados.get("valor_pago")), evento="fin_baixou", detalhe={"id": cid}, lancamento=True)
    return _fin(s, p).conta(cid)


@app.post("/api/financeiro/contas/{cid}/estorno")
def fin_estorno(cid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    _fin_faz(s, p, lambda r: r.estornar(cid), evento="fin_estornou", detalhe={"id": cid}, lancamento=True)
    return _fin(s, p).conta(cid)


@app.post("/api/financeiro/contas/{cid}/cancelar")
def fin_cancelar(cid: int, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    n = _fin_faz(s, p, lambda r: r.cancelar(cid, bool(dados.get("serie"))), evento="fin_cancelou", detalhe={"id": cid, "serie": bool(dados.get("serie"))},
                 lancamento=True)
    return {"canceladas": n}


@app.get("/api/financeiro/fluxo")
def fin_fluxo(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], periodo: str = "mes") -> dict:
    from . import financeiro as fin

    d = _fin_dados(s, _fin(s, p))
    try:
        return fin.fluxo(d["contas"], d["config"], periodo)
    except fin.FinanceiroInvalido as e:
        raise HTTPException(400, str(e)) from e


def _mes_ou_atual(mes: str) -> str:
    from datetime import date

    from . import financeiro as fin

    try:
        return fin._mes_valido(mes) if mes else date.today().isoformat()[:7]  # noqa: DTZ011  (idem)
    except fin.FinanceiroInvalido as e:
        raise HTTPException(400, str(e)) from e


@app.get("/api/financeiro/dre")
def fin_dre(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], mes: str = "") -> dict:
    from . import financeiro as fin

    m = _mes_ou_atual(mes)
    d = _fin_dados(s, _fin(s, p))
    return fin.dre(d["contas"], m) | {"anterior": fin.dre(d["contas"], fin.mes_anterior(m))["resultado"]}


@app.get("/api/financeiro/fechamento")
def fin_fechamento(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], mes: str = "") -> dict:
    """O mês fechado mostra o retrato guardado; o aberto, o retrato de agora. Os dois contra o mês anterior."""
    from . import financeiro as fin

    m = _mes_ou_atual(mes)
    r = _fin(s, p)
    d = _fin_dados(s, r)
    guardados = {f["mes"]: f for f in r.fechamentos()}
    def retrato(x: str) -> dict:
        return guardados[x]["retrato"] if x in guardados else fin.retrato(d["contas"], d["config"], x)
    atual, ant = retrato(m), retrato(fin.mes_anterior(m))
    f = guardados.get(m)
    return {"mes": m, "fechado": bool(f), "fechado_por": f and f["fechado_por"], "fechado_em": f and f["fechado_em"], "retrato": atual,
            "comparacao": fin.comparar(atual, ant), "pendencias": [] if f else fin.pendencias(d["contas"], m),
            "pode_fechar": modulos.MODULOS["financeiro"].pode(s.papel, "configurar")}


@app.post("/api/financeiro/fechamento/{mes}")
def fin_fechar(mes: str, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import financeiro as fin

    m = _mes_ou_atual(mes)
    r = _fin(s, p, "configurar")
    d = _fin_dados(s, r)
    ret = fin.retrato(d["contas"], d["config"], m)
    _fin_faz(s, p, lambda r: r.fechar(m, ret), "configurar", "fin_fechou_mes", {"mes": m, "resultado": ret["dre"]["resultado"],
                                                                                 "pendencias": ret["pendencias"]})
    return fin_fechamento(s, p, m)


@app.post("/api/financeiro/fechamento/{mes}/reabrir")
def fin_reabrir(mes: str, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    m = _mes_ou_atual(mes)
    motivo = " ".join(str(dados.get("motivo") or "").split())[:300]
    if not motivo:
        raise HTTPException(400, "diga o motivo da reabertura: ele fica no rastro")
    _fin_faz(s, p, lambda r: r.reabrir(m), "configurar", "fin_reabriu_mes", {"mes": m, "motivo": motivo})
    return fin_fechamento(s, p, m)


@app.put("/api/financeiro/config")
def fin_config(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    campos = {k: dados[k] for k in ("saldo_inicial", "saldo_data", "origem", "erp") if k in dados}
    if "erp" in campos:
        _fin_erp_valido(p, campos["erp"])
    _fin_faz(s, p, lambda r: r.salvar_config(campos), "configurar", "fin_mudou_config",
             {k: v for k, v in campos.items() if k != "erp"} | ({"erp_fontes": [f.get("id") for f in campos["erp"].get("fontes", [])]} if campos.get("erp") else {}))
    return _fin(s, p).config()


def _fin_erp_valido(p: Plataforma, erp: Any) -> None:
    from . import financeiro as fin

    if not isinstance(erp, dict) or not isinstance(erp.get("fontes", []), list) or len(erp.get("fontes", [])) > 4:
        raise HTTPException(400, "configuração do ERP inválida")
    ids = {f["id"] for f in p.repo.fontes()}
    for f in erp.get("fontes", []):
        if not isinstance(f, dict) or int(f.get("id") or 0) not in ids or f.get("tipo") not in ("receber", "pagar", "coluna"):
            raise HTTPException(400, "escolha uma fonte existente e diga se ela traz contas a receber, a pagar ou as duas")
        faltam = [x for x in fin.OBRIGATORIOS_ERP + (("tipo",) if f["tipo"] == "coluna" else ()) if not (f.get("mapa") or {}).get(x)]
        if faltam:
            raise HTTPException(400, "escolha a coluna de " + " e ".join(faltam))


@app.get("/api/financeiro/erp")
def fin_erp_fontes(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Fontes que podem trazer as contas do ERP (as cargas de conector e planilhas cadastradas), menos os instantâneos."""
    from .banco import FONTES_CRM

    _fin(s, p, "configurar")
    cargas = {c["fonte_id"]: c for c in p.repo.cargas()}
    return {"fontes": [{"id": f["id"], "nome": f["nome"], "tipo": f["tipo"], "saas": (cargas.get(f["id"]) or {}).get("saas"),
                        "entidade": (cargas.get(f["id"]) or {}).get("entidade")} for f in p.repo.fontes() if f["nome"] not in FONTES_CRM]}


@app.get("/api/financeiro/erp/{fid}")
def fin_erp_fonte(fid: int, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Colunas da fonte, o mapeamento proposto e os valores da situação, para o admin confirmar."""
    from . import financeiro as fin

    _fin(s, p, "configurar")
    fontes = p.repo.fontes([fid])
    if not fontes:
        raise HTTPException(404, "fonte não encontrada")
    try:
        cols, linhas = fin.ler_fonte(fontes[0], p.pasta / "financeiro" / "erp", limite=5000)
    except Exception as e:
        raise HTTPException(400, "não consegui ler esta fonte; confira se a carga do conector já rodou") from e
    mapa = fin.propor_mapa_erp(cols)
    valores = sorted({ln.get(mapa["situacao"]) for ln in linhas if ln.get(mapa["situacao"]) is not None})[:30] if mapa.get("situacao") else []
    tipo = "coluna" if mapa.get("tipo") else ("pagar" if "pagar" in fontes[0]["nome"] else "receber" if "receber" in fontes[0]["nome"] else "")
    return {"colunas": cols, "mapa": mapa, "papeis": list(fin.PAPEIS_ERP), "obrigatorios": list(fin.OBRIGATORIOS_ERP), "tipo": tipo,
            "valores_situacao": valores, "situacoes": fin.propor_situacoes(valores), "linhas": len(linhas)}


@app.post("/api/financeiro/plano")
def fin_plano(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    escolha = str(dados.get("escolha") or "")
    return _fin_faz(s, p, lambda r: r.aplicar_plano(escolha), "configurar", "fin_escolheu_plano", {"escolha": escolha})


@app.post("/api/financeiro/categorias")
def fin_categoria(dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> list[dict]:
    _fin_faz(s, p, lambda r: r.salvar_categoria(dados), "configurar", "fin_mudou_categoria", {"nome": dados.get("nome")})
    return _fin(s, p).categorias(todas=True)


def _planilha_fin(p: Plataforma, s: Sessao, token: str) -> Path:
    nome = Path(token).name
    arq = p.pasta / "financeiro" / "importar" / nome
    if not re.fullmatch(rf"[0-9a-f]{{16}}_{_dono_planilha(s)}\.(csv|xlsx)", nome) or not arq.exists():
        raise HTTPException(404, "envie a planilha de novo")
    return arq


@app.post("/api/financeiro/importar/previa")
async def fin_importar_previa(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)], arquivo: UploadFile = File(...)) -> dict:
    """Sobe a planilha de contas, propõe o mapeamento e mostra o que vai acontecer. Nada é gravado aqui."""
    import secrets

    from . import crm
    from . import financeiro as fin

    r = _fin(s, p, "gerenciar")
    if r.config()["origem"] == "erp":
        raise HTTPException(409, "no modo ERP as contas vêm do conector; a importação de planilha fica desligada")
    suf = Path(arquivo.filename or "").suffix.lower()
    if suf not in (".csv", ".xlsx"):
        raise HTTPException(400, "use CSV ou Excel (.xlsx)")
    conteudo = await arquivo.read(5 * 1024 * 1024 + 1)
    if len(conteudo) > 5 * 1024 * 1024:
        raise HTTPException(413, "planilha acima de 5 MB")
    destino = p.pasta / "financeiro" / "importar" / f"{secrets.token_hex(8)}_{_dono_planilha(s)}{suf}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(conteudo)
    try:
        colunas, linhas = crm.ler_planilha(destino)
        mapa = fin.propor_mapa_planilha(colunas)
        try:
            prev = fin.previa_planilha(r, linhas, mapa)
        except fin.FinanceiroInvalido as e:  # falta escolher coluna: a tela mostra o mapeamento
            prev = {"falta": str(e)}
    except Exception as e:  # planilha ilegível
        destino.unlink(missing_ok=True)
        raise HTTPException(400, "não consegui ler a planilha; confira se é CSV ou Excel") from e
    return {"token": destino.name, "colunas": colunas, "mapa": mapa, "alvos": fin.ALVOS_PLANILHA, "previa": _sem_validos(prev)}


@app.post("/api/financeiro/importar/{token}/previa")
def fin_reprevia(token: str, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm
    from . import financeiro as fin

    r = _fin(s, p, "gerenciar")
    _, linhas = crm.ler_planilha(_planilha_fin(p, s, token))
    try:
        return _sem_validos(fin.previa_planilha(r, linhas, dict(dados.get("mapa") or {}))) or {}
    except fin.FinanceiroInvalido as e:
        return {"falta": str(e)}


@app.post("/api/financeiro/importar/{token}")
def fin_importar(token: str, dados: dict[str, Any], s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import crm
    from . import financeiro as fin

    arq = _planilha_fin(p, s, token)
    _, linhas = crm.ler_planilha(arq)
    out = _fin_faz(s, p, lambda r: fin.importar_planilha(r, linhas, dict(dados.get("mapa") or {})), lancamento=True)
    arq.unlink(missing_ok=True)
    p.repo.registrar(s.email, "fin_importou_contas", {"criadas": out["criadas"], "fora_da_cota": out["fora_da_cota"], "erros": out["n_erros"]})
    return out


@app.get("/api/financeiro/indicadores")
def fin_prontos(s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    from . import financeiro_fonte

    _modulo(s, p, "indicadores", "ver")
    _fin(s, p)
    return {"prontos": financeiro_fonte.prontos(p.repo), "pode_ativar": modulos.MODULOS["indicadores"].pode(s.papel, "gerenciar")}


@app.post("/api/financeiro/indicadores/{chave}")
def fin_ativar(chave: str, s: Annotated[Sessao, Depends(sessao)], p: Annotated[Plataforma, Depends(plataforma)]) -> dict:
    """Ativa com um clique um dos 4 indicadores prontos do Financeiro (conta na cota de indicadores)."""
    from . import financeiro_fonte

    _modulo(s, p, "indicadores", "gerenciar")
    _fin(s, p)
    try:
        iid = financeiro_fonte.ativar(banco, cfg, s.tenant, p.repo, chave, s.email)
    except modulos.CotaEsgotada as e:
        raise HTTPException(429, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    p.repo.registrar(s.email, "ativou_indicador_financeiro", {"indicador": iid, "pronto": chave})
    return {"id": iid, "prontos": financeiro_fonte.prontos(p.repo)}
