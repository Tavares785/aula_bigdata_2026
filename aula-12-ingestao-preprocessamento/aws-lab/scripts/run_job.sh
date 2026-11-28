#!/usr/bin/env bash
# =============================================================================
# run_job.sh — dispara o Glue Job do ETL MercadoFácil e acompanha até o fim.
#
#   1. Lê bucket e nome do job dos outputs do Terraform (ou das variáveis de
#      ambiente BUCKET / GLUE_JOB).
#   2. Reenvia o script do ETL (reflete edições feitas depois do apply).
#   3. Limpa silver/, gold/ e quarentena/ (a escrita Spark no S3 falha/duplica
#      se o prefixo de saída já existe).
#   4. Dispara o job, mostra o JobRunId e faz polling até SUCCEEDED/FAILED.
#
# Uso (dentro de aws-lab/scripts):  ./run_job.sh
# Requer: AWS CLI v2 com as credenciais do Learner Lab (us-east-1).
# =============================================================================
set -euo pipefail

export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFRA_DIR="$SCRIPT_DIR/../infra"
JOB_FILE="$SCRIPT_DIR/../job/etl_mercadofacil.py"

run() {
  echo "\$ $*"
  "$@"
}

BUCKET="${BUCKET:-$(terraform -chdir="$INFRA_DIR" output -raw bucket_nome 2>/dev/null || true)}"
GLUE_JOB="${GLUE_JOB:-$(terraform -chdir="$INFRA_DIR" output -raw glue_job_nome 2>/dev/null || true)}"

if [[ -z "$BUCKET" || -z "$GLUE_JOB" ]]; then
  echo "ERRO: não consegui obter BUCKET/GLUE_JOB. Rode 'terraform apply' em ../infra" >&2
  echo "      ou exporte BUCKET e GLUE_JOB antes de executar este script." >&2
  exit 1
fi

echo "BUCKET   = $BUCKET"
echo "GLUE_JOB = $GLUE_JOB"

run aws s3 cp "$JOB_FILE" "s3://$BUCKET/scripts/etl_mercadofacil.py"

for prefixo in silver gold quarentena; do
  run aws s3 rm "s3://$BUCKET/$prefixo/" --recursive || true
done

RUN_ID="$(aws glue start-job-run --job-name "$GLUE_JOB" --query 'JobRunId' --output text)"
echo "JobRunId = $RUN_ID"

while true; do
  ESTADO="$(aws glue get-job-run --job-name "$GLUE_JOB" --run-id "$RUN_ID" \
    --query 'JobRun.JobRunState' --output text)"
  echo "estado: $ESTADO"
  case "$ESTADO" in
    SUCCEEDED)
      echo "Job concluído com SUCESSO (JobRunId $RUN_ID)."
      echo "Próximo passo: ./rodar_crawler.sh"
      exit 0
      ;;
    FAILED | TIMEOUT | STOPPED | ERROR)
      ERRO_MSG="$(aws glue get-job-run --job-name "$GLUE_JOB" --run-id "$RUN_ID" \
        --query 'JobRun.ErrorMessage' --output text 2>/dev/null || true)"
      echo "Job terminou com estado $ESTADO: ${ERRO_MSG:-sem mensagem}" >&2
      echo "Logs: CloudWatch /aws-glue/jobs/output e /aws-glue/jobs/error" >&2
      exit 1
      ;;
    *)
      sleep 15
      ;;
  esac
done
