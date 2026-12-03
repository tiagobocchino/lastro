"""Resumo e alertas por e-mail (card LST-66, plano `docs/planos/plataforma-modular.md`, fase 2).

O dono recebe os números sem abrir o portal. Regras do grill de 01/12:
- resumo diário às 18h ou semanal na sexta às 18h (Brasília); alerta na hora em que a carga recalcula o indicador;
- por padrão, admin e gestor recebem o resumo semanal e os alertas; os outros papéis começam desligados;
- a Brevo do plano gratuito manda 300 por dia na conta do Lastro: resumos param em 250 no dia, alertas em 290;
  depois nada sai (nunca cobra) e o admin vê o aviso na tela inicial;
- remetente lixumlabs@gmail.com; a chave `BREVO_API_KEY` vive só no Render. Sem ela, o resumo fica só no portal.

O e-mail leva só os números agregados da própria empresa (nome do indicador, valor, meta): nada de cliente, linha de
dado, caminho de arquivo ou mensagem de erro. Cada envio vira linha no registro global (um item por resumo ou alerta),
que serve de contador da cota e de trava contra mandar duas vezes a mesma coisa.

Disparo: `rodar()` é chamado pela tarefa de hora em hora (`POST /tarefas/cargas`, minuto 17), depois das cargas.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import httpx

from .rotulos import eh_moeda

log = logging.getLogger("lastro.emails")

FUSO = ZoneInfo("America/Sao_Paulo")
HORA_RESUMO = 18
DIA_SEMANAL = 4  # sexta (segunda = 0)
COTA_RESUMOS = 250
COTA_ALERTAS = 290
COTA_BREVO = 300
JANELA_ALERTA_H = 3  # só vira e-mail o alerta de um cálculo recente (evita disparar o histórico inteiro no 1º dia)
FREQUENCIAS = {"nenhum": "não receber", "diario": "todo dia às 18h", "semanal": "toda sexta às 18h"}
REMETENTE = {"name": "Lastro", "email": "lixumlabs@gmail.com"}
URL_BREVO = "https://api.brevo.com/v3/smtp/email"


def padrao(papel: str) -> dict[str, Any]:
    """Preferência de quem nunca mexeu: admin e gestor recebem o semanal e os alertas (grill de 01/12)."""
    liga = papel in ("admin", "gestor")
    return {"resumo": "semanal" if liga else "nenhum", "alertas": liga}


def preferencia(guardada: dict | None, papel: str) -> dict[str, Any]:
    p = padrao(papel)
    if guardada and guardada.get("resumo") is not None:
        p = {"resumo": guardada["resumo"], "alertas": bool(guardada["alertas"])}
    return p


# ---- descadastro: link assinado, sem login ------------------------------------------------

def token_descadastro(segredo: str, tenant: str, email: str) -> str:
    """Link de descadastro que não expira e não precisa de login: só desliga os e-mails de quem está no token."""
    corpo = base64.urlsafe_b64encode(f"{tenant}\n{email.lower()}".encode()).decode().rstrip("=")
    assin = hmac.new(segredo.encode(), f"descadastro:{corpo}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{corpo}.{assin}"


def ler_descadastro(segredo: str, token: str) -> tuple[str, str] | None:
    try:
        corpo, assin = token.split(".", 1)
        certo = hmac.new(segredo.encode(), f"descadastro:{corpo}".encode(), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(assin, certo):
            return None
        tenant, email = base64.urlsafe_b64decode(corpo + "=" * (-len(corpo) % 4)).decode().split("\n", 1)
    except ValueError:  # inclui base64 inválido e texto que não é UTF-8
        return None
    return tenant, email


# ---- Brevo --------------------------------------------------------------------------------

class Transporte(Protocol):
    def __call__(self, corpo: dict[str, Any]) -> None: ...


class SemChave(RuntimeError):
    pass


def transporte_brevo(chave: str | None = None, cliente: httpx.Client | None = None) -> Transporte:
    """POST na API transacional da Brevo. A chave vem do ambiente (Render); sem ela, nada sai."""
    chave = chave if chave is not None else os.environ.get("BREVO_API_KEY", "")
    if not chave:
        raise SemChave("BREVO_API_KEY não configurada: o resumo fica só no portal")

    def enviar(corpo: dict[str, Any]) -> None:
        c = cliente or httpx.Client(timeout=20)
        r = c.post(URL_BREVO, json=corpo, headers={"api-key": chave, "accept": "application/json"})
        if r.status_code >= 300:
            raise RuntimeError(f"Brevo respondeu {r.status_code}")

    return enviar


# ---- conteúdo -----------------------------------------------------------------------------

def formatar(valor: float | None, ind: dict) -> str:
    if valor is None:
        return "sem valor"
    med = ind.get("medida") or {}
    if med.get("agregacao") == "razao" or med.get("formato") == "pct":
        return f"{valor * 100:.1f}%".replace(".", ",")
    moeda = eh_moeda(med)
    texto = f"{valor:,.2f}" if moeda or abs(valor) < 1000 else f"{valor:,.0f}"
    texto = texto.replace(",", "_").replace(".", ",").replace("_", ".")
    texto = texto.removesuffix(",00")
    return f"R$ {texto}" if moeda else texto


def linha_indicador(ind: dict, snap: dict | None) -> dict[str, str]:
    """Só o número agregado e o rótulo do período. O texto de erro do cálculo não vai para o e-mail."""
    if not snap or snap.get("valor") is None:
        return {"nome": ind["nome"], "valor": "não calculou", "detalhe": "veja no portal", "estado": "erro"}
    alertas = [a for a in (snap.get("alertas") or []) if a.get("tipo") != "erro"]
    detalhe = []
    if snap.get("rotulo"):
        detalhe.append(snap["rotulo"])
    if snap.get("variacao") is not None:
        detalhe.append(f"{'+' if snap['variacao'] >= 0 else '−'}{abs(snap['variacao']) * 100:.0f}% contra o período anterior")
    if ind.get("meta") is not None:
        detalhe.append(f"meta {formatar(ind['meta'], ind)}")
    return {"nome": ind["nome"], "valor": formatar(snap["valor"], ind), "detalhe": " · ".join(detalhe),
            "estado": "alerta" if alertas else "ok"}


def texto_alerta(ind: dict, alerta: dict) -> str:
    if alerta.get("tipo") == "erro":
        return f"{ind['nome']}: não calculou na última atualização (veja no portal)"
    return alerta["texto"]


@dataclass
class Mensagem:
    assunto: str
    html: str
    texto: str


_COR = {"chao": "#EEF1F3", "sup": "#FFFFFF", "tinta": "#111820", "quieta": "#56606B", "linha": "#D6DCE2",
        "ouro": "#B58324", "ouro_tx": "#8A6214", "ok": "#2E6B4E", "erro": "#A3392B", "aviso": "#8D6210"}


def _casca(empresa: str, titulo: str, miolo: str, portal: str, descadastro: str, preferencias: str) -> str:
    """HTML de e-mail: tabela única de 560px que encolhe no celular, estilos inline, fontes do sistema."""
    e = html.escape
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{e(titulo)}</title></head>
<body style="margin:0;padding:0;background:{_COR['chao']};font-family:'Segoe UI',system-ui,-apple-system,Helvetica,Arial,sans-serif;color:{_COR['tinta']}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{_COR['chao']}"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:{_COR['sup']};border:1px solid {_COR['linha']};border-radius:12px">
<tr><td style="padding:20px 24px 8px;border-bottom:3px solid {_COR['ouro']}">
<span style="font-size:20px;font-weight:800;letter-spacing:-.02em">lastro</span><span style="color:{_COR['ouro']};font-weight:800">.</span>
<p style="margin:6px 0 0;font-size:13px;color:{_COR['quieta']}">{e(empresa)}</p></td></tr>
<tr><td style="padding:20px 24px"><h1 style="margin:0 0 12px;font-size:20px;line-height:1.3">{e(titulo)}</h1>{miolo}
<p style="margin:24px 0 0"><a href="{e(portal)}" style="display:inline-block;background:{_COR['ouro']};color:#1A1408;text-decoration:none;font-weight:600;padding:12px 18px;border-radius:8px">abrir o portal</a></p></td></tr>
<tr><td style="padding:16px 24px;border-top:1px solid {_COR['linha']};font-size:12px;line-height:1.5;color:{_COR['quieta']}">
Você recebe este e-mail porque tem acesso ao Lastro da {e(empresa)}. Só vão números agregados da sua empresa.<br>
<a href="{e(preferencias)}" style="color:{_COR['ouro_tx']}">mudar a frequência</a> · <a href="{e(descadastro)}" style="color:{_COR['ouro_tx']}">não quero mais receber</a></td></tr>
</table></td></tr></table></body></html>"""


