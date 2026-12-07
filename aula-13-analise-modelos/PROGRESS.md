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
- Peso de classe para compensar o desbalanceamento (22,8% atrasam na silver).
- Compara baseline (sempre "não atrasa") x Regressão Logística x Random
  Forest (100 árvores) por AUC-ROC, AUC-PR, acurácia, precisão e recall.
- `summarize_results` devolve as métricas, as 10 features mais importantes do
  Random Forest e a taxa de atraso por região, transportadora, pico e
  categoria.

Aceita a silver da Aula 12 (Parquet) ou o CSV tratado da Aula 14.

## Principais resultados até agora

**Modelo** (execução local do `src/analise.py` sobre a silver da Aula 12:
8.836 itens entregues/devolvidos, 6.249 de treino e 2.587 de teste):

| Modelo | AUC-ROC | AUC-PR | Acurácia | Precisão (atrasou) | Recall (atrasou) |
|---|---|---|---|---|---|
| Baseline (sempre "não atrasa") | 0,500 | 0,211 | 0,789 | — | 0,000 |
| Regressão Logística | 0,681 | 0,368 | 0,662 | 0,336 | 0,611 |
| **Random Forest** | **0,700** | **0,390** | 0,709 | 0,373 | 0,556 |

- O Random Forest é o melhor modelo e atinge a meta de AUC-ROC de 0,70 da
  proposta. Ele encontra 56% dos itens que vão atrasar, com precisão de 37%,
  contra 21% de acerto ao acaso (a taxa de atraso no teste). A acurácia fica abaixo do baseline porque o
  modelo troca acertos fáceis ("não atrasa") por recall na classe que importa.
- Features mais importantes: `mes_num` (0,112), `prazo_estimado_dias`
  (0,103), `valor_total` (0,074), `pico_fim_de_ano` (0,063), `desconto_pct`,
  canal `marketplace_parceiro`, dia da semana, região Nordeste, CD-NORDESTE e
  transportadora Correios.

**Análise descritiva** (silver da Aula 12, itens entregues/devolvidos):

- Por região: Norte 35,6% e Nordeste 35,0% de atraso, contra 16–19% no
  Sudeste, Sul e Centro-Oeste.
- Por transportadora: Correios 26,0%, Entrega Própria 21,0%, Jadlog 20,7%,
  Loggi 18,4%.
- Sazonalidade: 33,5% de atraso em nov/dez, contra 18,6% no resto do ano.
- Por categoria o efeito é pequeno (19,9% a 25,0%), então categoria não é o
  que explica o atraso.

Na base tratada da Aula 14 (com chuva), os mesmos padrões aparecem: Jadlog
no Norte tem 38,9% de atraso, e com chuva muito forte 31,5% dos itens
atrasam, contra 12,8% sem chuva. A nota média cai de 4,39 (no prazo) para
1,24 (8+ dias de atraso).

## Iterações e ajustes feitos

- O rótulo era desbalanceado, e a acurácia sozinha engana (o baseline acerta
  78,9%). Por isso adicionamos peso de classe e passamos a avaliar por
  AUC-ROC/AUC-PR e pelo recall da classe "atrasou".
- Próximos ajustes possíveis: incluir a chuva prevista na data do pedido
  (Open-Meteo) e o volume de pedidos do dia como features, e calibrar o
  limiar de decisão para o custo de um atraso não previsto.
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
