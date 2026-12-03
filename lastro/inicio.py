"""Tela inicial do dono (LST-63): os números das análises aprovadas, o que precisa de atenção e os primeiros passos.

Função pura sobre o que a API já tem (análises, cargas, uso da cota, módulos e papel): a rota `/api/inicio` só junta os
dados. Cada aviso aponta para a tela onde se resolve (`rota` e `alvo`), e só aparece para quem pode resolver.
"""

from __future__ import annotations

from typing import Any

from . import modulos
from .rotulos import eh_moeda, legivel

MAX_NUMEROS = 6
ALERTA_COTA = 0.8  # avisa quando passa de 80% da cota grátis


def _numero(d: dict) -> dict | None:
    r = d.get("resultado") or {}
    total = (r.get("resposta") or {}).get("total")
    if total is None:
        return None
    medida = (r.get("modelo") or {}).get("medida") or "total"
    rev = r.get("revisao") or {}
    return {"id": d["id"], "pergunta": d["pergunta"], "valor": total, "medida": legivel(medida), "moeda": eh_moeda({"coluna": medida, "agregacao": "soma"}),
            "revisor": rev.get("revisor"), "linhas": len((r.get("resposta") or {}).get("linhas") or [])}


def montar(demandas: list[dict], cargas: list[dict], uso: dict[str, int], escolhas: dict[str, bool], papel: str,
           n_fontes: int, n_usuarios: int, alertas_indicadores: list[dict] | None = None) -> dict[str, Any]:
    perm = modulos.permissoes(escolhas, papel)
    pode = lambda m, a: a in perm.get(m, [])
    aprovadas = [d for d in demandas if d["status"] == "aprovada"]
    numeros = [n for n in (_numero(d) for d in aprovadas) if n][:MAX_NUMEROS]

    atencao: list[dict] = [{"tipo": a.get("tipo") if a.get("tipo") in ("crm", "tarefas") else "indicador",
                            "nivel": a.get("nivel") or ("erro" if a["tipo"] == "erro" else "aviso"), "texto": a["texto"],
                            "rota": a.get("rota", "indicadores"), "alvo": a.get("indicador")} | ({"acao": a["acao"]} if a.get("acao") else {})
                           for a in (alertas_indicadores or [])]
    if pode("analises", "revisar"):
        em_rev = [d for d in demandas if d["status"] == "em_revisao"]
        if em_rev:
            atencao.append({"tipo": "revisao", "nivel": "acao", "texto": f"{len(em_rev)} {'análise espera' if len(em_rev) == 1 else 'análises esperam'} a sua revisão",
                            "rota": "analises", "alvo": em_rev[0]["id"]})
    if pode("analises", "criar"):
        paradas = [d for d in demandas if d["status"] in ("grill", "pronta")]
        if paradas:
            atencao.append({"tipo": "parada", "nivel": "acao", "texto": f"{len(paradas)} {'análise parada' if len(paradas) == 1 else 'análises paradas'} antes de rodar (falta responder ou rodar os agentes)",
                            "rota": "analises", "alvo": paradas[0]["id"]})
        reprovadas = [d for d in demandas if d["status"] == "reprovada"]
        if reprovadas:
            atencao.append({"tipo": "reprovada", "nivel": "aviso", "texto": f"{len(reprovadas)} {'análise reprovada' if len(reprovadas) == 1 else 'análises reprovadas'} pelo revisor",
                            "rota": "analises", "alvo": reprovadas[0]["id"]})
    if pode("conectores", "gerenciar"):
        falhas = [c for c in cargas if c.get("ultimo_status") in ("falhou", "cota")]
        if falhas:
            atencao.append({"tipo": "carga", "nivel": "erro", "texto": f"{len(falhas)} {'carga não atualizou' if len(falhas) == 1 else 'cargas não atualizaram'}",
                            "rota": "conectores", "alvo": falhas[0].get("saas")})
    if pode("configuracoes", "ver"):
        for m in modulos.MODULOS.values():
            if not modulos.ligados(escolhas).get(m.id):
                continue
            for c in m.cotas:
                usado = uso.get(c.recurso, 0)
                if c.limite and usado >= ALERTA_COTA * c.limite:
                    atencao.append({"tipo": "cota", "nivel": "aviso" if usado < c.limite else "erro",
                                    "texto": f"Cota grátis de {c.texto}: {usado} de {c.limite}", "rota": "configuracoes", "alvo": "modulos"})

    passos = []
    if papel == "admin":
        passos = [
            {"id": "fonte", "texto": "Conectar um sistema ou subir uma planilha", "feito": n_fontes > 0, "rota": "analises" if n_fontes == 0 else "conectores"},
            {"id": "analise", "texto": "Fazer a primeira análise", "feito": bool(demandas), "rota": "analises"},
            {"id": "aprovada", "texto": "Aprovar a primeira entrega", "feito": bool(aprovadas), "rota": "analises"},
            {"id": "equipe", "texto": "Convidar a equipe", "feito": n_usuarios > 1, "rota": "configuracoes", "alvo": "equipe"},
        ]
    return {"numeros": numeros, "atencao": atencao, "passos": passos,
            "resumo": {"aprovadas": len(aprovadas), "analises": len(demandas), "fontes": n_fontes}}
