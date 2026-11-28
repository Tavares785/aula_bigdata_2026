#!/usr/bin/env bash
# =============================================================================
# consultar_athena.sh — executa no Athena as consultas de conferência das
# camadas (silver, quarentena e gold) e imprime o resultado de cada uma.
# Rode depois do ./rodar_crawler.sh.
# Uso: ./consultar_athena.sh            (todas as consultas abaixo)
#      ./consultar_athena.sh "SELECT ..."  (uma consulta avulsa)
# =============================================================================
set -euo pipefail

export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFRA_DIR="$SCRIPT_DIR/../infra"

DATABASE="${DATABASE:-$(terraform -chdir="$INFRA_DIR" output -raw glue_database 2>/dev/null || true)}"
SAIDA="${SAIDA:-$(terraform -chdir="$INFRA_DIR" output -raw athena_resultados 2>/dev/null || true)}"

if [[ -z "$DATABASE" || -z "$SAIDA" ]]; then
  echo "ERRO: não consegui obter DATABASE/SAIDA dos outputs do Terraform." >&2
  exit 1
fi

consultar() {
  local sql="$1"
  echo
  echo "=== $sql"
  local id
  id="$(aws athena start-query-execution \
    --query-string "$sql" \
    --query-execution-context "Database=$DATABASE" \
    --result-configuration "OutputLocation=$SAIDA" \
    --query 'QueryExecutionId' --output text)"
  local estado
  while true; do
    estado="$(aws athena get-query-execution --query-execution-id "$id" \
      --query 'QueryExecution.Status.State' --output text)"
    case "$estado" in
      SUCCEEDED) break ;;
      FAILED | CANCELLED)
        aws athena get-query-execution --query-execution-id "$id" \
          --query 'QueryExecution.Status.StateChangeReason' --output text >&2
        return 1
        ;;
      *) sleep 2 ;;
    esac
  done
  aws athena get-query-results --query-execution-id "$id" \
    --query 'ResultSet.Rows[*].Data[*].VarCharValue' --output text
}

if [[ $# -gt 0 ]]; then
  consultar "$1"
  exit 0
fi

consultar "SELECT count(*) AS itens_silver FROM silver_itens_pedido"
consultar "SELECT motivo_quarentena, count(*) AS linhas FROM quarentena_itens GROUP BY 1 ORDER BY 2 DESC"
consultar "SELECT regiao, uf, transportadora, pedidos_entregues, pct_atraso, nota_media FROM gold_entregas_uf_transportadora ORDER BY pct_atraso DESC LIMIT 10"
consultar "SELECT faixa_atraso, pedidos_avaliados, nota_media, pct_nota_baixa FROM gold_nota_por_faixa_atraso ORDER BY faixa_atraso"
consultar "SELECT categoria, canal, itens, pct_cancelado, pct_devolvido, valor_perdido FROM gold_cancelamentos_categoria_canal ORDER BY pct_cancelado + pct_devolvido DESC LIMIT 10"
consultar "SELECT ano_mes, pedidos, receita_entregue, pct_atraso, nota_media FROM gold_vendas_mensais ORDER BY ano_mes"
