"""Transforma o CSV de pedidos em silver, quarentena e duas tabelas gold."""

import argparse
import sys

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F


COLUNAS = (
    "pedido_id", "item_id", "data_pedido", "estado", "canal", "categoria",
    "preco_unitario", "quantidade", "desconto_pct", "valor_total", "forma_pagamento",
    "parcelas", "status_pedido", "transportadora", "centro_distribuicao",
    "prazo_estimado_dias", "prazo_real_dias", "data_entrega", "nota_avaliacao",
)
UF = {
    "amazonas": "AM", "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "minas gerais": "MG", "para": "PA", "pernambuco": "PE", "parana": "PR",
    "rio de janeiro": "RJ", "rio grande do sul": "RS", "sao paulo": "SP",
}
REGIOES = {
    "AM": "Norte", "PA": "Norte", "BA": "Nordeste", "CE": "Nordeste",
    "PE": "Nordeste", "DF": "Centro-Oeste", "MG": "Sudeste", "RJ": "Sudeste",
    "SP": "Sudeste", "PR": "Sul", "RS": "Sul",
}
STATUS = {
    "delivered": "entregue", "entregue": "entregue", "canceled": "cancelado",
    "cancelado": "cancelado", "returned": "devolvido", "devolvido": "devolvido",
}
CATEGORIAS = {
    "beleza e saud": "Beleza e Saúde", "beleza e saude": "Beleza e Saúde",
    "brinquedo": "Brinquedos", "brinquedos": "Brinquedos",
    "casa e cozinh": "Casa e Cozinha", "casa e cozinha": "Casa e Cozinha",
    "eletronico": "Eletrônicos", "eletronicos": "Eletrônicos",
    "esport": "Esporte", "esporte": "Esporte", "livro": "Livros", "livros": "Livros",
    "mod": "Moda", "moda": "Moda", "pe": "Pet", "pet": "Pet",
}
PAGAMENTOS = {
    "pix": "pix", "boleto": "boleto", "boleto bancario": "boleto",
    "cartao_credito": "cartao_credito", "cartao credito": "cartao_credito",
    "cartao de credito": "cartao_credito", "credito": "cartao_credito",
    "cartao_debito": "cartao_debito", "cartao de debito": "cartao_debito",
    "debito": "cartao_debito",
}


def texto(nome):
    valor = F.trim(F.col(nome))
    return F.when(~F.lower(valor).isin("", "-", "null", "n/a"), valor)


def chave(nome):
    return F.translate(F.lower(texto(nome)), "áàâãéêíóôõúç", "aaaaeeiooouc")


def mapear(valor, opcoes):
    pares = [F.lit(parte) for par in opcoes.items() for parte in par]
    return F.element_at(F.create_map(*pares), valor)


def data(nome):
    valor = texto(nome)
    return F.coalesce(
        F.to_date(F.regexp_extract(valor, r"^(\d{4}-\d{2}-\d{2})(?: \d{2}:\d{2}:\d{2})?$", 1), "yyyy-MM-dd"),
        F.to_date(valor, "dd/MM/yyyy"),
    )


def dinheiro(nome):
    valor = F.regexp_replace(texto(nome), r"R\$|\s", "")
    decimal_br = F.regexp_replace(F.regexp_replace(valor, r"\.", ""), ",", ".")
    return F.when(valor.contains(","), decimal_br).otherwise(valor).cast("decimal(16,2)")


