"""
Aula 12 - ETL MercadoFacil (Glue Job PySpark, arquitetura medalhao).

Camadas:
  raw (bronze)  -> o CSV exatamente como chega do S3, sem alteracoes;
  silver        -> dado confiavel e padronizado (Parquet), seguindo as
                   regras documentadas em ../REGRAS_SILVER.md;
  gold          -> tabelas de negocio prontas para o Crawler/Athena.

Quarentena: linhas inserviveis NAO sao descartadas em silencio -- vao para
uma area propria com a coluna `motivo` explicando o problema.

No Glue, prefira awsglue.utils.getResolvedOptions para ler os argumentos
definidos no terraform (--raw_input, --silver_path, --gold_path,
--quarantine_path). O parser simples abaixo tambem funciona em
spark-submit local (desenvolvimento sem AWS).
"""
import sys
import unicodedata

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, StringType

# ---------------------------------------------------------------------------
# Padronizacao de categoricos (grafias sujas medidas no raw)
# ---------------------------------------------------------------------------
NULL_TOKENS = {"", "-", "null", "n/a", "na", "none", "nil"}

UF_POR_NOME = {
    "SAO PAULO": "SP",
    "MINAS GERAIS": "MG",
    "RIO DE JANEIRO": "RJ",
    "RIO GRANDE DO SUL": "RS",
    "PARANA": "PR",
    "PERNAMBUCO": "PE",
    "BAHIA": "BA",
    "CEARA": "CE",
    "DISTRITO FEDERAL": "DF",
    "AMAZONAS": "AM",
    "PARA": "PA",
}

REGIAO_POR_UF = {
    "SP": "Sudeste", "RJ": "Sudeste", "MG": "Sudeste", "ES": "Sudeste",
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
    "BA": "Nordeste", "PE": "Nordeste", "CE": "Nordeste", "PI": "Nordeste",
    "PB": "Nordeste", "RN": "Nordeste", "AL": "Nordeste", "SE": "Nordeste",
    "MA": "Nordeste",
    "AM": "Norte", "PA": "Norte", "AC": "Norte", "RR": "Norte",
    "RO": "Norte", "TO": "Norte", "AP": "Norte",
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MT": "Centro-Oeste",
    "MS": "Centro-Oeste",
}

STATUS_MAP = {
    "ENTREGUE": "entregue", "DELIVERED": "entregue",
    "CANCELADO": "cancelado", "CANCELED": "cancelado",
    "DEVOLVIDO": "devolvido", "RETURNED": "devolvido",
}

FORMA_MAP_PREFIX = {
    "PIX": "pix",
    "BOLETO": "boleto",
    "CREDITO": "cartao_credito",
    "CARTAODECREDITO": "cartao_credito",
    "CARTAOCREDITO": "cartao_credito",
    "DEBITO": "cartao_debito",
    "CARTAODEDEBITO": "cartao_debito",
}

CANAL_MAP_PREFIX = {
    "APP": "app",
    "SITE": "site",
    "MARKETPLACE": "marketplace_parceiro",
}

CATEGORIA_MAP_PREFIX = {
    "ELETRON": "Eletrônicos",
    "MOD": "Moda",
    "CASAECOZINH": "Casa e Cozinha",
    "CASAE": "Casa e Cozinha",
    "COZINH": "Casa e Cozinha",
    "ESPORT": "Esporte",
    "BELEZA": "Beleza e Saúde",
    "LIVR": "Livros",
    "BRINQUED": "Brinquedos",
    "PET": "Pet",
}

TRANSPORTADORA_MAP_PREFIX = {
    "CORREIOS": "Correios",
    "LOGGI": "Loggi",
    "JADLOG": "Jadlog",
    "ENTREGAPROPRIA": "Entrega Própria",
    "ENTREGAPROPIA": "Entrega Própria",
}


