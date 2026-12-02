# -*- coding: utf-8 -*-
"""
Runner da Aula 13: reconstrui a silver da MercadoFacil localmente
(mesmas regras do ETL da Aula 12) e executa build_model_or_analysis +
summarize_results, gravando os resultados em `../resultados/`.

Uso (na raiz do lab):
    python src/executar_analise.py [caminho_do_csv_raw]

O CSV padrao e o mesmo da Aula 12:
    ../aula-12-ingestao-preprocessamento/data/pedidos_mercadofacil.csv
"""
import csv as csvmod
import hashlib
import json
import os
import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analise import build_model_or_analysis, summarize_results  # noqa: E402

DEFAULT_CSV = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "..",
    "aula-12-ingestao-preprocessamento", "data", "pedidos_mercadofacil.csv",
)
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resultados")


# ---------------------------------------------------------------------------
# reconstrucao da silver (mesmas regras do ETL da Aula 12)
# ---------------------------------------------------------------------------
def _to_money(col):
    cleaned = F.regexp_replace(col, r"[R$\s\"]", "")
    cleaned = F.regexp_replace(cleaned, ",", ".")
    return F.when(cleaned == "-", None).otherwise(cleaned.cast("double"))


def _to_date_flex(col):
    """Aceita 'DD/MM/AAAA', 'AAAA-MM-DD' e 'AAAA-MM-DD HH:mm:ss'.
    O ISO e truncado em 10 chars para o parser do Spark 3.x (CORRECTED)
    nao reclamar de texto restante."""
    iso = F.substring(col, 1, 10)
    br = F.coalesce(F.instr(col, "/"), F.lit(0)) > 0
    return F.coalesce(
        F.to_date(F.when(br, col), "dd/MM/yyyy"),
        F.to_date(iso, "yyyy-MM-dd"),
    )


def rebuild_silver(spark, csv_path):
    raw = (
        spark.read.option("header", True)
        .option("quote", '"')
        .option("escape", '"')
        .csv(csv_path)
    )
    c = raw
    c = c.withColumn("data_pedido_dt", _to_date_flex(F.col("data_pedido")))
    c = c.withColumn("data_cadastro_dt", _to_date_flex(F.col("cliente_data_cadastro")))
    c = c.withColumn("data_entrega_dt", _to_date_flex(F.col("data_entrega")))
    c = c.withColumn("custo_unitario_v", _to_money(F.col("custo_unitario")))
    c = c.withColumn("preco_unitario_v", _to_money(F.col("preco_unitario")))
    c = c.withColumn("valor_total_v", _to_money(F.col("valor_total")))
    for src, dst in [
        ("quantidade", "quantidade_v"),
        ("desconto_pct", "desconto_pct_v"),
        ("parcelas", "parcelas_v"),
        ("prazo_estimado_dias", "prazo_estimado_v"),
        ("prazo_real_dias", "prazo_real_v"),
        ("atraso_dias", "atraso_dias_v"),
        ("nota_avaliacao", "nota_avaliacao_v"),
    ]:
        c = c.withColumn(
            dst,
            F.when(F.col(src).isin("-", "N/A", ""), None)
            .otherwise(F.col(src).cast("int")),
        )
    s = F.lower(F.trim(F.col("status_pedido")))
    c = c.withColumn(
        "status_v",
        F.when(s.isin("entregue", "delivered"), "entregue")
        .when(s.isin("cancelado", "canceled", "cancelled"), "cancelado")
        .when(s.isin("devolvido", "returned"), "devolvido")
        .when(s.isin("enviado", "shipped"), "enviado")
        .when(s.isin("processando", "processing"), "processando")
        .otherwise(s),
    )
    f = F.lower(F.trim(F.col("forma_pagamento")))
    c = c.withColumn(
        "forma_pagamento_v",
        F.when(f.contains("credito"), "cartao_credito")
        .when(f.contains("debito"), "cartao_debito")
        .when(f.contains("pix"), "pix")
        .when(f.contains("boleto"), "boleto")
        .otherwise(f),
    )
    c = c.withColumn("categoria_v", F.initcap(F.trim(F.col("categoria"))))
    c = c.withColumn("estado_v", F.upper(F.trim(F.col("estado"))))
    c = c.withColumn("cidade_v", F.trim(F.col("cidade")))
    c = c.withColumn("canal_v", F.lower(F.trim(F.col("canal"))))
    c = c.withColumn("transportadora_v", F.initcap(F.trim(F.col("transportadora"))))
    c = c.withColumn("centro_distribuicao_v", F.upper(F.trim(F.col("centro_distribuicao"))))
    c = c.withColumn("comentario_v", F.nullif(F.trim(F.col("comentario")), F.lit("N/A")))
    c = c.withColumn("cliente_cpf_hash", F.sha2(F.trim(F.col("cliente_cpf")), 256))
    c = c.withColumn("cliente_email_hash", F.sha2(F.lower(F.trim(F.col("cliente_email"))), 256))
    c = c.withColumn("cliente_nome_hash", F.sha2(F.trim(F.col("cliente_nome")), 256))

    # quarentena: mesmos 4 motivos do ETL da Aula 12
    bad = (
        c.filter(F.col("pedido_id").isNull() | F.col("item_id").isNull())
        .withColumn("motivo", F.lit("chave_pedido_item_invalida"))
        .unionByName(
            c.filter(F.col("data_pedido_dt").isNull())
            .withColumn("motivo", F.lit("data_pedido_invalida_ou_ausente"))
        )
        .unionByName(
            c.filter(F.col("quantidade_v").isNull() | (F.col("quantidade_v") <= 0))
            .withColumn("motivo", F.lit("quantidade_invalida"))
        )
        .unionByName(
            c.filter(F.col("valor_total_v").isNull() & (F.col("status_v") == "entregue"))
            .withColumn("motivo", F.lit("valor_total_invalido_em_entregue"))
        )
    )
    bad_keys = bad.select("pedido_id", "item_id", "motivo")
    silver = c.join(bad_keys, on=["pedido_id", "item_id"], how="left_anti").dropDuplicates(
        ["pedido_id", "item_id"]
    )
    silver = silver.select(
        "pedido_id",
        "item_id",
        F.col("data_pedido_dt").alias("data_pedido"),
        "cliente_id",
        F.trim(F.col("cliente_segmento")).alias("cliente_segmento"),
        "estado_v",
        "cidade_v",
        "canal_v",
        "categoria_v",
        "sku",
        F.trim(F.col("produto")).alias("produto"),
        F.trim(F.col("marca")).alias("marca"),
        F.trim(F.col("fornecedor")).alias("fornecedor"),
        "custo_unitario_v",
        "preco_unitario_v",
        "quantidade_v",
        "desconto_pct_v",
        "valor_total_v",
        "forma_pagamento_v",
        "parcelas_v",
        "status_v",
        "transportadora_v",
        "centro_distribuicao_v",
        "prazo_estimado_v",
        "prazo_real_v",
        "data_entrega_dt",
        "atraso_dias_v",
        "nota_avaliacao_v",
        "comentario_v",
    )
    quarantine = bad_keys.dropDuplicates(["pedido_id", "item_id"])
    return silver, quarantine