def _rodape_texto(portal: str, descadastro: str, preferencias: str) -> str:
    return (f"\n\nAbrir o portal: {portal}\nMudar a frequência: {preferencias}\nNão quero mais receber: {descadastro}\n"
            "Só vão números agregados da sua empresa.")


def _bloco_tarefas(tarefas: list[dict], titulo: str) -> tuple[str, str]:
    """HTML e texto de uma lista curta de tarefas (título e prazo), para o resumo e o lembrete (LST-68)."""
    e = html.escape
    itens = "".join(f'<li style="margin:0 0 6px;font-size:15px;line-height:1.4">{e(t["titulo"])} '
                    f'<span style="color:{_COR["quieta"]};font-size:13px">· prazo {_data_br(t["prazo"])}</span></li>' for t in tarefas[:10])
    mais = f'<p style="margin:4px 0 0;font-size:13px;color:{_COR["quieta"]}">e mais {len(tarefas) - 10}</p>' if len(tarefas) > 10 else ""
    h = f'<p style="margin:16px 0 6px;font-size:15px;font-weight:700">{e(titulo)}</p><ul style="margin:0;padding-left:20px">{itens}</ul>{mais}'
    t = f"\n{titulo}:\n" + "\n".join(f"- {x['titulo']} (prazo {_data_br(x['prazo'])})" for x in tarefas[:10])
    return h, t


