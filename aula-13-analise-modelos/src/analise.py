# -*- coding: utf-8 -*-
"""
Aula 13 - Analise e Construcao de Modelos (MercadoFacil)

Analise descritiva do atraso (por UF, transportadora e centro de
distribuicao; atraso x nota; sazonalidade mensal) + modelo de risco de
atraso em Spark MLlib (Regressao Logistica com pesos de classe e Random
Forest para importancias de feature).

Base: silver reconstruida localmente a partir do CSV raw aplicando as
mesmas regras do ETL da Aula 12 (`aws-lab/job/etl_mercadofacil.py` /
`REGRAS_SILVER.md`): tipagem de datas/valores, padronizacao de status e
pagamento, pseudonimizacao de PII, dedup por (pedido_id, item_id) e
quarentena para linhas invalidas.

Decisoes de desenho (anti-vazamento e honestidade metrica):
- `prazo_real_dias`, `data_entrega` e `atraso_dias` NAO entram como
  features do modelo: o rotulo e derivado do atraso, e incluir o prazo
  real entregaria a resposta (leakage).
- Apenas pedidos com status `entregue` e prazo conhecido entram no
  modelo (cancelado/devolvido nunca tiveram entrega).
- Metrica: AUC-ROC, pois a base e desbalanceada (~23% de atrasos).
- Agregacao por pedido (maximo do atraso conhecido entre itens) para
  evitar dupla contagem; contagens por grupo usam denominadores
  explicitos.
"""

from pyspark.ml import Pipeline
from pyspark.ml.classification import (
    LogisticRegression,
    RandomForestClassifier,
)
from pyspark.ml.evaluation import BinaryClassificationEvaluator
from pyspark.ml.feature import StringIndexer, VectorAssembler
from pyspark.sql import Window, functions as F


CAT_FEATURES = [
    "estado",
    "canal",
    "categoria",
    "transportadora",
    "centro_distribuicao",
    "forma_pagamento",
]
NUM_FEATURES = ["parcelas", "desconto_pct", "log_preco", "quantidade", "mes"]
LABEL = "atrasou"

# a silver da Aula 12 mantem estado misturando sigla e nome por extenso
# (regra original: apenas uppercase) e centro_distribuicao com variantes
# invalidas; a analise canonicaliza no momento do recorte, sem alterar o
# ETL da Aula 12
ESTADO_FULL_TO_UF = {
    "AMAZONAS": "AM",
    "BAHIA": "BA",
    "CEARÁ": "CE",
    "DISTRITO FEDERAL": "DF",
    "MINAS GERAIS": "MG",
    "PARÁ": "PA",
    "PARANÁ": "PR",
    "PERNAMBUCO": "PE",
    "RIO DE JANEIRO": "RJ",
    "RIO GRANDE DO SUL": "RS",
    "SÃO PAULO": "SP",
}
CD_INVALID = {"", "-", "N/A", "NULL"}


def _normalize_dims(silver):
    uf = F.upper(F.trim(F.col("estado")))
    estado_uf = uf
    for full, sigla in ESTADO_FULL_TO_UF.items():
        estado_uf = F.when(uf == full, F.lit(sigla)).otherwise(estado_uf)
    cd = F.upper(F.trim(F.col("centro_distribuicao")))
    return silver.withColumn(
        "estado", estado_uf
    ).withColumn(
        "centro_distribuicao",
        F.when(cd.isin(CD_INVALID) | cd.isNull(), F.lit("DESCONHECIDO")).otherwise(cd),
    )


def build_model_or_analysis(preprocessed_data):
    """
    Executa a analise descritiva + treina o modelo de risco de atraso.

    `preprocessed_data`: DataFrame silver da MercadoFacil (nivel de item,
    mesmas colunas do ETL da Aula 12). Retorna um dict com os
    DataFrames/agregados descritivos e as metricas do modelo.
    """
    # normaliza nomes: silver da Aula 12 usa sufixo _v nos campos padronizados
    ren = {
        "estado_v": "estado",
        "canal_v": "canal",
        "categoria_v": "categoria",
        "transportadora_v": "transportadora",
        "centro_distribuicao_v": "centro_distribuicao",
        "forma_pagamento_v": "forma_pagamento",
    }
    silver = preprocessed_data
    for old, new in ren.items():
        if old in silver.columns:
            silver = silver.withColumnRenamed(old, new)

    silver = _normalize_dims(silver)

    fato = _fato_por_item(silver)
    descritivos = {
        "geral": _resumo_geral(fato),
        "estado": _taxa_por(fato, "estado"),
        "transportadora": _taxa_por(fato, "transportadora"),
        "centro_distribuicao": _taxa_por(fato, "centro_distribuicao"),
        "atraso_nota": _atraso_vs_nota(fato),
        "sazonalidade": _sazonalidade(fato),
    }

    pedidos = _pedidos_para_modelo(silver)
    modelo = _treina_modelo_risco(pedidos)

    return {"descritivos": descritivos, "modelo": modelo, "fato": fato}


