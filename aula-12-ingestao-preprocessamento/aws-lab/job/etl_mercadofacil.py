"""
Aula 12 - ETL MercadoFacil (AWS Glue 4.0 / PySpark) em arquitetura medalhao.

    raw (bronze)  s3://BUCKET/raw/pedidos_mercadofacil.csv   (CSV como chegou)
        |
        v   limpeza, tipagem, padronizacao, deduplicacao, LGPD
    silver        s3://BUCKET/silver/pedidos/                (Parquet, por mes)
    quarentena    s3://BUCKET/quarentena/pedidos/            (Parquet + motivo)
        |
        v   agregacoes de negocio
    gold          s3://BUCKET/gold/<tabela>/                 (Parquet)

As regras aplicadas na silver estao documentadas em ../REGRAS_SILVER.md.

Argumentos do Glue Job (default_arguments no Terraform):
    --RAW_PATH  --SILVER_PATH  --GOLD_PATH  --QUARENTENA_PATH

Execucao local (sem o SDK do Glue), para testar com PySpark:
    python etl_mercadofacil.py --RAW_PATH data/pedidos_mercadofacil.csv \
        --SILVER_PATH out/silver --GOLD_PATH out/gold --QUARENTENA_PATH out/quarentena
"""

import sys

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

try:  # disponivel apenas no runtime do AWS Glue
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
    from pyspark.context import SparkContext
except ImportError:  # execucao local
    GlueContext = Job = getResolvedOptions = SparkContext = None


ARGS = ["RAW_PATH", "SILVER_PATH", "GOLD_PATH", "QUARENTENA_PATH"]

# Tokens que significam "sem valor" no dump bruto.
NULOS = ["", "-", "n/a", "na", "null", "none", "nan"]

ACENTOS = "áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ"
SEM_ACENTOS = "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC"

UF_POR_NOME = {
    "amazonas": "AM", "bahia": "BA", "ceara": "CE", "distrito federal": "DF",
    "minas gerais": "MG", "para": "PA", "pernambuco": "PE", "parana": "PR",
    "rio de janeiro": "RJ", "rio grande do sul": "RS", "sao paulo": "SP",
}
REGIAO_POR_UF = {
    "AM": "Norte", "PA": "Norte",
    "BA": "Nordeste", "CE": "Nordeste", "PE": "Nordeste",
    "DF": "Centro-Oeste",
    "MG": "Sudeste", "RJ": "Sudeste", "SP": "Sudeste",
    "PR": "Sul", "RS": "Sul",
}
CD_POR_REGIAO = {
    "Norte": "CD-NORTE", "Nordeste": "CD-NORDESTE", "Centro-Oeste": "CD-CENTRO-OESTE",
    "Sudeste": "CD-SUDESTE", "Sul": "CD-SUL",
}
CIDADES = [
    "Belém", "Belo Horizonte", "Brasília", "Campinas", "Caxias do Sul", "Curitiba",
    "Feira de Santana", "Fortaleza", "Juiz de Fora", "Londrina", "Manaus", "Niterói",
    "Olinda", "Petrópolis", "Porto Alegre", "Recife", "Rio de Janeiro", "Salvador",
    "Santos", "Sobral", "Sorocaba", "São Paulo", "Uberlândia",
]
# prefixo (sem acento, minusculo) -> categoria canonica; cobre truncamentos ("Mod", "Pe")
CATEGORIAS = [
    ("eletronic", "Eletrônicos"), ("casa e cozinh", "Casa e Cozinha"),
    ("beleza e sa", "Beleza e Saúde"), ("brinquedo", "Brinquedos"),
    ("esport", "Esporte"), ("livro", "Livros"), ("mod", "Moda"), ("pe", "Pet"),
]
STATUS = {
    "entregue": "entregue", "delivered": "entregue",
    "cancelado": "cancelado", "canceled": "cancelado", "cancelled": "cancelado",
    "devolvido": "devolvido", "returned": "devolvido",
}
PAGAMENTO = {
    "cartao_credito": "cartao_credito", "cartao credito": "cartao_credito",
    "cartao de credito": "cartao_credito", "credito": "cartao_credito",
    "cartao_debito": "cartao_debito", "cartao debito": "cartao_debito",
    "cartao de debito": "cartao_debito", "debito": "cartao_debito",
    "pix": "pix", "boleto": "boleto", "boleto bancario": "boleto",
}
TRANSPORTADORA = {
    "correios": "Correios", "loggi": "Loggi", "jadlog": "Jadlog",
    "entrega propria": "Entrega Própria",
}
COLUNAS_PII = ["cliente_nome", "cliente_email", "cliente_cpf"]


