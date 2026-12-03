# Pipeline medalhao da MercadoFacil no AWS Academy Learner Lab.
#
#   S3 raw/ (CSV) -> Glue Job (PySpark) -> S3 silver/ + gold/ + quarentena/ (Parquet)
#                                        -> Glue Crawler -> Glue Catalog -> Athena
#
# Regras do Learner Lab respeitadas:
#   - regiao us-east-1;
#   - bucket criado via AWS CLI (terraform_data + local-exec), pois o recurso
#     de bucket do provider le Object Lock e a SCP do lab nega essa leitura;
#   - nenhuma role/policy IAM criada: Glue Job e Crawler usam a LabRole por ARN.
#
# Os local-exec usam bash (Linux/macOS ou Git Bash no Windows) + AWS CLI v2.

provider "aws" {
  region = var.regiao
}

locals {
  bucket_uri      = "s3://${var.bucket_nome}"
  raw_csv         = "${local.bucket_uri}/raw/pedidos_mercadofacil.csv"
  script_s3       = "${local.bucket_uri}/scripts/etl_mercadofacil.py"
  silver_path     = "${local.bucket_uri}/silver"
  gold_path       = "${local.bucket_uri}/gold"
  quarentena_path = "${local.bucket_uri}/quarentena"
  gold_tabelas    = ["atraso_logistica", "atraso_nota", "problemas_categoria_canal", "vendas_diarias"]
  dataset_local   = "${path.module}/../../data/pedidos_mercadofacil.csv"
  script_local    = "${path.module}/../job/etl_mercadofacil.py"
}

# -----------------------------------------------------------------------------
# Bucket S3 privado (create via CLI; destroy esvazia e remove).
# -----------------------------------------------------------------------------
resource "terraform_data" "bucket" {
  input = {
    bucket = var.bucket_nome
    regiao = var.regiao
  }

  triggers_replace = [var.bucket_nome, var.regiao]

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]
    command     = <<-CMD
      set -e
      aws s3api create-bucket --bucket "${var.bucket_nome}" --region "${var.regiao}" 2>/dev/null || true
      aws s3api put-public-access-block --bucket "${var.bucket_nome}" \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
    CMD
  }

  provisioner "local-exec" {
    when        = destroy
    interpreter = ["bash", "-c"]
    command     = "aws s3 rb s3://${self.input.bucket} --force || true"
  }
}

# -----------------------------------------------------------------------------
# Upload do CSV bruto (camada raw, sem alteracao) e do script do ETL.
# O hash dos arquivos entra no trigger: se o ETL mudar, o apply reenvia.
# -----------------------------------------------------------------------------
resource "terraform_data" "upload" {
  triggers_replace = [
    filemd5(local.dataset_local),
    filemd5(local.script_local),
    var.bucket_nome,
  ]

  depends_on = [terraform_data.bucket]

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]
    command     = <<-CMD
      set -e
      aws s3 cp "${local.dataset_local}" "${local.raw_csv}"
      aws s3 cp "${local.script_local}" "${local.script_s3}"
    CMD
  }
}

# -----------------------------------------------------------------------------
# Glue Data Catalog: banco onde o Crawler registra silver, gold e quarentena.
# -----------------------------------------------------------------------------
resource "aws_glue_catalog_database" "mercadofacil" {
  name        = "${var.prefixo}_aula12"
  description = "MercadoFacil - camadas silver, gold e quarentena (aula 12)"
}

# -----------------------------------------------------------------------------
# Glue Job (Spark gerenciado): raw -> silver/quarentena -> gold.
# -----------------------------------------------------------------------------
resource "aws_glue_job" "etl" {
  name     = "${var.prefixo}-etl-medalhao"
  role_arn = var.labrole_arn
  tags     = var.tags

  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = var.glue_workers
  timeout           = 20

  depends_on = [terraform_data.upload]

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${var.bucket_nome}/scripts/etl_mercadofacil.py"
  }

  default_arguments = {
    "--RAW_PATH"                         = local.raw_csv
    "--SILVER_PATH"                      = local.silver_path
    "--GOLD_PATH"                        = local.gold_path
    "--QUARENTENA_PATH"                  = local.quarentena_path
    "--TempDir"                          = "${local.bucket_uri}/tmp/"
    "--enable-continuous-cloudwatch-log" = "true"
    "--enable-metrics"                   = "true"
  }
}

# -----------------------------------------------------------------------------
# Glue Crawler: uma tabela por pasta (pedidos, pedidos_quarentena e as gold).
# -----------------------------------------------------------------------------
resource "aws_glue_crawler" "camadas" {
  name          = "${var.prefixo}-crawler-camadas"
  role          = var.labrole_arn
  database_name = aws_glue_catalog_database.mercadofacil.name
  tags          = var.tags

  s3_target {
    path = "${local.silver_path}/pedidos/"
  }

  s3_target {
    path = "${local.quarentena_path}/pedidos_quarentena/"
  }

  dynamic "s3_target" {
    for_each = local.gold_tabelas
    content {
      path = "${local.gold_path}/${s3_target.value}/"
    }
  }

  schema_change_policy {
    delete_behavior = "LOG"
    update_behavior = "UPDATE_IN_DATABASE"
  }
}

# -----------------------------------------------------------------------------
# Athena: workgroup com local de resultados dentro do proprio bucket.
# -----------------------------------------------------------------------------
resource "aws_athena_workgroup" "mercadofacil" {
  name          = "${var.prefixo}-aula12"
  force_destroy = true
  tags          = var.tags

  configuration {
    enforce_workgroup_configuration = true

    result_configuration {
      output_location = "${local.bucket_uri}/athena-results/"
    }
  }

  depends_on = [terraform_data.bucket]
}
