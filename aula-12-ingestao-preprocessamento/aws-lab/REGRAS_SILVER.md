# Regras da camada silver — pipeline MercadoFácil

Base de entrada: `data/pedidos_mercadofacil.csv` (camada **raw**, gravada no S3
sem nenhuma alteração), 10.000 linhas × 33 colunas, todas como texto.
As contagens abaixo foram obtidas na exploração do CSV bruto (antes de qualquer
tratamento). As regras são implementadas em `job/etl_mercadofacil.py`.

## Princípios

- **Nada é descartado em silêncio**: toda linha que não pode ser aproveitada vai
  para `quarentena/quarentena_itens/` com as colunas originais (texto bruto, sem
  dados pessoais) e a coluna `motivo_quarentena` (vários motivos separados por `;`).
- **Corrigir antes de descartar**: quando a própria base permite reconstruir um
  valor de forma determinística (ex.: data de entrega a partir do prazo real), ele
  é reconstruído; só vai para a quarentena o que não tem como ser recuperado.
- **Uma única regra por campo derivado**: `valor_total` e `atraso_dias` são sempre
  recalculados na silver, em vez de confiar no valor informado.
- **Grão da silver**: 1 linha = 1 item de pedido (`item_id` único), particionada
  por `ano_mes` (mês do pedido).

## Problemas encontrados e regra aplicada

