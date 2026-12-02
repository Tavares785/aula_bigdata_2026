"""
ETL medalhao (raw -> silver/quarentena -> gold) da MercadoFacil, em PySpark.

Roda no AWS Glue 4.0 (glueetl) e tambem localmente. Argumentos:
  --RAW_PATH, --SILVER_PATH, --QUARENTENA_PATH, --GOLD_PATH
As regras de limpeza estao documentadas em aws-lab/REGRAS_SILVER.md.
"""
import argparse

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

NULL_TOKENS = ["", "-", "N/A", "NULL"]

RAW_COLUMNS = [
    "pedido_id", "item_id", "data_pedido", "cliente_id", "cliente_nome",
    "cliente_email", "cliente_cpf", "cliente_segmento", "cliente_data_cadastro",
    "estado", "cidade", "canal", "categoria", "sku", "produto", "marca",
    "fornecedor", "custo_unitario", "preco_unitario", "quantidade",
    "desconto_pct", "valor_total", "forma_pagamento", "parcelas",
    "status_pedido", "transportadora", "centro_distribuicao",
    "prazo_estimado_dias", "prazo_real_dias", "data_entrega", "atraso_dias",
    "nota_avaliacao", "comentario",
]

UF_POR_NOME = {
    "acre": "AC", "alagoas": "AL", "amapa": "AP", "amazonas": "AM",
    "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "espirito santo": "ES", "goias": "GO", "maranhao": "MA",
    "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG",
    "para": "PA", "paraiba": "PB", "parana": "PR", "pernambuco": "PE",
    "piaui": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondonia": "RO", "roraima": "RR",
    "santa catarina": "SC", "sao paulo": "SP", "sergipe": "SE",
    "tocantins": "TO",
}

# chave = texto minusculo sem acento; inclui as variantes truncadas do raw.
CATEGORIAS = {
    "eletronicos": "Eletrônicos", "eletronico": "Eletrônicos",
    "moda": "Moda", "mod": "Moda",
    "casa e cozinha": "Casa e Cozinha", "casa e cozinh": "Casa e Cozinha",
    "esporte": "Esporte", "esport": "Esporte",
    "beleza e saude": "Beleza e Saúde", "beleza e saud": "Beleza e Saúde",
    "livros": "Livros", "livro": "Livros",
    "brinquedos": "Brinquedos", "brinquedo": "Brinquedos",
    "pet": "Pet", "pe": "Pet",
}

CIDADES = {
    "juiz de fora": "Juiz de Fora", "caxias do sul": "Caxias do Sul",
    "brasilia": "Brasília", "sao paulo": "São Paulo", "niteroi": "Niterói",
    "manaus": "Manaus", "porto alegre": "Porto Alegre",
    "feira de santana": "Feira de Santana", "petropolis": "Petrópolis",
    "santos": "Santos", "sorocaba": "Sorocaba", "curitiba": "Curitiba",
    "fortaleza": "Fortaleza", "campinas": "Campinas", "sobral": "Sobral",
    "rio de janeiro": "Rio de Janeiro", "londrina": "Londrina",
    "uberlandia": "Uberlândia", "recife": "Recife", "olinda": "Olinda",
    "belem": "Belém", "belo horizonte": "Belo Horizonte",
    "salvador": "Salvador",
}

FORMAS_PAGAMENTO = {
    "cartao_credito": "cartao_credito", "cartao credito": "cartao_credito",
    "cartao de credito": "cartao_credito", "credito": "cartao_credito",
    "cartao_debito": "cartao_debito", "cartao debito": "cartao_debito",
    "cartao de debito": "cartao_debito", "debito": "cartao_debito",
    "pix": "pix", "boleto": "boleto", "boleto bancario": "boleto",
}

