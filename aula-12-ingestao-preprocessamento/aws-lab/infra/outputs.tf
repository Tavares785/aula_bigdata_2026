# Outputs uteis para acompanhar o apply/destroy. Adicione outros se quiser.

output "bucket_nome" {
  value = var.bucket_nome
}

output "raw_s3" {
  value = local.raw_s3
}

output "glue_job_name" {
  value = aws_glue_job.etl.name
}

output "glue_database" {
  value = aws_glue_catalog_database.mercadofacil.name
}

output "crawler_name" {
  value = aws_glue_crawler.gold.name
}
