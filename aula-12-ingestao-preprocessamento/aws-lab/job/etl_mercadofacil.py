"""ETL MercadoFácil — arquitetura medalhão raw -> silver -> gold (AWS Glue 4.0).

Entrada (camada raw/bronze): o CSV `pedidos_mercadofacil.csv` exatamente como
chegou (1 linha = 1 item de pedido, todas as colunas como texto).

Saídas (Parquet):
  silver/silver_itens_pedido/        itens limpos, tipados e padronizados,
                                     sem dados pessoais (particionado por ano_mes)
  quarentena/quarentena_itens/       linhas não aproveitáveis + motivo
  gold/gold_pedidos_entrega/         1 linha por pedido (base para análise/ML)
  gold/gold_entregas_uf_transportadora/   atraso por UF e transportadora
  gold/gold_nota_por_faixa_atraso/        relação atraso x nota
  gold/gold_cancelamentos_categoria_canal/ cancelamento/devolução
  gold/gold_vendas_mensais/               sazonalidade de vendas e logística

As regras aplicadas na silver estão documentadas em ../REGRAS_SILVER.md.

Execução:
  - no Glue: argumentos --RAW_PATH, --SILVER_PATH, --GOLD_PATH e
    --QUARENTENA_PATH (definidos no aws_glue_job do Terraform);
  - local (sem o SDK do Glue, com `pip install pyspark`):
      python etl_mercadofacil.py --RAW_PATH ../../data/pedidos_mercadofacil.csv \
          --SILVER_PATH /tmp/mf/silver --GOLD_PATH /tmp/mf/gold \
          --QUARENTENA_PATH /tmp/mf/quarentena
"""

import argparse
import sys

from pyspark.context import SparkContext
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

# O SDK do Glue só existe no ambiente gerenciado; localmente o módulo continua
# importável e roda com uma SparkSession comum.
try:
    from awsglue.context import GlueContext
    from awsglue.job import Job
    from awsglue.utils import getResolvedOptions
except ImportError:  # ambiente local
    GlueContext = None
    Job = None
    getResolvedOptions = None

ARGUMENTOS = ["RAW_PATH", "SILVER_PATH", "GOLD_PATH", "QUARENTENA_PATH"]

# ---------------------------------------------------------------------------
# Dicionários de padronização (chaves em minúsculas e sem acento).
# ---------------------------------------------------------------------------
TOKENS_NULOS = ["", "null", "n/a", "na", "-", "none", "nan"]

ACENTOS = "áàâãäéèêëíìîïóòôõöúùûüç"
SEM_ACENTO = "aaaaaeeeeiiiiooooouuuuc"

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

REGIAO_POR_UF = {
    "AC": "Norte", "AM": "Norte", "AP": "Norte", "PA": "Norte", "RO": "Norte",
    "RR": "Norte", "TO": "Norte",
    "AL": "Nordeste", "BA": "Nordeste", "CE": "Nordeste", "MA": "Nordeste",
    "PB": "Nordeste", "PE": "Nordeste", "PI": "Nordeste", "RN": "Nordeste",
    "SE": "Nordeste",
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "MS": "Centro-Oeste",
    "MT": "Centro-Oeste",
    "ES": "Sudeste", "MG": "Sudeste", "RJ": "Sudeste", "SP": "Sudeste",
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
}

# Na base, o centro de distribuição é sempre o da região de destino.
CD_POR_REGIAO = {
    "Norte": "CD-NORTE", "Nordeste": "CD-NORDESTE",
    "Centro-Oeste": "CD-CENTRO-OESTE", "Sudeste": "CD-SUDESTE", "Sul": "CD-SUL",
}

CIDADES = [
    "Belo Horizonte", "Belém", "Brasília", "Campinas", "Caxias do Sul",
    "Curitiba", "Feira de Santana", "Fortaleza", "Juiz de Fora", "Londrina",
    "Manaus", "Niterói", "Olinda", "Petrópolis", "Porto Alegre", "Recife",
    "Rio de Janeiro", "Salvador", "Santos", "Sobral", "Sorocaba",
    "São Paulo", "Uberlândia",
]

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

