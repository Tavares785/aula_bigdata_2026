# Regras da camada silver - MercadoFácil (Aula 12)

Aluna: Fernanda Tavares (RA 4025109). Implementação: `aws-lab/job/etl_medalhao.py`.

Resultado da execução local do ETL sobre o CSV fornecido (PySpark 3.5.1, sem AWS):
10.000 linhas no raw, 200 duplicatas exatas removidas, 291 linhas na quarentena e
9.509 linhas na silver (`10.000 - 200 - 291`).

## Arquitetura medalhão

- **raw (bronze)**: `s3://<bucket>/raw/pedidos_mercadofacil.csv`, enviado pelo Terraform sem alteração.
- **silver**: `s3://<bucket>/silver/pedidos_itens/` (Parquet), 1 linha por item de pedido, tipado e padronizado.
- **quarentena**: `s3://<bucket>/quarentena/pedidos_itens/` (Parquet), linhas originais (todas as colunas como texto) mais a coluna `motivo_quarentena`.
- **gold**: `s3://<bucket>/gold/<tabela>/` (Parquet), ver o final deste documento.

Valores nulos disfarçados (`""`, `-`, `N/A`, `NULL`, `null`, em qualquer caixa) são tratados como nulo antes de qualquer regra.

## Problemas encontrados no raw e regra aplicada

| # | Problema encontrado no raw | Regra aplicada na silver |
|---|---|---|
| 1 | 200 linhas duplicadas exatas (10.000 linhas, 9.800 `item_id` distintos). | `dropDuplicates()` em todas as colunas. Se sobrar mais de uma linha com o mesmo `item_id` e conteúdo diferente (`row_number` por `item_id`), a primeira fica e as demais vão para a quarentena com `item_id_duplicado_conflitante`. |
| 2 | Três formatos de data em `data_pedido`, `cliente_data_cadastro` e `data_entrega`: `yyyy-MM-dd`, `dd/MM/yyyy` e `yyyy-MM-dd HH:mm:ss`. | Conversão para `date`. Datas com barra são lidas como dia/mês/ano (existem valores como `30/05/2025`, que só fazem sentido assim). A hora é descartada. |
| 3 | `data_pedido` inválida (17 linhas com o texto `ontem`) ou fora de qualquer formato. | A linha vai para a quarentena com `data_pedido_invalida`, porque sem data não há como alocá-la em período nem calcular prazos. |
| 4 | Valores monetários em formatos mistos: `49.24`, `49,24`, `R$ 49,24`, `R$ 9.999,99`. | Remoção de `R$` e espaços. Se houver vírgula, os pontos são milhares e a vírgula vira ponto decimal. Resultado em `double`. Aplicado a `custo_unitario`, `preco_unitario` e `valor_total`. |
| 5 | `preco_unitario` nulo ou não positivo. | Quarentena com `preco_unitario_invalido`, pois o item não tem valor confiável. |
| 6 | `quantidade` nula, `-`, zero ou negativa (`0`, `-1`, `-2`). | Quarentena com `quantidade_invalida`. Só aceita inteiro de 1 a 1000. |
| 7 | `valor_total` ausente (`-`). | Recalculado como `quantidade * preco_unitario * (1 - desconto_pct/100)`, arredondado a 2 casas, com desconto nulo tratado como 0. A coluna `valor_total_imputado = true` marca essas linhas. |
| 8 | `desconto_pct` com e sem `%` (`10`, `10%`) e nulos disfarçados. | Remove `%` e converte para número. Fora de 0 a 100 ou nulo vira nulo (não se inventa desconto). |
| 9 | `status_pedido` em 13 grafias (`ENTREGUE`, `entregue ` com espaço, `DELIVERED`, `canceled`, `returned`...). | Padronizado em 3 códigos: `entregue`, `cancelado`, `devolvido`. Valor fora do mapa vai para a quarentena com `status_desconhecido`. |
| 10 | `estado` com caixa e espaços diferentes (`sp`, ` SP `) e nome por extenso (`São Paulo`, `Minas Gerais`). | Aparar, e se tiver 2 letras, maiúsculas. Caso contrário, mapa de nome (sem acento, minúsculo) para a UF. |
| 11 | `cidade` com caixa e acentuação diferentes (`BELÉM`, `Belem`, `belém`). | Chave sem acento e minúscula mapeada para a grafia canônica (`Belém`). |
| 12 | `categoria` com caixa diferente, sem acento e truncada (`Eletronicos`, `Mod`, `Pe`, `Casa e Cozinh`, `Beleza e Saúd`). | Chave sem acento e minúscula mapeada, incluindo as variantes truncadas, para as 8 categorias canônicas. Sem correspondência vira `Outros`. |
| 13 | `forma_pagamento` em 13 grafias (`CREDITO`, `Cartão de Crédito`, `cartao credito`, `BOLETO BANCARIO`). | Padronizado em `cartao_credito`, `cartao_debito`, `pix` e `boleto`. |
| 14 | `canal`, `transportadora`, `cliente_segmento` e `centro_distribuicao` com caixa e espaços variados. | Aparar e padronizar caixa (`canal` e `cliente_segmento` em minúsculas, `transportadora` com iniciais maiúsculas, `centro_distribuicao` em maiúsculas). `cliente_segmento` nulo vira `nao_informado`. `centro_distribuicao` nulo continua nulo. |
| 15 | `produto` com caixa variável (`AIR FRYER`, `Air Fryer`). `marca` e `fornecedor` com nulos disfarçados. | `produto` com iniciais maiúsculas. Nulos disfarçados de `marca` e `fornecedor` viram nulo real. |
| 16 | `nota_avaliacao` fora de 1 a 5 (`0`, `-1`, `10`, `99`) e nula em cerca de 11% das linhas. | Fora da faixa ou nula vira nulo. A linha é mantida, pois a nota não é essencial ao pedido. As análises de nota ignoram nulos. |
| 17 | `parcelas`, `prazo_estimado_dias` e `prazo_real_dias` com nulos disfarçados e valores inválidos. | Convertidos para inteiro, e valores fora da faixa (parcelas 1 a 24, prazos 1 a 365) ou nulos viram nulo. |
| 18 | `atraso_dias` inconsistente com os prazos (valores negativos como `-2` e nulos disfarçados). | Recalculado como `max(prazo_real_dias - prazo_estimado_dias, 0)` quando os dois prazos existem, senão nulo. A coluna `atrasado` é `atraso_dias > 0`. A coluna original não é usada. |
| 19 | `comentario` com nulos disfarçados (`N/A`, `NULL`, `-`, vazio) e aspas escapadas. | Nulos disfarçados viram nulo. Leitura do CSV com `quote` e `escape` em `"` e `multiLine`. |
| 20 | Chaves ausentes (`item_id`, `pedido_id`, `cliente_id`). | Quarentena (`item_id_ausente`, `pedido_id_ausente`, `cliente_id_ausente`). Não ocorreram neste arquivo. |

