# Proposta de Projeto de Big Data

> Preencha cada seção abaixo, substituindo o texto `<PREENCHER>` pelo
> conteúdo real do seu grupo. Não remova os títulos das seções (as
> linhas que começam com `##`).

## Integrantes do Grupo

- Eloísa — RA 2325096 (projeto individual: realizo sozinha todas as etapas, da Aula 11 à 14)

## Problema

A MercadoFácil, e-commerce brasileiro que vende por app, site e parceiros de
marketplace, registrou em 2025 três sintomas ligados entre si: aumento dos
**atrasos de entrega** (principalmente no Norte/Nordeste e em novembro/dezembro),
**avaliações baixas** concentradas em pedidos atrasados e **cancelamentos e
devoluções** acima da meta. A empresa não sabe quais fatores (região,
transportadora, centro de distribuição, canal, categoria, sazonalidade) mais pesam
em cada problema, e os dados que poderiam responder isso chegam como um dump bruto,
desnormalizado e sujo, com dados pessoais de clientes.

O projeto vai responder: (1) quais fatores mais explicam o atraso e se dá para
prever pedidos com risco de atraso; (2) qual a relação entre atraso e nota;
(3) quais categorias, canais e estados concentram cancelamentos e devoluções;
(4) como a alta temporada (Black Friday e Natal) afeta vendas e logística.

## Objetivos

1. Construir na AWS (via Terraform) um pipeline medalhão raw → silver → gold que
   trate os problemas de qualidade da base com regras documentadas, quarentena das
   linhas não aproveitáveis e remoção dos dados pessoais (LGPD).
2. Entregar pelo menos duas tabelas gold consultáveis no Athena que respondam às
   perguntas de negócio acima.
3. Medir a taxa de atraso por região, UF, transportadora e mês, e comparar a nota
   média de pedidos no prazo com a de pedidos atrasados por faixa de atraso.
4. Treinar com Spark MLlib um classificador de risco de atraso e avaliá-lo por AUC
   (meta: AUC ≥ 0,60, ou seja, claramente melhor que o acaso), recall da classe
   "atrasado" e acurácia comparada à taxa base, apontando os fatores de maior peso.
5. Na Aula 14, apresentar um dashboard com os indicadores de atraso, nota,
   cancelamento/devolução e sazonalidade, com recomendações para a diretoria.

## Dataset(s) e Fonte

Base única fornecida pelo professor: `pedidos_mercadofacil.csv` (dados sintéticos
de 2025, em `aula-12-ingestao-preprocessamento/data/`). São **10.000 linhas × 33
colunas** (cerca de 3 MB), 1 linha por item de pedido (≈7 mil pedidos e 2,3 mil
clientes), com informações de pedido, cliente, entrega, produto, valores,
pagamento, logística e avaliação, todas como texto. A base é suja de propósito:
200 linhas duplicadas, cinco grafias de nulo, datas em três formatos, valores em
formato `R$ 1.234,56`, categorias com erros de digitação, notas fora da escala e
dados pessoais (nome, e-mail e CPF).

## Ferramentas de Big Data

- **Amazon S3**: data lake com as camadas raw, silver, gold e quarentena — barato e
  separa armazenamento de processamento.
- **Terraform**: infraestrutura como código, reproduzível e destruída ao final
  (o Learner Lab tem orçamento limitado).
- **AWS Glue Job + PySpark (Spark SQL/DataFrames)**: limpeza, padronização,
  deduplicação e agregações em processamento distribuído gerenciado (o EMR
  Serverless é bloqueado no Learner Lab).
- **Glue Crawler/Data Catalog + Amazon Athena** (no papel do Hive das aulas 9–10):
  catálogo de tabelas e SQL direto sobre o Parquet do S3.
- **Spark MLlib**: classificador de risco de atraso (regressão logística) com
  pipeline de features (StringIndexer, OneHotEncoder, VectorAssembler).
- **Visualização (Superset/Zeppelin ou o próprio Athena + gráficos)**: dashboard
  final da Aula 14 sobre as tabelas gold.
- Kafka/Spark Streaming fica como evolução proposta (alerta de atraso em tempo
  real), fora do escopo entregue porque a base é um dump em lote.

## Cronograma

| Etapa | Aula | Entrega |
|---|---|---|
| Definição e planejamento | 11 | Esta proposta |
| Ingestão e pré-processamento | 12 | Terraform + ETL medalhão + `REGRAS_SILVER.md` + execução no Learner Lab |
| Análise e modelos | 13 | Análise de atraso × nota e modelo MLlib de risco de atraso (`src/analise.py`) |
| Visualização e conclusão | 14 | Dashboard, relatório final e apresentação dos insights |
