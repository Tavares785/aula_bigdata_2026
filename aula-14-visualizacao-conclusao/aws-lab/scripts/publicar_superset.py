"""Publica as views no Athena e monta o painel Superset na EC2 do laboratório."""

import json
import os
from contextlib import closing
from pathlib import Path

DATABASE_NAME = "Athena - MercadoFacil"
DASHBOARD_SLUG = "mercadofacil-aula14"
DATASET_NAME = "vw_painel_itens"

STATUS_ENTREGUE = "status_pedido = 'entregue'"
STATUS_DEVOLVIDO = "status_pedido = 'devolvido'"
PEDIDOS = "COUNT(DISTINCT pedido_id)"
TAXA_ATRASO = "100.0 * AVG(CASE WHEN atraso_dias > 0 THEN 1 ELSE 0 END)"


def metrica(nome, expressao):
    return {
        "expressionType": "SQL",
        "sqlExpression": expressao,
        "label": nome,
        "optionName": nome,
    }


def filtro(coluna, operador, valor=None):
    return {
        "expressionType": "SIMPLE",
        "clause": "WHERE",
        "subject": coluna,
        "operator": operador,
        "comparator": valor,
        "filterOptionName": f"filtro_{coluna}",
    }


def criar_graficos():
    entregues = filtro("status_pedido", "==", "entregue")
    com_atraso = filtro("atraso_dias", "IS NOT NULL")
    taxa_atraso = metrica("% atrasados", TAXA_ATRASO)
    pedidos = metrica("Pedidos entregues", PEDIDOS)

    def barras(nome, eixo, metricas, filtros, **extras):
        return nome, "echarts_timeseries_bar", {
            "x_axis": eixo,
            "metrics": metricas,
            "adhoc_filters": filtros,
            "x_axis_sort": "name",
            "x_axis_sort_asc": True,
            "show_legend": len(metricas) > 1 or bool(extras.get("groupby")),
            **extras,
        }

    return [
        ("Receita entregue (R$)", "big_number_total", {
            "metric": metrica("Receita entregue", f"SUM(CASE WHEN {STATUS_ENTREGUE} THEN valor_total END)"),
            "y_axis_format": ",.2f",
        }),
        ("Ticket médio (R$)", "big_number_total", {
            "metric": metrica("Ticket médio", f"SUM(valor_total) / NULLIF({PEDIDOS}, 0)"),
            "adhoc_filters": [entregues],
            "y_axis_format": ",.2f",
        }),
        ("Itens entregues com atraso (%)", "big_number_total", {
            "metric": taxa_atraso,
            "adhoc_filters": [entregues],
            "y_axis_format": ".2f",
        }),
        ("Nota média dos itens entregues", "big_number_total", {
            "metric": metrica("Nota média", "AVG(nota_avaliacao)"),
            "adhoc_filters": [entregues],
            "y_axis_format": ".2f",
        }),
        ("Pedidos entregues por dia de compra", "echarts_timeseries_line", {
            "x_axis": "data_pedido",
            "granularity_sqla": "data_pedido",
            "time_grain_sqla": "P1D",
            "metrics": [pedidos],
            "adhoc_filters": [entregues],
            "x_axis_title": "Data da compra",
            "y_axis_title": "Pedidos distintos",
            "zoomable": True,
        }),
        barras(
            "Nota média por faixa de atraso", "faixa_atraso",
            [metrica("Nota média", "AVG(nota_avaliacao)")],
            [entregues, com_atraso, filtro("nota_avaliacao", "IS NOT NULL")],
            y_axis_title="Nota média (1 a 5)",
        ),
        barras(
            "Taxa de atraso por UF e transportadora", "estado", [taxa_atraso],
            [entregues], groupby=["transportadora"], y_axis_title="% de itens entregues",
        ),
        barras(
            "Cancelamentos e devoluções por categoria", "categoria",
            [
                metrica("Cancelado", "100.0 * AVG(CASE WHEN status_pedido = 'cancelado' THEN 1 ELSE 0 END)"),
                metrica("Devolvido", f"100.0 * AVG(CASE WHEN {STATUS_DEVOLVIDO} THEN 1 ELSE 0 END)"),
            ],
            [], stack=True, y_axis_title="% de itens",
        ),
        barras(
            "Atraso médio por faixa de chuva", "faixa_chuva",
            [metrica("Atraso médio", "AVG(atraso_dias)")],
            [entregues, filtro("faixa_chuva", "IS NOT NULL")], y_axis_title="Dias",
        ),
        barras(
            "Pedidos por dia com movimento", "tipo_dia",
            [metrica("Pedidos por dia", f"CAST({PEDIDOS} AS DOUBLE) / COUNT(DISTINCT data_pedido)")],
            [entregues], y_axis_title="Pedidos por dia",
        ),
        barras(
            "Devoluções por pontualidade", "pontualidade",
            [metrica("Devolvidos", f"100.0 * AVG(CASE WHEN {STATUS_DEVOLVIDO} THEN 1 ELSE 0 END)")],
            [com_atraso, filtro("status_pedido", "IN", ["entregue", "devolvido"])],
            y_axis_title="% de itens",
        ),
    ]


