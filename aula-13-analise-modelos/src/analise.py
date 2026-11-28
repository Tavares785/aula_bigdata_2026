"""
Aula 13 - Analise e Construcao de Modelos em Larga Escala
Projeto MercadoFacil: risco de atraso na entrega e impacto do atraso na nota.

Entrada: a tabela gold `gold_pedidos_entrega` gerada pelo ETL da Aula 12
(1 linha por pedido, Parquet em s3://<bucket>/gold/gold_pedidos_entrega/).

O que a analise faz (Spark SQL + Spark MLlib):
  1. Descritiva: taxa de atraso por regiao, transportadora e temporada,
     nota media por faixa de atraso e correlacao atraso x nota.
  2. Modelo: regressao logistica (MLlib) que estima o RISCO DE ATRASO de um
     pedido com informacoes conhecidas na hora da compra (regiao/UF,
     transportadora, canal, categoria principal, forma de pagamento,
     segmento do cliente, prazo estimado, itens, valor, desconto e alta
     temporada). Como so ~22% dos pedidos atrasam, as classes sao
     balanceadas por peso (weightCol) para o modelo nao "chutar" sempre
     "no prazo". Avaliacao em teste (80/20, seed 42): AUC, acuracia contra a
     taxa base, precisao e recall da classe "atrasado".

Execucao (local ou apontando para o S3, com pyspark instalado):
    python src/analise.py --GOLD_PATH /tmp/mf/gold
    python src/analise.py --GOLD_PATH s3://<bucket>/gold --SAIDA resultados.json
"""
import argparse
import json

SEMENTE = 42

CATEGORICAS = [
    "regiao",
    "uf",
    "transportadora",
    "canal",
    "categoria_principal",
    "forma_pagamento",
    "cliente_segmento",
]
NUMERICAS = [
    "prazo_estimado_dias",
    "qtd_itens",
    "valor_pedido",
    "desconto_medio_pct",
    "alta_temporada_num",
]
# Colunas que so existem DEPOIS da entrega nao entram no modelo (vazamento):
# prazo_real_dias, atraso_dias, entregue_com_atraso e nota_media.

FAIXAS_ATRASO = [
    (0, 0, "0_no_prazo"),
    (1, 3, "1_atraso_1a3_dias"),
    (4, 7, "2_atraso_4a7_dias"),
    (8, None, "3_atraso_8mais_dias"),
]


def _linhas(df):
    """Converte um DataFrame Spark pequeno em lista de dicionarios."""
    return [linha.asDict() for linha in df.collect()]


def _taxa_atraso_por(df, coluna):
    from pyspark.sql import functions as F

    return _linhas(
        df.groupBy(coluna)
        .agg(
            F.count("*").alias("pedidos"),
            F.round(F.avg("label") * 100, 2).alias("pct_atraso"),
        )
        .orderBy(F.desc("pct_atraso"))
    )


def _nomes_das_features(df, coluna):
    """Le os nomes das posicoes do vetor a partir dos metadados do
    VectorAssembler (ex.: 'regiao_ohe_Nordeste' -> 'regiao=Nordeste')."""
    attrs = df.schema[coluna].metadata["ml_attr"]["attrs"]
    nomes = {}
    for grupo in attrs.values():
        for attr in grupo:
            nome = attr["name"]
            for cat in CATEGORICAS:
                prefixo = f"{cat}_ohe_"
                if nome.startswith(prefixo):
                    nome = f"{cat}={nome[len(prefixo):]}"
            nomes[attr["idx"]] = nome.replace("alta_temporada_num", "alta_temporada")
    return [nomes[i] for i in sorted(nomes)]