CANAIS = {
    "app": "app", "site": "site",
    "marketplace_parceiro": "marketplace_parceiro",
    "marketplace parceiro": "marketplace_parceiro",
}

STATUS = {
    "entregue": "entregue", "delivered": "entregue",
    "cancelado": "cancelado", "canceled": "cancelado", "cancelled": "cancelado",
    "devolvido": "devolvido", "returned": "devolvido",
}

TRANSPORTADORAS = {
    "correios": "Correios", "loggi": "Loggi", "jadlog": "Jadlog",
    "entrega propria": "Entrega Própria",
}

SEGMENTOS = {"novo": "novo", "recorrente": "recorrente", "vip": "vip"}

# Datas plausíveis para a base (pedidos de 2025, cadastros desde 2015).
DATA_MINIMA = "2015-01-01"
DATA_MAXIMA = "2026-12-31"

COLUNAS_PII = ["cliente_nome", "cliente_email", "cliente_cpf"]


# ---------------------------------------------------------------------------
# Funções de limpeza (expressões de coluna reutilizáveis).
# ---------------------------------------------------------------------------
def texto_limpo(coluna):
    """Remove espaços nas pontas e converte as várias grafias de nulo em null."""
    c = F.trim(F.col(coluna))
    return F.when(c.isNull() | F.lower(c).isin(TOKENS_NULOS), F.lit(None)).otherwise(c)


def chave(coluna):
    """Versão em minúsculas e sem acento, usada para comparar/mapear valores."""
    return F.translate(F.lower(texto_limpo(coluna)), ACENTOS, SEM_ACENTO)


def mapear(expressao, mapa):
    """Traduz `expressao` usando o dicionário `mapa` (chave ausente -> null)."""
    pares = [F.lit(x) for item in mapa.items() for x in item]
    return F.create_map(*pares)[expressao]


def numero_decimal(coluna):
    """Converte '1234.56', '1234,56', 'R$ 1.234,56' e '10%' em double."""
    c = F.regexp_replace(texto_limpo(coluna), r"R\$|%|\s", "")
    c = F.when(
        c.contains(","),
        F.regexp_replace(F.regexp_replace(c, r"\.", ""), ",", "."),
    ).otherwise(c)
    return F.when(c.rlike(r"^-?\d+(\.\d+)?$"), c.cast("double"))


def numero_inteiro(coluna):
    """Converte texto inteiro (inclusive negativo) em int; o resto vira null."""
    c = texto_limpo(coluna)
    return F.when(c.rlike(r"^-?\d+$"), c.cast("int"))


def data_normalizada(coluna):
    """Aceita AAAA-MM-DD, AAAA-MM-DD hh:mm:ss e DD/MM/AAAA. Valores relativos
    ('ontem'), zerados ('0000-00-00') ou fora do intervalo plausível viram null."""
    c = texto_limpo(coluna)
    mes_dia = r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])"
    iso = F.regexp_extract(c, rf"^(\d{{4}}-{mes_dia})", 1)
    br = F.regexp_extract(c, r"^(0[1-9]|[12]\d|3[01])/(0[1-9]|1[0-2])/(\d{4})$", 0)
    br_iso = F.concat_ws(
        "-",
        F.regexp_extract(br, r"(\d{4})$", 1),
        F.regexp_extract(br, r"^\d{2}/(\d{2})", 1),
        F.regexp_extract(br, r"^(\d{2})", 1),
    )
    texto = F.when(iso != "", iso).when(br != "", br_iso)
    dt = F.to_date(texto, "yyyy-MM-dd")
    return F.when(
        dt.between(F.to_date(F.lit(DATA_MINIMA)), F.to_date(F.lit(DATA_MAXIMA))), dt
    )