# ---------------------------------------------------------------------------
# Helpers de normalizacao (usados via UDF)
# ---------------------------------------------------------------------------
def _strip_accents(text):
    if text is None:
        return None
    normalized = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _clean_text(value):
    """Trim; tokens de nulo viram None."""
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in NULL_TOKENS else text


def _norm_key(value):
    """Chave de comparacao: sem acentos, maiuscula, sem espacos."""
    if value is None:
        return ""
    text = _strip_accents(_clean_text(value) or "")
    return "".join(ch for ch in text.upper() if ch.isalnum())


def _map_estado(value):
    text = _norm_key(value)
    if not text:
        return None
    if len(text) == 2:
        return text
    if text in UF_POR_NOME:
        return UF_POR_NOME[text]
    return None  # sigla/estado fora do catalogo -> quarentena via regra estado


def _map_por_prefixo(value, prefixos):
    text = _norm_key(value)
    if not text:
        return None
    for prefixo, canonico in prefixos.items():
        if text.startswith(prefixo):
            return canonico
    return None


def _map_categoria(value):
    text = _norm_key(value)
    if not text:
        return None
    for prefixo, canonico in CATEGORIA_MAP_PREFIX.items():
        if text.startswith(prefixo):
            return canonico
    return None


def _map_forma_pagamento(value):
    return _map_por_prefixo(value, FORMA_MAP_PREFIX)


def _map_canal(value):
    return _map_por_prefixo(value, CANAL_MAP_PREFIX)


def _map_status(value):
    return STATUS_MAP.get(_norm_key(value))


def _map_transportadora(value):
    return _map_por_prefixo(value, TRANSPORTADORA_MAP_PREFIX)


def _map_cidade(value):
    texto = _clean_text(value)
    if texto is None:
        return None
    return texto.lower().title()  # 'SOROCABA'/'sorocaba' -> 'Sorocaba'


def _map_regiao(estado):
    return REGIAO_POR_UF.get(estado)


# ---------------------------------------------------------------------------
# Sessao e argumentos
# ---------------------------------------------------------------------------
def build_spark(app_name="mercadofacil-aula12-etl"):
    return (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )


def parse_args(argv):
    args = {
        "raw_input": "s3:///raw/pedidos_mercadofacil.csv",
        "silver_path": "s3:///silver/",
        "gold_path": "s3:///gold/",
        "quarantine_path": "s3:///quarantine/",
    }
    it = iter(argv)
    for flag, value in zip(it, it):
        if flag.startswith("--"):
            args[flag[2:]] = value
    return args


# ---------------------------------------------------------------------------
# Colunas derivadas (expressoes Spark)
# ---------------------------------------------------------------------------
def _money_col(colname):
    """'R$ 1.234,56' -> 1234.56; '47.60' (ponto decimal) permanece 47.60."""
    limpo = F.regexp_replace(F.trim(F.col(colname)), r"(?i)r\$\s*", "")
    com_virgula = F.regexp_replace(
        F.regexp_replace(limpo, r"\.", ""), r",", "."
    )
    return (
        F.when(limpo.contains(","), com_virgula)
        .otherwise(limpo)
        .cast(DoubleType())
    )


def _pct_col(colname):
    """'10%' / '10' / 'N/A' -> inteiro."""
    limpo = F.regexp_replace(F.trim(F.col(colname)), "%", "")
    return F.when(limpo.rlike(r"^-?\d+$"), limpo.cast(IntegerType()))


def _int_col(colname):
    return F.when(F.trim(F.col(colname)).rlike(r"^-?\d+$"),
                  F.trim(F.col(colname)).cast(IntegerType()))


def _date_col(colname):
    """Aceita yyyy-MM-dd, yyyy-MM-dd HH:mm:ss e dd/MM/yyyy."""
    coluna = F.trim(F.col(colname))
    iso = F.to_date(coluna, "yyyy-MM-dd")
    iso_ts = F.to_date(F.substring(coluna, 1, 10), "yyyy-MM-dd")
    br = F.to_date(coluna, "dd/MM/yyyy")
    return F.coalesce(iso, iso_ts, br)


