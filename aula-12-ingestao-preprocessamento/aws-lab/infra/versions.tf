# versions.tf — aws-lab (aula-12: pipeline MercadoFácil raw -> silver -> gold)
#
# AWS Academy Learner Lab: o provider aws é FIXADO em 5.31.0 (sem ">="). Versões
# mais novas leem a configuração de Object Lock do S3 no refresh, e a SCP do
# Learner Lab nega essa leitura (AccessDenied). Mesmo padrão das aulas 05-07.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.31.0"
    }
  }
}