def _materialize(df):
    """Coleta o agregado no driver como lista de dicts (dados pequenos)."""
    return [r.asDict() for r in df.orderBy(df.columns[0]).collect()]


def summarize_results(analysis_output):
    """
    Produz um resumo legivel (dict serializavel em JSON) dos resultados:
    indicadores descritivos com denominadores (materializados como listas
    de dicts) e metricas do modelo.
    """
    desc = analysis_output["descritivos"]
    mdl = analysis_output["modelo"]

    resumo = {
        "geral": desc["geral"],
        "atraso_por_estado": _materialize(desc["estado"]),
        "atraso_por_transportadora": _materialize(desc["transportadora"]),
        "atraso_por_centro_distribuicao": _materialize(desc["centro_distribuicao"]),
        "atraso_vs_nota": _materialize(desc["atraso_nota"]),
        "sazonalidade": _materialize(desc["sazonalidade"]),
        "modelo": mdl,
    }
    return resumo


# ---------------------------------------------------------------------------
# base por item e agregados descritivos
# ---------------------------------------------------------------------------
def _fato_por_item(silver):
    return silver.withColumn(
        "mes", F.month(F.col("data_pedido"))
    )


def _resumo_geral(fato):
    total_itens = fato.count()
    pedidos_distintos = fato.select("pedido_id").distinct().count()
    mens = fato.filter(F.col("prazo_real_v").isNotNull() & (F.col("status_v") == "entregue"))
    n_mens = mens.count()
    pedidos_mens = (
        mens.groupBy("pedido_id")
        .agg(F.max("atraso_dias_v").alias("atraso_max"))
    )
    n_ped = pedidos_mens.count()
    atrasados = pedidos_mens.filter(F.col("atraso_max") > 0).count()
    atraso_medio = pedidos_mens.select(F.round(F.avg("atraso_max"), 4).alias("a")).collect()[0]["a"]
    nota_atrasado = (
        pedidos_mens.join(_nota_por_pedido(fato), "pedido_id")
        .filter(F.col("atraso_max") > 0)
        .agg(F.round(F.avg("nota"), 4).alias("n"))
        .collect()[0]["n"]
    )
    nota_pontual = (
        pedidos_mens.join(_nota_por_pedido(fato), "pedido_id")
        .filter(F.col("atraso_max") == 0)
        .agg(F.round(F.avg("nota"), 4).alias("n"))
        .collect()[0]["n"]
    )
    receita = fato.agg(F.round(F.sum("valor_total_v"), 2).alias("r")).collect()[0]["r"]
    return {
        "itens_silver": total_itens,
        "pedidos_distintos": pedidos_distintos,
        "pedidos_com_prazo_conhecido": n_ped,
        "pedidos_atrasados": atrasados,
        "taxa_atraso_pedidos": round(atrasados / n_ped, 4) if n_ped else None,
        "atraso_medio_dias": atraso_medio,
        "nota_media_atrasados": nota_atrasado,
        "nota_media_no_prazo": nota_pontual,
        "receita_total_itens": receita,
        "definicao": (
            "pedidos mensuraveis = status entregue com prazo_real conhecido; "
            "taxa_atraso usa denominador explicito (pedidos mensuraveis)"
        ),
    }


def _nota_por_pedido(fato):
    return (
        fato.groupBy("pedido_id")
        .agg(F.avg("nota_avaliacao_v").alias("nota"))
    )


def _taxa_por(fato, dim):
    ped = (
        fato.filter(F.col("prazo_real_v").isNotNull() & (F.col("status_v") == "entregue"))
        .groupBy(dim, "pedido_id")
        .agg(F.max("atraso_dias_v").alias("atraso_max"))
    )
    return (
        ped.groupBy(dim)
        .agg(
            F.count(F.lit(1)).alias("pedidos_mensuraveis"),
            F.sum(F.when(F.col("atraso_max") > 0, 1).otherwise(0)).alias("atrasados"),
            F.round(F.avg("atraso_max"), 2).alias("atraso_medio_dias"),
        )
        .withColumn("taxa_atraso", F.round(F.col("atrasados") / F.col("pedidos_mensuraveis"), 4))
        .orderBy(F.desc("taxa_atraso"))
    )


