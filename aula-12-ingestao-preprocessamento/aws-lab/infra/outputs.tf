output "bucket" {
  value = var.bucket_nome
}

output "glue_job" {
  value = aws_glue_job.pedidos.name
}

output "glue_crawler" {
  value = aws_glue_crawler.gold.name
}

output "glue_database" {
  value = aws_glue_catalog_database.projeto.name
}

output "athena_workgroup" {
  value = aws_athena_workgroup.projeto.name
}
