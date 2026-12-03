# Proposta de Projeto de Big Data

> Preencha cada seção abaixo, substituindo o texto `<PREENCHER>` pelo
> conteúdo real do seu grupo. Não remova os títulos das seções (as
> linhas que começam com `##`).

## Integrantes do Grupo

- Gabriel Carneiro da Silva — RA 6325300

## Problema

A **MercadoFácil**, e-commerce brasileiro de médio porte que vende por app,
site e marketplaces parceiros, tem três sintomas em 2025: **entregas
atrasadas** (sobretudo no Norte/Nordeste e em nov/dez), **avaliações baixas**
concentradas nos pedidos atrasados e **cancelamentos/devoluções** acima da
meta. Os dados existem, mas chegam como um dump bruto e desnormalizado (1
linha = 1 item de pedido), com formatos inconsistentes, duplicados e dados
pessoais (nome, e-mail, CPF). Hoje ninguém consegue responder com segurança
*onde*, *por que* e *quanto custa* o atraso.

O problema é relevante porque o atraso afeta diretamente a reputação (nota no
marketplace), o custo (frete de devolução, reenvio, atendimento) e a receita
dos picos sazonais (Black Friday e Natal), que são os períodos de maior
faturamento e também de maior pressão logística.

## Objetivos

1. **Construir um pipeline de dados confiável** (raw → silver → gold) na AWS,
   com infraestrutura como código (Terraform), que processe os 10.000 itens do
   dump e mande para quarentena, com motivo, o que não puder ser aproveitado.
   Meta: 100% das linhas rastreáveis (silver + quarentena = raw deduplicado).
2. **Medir o problema**: % de itens atrasados por região, estado,
   transportadora e mês, e o efeito do atraso na nota média (faixas: no prazo,
   1–3, 4–7, 8+ dias).
3. **Identificar fatores de cancelamento/devolução** por categoria e canal.
4. **Quantificar a sazonalidade** (Black Friday/Natal) em pedidos, receita e
   atraso.
5. **Treinar um modelo de previsão de atraso** (Spark MLlib) com informações
   disponíveis no momento da compra. Meta: AUC-ROC > 0,70 e ganho sobre o
   baseline.
6. **Entregar um dashboard** (Athena + Superset) com KPIs e no mínimo 6
   gráficos, além de 3 insights com números e uma recomendação de negócio.

## Dataset(s) e Fonte

- **`pedidos_mercadofacil.csv`** (fornecido pela disciplina, dados fictícios):
  10.000 linhas × 33 colunas, cerca de 7,1 mil pedidos, cerca de 2,3 mil
  clientes, jan–dez/2025. Traz pedido, cliente (com PII), destino, produto,
  valores, pagamento, logística e avaliação. É uma base "suja" de propósito:
  datas em 3 formatos e valores relativos ("ontem"), moeda com "R$" e vírgula,
  status em PT/EN, UF por extenso, nulos escritos de 5 formas, notas fora de
  1–5, quantidades negativas e 200 linhas duplicadas.
- **Chuva diária por cidade** — Open-Meteo Historical Weather API (pública,
  sem chave), 2025, 23 cidades.
- **Feriados nacionais 2025** — BrasilAPI (pública, sem chave).

Volume: alguns MB, pequeno para Big Data, mas o pipeline é desenhado para
escalar (Spark distribuído no Glue, Parquet particionado por mês, catálogo
no Glue), e o mesmo código processaria milhões de linhas sem mudanças.

## Ferramentas de Big Data

| Ferramenta | Uso no projeto | Por que faz sentido |
|---|---|---|
| **Amazon S3** | Data lake com as camadas raw, silver, gold e quarentena | Armazenamento barato, durável e desacoplado do processamento |
| **Terraform** | Provisionar bucket, Glue Job, Crawler, Catalog e Athena | Infra reproduzível e destruível (`destroy`) no Learner Lab |
| **AWS Glue Job (PySpark)** | ETL raw → silver → gold | Spark gerenciado (driver/executors sob demanda); EMR Serverless é bloqueado no lab |
| **Spark SQL / DataFrames** | Limpeza, tipagem, deduplicação (`row_number`), agregações gold | API declarativa otimizada pelo Catalyst |
| **Parquet** | Formato das camadas silver e gold | Colunar e comprimido: consultas mais rápidas e baratas no Athena |
| **Glue Crawler + Data Catalog** | Catalogar as tabelas geradas | Metastore estilo Hive, consultável por SQL |
| **Amazon Athena** | Consultas SQL e views gold | SQL serverless sobre o data lake (equivalente ao Hive/Impala da aula 09) |
| **Spark MLlib** | Modelo de previsão de atraso (Regressão Logística x Random Forest) | ML distribuído sobre o mesmo DataFrame do ETL |
| **Apache Superset** | Dashboard interativo para a diretoria | BI open source conectado ao Athena |

Ferramentas avaliadas e **não** usadas: Kafka (o dado chega em lote, não em
streaming) e MongoDB/Cassandra (o problema é analítico, não transacional).

## Cronograma

| Aula | Etapa | Entregáveis |
|---|---|---|
| 11 | Definição e planejamento | Esta proposta; exploração inicial da base e lista de problemas de qualidade |
| 12 | Ingestão e pré-processamento | Terraform (S3, Glue Job, Crawler, Catalog, Athena); ETL PySpark raw → silver/quarentena → gold; `REGRAS_SILVER.md`; job `SUCCEEDED` e consulta no Athena |
| 13 | Análise e modelos | Modelo MLlib de previsão de atraso, métricas vs. baseline, importância das features, análise descritiva por região/transportadora/sazonalidade |
| 14 | Visualização e conclusão | Views gold no Athena, dashboard no Superset (6+ gráficos e filtro), `FINAL_REPORT.md`, pitch de 8 min e `terraform destroy` |