STATUS = {
    "entregue": "entregue", "delivered": "entregue",
    "cancelado": "cancelado", "canceled": "cancelado",
    "devolvido": "devolvido", "returned": "devolvido",
}


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--RAW_PATH", required=True)
    p.add_argument("--SILVER_PATH", required=True)
    p.add_argument("--QUARENTENA_PATH", required=True)
    p.add_argument("--GOLD_PATH", required=True)
    args, _ = p.parse_known_args()  # o Glue injeta argumentos extras (--JOB_NAME...)
    return args


def clean(name):
    """Texto aparado; '', '-', 'N/A', 'NULL' (qualquer caixa) viram null."""
    t = F.trim(F.col(name))
    return F.when(F.upper(t).isin(*NULL_TOKENS), F.lit(None)).otherwise(t)


def unaccent_lower(col):
    return F.translate(
        F.lower(F.trim(col)),
        "áàâãäéèêëíìîïóòôõöúùûüç",
        "aaaaaeeeeiiiiooooouuuuc",
    )


def map_column(col, mapping):
    m = F.create_map(*[F.lit(x) for kv in mapping.items() for x in kv])
    return m[unaccent_lower(col)]


def parse_money(col):
    """'R$ 1.234,56', '1234,56', '49.24' -> double."""
    t = F.regexp_replace(col, r"[^0-9,.\-]", "")
    t = F.when(
        t.contains(","), F.regexp_replace(F.regexp_replace(t, r"\.", ""), ",", ".")
    ).otherwise(t)
    return t.cast("double")


def parse_date(col):
    """yyyy-MM-dd (com ou sem hora) ou dd/MM/yyyy -> date; outro formato -> null."""
    head = F.substring(col, 1, 10)
    return (
        F.when(col.rlike(r"^\d{4}-\d{2}-\d{2}"), F.to_date(head, "yyyy-MM-dd"))
        .when(col.rlike(r"^\d{2}/\d{2}/\d{4}"), F.to_date(head, "dd/MM/yyyy"))
    )


def parse_int(col, lo, hi):
    n = F.regexp_replace(col, r"\.0+$", "").cast("int")
    return F.when((n >= lo) & (n <= hi), n)


def read_raw(spark, path):
    df = (
        spark.read.option("header", True)
        .option("multiLine", True)
        .option("quote", '"')
        .option("escape", '"')
        .option("encoding", "UTF-8")
        .csv(path)  # tudo como string: a tipagem e feita explicitamente
    )
    return df.select(*RAW_COLUMNS)