# ---------------------------------------------------------------------------
# Helpers de limpeza (todos sao expressoes Spark, sem UDF Python)
# ---------------------------------------------------------------------------
def _mapa(dicionario):
    pares = []
    for chave, valor in dicionario.items():
        pares += [F.lit(chave), F.lit(valor)]
    return F.create_map(*pares)


def limpo(col):
    """trim + tokens de nulo -> NULL."""
    c = F.trim(F.col(col))
    return F.when(F.lower(c).isin(NULOS), F.lit(None)).otherwise(c)


def chave(col):
    """Versao normalizada para comparacao: sem acento, minuscula, sem espacos nas pontas."""
    return F.lower(F.translate(limpo(col), ACENTOS, SEM_ACENTOS))


def data(col):
    """Aceita yyyy-MM-dd, yyyy-MM-dd HH:mm:ss e dd/MM/yyyy. Qualquer outra coisa
    (ex.: 'ontem') vira NULL."""
    c = limpo(col)
    return (
        F.when(c.rlike(r"^\d{4}-\d{2}-\d{2}"), F.to_date(F.substring(c, 1, 10), "yyyy-MM-dd"))
        .when(c.rlike(r"^\d{2}/\d{2}/\d{4}$"), F.to_date(c, "dd/MM/yyyy"))
        .otherwise(F.lit(None).cast(T.DateType()))
    )


def dinheiro(col):
    """'R$ 1.234,56' | '1234,56' | '1234.56' -> decimal(12,2)."""
    c = F.regexp_replace(limpo(col), r"R\$|\s", "")
    c = F.when(c.contains(","), F.regexp_replace(F.regexp_replace(c, r"\.", ""), ",", ".")).otherwise(c)
    return c.cast(T.DecimalType(12, 2))


def inteiro(col):
    return F.regexp_replace(limpo(col), "%", "").cast(T.IntegerType())


# ---------------------------------------------------------------------------
# Etapas do pipeline
# ---------------------------------------------------------------------------
def ler_raw(spark, raw_path):
    """Le o CSV bruto com TODAS as colunas como texto (como chegou)."""
    return (
        spark.read.option("header", True)
        .option("multiLine", True)
        .option("quote", '"')
        .option("escape", '"')
        .option("encoding", "UTF-8")
        .csv(raw_path)
    )


def deduplicar(raw):
    """1) remove linhas 100% identicas; 2) garante 1 linha por item_id
    (mantem a mais completa / primeira em ordem estavel)."""
    sem_exatas = raw.dropDuplicates()
    completude = sum(F.when(limpo(c).isNotNull(), 1).otherwise(0) for c in raw.columns)
    w = Window.partitionBy(F.trim("item_id")).orderBy(completude.desc(), F.col("data_pedido"))
    return (
        sem_exatas.withColumn("_rn", F.row_number().over(w))
        .filter("_rn = 1")
        .drop("_rn")
    )