def valor_mais_frequente(df, chave_grupo, coluna, nome_saida):
    """Para cada `chave_grupo`, o valor não nulo mais frequente de `coluna`
    (empate: ordem alfabética). Usado para completar nulos de forma consistente."""
    contagem = (
        df.where(F.col(chave_grupo).isNotNull() & F.col(coluna).isNotNull())
        .groupBy(chave_grupo, coluna)
        .count()
    )
    janela = Window.partitionBy(chave_grupo).orderBy(F.desc("count"), F.asc(coluna))
    return (
        contagem.withColumn("_rank", F.row_number().over(janela))
        .where(F.col("_rank") == 1)
        .select(chave_grupo, F.col(coluna).alias(nome_saida))
    )


# ---------------------------------------------------------------------------
# Etapas do pipeline.
# ---------------------------------------------------------------------------
def ler_raw(spark, caminho):
    """Lê o CSV bruto com todas as colunas como texto e numera cada linha."""
    return (
        spark.read.option("header", True)
        .option("quote", '"')
        .option("escape", '"')
        .option("encoding", "UTF-8")
        .csv(caminho)
        .withColumn("_linha", F.monotonically_increasing_id())
    )


def separar_duplicados(raw):
    """Mantém a 1ª ocorrência de cada item_id. As demais (e itens sem id) vão
    para a quarentena. Retorna (unicos, motivos_duplicados)."""
    janela = Window.partitionBy("item_id").orderBy("_linha")
    marcado = raw.withColumn("_ocorrencia", F.row_number().over(janela))
    motivo = (
        F.when(texto_limpo("item_id").isNull(), F.lit("item_id_ausente"))
        .when(F.col("_ocorrencia") > 1, F.lit("item_id_duplicado"))
    )
    marcado = marcado.withColumn("motivo_quarentena", motivo)
    unicos = marcado.where(F.col("motivo_quarentena").isNull()).drop(
        "_ocorrencia", "motivo_quarentena"
    )
    duplicados = marcado.where(F.col("motivo_quarentena").isNotNull()).select(
        "_linha", "motivo_quarentena"
    )
    return unicos, duplicados


def padronizar(df):
    """Limpeza, tipagem e padronização. Remove os dados pessoais (LGPD)."""
    uf_chave = chave("estado")
    uf = F.coalesce(mapear(uf_chave, UF_POR_NOME), F.upper(uf_chave))
    uf = F.when(uf.isin(list(REGIAO_POR_UF)), uf)

    cidade_chave = chave("cidade")
    mapa_cidades = {
        nome.lower().translate(str.maketrans(ACENTOS, SEM_ACENTO)): nome
        for nome in CIDADES
    }

    pagamento = chave("forma_pagamento")
    forma_pagamento = (
        F.when(pagamento.contains("pix"), "pix")
        .when(pagamento.contains("boleto"), "boleto")
        .when(pagamento.contains("debito"), "cartao_debito")
        .when(pagamento.contains("credito"), "cartao_credito")
    )

    cd = F.upper(texto_limpo("centro_distribuicao"))

    return df.select(
        "_linha",
        F.upper(texto_limpo("item_id")).alias("item_id"),
        F.upper(texto_limpo("pedido_id")).alias("pedido_id"),
        F.upper(texto_limpo("cliente_id")).alias("cliente_id"),
        mapear(chave("cliente_segmento"), SEGMENTOS).alias("cliente_segmento"),
        data_normalizada("cliente_data_cadastro").alias("cliente_data_cadastro"),
        data_normalizada("data_pedido").alias("data_pedido"),
        uf.alias("uf"),
        F.coalesce(
            mapear(cidade_chave, mapa_cidades), F.initcap(texto_limpo("cidade"))
        ).alias("cidade"),
        mapear(F.regexp_replace(chave("canal"), r"\s+", "_"), CANAIS).alias("canal"),
        mapear(chave("categoria"), CATEGORIAS).alias("categoria"),
        F.upper(texto_limpo("sku")).alias("sku"),
        texto_limpo("produto").alias("produto"),
        texto_limpo("marca").alias("marca"),
        texto_limpo("fornecedor").alias("fornecedor"),
        numero_decimal("custo_unitario").alias("custo_unitario"),
        numero_decimal("preco_unitario").alias("preco_unitario_informado"),
        numero_inteiro("quantidade").alias("quantidade"),
        numero_decimal("desconto_pct").alias("desconto_pct_informado"),
        numero_decimal("valor_total").alias("valor_total_informado"),
        forma_pagamento.alias("forma_pagamento"),
        numero_inteiro("parcelas").alias("parcelas_informadas"),
        mapear(chave("status_pedido"), STATUS).alias("status_pedido"),
        mapear(chave("transportadora"), TRANSPORTADORAS).alias("transportadora"),
        F.when(cd.rlike(r"^CD-[A-Z-]+$"), cd).alias("centro_distribuicao_informado"),
        numero_inteiro("prazo_estimado_dias").alias("prazo_estimado_dias"),
        numero_inteiro("prazo_real_dias").alias("prazo_real_informado"),
        data_normalizada("data_entrega").alias("data_entrega_informada"),
        numero_inteiro("nota_avaliacao").alias("nota_informada"),
        F.regexp_replace(texto_limpo("comentario"), r"\s+", " ").alias("comentario"),
    )
    # cliente_nome, cliente_email e cliente_cpf não são selecionados: dados
    # pessoais não seguem para a silver (minimização — LGPD).


