"""
Aula 13 - Analise e Construcao de Modelos em Larga Escala
Etapa do projeto: analise do MercadoFacil sobre a base tratada (Aula 12/14).

A analise responde as perguntas de negocio do projeto com agregacoes em
larga escala (a mesma logica rodaria em Spark/MLlib; aqui opera sobre a
camada gold materializada em CSV, mantendo o mesmo contrato de funcoes):

  1. Onde e com quem as entregas mais atrasam? (regiao/transportadora)
  2. O atraso derruba a nota de avaliacao? (por faixa de atraso)
  3. Quais categorias/canais concentram cancelamento e devolucao?
  4. KPIs gerais (receita, ticket, % atrasados, nota media).
"""
import csv
import os
from collections import defaultdict

# Caminhos candidatos da base tratada (ajuste se o grupo usar a propria gold).
_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_PATHS = [
    os.environ.get("MERCADOFACIL_CSV", ""),
    os.path.join(
        _HERE,
        "..",
        "..",
        "aula-14-visualizacao-conclusao",
        "aws-lab",
        "data",
        "pedidos_mercadofacil_tratado.csv",
    ),
    os.path.join(_HERE, "..", "data", "pedidos_mercadofacil_tratado.csv"),
]

REGIAO_POR_UF = {
    "SP": "Sudeste", "RJ": "Sudeste", "MG": "Sudeste", "ES": "Sudeste",
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
    "BA": "Nordeste", "PE": "Nordeste", "CE": "Nordeste", "MA": "Nordeste",
    "PB": "Nordeste", "RN": "Nordeste", "AL": "Nordeste", "SE": "Nordeste", "PI": "Nordeste",
    "AM": "Norte", "PA": "Norte", "AC": "Norte", "RR": "Norte", "RO": "Norte",
    "TO": "Norte", "AP": "Norte",
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MT": "Centro-Oeste",
    "MS": "Centro-Oeste",
}