def padronizar(df):
    """Tipagem e padronizacao das colunas (sem descartar nada ainda)."""
    uf_txt = chave("estado")
    uf = F.coalesce(_mapa(UF_POR_NOME)[uf_txt], F.upper(limpo("estado")))

    cidade_mapa = _mapa({c.lower().translate(str.maketrans(ACENTOS, SEM_ACENTOS)): c for c in CIDADES})
    cidade = F.coalesce(cidade_mapa[chave("cidade")], F.initcap(limpo("cidade")))

    cat_txt = chave("categoria")
    categoria = F.lit(None).cast(T.StringType())
    for prefixo, nome in reversed(CATEGORIAS):
        cond = (cat_txt == "pe") | cat_txt.startswith("pet") if prefixo == "pe" else cat_txt.startswith(prefixo)
        categoria = F.when(cond, F.lit(nome)).otherwise(categoria)

    out = df.select(
        limpo("pedido_id").alias("pedido_id"),
        limpo("item_id").alias("item_id"),
        data("data_pedido").alias("data_pedido"),
        limpo("data_pedido").alias("_data_pedido_raw"),
        F.upper(limpo("cliente_id")).alias("cliente_id"),
        F.coalesce(chave("cliente_segmento"), F.lit("nao_informado")).alias("cliente_segmento"),
        data("cliente_data_cadastro").alias("cliente_data_cadastro"),
        uf.alias("estado"),
        cidade.alias("cidade"),
        chave("canal").alias("canal"),
        categoria.alias("categoria"),
        F.upper(limpo("sku")).alias("sku"),
        limpo("produto").alias("produto"),
        limpo("marca").alias("marca"),
        limpo("fornecedor").alias("fornecedor"),
        dinheiro("custo_unitario").alias("custo_unitario"),
        dinheiro("preco_unitario").alias("preco_unitario"),
        inteiro("quantidade").alias("quantidade"),
        inteiro("desconto_pct").alias("desconto_pct"),
        dinheiro("valor_total").alias("valor_total"),
        _mapa(PAGAMENTO)[chave("forma_pagamento")].alias("forma_pagamento"),
        inteiro("parcelas").alias("parcelas"),
        _mapa(STATUS)[chave("status_pedido")].alias("status_pedido"),
        _mapa(TRANSPORTADORA)[chave("transportadora")].alias("transportadora"),
        F.upper(limpo("centro_distribuicao")).alias("centro_distribuicao"),
        inteiro("prazo_estimado_dias").alias("prazo_estimado_dias"),
        inteiro("prazo_real_dias").alias("prazo_real_dias"),
        data("data_entrega").alias("data_entrega"),
        inteiro("atraso_dias").alias("atraso_dias_raw"),
        inteiro("nota_avaliacao").alias("nota_raw"),
        limpo("comentario").alias("comentario"),
    )
    return out.withColumn("regiao", _mapa(REGIAO_POR_UF)[F.col("estado")])


def corrigir_e_derivar(df):
    """Regras de negocio para recuperar valores ausentes/inconsistentes."""
    entregou = F.col("status_pedido").isin("entregue", "devolvido")

    # marca/fornecedor ausentes: herdados do proprio SKU (1 SKU = 1 marca/fornecedor)
    w_sku = Window.partitionBy("sku")
    df = (
        df.withColumn("marca", F.coalesce("marca", F.first("marca", ignorenulls=True).over(w_sku)))
        .withColumn("fornecedor", F.coalesce("fornecedor", F.first("fornecedor", ignorenulls=True).over(w_sku)))
        # CD ausente: derivado da regiao de destino
        .withColumn("centro_distribuicao", F.coalesce("centro_distribuicao", _mapa(CD_POR_REGIAO)[F.col("regiao")]))
        # parcelas ausentes: pix/boleto/debito sao sempre a vista
        .withColumn(
            "parcelas",
            F.when(F.col("parcelas").isNull() & (F.col("forma_pagamento") != "cartao_credito"), F.lit(1))
            .otherwise(F.col("parcelas")),
        )
    )

    # desconto ausente: recalculado a partir de preco, quantidade e valor_total
    bruto = F.col("preco_unitario") * F.col("quantidade")
    df = df.withColumn(
        "desconto_pct",
        F.when(
            F.col("desconto_pct").isNull() & (bruto > 0) & (F.col("valor_total") > 0),
            F.round((1 - F.col("valor_total") / bruto) * 100).cast(T.IntegerType()),
        ).otherwise(F.col("desconto_pct")),
    )

    # valor_total ausente ou negativo: recalculado = preco * qtd * (1 - desconto)
    recalculado = F.round(bruto * (1 - F.coalesce("desconto_pct", F.lit(0)) / 100.0), 2).cast(T.DecimalType(12, 2))
    df = df.withColumn("valor_total_corrigido", F.col("valor_total").isNull() | (F.col("valor_total") < 0))
    df = df.withColumn(
        "valor_total",
        F.when(F.col("valor_total_corrigido"), recalculado).otherwise(F.col("valor_total")),
    )

    # logistica: so faz sentido para itens que sairam para entrega
    prazo_real = F.coalesce(
        "prazo_real_dias",
        F.when(F.col("data_entrega").isNotNull(), F.datediff("data_entrega", "data_pedido")),
    )
    df = (
        df.withColumn("prazo_real_dias", F.when(entregou, prazo_real))
        .withColumn(
            "data_entrega",
            F.when(entregou, F.coalesce("data_entrega", F.date_add("data_pedido", F.col("prazo_real_dias")))),
        )
        # atraso recalculado sempre que possivel (o bruto tem negativos e nulos)
        .withColumn(
            "atraso_dias",
            F.when(
                entregou & F.col("prazo_real_dias").isNotNull(),
                F.greatest(F.col("prazo_real_dias") - F.col("prazo_estimado_dias"), F.lit(0)),
            ).when(entregou & (F.col("atraso_dias_raw") >= 0), F.col("atraso_dias_raw")),
        )
        # nota: so 1..5 e so para itens entregues/devolvidos
        .withColumn(
            "nota_avaliacao",
            F.when(entregou & F.col("nota_raw").between(1, 5), F.col("nota_raw")),
        )
        .withColumn("nota_invalida", F.col("nota_raw").isNotNull() & ~F.col("nota_raw").between(1, 5))
        .withColumn("atrasado", F.col("atraso_dias") > 0)
        .withColumn("mes", F.date_format("data_pedido", "yyyy-MM"))
    )
    return df


