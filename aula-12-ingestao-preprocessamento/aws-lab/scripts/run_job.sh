# Aula 12 - dispara o Glue Job e o Crawler depois do terraform apply.
# Uso: ./run_job.sh NOME_DO_BUCKET NOME_DO_JOB(optional)
set -euo pipefail

BUCKET="${1:?informe o nome do bucket (output bucket_nome do terraform)}"
JOB="${2:-mercadofacil-aula12-etl}"

aws glue start-job-run --job-name "$JOB"
# TODO: acompanhe ate SUCCEEDED e anote o JobRunId para o print da entrega:
#   aws glue get-job-runs --job-name "$JOB" --query 'JobRuns[0].[JobRunId,JobRunState]'