def publicar_views(schema):
    import sqlparse
    from pyathena import connect

    sql = Path(__file__).with_name("views.sql").read_text(encoding="utf-8")
    connection = connect(
        schema_name=schema,
        region_name=os.environ["AWS_DEFAULT_REGION"],
        work_group=os.environ["AULA14_WORKGROUP"],
        s3_staging_dir=os.environ["AULA14_RESULTS"],
    )
    with closing(connection), closing(connection.cursor()) as cursor:
        for statement in sqlparse.split(sql):
            cursor.execute(statement)
        cursor.execute(f"SELECT COUNT(*), COUNT(faixa_chuva) FROM {DATASET_NAME}")
        contagem = cursor.fetchone()
        if tuple(contagem) != (10000, 10000):
            raise RuntimeError(f"Carga inesperada no Athena: {contagem}")
        cursor.execute("SELECT receita_total, pedidos, pct_itens_atrasados FROM vw_kpis")
        print(f"Athena validado: {contagem[0]} itens. KPIs: {cursor.fetchone()}", flush=True)


def montar_layout(charts):
    layout = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
    }
    rows = [charts[:4], charts[4:5], charts[5:7], charts[7:9], charts[9:11]]
    for index, row in enumerate(rows):
        row_id = f"ROW-mercadofacil-{index}"
        parents = ["ROOT_ID", "GRID_ID"]
        layout["GRID_ID"]["children"].append(row_id)
        layout[row_id] = {
            "type": "ROW", "id": row_id, "children": [], "parents": parents,
            "meta": {"background": "BACKGROUND_TRANSPARENT"},
        }
        for chart in row:
            key = f"CHART-mercadofacil-{chart.id}"
            layout[row_id]["children"].append(key)
            layout[key] = {
                "id": key,
                "type": "CHART",
                "children": [],
                "parents": [*parents, row_id],
                "meta": {
                    "chartId": chart.id, "sliceName": chart.slice_name,
                    "width": 12 // len(row), "height": 16 if index == 0 else 44,
                },
            }
    return layout


def filtros_nativos(dataset_id):
    return [
        {
            "id": f"NATIVE_FILTER-{coluna}",
            "name": nome,
            "filterType": "filter_select",
            "targets": [{"datasetId": dataset_id, "column": {"name": coluna}}],
            "controlValues": {"multiSelect": True, "enableEmptyFilter": False},
            "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "type": "NATIVE_FILTER",
            "cascadeParentIds": [],
        }
        for coluna, nome in (("regiao", "Região"), ("canal", "Canal"))
    ]


def publicar_dashboard(schema):
    from superset import db, security_manager
    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset.connectors.sqla.models import SqlaTable
        from superset.models.core import Database
        from superset.models.dashboard import Dashboard
        from superset.models.slice import Slice

        session = db.session
        database = session.query(Database).filter_by(database_name=DATABASE_NAME).one()
        admin = security_manager.find_user(username="admin")
        dataset = session.query(SqlaTable).filter_by(
            database_id=database.id, schema=schema, table_name=DATASET_NAME,
        ).one_or_none()
        if dataset is None:
            dataset = SqlaTable(database=database, schema=schema, table_name=DATASET_NAME)
            dataset.owners = [admin]
            session.add(dataset)
        dataset.fetch_metadata(commit=False)
        session.flush()

        dashboard = session.query(Dashboard).filter_by(slug=DASHBOARD_SLUG).one_or_none()
        if dashboard is None:
            dashboard = Dashboard(slug=DASHBOARD_SLUG)
            session.add(dashboard)
        dashboard.dashboard_title = "MercadoFácil | Entregas sob pressão (2025)"
        dashboard.owners = [admin]
        dashboard.published = True

        existentes = {chart.slice_name: chart for chart in dashboard.slices}
        charts = []
        for nome, tipo, opcoes in criar_graficos():
            chart = existentes.get(nome)
            if chart is None:
                chart = Slice(slice_name=nome)
                session.add(chart)
            chart.datasource_id = dataset.id
            chart.datasource_type = "table"
            chart.datasource_name = dataset.table_name
            chart.viz_type = tipo
            chart.owners = [admin]
            chart.params = json.dumps({
                "viz_type": tipo, "datasource": f"{dataset.id}__table",
                "time_range": "No filter", "row_limit": 1000,
                "groupby": [], "adhoc_filters": [], **opcoes,
            })
            charts.append(chart)

        session.flush()
        dashboard.slices = charts
        dashboard.position_json = json.dumps(montar_layout(charts))
        dashboard.json_metadata = json.dumps({
            "native_filter_configuration": filtros_nativos(dataset.id),
            "refresh_frequency": 0,
            "timed_refresh_immune_slices": [],
        })
        session.commit()
        print(f"Dashboard publicado: /superset/dashboard/{DASHBOARD_SLUG}/", flush=True)


if __name__ == "__main__":
    schema = os.environ["AULA14_DATABASE"]
    publicar_views(schema)
    publicar_dashboard(schema)
