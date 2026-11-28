# variables.tf — aws-lab (aula-12: pipeline MercadoFácil raw -> silver -> gold)
# Tudo o que muda de um grupo para outro vem de variáveis (valores reais em
# terraform.tfvars, que NÃO é versionado). Nenhum segredo fica nos arquivos .tf.

variable "regiao" {
  description = "Região AWS obrigatória do Learner Lab."
  type        = string
  default     = "us-east-1"
}

variable "labrole_arn" {
  description = "ARN da LabRole do Learner Lab, usada pelo Glue Job e pelo Crawler (o lab não permite criar roles/policies)."
  type        = string
}

variable "bucket_nome" {
  description = "Nome globalmente único do bucket S3 do pipeline (raw/, silver/, gold/, quarentena/, scripts/)."
  type        = string
}

variable "prefixo_recursos" {
  description = "Prefixo dos nomes do Glue Job, do Crawler e do database (use o identificador do grupo)."
  type        = string
  default     = "mercadofacil"
}

variable "glue_workers" {
  description = "Quantidade de workers G.1X do Glue Job (2 é o mínimo e basta para 10 mil linhas)."
  type        = number
  default     = 2
}

variable "tags" {
  description = "Tags de custo aplicadas aos recursos do pipeline."
  type        = map(string)
  default = {
    Projeto    = "projeto-mercadofacil"
    Disciplina = "Big Data"
    Ambiente   = "LearnerLab"
  }
}
