# REGRAS_SILVER - Aula 12 (camada silver)

Problemas de qualidade medidos no raw `data/pedidos_mercadofacil.csv`
(10.000 linhas) e regra aplicada em `aws-lab/job/etl.py`. Linhas sem
chave ou com campo obrigatorio ilegivel vao para a quarentena
(`quarantine/`, coluna `motivo`), nunca sao descartadas em silencio.

| # | Problema encontrado no raw | Regra aplicada na silver | Quarentena? |
|---|---|---|---|
| 1 | 200 duplicatas de `pedido_id` + `item_id` (dump desnormalizado, 1 linha = 1 item) | `dropDuplicates(["pedido_id", "item_id"])` antes de qualquer transformacao | Nao (apenas dedupe) |
| 2 | `data_pedido`/`cliente_data_cadastro` em 4 formatos: ISO (7.155), `dd/MM/yyyy` (2.024), ISO com timestamp (804) e 17 ilegiveis | `to_date` com coalesce dos tres formatos | Sim ("data_pedido ilegivel") |
| 3 | `preco_unitario`/`valor_total`/`custo_unitario` misturam `R$ 1.234,56` (2.964 linhas de preço e 2.903 de valor com "R$") e ponto decimal (`47.60`), alem de `-`/`N/A`/`null` | remove "R$", resolve ponto/virgula por presenca de ",", cast double | Sim ("preco/valor ilegivel") |
| 4 | `quantidade` com `-`, `null`, `N/A`, vazio (94) e valores nao positivos (`0`, `-1`, `-2`: 50 linhas) | cast inteiro; regra de negocio: quantidade > 0 | Sim ("quantidade ilegivel/nao positiva") |
| 5 | `desconto_pct` com sufixo `%` (2.932 linhas) e tokens nulos (242) | remove `%`, cast inteiro; nulo -> sem desconto (0) | Nao |
| 6 | `estado` com 44 grafias (siglas em caixa variada, com espacos, nomes completos como "São Paulo"/"Minas Gerais") e `cidade` com 75 variantes de caixa | UF canonica via dicionario (nome->sigla) + normalizacao sem acentos; cidade via trim + title-case (75 -> 29 cidades) | Sim ("estado nao reconhecido") |
| 7 | `categoria` com 34 grafias ("Eletronicos", "ELETRÔNICOS", "Mod", "Pe", ...) e `canal`/`forma_pagamento`/`status_pedido`/`transportadora`/`cliente_segmento` com variantes (13 status, 13 formas de pagamento) | normalizacao sem acentos/caixa + dicionario por prefixo -> 8 categorias, 3 canais, 4 formas, 3 status, 4 transportadoras, 3 segmentos | Sim ("categoria/forma desconhecida") |
| 8 | `nota_avaliacao` fora do intervalo valido (`0`, `-1`, `10`, `99`: 42 linhas) alem de `N/A`/`null`/`-` (945 celulas) e `parcelas`/`prazo_real_dias`/`atraso_dias` com tokens nulos | nota fora de 1..5 vira ausencia de nota (null); numericos com token nulo viram null (cancelados nao tem entrega, e esperado) | Nao |
| 9 | Dados pessoais (LGPD): `cliente_nome`, `cliente_email` (82 vazios), `cliente_cpf` (38 vazios) e `comentario` (texto livre) | colunas removidas da silver; cliente identificado apenas por `cliente_id` anonimo | Nao (remocao) |
| 10 | Tokens de nulo genericos (`""`, `-`, `null`, `NULL`, `N/A`) espalhados por ~10.500 celulas | trim + normalizacao para null antes de qualquer cast/mapping | Nao |

## Quarentena

Gravada em Parquet no prefixo `quarantine/` (argumento `--quarantine_path`
do Glue Job), com todas as colunas originais MAIS a coluna `motivo`
(concatenacao dos motivos detectados na linha: data ilegivel, moeda ilegivel,
quantidade nao positiva, categoria/estado desconhecidos etc.). O grupo
revisa esse conjunto antes de decidir correcao manual ou descarte.

## Notas de tipagem e particionamento

Datas como `date` (coalesce de 3 formatos); moedas/valores como `double`;
`quantidade`, `parcelas`, prazos, `atraso_dias` e `nota_avaliacao` como
`int` (nota restrita a 1..5); categoricos padronizados como `string`
canonica. A silver e gravada em Parquet particionado por `data_pedido`,
para leitura seletiva por dia nas proximas etapas.