def build_model_or_analysis(preprocessed_data):
    """
    Recebe o DataFrame Spark da tabela `gold_pedidos_entrega` e retorna um
    dicionario com o modelo MLlib treinado, as metricas de teste, o peso de
    cada fator e as tabelas da analise descritiva.
    """
    from pyspark.ml import Pipeline
    from pyspark.ml.classification import LogisticRegression
    from pyspark.ml.evaluation import (
        BinaryClassificationEvaluator,
        MulticlassClassificationEvaluator,
    )
    from pyspark.ml.feature import (
        OneHotEncoder,
        StandardScaler,
        StringIndexer,
        VectorAssembler,
    )
    from pyspark.sql import functions as F

    # Somente pedidos que tiveram entrega (entregues ou devolvidos) tem atraso.
    entregues = (
        preprocessed_data.where(
            F.col("prazo_real_dias").isNotNull() & F.col("atraso_dias").isNotNull()
        )
        .withColumn("label", (F.col("atraso_dias") > 0).cast("double"))
        .withColumn("alta_temporada_num", F.col("alta_temporada").cast("double"))
        .fillna("nao_informado", subset=CATEGORICAS)
        .dropna(subset=NUMERICAS)
        .cache()
    )
    total = entregues.count()
    if total == 0:
        raise ValueError("Nenhum pedido entregue/devolvido na base informada.")

    # ---------------- 1. Analise descritiva ----------------
    faixa = None
    for minimo, maximo, nome in FAIXAS_ATRASO:
        cond = F.col("atraso_dias") >= minimo
        if maximo is not None:
            cond = cond & (F.col("atraso_dias") <= maximo)
        faixa = F.when(cond, nome) if faixa is None else faixa.when(cond, nome)
    avaliados = entregues.where(F.col("nota_media").isNotNull())
    nota_por_faixa = _linhas(
        avaliados.withColumn("faixa_atraso", faixa)
        .groupBy("faixa_atraso")
        .agg(
            F.count("*").alias("pedidos"),
            F.round(F.avg("nota_media"), 2).alias("nota_media"),
            F.round(F.avg((F.col("nota_media") <= 2).cast("double")) * 100, 2).alias(
                "pct_nota_baixa"
            ),
        )
        .orderBy("faixa_atraso")
    )
    correlacao = avaliados.stat.corr("atraso_dias", "nota_media")

    descritiva = {
        "pedidos_com_entrega": total,
        "pct_atraso_geral": round(entregues.agg(F.avg("label")).first()[0] * 100, 2),
        "taxa_atraso_por_regiao": _taxa_atraso_por(entregues, "regiao"),
        "taxa_atraso_por_transportadora": _taxa_atraso_por(entregues, "transportadora"),
        "taxa_atraso_por_temporada": _taxa_atraso_por(entregues, "alta_temporada"),
        "nota_por_faixa_atraso": nota_por_faixa,
        "correlacao_atraso_nota": round(correlacao, 4),
    }

    # ---------------- 2. Modelo de risco de atraso ----------------
    treino, teste = entregues.randomSplit([0.8, 0.2], seed=SEMENTE)
    taxa_pos = treino.agg(F.avg("label")).first()[0]
    treino = treino.withColumn(
        "peso",
        F.when(F.col("label") == 1.0, 0.5 / taxa_pos).otherwise(0.5 / (1 - taxa_pos)),
    )

    indexadores = [
        StringIndexer(inputCol=c, outputCol=f"{c}_idx", handleInvalid="keep")
        for c in CATEGORICAS
    ]
    codificador = OneHotEncoder(
        inputCols=[f"{c}_idx" for c in CATEGORICAS],
        outputCols=[f"{c}_ohe" for c in CATEGORICAS],
        handleInvalid="keep",
    )
    montador = VectorAssembler(
        inputCols=[f"{c}_ohe" for c in CATEGORICAS] + NUMERICAS,
        outputCol="features_brutas",
    )
    # Padroniza para que os coeficientes sejam comparaveis entre si.
    escalonador = StandardScaler(
        inputCol="features_brutas", outputCol="features", withMean=False, withStd=True
    )
    regressao = LogisticRegression(
        featuresCol="features",
        labelCol="label",
        weightCol="peso",
        maxIter=100,
        regParam=0.01,
    )
    modelo = Pipeline(
        stages=indexadores + [codificador, montador, escalonador, regressao]
    ).fit(treino)

    previsoes = modelo.transform(teste).cache()
    auc = BinaryClassificationEvaluator(
        labelCol="label", rawPredictionCol="rawPrediction", metricName="areaUnderROC"
    ).evaluate(previsoes)
    acuracia = MulticlassClassificationEvaluator(
        labelCol="label", predictionCol="prediction", metricName="accuracy"
    ).evaluate(previsoes)

    matriz = previsoes.agg(
        F.sum(((F.col("label") == 1) & (F.col("prediction") == 1)).cast("int")).alias("vp"),
        F.sum(((F.col("label") == 0) & (F.col("prediction") == 1)).cast("int")).alias("fp"),
        F.sum(((F.col("label") == 1) & (F.col("prediction") == 0)).cast("int")).alias("fn"),
        F.sum(((F.col("label") == 0) & (F.col("prediction") == 0)).cast("int")).alias("vn"),
    ).first().asDict()
    matriz = {k: int(v or 0) for k, v in matriz.items()}
    n_teste = sum(matriz.values())
    positivos_teste = matriz["vp"] + matriz["fn"]

    metricas = {
        "auc": round(auc, 4),
        "acuracia": round(acuracia, 4),
        "acuracia_taxa_base": round(1 - positivos_teste / n_teste, 4) if n_teste else None,
        "precisao_atraso": round(matriz["vp"] / (matriz["vp"] + matriz["fp"]), 4)
        if (matriz["vp"] + matriz["fp"])
        else None,
        "recall_atraso": round(matriz["vp"] / positivos_teste, 4)
        if positivos_teste
        else None,
        "matriz_confusao": matriz,
        "n_treino": treino.count(),
        "n_teste": n_teste,
    }

    nomes = _nomes_das_features(previsoes, "features_brutas")
    coeficientes = modelo.stages[-1].coefficients.toArray().tolist()
    fatores = sorted(
        ({"fator": n, "coeficiente": round(c, 4)} for n, c in zip(nomes, coeficientes)),
        key=lambda f: f["coeficiente"],
        reverse=True,
    )

    return {
        "modelo": modelo,
        "metricas": metricas,
        "fatores": fatores,
        "descritiva": descritiva,
    }