def motivo_quarentena(df):
    """Linhas que nao podem ser aproveitadas na silver recebem um motivo."""
    regras = [
        (F.col("pedido_id").isNull() | F.col("item_id").isNull(), "id_ausente"),
        (F.col("data_pedido").isNull(), "data_pedido_invalida"),
        (F.col("status_pedido").isNull(), "status_desconhecido"),
        (F.col("regiao").isNull(), "uf_desconhecida"),
        (F.col("categoria").isNull(), "categoria_desconhecida"),
        (F.col("quantidade").isNull() | (F.col("quantidade") <= 0), "quantidade_invalida"),
        (F.col("preco_unitario").isNull() | (F.col("preco_unitario") <= 0), "preco_invalido"),
        (F.col("valor_total").isNull(), "valor_total_irrecuperavel"),
    ]
    motivos = [F.when(cond, F.lit(nome)) for cond, nome in regras]
    return df.withColumn("motivo_quarentena", F.concat_ws(";", *motivos))


COLUNAS_SILVER = [
    "pedido_id", "item_id", "data_pedido", "mes", "cliente_id", "cliente_segmento",
    "cliente_data_cadastro", "estado", "regiao", "cidade", "canal", "categoria", "sku",
    "produto", "marca", "fornecedor", "custo_unitario", "preco_unitario", "quantidade",
    "desconto_pct", "valor_total", "valor_total_corrigido", "forma_pagamento", "parcelas",
    "status_pedido", "transportadora", "centro_distribuicao", "prazo_estimado_dias",
    "prazo_real_dias", "data_entrega", "atraso_dias", "atrasado", "nota_avaliacao",
    "nota_invalida", "comentario",
]


def construir_silver(raw):
    """raw -> (silver, quarentena). PII e removida das DUAS saidas (LGPD)."""
    df = deduplicar(raw)
    df = padronizar(df)
    df = corrigir_e_derivar(df)
    df = motivo_quarentena(df)

    silver = df.filter(F.col("motivo_quarentena") == "").select(*COLUNAS_SILVER)
    quarentena = (
        df.filter(F.col("motivo_quarentena") != "")
        .select("motivo_quarentena", "_data_pedido_raw", *COLUNAS_SILVER)
        .withColumn("data_processamento", F.current_timestamp())
    )
    return silver, quarentena


