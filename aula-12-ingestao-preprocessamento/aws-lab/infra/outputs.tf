output "bucket_nome" {
  description = "Bucket S3 do pipeline (raw/, silver/, gold/, quarentena/)."
  value       = var.bucket_nome
}

output "glue_job_nome" {
  description = "Glue Job do ETL (aws glue start-job-run --job-name ...)."
  value       = aws_glue_job.etl.name
}

output "glue_crawler_nome" {
  description = "Crawler que cataloga silver, gold e quarentena."
  value       = aws_glue_crawler.camadas.name
}

output "glue_database" {
  description = "Banco do Glue Catalog para consultar no Athena."
  value       = aws_glue_catalog_database.mercadofacil.name
}

output "athena_workgroup" {
  description = "Workgroup do Athena (ja com local de resultados configurado)."
  value       = aws_athena_workgroup.mercadofacil.name
}

output "caminhos" {
  description = "Caminhos S3 de cada camada."
  value = {
    raw        = local.raw_csv
    silver     = "${local.silver_path}/pedidos/"
    gold       = "${local.gold_path}/"
    quarentena = "${local.quarentena_path}/pedidos_quarentena/"
  }
}