## Dados pessoais (LGPD)

- `cliente_nome` e `cliente_email` não vão para a silver nem para a gold (minimização). Continuam apenas no raw, que deve ter acesso restrito.
- `cliente_cpf` é reduzido aos dígitos e, se tiver 11, vira `cliente_cpf_hash` (SHA-256). CPF ausente ou inválido vira nulo. O CPF em claro não é gravado.
- `cliente_id` é mantido como identificador pseudonimizado para análises por cliente.
- A quarentena guarda a linha original, então também contém dados pessoais e precisa do mesmo controle de acesso do raw.

## Quarentena

Linhas que não podem ser aproveitadas são gravadas, nunca descartadas em silêncio. Motivos possíveis:
`item_id_ausente`, `pedido_id_ausente`, `cliente_id_ausente`, `data_pedido_invalida`, `status_desconhecido`,
`quantidade_invalida`, `preco_unitario_invalido`, `item_id_duplicado_conflitante`.
Vários motivos na mesma linha vêm separados por `;`. Na execução local: `preco_unitario_invalido` 95,
`quantidade_invalida` 145, `data_pedido_invalida` 47, `quantidade_invalida;preco_unitario_invalido` 3 e
`data_pedido_invalida;preco_unitario_invalido` 1.

## Gold

Tabelas de negócio calculadas a partir da silver:

1. `atraso_por_regiao_transportadora`: por estado, transportadora e centro de distribuição, itens entregues, itens atrasados, `pct_atraso`, atraso médio e nota média. Responde onde e com quem o atraso se concentra.
2. `nota_por_faixa_atraso`: por faixa de atraso (no prazo, 1-3, 4-7, 8+ dias), nota média e percentual de notas 1 e 2. Responde qual a relação entre atraso e nota. Na execução local a nota média cai de 4,24 (no prazo) para 2,22 (8+ dias).
3. `cancelamento_devolucao_categoria_canal`: por categoria e canal, itens, cancelados, devolvidos e percentuais.
4. `vendas_mensais`: por mês, pedidos, itens, receita de itens entregues, `pct_atraso` e `pct_cancel_devol`. Mostra o efeito da sazonalidade (nov/dez).