def _atraso_vs_nota(fato):
    faixa = (
        F.when(F.col("prazo_real_v").isNull(), "sem_entrega")
        .when(F.col("atraso_dias_v") == 0, "no_prazo")
        .when(F.col("atraso_dias_v") <= 5, "1_5_dias")
        .when(F.col("atraso_dias_v") <= 10, "6_10_dias")
        .otherwise("mais_10_dias")
    )
    return (
        fato.groupBy(faixa.alias("faixa_atraso"))
        .agg(
            F.count(F.lit(1)).alias("itens"),
            F.round(F.avg("nota_avaliacao_v"), 2).alias("nota_media_itens"),
        )
        .orderBy("faixa_atraso")
    )


def _sazonalidade(fato):
    return (
        fato.groupBy("mes")
        .agg(
            F.countDistinct("pedido_id").alias("pedidos"),
            F.round(F.sum("valor_total_v"), 2).alias("receita"),
            F.sum(F.when(F.col("status_v").isin("cancelado", "devolvido"), 1).otherwise(0)).alias("cancel_dev"),
            F.round(F.avg("atraso_dias_v"), 2).alias("atraso_medio_dias"),
        )
        .orderBy("mes")
    )


# ---------------------------------------------------------------------------
# modelo de risco de atraso (Spark MLlib)
# ---------------------------------------------------------------------------
def _pedidos_para_modelo(silver):
    entregue = silver.filter(F.col("status_v") == "entregue")
    ped = (
        entregue.groupBy("pedido_id")
        .agg(
            F.max("atraso_dias_v").alias("atraso_max"),
            F.max(F.col("prazo_estimado_v")).alias("prazo_estimado"),
            F.first("estado", ignorenulls=True).alias("estado"),
            F.first("canal", ignorenulls=True).alias("canal"),
            F.first("categoria", ignorenulls=True).alias("categoria"),
            F.first("transportadora", ignorenulls=True).alias("transportadora"),
            F.first("centro_distribuicao", ignorenulls=True).alias("centro_distribuicao"),
            F.first("forma_pagamento", ignorenulls=True).alias("forma_pagamento"),
            F.max("parcelas_v").alias("parcelas"),
            F.max("desconto_pct_v").alias("desconto_pct"),
            F.max(F.log1p(F.col("preco_unitario_v"))).alias("log_preco"),
            F.max("quantidade_v").alias("quantidade"),
            F.max(F.month(F.col("data_pedido"))).alias("mes"),
        )
        .filter(F.col("atraso_max").isNotNull())
        .withColumn(LABEL, F.when(F.col("atraso_max") > 0, 1.0).otherwise(0.0))
        .drop("atraso_max")
    )
    for c in NUM_FEATURES:
        ped = ped.withColumn(c, F.coalesce(F.col(c), F.lit(0.0)).cast("double"))
    for c in CAT_FEATURES:
        ped = ped.withColumn(c, F.coalesce(F.col(c), F.lit("desconhecido")))
    return ped


def _pesos_de_classe(df, label=LABEL):
    """Peso balanceado por classe: total / (2 * n_classe)."""
    stats = df.groupBy(label).count().collect()
    total = sum(r["count"] for r in stats)
    por_classe = {r[label]: r["count"] for r in stats}
    expr = F.lit(1.0)
    for classe, n in reversed(list(por_classe.items())):
        expr = F.when(F.col(label) == classe, F.lit(total / (2.0 * n))).otherwise(expr)
    return expr.alias("classe_weight")