def build_silver_and_quarantine(raw):
    # Duplicatas exatas saem; item_id repetido com conteudo diferente vai p/ quarentena.
    base = raw.dropDuplicates()
    w = Window.partitionBy("item_id").orderBy(*[F.col(c) for c in RAW_COLUMNS])
    base = base.withColumn("_rn", F.row_number().over(w))

    qtd = parse_int(clean("quantidade"), 1, 1000)
    preco = parse_money(clean("preco_unitario"))
    desconto = parse_money(F.regexp_replace(clean("desconto_pct"), "%", ""))
    desconto = F.when((desconto >= 0) & (desconto <= 100), desconto)
    prazo_est = parse_int(clean("prazo_estimado_dias"), 1, 365)
    prazo_real = parse_int(clean("prazo_real_dias"), 1, 365)
    cpf_digitos = F.regexp_replace(clean("cliente_cpf"), r"\D", "")

    t = (
        base.withColumn("_data_pedido", parse_date(clean("data_pedido")))
        .withColumn("_status", map_column(clean("status_pedido"), STATUS))
        .withColumn("_qtd", qtd)
        .withColumn("_preco", F.when(preco > 0, preco))
        .withColumn("_desconto", desconto)
    )

    motivo = F.concat_ws(
        ";",
        F.when(clean("item_id").isNull(), F.lit("item_id_ausente")),
        F.when(clean("pedido_id").isNull(), F.lit("pedido_id_ausente")),
        F.when(clean("cliente_id").isNull(), F.lit("cliente_id_ausente")),
        F.when(F.col("_data_pedido").isNull(), F.lit("data_pedido_invalida")),
        F.when(F.col("_status").isNull(), F.lit("status_desconhecido")),
        F.when(F.col("_qtd").isNull(), F.lit("quantidade_invalida")),
        F.when(F.col("_preco").isNull(), F.lit("preco_unitario_invalido")),
        F.when(F.col("_rn") > 1, F.lit("item_id_duplicado_conflitante")),
    )
    t = t.withColumn("motivo_quarentena", motivo)

    quarentena = t.filter(F.col("motivo_quarentena") != "").select(
        *RAW_COLUMNS, "motivo_quarentena"
    )

    ok = t.filter(F.col("motivo_quarentena") == "")
    bruto = F.col("_qtd") * F.col("_preco")
    calculado = F.round(bruto * (1 - F.coalesce(F.col("_desconto"), F.lit(0.0)) / 100), 2)
    informado = parse_money(clean("valor_total"))
    valor_total = F.when(informado >= 0, informado).otherwise(calculado)
    atraso = F.when(
        F.col("_pe").isNotNull() & F.col("_pr").isNotNull(),
        F.greatest(F.col("_pr") - F.col("_pe"), F.lit(0)),
    )
    nota = parse_int(clean("nota_avaliacao"), 1, 5)

    silver = (
        ok.withColumn("_pe", prazo_est)
        .withColumn("_pr", prazo_real)
        .select(
            F.trim(F.col("item_id")).alias("item_id"),
            F.trim(F.col("pedido_id")).alias("pedido_id"),
            F.col("_data_pedido").alias("data_pedido"),
            F.date_format(F.col("_data_pedido"), "yyyy-MM").alias("ano_mes"),
            F.col("_status").alias("status_pedido"),
            F.lower(F.trim(F.col("canal"))).alias("canal"),
            F.trim(F.col("cliente_id")).alias("cliente_id"),
            F.when(F.length(cpf_digitos) == 11, F.sha2(cpf_digitos, 256)).alias("cliente_cpf_hash"),
            F.coalesce(F.lower(clean("cliente_segmento")), F.lit("nao_informado")).alias("cliente_segmento"),
            parse_date(clean("cliente_data_cadastro")).alias("cliente_data_cadastro"),
            F.when(
                F.length(F.trim(F.col("estado"))) == 2, F.upper(F.trim(F.col("estado")))
            ).otherwise(map_column(F.col("estado"), UF_POR_NOME)).alias("estado"),
            map_column(F.col("cidade"), CIDADES).alias("cidade"),
            F.coalesce(map_column(F.col("categoria"), CATEGORIAS), F.lit("Outros")).alias("categoria"),
            F.trim(F.col("sku")).alias("sku"),
            F.initcap(F.lower(clean("produto"))).alias("produto"),
            clean("marca").alias("marca"),
            clean("fornecedor").alias("fornecedor"),
            F.when(parse_money(clean("custo_unitario")) > 0, parse_money(clean("custo_unitario"))).alias("custo_unitario"),
            F.col("_preco").alias("preco_unitario"),
            F.col("_qtd").alias("quantidade"),
            F.col("_desconto").alias("desconto_pct"),
            valor_total.alias("valor_total"),
            (~F.coalesce(informado >= 0, F.lit(False))).alias("valor_total_imputado"),
            map_column(F.col("forma_pagamento"), FORMAS_PAGAMENTO).alias("forma_pagamento"),
            parse_int(clean("parcelas"), 1, 24).alias("parcelas"),
            F.initcap(F.lower(clean("transportadora"))).alias("transportadora"),
            F.upper(clean("centro_distribuicao")).alias("centro_distribuicao"),
            F.col("_pe").alias("prazo_estimado_dias"),
            F.col("_pr").alias("prazo_real_dias"),
            parse_date(clean("data_entrega")).alias("data_entrega"),
            atraso.alias("atraso_dias"),
            (atraso > 0).alias("atrasado"),
            nota.alias("nota_avaliacao"),
            clean("comentario").alias("comentario"),
        )
    )
    return silver, quarentena


