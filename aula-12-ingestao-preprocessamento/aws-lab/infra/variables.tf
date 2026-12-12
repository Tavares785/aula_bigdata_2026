# Variaveis que mudam por grupo/aluno -- NAO versione valores reais em
# tfvars (use terraform.tfvars, que ja esta no .gitignore desta pasta).

variable "aws_region" {
  description = "Regiao do Learner Lab"
  type        = string
  default     = "us-east-1"
}

variable "bucket_nome" {
  description = "Nome do bucket S3 (globalmente unico; inclua o identificador do grupo)"
  type        = string
}

variable "labrole_arn" {
  description = "ARN da LabRole (aws iam get-role --role-name LabRole --query Role.Arn --output text)"
  type        = string
}
