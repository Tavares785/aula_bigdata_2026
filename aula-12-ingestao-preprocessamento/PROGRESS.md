# Checkpoint de Progresso - Aula 12: Ingestão e Pré-processamento

## O que foi feito nesta etapa

Pipeline MercadoFácil provisionado por Terraform e executado como Glue Job
em arquitetura medalhão: o CSV bruto (10.000 linhas) vai do S3 `raw/` para
um job PySpark que produz `silver/` (Parquet particionado por data, com
limpeza documentada em `aws-lab/REGRAS_SILVER.md`, quarentena com motivo e
remoção de dados pessoais) e `gold/` com três tabelas de negócio
(`fat_entregas`, `fat_problemas`, `fat_atraso_nota`). O Glue Crawler
cataloga silver/gold no banco `mercadofacil_aula12` para consulta no
Athena. Pendente: registrar nesta seção os prints do apply/job SUCCEEDED/
Athena/destroy (execução real no Learner Lab) e ajustar workers do job se
necessário.

## Ferramentas efetivamente usadas

Terraform (provider aws 5.31.0) para bucket S3 criado via AWS CLI
(`terraform_data` + `local-exec`), upload do CSV e do script, Glue Catalog
Database, Glue Job (`glueetl`, Glue 4.0, LabRole) e Glue Crawler com
s3_target; PySpark para o ETL (dedupe, parsing de datas/moeda,
padronização de categorias, quarentena); Athena para consulta às tabelas
catalogadas; GitHub Actions para a checagem estrutural (pytest + terraform
fmt/validate).

## Dificuldades encontradas

O maior trabalho foi a qualidade do raw: 200 duplicatas de pedido+item,
quatro formatos de data (ISO, dd/MM/yyyy, ISO com timestamp, 17 ilegíveis),
valores monetários misturando `R$ 1.234,56` e ponto decimal, 34 grafias de
categoria, 44 grafias de estado e notas fora do intervalo 1–5 — resolvidos
com funções de normalização (dicionários por prefixo, coalesce de datas e
conversão de moeda) e uma área de quarentena com motivo em vez de descarte
silencioso. Também exigiu atenção o Learner Lab: credenciais que expiram
(reexportar de AWS Details), uso da LabRole por ARN (roles IAM próprias são
bloqueadas) e bucket criado via CLI, não pelo recurso `aws_s3_bucket`.

## Próxima etapa (Aula 13)

Partir das tabelas gold para a análise: quantificar onde e com quem as
entregas mais atrasam (região/transportadora), o efeito do atraso na nota
de avaliação e as categorias/canais com mais cancelamento e devolução,
deixando pronto o insumo dos dashboards da Aula 14.
