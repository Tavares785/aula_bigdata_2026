# Provider AWS fixado em 5.31.0: versoes mais novas leem a configuracao de
# Object Lock do S3 no refresh, e a SCP do Learner Lab nega essa leitura.
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.31.0"
    }
  }
}