def main():
    csv_path = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(DEFAULT_CSV)
    with open(csv_path, "rb") as fh:
        csv_sha256 = hashlib.sha256(fh.read()).hexdigest()

    spark = (
        SparkSession.builder.appName("mercadofacil-analise-aula13")
        .config("spark.sql.session.timeZone", "America/Sao_Paulo")
        .config("spark.sql.warehouse.dir", os.path.join(os.path.dirname(OUT_DIR), ".spark-warehouse"))
        .master("local[*]")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    silver, quarantine = rebuild_silver(spark, csv_path)
    n_silver = silver.count()
    n_quar = quarantine.count()
    print(f"silver reconstruida: {n_silver} linhas | quarentena: {n_quar} linhas")

    analysis = build_model_or_analysis(silver)
    resumo = summarize_results(analysis)
    resumo["_meta"] = {
        "csv": os.path.basename(csv_path),
        "csv_sha256": csv_sha256,
        "linhas_raw": None,
        "silver_linhas": n_silver,
        "quarentena_linhas": n_quar,
        "spark": spark.version,
        "observacao": (
            "silver reconstruida localmente (Spark 3.5, sem AWS) com as mesmas "
            "regras do ETL da Aula 12; execucao no Learner Lab pendente do acesso"
        ),
    }
    raw_n = (
        spark.read.option("header", True).option("quote", '"').option("escape", '"').csv(csv_path).count()
    )
    resumo["_meta"]["linhas_raw"] = raw_n

    # gravacao via stdlib: os agregados sao pequenos; evita depender de
    # winutils.exe (Hadoop native I/O no Windows) para escrever CSV.
    # fonte unica de verdade: o resumo materializado por summarize_results
    CSV_KEYS = {
        "atraso_por_estado": "estado",
        "atraso_por_transportadora": "transportadora",
        "atraso_por_centro_distribuicao": "centro_distribuicao",
        "atraso_vs_nota": "atraso_nota",
        "sazonalidade": "sazonalidade",
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    for key, name in CSV_KEYS.items():
        records = resumo[key]
        with open(os.path.join(OUT_DIR, f"{name}.csv"), "w", newline="", encoding="utf-8") as fh:
            writer = csvmod.DictWriter(fh, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
    with open(os.path.join(OUT_DIR, "resumo.json"), "w", encoding="utf-8") as fh:
        json.dump(resumo, fh, ensure_ascii=False, indent=2, default=str)

    print(json.dumps(resumo["geral"], ensure_ascii=False, indent=2, default=str))
    print(json.dumps(resumo["modelo"], ensure_ascii=False, indent=2, default=str))
    print(f"resultados gravados em: {os.path.abspath(OUT_DIR)}")
    spark.stop()


if __name__ == "__main__":
    main()
