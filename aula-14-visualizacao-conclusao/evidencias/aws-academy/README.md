# Evidências da Aula 14 no AWS Academy

A implantação temporária publicou o painel no Superset e executou a consulta de validação no Athena. A consulta confirmou **10.000 itens**, **7.255 pedidos distintos**, **9.244 itens entregues**, **1.504 itens entregues com atraso** e **zero itens sem correspondência na base de chuva**. O filtro Norte exibiu **24,16%** de atraso.

| Etapa | Evidência visual | Saída do terminal |
| --- | --- | --- |
| Provisionamento | [PNG](01-apply.png) | [TXT](01-apply.txt) |
| Validação no Athena | [PNG](02-athena.png) | [TXT](02-athena.txt) |
| Superset com filtro Norte nesta execução | [Captura](03-superset-norte.png) | |
| Painel com filtro Norte e todos os gráficos após a atualização anterior | [Captura](../dashboard-aws-norte.png) | |
| Encerramento e verificação do bucket | [PNG](05-destroy.png) | [TXT](05-destroy.txt) |

Na captura desta execução, alguns gráficos ainda estavam atualizando após a aplicação do filtro. A captura anterior preserva a visualização completa do mesmo recorte. O [painel HTML](../mercadofacil.html) também pode ser aberto offline após o encerramento da infraestrutura.