def build_gold(silver):
    entregues = silver.filter(F.col("status_pedido") == "entregue")

    faixa = (
        F.when(F.col("atraso_dias") == 0, "0 - no prazo")
        .when(F.col("atraso_dias") <= 3, "1-3 dias")
        .when(F.col("atraso_dias") <= 7, "4-7 dias")
        .otherwise("8+ dias")
    )

    atraso_regiao = (
        entregues.filter(F.col("atraso_dias").isNotNull())
        .withColumn("centro_distribuicao", F.coalesce(F.col("centro_distribuicao"), F.lit("NAO_INFORMADO")))
        .groupBy("estado", "transportadora", "centro_distribuicao")
        .agg(
            F.count("*").alias("itens_entregues"),
            F.sum(F.col("atrasado").cast("int")).alias("itens_atrasados"),
            F.round(F.avg(F.col("atrasado").cast("int")) * 100, 2).alias("pct_atraso"),
            F.round(F.avg("atraso_dias"), 2).alias("atraso_medio_dias"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
        )
    )

    nota_por_atraso = (
        entregues.filter(F.col("atraso_dias").isNotNull() & F.col("nota_avaliacao").isNotNull())
        .withColumn("faixa_atraso", faixa)
        .groupBy("faixa_atraso")
        .agg(
            F.count("*").alias("itens_avaliados"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
            F.round(F.avg((F.col("nota_avaliacao") <= 2).cast("int")) * 100, 2).alias("pct_nota_baixa"),
        )
    )

    cancel_devol = silver.groupBy("categoria", "canal").agg(
        F.count("*").alias("itens"),
        F.sum((F.col("status_pedido") == "cancelado").cast("int")).alias("itens_cancelados"),
        F.sum((F.col("status_pedido") == "devolvido").cast("int")).alias("itens_devolvidos"),
        F.round(F.avg((F.col("status_pedido") == "cancelado").cast("int")) * 100, 2).alias("pct_cancelado"),
        F.round(F.avg((F.col("status_pedido") == "devolvido").cast("int")) * 100, 2).alias("pct_devolvido"),
    )

    vendas_mensais = silver.groupBy("ano_mes").agg(
        F.countDistinct("pedido_id").alias("pedidos"),
        F.count("*").alias("itens"),
        F.round(F.sum(F.when(F.col("status_pedido") == "entregue", F.col("valor_total"))), 2).alias("receita_entregue"),
        F.round(F.avg(F.col("atrasado").cast("int")) * 100, 2).alias("pct_atraso"),
        F.round(F.avg((F.col("status_pedido") != "entregue").cast("int")) * 100, 2).alias("pct_cancel_devol"),
    )

    return {
        "atraso_por_regiao_transportadora": atraso_regiao,
        "nota_por_faixa_atraso": nota_por_atraso,
        "cancelamento_devolucao_categoria_canal": cancel_devol,
        "vendas_mensais": vendas_mensais,
    }


def main():
    args = parse_args()
    spark = (
        SparkSession.builder.appName("etl-medalhao-mercadofacil")
        .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
        .getOrCreate()
    )

    raw = read_raw(spark, args.RAW_PATH)
    silver, quarentena = build_silver_and_quarantine(raw)
    silver.cache()

    # mode("overwrite") limpa o prefixo antes de gravar, entao reexecutar nao duplica.
    silver.write.mode("overwrite").parquet(args.SILVER_PATH)
    quarentena.write.mode("overwrite").parquet(args.QUARENTENA_PATH)

    gold_base = args.GOLD_PATH.rstrip("/") + "/"
    for nome, df in build_gold(silver).items():
        df.write.mode("overwrite").parquet(gold_base + nome + "/")

    print(
        "raw=%d silver=%d quarentena=%d"
        % (raw.count(), silver.count(), quarentena.count())
    )
    spark.stop()


if __name__ == "__main__":
    main()
