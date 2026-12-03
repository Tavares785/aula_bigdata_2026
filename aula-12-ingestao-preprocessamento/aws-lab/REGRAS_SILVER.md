# Regras da camada silver — MercadoFácil

Problemas encontrados na exploração do raw (`pedidos_mercadofacil.csv`,
10.000 linhas × 33 colunas, tudo texto) e a regra aplicada em cada um pelo
ETL [`job/etl_mercadofacil.py`](job/etl_mercadofacil.py).

Princípios:

- O **raw não é alterado**: o CSV fica em `raw/` exatamente como chegou.
- A silver é **tipada, padronizada, deduplicada e sem dados pessoais**
  (Parquet, particionada por `mes`).
- Nada é descartado em silêncio: linha que não pode ser aproveitada vai para
  `quarentena/pedidos_quarentena/` com a coluna `motivo_quarentena` (motivos
  separados por `;`).
- Quando um valor ausente pode ser **recalculado de forma determinística** a
  partir de outras colunas, ele é recuperado, e a coluna de flag registra isso
  (`valor_total_corrigido`, `nota_invalida`).

## Problemas e regras

| # | Coluna(s) | Problema encontrado no raw | Regra aplicada na silver |
|---|---|---|---|
| 1 | todas | **200 linhas 100% duplicadas** (mesmo `item_id`) | `dropDuplicates()` nas linhas idênticas e depois `row_number()` por `item_id`, mantendo a linha mais completa: 1 linha por item |
| 2 | todas | Nulo escrito de 5 formas: `""`, `-`, `N/A`, `NULL`, `null` | `trim` + tokens de nulo → `NULL` real antes de qualquer conversão |
| 3 | `data_pedido`, `data_entrega`, `cliente_data_cadastro` | 3 formatos (`2025-03-02`, `02/03/2025`, `2025-03-02 13:24:45`) e o valor relativo `ontem` | Converte `yyyy-MM-dd`, `yyyy-MM-dd HH:mm:ss` (trunca a hora) e `dd/MM/yyyy` para `date`. `ontem` não tem referência confiável e vira `NULL`. Sem `data_pedido` válida → **quarentena** (`data_pedido_invalida`) |
| 4 | `custo_unitario`, `preco_unitario`, `valor_total` | Moeda misturada: `47.60`, `91,67`, `R$ 163,95`, `R$ 1.234,56` | Remove `R$` e espaços; se tem vírgula, `.` é milhar e `,` é decimal. Resultado `decimal(12,2)` |
| 5 | `valor_total` | 49 valores **negativos** e cerca de 80 nulos | Recalculado = `preco_unitario × quantidade × (1 − desconto_pct/100)`, com `valor_total_corrigido = true`. Se não der para recalcular → **quarentena** |
| 6 | `quantidade` | `0`, `-1`, `-2` e nulos | Quantidade ≤ 0 ou nula não tem correção segura → **quarentena** (`quantidade_invalida`) |
| 7 | `preco_unitario` | Cerca de 100 nulos | Sem preço não há receita confiável → **quarentena** (`preco_invalido`) |
| 8 | `desconto_pct` | `10` e `10%` misturados; cerca de 300 nulos | Remove `%` e converte para inteiro; nulo é recalculado a partir de `1 − valor_total / (preço × qtd)` |
| 9 | `status_pedido` | 13 grafias: `ENTREGUE`, `entregue `, `DELIVERED`, `canceled`, `returned`... | Mapa para 3 valores: `entregue`, `cancelado`, `devolvido`. Status fora do mapa → **quarentena** (`status_desconhecido`) |
| 10 | `estado` | UF em caixa variada, com espaços e **por extenso** (`São Paulo`, `Pará`, `Distrito Federal`) | Nome por extenso → sigla; resto em maiúsculas. Coluna nova `regiao` derivada da UF. UF fora da lista → **quarentena** |
| 11 | `cidade` | 75 grafias para 23 cidades (`SÃO PAULO`, `Sao Paulo`, `belem`, `Niteroi`) | Chave sem acento e em minúsculas → nome canônico acentuado (`São Paulo`, `Belém`, `Niterói`) |
| 12 | `categoria` | Caixa variada, sem acento e **truncada** (`Mod`, `Esport`, `Casa e Cozinh`, `Pe`, `Eletrônico`) | Comparação por prefixo sem acento → 8 categorias canônicas (`Eletrônicos`, `Moda`, `Casa e Cozinha`, `Esporte`, `Beleza e Saúde`, `Livros`, `Brinquedos`, `Pet`) |
| 13 | `canal`, `transportadora`, `cliente_segmento` | Caixa e espaços variados (`APP`, `app `, `CORREIOS`, ` vip `) | `trim` + minúsculas (canal, segmento) ou nome canônico (`Correios`, `Loggi`, `Jadlog`, `Entrega Própria`). Segmento nulo → `nao_informado` |
| 14 | `forma_pagamento` | 13 grafias (`CREDITO`, `Cartão de Crédito`, `cartao credito`, `BOLETO BANCARIO`, `Pix`...) | Mapa para `cartao_credito`, `cartao_debito`, `pix`, `boleto` |
| 15 | `parcelas` | Cerca de 200 nulos | Pix, boleto e débito são sempre à vista → `1`. Crédito sem parcela fica `NULL` |
| 16 | `marca`, `fornecedor` | Cerca de 200 nulos cada | Herdados do próprio `sku` (cada SKU tem uma única marca/fornecedor no restante da base) |
| 17 | `centro_distribuicao` | Cerca de 190 nulos | Derivado da região de destino (`CD-<REGIÃO>`), a mesma regra observada nas linhas preenchidas |
| 18 | `prazo_real_dias`, `data_entrega` | Nulos em itens entregues; preenchidos em cancelados | Para entregue/devolvido: `prazo_real` = `datediff(data_entrega, data_pedido)` quando ausente, e `data_entrega` = `data_pedido + prazo_real` quando ausente. Para **cancelado**: logística = `NULL` (o item não saiu) |
| 19 | `atraso_dias` | 54 valores **negativos** (`-1`, `-2`), cerca de 900 nulos, e cerca de 2% inconsistente com os prazos | **Recalculado** = `max(prazo_real − prazo_estimado, 0)`; se não houver prazo real, usa o valor bruto ≥ 0. Coluna nova `atrasado` (bool) |
| 20 | `nota_avaliacao` | Valores fora da escala: `0`, `-1`, `10`, `99` | Só 1–5 é aceita; fora disso → `NULL` com `nota_invalida = true` (o item continua válido). Cancelado não tem nota |
| 21 | `cliente_nome`, `cliente_email`, `cliente_cpf` | **Dados pessoais** (LGPD), com CPF em 2 formatos e lixo (`N/A`, `-`) | **Removidos** da silver, da quarentena e da gold. A análise usa só `cliente_id` (pseudônimo). O CPF bruto fica restrito ao `raw/` (bucket privado) |
| 22 | `comentario` | Texto livre com `N/A`, `-`, vazio | Tokens de nulo → `NULL`; texto mantido para NLP futuro (não contém PII estruturada) |

