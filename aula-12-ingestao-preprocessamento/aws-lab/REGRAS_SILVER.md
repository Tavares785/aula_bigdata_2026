# Regras da camada silver

A unidade de trabalho é o item de pedido. O CSV permanece íntegro em `raw/`. A silver e a quarentena usam apenas os campos necessários para esta análise. Nomes, CPFs, e-mails, identificadores e datas de cadastro de clientes e comentários livres ficam fora das camadas derivadas. Os IDs de pedido e item servem para rastrear a qualidade do dado.

| Problema no raw | Regra aplicada |
| --- | --- |
| Marcadores `NULL`, `N/A`, hífen ou texto vazio | Remover espaços nas extremidades e converter marcadores em nulos antes de tipar. |
| Datas ISO, com hora ou em formato brasileiro | Converter para data de calendário. Valores como `ontem` ficam nulos. Data de pedido inválida vai para a quarentena. |
| Moeda com `R$`, ponto de milhar ou vírgula decimal | Normalizar para decimal com duas casas. Preço unitário precisa ser positivo. |
| Quantidade ausente, zero ou negativa | Enviar o item para a quarentena, preservando a rastreabilidade. |
| Desconto com porcentagem e total ausente ou negativo | Validar o desconto de 0 a 100. Se o total for inválido, recalcular com quantidade, preço e desconto válidos. Se o total continuar inválido, enviar o item para a quarentena. |
| UFs por extenso, siglas inconsistentes e categorias abreviadas | Normalizar UF e região de destino. Mapear variantes observadas, como `Mod` e `Eletrônico`, para categorias canônicas. UF, canal ou categoria desconhecidos vão para a quarentena. |
| Status em português e inglês e pagamento em vários formatos | Mapear os status para entregue, cancelado e devolvido. Status desconhecido vai para a quarentena. Padronizar transportadora e forma de pagamento. Parcelas ausentes ou inválidas ficam nulas. |
| Prazo e atraso faltantes ou inconsistentes | Para entregues e devolvidos, usar o prazo real válido ou recuperá-lo pela diferença entre as datas. Recalcular o atraso como o máximo entre zero e a diferença entre prazo real e previsto. O atraso permanece nulo se faltar prazo suficiente. |
| Notas fora de 1–5 e datas de entrega anteriores à compra | Converter para nulo. Em cancelamentos, manter prazo real, atraso, data de entrega e nota nulos. |
| Itens repetidos e chaves inconsistentes | Reter uma linha por repetição idêntica nas colunas analíticas e contar as cópias na quarentena. Chaves fora do padrão, itens incompatíveis com o pedido e versões divergentes para a mesma chave vão para a quarentena. |

A quarentena guarda pedido, item, motivo e número de ocorrências. Um item pode ter mais de um motivo. A carga produz duas tabelas gold em Parquet:

- `logistica_mensal` conta itens entregues, itens com prazo conhecido e atrasos por mês de compra, região, UF e transportadora. A receita soma valores dos itens entregues.
- `experiencia_pontualidade` reúne entregues e devolvidos com prazo conhecido por faixa de atraso. A taxa de devolução usa todos esses itens. A nota média usa os itens entregues avaliados.