| # | Problema encontrado no raw | Exemplos / volume | Regra aplicada na silver |
|---|---|---|---|
| 1 | Linhas duplicadas | 200 linhas 100% idênticas (mesmo `item_id`) | Mantém a 1ª ocorrência de cada `item_id` (`row_number` por `item_id`); as repetições vão para a quarentena com motivo `item_id_duplicado`. |
| 2 | Cinco grafias diferentes de nulo | `""`, `null`, `NULL`, `N/A`, `-` em 16 colunas (ex.: `atraso_dias` 1.145, `desconto_pct` 300, `preco_unitario` 101) | `trim` + comparação sem caixa com a lista de tokens nulos → `null` real. |
| 3 | Espaços extras e caixa inconsistente | `"entregue "`, `" SP "`, `APP`, `"  Produto ok  "`, nomes em CAIXA ALTA | `trim` em todos os campos texto; comparações feitas sobre uma chave minúscula e sem acento. |
| 4 | Datas em formatos misturados e inválidas | `data_pedido`: 2.024 em `DD/MM/AAAA`, 804 com hora, 17 `ontem`, 13 `0000-00-00` (o mesmo vale para `data_entrega` e `cliente_data_cadastro`) | Aceita `AAAA-MM-DD`, `AAAA-MM-DD hh:mm:ss` e `DD/MM/AAAA` → `date`. Datas relativas, zeradas ou fora de 2015–2026 viram `null`. `data_pedido` nula é preenchida com a data dos outros itens do mesmo pedido; se não houver, quarentena `data_pedido_invalida`. |
| 5 | Valores monetários como texto em formato brasileiro | `R$ 1.294,34`, `169,36` (≈3.900 linhas em cada coluna de valor) | Remove `R$` e espaços; se há vírgula, ponto é milhar e vírgula é decimal → `double`. |
| 6 | Desconto com e sem `%` | `10%` (2.932 linhas) e `10` | Remove `%` → `double` em pontos percentuais. Fora de 0–99 → quarentena `desconto_invalido`. |
| 7 | Desconto ausente | 300 nulos | Reconstruído por `(1 − valor_total / (preço × qtd)) × 100` quando os três existem; senão, quarentena `desconto_invalido`. |
| 8 | Preço unitário ausente | 101 nulos | Reconstruído por `valor_total / (qtd × (1 − desconto))`; se não for possível, quarentena `preco_invalido`. |
| 9 | Quantidade nula, zero ou negativa | 99 nulos, 13 zeros, 37 negativos | Não há como inferir a quantidade → quarentena `quantidade_invalida`. |
| 10 | `valor_total` incoerente | 37 negativos, centenas que não batem com preço × qtd × (1 − desconto) | Sempre recalculado: `round(preço × qtd × (1 − desconto/100), 2)`. A coluna `valor_total_divergente` marca as linhas cujo valor informado era diferente (auditoria). |
| 11 | Categoria com caixa, acento e erros de digitação | 34 grafias para 8 categorias (`Mod`, `Eletronico`, `Casa e Cozinh`, `Pe`, `LIVROS`...) | Dicionário de grafias → 8 categorias oficiais; como o SKU determina a categoria, prevalece a categoria mais frequente do SKU. |
| 12 | Produto, marca e fornecedor inconsistentes ou nulos | 58 grafias para 29 produtos; 218 marcas e 307 fornecedores nulos | O SKU determina esses atributos: usa-se o valor mais frequente do SKU (corrige caixa e completa nulos). |
| 13 | Custo unitário em formatos misturados | `73.04`, `R$ 73,04`, `73,04` | Mesma conversão monetária da regra 5; custo nulo é completado com o custo mais frequente do SKU. Gera `margem_bruta = valor_total − custo × qtd`. |
| 14 | Estado (UF) em 44 grafias | `sp`, `" SP "`, `São Paulo`, `Pará`, `Minas Gerais` | Nome por extenso → sigla; sigla em maiúsculas validada contra as 27 UFs; adiciona `regiao`. UF inválida → quarentena `uf_invalida`. |
| 15 | Cidade em 75 grafias para 23 cidades | `SÃO PAULO`, `Sao Paulo`, `belém`, `Niteroi` | Chave sem acento/caixa → nome oficial com acentos; cidade desconhecida → `initcap`. |
| 16 | Domínios com grafias variadas (inclusive em inglês) | `status_pedido` 13 grafias (`DELIVERED`, `canceled`, `returned`...); `canal` 12; `forma_pagamento` 13 (`CREDITO`, `Cartão de Crédito`, `cartao credito`...); `transportadora` 12; `cliente_segmento` 14 | Mapeamento para domínios fechados: status {entregue, cancelado, devolvido}; canal {app, site, marketplace_parceiro}; pagamento {cartao_credito, cartao_debito, pix, boleto}; 4 transportadoras; segmento {novo, recorrente, vip}. Status/canal fora do domínio → quarentena. |
| 17 | Segmento do cliente nulo | 196 nulos | Segmento mais frequente do mesmo `cliente_id`; se o cliente não tiver nenhum, `nao_informado`. |
| 18 | Parcelas nulas | 194 nulos | Pix, boleto e débito → 1 parcela. Crédito sem parcela informada fica `null` (não há como inferir). |
| 19 | Centro de distribuição nulo | 192 nulos | Na base o CD é sempre o da região de destino → completado pelo CD da região (`CD-SUDESTE`, `CD-NORDESTE`...). |
| 20 | Prazo real e data de entrega ausentes | `prazo_real_dias` 899 nulos, `data_entrega` 705 nulos (+ `ontem`/zeradas) | Para pedidos entregues/devolvidos: `prazo_real = data_entrega − data_pedido` quando o prazo falta, e `data_entrega = data_pedido + prazo_real` quando a data falta. Pedido cancelado fica sem prazo real/entrega. Entrega antes do pedido → quarentena `entrega_antes_do_pedido`. |
| 21 | `atraso_dias` nulo e negativo | 1.145 nulos, 54 negativos (`-1`, `-2`) | Descartado e recalculado: `atraso_dias = max(prazo_real − prazo_estimado, 0)`; cria `entregue_com_atraso`. Cancelado → `null`. |
| 22 | Nota de avaliação fora da escala | 57 notas `99`, `10`, `0`, `-1` (além de 1.145 nulos) | Só vale de 1 a 5; o resto vira `null` (a linha é mantida — o pedido existiu). |
| 23 | Comentário com espaços e nulos | 4.242 nulos/vazios, 192 com espaços nas bordas | `trim`, espaços internos múltiplos → 1, tokens nulos → `null`. |
| 24 | Dados pessoais (LGPD) | `cliente_nome`, `cliente_email` (285 sem `@`, 682 em maiúsculas) e `cliente_cpf` (com e sem máscara) | **Não seguem para a silver nem para a quarentena** (minimização — LGPD art. 6º, III). O cliente continua identificável apenas pelo `cliente_id` pseudônimo. O dado pessoal fica só no raw, em bucket privado (public access block). |

## Motivos de quarentena

`item_id_duplicado`, `item_id_ausente`, `pedido_id_ausente`, `data_pedido_invalida`,
`quantidade_invalida`, `preco_invalido`, `desconto_invalido`, `uf_invalida`,
`canal_invalido`, `categoria_invalida`, `status_invalido`, `prazo_estimado_ausente`,
`entrega_antes_do_pedido`.

O job imprime no log do driver (CloudWatch) a contagem de linhas raw, silver,
quarentena e a contagem por motivo.
