# outputs.tf — aws-lab (aula-12). Os scripts em ../scripts leem estes valores
# com `terraform output -raw <nome>`.

output "bucket_nome" {
  description = "Bucket S3 do pipeline."
  value       = var.bucket_nome
}

output "glue_job_nome" {
  description = "Nome do Glue Job do ETL (usado no aws glue start-job-run)."
  value       = aws_glue_job.etl.name
}

output "crawler_nome" {
  description = "Nome do Glue Crawler que cataloga silver, gold e quarentena."
  value       = aws_glue_crawler.camadas.name
}

output "glue_database" {
  description = "Database do Glue Data Catalog consultado no Athena."
  value       = aws_glue_catalog_database.mercadofacil.name
}

output "athena_resultados" {
  description = "Prefixo S3 para os resultados das consultas do Athena."
  value       = "s3://${var.bucket_nome}/athena-results/"
}

output "caminhos_camadas" {
  description = "Caminhos S3 de cada camada do pipeline."
  value = {
    raw        = local.s3_raw
    silver     = local.s3_silver
    gold       = local.s3_gold
    quarentena = local.s3_quarentena
  }
}
