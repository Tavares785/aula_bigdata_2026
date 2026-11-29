# Checkpoint de Progresso - Aula 12: Ingestão e Pré-processamento

## O que foi feito nesta etapa

O [ETL](aws-lab/job/etl.py) lê o CSV bruto da MercadoFácil, tipa e normaliza os itens, envia linhas rejeitadas para a quarentena e grava a silver e duas tabelas gold em Parquet. A gold cobre logística mensal e experiência por faixa de atraso. A execução no AWS Academy concluiu o provisionamento, o Glue Job, o Crawler, as consultas no Athena e o encerramento. As capturas e saídas estão na [pasta de evidências](aws-lab/evidencias/README.md).

A execução local com PySpark 3.5.1 preservou a contagem das **10.000 linhas** de entrada. A silver recebeu **9.508 itens** e a quarentena registrou **492 ocorrências**, incluindo 200 cópias duplicadas. Os 292 restantes falharam em pelo menos uma validação da silver.

Para reproduzir a partir desta pasta, com Java e PySpark disponíveis:

```bash
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=8 \
  aws-lab/job/etl.py --input data/pedidos_mercadofacil.csv --output /tmp/mercadofacil-aula12
```

A saída termina com `itens_silver=9508 ocorrencias_quarentena=492`. As 11 verificações locais da aula passaram, assim como `terraform fmt -check` e `terraform validate`.

## Ferramentas efetivamente usadas

PySpark é usado para ler, validar e transformar o CSV. O Terraform descreve um bucket S3 gerenciado via AWS CLI, um Glue Job com a LabRole existente, um Crawler para a gold e um workgroup do Athena com resultados gravados no bucket do laboratório. As [consultas](aws-lab/scripts/consultas.sql) cobrem a taxa de atraso por região e a experiência por faixa.

## Dificuldades encontradas

O CSV mistura formatos de data e moeda, variações de nomes e siglas, duplicatas e valores inválidos. A [documentação da silver](aws-lab/REGRAS_SILVER.md) descreve a normalização e os critérios para recuperar ou isolar registros. A perda de informação também foi tratada nos indicadores. Itens sem prazo conhecido ficam fora do denominador da taxa de atraso.

## Próxima etapa (Aula 13)

Usar os Parquets gold para comparar regiões, meses e faixas de atraso. A análise deve ponderar as taxas pelos volumes subjacentes e mostrar quantos itens sustentam cada resultado.
