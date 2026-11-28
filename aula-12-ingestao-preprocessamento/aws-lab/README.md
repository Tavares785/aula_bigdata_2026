# aws-lab — pipeline MercadoFácil (raw → silver → gold)

```
S3 raw/ (CSV) -> Glue Job (PySpark) -> S3 silver/ + gold/ + quarentena/ (Parquet)
                                        -> Glue Crawler/Catalog -> Athena
```

| Pasta/arquivo | Conteúdo |
|---|---|
| `infra/` | Terraform: bucket (AWS CLI), uploads, Glue database, Glue Job, Crawler, outputs |
| `job/etl_mercadofacil.py` | ETL PySpark (raw → silver + quarentena → gold) |
| `scripts/` | `run_job.sh`, `rodar_crawler.sh`, `consultar_athena.sh` |
| `REGRAS_SILVER.md` | Problemas encontrados no raw e a regra aplicada em cada um |

## Execução no AWS Academy Learner Lab

Pré-requisitos: Terraform >= 1.5, AWS CLI v2 e as credenciais do Learner Lab
exportadas (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`).

```bash
cd aws-lab/infra
cp terraform.tfvars.example terraform.tfvars
# edite labrole_arn (aws iam get-role --role-name LabRole --query Role.Arn --output text)
# e bucket_nome (globalmente único)
terraform init && terraform fmt -check && terraform validate
terraform apply                      # print: "Apply complete!" + outputs

cd ../scripts
./run_job.sh                         # print: estado SUCCEEDED + JobRunId
./rodar_crawler.sh                   # cria as tabelas no Glue Data Catalog
./consultar_athena.sh                # print: consultas na gold

cd ../infra
terraform destroy                    # print: "Destroy complete!"
```

Mascare credenciais e o ID da conta nos prints. O resumo do job (linhas raw,
silver, quarentena e motivos) aparece no CloudWatch, grupo `/aws-glue/jobs/output`.

## Teste local do ETL (opcional, sem AWS)

Com Java 11/17 e `pip install pyspark==3.3.2` (mesma versão do Spark do Glue 4.0):

```bash
cd aws-lab/job
python etl_mercadofacil.py --RAW_PATH ../../data/pedidos_mercadofacil.csv \
  --SILVER_PATH /tmp/mf/silver --GOLD_PATH /tmp/mf/gold --QUARENTENA_PATH /tmp/mf/quarentena
```
