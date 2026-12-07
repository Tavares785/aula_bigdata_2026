# Evidências — Aula 14 (Eloísa Brandão, RA 2325096)

Todos os prints são de execuções reais, feitas em 07/12/2026 no AWS Learner Lab
(us-east-1). Antes de publicar, mascarei o ID da conta AWS e o IP público
(`XXXXXXXXXXXX` / `X.X.X.X`). Nenhuma senha, token ou credencial aparece nas imagens.

| Arquivo | O que mostra |
|---|---|
| `01-terraform-apply.png` | Final da saída do `terraform apply`: upload dos CSVs para o S3, criação do Glue Catalog (banco e 3 tabelas), do workgroup do Athena e da EC2 do Superset, com **"Apply complete! Resources: 8 added"** e os outputs. Imagem gerada a partir do log do terminal (Git Bash), com conta e IP mascarados. |
| `02-athena-consulta.png` | Console do Athena (workgroup `wg-aula14-mercadofacil-2325096`, banco `mercadofacil_aula14`) com o resultado de `SELECT * FROM vw_atraso_nota ORDER BY 1`: no prazo 6964 avaliações / nota 4.39; 1–3 dias 496 / 3.59; 4–7 dias 738 / 2.35; 8+ dias 140 / 1.24. |
| `03-dashboard-superset.png` | Dashboard completo no Superset 3.1.3, "MercadoFácil 2025 — Entregas, Avaliações e Sazonalidade": 4 Big Numbers, linha diária, tabela de feriados, barras (atraso × nota, devolução, transportadora, estado, chuva), barras agrupadas (chuva × região), barras empilhadas (cancelamento/devolução por categoria) e área (receita mensal por categoria). Painel de filtros nativos (Região e Categoria) à esquerda. |
| `03b-dashboard-filtro-regiao-norte.png` | O mesmo dashboard com o filtro nativo **Região = Norte** aplicado. Os dois gráficos no escopo do filtro (estado e chuva × região) mostram o ícone de filtro ativo e só os dados do Norte: PA 25,5 % e AM 22,9 %; chuva de 14,7 % (sem chuva) a 31,7 % (muito forte). |
| `04-terraform-destroy.png` | Final da saída do `terraform destroy` com **"Destroy complete! Resources: 7 destroyed"**. As 243 linhas repetidas de `delete: s3://...` foram resumidas numa linha. |

**Nota sobre o destroy:** a primeira execução do `terraform destroy` removeu a EC2
do Superset e parou num timeout de rede ao consultar a API do EC2. Rodei o
comando de novo, ele removeu os 7 recursos restantes e terminou com
"Destroy complete!". Depois, conferi pela AWS CLI que a instância estava
`terminated`, que o bucket não existia mais (404) e que o banco do Glue e o
workgroup do Athena tinham sido removidos. O `terraform state list` ficou vazio.