# ---------------------------------------------------------------------------
# Raw -> Silver (+ quarentena)
# ---------------------------------------------------------------------------
def load_raw(spark, raw_input):
    """Camada raw: le o CSV como chega (tudo texto), sem transformacoes."""
    return (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .csv(raw_input)
    )


def build_silver(df_raw):
    """Aplica as regras de ../REGRAS_SILVER.md e separa a quarentena."""
    map_estado = F.udf(_map_estado, StringType())
    map_cidade = F.udf(_map_cidade, StringType())
    map_categoria = F.udf(_map_categoria, StringType())
    map_forma = F.udf(_map_forma_pagamento, StringType())
    map_canal = F.udf(_map_canal, StringType())
    map_status = F.udf(_map_status, StringType())
    map_transportadora = F.udf(_map_transportadora, StringType())
    map_regiao = F.udf(_map_regiao, StringType())

    # deduplicacao: 1 linha = 1 item de pedido (pedido_id + item_id)
    df = df_raw.dropDuplicates(["pedido_id", "item_id"])

    df = df.select(
        F.trim(F.col("pedido_id")).alias("pedido_id"),
        F.trim(F.col("item_id")).alias("item_id"),
        _date_col("data_pedido").alias("data_pedido"),
        _date_col("cliente_data_cadastro").alias("cliente_data_cadastro"),
        F.trim(F.col("cliente_id")).alias("cliente_id"),
        F.lower(F.regexp_replace(F.trim(F.col("cliente_segmento")), r"\s+", " "))
        .alias("cliente_segmento"),
        map_estado(F.col("estado")).alias("estado"),
        map_regiao(map_estado(F.col("estado"))).alias("regiao"),
        map_cidade(F.col("cidade")).alias("cidade"),
        map_canal(F.col("canal")).alias("canal"),
        map_categoria(F.col("categoria")).alias("categoria"),
        F.trim(F.col("sku")).alias("sku"),
        F.trim(F.col("produto")).alias("produto"),
        F.trim(F.col("marca")).alias("marca"),
        F.trim(F.col("fornecedor")).alias("fornecedor"),
        F.upper(F.trim(F.col("centro_distribuicao"))).alias("centro_distribuicao"),
        _money_col("custo_unitario").alias("custo_unitario"),
        _money_col("preco_unitario").alias("preco_unitario"),
        _int_col("quantidade").alias("quantidade"),
        _pct_col("desconto_pct").alias("desconto_pct"),
        _money_col("valor_total").alias("valor_total"),
        map_forma(F.col("forma_pagamento")).alias("forma_pagamento"),
        _int_col("parcelas").alias("parcelas"),
        map_status(F.col("status_pedido")).alias("status_pedido"),
        map_transportadora(F.col("transportadora")).alias("transportadora"),
        _int_col("prazo_estimado_dias").alias("prazo_estimado_dias"),
        _int_col("prazo_real_dias").alias("prazo_real_dias"),
        _date_col("data_entrega").alias("data_entrega"),
        _int_col("atraso_dias").alias("atraso_dias"),
        _int_col("nota_avaliacao").alias("nota_avaliacao"),
    )

    # LGPD: dado pessoal (nome, e-mail, CPF) e o texto livre do comentario
    # simplesmente nao entram na silver; o cliente fica so pelo cliente_id.

    # nota fora do intervalo valido (1 a 5) e tratada como ausencia de nota
    df = df.withColumn(
        "nota_avaliacao",
        F.when(
            F.col("nota_avaliacao").between(1, 5), F.col("nota_avaliacao")
        ),
    )

    # segmento ausente -> categoria explicita de desconhecido
    df = df.fillna({"cliente_segmento": "desconhecido"})

    # quarentena com motivo (nunca descartar em silencio)
    df = df.withColumn(
        "motivo",
        F.concat_ws(
            "; ",
            F.when(F.length("pedido_id") == 0, "pedido_id ausente"),
            F.when(F.length("item_id") == 0, "item_id ausente"),
            F.when(F.col("data_pedido").isNull(), "data_pedido ilegivel"),
            F.when(F.col("status_pedido").isNull(), "status_pedido desconhecido"),
            F.when(F.col("estado").isNull(), "estado nao reconhecido"),
            F.when(F.col("preco_unitario").isNull(), "preco_unitario ilegivel"),
            F.when(F.col("valor_total").isNull(), "valor_total ilegivel"),
            F.when(
                F.col("quantidade").isNull() | (F.col("quantidade") <= 0),
                "quantidade ilegivel/nao positiva",
            ),
            F.when(F.col("categoria").isNull(), "categoria nao reconhecida"),
            F.when(F.col("forma_pagamento").isNull(), "forma_pagamento desconhecida"),
            F.when(
                (F.col("cliente_segmento") == "desconhecido"),
                "cliente_segmento ausente",
            ),
        ),
    )

    silver = df.where(F.length("motivo") == 0).drop("motivo")
    quarentena = df.where(F.length("motivo") > 0)
    return silver, quarentena


