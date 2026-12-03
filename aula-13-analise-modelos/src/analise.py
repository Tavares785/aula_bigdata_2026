"""
Aula 13 - Analise e Construcao de Modelos em Larga Escala
Projeto MercadoFacil - RA 6325300

Pergunta: e possivel prever, NO MOMENTO DA COMPRA, se um item vai atrasar?
Se sim, a empresa pode ajustar o prazo prometido ou trocar a transportadora
antes de o atraso virar nota baixa (Aula 12: nota cai de ~4,4 para ~1,2
quando o atraso passa de 8 dias).

Entrada: camada silver da Aula 12 (s3://BUCKET/silver/pedidos/, Parquet),
ou qualquer DataFrame com as mesmas colunas (ex.: o CSV tratado da Aula 14).

Modelo (Spark MLlib):
  - rotulo: atrasado = atraso_dias > 0 (so itens entregues/devolvidos);
  - features conhecidas na hora da compra: regiao, estado, transportadora,
    centro_distribuicao, categoria, canal, forma_pagamento, mes, pico
    (nov/dez), dia da semana, prazo_estimado_dias, quantidade, valor_total,
    desconto_pct;
  - comparacao: baseline (classe majoritaria) x Regressao Logistica x
    Random Forest, split 70/30 estratificado com seed fixa;
  - metricas: AUC-ROC, AUC-PR, acuracia, precisao/recall da classe "atrasou";
  - explicabilidade: importancia das features no Random Forest e taxa de
    atraso por grupo (analise descritiva que acompanha o modelo).

Uso local (precisa de Java + pyspark):
    python src/analise.py --dados caminho/para/silver_ou_csv
"""
import sys

CATEGORICAS = [
    "regiao", "estado", "transportadora", "centro_distribuicao",
    "categoria", "canal", "forma_pagamento",
]
NUMERICAS = [
    "prazo_estimado_dias", "quantidade", "valor_total", "desconto_pct",
    "mes_num", "pico_fim_de_ano", "dia_semana",
]
SEED = 42


def _carregar(spark, caminho):
    """Le Parquet (silver da Aula 12) ou CSV (base tratada da Aula 14)."""
    if caminho.endswith(".csv"):
        return spark.read.option("header", True).option("inferSchema", True).csv(caminho)
    return spark.read.parquet(caminho)


def _preparar(df):
    from pyspark.sql import functions as F

    base = df.filter(
        F.col("status_pedido").isin("entregue", "devolvido") & F.col("atraso_dias").isNotNull()
    )
    for c in CATEGORICAS:
        base = base.withColumn(c, F.coalesce(F.col(c).cast("string"), F.lit("desconhecido")))
    base = (
        base.withColumn("label", (F.col("atraso_dias") > 0).cast("double"))
        .withColumn("mes_num", F.month("data_pedido").cast("double"))
        .withColumn("pico_fim_de_ano", F.when(F.month("data_pedido") >= 11, 1.0).otherwise(0.0))
        .withColumn("dia_semana", F.dayofweek("data_pedido").cast("double"))
    )
    for c in ["prazo_estimado_dias", "quantidade", "valor_total", "desconto_pct"]:
        base = base.withColumn(c, F.coalesce(F.col(c).cast("double"), F.lit(0.0)))
    return base


def _pipeline(estimador):
    from pyspark.ml import Pipeline
    from pyspark.ml.feature import OneHotEncoder, StringIndexer, VectorAssembler

    indexers = [
        StringIndexer(inputCol=c, outputCol=f"{c}_idx", handleInvalid="keep") for c in CATEGORICAS
    ]
    encoder = OneHotEncoder(
        inputCols=[f"{c}_idx" for c in CATEGORICAS],
        outputCols=[f"{c}_ohe" for c in CATEGORICAS],
        handleInvalid="keep",
    )
    assembler = VectorAssembler(
        inputCols=[f"{c}_ohe" for c in CATEGORICAS] + NUMERICAS, outputCol="features"
    )
    return Pipeline(stages=indexers + [encoder, assembler, estimador])


