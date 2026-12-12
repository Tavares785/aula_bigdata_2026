"""
Aula 10 - Visualizacao e Analise de Dados em Larga Escala
Lab: Preparacao de dados para dashboards (agregacoes que alimentariam,
por exemplo, um painel no Apache Superset ou um notebook Zeppelin).

Como testar localmente antes de enviar a PR:
    pip install -r requirements.txt
    pytest -v
"""
from collections import defaultdict


def aggregate_daily_totals(records):
    """Soma "value" por "date", ignorando a categoria, em ordem crescente."""
    totals = defaultdict(float)
    for record in records:
        totals[record["date"]] += record["value"]
    return dict(sorted(totals.items()))


def top_categories(records, n):
    """Top `n` categorias por valor total (empate: ordem alfabetica)."""
    totals = defaultdict(float)
    for record in records:
        totals[record["category"]] += record["value"]
    ranking = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return ranking[: int(n)]


def compute_moving_average(values, window):
    """Media movel de tamanho `window` (janelas parciais no comeco), 4 casas."""
    window = max(int(window), 1)
    result = []
    for index, _ in enumerate(values):
        chunk = values[max(0, index - window + 1) : index + 1]
        result.append(round(sum(chunk) / len(chunk), 4))
    return result
