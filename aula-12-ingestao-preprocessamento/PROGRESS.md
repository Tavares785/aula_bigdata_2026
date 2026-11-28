# Checkpoint de Progresso - Aula 12: Ingestão e Pré-processamento

> Preencha cada seção, substituindo `<PREENCHER>`. Não remova os
> títulos (`##`).

## O que foi feito nesta etapa

Projeto individual (Eloísa, RA 2325096). Construí do zero o pipeline medalhão da
MercadoFácil em `aws-lab/` e o executei de ponta a ponta no Learner Lab:

- **Infra (Terraform, `aws-lab/infra/`)**: bucket S3 privado criado via AWS CLI
  (`terraform_data` + `local-exec`, com destroy que esvazia e remove o bucket),
  upload do CSV para `raw/` e do ETL para `scripts/` pelo próprio Terraform,
  `aws_glue_catalog_database`, `aws_glue_job` (glueetl, Glue 4.0, LabRole) com os
  caminhos das camadas como argumentos e `aws_glue_crawler` com um `s3_target`
  por tabela. Provider fixado em 5.31.0, região us-east-1, sem roles/policies IAM.
- **ETL (`aws-lab/job/etl_mercadofacil.py`)**: raw (CSV intacto) → silver
  (Parquet particionado por `ano_mes`, 24 regras documentadas em
  `aws-lab/REGRAS_SILVER.md`, dados pessoais removidos) + quarentena com motivo →
  5 tabelas gold: `gold_pedidos_entrega` (1 linha por pedido),
  `gold_entregas_uf_transportadora`, `gold_nota_por_faixa_atraso`,
  `gold_cancelamentos_categoria_canal` e `gold_vendas_mensais`.
- **Scripts (`aws-lab/scripts/`)**: `run_job.sh` (limpa as saídas, dispara o job e
  acompanha até `SUCCEEDED`), `rodar_crawler.sh` e `consultar_athena.sh`.

Execução real (28/11/2026): `terraform apply` criou 5 recursos; o Glue Job
terminou em `SUCCEEDED` (JobRunId `jr_85b6185c…6537031`); o Crawler catalogou as
7 tabelas; no Athena, a silver ficou com **9.620** itens e a quarentena com as
**380** linhas restantes das 10.000 do raw (200 por `item_id_duplicado`, 140 por
`quantidade_invalida` e as demais por data, preço ou desconto inválidos); por fim,
`terraform destroy` removeu os 5 recursos. Prints e saídas em
`aws-lab/evidencias/2325096/`.

Primeiros resultados da gold: a nota média cai de 4,12 (no prazo) para 2,18
(8+ dias de atraso, com 63% de notas 1–2); as piores combinações de atraso são
Correios na BA (41%) e no AM (40%); nov e dez de 2025 tiveram 34% e 32% de atraso,
contra 14–21% nos outros meses.

## Ferramentas efetivamente usadas

- **Terraform** (provider aws 5.31.0): provisiona e destrói toda a infra.
- **AWS CLI**: cria/remove o bucket (contorna a SCP do Learner Lab) e envia arquivos.
- **Amazon S3**: armazena as camadas raw, silver, gold e quarentena.
- **AWS Glue Job + PySpark**: limpeza, tipagem, deduplicação (`row_number` por
  `item_id`), padronização e agregações da gold.
- **Glue Crawler + Data Catalog**: transforma as pastas Parquet em tabelas.
- **Amazon Athena**: consultas SQL de conferência das camadas.
- **pandas** (local): exploração da base suja e conferência prévia das regras.

## Dificuldades encontradas

- **Qualidade dos dados**: cinco grafias de nulo, datas em três formatos (e
  valores como `ontem` e `0000-00-00`), dinheiro em formato brasileiro (`R$ 1.294,34`),
  34 grafias de categoria e status em português e inglês. Resolvi com funções de
  limpeza reutilizáveis e dicionários de domínio, e usei o SKU (que determina
  categoria, produto, marca e fornecedor) e a região (que determina o CD) para
  completar nulos sem chutar valores.
- **Campos derivados incoerentes**: `valor_total` e `atraso_dias` informados não
  batiam com preço/quantidade/desconto e com os prazos, então passaram a ser sempre
  recalculados, com uma coluna de auditoria (`valor_total_divergente`).
- **Learner Lab**: o recurso de bucket do provider falha por causa da SCP; segui
  o padrão das aulas anteriores (bucket via AWS CLI e LabRole por ARN).
- **Windows**: o Terraform executa o `local-exec` pelo `cmd` no Windows, onde os
  comandos em bash quebravam; os provisioners passaram a declarar
  `interpreter = ["bash", "-c"]` (rodando pelo Git Bash).
- **LGPD**: decidi não levar nome, e-mail e CPF para a silver nem para a
  quarentena; o cliente segue apenas pelo `cliente_id`.

## Próxima etapa (Aula 13)

Usar a tabela `gold_pedidos_entrega` para: (1) treinar com Spark MLlib um
classificador de **risco de atraso** (regressão logística, com região/UF,
transportadora, canal, categoria principal, prazo estimado, quantidade de itens e
alta temporada como features), avaliado por AUC e acurácia contra a taxa base;
(2) medir a **relação entre atraso e nota** e identificar os fatores que mais pesam
no atraso, para alimentar os dashboards da Aula 14.
