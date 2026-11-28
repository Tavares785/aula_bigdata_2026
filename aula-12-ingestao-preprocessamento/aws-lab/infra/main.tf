# main.tf — aws-lab (aula-12: pipeline MercadoFácil raw -> silver -> gold)
# =============================================================================
# Arquitetura:
#   S3 raw/ (CSV) -> Glue Job (PySpark) -> S3 silver/ + gold/ + quarentena/ (Parquet)
#                                          -> Glue Crawler/Catalog -> Athena
#
# Regras do AWS Academy Learner Lab respeitadas aqui:
#   - região us-east-1 e provider aws fixado em 5.31.0 (versions.tf);
#   - bucket criado via AWS CLI (terraform_data + local-exec), NUNCA com o
#     recurso de bucket do provider: a SCP do lab nega
#     s3:GetBucketObjectLockConfiguration, que esse recurso sempre lê;
#   - nenhuma role/policy IAM é criada: Glue Job e Crawler usam a LabRole por ARN;
#   - nenhum segredo nos .tf: credenciais vêm do ambiente (AWS_ACCESS_KEY_ID...).
# =============================================================================

provider "aws" {
  region = var.regiao
}

locals {
  script_local = "${path.module}/../job/etl_mercadofacil.py"
  csv_local    = "${path.module}/../../data/pedidos_mercadofacil.csv"

  s3_raw        = "s3://${var.bucket_nome}/raw"
  s3_silver     = "s3://${var.bucket_nome}/silver"
  s3_gold       = "s3://${var.bucket_nome}/gold"
  s3_quarentena = "s3://${var.bucket_nome}/quarentena"

  # Nome do database no Glue/Athena: só minúsculas, dígitos e "_".
  database_nome = "${replace(lower(var.prefixo_recursos), "-", "_")}_db"
}

# -----------------------------------------------------------------------------
# Bucket S3 PRIVADO (via AWS CLI). O destroy esvazia e remove o bucket inteiro
# (raw, silver, gold, quarentena, scripts, tmp e resultados do Athena).
# -----------------------------------------------------------------------------
resource "terraform_data" "bucket" {
  input = {
    bucket = var.bucket_nome
    regiao = var.regiao
  }

  triggers_replace = [var.bucket_nome, var.regiao]

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]

    command = <<-CMD
      set -e
      aws s3api create-bucket --bucket "${var.bucket_nome}" --region "${var.regiao}" 2>/dev/null || true
      aws s3api put-public-access-block --bucket "${var.bucket_nome}" \
        --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
    CMD
  }

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]
    when        = destroy
    command     = "aws s3 rb s3://${self.input.bucket} --force || true"
  }
}

# -----------------------------------------------------------------------------
# Upload feito pelo próprio Terraform: o CSV bruto vai para raw/ (sem nenhuma
# alteração = camada bronze) e o script do ETL vai para scripts/. Os hashes
# fazem o apply reenviar os arquivos sempre que o CSV ou o ETL mudarem.
# -----------------------------------------------------------------------------
resource "terraform_data" "uploads" {
  triggers_replace = [
    filemd5(local.csv_local),
    filemd5(local.script_local),
    var.bucket_nome,
  ]

  depends_on = [terraform_data.bucket]

  provisioner "local-exec" {
    interpreter = ["bash", "-c"]

    command = <<-CMD
      set -e
      aws s3 cp "${local.csv_local}" "${local.s3_raw}/pedidos_mercadofacil.csv"
      aws s3 cp "${local.script_local}" "s3://${var.bucket_nome}/scripts/etl_mercadofacil.py"
    CMD
  }
}

# -----------------------------------------------------------------------------
# Catálogo do Glue (database consultado pelo Athena).
# -----------------------------------------------------------------------------
resource "aws_glue_catalog_database" "mercadofacil" {
  name        = local.database_nome
  description = "Camadas silver, gold e quarentena do pipeline MercadoFacil (Aula 12)."
}

# -----------------------------------------------------------------------------
# Glue Job (PySpark / glueetl, Glue 4.0) com a LabRole. Os caminhos de entrada e
# saída chegam ao script como argumentos (--RAW_PATH, --SILVER_PATH ...).
# -----------------------------------------------------------------------------
resource "aws_glue_job" "etl" {
  name     = "${var.prefixo_recursos}-etl-medalhao"
  role_arn = var.labrole_arn
  tags     = var.tags

  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = var.glue_workers
  timeout           = 30

  depends_on = [terraform_data.uploads]

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${var.bucket_nome}/scripts/etl_mercadofacil.py"
  }

  default_arguments = {
    "--RAW_PATH"        = "${local.s3_raw}/pedidos_mercadofacil.csv"
    "--SILVER_PATH"     = local.s3_silver
    "--GOLD_PATH"       = local.s3_gold
    "--QUARENTENA_PATH" = local.s3_quarentena
    "--TempDir"         = "s3://${var.bucket_nome}/tmp/"

    "--enable-continuous-cloudwatch-log" = "true"
  }
}

# -----------------------------------------------------------------------------
# Crawler: um s3_target por tabela gerada pelo ETL. Cada pasta vira uma tabela
# no database acima (a silver é particionada por ano_mes).
# -----------------------------------------------------------------------------
resource "aws_glue_crawler" "camadas" {
  name          = "${var.prefixo_recursos}-crawler-camadas"
  role          = var.labrole_arn
  database_name = aws_glue_catalog_database.mercadofacil.name
  tags          = var.tags

  s3_target {
    path = "${local.s3_silver}/silver_itens_pedido/"
  }

  s3_target {
    path = "${local.s3_quarentena}/quarentena_itens/"
  }

  s3_target {
    path = "${local.s3_gold}/gold_pedidos_entrega/"
  }

  s3_target {
    path = "${local.s3_gold}/gold_entregas_uf_transportadora/"
  }

  s3_target {
    path = "${local.s3_gold}/gold_nota_por_faixa_atraso/"
  }

  s3_target {
    path = "${local.s3_gold}/gold_cancelamentos_categoria_canal/"
  }

  s3_target {
    path = "${local.s3_gold}/gold_vendas_mensais/"
  }

  schema_change_policy {
    delete_behavior = "LOG"
    update_behavior = "UPDATE_IN_DATABASE"
  }

  depends_on = [aws_glue_job.etl]
}
