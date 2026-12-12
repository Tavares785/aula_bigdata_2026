# Versoes fixadas: provider aws 5.31.0 (exigencia do lab / Learner Lab).
terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "5.31.0"
    }
  }
}