def _data_br(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))


def montar_lembrete(empresa: str, tarefas: list[dict], portal: str, descadastro: str) -> Mensagem:
    """Véspera do prazo (LST-68): um e-mail só com as tarefas da pessoa que vencem amanhã."""
    titulo = "Uma tarefa vence amanhã" if len(tarefas) == 1 else f"{len(tarefas)} tarefas vencem amanhã"
    h, t = _bloco_tarefas(tarefas, "Para amanhã")
    pref = portal + "/#conta"
    miolo = f'<p style="margin:0 0 4px;font-size:15px">Um lembrete do Lastro para você se organizar.</p>{h}'
    return Mensagem(f"{empresa}: {titulo.lower()}", _casca(empresa, titulo, miolo, portal, descadastro, pref),
                    f"{titulo} · {empresa}\n{t}" + _rodape_texto(portal, descadastro, pref))


def montar_resumo(empresa: str, linhas: list[dict[str, str]], frequencia: str, portal: str, descadastro: str,
                  atrasadas: list[dict] | None = None) -> Mensagem:
    e = html.escape
    quando = "do dia" if frequencia == "diario" else "da semana"
    em_alerta = sum(x["estado"] != "ok" for x in linhas)
    titulo = f"Seus números {quando}" if linhas else f"Seu resumo {quando}"
    cor = {"ok": _COR["ok"], "alerta": _COR["aviso"], "erro": _COR["erro"]}
    selo = {"ok": "", "alerta": "atenção", "erro": "não calculou"}
    itens = "".join(
        f"""<tr><td style="padding:12px 0;border-bottom:1px solid {_COR['linha']}">
<p style="margin:0;font-size:14px;color:{_COR['quieta']}">{e(x['nome'])}{f' <b style="color:{cor[x["estado"]]}">· {selo[x["estado"]]}</b>' if selo[x['estado']] else ''}</p>
<p style="margin:2px 0 0;font-size:24px;font-weight:700;font-variant-numeric:tabular-nums">{e(x['valor'])}</p>
<p style="margin:2px 0 0;font-size:13px;color:{_COR['quieta']}">{e(x['detalhe'])}</p></td></tr>""" for x in linhas)
    atrasadas = atrasadas or []
    aviso = (f'<p style="margin:0 0 8px;font-size:15px">{em_alerta} {"indicador pede" if em_alerta == 1 else "indicadores pedem"} atenção.</p>'
             if em_alerta else '<p style="margin:0 0 8px;font-size:15px">Tudo dentro do esperado.</p>') if linhas else ""
    miolo = aviso + (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{itens}</table>' if linhas else "")
    pref = portal + "/#conta"
    texto = f"{titulo} · {empresa}\n\n" + "\n".join(
        f"- {x['nome']}: {x['valor']}" + (f" ({x['detalhe']})" if x["detalhe"] else "") + (f" [{selo[x['estado']]}]" if selo[x["estado"]] else "")
        for x in linhas)
    if atrasadas:  # LST-68: as tarefas atrasadas da pessoa entram no resumo
        h, t = _bloco_tarefas(atrasadas, f"{len(atrasadas)} {'tarefa atrasada' if len(atrasadas) == 1 else 'tarefas atrasadas'}")
        miolo, texto = miolo + h, texto + "\n" + t
    texto += _rodape_texto(portal, descadastro, pref)
    assunto = f"{empresa}: {titulo.lower()}" + (f" ({em_alerta} em atenção)" if em_alerta else "") + (
        f" · {len(atrasadas)} {'tarefa atrasada' if len(atrasadas) == 1 else 'tarefas atrasadas'}" if atrasadas else "")
    return Mensagem(assunto, _casca(empresa, titulo, miolo, portal, descadastro, pref), texto)


def montar_alerta(empresa: str, textos: list[str], portal: str, descadastro: str) -> Mensagem:
    e = html.escape
    titulo = "Um indicador pede atenção" if len(textos) == 1 else f"{len(textos)} indicadores pedem atenção"
    itens = "".join(f'<li style="margin:0 0 8px;font-size:15px;line-height:1.4">{e(t)}</li>' for t in textos)
    miolo = (f'<p style="margin:0 0 12px;font-size:15px">A atualização de agora recalculou os números e encontrou:</p>'
             f'<ul style="margin:0;padding-left:20px">{itens}</ul>')
    pref = portal + "/#conta"
    texto = f"{titulo} · {empresa}\n\n" + "\n".join(f"- {t}" for t in textos) + _rodape_texto(portal, descadastro, pref)
    return Mensagem(f"{empresa}: {titulo.lower()}", _casca(empresa, titulo, miolo, portal, descadastro, pref), texto)


# ---- o que está devido --------------------------------------------------------------------

def chave_resumo(frequencia: str, agora: datetime) -> str | None:
    """A chave do resumo devido agora, ou None. Diário: a partir das 18h do dia. Semanal: sexta a partir das 18h."""
    local = agora.astimezone(FUSO)
    if local.hour < HORA_RESUMO:
        return None
    if frequencia == "diario":
        return f"resumo:diario:{local.date().isoformat()}"
    if frequencia == "semanal" and local.weekday() == DIA_SEMANAL:
        ano, sem, _ = local.isocalendar()
        return f"resumo:semanal:{ano}-S{sem:02d}"
    return None


def alertas_novos(repo: Any, agora: datetime) -> list[tuple[str, str]]:
    """(chave, texto) dos alertas que surgiram no último cálculo de cada indicador: estavam ausentes no cálculo
    anterior e o cálculo é recente. Um alerta que continua não volta a sair."""
    limite = (agora - timedelta(hours=JANELA_ALERTA_H)).timestamp()
    out = []
    for ind in repo.indicadores():
        vals = repo.valores_indicador(ind["id"], 2)
        if not vals or vals[-1]["em"] < limite:
            continue
        antes = {a.get("tipo") for a in (vals[-2]["alertas"] if len(vals) > 1 else [])}
        dia = datetime.fromtimestamp(vals[-1]["em"], FUSO).date().isoformat()
        for a in vals[-1]["alertas"] or []:
            if a.get("tipo") not in antes:
                out.append((f"alerta:{ind['id']}:{a.get('tipo')}:{dia}", texto_alerta(ind, a)))
    return out


def resumo_da_empresa(repo: Any) -> list[dict[str, str]]:
    linhas = []
    for ind in repo.indicadores():
        ult = repo.valores_indicador(ind["id"], 1)
        linhas.append(linha_indicador(ind, ult[-1] if ult else None))
    return linhas


# ---- disparo ------------------------------------------------------------------------------

def dia_local(agora: datetime) -> str:
    return agora.astimezone(FUSO).date().isoformat()


def rodar(banco: Any, url_portal: str, segredo: str, agora: datetime | None = None, transporte: Transporte | None = None,
          nome_empresa: Callable[[str], str | None] | None = None) -> dict[str, int]:
    """Uma passada: alertas novos e resumos devidos de todas as empresas. Devolve a contagem por resultado.

    Sem chave da Brevo, nada é registrado (o resumo continua no portal). A cota é global, contada no servidor."""
    agora = agora or datetime.now(FUSO)
    if transporte is None:
        try:
            transporte = transporte_brevo()
        except SemChave:
            return {"sem_chave": 1}
    dia = dia_local(agora)
    url_portal = url_portal.rstrip("/")
    nome_empresa = nome_empresa or banco.nome_tenant
    cont = {"enviado": 0, "cota": 0, "falhou": 0}
    por_tenant: dict[str, list[dict]] = {}
    for d in banco.destinatarios_email():
        por_tenant.setdefault(d["tenant_id"], []).append(d)
    for tenant, pessoas in sorted(por_tenant.items()):
        repo = banco.repo(tenant, "agendador@lastro", "admin")
        empresa = nome_empresa(tenant) or tenant
        try:
            novos = alertas_novos(repo, agora)
            linhas: list[dict[str, str]] | None = None
            from . import modulos

            tarefas = banco.tarefas(tenant, "agendador@lastro", "admin") if modulos.ligados(repo.modulos())["tarefas"] else None
        except Exception as e:  # noqa: BLE001  (uma empresa com problema não para as outras)
            log.error("emails: falha ao ler %s: %s", tenant, type(e).__name__)
            continue
        for p in pessoas:
            pref = preferencia(p, p["papel"])
            desc = f"{url_portal}/descadastrar?t={token_descadastro(segredo, tenant, p['email'])}"
            envios: list[tuple[str, list[str], Mensagem]] = []
            if pref["alertas"] and novos:
                ja = banco.ja_enviados(tenant, p["email"], [k for k, _ in novos])
                frescos = [(k, t) for k, t in novos if k not in ja]
                if frescos:
                    envios.append(("alerta", [k for k, _ in frescos], montar_alerta(empresa, [t for _, t in frescos], url_portal, desc)))
            abertas = tarefas.da_pessoa(p["email"]) if tarefas else []
            hoje_l = agora.astimezone(FUSO).date()
            amanha = (hoje_l + timedelta(days=1)).isoformat()
            vespera = [t for t in abertas if t["prazo"] == amanha]
            if pref["alertas"] and vespera and agora.astimezone(FUSO).hour >= HORA_RESUMO:  # LST-68: lembrete da véspera
                chaves_t = [f"tarefa:{t['id']}:{t['prazo']}" for t in vespera]
                ja = banco.ja_enviados(tenant, p["email"], chaves_t)
                frescas = [(k, t) for k, t in zip(chaves_t, vespera, strict=True) if k not in ja]
                if frescas:
                    envios.append(("alerta", [k for k, _ in frescas], montar_lembrete(empresa, [t for _, t in frescas], url_portal, desc)))
            chave = chave_resumo(pref["resumo"], agora)
            if chave and not banco.ja_enviados(tenant, p["email"], [chave]):
                if linhas is None:
                    linhas = resumo_da_empresa(repo)
                atrasadas = [t for t in abertas if t["prazo"] < hoje_l.isoformat()]
                if linhas or atrasadas:  # sem indicador e sem tarefa atrasada, nada de e-mail vazio
                    envios.append(("resumo", [chave], montar_resumo(empresa, linhas, pref["resumo"], url_portal, desc, atrasadas)))
            for tipo, chaves, msg in envios:
                limite = COTA_ALERTAS if tipo == "alerta" else COTA_RESUMOS
                if banco.envios_no_dia(dia) >= limite:
                    status = "cota"
                else:
                    try:
                        transporte({"sender": REMETENTE, "to": [{"email": p["email"], "name": p.get("nome") or p["email"]}],
                                    "subject": msg.assunto, "htmlContent": msg.html, "textContent": msg.texto,
                                    "headers": {"List-Unsubscribe": f"<{desc}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}, "tags": [f"lastro-{tipo}"]})
                        status = "enviado"
                    except Exception as e:  # noqa: BLE001
                        log.error("emails: Brevo falhou para %s: %s", tenant, type(e).__name__)
                        status = "falhou"
                banco.registrar_envio(tenant, p["email"], tipo, chaves, status, dia, uuid.uuid4().hex)
                cont[status] += 1
    return cont


def aviso_cota(banco: Any, tenant: str, agora: datetime | None = None) -> dict | None:
    """Para a tela inicial do admin: e-mails desta empresa que a cota do dia segurou."""
    agora = agora or datetime.now(FUSO)
    n = banco.retidos_por_cota(tenant, dia_local(agora))
    if not n:
        return None
    return {"tipo": "erro", "texto": f"A cota de e-mail do dia acabou: {n} {'e-mail não saiu' if n == 1 else 'e-mails não saíram'}. "
                                     "Os números estão aqui no portal e o envio volta amanhã, sem custo."}
