# Checkpoint de Progresso - Aula 13: Análise e Construção de Modelos

> Preencha cada seção, substituindo `<PREENCHER>`. Não remova os
> títulos (`##`).

## Análise/modelo implementado

Análise descritiva do atraso de entrega + modelo de risco de atraso em
**Spark MLlib**, implementados em `src/analise.py` (funções
`build_model_or_analysis` e `summarize_results`), executados pelo runner
`src/executar_analise.py`.

A base é a **silver da MercadoFácil reconstruída localmente** a partir do
CSV raw da Aula 12 (`aula-12-ingestao-preprocessamento/data/
pedidos_mercadofacil.csv`), aplicando as mesmas regras documentadas em
`REGRAS_SILVER.md` e implementadas no `etl_mercadofacil.py` (tipagem de
datas/valores, padronização de status e pagamento, pseudonimização de
PII, dedup por `(pedido_id, item_id)`, quarentena). A reconstrução local
segue o padrão dos outros grupos: como a execução no Learner Lab ficou
pendente do acesso (PR da Aula 12), a análise roda em Spark 3.5 local,
sem AWS.

Duas frentes:

1. **Descritiva** — taxa de atraso por UF, transportadora e centro de
   distribuição (denominadores explícitos), relação atraso × nota e
   sazonalidade mensal (pedidos, receita, cancelamentos/devoluções e
   atraso médio por mês).
2. **Modelo de risco de atraso** — Regressão Logística com **pesos de
   classe** (validação cruzada 5-fold, implementada manualmente para
   expor os AUCs por fold) e Random Forest (60 árvores) para
   `featureImportances`. Apenas features conhecidas **na compra**;
   a agregação é por pedido (máximo do atraso conhecido entre itens).

## Principais resultados até agora

- Conciliação: 10.000 linhas raw → 9.278 itens na silver + 522 em
  quarentena (e 200 duplicados de `(pedido_id, item_id)` removidos);
  6.803 pedidos distintos.
- **Atraso:** dos 5.873 pedidos mensuráveis (status `entregue` com prazo
  real conhecido), 1.359 atrasaram → **23,1% de atraso**; atraso médio
  de 1,35 dias.
- **Nota:** pedidos atrasados têm nota média **2,94** contra **4,41**
  dos no prazo (queda de ~1,5 ponto). Por faixa: no prazo 4,30;
  1–5 dias de atraso 3,29; 6–10 dias 2,66.
- **Onde atrasa (UFs canonicalizadas sigla/por extenso):** PE **35,3%**
  (132/374), BA **36,8%** (128/348), AM **36,7%** (54/147), CE **34,3%**
  (96/280); UFs com melhor taxa: MG 19,8%, DF 18,8%.
- **Transportadoras e CDs:** Correios **26,6%** (636/2388) contra Loggi
  19,3%; CD Nordeste **35,2%** (347/987) e CD Norte **31,9%** (79/248)
  contra ~20% nos demais; 149 pedidos mensuráveis com CD inválido
  (agrupados como `DESCONHECIDO`) têm taxa de 28,2% — não zerar esses
  registros é informação, não ruído.
- **Sazonalidade:** nov/dez concentram pico de pedidos (841/852),
  atraso médio (2,08/1,84 dias) e cancelamentos/devoluções (119/144);
  dezembro é o mês de maior receita (R$ 399 mil).
- **Modelo:** n = 5.777 pedidos (treino 4.669 / teste 1.108).
  RegLog com pesos de classe: **AUC-ROC 0,607 ± 0,009** (CV 5-fold).
  Random Forest (também com pesos de classe): **AUC 0,648** no teste
  (20% holdout), **AUC-PR 0,333**, precisão 0,317, recall 0,506, F1
  0,390; nos **20% de maior risco** a taxa de atraso real é **36,7%**
  contra 22,5% da base (**lift 1,63**). Importâncias (RF): mês do
  pedido (0,20), estado (0,14), preço log (0,10), centro de
  distribuição (0,10), categoria, canal, transportadora e desconto.
  Métricas na mesma faixa dos outros grupos; sinal real, porém
  modesto — coerente com dados sintéticos de projeto.