def construir_gold(silver):
    """Tabelas de negocio (respondem as perguntas da diretoria)."""
    entregues = silver.filter(F.col("status_pedido") == "entregue")
    pct = lambda cond: F.round(100.0 * F.avg(F.when(cond, 1.0).otherwise(0.0)), 1)  # noqa: E731

    # 1) Onde e com quem atrasa? (regiao/UF x transportadora x mes)
    atraso_logistica = entregues.groupBy("mes", "regiao", "estado", "transportadora").agg(
        F.count("*").alias("itens_entregues"),
        F.round(F.avg("atraso_dias"), 2).alias("atraso_medio_dias"),
        pct(F.col("atrasado")).alias("pct_atrasados"),
        F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
    )

    # 2) Quanto o atraso custa em nota?
    faixa = (
        F.when(F.col("atraso_dias") <= 0, "1) no prazo")
        .when(F.col("atraso_dias") <= 3, "2) 1-3 dias")
        .when(F.col("atraso_dias") <= 7, "3) 4-7 dias")
        .otherwise("4) 8+ dias")
    )
    atraso_nota = (
        entregues.filter(F.col("nota_avaliacao").isNotNull() & F.col("atraso_dias").isNotNull())
        .groupBy(faixa.alias("faixa_atraso"))
        .agg(
            F.count("*").alias("avaliacoes"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
            pct(F.col("nota_avaliacao") <= 2).alias("pct_nota_baixa"),
        )
    )

    # 3) Quais categorias/canais tem mais cancelamento e devolucao?
    problemas = silver.groupBy("categoria", "canal").agg(
        F.count("*").alias("itens"),
        pct(F.col("status_pedido") == "cancelado").alias("pct_cancelado"),
        pct(F.col("status_pedido") == "devolvido").alias("pct_devolvido"),
    )

    # 4) Sazonalidade: vendas diarias (Black Friday / Natal)
    vendas_diarias = entregues.groupBy(F.col("data_pedido").alias("dia")).agg(
        F.countDistinct("pedido_id").alias("pedidos"),
        F.round(F.sum("valor_total"), 2).alias("receita"),
        F.round(F.sum("valor_total") / F.countDistinct("pedido_id"), 2).alias("ticket_medio"),
        pct(F.col("atrasado")).alias("pct_atrasados"),
    )

    return {
        "atraso_logistica": atraso_logistica,
        "atraso_nota": atraso_nota,
        "problemas_categoria_canal": problemas,
        "vendas_diarias": vendas_diarias,
    }


def executar(spark, raw_path, silver_path, gold_path, quarentena_path):
    # base pequena (10 mil linhas): 200 particoes de shuffle (padrao) gerariam
    # centenas de arquivos minusculos no S3. 8 e suficiente para 2 workers G.1X.
    spark.conf.set("spark.sql.shuffle.partitions", "8")

    raw = ler_raw(spark, raw_path)
    silver, quarentena = construir_silver(raw)
    silver = silver.cache()

    # repartition pela coluna de particao: 1 arquivo Parquet por mes
    (
        silver.repartition("mes")
        .write.mode("overwrite")
        .partitionBy("mes")
        .parquet(silver_path.rstrip("/") + "/pedidos")
    )
    quarentena.coalesce(1).write.mode("overwrite").parquet(quarentena_path.rstrip("/") + "/pedidos_quarentena")
    for nome, tabela in construir_gold(silver).items():
        tabela.coalesce(1).write.mode("overwrite").parquet(f"{gold_path.rstrip('/')}/{nome}")

    total_raw = raw.count()
    total_silver = silver.count()
    print("=== ETL MercadoFacil ===")
    print(f"raw: {total_raw} linhas | silver: {total_silver} | quarentena: {quarentena.count()}")
    print("quarentena por motivo:")
    quarentena.groupBy("motivo_quarentena").count().orderBy(F.desc("count")).show(truncate=False)


def _args_locais(argv):
    valores = {}
    for i, a in enumerate(argv):
        if a.startswith("--") and a[2:] in ARGS and i + 1 < len(argv):
            valores[a[2:]] = argv[i + 1]
    faltando = [a for a in ARGS if a not in valores]
    if faltando:
        raise SystemExit(f"Argumentos faltando: {faltando}")
    return valores


def main():
    if GlueContext is not None:
        args = getResolvedOptions(sys.argv, ["JOB_NAME"] + ARGS)
        glue = GlueContext(SparkContext.getOrCreate())
        spark = glue.spark_session
        job = Job(glue)
        job.init(args["JOB_NAME"], args)
    else:
        args = _args_locais(sys.argv)
        spark = SparkSession.builder.master("local[*]").appName("etl-mercadofacil").getOrCreate()
        job = None

    executar(spark, args["RAW_PATH"], args["SILVER_PATH"], args["GOLD_PATH"], args["QUARENTENA_PATH"])

    if job is not None:
        job.commit()


if __name__ == "__main__":
    main()
