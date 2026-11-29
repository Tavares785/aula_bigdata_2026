## Evidências no AWS Academy

O Glue Job e o Crawler terminaram com `SUCCEEDED`. O Crawler registrou as duas tabelas gold, e as consultas no Athena confirmaram os resultados locais. A taxa de atraso foi de **36,03% no Norte** e **34,52% no Nordeste**. A nota média foi **4,24** para itens no prazo e **2,22** para itens com oito ou mais dias de atraso. O Terraform encerrou a infraestrutura temporária, e o bucket saiu da listagem da conta.

| Etapa | Evidência visual | Saída do terminal |
| --- | --- | --- |
| Identidade com conta mascarada | [PNG](00-identidade.png) | [TXT](00-identidade.txt) |
| Provisionamento | [PNG](01-apply.png) | [TXT](01-apply.txt) |
| Glue com JobRunId | [PNG](02-glue.png) | [TXT](02-glue.txt) |
| Crawler e tabelas | [PNG](03-crawler.png) | [TXT](03-crawler.txt) |
| Consultas Athena | [PNG](04-athena.png) | [TXT](04-athena.txt) |
| Encerramento e verificação do bucket | [PNG](05-destroy.png) | [TXT](05-destroy.txt) |
