# Checkpoint de Progresso - Aula 12: Ingestão e Pré-processamento

Aluna: Fernanda Tavares (RA 4025109)

## O que foi feito nesta etapa

Construí o código do pipeline raw → silver → gold. A infra Terraform (`aws-lab/infra/`) cria o bucket S3 via AWS CLI, envia o CSV para `raw/` e o script para `scripts/`, e declara o Glue Database, o Glue Job (`glueetl`, Glue 4.0, LabRole) e o Glue Crawler. O ETL PySpark (`aws-lab/job/etl_medalhao.py`) limpa e tipa os dados (silver), manda linhas inaproveitáveis para a quarentena com o motivo e gera 4 tabelas gold (atraso por região/transportadora, nota por faixa de atraso, cancelamento/devolução por categoria e canal, vendas mensais). As regras estão em `aws-lab/REGRAS_SILVER.md`. Rodei o ETL localmente com PySpark 3.5.1: 10.000 linhas no raw, 291 na quarentena, 9.509 na silver.

Pendente: a execução na AWS (`terraform apply`, Glue Job `SUCCEEDED`, Crawler, consulta no Athena e `terraform destroy`) ainda não foi feita, porque depende das credenciais temporárias do Learner Lab. Os prints e o `JobRunId` serão anexados à PR depois dessa execução.

## Ferramentas efetivamente usadas

- Terraform (provider `aws` 5.31.0, `us-east-1`): define toda a infra, com `terraform_data` + `local-exec` para o bucket.
- AWS CLI: cria e remove o bucket S3 privado, chamado pelo Terraform.
- Amazon S3: camadas raw, silver, gold, quarentena e o script do ETL.
- AWS Glue Job (PySpark): executa o ETL medalhão.
- AWS Glue Crawler e Data Catalog: catalogam silver, gold e quarentena.
- Amazon Athena: consulta das tabelas gold (planejado para a execução na AWS).
- PySpark 3.5.1 local: validação do ETL sobre o CSV completo.

## Dificuldades encontradas

A base é suja de propósito: datas em três formatos, valores monetários com `R$` e vírgula ou ponto, categorias truncadas (`Mod`, `Pe`), status em inglês e português, nulos escritos de várias formas (`-`, `N/A`, `NULL`) e 200 linhas duplicadas. Resolvi levantando os padrões de cada coluna antes de escrever as regras e documentando cada uma no `REGRAS_SILVER.md`. Outra dificuldade foi decidir o que descartar: preferi a quarentena com motivo em vez de apagar linhas. Para a LGPD, nome e e-mail ficam fora da silver e o CPF vira hash. No ambiente local, o PySpark não roda no Python 3.14, então usei o Python 3.11 para validar o ETL.

## Próxima etapa (Aula 13)

Executar e anexar as evidências da AWS (apply, JobRunId, Athena, destroy). Depois, a partir da camada gold, analisar os fatores do atraso (região, transportadora, centro de distribuição, sazonalidade de nov/dez), medir a relação entre atraso e nota (a nota média cai de cerca de 4,2 no prazo para cerca de 2,2 com 8 dias ou mais de atraso) e modelar a probabilidade de atraso e de cancelamento/devolução por categoria e canal.
