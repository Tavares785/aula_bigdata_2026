# Evidências da Aula 07

**Nicolas de Jesus Silva · RA 6325171**

## Validação local

O lab em `src/ml_pipeline.py` passou nos cinco testes com Spark 3.5.1 e Java 17. Executei também as funções do job Glue com o CSV didático `aws-lab/data/churn.csv` no Spark local. A divisão de treino e teste usou pesos 70/30 e semente 42. Das 40 linhas, 22 foram para treino e 18 para teste.

| Métrica | Resultado local |
| --- | ---: |
| Acurácia | 1,00 |
| Área sob a curva ROC | 1,00 |
| Classe 0 prevista corretamente | 11 de 11 |
| Classe 1 prevista corretamente | 7 de 7 |

O modelo acertou as duas classes nessa amostra sintética e pequena. Para estimar desempenho fora do exercício, seria preciso validar com uma amostra independente e representativa.

## Execução no AWS Academy

O job do Glue 4.0 terminou com estado `SUCCEEDED`. O S3 retornou **acurácia 1,00** e **AUC-ROC 1,00** na amostra didática. A amostra de previsão mostra o rótulo de referência, a classe prevista e a probabilidade. As métricas descrevem somente o conjunto de teste deste exercício.

| Etapa | Evidência visual | Saída do terminal |
| --- | --- | --- |
| Identidade AWS com conta mascarada | [PNG](00-identidade.png) | [TXT](00-identidade.txt) |
| Provisionamento | [PNG](01-apply.png) | [TXT](01-apply.txt) |
| Glue com JobRunId | [PNG](02-glue.png) | [TXT](02-glue.txt) |
| Métricas lidas do S3 | [PNG](03-metricas.png) | [TXT](03-metricas.txt) |
| Amostra de previsões | [PNG](04-previsoes.png) | [TXT](04-previsoes.txt) |
| Encerramento e verificação do bucket | [PNG](05-destroy.png) | [TXT](05-destroy.txt) |
