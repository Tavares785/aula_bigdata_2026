# Aula 12 - Pipeline MercadoFacil na AWS (raw -> silver -> gold)
# Esqueleto de estrutura: complete os TODOs abaixo.
#
# Regras do Learner Lab respeitadas neste esqueleto:
#   * bucket S3 criado via AWS CLI (terraform_data + local-exec), NAO aws_s3_bucket;
#   * nenhum recurso IAM (roles/policies) -- use a LabRole (var.labrole_arn);
#   * nenhum segredo versionado.

provider "aws" {
  region = var.aws_region
}

# ---------------------------------------------------------------------------
# Prefixos/caminhos usados pelo pipeline
# ---------------------------------------------------------------------------
locals {
  raw_key     = "raw/pedidos_mercadofacil.csv"
  job_key     = "scripts/etl.py"
  job_s3      = "s3://${var.bucket_nome}/scripts/etl.py"
  silver_path = "s3://${var.bucket_nome}/silver/"
  gold_path   = "s3://${var.bucket_nome}/gold/"
  raw_s3      = "s3://${var.bucket_nome}/raw/"
}

# ---------------------------------------------------------------------------
# Bucket S3 privado criado/removido via AWS CLI (local-exec)
# TODO: confira se o destroy deve mesmo esvaziar/remover o bucket.
# ---------------------------------------------------------------------------
resource "terraform_data" "bucket" {
  input = var.bucket_nome

  provisioner "local-exec" {
    command = "aws s3api create-bucket --bucket ${var.bucket_nome} --region ${var.aws_region}"
  }

  provisioner "local-exec" {
    when    = destroy
    command = "aws s3 rb s3://${self.input} --force"
  }
}

# ---------------------------------------------------------------------------
# Upload do CSV bruto (raw) e do script do ETL para o S3
# (roda a partir de aws-lab/infra, por isso os caminhos relativos)
# ---------------------------------------------------------------------------
resource "terraform_data" "upload" {
  depends_on = [terraform_data.bucket]

  provisioner "local-exec" {
    command = <<-EOT
      aws s3 cp ../../data/pedidos_mercadofacil.csv s3://${var.bucket_nome}/${local.raw_key}
      aws s3 cp ../job/etl.py ${local.job_s3}
    EOT
  }
}

# ---------------------------------------------------------------------------
# Glue Catalog: banco que o Crawler populara com as tabelas silver/gold
# ---------------------------------------------------------------------------
resource "aws_glue_catalog_database" "mercadofacil" {
  name = "mercadofacil_aula12"
}

# ---------------------------------------------------------------------------
# Glue Job (PySpark, Glue 4.0) -- executa o ETL medalhao
# TODO: ajuste workers/tamanho conforme o volume e o tempo do job.
# ---------------------------------------------------------------------------
resource "aws_glue_job" "etl" {
  name              = "mercadofacil-aula12-etl"
  role_arn          = var.labrole_arn
  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = 2

  command {
    name            = "glueetl"
    script_location = local.job_s3
  }

  default_arguments = {
    "--raw_input"       = "${local.raw_s3}pedidos_mercadofacil.csv"
    "--silver_path"     = local.silver_path
    "--gold_path"       = local.gold_path
    "--quarantine_path" = "s3://${var.bucket_nome}/quarantine/"
  }

  depends_on = [terraform_data.upload]
}

# ---------------------------------------------------------------------------
# Glue Crawler: cataloga os dados gerados (silver/gold) para o Athena
# TODO: aponte o s3_target para as camadas que quer consultar no Athena.
# ---------------------------------------------------------------------------
resource "aws_glue_crawler" "gold" {
  name          = "mercadofacil-aula12-crawler"
  role          = var.labrole_arn
  database_name = aws_glue_catalog_database.mercadofacil.name

  s3_target {
    path = local.gold_path
  }

  s3_target {
    path = local.silver_path
  }

  depends_on = [aws_glue_job.etl]
}
