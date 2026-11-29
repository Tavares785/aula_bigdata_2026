# Proposta de Projeto de Big Data

## Integrantes do Grupo

- Nicolas de Jesus Silva (RA 6325171).

## Problema

A MercadoFácil, um e-commerce fictício, quer entender onde suas entregas atrasam, como o atraso se relaciona com notas e devoluções e quando reforçar a operação. O atraso pode afetar a satisfação do cliente, aumentar a carga do atendimento e pressionar a logística nas datas de maior demanda.

## Objetivos

- Construir um pipeline reproduzível que valide a base bruta e gere duas tabelas de indicadores, com regras de limpeza documentadas.
- Medir a taxa de atraso por região, transportadora e mês e comparar a nota média e a taxa de devolução por faixa de atraso. Exibir os denominadores para identificar recortes com pouca observação.
- Entregar um painel com indicadores, série temporal, comparações regionais e filtros. A apresentação final deve propor uma ação de negócio a partir dos resultados.

## Dataset(s) e Fonte

A base didática da MercadoFácil está no repositório da disciplina. O arquivo da Aula 12 tem aproximadamente 10 mil linhas, uma por item de pedido, incluindo produto, pagamento, logística e avaliações de 2025. Os registros são sintéticos. As colunas com dados pessoais simulados serão excluídas da camada analítica.

Na Aula 14, a base tratada fornecida pelo professor será cruzada com os arquivos de chuva histórica do Open-Meteo e de feriados nacionais da BrasilAPI. O cruzamento permite explorar associações com atrasos e picos de demanda na simulação.

## Ferramentas de Big Data

Terraform descreve a infraestrutura do AWS Academy. Amazon S3 armazena o CSV bruto e as camadas tratadas, e PySpark no AWS Glue tipa, deduplica e agrega os registros em Parquet. O Glue Data Catalog registra os esquemas para consultas no Athena. Spark SQL resume os indicadores na Aula 13 e o Apache Superset apresenta os resultados ao público de negócio.

## Cronograma

| Aula | Etapa | Resultado esperado |
| --- | --- | --- |
| 11 | Definir escopo, fontes e critérios | Proposta revisável |
| 12 | Ingerir e limpar pedidos | Camadas raw, silver, quarentena e duas tabelas gold |
| 13 | Analisar logística e experiência | Taxas, amostras e recomendações preliminares |
| 14 | Visualizar e apresentar | Dashboard, relatório final e apresentação |
