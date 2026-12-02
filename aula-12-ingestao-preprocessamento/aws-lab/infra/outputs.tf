output "bucket_name" {
  description = "Bucket S3 do pipeline."
  value       = var.bucket_name
}

output "glue_job_name" {
  description = "Glue Job do ETL (aws glue start-job-run --job-name <valor>)."
  value       = aws_glue_job.etl.name
}

output "glue_crawler_name" {
  description = "Glue Crawler (aws glue start-crawler --name <valor>)."
  value       = aws_glue_crawler.this.name
}

output "glue_database_name" {
  description = "Banco do Glue Catalog para consultar no Athena."
  value       = aws_glue_catalog_database.this.name
}

output "athena_results_hint" {
  description = "Local sugerido para resultados do Athena."
  value       = "s3://${var.bucket_name}/athena-results/"
}
