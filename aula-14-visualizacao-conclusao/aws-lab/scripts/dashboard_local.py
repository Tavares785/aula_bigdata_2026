"""Gera o dashboard HTML offline e executa as consultas da aula em SQLite."""

import argparse
import csv
import json
import re
import sqlite3
import webbrowser
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SAIDA = LAB.parent / "evidencias" / "mercadofacil.html"
NUMERICAS = {
    "quantidade", "parcelas", "custo_unitario", "preco_unitario",
    "desconto_pct", "valor_total", "prazo_estimado_dias", "prazo_real_dias",
    "atraso_dias", "nota_avaliacao", "chuva_mm", "chuva_3d_mm",
}


class CountIf:
    def __init__(self):
        self.total = 0

    def step(self, condicao):
        self.total += bool(condicao)

    def finalize(self):
        return self.total


def carregar(db, tabela, arquivo):
    with arquivo.open(encoding="utf-8", newline="") as csv_file:
        leitor = csv.reader(csv_file)
        colunas = next(leitor)
        esquema = ", ".join(f'"{c}" {"REAL" if c in NUMERICAS else "TEXT"}' for c in colunas)
        campos = ", ".join("?" for _ in colunas)
        db.execute(f"CREATE TABLE {tabela} ({esquema})")
        db.executemany(
            f"INSERT INTO {tabela} VALUES ({campos})",
            ([valor or None for valor in linha] for linha in leitor),
        )


def consultar(db, sql, parametros=()):
    return [dict(r) for r in db.execute(sql, parametros)]


def abrir_base():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.create_aggregate("COUNT_IF", 1, CountIf)
    db.create_function("date_trunc", 2, lambda _, dia: dia[:7] + "-01")
    carregar(db, "pedidos_base", LAB / "data/pedidos_mercadofacil_tratado.csv")
    carregar(db, "chuva_diaria", LAB / "data/chuva_diaria.csv")
    carregar(db, "feriados", LAB / "data/feriados.csv")
    db.execute("CREATE UNIQUE INDEX chave_chuva ON chuva_diaria(cidade, dia)")
    db.execute("CREATE UNIQUE INDEX chave_item ON pedidos_base(item_id)")
    recorte = {"regiao": "", "canal": ""}
    db.create_function("recorte", 1, recorte.get)
    db.execute("""
        CREATE VIEW pedidos AS SELECT * FROM pedidos_base
        WHERE (recorte('regiao') = '' OR regiao = recorte('regiao'))
          AND (recorte('canal') = '' OR canal = recorte('canal'))
    """)
    for nome in ("02_views_prontas.sql", "03_views_atividade.sql"):
        sql = (LAB / "sql" / nome).read_text(encoding="utf-8")
        db.executescript(re.sub(r"CREATE OR REPLACE VIEW", "CREATE VIEW", sql, flags=re.I))
    return db, recorte


def agregar(db):
    consultas = {
        "kpis": "SELECT * FROM vw_kpis",
        "serie": "SELECT * FROM vw_serie_diaria ORDER BY dia",
        "nota": "SELECT * FROM vw_atraso_nota ORDER BY faixa_atraso",
        "logistica": """
            SELECT estado, regiao, transportadora, itens_entregues, pct_atrasados
            FROM vw_logistica_estado ORDER BY pct_atrasados DESC, estado, transportadora LIMIT 10
        """,
        "problemas": """
            SELECT * FROM vw_problemas_categoria
            ORDER BY pct_cancelado + pct_devolvido DESC, categoria, canal LIMIT 10
        """,
        "chuva": "SELECT * FROM vw_atraso_chuva ORDER BY faixa_chuva",
        "feriados": "SELECT * FROM vw_feriados ORDER BY tipo_dia",
        "devolucao": "SELECT * FROM vw_devolucao_atraso ORDER BY pontualidade",
    }
    dados = {chave: consultar(db, sql) for chave, sql in consultas.items()}
    dados["kpis"] = dados["kpis"][0]
    dados["itens"] = db.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0]
    return dados


def validar(db):
    caminho = LAB / "sql/01_validar.sql"
    sql = re.sub(r"--[^\n]*", "", caminho.read_text(encoding="utf-8"))
    resultados = [consultar(db, trecho) for trecho in sql.split(";") if trecho.strip()]
    if resultados[0] != [{"linhas": 10_000}] or resultados[-1] != [{"itens": 10_000, "sem_chuva": 0}]:
        raise ValueError("A carga e a cobertura do JOIN devem corresponder ao roteiro da aula.")
    return resultados


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abrir", action="store_true")
    args = parser.parse_args()
    db, recorte = abrir_base()
    try:
        validar(db)
        regioes = [r[0] for r in db.execute("SELECT DISTINCT regiao FROM pedidos ORDER BY regiao")]
        canais = [r[0] for r in db.execute("SELECT DISTINCT canal FROM pedidos ORDER BY canal")]
        dados = {"regioes": regioes, "canais": canais, "recortes": {}}
        for regiao in [""] + regioes:
            for canal in [""] + canais:
                recorte.update(regiao=regiao, canal=canal)
                dados["recortes"][f"{regiao}|{canal}"] = agregar(db)
    finally:
        db.close()
    template = Path(__file__).with_name("dashboard_template.html").read_text(encoding="utf-8")
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    conteudo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    SAIDA.write_text(template.replace("__DADOS__", conteudo), encoding="utf-8")
    print(f"Gerado: {SAIDA}")
    if args.abrir:
        webbrowser.open(SAIDA.as_uri())


if __name__ == "__main__":
    main()