def normalizar(raw):
    uf = F.coalesce(mapear(chave("estado"), UF), F.upper(texto("estado")))
    base = raw.select(
        F.upper(texto("pedido_id")).alias("pedido_id"),
        F.upper(texto("item_id")).alias("item_id"),
        data("data_pedido").alias("data_pedido"),
        uf.alias("estado"),
        mapear(uf, REGIOES).alias("regiao"),
        chave("canal").alias("canal"),
        mapear(chave("categoria"), CATEGORIAS).alias("categoria"),
        dinheiro("preco_unitario").alias("preco_unitario"),
        texto("quantidade").cast("int").alias("quantidade"),
        F.regexp_replace(texto("desconto_pct"), "%$", "").cast("decimal(5,2)").alias("desconto_pct"),
        dinheiro("valor_total").alias("valor_total"),
        mapear(chave("forma_pagamento"), PAGAMENTOS).alias("forma_pagamento"),
        texto("parcelas").cast("int").alias("parcelas"),
        mapear(chave("status_pedido"), STATUS).alias("status_pedido"),
        chave("transportadora").alias("transportadora"),
        F.upper(texto("centro_distribuicao")).alias("centro_distribuicao"),
        texto("prazo_estimado_dias").cast("int").alias("prazo_estimado_dias"),
        texto("prazo_real_dias").cast("int").alias("prazo_real_dias"),
        data("data_entrega").alias("data_entrega"),
        texto("nota_avaliacao").cast("int").alias("nota_avaliacao"),
    )
    entregue_ou_devolvido = F.col("status_pedido").isin("entregue", "devolvido")
    prazo_calendario = F.datediff("data_entrega", "data_pedido")
    base = base.withColumns({
        "desconto_pct": F.when(F.col("desconto_pct").between(0, 100), F.col("desconto_pct")),
        "parcelas": F.when(F.col("parcelas") > 0, F.col("parcelas")),
        "nota_avaliacao": F.when(entregue_ou_devolvido & F.col("nota_avaliacao").between(1, 5), F.col("nota_avaliacao")),
        "data_entrega": F.when(entregue_ou_devolvido & (prazo_calendario >= 0), F.col("data_entrega")),
        "prazo_real_dias": F.when(entregue_ou_devolvido, F.coalesce(
            F.when(F.col("prazo_real_dias") >= 0, F.col("prazo_real_dias")),
            F.when(prazo_calendario >= 0, prazo_calendario),
        )),
    })
    prazo_real = F.col("prazo_real_dias")
    prazo_estimado = F.col("prazo_estimado_dias")
    calcular_total = F.col("preco_unitario") * F.col("quantidade") * (1 - F.col("desconto_pct") / 100)
    base = base.withColumns({
        "valor_total": F.coalesce(
            F.when(F.col("valor_total") >= 0, F.col("valor_total")),
            F.bround(calcular_total, 2).cast("decimal(16,2)"),
        ),
        "atraso_dias": F.when(prazo_real.isNotNull() & (prazo_estimado > 0),
                              F.greatest(F.lit(0), prazo_real - prazo_estimado)),
    })
    versoes = F.count("*").over(Window.partitionBy("item_id"))
    id_valido = F.col("pedido_id").rlike(r"^PED\d+$") & (
        F.regexp_extract("item_id", r"^(PED\d+)-\d+$", 1) == F.col("pedido_id")
    )
    return base.withColumn("motivo", F.concat_ws(
        "|",
        F.when(~F.coalesce(id_valido, F.lit(False)), "chave_invalida"),
        F.when(F.col("item_id").isNotNull() & (versoes > 1), "item_com_versoes_divergentes"),
        F.when(F.col("data_pedido").isNull(), "data_pedido_invalida"),
        F.when(F.col("regiao").isNull(), "uf_invalida"),
        F.when(F.col("status_pedido").isNull(), "status_invalido"),
        F.when(~F.coalesce(F.col("canal").isin("app", "site", "marketplace_parceiro"), F.lit(False)), "canal_invalido"),
        F.when(F.col("categoria").isNull(), "categoria_invalida"),
        F.when(F.col("quantidade").isNull() | (F.col("quantidade") <= 0), "quantidade_invalida"),
        F.when(F.col("preco_unitario").isNull() | (F.col("preco_unitario") <= 0), "preco_invalido"),
        F.when(F.col("valor_total").isNull() | (F.col("valor_total") < 0), "total_invalido"),
    ))


