terraform {
  required_version = ">= 1.4.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.31.0"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

locals {
  bucket_uri  = "s3://${var.bucket_nome}"
  arquivo_raw = "${path.module}/../../data/pedidos_mercadofacil.csv"
  arquivo_etl = "${path.module}/../job/etl.py"
  banco       = "mercadofacil_aula12"
}

resource "terraform_data" "bucket" {
  input            = { nome = var.bucket_nome, bash = var.local_bash }
  triggers_replace = var.bucket_nome

  provisioner "local-exec" {
    interpreter = [var.local_bash, "-c"]
    command     = "aws s3api create-bucket --bucket '${var.bucket_nome}' --region us-east-1"
  }

  provisioner "local-exec" {
    when        = destroy
    interpreter = [self.input.bash, "-c"]
    command     = "aws s3 rb 's3://${self.input.nome}' --region us-east-1 --force"
  }
}

resource "terraform_data" "upload" {
  triggers_replace = [terraform_data.bucket.id, filesha256(local.arquivo_raw), filesha256(local.arquivo_etl)]

  provisioner "local-exec" {
    interpreter = [var.local_bash, "-c"]
    command     = <<-SCRIPT
      set -eu
      aws s3api put-public-access-block --bucket '${var.bucket_nome}' --region us-east-1 \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
      aws s3 cp "${local.arquivo_raw}" "${local.bucket_uri}/raw/pedidos_mercadofacil.csv" --region us-east-1 --only-show-errors
      aws s3 cp "${local.arquivo_etl}" "${local.bucket_uri}/scripts/etl.py" --region us-east-1 --only-show-errors
    SCRIPT
  }
}

resource "aws_glue_catalog_database" "projeto" {
  name = local.banco
}

resource "aws_glue_job" "pedidos" {
  name              = "mercadofacil-aula12-etl"
  role_arn          = var.lab_role_arn
  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  timeout           = 15
  max_retries       = 0

  command {
    name            = "glueetl"
    script_location = "s3://${var.bucket_nome}/scripts/etl.py"
    python_version  = "3"
  }

  default_arguments = {
    "--job-language"        = "python"
    "--job-bookmark-option" = "job-bookmark-disable"
    "--INPUT"               = "${local.bucket_uri}/raw/pedidos_mercadofacil.csv"
    "--OUTPUT"              = local.bucket_uri
    "--TempDir"             = "${local.bucket_uri}/glue-temp/"
  }

  depends_on = [terraform_data.upload]
}

resource "aws_glue_crawler" "gold" {
  name          = "mercadofacil-aula12-gold"
  database_name = aws_glue_catalog_database.projeto.name
  role          = var.lab_role_arn

  s3_target {
    path = "${local.bucket_uri}/gold/logistica_mensal/"
  }

  s3_target {
    path = "${local.bucket_uri}/gold/experiencia_pontualidade/"
  }

  depends_on = [terraform_data.bucket]
}

resource "aws_athena_workgroup" "projeto" {
  name          = "mercadofacil-aula12"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration = true
    result_configuration {
      output_location = "${local.bucket_uri}/athena-results/"
    }
  }

  depends_on = [terraform_data.bucket]
}