def _treina_modelo_risco(pedidos):
    train, test = pedidos.randomSplit([0.8, 0.2], seed=42)

    idx = [
        StringIndexer(inputCol=c, outputCol=f"{c}_idx", handleInvalid="keep")
        for c in CAT_FEATURES
    ]
    assembler = VectorAssembler(
        inputCols=[f"{c}_idx" for c in CAT_FEATURES] + NUM_FEATURES,
        outputCol="features",
    )

    train_w = train.withColumn("classe_weight", _pesos_de_classe(train))

    lr = LogisticRegression(
        labelCol=LABEL, featuresCol="features",
        weightCol="classe_weight", maxIter=50,
    )
    rf = RandomForestClassifier(
        labelCol=LABEL, featuresCol="features", weightCol="classe_weight",
        numTrees=60, maxDepth=6, seed=42,
    )

    evaluator = BinaryClassificationEvaluator(labelCol=LABEL, rawPredictionCol="rawPrediction", metricName="areaUnderROC")

    pipe_lr = Pipeline(stages=idx + [assembler, lr])
    pipe_rf = Pipeline(stages=idx + [assembler, rf])

    # CV 5-fold manual (o avgMetrics do CrossValidator agrega por paramMap,
    # escondendo os AUCs por fold; aqui os folds sao computados explicitamente)
    folds_df = train_w.withColumn(
        "_fold",
        F.pmod(F.row_number().over(Window.orderBy("pedido_id")) - 1, F.lit(5)),
    ).cache()
    aucs = []
    for k in range(5):
        cv_train = folds_df.filter(F.col("_fold") != k)
        cv_test = folds_df.filter(F.col("_fold") == k)
        fold_model = pipe_lr.fit(cv_train)
        aucs.append(evaluator.evaluate(fold_model.transform(cv_test)))
    auc_lr_mean = sum(aucs) / len(aucs)
    auc_lr_std = (sum((a - auc_lr_mean) ** 2 for a in aucs) / len(aucs)) ** 0.5
    folds_df.unpersist()

    rf_model = pipe_rf.fit(train_w)
    rf_test_pred = rf_model.transform(test)
    auc_rf = evaluator.evaluate(rf_test_pred)

    # metricas ricas no conjunto de teste (padrao comparavel entre grupos):
    # AUC-PR, precisao, recall, F1 e lift nos 20% de maior risco
    pr_eval = BinaryClassificationEvaluator(labelCol=LABEL, rawPredictionCol="probability", metricName="areaUnderPR")
    auc_pr_rf = pr_eval.evaluate(rf_test_pred)
    tp = rf_test_pred.filter((F.col("prediction") == 1.0) & (F.col(LABEL) == 1.0)).count()
    fp = rf_test_pred.filter((F.col("prediction") == 1.0) & (F.col(LABEL) == 0.0)).count()
    fn = rf_test_pred.filter((F.col("prediction") == 0.0) & (F.col(LABEL) == 1.0)).count()
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    base_rate = rf_test_pred.agg(F.avg(LABEL).alias("b")).collect()[0]["b"]
    top20 = (
        rf_test_pred.withColumn("p", F.udf(lambda vec: float(vec[1]), "double")(F.col("probability")))
        .orderBy(F.desc("p"))
        .limit(max(1, int(rf_test_pred.count() * 0.2)))
    )
    top20_rate = top20.agg(F.avg(LABEL).alias("r")).collect()[0]["r"]
    lift20 = (top20_rate / base_rate) if base_rate else None

    rf_stage = rf_model.stages[-1]
    names = assembler.getInputCols()
    importances = sorted(zip(names, [float(i) for i in rf_stage.featureImportances.toArray()]), key=lambda t: -t[1])[:8]

    n_train = train_w.count()
    n_test = test.count()
    return {
        "algoritmos": "Regressao Logistica (pesos de classe, CV 5-fold) + Random Forest",
        "n_pedidos_modelo": n_train + n_test,
        "n_train": n_train,
        "n_test": n_test,
        "auc_lr_cv_mean": round(auc_lr_mean, 4),
        "auc_lr_cv_std": round(auc_lr_std, 4),
        "auc_rf_test": round(auc_rf, 4),
        "auc_pr_rf_test": round(auc_pr_rf, 4),
        "precision_rf_test": round(precision, 4),
        "recall_rf_test": round(recall, 4),
        "f1_rf_test": round(f1, 4),
        "taxa_base_teste": round(base_rate, 4) if base_rate is not None else None,
        "taxa_atraso_top20pct_risco": round(top20_rate, 4) if top20_rate is not None else None,
        "lift_top20pct": round(lift20, 4) if lift20 else None,
        "feature_importances_rf": [
            {"feature": n, "importance": round(v, 4)} for n, v in importances
        ],
        "nota": (
            "features restritas a informacoes conhecidas na compra "
            "(sem prazo_real_dias/data_entrega/atraso); metricas ricas no "
            "conjunto de teste (20% holdout)"
        ),
    }