def completar(df):
    """Preenche nulos a partir de fontes consistentes da própria base."""
    # Atributos do produto são determinados pelo SKU. Para categoria, produto,
    # marca e fornecedor vale o valor mais frequente do SKU (corrige variações de
    # caixa/digitação e completa nulos); o custo só é completado quando ausente.
    for coluna, sku_prevalece in [
        ("categoria", True),
        ("produto", True),
        ("marca", True),
        ("fornecedor", True),
        ("custo_unitario", False),
    ]:
        ref = f"_{coluna}_sku"
        ordem = [F.col(ref), F.col(coluna)] if sku_prevalece else [F.col(coluna), F.col(ref)]
        df = (
            df.join(valor_mais_frequente(df, "sku", coluna, ref), on="sku", how="left")
            .withColumn(coluna, F.coalesce(*ordem))
            .drop(ref)
        )

    # Data do pedido ausente/ inválida: usa a data dos outros itens do pedido.
    ref_data = valor_mais_frequente(df, "pedido_id", "data_pedido", "_data_pedido_ref")
    df = (
        df.join(ref_data, on="pedido_id", how="left")
        .withColumn("data_pedido", F.coalesce("data_pedido", "_data_pedido_ref"))
        .drop("_data_pedido_ref")
    )

    # Segmento ausente: segmento mais frequente do mesmo cliente.
    ref_seg = valor_mais_frequente(df, "cliente_id", "cliente_segmento", "_seg_ref")
    df = (
        df.join(ref_seg, on="cliente_id", how="left")
        .withColumn(
            "cliente_segmento",
            F.coalesce("cliente_segmento", "_seg_ref", F.lit("nao_informado")),
        )
        .drop("_seg_ref")
    )
    return df


