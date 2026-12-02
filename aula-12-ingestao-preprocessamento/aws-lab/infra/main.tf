locals {
  bucket_uri = "s3://${var.bucket_name}"
  lab_dir    = "${path.module}/.."
}

# Bucket privado criado via AWS CLI (o Learner Lab nega aws_s3_bucket).
# No destroy o bucket e esvaziado e removido.
resource "terraform_data" "bucket" {
  input = var.bucket_name

  provisioner "local-exec" {
    command = "aws s3api create-bucket --bucket ${var.bucket_name} --region us-east-1 && aws s3api put-public-access-block --bucket ${var.bucket_name} --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
  }

  provisioner "local-exec" {
    when    = destroy
    command = "aws s3 rb s3://${self.input} --force"
  }
}

# Camada raw: o CSV exatamente como chega.
resource "aws_s3_object" "raw_csv" {
  bucket = terraform_data.bucket.input
  key    = "raw/pedidos_mercadofacil.csv"
  source = "${local.lab_dir}/../data/pedidos_mercadofacil.csv"
  etag   = filemd5("${local.lab_dir}/../data/pedidos_mercadofacil.csv")
}

# Script PySpark do ETL.
resource "aws_s3_object" "etl_script" {
  bucket = terraform_data.bucket.input
  key    = "scripts/etl_medalhao.py"
  source = "${local.lab_dir}/job/etl_medalhao.py"
  etag   = filemd5("${local.lab_dir}/job/etl_medalhao.py")
}

resource "aws_glue_catalog_database" "this" {
  name = var.database_name
}

resource "aws_glue_job" "etl" {
  name              = var.job_name
  role_arn          = var.lab_role_arn
  glue_version      = "4.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  timeout           = 30

  command {
    name            = "glueetl"
    script_location = "s3://${var.bucket_name}/${aws_s3_object.etl_script.key}"
    python_version  = "3"
  }

  default_arguments = {
    "--RAW_PATH"        = "s3://${var.bucket_name}/raw/"
    "--SILVER_PATH"     = "s3://${var.bucket_name}/silver/pedidos_itens/"
    "--QUARENTENA_PATH" = "s3://${var.bucket_name}/quarentena/pedidos_itens/"
    "--GOLD_PATH"       = "s3://${var.bucket_name}/gold/"
    "--job-language"    = "python"
  }

  depends_on = [aws_s3_object.raw_csv]
}

resource "aws_glue_crawler" "this" {
  name          = var.crawler_name
  role          = var.lab_role_arn
  database_name = aws_glue_catalog_database.this.name

  s3_target {
    path = "s3://${var.bucket_name}/silver/"
  }

  s3_target {
    path = "s3://${var.bucket_name}/gold/"
  }

  s3_target {
    path = "s3://${var.bucket_name}/quarentena/"
  }
}
