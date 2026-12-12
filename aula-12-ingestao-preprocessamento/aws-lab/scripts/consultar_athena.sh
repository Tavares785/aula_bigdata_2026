# Aula 12 - consulta as tabelas catalogadas (silver/gold) no Athena.
# Uso: ./consultar_athena.sh "SELECT * FROM fat_entregas LIMIT 10"
set -euo pipefail

QUERY="${1:?informe a SQL entre aspas}"
DATABASE="${2:-mercadofacil_aula12}"

# TODO: use o workgroup/resultado de saida configurados na sua infra,
# troque o bucket pelo output do terraform e rode via start-query-execution.
aws athena start-query-execution \
  --query-string "$QUERY" \
  --query-execution-context Database="$DATABASE"
