"""O Financeiro como fonte (card LST-69): contas de onde vierem (Lastro ou ERP), instantâneo e indicadores prontos.

- `carregar` devolve as contas e a configuração da empresa: no modo Lastro, da tabela `fin_contas`; no modo ERP (só
  leitura, ADR 0002), da última carga das fontes do conector escolhidas pelo admin. Fluxo, DRE e fechamento usam isso.
- `gravar` escreve o instantâneo `fin_contas` (Parquet na pasta da empresa) e o cadastra como fonte, fora da cota de
  fontes. Uma linha a mais, tipo `saldo`, leva o saldo inicial, para o saldo projetado sair por SQL.
- Os 4 indicadores prontos do grill de 02/12 (origem `financeiro`) calculam direto sobre o instantâneo, como os do CRM.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import financeiro as fin

FONTE = "fin_contas"
COLUNAS = {"conta_id": "string", "tipo": "string", "descricao": "string", "parceiro": "string", "categoria": "string", "grupo_dre": "string",
           "vencimento": "string", "valor": "float64", "situacao": "string", "pago_em": "string", "valor_pago": "float64", "parcela": "string",
           "sinal": "Int64", "no_caixa": "boolean"}

_EFETIVO = "coalesce(valor_pago, valor)"


@dataclass(frozen=True)
class Pronto:
    chave: str
    nome: str
    base: str
    expr: str
    periodo: str
    formato: str
    sentido: str
    descricao: str


PRONTOS = (
    Pronto("saldo_30", "Saldo projetado em 30 dias",
           "SELECT * FROM {fonte} WHERE situacao <> 'cancelada'",
           "coalesce(sum(CASE WHEN situacao = 'quitada' AND no_caixa AND TRY_CAST(pago_em AS DATE) <= current_date THEN sinal * " + _EFETIVO +
           " WHEN situacao = 'aberta' AND TRY_CAST(vencimento AS DATE) <= current_date + 30 THEN sinal * valor ELSE 0 END), 0)",
           "total", "moeda", "maior", "Saldo de hoje mais o que vence nos próximos 30 dias (e o que já venceu e segue em aberto)."),
    Pronto("receber_vencido", "A receber vencido",
           "SELECT * FROM {fonte} WHERE tipo = 'receber' AND situacao = 'aberta' AND TRY_CAST(vencimento AS DATE) < current_date",
           "coalesce(sum(valor), 0)", "total", "moeda", "menor", "Contas a receber vencidas e ainda em aberto."),
    Pronto("resultado_mes", "Resultado do mês",
           "SELECT *, TRY_CAST(vencimento AS DATE) AS _data FROM {fonte} WHERE situacao <> 'cancelada' AND tipo <> 'saldo'",
           f"coalesce(sum(sinal * {_EFETIVO}), 0)", "mes", "moeda", "maior",
           "Receitas menos custos e despesas do mês (DRE por vencimento), contra o mês anterior até o mesmo dia."),
    Pronto("despesas_mes", "Despesas do mês",
           "SELECT *, TRY_CAST(vencimento AS DATE) AS _data FROM {fonte} WHERE situacao <> 'cancelada' AND tipo = 'pagar'",
           f"coalesce(sum({_EFETIVO}), 0)", "mes", "moeda", "menor", "Contas a pagar do mês, contra o mês anterior até o mesmo dia."),
)
POR_CHAVE = {p.chave: p for p in PRONTOS}


def _plataforma(banco: Any, cfg: Any, tenant: str) -> Any:
    from .servico import Plataforma

    return Plataforma(cfg, banco.repo(tenant, "sistema@lastro", "admin"))


def carregar(banco: Any, cfg: Any, tenant: str, repo: Any = None) -> dict:
    """Contas e configuração. `repo` é o FinanceiroRepo de quem pediu (a RLS é dele); sem ele, o do sistema."""
    r = repo or banco.financeiro(tenant, "sistema@lastro", "admin")
    conf = r.config()
    if conf["origem"] != "erp":
        return {"contas": r.contas(), "config": conf, "origem": "lastro", "avisos": []}
    plat = _plataforma(banco, cfg, tenant)
    erp = conf["erp"]
    fontes = {f["id"]: f for f in plat.repo.fontes([int(x["id"]) for x in erp.get("fontes", [])])}
    cats = r.categorias(todas=True)
    contas, avisos = [], []
    for x in erp.get("fontes", []):
        f = fontes.get(int(x["id"]))
        if not f:
            avisos.append("uma fonte do ERP não existe mais; escolha de novo em Ajustes")
            continue
        try:
            _, linhas = fin.ler_fonte(f, plat.pasta / "financeiro" / "erp")
        except Exception as e:  # noqa: BLE001  (fonte ainda sem carga ou arquivo ilegível: vira aviso, não erro)
            avisos.append(f"não consegui ler a fonte {f['nome']} ({type(e).__name__}); confira a carga do conector")
            continue
        cs, ruins = fin.contas_do_erp(linhas, x.get("tipo", "coluna"), x.get("mapa") or {}, x.get("situacoes") or {}, cats)
        for c in cs:
            c["id"] = f"{f['id']}:{c['id_erp']}"
        contas += cs
        if ruins:
            avisos.append(f"{ruins} {'linha' if ruins == 1 else 'linhas'} de {f['nome']} sem vencimento ou valor válido ficaram de fora")
    contas.sort(key=lambda c: c["vencimento"])
    return {"contas": contas, "config": conf, "origem": "erp", "avisos": avisos}


def linhas_instantaneo(contas: list[dict], conf: dict) -> list[dict]:
    desde = conf.get("saldo_data") or "0000-01-01"
    out = [{"conta_id": "saldo", "tipo": "saldo", "descricao": "Saldo inicial", "parceiro": None, "categoria": None, "grupo_dre": None,
            "vencimento": desde if conf.get("saldo_data") else None, "valor": float(conf.get("saldo_inicial") or 0), "situacao": "quitada",
            "pago_em": conf.get("saldo_data") or "1900-01-01", "valor_pago": float(conf.get("saldo_inicial") or 0), "parcela": None,
            "sinal": 1, "no_caixa": True}]
    for c in contas:
        out.append({"conta_id": str(c["id"]), "tipo": c["tipo"], "descricao": c.get("descricao"), "parceiro": c.get("parceiro"),
                    "categoria": c.get("categoria"), "grupo_dre": c.get("grupo_dre"), "vencimento": c["vencimento"], "valor": float(c["valor"]),
                    "situacao": c["situacao"], "pago_em": c.get("pago_em"),
                    "valor_pago": None if c.get("valor_pago") is None else float(c["valor_pago"]), "parcela": c.get("parcela"),
                    "sinal": 1 if c["tipo"] == "receber" else -1, "no_caixa": bool(c.get("pago_em")) and c["pago_em"] >= desde})
    return out


def gravar(banco: Any, cfg: Any, tenant: str) -> int:
    """Grava o instantâneo e garante a fonte. Devolve o id da fonte."""
    import pandas as pd

    dados = carregar(banco, cfg, tenant)
    df = pd.DataFrame(linhas_instantaneo(dados["contas"], dados["config"]), columns=list(COLUNAS))
    for col, tipo in COLUNAS.items():
        df[col] = df[col].astype(tipo)
    plat = _plataforma(banco, cfg, tenant)
    pasta = Path(plat.pasta) / "financeiro" / "fonte"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / f"{FONTE}.parquet"
    tmp = arq.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(arq)
    f = next((f for f in plat.repo.fontes() if f["nome"] == FONTE), None)
    return f["id"] if f and f["caminho"] == str(arq) else plat.repo.adicionar_fonte(FONTE, "arquivo", str(arq))


def publicar(banco: Any, cfg: Any, tenant: str) -> None:
    """Depois de uma mudança no Financeiro (ou de uma carga do ERP): instantâneo novo e recálculo dos indicadores."""
    from . import indicadores

    fid = gravar(banco, cfg, tenant)
    plat = _plataforma(banco, cfg, tenant)
    for ind in plat.repo.indicadores():
        if ind.get("origem") == "financeiro" and ind.get("fonte_id") == fid:
            indicadores.atualizar(plat, ind)


def depois_da_carga(banco: Any, cfg: Any, tenant: str, fonte_id: int) -> bool:
    """A carga de um conector usado pelo modo ERP atualiza o Financeiro. Devolve se publicou."""
    conf = banco.financeiro(tenant, "sistema@lastro", "admin").config()
    if conf["origem"] != "erp" or int(fonte_id) not in {int(x["id"]) for x in conf["erp"].get("fontes", [])}:
        return False
    publicar(banco, cfg, tenant)
    return True


def prontos(repo: Any) -> list[dict]:
    ativos = {(i.get("medida") or {}).get("pronto") for i in repo.indicadores() if i.get("origem") == "financeiro"}
    return [{"chave": p.chave, "nome": p.nome, "descricao": p.descricao, "periodo": p.periodo, "ativo": p.chave in ativos} for p in PRONTOS]


def ativar(banco: Any, cfg: Any, tenant: str, repo: Any, chave: str, autor: str) -> int:
    """Cria o indicador pronto (o `repo` é o de quem pediu) e calcula o primeiro valor."""
    from . import indicadores, modulos
    from .servico import Plataforma

    p = POR_CHAVE.get(chave)
    if not p:
        raise ValueError("indicador pronto desconhecido")
    if any((i.get("medida") or {}).get("pronto") == chave for i in repo.indicadores() if i.get("origem") == "financeiro"):
        raise ValueError("este indicador já está ativo")
    modulos.conferir_cota("indicadores", "indicadores", repo.uso_cota().get("indicadores", 0))
    fid = gravar(banco, cfg, tenant)
    medida = {"tipo": "financeiro", "pronto": p.chave, "nome": p.nome, "base": p.base, "expr": p.expr, "formato": p.formato}
    iid = repo.criar_indicador(p.nome, None, medida, p.periodo, None, p.sentido, autor, origem="financeiro", fonte_id=fid)
    indicadores.atualizar(Plataforma(cfg, repo), repo.indicador(iid))
    return iid