def summarize_results(analysis_output):
    """
    Recebe o dicionario de `build_model_or_analysis` e devolve um resumo
    serializavel (sem o objeto do modelo) com as metricas, os fatores que
    mais aumentam/diminuem o risco de atraso, as tabelas descritivas e um
    texto pronto para o relatorio.
    """
    metricas = analysis_output["metricas"]
    fatores = analysis_output["fatores"]
    descritiva = analysis_output["descritiva"]

    aumentam = [f for f in fatores if f["coeficiente"] > 0][:5]
    diminuem = sorted(
        (f for f in fatores if f["coeficiente"] < 0), key=lambda f: f["coeficiente"]
    )[:5]

    faixas = {f["faixa_atraso"]: f for f in descritiva["nota_por_faixa_atraso"]}
    no_prazo = faixas.get("0_no_prazo")
    mais_atrasado = faixas.get("3_atraso_8mais_dias")

    linhas = [
        "=== MercadoFacil - risco de atraso e impacto na nota ===",
        (
            f"Pedidos com entrega analisados: {descritiva['pedidos_com_entrega']} "
            f"(atraso em {descritiva['pct_atraso_geral']}%)"
        ),
        (
            f"Modelo (regressao logistica MLlib, teste com {metricas['n_teste']} pedidos): "
            f"AUC={metricas['auc']} | acuracia={metricas['acuracia']} "
            f"(taxa base {metricas['acuracia_taxa_base']}) | "
            f"precisao atraso={metricas['precisao_atraso']} | "
            f"recall atraso={metricas['recall_atraso']}"
        ),
        "Fatores que mais AUMENTAM o risco: "
        + ", ".join(f"{f['fator']} ({f['coeficiente']:+})" for f in aumentam),
        "Fatores que mais DIMINUEM o risco: "
        + ", ".join(f"{f['fator']} ({f['coeficiente']:+})" for f in diminuem),
        "Atraso por regiao: "
        + ", ".join(
            f"{r['regiao']} {r['pct_atraso']}%" for r in descritiva["taxa_atraso_por_regiao"]
        ),
        f"Correlacao atraso x nota: {descritiva['correlacao_atraso_nota']}",
    ]
    if no_prazo and mais_atrasado:
        linhas.append(
            f"Nota media: {no_prazo['nota_media']} no prazo vs "
            f"{mais_atrasado['nota_media']} com 8+ dias de atraso "
            f"({mais_atrasado['pct_nota_baixa']}% de notas 1-2)"
        )

    return {
        "metricas": metricas,
        "fatores_que_aumentam_risco": aumentam,
        "fatores_que_diminuem_risco": diminuem,
        "taxa_atraso_por_regiao": descritiva["taxa_atraso_por_regiao"],
        "taxa_atraso_por_transportadora": descritiva["taxa_atraso_por_transportadora"],
        "taxa_atraso_por_temporada": descritiva["taxa_atraso_por_temporada"],
        "nota_por_faixa_atraso": descritiva["nota_por_faixa_atraso"],
        "correlacao_atraso_nota": descritiva["correlacao_atraso_nota"],
        "texto": "\n".join(linhas),
    }


def main():
    from pyspark.sql import SparkSession

    parser = argparse.ArgumentParser(description="Analise/modelo MercadoFacil (Aula 13)")
    parser.add_argument("--GOLD_PATH", required=True, help="pasta gold (local ou s3://)")
    parser.add_argument("--SAIDA", help="arquivo JSON para salvar o resumo")
    args = parser.parse_args()

    spark = SparkSession.builder.appName("analise-mercadofacil").getOrCreate()
    pedidos = spark.read.parquet(f"{args.GOLD_PATH.rstrip('/')}/gold_pedidos_entrega")
    resumo = summarize_results(build_model_or_analysis(pedidos))
    print(resumo["texto"])
    if args.SAIDA:
        with open(args.SAIDA, "w", encoding="utf-8") as f:
            json.dump(resumo, f, ensure_ascii=False, indent=2, default=str)
    spark.stop()


if __name__ == "__main__":
    main()