def derivar(df):
    """Recalcula campos derivados (valores, logística, nota) com regras únicas."""
    q = F.col("quantidade")
    p_inf = F.col("preco_unitario_informado")
    d_inf = F.col("desconto_pct_informado")
    vt_inf = F.col("valor_total_informado")

    # Preço ausente: reconstruído a partir de valor_total / (qtd * (1 - desconto)).
    preco = F.coalesce(
        p_inf,
        F.when(
            (vt_inf > 0) & (q > 0) & d_inf.between(0, 99),
            F.round(vt_inf / (q * (1 - d_inf / 100)), 2),
        ),
    )
    # Desconto ausente: reconstruído a partir de valor_total / (preço * qtd).
    desconto = F.coalesce(
        d_inf,
        F.when(
            (vt_inf > 0) & (p_inf > 0) & (q > 0),
            F.round((1 - vt_inf / (p_inf * q)) * 100, 0),
        ),
    )
    df = df.withColumn("preco_unitario", preco).withColumn("desconto_pct", desconto)

    # valor_total é sempre recalculado (o informado diverge em várias linhas).
    valor_total = F.round(
        F.col("preco_unitario") * q * (1 - F.col("desconto_pct") / 100), 2
    )
    df = df.withColumn("valor_total", valor_total).withColumn(
        "valor_total_divergente",
        vt_inf.isNull() | (F.abs(vt_inf - F.col("valor_total")) > 0.02),
    )
    df = df.withColumn(
        "margem_bruta",
        F.round(F.col("valor_total") - F.col("custo_unitario") * q, 2),
    )

    # Parcelas: só cartão de crédito parcela; demais formas = 1.
    df = df.withColumn(
        "parcelas",
        F.when(F.col("forma_pagamento") != "cartao_credito", F.lit(1)).otherwise(
            F.when(F.col("parcelas_informadas").between(1, 24), F.col("parcelas_informadas"))
        ),
    )

    # Região e centro de distribuição (CD ausente = CD da região de destino).
    df = df.withColumn("regiao", mapear(F.col("uf"), REGIAO_POR_UF)).withColumn(
        "centro_distribuicao",
        F.coalesce(
            F.col("centro_distribuicao_informado"),
            mapear(F.col("regiao"), CD_POR_REGIAO),
        ),
    )

    # Logística. Pedido cancelado não tem entrega nem atraso.
    teve_entrega = F.col("status_pedido").isin("entregue", "devolvido")
    prazo_real = F.coalesce(
        F.when(F.col("prazo_real_informado") >= 0, F.col("prazo_real_informado")),
        F.datediff("data_entrega_informada", "data_pedido"),
    )
    df = df.withColumn("prazo_real_dias", F.when(teve_entrega, prazo_real))
    df = df.withColumn(
        "data_entrega",
        F.when(
            teve_entrega,
            F.coalesce(
                F.col("data_entrega_informada"),
                F.expr("date_add(data_pedido, prazo_real_dias)"),
            ),
        ),
    )
    # atraso = max(prazo_real - prazo_estimado, 0); o atraso_dias informado é
    # descartado (tinha nulos e valores negativos incoerentes).
    # (greatest ignora nulos, por isso o when: sem prazo real -> atraso null.)
    diferenca = F.col("prazo_real_dias") - F.col("prazo_estimado_dias")
    df = df.withColumn(
        "atraso_dias", F.when(diferenca.isNotNull(), F.greatest(diferenca, F.lit(0)))
    ).withColumn("entregue_com_atraso", F.col("atraso_dias") > 0)

    # Nota só vale de 1 a 5 (99, 10, 0 e -1 viram null).
    df = df.withColumn(
        "nota_avaliacao",
        F.when(F.col("nota_informada").between(1, 5), F.col("nota_informada")),
    )
    df = df.withColumn("ano_mes", F.date_format("data_pedido", "yyyy-MM"))
    return df


