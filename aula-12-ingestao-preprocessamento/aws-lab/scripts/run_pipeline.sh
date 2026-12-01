#!/usr/bin/env bash
# Roda o pipeline de ponta a ponta depois do `terraform apply`:
#   1. limpa silver/, gold/ e quarentena/ (a escrita Spark falha se ja existir)
#   2. dispara o Glue Job e acompanha ate SUCCEEDED/FAILED
#   3. roda o Crawler e espera terminar
#   4. lista as tabelas catalogadas
#
# Uso (dentro de aws-lab/scripts):  ./run_pipeline.sh
# Requer: AWS CLI v2 com as credenciais do Learner Lab e terraform no PATH.
set -euo pipefail

export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"
INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../infra" && pwd)"
tf_out() { terraform -chdir="$INFRA_DIR" output -raw "$1"; }

BUCKET="$(tf_out bucket_nome)"
JOB="$(tf_out glue_job_nome)"
CRAWLER="$(tf_out glue_crawler_nome)"
DB="$(tf_out glue_database)"

echo "bucket=$BUCKET job=$JOB crawler=$CRAWLER database=$DB"

echo "--- 1. Limpando saidas anteriores"
for prefixo in silver gold quarentena; do
  aws s3 rm "s3://$BUCKET/$prefixo/" --recursive --quiet || true
done

echo "--- 2. Disparando o Glue Job"
RUN_ID="$(aws glue start-job-run --job-name "$JOB" --query JobRunId --output text)"
echo "JobRunId: $RUN_ID"
while true; do
  ESTADO="$(aws glue get-job-run --job-name "$JOB" --run-id "$RUN_ID" --query JobRun.JobRunState --output text)"
  echo "$(date +%H:%M:%S) estado: $ESTADO"
  case "$ESTADO" in
    SUCCEEDED) break ;;
    FAILED | ERROR | TIMEOUT | STOPPED)
      aws glue get-job-run --job-name "$JOB" --run-id "$RUN_ID" --query JobRun.ErrorMessage --output text
      echo "Veja os logs no CloudWatch: /aws-glue/jobs/error" >&2
      exit 1
      ;;
  esac
  sleep 20
done

echo "--- 3. Rodando o Crawler"
aws glue start-crawler --name "$CRAWLER"
sleep 10
while [ "$(aws glue get-crawler --name "$CRAWLER" --query Crawler.State --output text)" != "READY" ]; do
  echo "$(date +%H:%M:%S) crawler rodando..."
  sleep 15
done
aws glue get-crawler --name "$CRAWLER" --query Crawler.LastCrawl.Status --output text

echo "--- 4. Tabelas no Glue Catalog ($DB)"
aws glue get-tables --database-name "$DB" --query 'TableList[].Name' --output table
