#!/usr/bin/env bash
# =============================================================================
# rodar_crawler.sh — roda o Glue Crawler (cataloga silver, gold e quarentena)
# e lista as tabelas criadas no database. Rode depois do ./run_job.sh.
# Uso: ./rodar_crawler.sh   (ou CRAWLER=... DATABASE=... ./rodar_crawler.sh)
# =============================================================================
set -euo pipefail

export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFRA_DIR="$SCRIPT_DIR/../infra"

CRAWLER="${CRAWLER:-$(terraform -chdir="$INFRA_DIR" output -raw crawler_nome 2>/dev/null || true)}"
DATABASE="${DATABASE:-$(terraform -chdir="$INFRA_DIR" output -raw glue_database 2>/dev/null || true)}"

if [[ -z "$CRAWLER" || -z "$DATABASE" ]]; then
  echo "ERRO: não consegui obter CRAWLER/DATABASE dos outputs do Terraform." >&2
  exit 1
fi

echo "\$ aws glue start-crawler --name $CRAWLER"
aws glue start-crawler --name "$CRAWLER"

# O crawler passa por RUNNING -> STOPPING -> READY.
sleep 20
while true; do
  ESTADO="$(aws glue get-crawler --name "$CRAWLER" --query 'Crawler.State' --output text)"
  echo "estado do crawler: $ESTADO"
  [[ "$ESTADO" == "READY" ]] && break
  sleep 15
done

STATUS="$(aws glue get-crawler --name "$CRAWLER" --query 'Crawler.LastCrawl.Status' --output text)"
echo "resultado da última execução: $STATUS"
if [[ "$STATUS" != "SUCCEEDED" ]]; then
  aws glue get-crawler --name "$CRAWLER" --query 'Crawler.LastCrawl.ErrorMessage' --output text >&2 || true
  exit 1
fi

echo "Tabelas no database $DATABASE:"
aws glue get-tables --database-name "$DATABASE" --query 'TableList[].Name' --output table
echo "Próximo passo: ./consultar_athena.sh"