def motivos_invalidade(df):
    """Concatena (separados por ';') todos os motivos que impedem a linha de
    entrar na silver. String vazia = linha válida."""
    regras = [
        (F.col("pedido_id").isNull(), "pedido_id_ausente"),
        (F.col("data_pedido").isNull(), "data_pedido_invalida"),
        (F.col("quantidade").isNull() | (F.col("quantidade") <= 0), "quantidade_invalida"),
        (F.col("preco_unitario").isNull() | (F.col("preco_unitario") <= 0), "preco_invalido"),
        (
            F.col("desconto_pct").isNull() | ~F.col("desconto_pct").between(0, 99),
            "desconto_invalido",
        ),
        (F.col("uf").isNull(), "uf_invalida"),
        (F.col("canal").isNull(), "canal_invalido"),
        (F.col("categoria").isNull(), "categoria_invalida"),
        (F.col("status_pedido").isNull(), "status_invalido"),
        (F.col("prazo_estimado_dias").isNull(), "prazo_estimado_ausente"),
        (F.col("data_entrega") < F.col("data_pedido"), "entrega_antes_do_pedido"),
    ]
    return F.concat_ws(";", *[F.when(cond, F.lit(nome)) for cond, nome in regras])


COLUNAS_SILVER = [
    "item_id", "pedido_id", "cliente_id", "cliente_segmento",
    "cliente_data_cadastro", "data_pedido", "uf", "regiao", "cidade", "canal",
    "categoria", "sku", "produto", "marca", "fornecedor", "custo_unitario",
    "preco_unitario", "quantidade", "desconto_pct", "valor_total",
    "valor_total_divergente", "margem_bruta", "forma_pagamento", "parcelas",
    "status_pedido", "transportadora", "centro_distribuicao",
    "prazo_estimado_dias", "prazo_real_dias", "data_entrega", "atraso_dias",
    "entregue_com_atraso", "nota_avaliacao", "comentario", "data_processamento",
    "ano_mes",
]


def construir_silver(raw):
    """Retorna (silver, quarentena). A quarentena guarda as colunas originais
    (texto bruto, sem os dados pessoais) e o motivo de cada linha."""
    unicos, duplicados = separar_duplicados(raw)
    tratado = derivar(completar(padronizar(unicos)))
    tratado = tratado.withColumn("motivo_quarentena", motivos_invalidade(tratado))
    tratado = tratado.withColumn("data_processamento", F.current_timestamp())

    silver = tratado.where(F.col("motivo_quarentena") == "").select(*COLUNAS_SILVER)

    motivos = tratado.where(F.col("motivo_quarentena") != "").select(
        "_linha", "motivo_quarentena"
    ).unionByName(duplicados)
    quarentena = (
        raw.join(motivos, on="_linha", how="inner")
        .drop(*COLUNAS_PII)
        .withColumn("data_processamento", F.current_timestamp())
        .drop("_linha")
    )
    return silver, quarentena


