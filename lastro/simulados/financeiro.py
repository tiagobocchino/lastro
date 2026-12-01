"""Base simulada de títulos a receber e a pagar (card LST-65): testa os modelos de inadimplência e de contas a pagar.

Nada aqui é dado real. As datas são geradas em torno de `hoje` (vencidos, a vencer nesta semana e depois), com semente:
a mesma semente e o mesmo dia geram sempre a mesma base. O formato é o de uma exportação de ERP: uma linha por título,
com o tipo (receber ou pagar), o parceiro, a emissão, o vencimento, o valor e a data do pagamento (vazia se em aberto).

Sujeiras de propósito: título reenviado (mesmo id duas vezes) e parceiro com espaços sobrando.

`gabarito()` aplica as definições aprovadas no grill de 01/12 com pandas:
- inadimplência = valor a receber vencido e não pago ÷ valor a receber vencido (vencimento antes de hoje);
- contas a pagar da semana = valor a pagar em aberto com vencimento de hoje até hoje + 6 dias.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

CLIENTES = ["Padaria Sol", "Mercado Bom Preço", "Clínica Vida", "Oficina Rápida", "Escola Aprender", "Hotel Central",
            "Farmácia Saúde", "Loja Estilo", "Academia Forte", "Restaurante Sabor"]
FORNECEDORES = ["Distribuidora Norte", "Energia Local", "Aluguel Imóveis", "Transportes Já", "Papelaria Total", "Contabilidade Fácil"]
CATEGORIAS_PAGAR = ["Fornecedor", "Energia", "Aluguel", "Frete", "Material de escritório", "Serviços"]


def gerar(semente: int = 65, hoje: date | None = None, titulos: int = 600) -> list[dict[str, Any]]:
    hoje = hoje or date.today()  # noqa: DTZ011  (o mesmo relógio do current_date do DuckDB, que o modelo usa)
    rnd = random.Random(semente)
    regs: list[dict[str, Any]] = []
    for i in range(1, titulos + 1):
        tipo = "receber" if rnd.random() < 0.6 else "pagar"
        vencimento = hoje + timedelta(days=rnd.randint(-150, 45))
        emissao = vencimento - timedelta(days=rnd.choice([15, 28, 30, 45]))
        valor = round(rnd.uniform(80, 9000), 2)
        pagamento = None
        if vencimento < hoje:  # vencido: a maioria foi paga, parte com atraso; o resto está em aberto
            if rnd.random() < (0.82 if tipo == "receber" else 0.95):
                pagamento = min(hoje, vencimento + timedelta(days=rnd.choice([0, 0, 0, 2, 5, 12, 30])))
        elif rnd.random() < 0.15:  # pago adiantado
            pagamento = max(emissao, hoje - timedelta(days=rnd.randint(0, 5)))
        parceiro = rnd.choice(CLIENTES if tipo == "receber" else FORNECEDORES)
        if rnd.random() < 0.05:
            parceiro = f"  {parceiro} "
        regs.append({"titulo_id": f"T{i:05d}", "tipo": tipo, "parceiro": parceiro,
                     "categoria": "Venda" if tipo == "receber" else rnd.choice(CATEGORIAS_PAGAR),
                     "emissao": emissao.isoformat(), "vencimento": vencimento.isoformat(), "valor": valor,
                     "data_pagamento": pagamento.isoformat() if pagamento else None})
    regs += [dict(r) for r in rnd.sample(regs, 12)]  # reenvio: o mesmo título duas vezes
    rnd.shuffle(regs)
    return regs


def gabarito(regs: list[dict[str, Any]], hoje: date | None = None) -> dict[str, Any]:
    hoje = pd.Timestamp(hoje or date.today())  # noqa: DTZ011  (idem)
    df = pd.DataFrame(regs).drop_duplicates(subset=["titulo_id"], keep="last")
    venc, pag = pd.to_datetime(df["vencimento"]), pd.to_datetime(df["data_pagamento"])
    receber, pagar = df["tipo"] == "receber", df["tipo"] == "pagar"
    vencido = receber & (venc < hoje)
    aberto = pag.isna()
    semana = pagar & aberto & (venc >= hoje) & (venc < hoje + pd.Timedelta(days=7))
    return {
        "titulos": len(df),
        "receber_vencido": round(float(df.loc[vencido, "valor"].sum()), 2),
        "receber_vencido_aberto": round(float(df.loc[vencido & aberto, "valor"].sum()), 2),
        "inadimplencia": float(df.loc[vencido & aberto, "valor"].sum() / df.loc[vencido, "valor"].sum()),
        "pagar_semana": round(float(df.loc[semana, "valor"].sum()), 2),
        "pagar_semana_titulos": int(semana.sum()),
    }


def exportar(regs: list[dict[str, Any]], destino: Path) -> Path:
    arq = Path(destino) / "titulos.csv"
    arq.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(regs).to_csv(arq, index=False)
    return arq
