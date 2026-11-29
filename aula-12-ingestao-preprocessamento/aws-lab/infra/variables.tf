variable "bucket_nome" {
  description = "Nome globalmente unico do bucket privado do grupo"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$", var.bucket_nome))
    error_message = "Use de 3 a 63 caracteres: letras minusculas, digitos e hifens internos."
  }
}

variable "lab_role_arn" {
  description = "ARN da LabRole existente no AWS Academy"
  type        = string
}

variable "local_bash" {
  description = "Bash com acesso ao AWS CLI (no Windows, use Git Bash ou rode no WSL)"
  type        = string
  default     = "bash"
}