def construir_gold(silver):
    """Tabelas de negócio. Retorna um dicionário {nome_tabela: DataFrame}."""
    # 1 linha por pedido. A categoria principal é a do item de maior valor.
    janela_item = Window.partitionBy("pedido_id").orderBy(
        F.desc("valor_total"), F.asc("item_id")
    )
    categoria_principal = (
        silver.withColumn("_r", F.row_number().over(janela_item))
        .where(F.col("_r") == 1)
        .select("pedido_id", F.col("categoria").alias("categoria_principal"))
    )
    pedidos = (
        silver.groupBy("pedido_id")
        .agg(
            F.first("cliente_id", ignorenulls=True).alias("cliente_id"),
            F.first("cliente_segmento", ignorenulls=True).alias("cliente_segmento"),
            F.min("data_pedido").alias("data_pedido"),
            F.first("ano_mes", ignorenulls=True).alias("ano_mes"),
            F.first("uf", ignorenulls=True).alias("uf"),
            F.first("regiao", ignorenulls=True).alias("regiao"),
            F.first("cidade", ignorenulls=True).alias("cidade"),
            F.first("canal", ignorenulls=True).alias("canal"),
            F.first("forma_pagamento", ignorenulls=True).alias("forma_pagamento"),
            F.max("parcelas").alias("parcelas"),
            F.first("status_pedido", ignorenulls=True).alias("status_pedido"),
            F.first("transportadora", ignorenulls=True).alias("transportadora"),
            F.first("centro_distribuicao", ignorenulls=True).alias("centro_distribuicao"),
            F.count("*").alias("qtd_itens"),
            F.sum("quantidade").alias("qtd_unidades"),
            F.round(F.sum("valor_total"), 2).alias("valor_pedido"),
            F.round(F.sum("margem_bruta"), 2).alias("margem_pedido"),
            F.round(F.avg("desconto_pct"), 2).alias("desconto_medio_pct"),
            F.max("prazo_estimado_dias").alias("prazo_estimado_dias"),
            F.max("prazo_real_dias").alias("prazo_real_dias"),
            F.max("atraso_dias").alias("atraso_dias"),
            F.round(F.avg("nota_avaliacao"), 2).alias("nota_media"),
        )
        .join(categoria_principal, on="pedido_id", how="left")
        .withColumn("mes", F.month("data_pedido"))
        .withColumn("alta_temporada", F.col("mes").isin(11, 12))
        .withColumn(
            "entregue_com_atraso",
            F.when(F.col("prazo_real_dias").isNotNull(), F.col("atraso_dias") > 0),
        )
    )

    # Base logística: pedidos que tiveram entrega (entregues ou devolvidos).
    entregues = pedidos.where(F.col("prazo_real_dias").isNotNull())
    atrasado = F.col("entregue_com_atraso").cast("double")

    entregas_uf_transportadora = (
        entregues.groupBy("regiao", "uf", "transportadora")
        .agg(
            F.count("*").alias("pedidos_entregues"),
            F.round(F.avg(atrasado) * 100, 2).alias("pct_atraso"),
            F.round(F.avg("prazo_estimado_dias"), 2).alias("prazo_estimado_medio"),
            F.round(F.avg("prazo_real_dias"), 2).alias("prazo_real_medio"),
            F.round(
                F.avg(F.when(F.col("atraso_dias") > 0, F.col("atraso_dias"))), 2
            ).alias("atraso_medio_quando_atrasa"),
            F.round(F.avg("nota_media"), 2).alias("nota_media"),
        )
        .orderBy(F.desc("pct_atraso"))
    )

    faixa = (
        F.when(F.col("atraso_dias") == 0, "0_no_prazo")
        .when(F.col("atraso_dias") <= 3, "1_atraso_1a3_dias")
        .when(F.col("atraso_dias") <= 7, "2_atraso_4a7_dias")
        .otherwise("3_atraso_8mais_dias")
    )
    avaliados = entregues.where(F.col("nota_media").isNotNull())
    nota_por_faixa_atraso = (
        avaliados.withColumn("faixa_atraso", faixa)
        .groupBy("faixa_atraso")
        .agg(
            F.count("*").alias("pedidos_avaliados"),
            F.round(F.avg("nota_media"), 2).alias("nota_media"),
            F.round(F.avg((F.col("nota_media") <= 2).cast("double")) * 100, 2).alias(
                "pct_nota_baixa"
            ),
            F.round(F.avg((F.col("nota_media") >= 4).cast("double")) * 100, 2).alias(
                "pct_nota_alta"
            ),
        )
        .orderBy("faixa_atraso")
    )

    status = F.col("status_pedido")
    cancelamentos_categoria_canal = (
        silver.groupBy("categoria", "canal")
        .agg(
            F.count("*").alias("itens"),
            F.round(F.avg((status == "cancelado").cast("double")) * 100, 2).alias(
                "pct_cancelado"
            ),
            F.round(F.avg((status == "devolvido").cast("double")) * 100, 2).alias(
                "pct_devolvido"
            ),
            F.round(
                F.sum(F.when(status.isin("cancelado", "devolvido"), F.col("valor_total"))),
                2,
            ).alias("valor_perdido"),
            F.round(F.sum("valor_total"), 2).alias("valor_total"),
        )
        .orderBy("categoria", "canal")
    )

    vendas_mensais = (
        pedidos.groupBy("ano_mes")
        .agg(
            F.count("*").alias("pedidos"),
            F.sum("qtd_itens").alias("itens"),
            F.round(
                F.sum(F.when(F.col("status_pedido") == "entregue", F.col("valor_pedido"))),
                2,
            ).alias("receita_entregue"),
            F.round(F.avg("valor_pedido"), 2).alias("ticket_medio"),
            F.round(F.avg((F.col("status_pedido") == "cancelado").cast("double")) * 100, 2).alias(
                "pct_cancelado"
            ),
            F.round(F.avg(atrasado) * 100, 2).alias("pct_atraso"),
            F.round(F.avg("prazo_real_dias"), 2).alias("prazo_real_medio"),
            F.round(F.avg("nota_media"), 2).alias("nota_media"),
        )
        .orderBy("ano_mes")
    )

    return {
        "gold_pedidos_entrega": pedidos,
        "gold_entregas_uf_transportadora": entregas_uf_transportadora,
        "gold_nota_por_faixa_atraso": nota_por_faixa_atraso,
        "gold_cancelamentos_categoria_canal": cancelamentos_categoria_canal,
        "gold_vendas_mensais": vendas_mensais,
    }


