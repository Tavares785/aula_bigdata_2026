# Evidências — Aula 12 (Ingestão e Pré-processamento • pipeline MercadoFácil)

- **Nome:** Eloísa
- **RA:** 2325096
- **Branch:** aula-12-2325096
- **Data:** 2026-11-28
- **Ambiente:** AWS Academy Learner Lab (us-east-1), executado pelo Git Bash no Windows.

Nenhuma credencial aparece nos prints. O nome do bucket não contém o ID da conta.

---

## 1. `terraform apply` concluído

**Onde:** `cd aws-lab/infra && terraform init && terraform apply`

O próprio Terraform cria o bucket (via AWS CLI), envia o CSV bruto para `raw/` e
o ETL para `scripts/`, e cria o database do Glue, o Glue Job e o Crawler.

```text
terraform_data.uploads (local-exec): upload: ..\data\pedidos_mercadofacil.csv to s3://mercadofacil-pipeline-2325096-20261128/raw/pedidos_mercadofacil.csv
terraform_data.uploads (local-exec): upload: ..\job\etl_mercadofacil.py to s3://mercadofacil-pipeline-2325096-20261128/scripts/etl_mercadofacil.py
terraform_data.uploads: Creation complete after 6s [id=86533901-fc12-4fd4-33bb-9e5c163ba7b1]
aws_glue_job.etl: Creation complete after 1s [id=mercadofacil-etl-medalhao]
aws_glue_crawler.camadas: Creation complete after 1s [id=mercadofacil-crawler-camadas]

Apply complete! Resources: 5 added, 0 changed, 0 destroyed.
```

![terraform apply](01-apply.png)

---

## 2. Glue Job `SUCCEEDED` (com o JobRunId)

**Onde:** `cd aws-lab/scripts && ./run_job.sh`

```text
estado: RUNNING
estado: SUCCEEDED
Job concluido com SUCESSO (JobRunId jr_85b6185cb8fedcc9ac8656491f59438769dde13e46da2d3d80e62a59c6537031).
Próximo passo: ./rodar_crawler.sh
```

![glue job succeeded](02-job-success.png)

Depois do job, `./rodar_crawler.sh` catalogou as 7 tabelas no database
`mercadofacil_db`: `silver_itens_pedido`, `quarentena_itens`,
`gold_pedidos_entrega`, `gold_entregas_uf_transportadora`,
`gold_nota_por_faixa_atraso`, `gold_cancelamentos_categoria_canal` e
`gold_vendas_mensais`.

---

## 3. Consulta no Athena (gold)

**Onde:** `cd aws-lab/scripts && ./consultar_athena.sh`

Conferência das camadas: `SELECT count(*) FROM silver_itens_pedido` → **9.620**
itens na silver; as outras 380 das 10.000 linhas do raw foram para
`quarentena_itens` (200 delas por `item_id_duplicado` e 140 por
`quantidade_invalida`, além de linhas com data, preço ou desconto inválidos).

Trecho de uma das consultas na gold:

```text
=== SELECT faixa_atraso, pedidos_avaliados, nota_media, pct_nota_baixa FROM gold_nota_por_faixa_atraso ORDER BY faixa_atraso
faixa_atraso        pedidos_avaliados  nota_media  pct_nota_baixa
0_no_prazo          4833               4.12        7.95
1_atraso_1a3_dias   404                3.34        16.09
2_atraso_4a7_dias   551                2.53        49.0
3_atraso_8mais_dias 438                2.18        63.47
```

![consulta athena na gold](03-athena-gold.png)

O print também mostra `gold_entregas_uf_transportadora` (piores combinações:
Correios na BA com 41,29% de atraso, Correios no AM com 39,66%),
`gold_cancelamentos_categoria_canal` e `gold_vendas_mensais` (atraso de 34,12%
em nov/2025 e 31,55% em dez/2025, contra 14–21% nos outros meses). Os acentos
trocados (`Pr�pria`) vêm da codificação do terminal do Windows; os dados estão
em UTF-8.

---

## 4. `terraform destroy` concluído

**Onde:** `cd aws-lab/infra && terraform destroy`

O destroy esvazia e remove o bucket inteiro (raw, silver particionada por
`ano_mes`, gold, quarentena, scripts e resultados do Athena) e apaga o Glue Job,
o Crawler e o database.

```text
terraform_data.bucket (local-exec): remove_bucket: mercadofacil-pipeline-2325096-20261128
terraform_data.bucket: Destruction complete after 4s

Destroy complete! Resources: 5 destroyed.
```

![terraform destroy](04-destroy.png)
