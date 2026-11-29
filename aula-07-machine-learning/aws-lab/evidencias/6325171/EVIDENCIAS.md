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

## Evidências pendentes no AWS Academy

- Identidade ativa do Learner Lab e `terraform apply` concluído.
- Glue Job em estado `SUCCEEDED`, com `JobRunId`.
- Métricas e amostra de previsões gravadas no S3, consultadas com `ver_resultado.sh`.
- Infraestrutura encerrada com `terraform destroy`.
