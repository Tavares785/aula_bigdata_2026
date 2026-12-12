# Proposta de Projeto de Big Data

## Integrantes do Grupo

Substitua esta linha pela lista de nomes completos (e RA) dos integrantes
do grupo antes de abrir a Pull Request — a entrega é uma PR por grupo.

## Problema

O e-commerce MercadoFácil apresentou, em 2025, atrasos de entrega
concentrados no Norte/Nordeste e nos meses de novembro e dezembro,
avaliações baixas associadas a pedidos atrasados e cancelamentos e
devoluções acima da meta. O projeto investiga, com os dados de pedidos
(brutos e tratados) cruzados com chuva e feriados reais de 2025, onde e por
que as entregas atrasam, quanto o atraso custa em nota e em
cancelamento/devolução e como a sazonalidade (Black Friday e Natal)
pressiona vendas e logística.

## Objetivos

1. Construir o pipeline de dados na AWS (Terraform + Glue + S3 + Athena)
   levando o dado da camada raw até tabelas de negócio na gold.
2. Quantificar o atraso por região, transportadora, categoria e canal, e o
   efeito do atraso na nota de avaliação dos clientes.
3. Medir cancelamentos e devoluções por categoria/canal e a sazonalidade
   de vendas (Black Friday e Natal), incluindo o efeito de chuva e
   feriados sobre o atraso.
4. Entregar um dashboard interativo (Superset) com filtros e um relatório
   final com insights numerados e recomendação de negócio.

## Dataset(s) e Fonte

Base principal: `pedidos_mercadofacil.csv` (10.000 linhas; 1 linha = 1 item
de pedido, jan–dez/2025), fornecida pelo professor, com versão tratada
(`pedidos_mercadofacil_tratado.csv`) para a etapa final. Dados de apoio
reais de 2025 obtidos de APIs públicas sem chave: chuva diária por cidade
(Open-Meteo Archive) e feriados nacionais (BrasilAPI), já materializados
em `chuva_diaria.csv` e `feriados.csv`.

## Ferramentas de Big Data

S3 (camadas raw/silver/gold em Parquet) e Glue Job/Crawler (PySpark em
escala gerenciada), ambos provisionados com Terraform; Spark SQL/DataFrames
para o processamento e as agregações das camadas gold; Athena (engine SQL
sobre o Glue Catalog) para as consultas analíticas e views; e Apache
Superset conectado ao Athena para o dashboard interativo final.

## Cronograma

- Aula 12 — ingestão e pré-processamento: infra Terraform + ETL medalhão
  (silver com regras documentadas e quarentena; gold com tabelas de
  negócio), crawler e validação no Athena.
- Aula 13 — análise e modelos: agregações/estatísticas de atraso x nota,
  logística e problemas por categoria/canal sobre a gold.
- Aula 14 — visualização e conclusão: views gold no Athena, dashboard
  Superset com filtros, relatório final com insights numerados e pitch.
