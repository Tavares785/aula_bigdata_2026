# Checkpoint de Progresso - Aula 13: Análise e Construção de Modelos

## Análise/modelo implementado

A [análise PySpark](src/analise.py) lê a gold gerada pelo ETL da Aula 12. Ela consolida a pontualidade de itens entregues por região e mês, compara as notas de itens entregues avaliados e mede devoluções entre os itens entregues ou devolvidos com prazo conhecido.

## Principais resultados até agora

- Norte (129 de 358, **36,03%**) e Nordeste (495 de 1.434, **34,52%**) tiveram as maiores taxas de atraso entre itens entregues com prazo conhecido. O Sudeste teve a maior quantidade absoluta de atrasos, **957 itens**, ainda que a taxa tenha sido **19,29%**.
- Novembro (**35,14%**) e dezembro (**31,20%**) tiveram as maiores taxas mensais, além dos maiores volumes de entrega. Isso orienta o recorte para uma análise diária dos picos.
- A nota média caiu de **4,24** para itens no prazo (6.123 avaliações) para **2,22** com oito ou mais dias de atraso (553 avaliações). A devolução foi de **5,55%** no prazo e **4,33%** na faixa de oito ou mais dias. Nesse recorte, a taxa de devolução não subiu de forma consistente com o atraso.

Os resultados são descritivos e vêm da execução local sobre a base didática. O [JSON de evidência](evidencias/indicadores.json) registra as contagens e taxas por região, mês e faixa. Com a gold gerada pelo ETL da Aula 12 em `/tmp/mercadofacil-aula12/gold`, reproduza a partir desta pasta:

```bash
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=8 \
  src/analise.py --gold /tmp/mercadofacil-aula12/gold
```

## Iterações e ajustes feitos

A taxa usa a razão entre a soma de atrasados e a soma de itens com prazo, dando a cada item o mesmo peso. Houve um item entregue sem prazo recuperável. As faixas de nota e devolução incluem contagens próprias para facilitar a leitura de recortes com volumes diferentes.

## Próxima etapa (Aula 14)

Levar os recortes prioritários ao dashboard, detalhar novembro e dezembro por dia e incluir a associação com chuva e feriados. A Aula 14 fornece outra extração já tratada, com regras e volume próprios. Os valores do painel serão calculados sobre essa base.