# ---------------------------------------------------------------------------
# Silver -> Gold
# ---------------------------------------------------------------------------
def build_gold(silver):
    """Tabelas de negocio: logistica, problemas por categoria/canal e atraso x nota."""
    entregues = silver.where(F.col("status_pedido") == "entregue")

    fat_entregas = (
        entregues.groupBy("regiao", "estado", "transportadora")
        .agg(
            F.count("*").alias("itens_entregues"),
            F.countDistinct("pedido_id").alias("pedidos"),
            F.round(F.avg("atraso_dias"), 2).alias("atraso_medio_dias"),
            F.round(
                100.0 * F.avg(F.when(F.col("atraso_dias") > 0, 1.0).otherwise(0.0)), 1
            ).alias("pct_atrasados"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
            F.round(F.sum("valor_total"), 2).alias("receita"),
        )
    )

    fat_problemas = (
        silver.groupBy("categoria", "canal")
        .agg(
            F.count("*").alias("itens"),
            F.round(
                100.0
                * F.avg(F.when(F.col("status_pedido") == "cancelado", 1.0).otherwise(0.0)),
                1,
            ).alias("pct_cancelado"),
            F.round(
                100.0
                * F.avg(F.when(F.col("status_pedido") == "devolvido", 1.0).otherwise(0.0)),
                1,
            ).alias("pct_devolvido"),
        )
    )

    fat_atraso_nota = (
        entregues.where(F.col("nota_avaliacao").isNotNull())
        .withColumn(
            "faixa_atraso",
            F.when(F.col("atraso_dias") <= 0, "0 - no prazo")
            .when(F.col("atraso_dias").between(1, 3), "1-3 dias")
            .when(F.col("atraso_dias").between(4, 7), "4-7 dias")
            .otherwise("8+ dias"),
        )
        .groupBy("faixa_atraso")
        .agg(
            F.count("*").alias("avaliacoes"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
        )
    )

    return {
        "fat_entregas": fat_entregas,
        "fat_problemas": fat_problemas,
        "fat_atraso_nota": fat_atraso_nota,
    }


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parse_args(argv)

    spark = build_spark()

    df_raw = load_raw(spark, args["raw_input"])
    silver, quarentena = build_silver(df_raw)

    (
        silver.write.mode("overwrite")
        .partitionBy("data_pedido")
        .parquet(args["silver_path"])
    )

    if args.get("quarantine_path"):
        quarentena.write.mode("overwrite").parquet(args["quarantine_path"])

    for nome_tabela, df_gold in build_gold(silver).items():
        (
            df_gold.write.mode("overwrite")
            .parquet(args["gold_path"] + nome_tabela + "/")
        )

    spark.stop()


if __name__ == "__main__":
    main()
