# Checkpoint de Progresso - Aula 13: Análise e Construção de Modelos

> Preencha cada seção, substituindo `<PREENCHER>`. Não remova os
> títulos (`##`).

## Análise/modelo implementado

`src/analise.py` lê a tabela `gold_pedidos_entrega` (1 linha por pedido, gerada
pelo ETL da Aula 12) e faz duas coisas com Spark SQL + Spark MLlib:

1. **Análise descritiva do atraso**: taxa de atraso por região, transportadora e
   alta temporada (nov/dez), nota média e % de notas 1–2 por faixa de atraso
   (no prazo, 1–3, 4–7 e 8+ dias) e correlação entre dias de atraso e nota.
2. **Modelo de risco de atraso**: regressão logística do MLlib em um `Pipeline`
   (`StringIndexer` + `OneHotEncoder` para região, UF, transportadora, canal,
   categoria principal, forma de pagamento e segmento; `VectorAssembler` +
   `StandardScaler` com prazo estimado, itens, valor, desconto e alta temporada).
   Só entram informações conhecidas na hora da compra (prazo real, atraso e nota
   ficam de fora para não vazar a resposta). Classes balanceadas por `weightCol`,
   divisão 80/20 com `seed=42`, avaliação por AUC, acurácia × taxa base, precisão
   e recall da classe "atrasado", e ranking dos coeficientes padronizados.

`summarize_results` devolve um dicionário serializável em JSON (métricas, fatores
que mais aumentam/diminuem o risco e tabelas descritivas) com um texto-resumo
para o relatório final.

## Principais resultados até agora

Projeto individual (Eloísa, RA 2325096). Os resultados vêm de duas fontes, e
indico qual é qual:

- **Confirmado na gold real** (pipeline da Aula 12 executado no Glue em
  28/11/2026, consultado no Athena; ver `aula-12-ingestao-preprocessamento/aws-lab/evidencias/2325096/`):
  - **Atraso derruba a nota**: média 4,12 no prazo (4.833 pedidos avaliados),
    3,34 com 1–3 dias, 2,53 com 4–7 e 2,18 com 8+ dias, com 63,47% de notas 1–2
    nessa última faixa (contra 7,95% no prazo).
  - Piores combinações de atraso: Correios na BA (41,29%), Correios no AM
    (39,66%), Correios no CE (39,47%) e Correios em PE (38,89%) — todas no
    Norte/Nordeste.
  - **Alta temporada**: 34,12% de atraso em nov/2025 e 31,55% em dez/2025,
    contra 14–21% nos outros meses.
- **Prévia local** (mesmas regras do ETL reproduzidas em pandas e a mesma
  especificação de modelo treinada no scikit-learn; a prévia acertou exatamente
  os números acima que depois foram confirmados na AWS):
  - 6.490 pedidos com entrega, dos quais **22,4% atrasaram**; atraso por região:
    Nordeste 35,1%, Norte 31,6%, Sudeste 19,3%, Sul 19,1% e Centro-Oeste 17,5%;
    correlação atraso × nota = −0,52.
  - Modelo: **AUC ≈ 0,65** (melhor que o acaso, mas modesto). Com balanceamento o
    recall da classe "atrasado" fica em ≈ 59% (precisão ≈ 32%); sem
    balanceamento a acurácia (0,79) só empatava com a taxa base. Fatores que mais
    aumentaram o risco: canal marketplace, alta temporada, região Nordeste,
    segmento VIP, Correios e prazo estimado longo (a ordem exata pode mudar no
    MLlib, que padroniza todas as variáveis).

As métricas do modelo **ainda não são do MLlib**: tentei rodar `src/analise.py`
com PySpark localmente (Docker), mas a máquina não teve memória suficiente para
gerar a gold e treinar o modelo; a execução no Spark fica para a próxima etapa.

## Iterações e ajustes feitos

- 1ª versão sem pesos: acurácia 0,788 contra taxa base 0,790 e recall de só 6% —
  o modelo praticamente sempre previa "no prazo". Passei a balancear as classes
  com `weightCol` e a reportar AUC, precisão e recall em vez de só acurácia.
- Removi do modelo `prazo_real_dias`, `atraso_dias` e `nota_media`, que só
  existem depois da entrega (vazamento de informação).
- Os coeficientes brutos misturavam escalas (valor em reais × variáveis 0/1);
  adicionei `StandardScaler` para poder comparar o peso dos fatores.
- `handleInvalid="keep"` nos indexadores para o modelo não quebrar com uma
  categoria nova (ex.: UF que não apareceu no treino).

## Próxima etapa (Aula 14)

- Rodar `src/analise.py` no Spark sobre a gold gerada no Glue (por exemplo, como
  um Glue Job no Learner Lab) e registrar as métricas reais do MLlib no lugar da
  prévia acima.
- Montar o dashboard com as tabelas gold: mapa/ranking de atraso por UF e
  transportadora, curva mensal de vendas × atraso (destaque para nov/dez), nota
  por faixa de atraso e cancelamento/devolução por categoria e canal.
- Escrever o relatório final com as recomendações (ex.: rever Correios no
  Nordeste/Norte, prazos estimados mais realistas na alta temporada) e as
  limitações do modelo (AUC modesta: as variáveis disponíveis explicam só parte do
  atraso).