def _metricas(previsoes):
    from pyspark.ml.evaluation import BinaryClassificationEvaluator, MulticlassClassificationEvaluator
    from pyspark.sql import functions as F

    auc = BinaryClassificationEvaluator(metricName="areaUnderROC").evaluate(previsoes)
    aupr = BinaryClassificationEvaluator(metricName="areaUnderPR").evaluate(previsoes)
    acc = MulticlassClassificationEvaluator(metricName="accuracy").evaluate(previsoes)
    m = previsoes.agg(
        F.sum(F.when((F.col("prediction") == 1) & (F.col("label") == 1), 1).otherwise(0)).alias("tp"),
        F.sum(F.when((F.col("prediction") == 1) & (F.col("label") == 0), 1).otherwise(0)).alias("fp"),
        F.sum(F.when((F.col("prediction") == 0) & (F.col("label") == 1), 1).otherwise(0)).alias("fn"),
    ).first()
    precisao = m.tp / (m.tp + m.fp) if (m.tp + m.fp) else 0.0
    recall = m.tp / (m.tp + m.fn) if (m.tp + m.fn) else 0.0
    return {
        "auc_roc": round(auc, 4),
        "auc_pr": round(aupr, 4),
        "acuracia": round(acc, 4),
        "precisao_atraso": round(precisao, 4),
        "recall_atraso": round(recall, 4),
    }


def _nomes_features(modelo_pipeline, previsoes):
    """Nome legivel de cada posicao do vetor de features (OHE + numericas)."""
    attrs = previsoes.schema["features"].metadata.get("ml_attr", {}).get("attrs", {})
    nomes = {}
    for grupo in attrs.values():
        for a in grupo:
            nomes[a["idx"]] = a["name"]
    return [nomes.get(i, f"f{i}") for i in range(len(nomes))]


def build_model_or_analysis(preprocessed_data):
    """
    Treina e compara modelos de previsao de atraso com Spark MLlib.

    `preprocessed_data` pode ser:
      - um DataFrame Spark com as colunas da silver (Aula 12), ou
      - um caminho (str) para a silver em Parquet ou para o CSV tratado.

    Retorna um dicionario com os modelos, as metricas de cada um, a
    importancia das features e a taxa de atraso por grupo.
    """
    from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    if isinstance(preprocessed_data, str):
        spark = SparkSession.builder.appName("aula13-mercadofacil").getOrCreate()
        preprocessed_data = _carregar(spark, preprocessed_data)

    dados = _preparar(preprocessed_data).cache()

    # split estratificado (mesma proporcao de atrasados em treino e teste)
    fracoes = {0.0: 0.7, 1.0: 0.7}
    treino = dados.sampleBy("label", fracoes, seed=SEED).cache()
    teste = dados.join(treino.select("item_id"), on="item_id", how="left_anti").cache()

    taxa_treino = treino.agg(F.avg("label")).first()[0]

    # baseline: sempre "nao atrasa" (classe majoritaria)
    baseline_acc = 1.0 - teste.agg(F.avg("label")).first()[0]

    # Regressao Logistica com peso de classe (o atraso e a classe minoritaria)
    peso = F.when(F.col("label") == 1.0, (1 - taxa_treino) / taxa_treino).otherwise(1.0)
    treino_pesado = treino.withColumn("peso", peso)

    lr = LogisticRegression(labelCol="label", weightCol="peso", maxIter=50, regParam=0.01)
    modelo_lr = _pipeline(lr).fit(treino_pesado)
    prev_lr = modelo_lr.transform(teste)

    rf = RandomForestClassifier(
        labelCol="label", weightCol="peso", numTrees=100, maxDepth=8, seed=SEED
    )
    modelo_rf = _pipeline(rf).fit(treino_pesado)
    prev_rf = modelo_rf.transform(teste)

    nomes = _nomes_features(modelo_rf, prev_rf)
    importancias = sorted(
        zip(nomes, modelo_rf.stages[-1].featureImportances.toArray()),
        key=lambda x: -x[1],
    )

    taxa_por_grupo = {}
    for grupo in ["regiao", "transportadora", "pico_fim_de_ano", "categoria"]:
        linhas = (
            dados.groupBy(grupo)
            .agg(F.count("*").alias("itens"), F.round(100 * F.avg("label"), 1).alias("pct_atraso"))
            .orderBy(F.desc("pct_atraso"))
            .collect()
        )
        taxa_por_grupo[grupo] = [(r[grupo], r["itens"], r["pct_atraso"]) for r in linhas]

    return {
        "n_treino": treino.count(),
        "n_teste": teste.count(),
        "taxa_atraso_treino": round(taxa_treino, 4),
        "baseline_acuracia": round(baseline_acc, 4),
        "metricas": {
            "regressao_logistica": _metricas(prev_lr),
            "random_forest": _metricas(prev_rf),
        },
        "importancia_features": [(n, round(float(v), 4)) for n, v in importancias[:10]],
        "taxa_atraso_por_grupo": taxa_por_grupo,
        "modelos": {"regressao_logistica": modelo_lr, "random_forest": modelo_rf},
    }