def executar(spark, raw_path, silver_path, gold_path, quarentena_path):
    """Roda o pipeline completo e grava as três camadas em Parquet."""
    # Datas inválidas viram null (em vez de erro) e casts inválidos também.
    spark.conf.set("spark.sql.legacy.timeParserPolicy", "CORRECTED")
    spark.conf.set("spark.sql.ansi.enabled", "false")

    raw = ler_raw(spark, raw_path).cache()
    silver, quarentena = construir_silver(raw)
    silver = silver.cache()

    silver_path = silver_path.rstrip("/")
    gold_path = gold_path.rstrip("/")
    quarentena_path = quarentena_path.rstrip("/")

    (
        silver.repartition("ano_mes")
        .write.mode("overwrite")
        .partitionBy("ano_mes")
        .parquet(f"{silver_path}/silver_itens_pedido")
    )
    quarentena.coalesce(1).write.mode("overwrite").parquet(
        f"{quarentena_path}/quarentena_itens"
    )
    for nome, tabela in construir_gold(silver).items():
        tabela.coalesce(1).write.mode("overwrite").parquet(f"{gold_path}/{nome}")

    # Resumo no log do driver (CloudWatch /aws-glue/jobs/output).
    total_raw = raw.count()
    total_silver = silver.count()
    total_quarentena = quarentena.count()
    print("=== Resumo do ETL MercadoFacil ===")
    print(f"linhas_raw,{total_raw}")
    print(f"linhas_silver,{total_silver}")
    print(f"linhas_quarentena,{total_quarentena}")
    for linha in (
        quarentena.withColumn("motivo", F.explode(F.split("motivo_quarentena", ";")))
        .groupBy("motivo")
        .count()
        .orderBy(F.desc("count"))
        .collect()
    ):
        print(f"quarentena_motivo,{linha['motivo']},{linha['count']}")
    return {"raw": total_raw, "silver": total_silver, "quarentena": total_quarentena}


def main():
    if getResolvedOptions is not None:
        args = getResolvedOptions(sys.argv, ["JOB_NAME"] + ARGUMENTOS)
        sc = SparkContext()
        glue = GlueContext(sc)
        spark = glue.spark_session
        job = Job(glue)
        job.init(args["JOB_NAME"], args)
        executar(spark, *(args[a] for a in ARGUMENTOS))
        job.commit()
    else:
        parser = argparse.ArgumentParser(description="ETL MercadoFacil (execucao local)")
        for nome in ARGUMENTOS:
            parser.add_argument(f"--{nome}", required=True)
        args = vars(parser.parse_args())
        spark = (
            SparkSession.builder.master("local[*]")
            .appName("etl-mercadofacil-local")
            .getOrCreate()
        )
        executar(spark, *(args[a] for a in ARGUMENTOS))
        spark.stop()


if __name__ == "__main__":
    main()
