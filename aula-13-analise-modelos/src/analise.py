"""Resume as tabelas gold da Aula 12 com PySpark."""

import argparse
import json

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def indicadores_logistica(dados, dimensoes):
    agrupados = dados.groupBy(*dimensoes).agg(
        F.sum("itens_entregues").alias("itens_entregues"),
        F.sum("itens_com_prazo").alias("itens_com_prazo"),
        F.sum("itens_atrasados").alias("itens_atrasados"),
    )
    return agrupados.withColumn("percentual_atraso", F.when(
        F.col("itens_com_prazo") > 0,
        F.round(100 * F.col("itens_atrasados") / F.col("itens_com_prazo"), 2),
    ))


def build_model_or_analysis(preprocessed_data):
    """Recebe um dicionário com os DataFrames gold das duas tabelas."""
    logistica = preprocessed_data["logistica_mensal"]
    experiencia = preprocessed_data["experiencia_pontualidade"]
    por_regiao = indicadores_logistica(logistica, ["regiao"]).orderBy(
        F.desc_nulls_last("percentual_atraso"), "regiao"
    )
    por_mes = indicadores_logistica(logistica, ["mes"]).withColumn(
        "mes", F.date_format("mes", "yyyy-MM-dd")
    ).orderBy("mes")
    ordem_faixas = F.create_map(
        F.lit("No prazo"), F.lit(0),
        F.lit("1–3 dias"), F.lit(1),
        F.lit("4–7 dias"), F.lit(2),
        F.lit("8+ dias"), F.lit(3),
    )
    por_faixa = experiencia.select(
        "faixa_atraso", "itens_com_prazo", "itens_avaliados",
        F.when(F.col("itens_avaliados") > 0,
               F.round(F.col("soma_notas") / F.col("itens_avaliados"), 2)).alias("nota_media"),
        F.when(F.col("itens_com_prazo") > 0,
               F.round(100 * F.col("itens_devolvidos") / F.col("itens_com_prazo"), 2)).alias("percentual_devolucao"),
    ).orderBy(F.element_at(ordem_faixas, F.col("faixa_atraso")))
    return {"por_regiao": por_regiao, "por_mes": por_mes, "por_faixa": por_faixa}


def summarize_results(analysis_output):
    """Coleta apenas os resultados agregados e formata as datas como ISO."""
    return {
        nome: [linha.asDict() for linha in tabela.collect()]
        for nome, tabela in analysis_output.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True, help="Diretório local ou caminho S3 da gold")
    args = parser.parse_args()
    spark = SparkSession.builder.appName("mercadofacil-aula13").getOrCreate()
    try:
        dados = {
            nome: spark.read.parquet(f"{args.gold.rstrip('/')}/{nome}")
            for nome in ("logistica_mensal", "experiencia_pontualidade")
        }
        print(json.dumps(summarize_results(build_model_or_analysis(dados)), ensure_ascii=False, indent=2))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
