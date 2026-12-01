variable "regiao" {
  description = "Regiao AWS (o Learner Lab so permite us-east-1)."
  type        = string
  default     = "us-east-1"
}

variable "labrole_arn" {
  description = "ARN da LabRole do Learner Lab (aws iam get-role --role-name LabRole --query Role.Arn --output text)."
  type        = string
}

variable "bucket_nome" {
  description = "Nome GLOBALMENTE unico do bucket do pipeline (inclua o RA/grupo)."
  type        = string
}

variable "prefixo" {
  description = "Prefixo dos nomes dos recursos Glue (job, crawler, database, workgroup)."
  type        = string
  default     = "mercadofacil"
}

variable "glue_workers" {
  description = "Quantidade de workers G.1X do Glue Job (2 e o minimo e o mais barato)."
  type        = number
  default     = 2
}

variable "tags" {
  description = "Tags de custo aplicadas aos recursos."
  type        = map(string)
  default = {
    Projeto    = "mercadofacil-aula12"
    Disciplina = "Big Data"
    Ambiente   = "LearnerLab"
  }
}
