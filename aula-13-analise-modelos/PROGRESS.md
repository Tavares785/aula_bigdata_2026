# Checkpoint de Progresso - Aula 13: Análise e Construção de Modelos

> Preencha cada seção, substituindo `<PREENCHER>`. Não remova os
> títulos (`##`).

## Análise/modelo implementado

`src/analise.py` treina com **Spark MLlib** um classificador de **risco de
atraso** (rótulo `atraso_dias > 0`) usando só informações conhecidas no
momento da compra: região, UF, transportadora, centro de distribuição,
categoria, canal, forma de pagamento (One-Hot), prazo estimado, quantidade,
valor, desconto, mês, dia da semana e flag de pico (nov/dez).

- Split estratificado 70/30 (`sampleBy`, seed 42).
- Peso de classe para compensar o desbalanceamento (cerca de 16% atrasam).
- Compara baseline (sempre "não atrasa") x Regressão Logística x Random
  Forest (100 árvores) por AUC-ROC, AUC-PR, acurácia, precisão e recall.
- `summarize_results` devolve as métricas, as 10 features mais importantes do
  Random Forest e a taxa de atraso por região, transportadora, pico e
  categoria.

Aceita a silver da Aula 12 (Parquet) ou o CSV tratado da Aula 14.

## Principais resultados até agora

Na análise descritiva da base tratada (Athena/DuckDB):

- 16,3% dos itens entregues atrasam.
- O Norte tem 24,2% de itens atrasados, contra 14,4% no Sudeste.
- O pior par é Jadlog no Norte, com 38,9% de atraso.
- Em nov/dez, o atraso sobe de 13,7% para 23,6%.
- Com chuva muito forte, 31,5% dos itens atrasam, contra 12,8% sem chuva.
- A nota média cai de 4,39 (no prazo) para 1,24 (8+ dias de atraso).

Esses padrões indicam que região, transportadora e sazonalidade devem
aparecer entre as features mais importantes do modelo. As métricas do modelo
entram aqui após a execução no Glue/local.

## Iterações e ajustes feitos

- O rótulo era desbalanceado, e a acurácia sozinha engana (o baseline acerta
  cerca de 84%). Por isso adicionamos peso de classe e passamos a avaliar por
  AUC-ROC/AUC-PR e pelo recall da classe "atrasou".
- Removemos variáveis que vazam o resultado (`prazo_real_dias`,
  `data_entrega`, `nota_avaliacao`): só ficam features conhecidas na compra.
- Trocamos o split aleatório simples por um split estratificado.
- Incluímos Random Forest para capturar interações (transportadora × região)
  que a Regressão Logística linear não captura.

## Próxima etapa (Aula 14)

Criar as views gold no Athena (`vw_kpis`, `vw_atraso_nota`,
`vw_serie_diaria`, `vw_problemas_categoria`, `vw_atraso_chuva`,
`vw_feriados` + bônus), montar o dashboard no Superset com filtros por região
e categoria, escrever os 3 insights com recomendação no `FINAL_REPORT.md` e
preparar o pitch de 8 minutos.