def summarize_results(analysis_output):
    """
    Resume a saida de `build_model_or_analysis` em um dicionario legivel
    (sem os objetos de modelo) + um texto curto com os principais achados.
    """
    metricas = analysis_output["metricas"]
    melhor = max(metricas, key=lambda nome: metricas[nome]["auc_roc"])
    top3 = [nome for nome, _ in analysis_output["importancia_features"][:3]]

    regioes = analysis_output["taxa_atraso_por_grupo"].get("regiao", [])
    pior_regiao = regioes[0] if regioes else None

    texto = [
        f"Itens avaliados: {analysis_output['n_treino']} treino / {analysis_output['n_teste']} teste "
        f"(taxa de atraso no treino: {100 * analysis_output['taxa_atraso_treino']:.1f}%).",
        f"Baseline (sempre 'nao atrasa'): acuracia {analysis_output['baseline_acuracia']:.3f}.",
    ]
    for nome, m in metricas.items():
        texto.append(
            f"{nome}: AUC-ROC {m['auc_roc']:.3f} | AUC-PR {m['auc_pr']:.3f} | "
            f"acuracia {m['acuracia']:.3f} | precisao {m['precisao_atraso']:.3f} | "
            f"recall {m['recall_atraso']:.3f}"
        )
    texto.append(f"Melhor modelo (AUC-ROC): {melhor}.")
    texto.append(f"Features mais importantes (Random Forest): {', '.join(top3)}.")
    if pior_regiao:
        texto.append(
            f"Regiao com mais atraso: {pior_regiao[0]} ({pior_regiao[2]}% de {pior_regiao[1]} itens)."
        )

    return {
        "melhor_modelo": melhor,
        "metricas": metricas,
        "baseline_acuracia": analysis_output["baseline_acuracia"],
        "importancia_features": analysis_output["importancia_features"],
        "taxa_atraso_por_grupo": analysis_output["taxa_atraso_por_grupo"],
        "texto": "\n".join(texto),
    }


if __name__ == "__main__":
    import argparse
    import json

    from pyspark.sql import SparkSession

    parser = argparse.ArgumentParser(description="Modelo de previsao de atraso - MercadoFacil")
    parser.add_argument("--dados", required=True, help="silver (Parquet) ou CSV tratado")
    args = parser.parse_args(sys.argv[1:])

    spark = SparkSession.builder.master("local[*]").appName("aula13-mercadofacil").getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    resumo = summarize_results(build_model_or_analysis(_carregar(spark, args.dados)))
    print(resumo["texto"])
    print(json.dumps({k: v for k, v in resumo.items() if k != "texto"}, ensure_ascii=False, indent=2))