- Arquivos em `resultados/`: `geral`/`estado`/`transportadora`/
  `centro_distribuicao`/`atraso_nota`/`sazonalidade` (CSV) e
  `resumo.json` com todos os números e metadados (SHA-256 do CSV,
  contagens, versão do Spark).

## Iterações e ajustes feitos

- **Anti-vazamento de rótulo:** `prazo_real_dias`, `data_entrega` e
  `atraso_dias` foram excluídos das features por design (o rótulo é
  derivado do atraso; incluir o prazo real entregaria a resposta ao
  modelo). Somente pedidos `entregue` entram no modelo.
- **Métrica AUC, não acurácia:** com ~23% de atrasos, responder
  "não atrasou" para tudo acertaria 77%; AUC mede a separação real.
- **CV por fold manual:** o `avgMetrics` do `CrossValidator` do Spark
  agrega por mapa de parâmetros (retorna só a média), o que produziria
  um desvio-padrão artificial de 0; substituído por CV manual em 5
  folds (0,607 ± 0,009).
- **Normalização de dimensões na análise:** a silver da Aula 12 mantém
  `estado` misturando sigla e por extenso ("AM"/"AMAZONAS") e
  `centro_distribuicao` com variantes (`""`, `-`, `N/A`, `NULL`); a
  análise canonicaliza (nome → sigla; inválidos → `DESCONHECIDO`)
  **sem alterar o ETL da Aula 12**, corrigindo a fragmentação de grupos
  (ex.: AM passava a aparecer duas vezes no corte por UF).
- **Métricas ricas no teste:** AUC-PR, precisão, recall, F1 e lift nos
  20% de maior risco, no padrão comparável entre grupos; o RF recebeu
  os mesmos pesos de classe da RegLog (sem isso ele previa tudo
  "não atrasa" no corte 0,5 e precision/recall colapsavam para 0).
- **Serialização do resumo:** `summarize_results` agora materializa os
  agregados como listas de dicts (antes DataFrames viravam string no
  JSON); CSVs e `resumo.json` saem da mesma fonte de verdade.
- **Agregação por pedido** (máximo do atraso conhecido entre os itens)
  para evitar dupla contagem; denominadores explícitos em todos os
  recortes; valores de prazo/nota ausentes não são imputados.
- **Peso de classe corrigido:** primeira versão da coluna de pesos
  gerava `null` (o `when` do loop sobrescrevia a expressão sem `otherwise`);
  corrigido para peso balanceado `total / (2 × n_classe)`.
- **Datas com 3 formatos** no raw (`DD/MM/AAAA`, `AAAA-MM-DD` e
  `AAAA-MM-DD HH:mm:ss`): o parser ISO é truncado em 10 caracteres para
  o Spark 3.x (política CORRECTED) não rejeitar o texto restante.
- **Windows sem winutils:** a gravação de CSV em disco local exigia
  `winutils.exe`; os agregados são pequenos e são coletados no driver e
  gravados com o módulo `csv` da stdlib (sem tocar no Hadoop I/O).
- **Qualidade residual observada na silver** (a documentar na Aula 14):
  `estado` aparece misturando sigla e nome ("AM"/"AMAZONAS",
  "CE"/"CEARÁ") e `centro_distribuicao` tem variantes vazias/`-`/`N/A`;
  os recortes por dimensão reportam grupos como estão, com denominador
  de cada um.

## Próxima etapa (Aula 14)

Construir o dashboard sobre estes indicadores (o README da Aula 14
também fornece a base já tratada `pedidos_mercadofacil_tratado.csv`,
que pode ser usada para conferência): atraso por UF/transportadora/CD
com denominadores, comparação de notas atrasado × no prazo, evolução
mensal de vendas/cancelamentos com destaque para Black Friday e Natal,
e o painel de risco do modelo (AUC e importâncias). Documentar
limitações (sem causalidade, prazos desconhecidos fora dos
denominadores, variantes de `estado`/`centro_distribuicao`) e
recomendações operacionais para a diretoria (capacidade no
Norte/Nordeste e na janela nov/dez, mix de transportadoras).