## Motivos de quarentena

| Motivo | Quando |
|---|---|
| `id_ausente` | `pedido_id` ou `item_id` nulos |
| `data_pedido_invalida` | data em formato desconhecido ou relativa (`ontem`) |
| `status_desconhecido` | status fora do mapa |
| `uf_desconhecida` | UF fora das 11 atendidas pela operação (AM, PA, BA, CE, PE, DF, MG, RJ, SP, PR, RS) |
| `categoria_desconhecida` | categoria sem correspondência |
| `quantidade_invalida` | quantidade nula ou ≤ 0 |
| `preco_invalido` | preço nulo ou ≤ 0 |
| `valor_total_irrecuperavel` | valor total ausente/negativo e sem dados para recalcular |

## Resultado da execução

O job imprime no log do driver (CloudWatch `/aws-glue/jobs/output`) o total de
linhas do raw, da silver e da quarentena, além da contagem por motivo de
quarentena. A conferência é **raw deduplicado = silver + quarentena**. Pela
exploração, espera-se cerca de 9.800 itens únicos, com algumas centenas indo
para a quarentena (principalmente `quantidade_invalida`, `preco_invalido` e
`data_pedido_invalida`). Os números da execução no Glue vão no print do
`JobRunId` e na consulta 2 de `scripts/consultas_athena.sql`.

**Execução local de validação** (mesmo script, PySpark 3.5 em Docker, sem o
SDK do Glue):

| Etapa | Linhas |
|---|---|
| raw | 10.000 |
| duplicados removidos | 200 |
| silver | 9.509 itens (6.927 pedidos, 01/01 a 31/12/2025) |
| quarentena | 291 |

Conferência: 9.509 + 291 = 9.800 = raw deduplicado.

| Motivo de quarentena | Linhas |
|---|---|
| `quantidade_invalida` | 143 |
| `preco_invalido` | 94 |
| `data_pedido_invalida` | 47 |
| `quantidade_invalida;preco_invalido` | 3 |
| `quantidade_invalida;valor_total_irrecuperavel` | 2 |
| `preco_invalido;valor_total_irrecuperavel` | 1 |
| `data_pedido_invalida;preco_invalido` | 1 |

Checagens da silver depois do ETL: 3 status, 8 categorias, 3 canais, 4
transportadoras, 4 formas de pagamento, 11 UFs, 23 cidades, 5 CDs. Zero
`marca`/`fornecedor` nulos e zero `atraso_dias` negativo. 147 `valor_total`
recalculados e 55 notas inválidas anuladas. Cada SKU tem uma única
marca/fornecedor. Itens cancelados ficam sem logística e sem nota. Nenhuma
coluna de PII na silver nem na quarentena.

## Camada gold

| Tabela | Pergunta de negócio |
|---|---|
| `gold/atraso_logistica` | Onde (região/UF) e com quem (transportadora) atrasa mais, mês a mês? |
| `gold/atraso_nota` | Quanto cada faixa de atraso custa em nota média e em % de notas ≤ 2? |
| `gold/problemas_categoria_canal` | Quais categorias e canais têm mais cancelamento e devolução? |
| `gold/vendas_diarias` | Como Black Friday e Natal afetam pedidos, receita, ticket e atraso? |
