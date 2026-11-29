# Evidências da Aula 09

`python -m pytest -q` passou nos 5 testes com Spark 3.5.1, Java 17 e suporte a Hive habilitado.

Os testes usam as mesmas cinco linhas de vendas de `data/sample_sales.csv`. O total ordenado por região foi Sudeste (8.300,00), Sul (5.100,00) e Nordeste (150,00). Os dois produtos de maior receita foram `notebook` e `teclado`. Com limite de receita estritamente superior a 200,00, a consulta retornou `sudeste` e `sul`.