FAIXA_ATRASO = [
    ("0 - no prazo", lambda a: a <= 0),
    ("1-3 dias", lambda a: 1 <= a <= 3),
    ("4-7 dias", lambda a: 4 <= a <= 7),
    ("8+ dias", lambda a: a >= 8),
]


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def load_preprocessed_data(path=None):
    """Le a base tratada (tipos ja convertidos) e devolve lista de dicts."""
    candidates = [path] if path else DEFAULT_DATA_PATHS
    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            path = candidate
            break
    else:
        raise FileNotFoundError(
            "Base tratada nao encontrada; informe o caminho via "
            "build_model_or_analysis(data, data_path=...) ou MERCADOFACIL_CSV."
        )

    rows = []
    with open(path, encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            rows.append(
                {
                    "pedido_id": raw.get("pedido_id"),
                    "estado": raw.get("estado"),
                    "regiao": raw.get("regiao")
                    or REGIAO_POR_UF.get(raw.get("estado", ""), "Desconhecida"),
                    "canal": raw.get("canal"),
                    "categoria": raw.get("categoria"),
                    "transportadora": raw.get("transportadora"),
                    "status_pedido": raw.get("status_pedido"),
                    "valor_total": _to_float(raw.get("valor_total")),
                    "atraso_dias": _to_int(raw.get("atraso_dias")),
                    "nota_avaliacao": _to_int(raw.get("nota_avaliacao")),
                }
            )
    return rows


def build_model_or_analysis(preprocessed_data=None, data_path=None):
    """Agregacoes de negocio sobre os itens de pedido (camada gold)."""
    rows = preprocessed_data or load_preprocessed_data(data_path)

    entregues = [r for r in rows if r["status_pedido"] == "entregue"]
    com_nota = [r for r in entregues if r["nota_avaliacao"] is not None]
    problemas = [
        r for r in rows if r["status_pedido"] in ("cancelado", "devolvido")
    ]

    # 1) logistica por regiao e transportadora
    logistica = defaultdict(lambda: {"itens": 0, "atrasados": 0, "atraso_soma": 0.0})
    for row in entregues:
        key = (row["regiao"], row["transportadora"])
        acc = logistica[key]
        acc["itens"] += 1
        if row["atraso_dias"] is not None:
            acc["atraso_soma"] += row["atraso_dias"]
            if row["atraso_dias"] > 0:
                acc["atrasados"] += 1
    logistica_final = {
        f"{regiao} / {transportadora}": {
            "itens_entregues": acc["itens"],
            "pct_atrasados": round(100.0 * acc["atrasados"] / acc["itens"], 1),
            "atraso_medio_dias": round(acc["atraso_soma"] / acc["itens"], 2),
        }
        for (regiao, transportadora), acc in logistica.items()
    }

    # 2) efeito do atraso na nota
    nota_por_faixa = defaultdict(lambda: {"avaliacoes": 0, "nota_soma": 0})
    for row in com_nota:
        atraso = row["atraso_dias"] or 0
        faixa = next(nome for nome, teste in FAIXA_ATRASO if teste(atraso))
        acc = nota_por_faixa[faixa]
        acc["avaliacoes"] += 1
        acc["nota_soma"] += row["nota_avaliacao"]
    atraso_nota = {
        faixa: {
            "avaliacoes": acc["avaliacoes"],
            "nota_media": round(acc["nota_soma"] / acc["avaliacoes"], 2),
        }
        for faixa, acc in nota_por_faixa.items()
    }

    # 3) problemas por categoria e canal
    base = defaultdict(lambda: {"itens": 0, "problemas": 0})
    for row in rows:
        key = (row["categoria"], row["canal"])
        base[key]["itens"] += 1
        if row["status_pedido"] in ("cancelado", "devolvido"):
            base[key]["problemas"] += 1
    problemas_categoria = sorted(
        (
            {
                "categoria": categoria,
                "canal": canal,
                "itens": acc["itens"],
                "pct_problemas": round(100.0 * acc["problemas"] / acc["itens"], 1),
            }
            for (categoria, canal), acc in base.items()
        ),
        key=lambda item: (-item["pct_problemas"], -item["itens"]),
    )

    # 4) KPIs gerais
    receita = sum(r["valor_total"] or 0.0 for r in entregues)
    pedidos = len({r["pedido_id"] for r in entregues})
    atrasados = sum(
        1 for r in entregues if (r["atraso_dias"] or 0) > 0
    )
    nota_media = (
        round(sum(r["nota_avaliacao"] for r in com_nota) / len(com_nota), 2)
        if com_nota
        else None
    )
    kpis = {
        "itens_total": len(rows),
        "itens_entregues": len(entregues),
        "pedidos_entregues": pedidos,
        "receita_total": round(receita, 2),
        "ticket_medio": round(receita / pedidos, 2) if pedidos else None,
        "pct_itens_atrasados": round(100.0 * atrasados / len(entregues), 1)
        if entregues
        else None,
        "nota_media": nota_media,
        "pct_cancelado_devolvido": round(100.0 * len(problemas) / len(rows), 1)
        if rows
        else None,
    }

    return {
        "kpis": kpis,
        "logistica": logistica_final,
        "atraso_nota": atraso_nota,
        "problemas_categoria": problemas_categoria[:10],
        "itens_problema": len(problemas),
    }


def summarize_results(analysis_output):
    """Resume a saida de build_model_or_analysis em texto legivel."""
    if not analysis_output:
        return "Analise vazia: verifique a base de dados de entrada."

    kpis = analysis_output["kpis"]
    linhas = [
        "KPIs (itens entregues): "
        f"receita R$ {kpis['receita_total']:,.2f}, "
        f"pedidos {kpis['pedidos_entregues']}, "
        f"ticket medio R$ {kpis['ticket_medio']:,.2f}, "
        f"{kpis['pct_itens_atrasados']}% dos itens atrasados, "
        f"nota media {kpis['nota_media']}, "
        f"{kpis['pct_cancelado_devolvido']}% cancelado/devolvido.",
        "",
        "Atraso x nota (faixa -> nota media / avaliacoes):",
    ]
    for faixa, acc in sorted(analysis_output["atraso_nota"].items()):
        linhas.append(
            f"  {faixa}: nota {acc['nota_media']} "
            f"({acc['avaliacoes']} avaliacoes)"
        )

    linhas.append("")
    linhas.append("Piores combinacoes categoria/canal (% problemas):")
    for item in analysis_output["problemas_categoria"][:5]:
        linhas.append(
            f"  {item['categoria']} via {item['canal']}: "
            f"{item['pct_problemas']}% de {item['itens']} itens"
        )

    logistica = analysis_output["logistica"]
    pior_logistica = sorted(
        logistica.items(),
        key=lambda item: -item[1]["atraso_medio_dias"],
    )[:5]
    linhas.append("")
    linhas.append("Logistica com maior atraso medio (regiao / transportadora):")
    for chave, acc in pior_logistica:
        linhas.append(
            f"  {chave}: {acc['atraso_medio_dias']} dias em media "
            f"({acc['pct_atrasados']}% dos itens atrasados, "
            f"{acc['itens_entregues']} itens)"
        )

    return "\n".join(linhas)


if __name__ == "__main__":
    print(summarize_results(build_model_or_analysis()))