def escrever_gold(silver, destino):
    entregues = silver.filter(F.col("status_pedido") == "entregue")
    logistica = entregues.withColumn("mes", F.trunc("data_pedido", "month")).groupBy(
        "mes", "regiao", "estado", "transportadora"
    ).agg(
        F.count("*").alias("itens_entregues"),
        F.count("atraso_dias").alias("itens_com_prazo"),
        F.sum(F.when(F.col("atraso_dias") > 0, 1).otherwise(0)).alias("itens_atrasados"),
        F.sum("valor_total").alias("receita_entregue"),
    )
    logistica.write.mode("overwrite").parquet(f"{destino}/gold/logistica_mensal")

    atraso = F.col("atraso_dias")
    faixa = (
        F.when(atraso == 0, "No prazo").when(atraso.between(1, 3), "1–3 dias")
        .when(atraso.between(4, 7), "4–7 dias").when(atraso >= 8, "8+ dias")
    )
    experiencia = silver.filter(atraso.isNotNull()).withColumn("faixa_atraso", faixa).groupBy(
        "faixa_atraso"
    ).agg(
        F.count("*").alias("itens_com_prazo"),
        F.sum(F.when(F.col("status_pedido") == "devolvido", 1).otherwise(0)).alias("itens_devolvidos"),
        F.count(F.when(F.col("status_pedido") == "entregue", F.col("nota_avaliacao"))).alias("itens_avaliados"),
        F.sum(F.when(F.col("status_pedido") == "entregue", F.col("nota_avaliacao")).otherwise(0)).alias("soma_notas"),
    )
    experiencia.write.mode("overwrite").parquet(f"{destino}/gold/experiencia_pontualidade")


def executar(spark, origem, destino):
    spark.conf.set("spark.sql.ansi.enabled", "false")
    spark.conf.set("spark.sql.legacy.timeParserPolicy", "CORRECTED")
    raw = spark.read.option("header", True).option("escape", '"').option("multiLine", True).csv(origem)
    selecionados = raw.select(*COLUNAS)
    grupos = Window.partitionBy(*COLUNAS)
    linhas = selecionados.withColumns({
        "ocorrencias": F.count("*").over(grupos),
        "ordem": F.row_number().over(grupos.orderBy(F.lit(1))),
    }).filter(F.col("ordem") == 1).persist()
    base = normalizar(linhas).persist()
    destino = destino.rstrip("/")
    try:
        duplicatas = linhas.filter(F.col("ocorrencias") > 1).select(
            "pedido_id", "item_id", F.lit("duplicata_exata").alias("motivo"),
            (F.col("ocorrencias") - 1).alias("ocorrencias"),
        )
        descartados = base.filter(F.col("motivo") != "").select(
            "pedido_id", "item_id", "motivo", F.lit(1).alias("ocorrencias"),
        )
        quarentena = descartados.unionByName(duplicatas)
        quarentena.write.mode("overwrite").parquet(f"{destino}/quarentena/pedidos")
        silver = base.filter(F.col("motivo") == "").drop("motivo")
        silver.write.mode("overwrite").parquet(f"{destino}/silver/pedidos")
        escrever_gold(silver, destino)
        print(f"itens_silver={silver.count()} ocorrencias_quarentena={quarentena.agg(F.sum('ocorrencias')).first()[0] or 0}")
    finally:
        base.unpersist()
        linhas.unpersist()


def main():
    if "--JOB_NAME" in sys.argv:
        from awsglue.context import GlueContext
        from awsglue.job import Job
        from awsglue.utils import getResolvedOptions
        from pyspark.context import SparkContext

        args = getResolvedOptions(sys.argv, ["JOB_NAME", "INPUT", "OUTPUT"])
        contexto = GlueContext(SparkContext.getOrCreate())
        job = Job(contexto)
        job.init(args["JOB_NAME"], args)
        executar(contexto.spark_session, args["INPUT"], args["OUTPUT"])
        job.commit()
        return

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    spark = SparkSession.builder.appName("mercadofacil-aula12").getOrCreate()
    try:
        executar(spark, args.input, args.output)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
