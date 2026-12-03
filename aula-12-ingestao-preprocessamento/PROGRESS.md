# Checkpoint de Progresso - Aula 12: Ingestão e Pré-processamento

> Preencha cada seção, substituindo `<PREENCHER>`. Não remova os
> títulos (`##`).

## O que foi feito nesta etapa

Construímos o pipeline medalhão da MercadoFácil como código:

- **Terraform** (`aws-lab/infra/`): bucket S3 privado criado via AWS CLI
  (`terraform_data` + `local-exec`, com destroy que esvazia o bucket), upload
  do CSV para `raw/` e do script para `scripts/`, um Glue Catalog Database, um
  Glue Job `glueetl` 4.0 com a LabRole, um Glue Crawler com um `s3_target` por
  tabela, um workgroup do Athena e 6 outputs. Provider fixado em 5.31.0.
  `terraform fmt -check` e `terraform validate` passam.
- **ETL PySpark** (`aws-lab/job/etl_mercadofacil.py`): raw (CSV intocado) →
  silver (Parquet particionado por mês, tipado, padronizado, deduplicado com
  `dropDuplicates` + `row_number`, sem PII) e quarentena (com
  `motivo_quarentena`) → gold com 4 tabelas: `atraso_logistica`,
  `atraso_nota`, `problemas_categoria_canal` e `vendas_diarias`.
- **Regras** documentadas em `aws-lab/REGRAS_SILVER.md` (22 problemas e as
  regras aplicadas).
- **Scripts**: `run_pipeline.sh` (limpa as saídas, roda o job até SUCCEEDED,
  roda o crawler e lista as tabelas) e `consultas_athena.sql`.

Pendente: executar no Learner Lab (`apply` → job → crawler → Athena →
`destroy`) e anexar os prints.

## Ferramentas efetivamente usadas

- **Terraform**: provisiona e destrói toda a infra de forma reproduzível.
- **Amazon S3**: data lake com as camadas raw, silver, gold e quarentena.
- **AWS Glue Job (PySpark/Spark SQL)**: ETL distribuído raw → silver → gold.
- **Glue Crawler + Data Catalog**: cataloga as tabelas Parquet geradas.
- **Amazon Athena**: consultas SQL sobre a silver e a gold.
- **AWS CLI**: criação do bucket e uploads (contorna a SCP do Learner Lab).

## Dificuldades encontradas

- **Permissões do Learner Lab**: o recurso de bucket do provider lê a
  configuração de Object Lock, que a SCP nega. Resolvemos criando o bucket via
  AWS CLI e fixando o provider em 5.31.0. Também não é possível criar roles
  IAM, então usamos a LabRole.
- **Qualidade dos dados**: datas em 3 formatos e "ontem", moeda com "R$" e
  vírgula, status em PT/EN, categorias truncadas, nulos escritos de 5 formas,
  notas fora de 1–5, quantidades negativas e duplicados. Cada caso virou uma
  regra explícita ou quarentena com motivo.
- **Arquivos pequenos**: o `partitionBy` herdava as 200 partições de shuffle
  e gerava centenas de Parquets minúsculos. Resolvemos com
  `repartition("mes")` e `spark.sql.shuffle.partitions = 8`.
- **Colisão de nomes no crawler**: silver e quarentena gerariam a mesma
  tabela `pedidos`. A pasta da quarentena passou a se chamar
  `pedidos_quarentena`.

## Próxima etapa (Aula 13)

A partir da silver/gold, treinar com Spark MLlib um modelo que preveja no
momento da compra se o item vai atrasar (Regressão Logística x Random Forest,
comparados com um baseline), usando região, transportadora, CD, categoria,
canal, prazo estimado e sazonalidade. Também vamos analisar a importância das
features e a taxa de atraso por grupo.
