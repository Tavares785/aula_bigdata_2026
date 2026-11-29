# Relatório Final do Projeto de Big Data

## Resumo dos Resultados

A MercadoFácil precisava entender onde as entregas mais atrasam, como a pontualidade se relaciona com nota e devolução, e quando reforçar a operação. A análise usa a base didática tratada de 2025, com **10.000 itens de 7.255 pedidos distintos**. A validação encontrou chaves de item únicas e correspondência de chuva para todos os itens no cruzamento por cidade e data do pedido.

Os **9.244 itens entregues** somaram **R$ 3.297.891,59** em receita, distribuídos em **6.706 pedidos entregues**, com ticket médio de **R$ 491,78**. Entre os itens entregues, **16,27%** chegaram com atraso e a nota média dos avaliados foi **4,11 de 5**. Considerando todos os itens, **7,56%** foram cancelados ou devolvidos (348 cancelados e 408 devolvidos).

1. **Pontualidade e experiência.** A nota média caiu de **4,39** no prazo (6.964 itens avaliados) para **3,59** com 1–3 dias de atraso, **2,35** com 4–7 dias e **1,24** com 8 dias ou mais (140 itens). Entre itens entregues ou devolvidos com prazo registrado, a taxa de devolução foi de **9,94%** nos atrasados (166/1.670) e **3,03%** nos que chegaram no prazo (242/7.982). Priorizar alertas e atendimento proativo para pedidos com risco de ultrapassar o prazo.
2. **Região e chuva.** O Norte teve **24,16%** de atraso em 385 itens entregues, frente a **14,42%** no Sudeste, com 5.444 itens. Na amostra geral, o atraso médio passou de **0,49 dia** com menos de 5 mm de chuva acumulada para **1,93 dia** com 40 mm ou mais. O padrão também apareceu dentro do Norte (**0,69 → 2,08 dias**) e do Sudeste (**0,38 → 1,99 dia**). O gerador didático incorpora chuva e região no atraso. A associação do painel descreve essa simulação e não estabelece um efeito causal na operação real. Usar o recorte regional para priorizar a investigação de rotas e validar o padrão com dados operacionais.
3. **Capacidade em datas de pico.** A Black Friday (28/11) teve **142 pedidos entregues**, **7,7 vezes** a média diária de **18,37**, e **20,53%** de atraso em 190 itens entregues. A semana até a véspera do Natal (18–24/12) teve média de **29,29 pedidos por dia**. No dia 25/12 houve **19 pedidos entregues** e **50,00%** de atraso em 28 itens, uma amostra pequena. Reservar capacidade de expedição antes da Black Friday e reforçar as rotas críticas na semana anterior ao Natal.

**Recomendação à diretoria.** Testar capacidade extra e alertas preventivos nas rotas do Norte em semanas de pico. Acompanhar semanalmente a taxa de atraso, a proporção acima de quatro dias, a nota média e a taxa de devolução. Comparar rotas com volumes e perfis semelhantes antes de ampliar o piloto.

## Visualizações Criadas

O dashboard publicado no **Superset** consulta o Athena a partir da view `vw_painel_itens`. Os filtros **Região** e **Canal** são aplicados antes da agregação, preservando os denominadores de cada métrica. A versão na AWS inclui sete gráficos e quatro indicadores. A URL está no output `superset_dashboard_url` do Terraform. A [captura na AWS](evidencias/dashboard-aws-norte.png) mostra a taxa de atraso de 24,16% com o filtro Norte aplicado. O [painel HTML local](evidencias/mercadofacil.html) fica disponível para demonstrações offline.

| Tipo | View de referência | Pergunta e decisão |
| --- | --- | --- |
| Indicadores | `vw_kpis` | Receita entregue, pedidos distintos, ticket, atraso, nota e problemas. Acompanhar o resultado geral ou por recorte. |
| Linha diária | `vw_serie_diaria` | Volume por data de compra, com receita no detalhe. Dimensionar capacidade nas semanas comerciais. |
| Barras por faixa | `vw_atraso_nota` | Nota média e amostra de avaliações por faixa de atraso. Definir quando acionar o atendimento. |
| Barras por UF e transportadora | `vw_logistica_estado` | Maiores taxas de atraso e volume entregue. Selecionar rotas para investigar e checar o tamanho da amostra. |
| Barras empilhadas | `vw_problemas_categoria` | Percentuais de cancelamento e devolução por categoria e canal. Investigar as combinações mais problemáticas. |
| Barras por chuva | `vw_atraso_chuva` | Atraso médio pela chuva acumulada em três dias. Comparar o padrão dentro de cada região. |
| Barras por tipo de dia | `vw_feriados` | Pedidos entregues por dia com movimento. Planejar cobertura em feriados, que tiveram **21,93 pedidos por dia**, frente a **18,23** nos demais dias. |
| Barras por pontualidade | `vw_devolucao_atraso` | View bônus. Comparar devoluções entre itens atrasados e no prazo, com os dois denominadores visíveis no detalhe. |

## Lições Aprendidas

A unidade de análise altera as métricas. Cada linha representa um item e um pedido pode ocupar várias linhas. Por isso, a receita soma itens entregues, o ticket divide essa receita por pedidos distintos e as taxas de atraso ou devolução são calculadas no nível do item. As notas ausentes ficam fora da média. A validação da cardinalidade de cidade e data evita que o cruzamento com chuva multiplique os itens.

O fluxo executado foi S3 → Glue Data Catalog → Athena → Superset em EC2. A consulta de validação do Athena (`d3049681-1348-4f58-be89-9607732a8b6a`) retornou 10.000 itens, 7.255 pedidos distintos, 9.244 itens entregues, 1.504 atrasados entre os entregues e cobertura de chuva para todos os itens. Os pedidos são simulados e as bases de chuva e feriados vêm de fontes públicas.

Para evoluir o trabalho, vale registrar as fórmulas e os denominadores antes de dividir a implementação entre SQL, painel e apresentação. Uma próxima análise pode comparar rotas semelhantes por transportadora, período e volume, além de medir a cobertura das avaliações por faixa de atraso.

## Referências

- [Roteiro da Aula 14](README.md) e [base didática tratada de 2025](aws-lab/data/pedidos_mercadofacil_tratado.csv).
- [SQL de validação](aws-lab/sql/01_validar.sql), [views de exemplo](aws-lab/sql/02_views_prontas.sql) e [views da atividade](aws-lab/sql/03_views_atividade.sql).
- Dados de chuva histórica e metodologia de reanálise. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api).
- Calendário fornecido para a análise de feriados. [BrasilAPI](https://brasilapi.com.br/docs#tag/Feriados-Nacionais).
- Sintaxe de criação das views no Athena. [Documentação do Amazon Athena](https://docs.aws.amazon.com/athena/latest/ug/create-view.html).
- [Apresentação final de oito minutos](Apresentacao_MercadoFacil.pptx).
- [Apresentação de cinco minutos com slides de arguição](Apresentacao_MercadoFacil_Defesa_5min.pptx) e [roteiro com falas, demonstração e respostas de apoio](Roteiro_MercadoFacil_Defesa_5min.pdf).

## Checklist de Entregáveis

- [x] Dashboard interativo publicado no Superset com consultas ao Athena, filtros e sete gráficos.
- [x] Dashboard conectado à base tratada fornecida na Aula 14 (`pedidos_mercadofacil_tratado.csv`).
- [x] Apresentação final do projeto pronta.
- [x] Captura do dashboard Superset com filtro ativo e HTML interativo incluídos em `evidencias/`.

O relatório registra a execução anterior na AWS. A pasta de evidências contém a captura do Superset e a versão local do painel. Faltam as capturas do `terraform apply`, da consulta no Athena e do `terraform destroy`. O estado atual dos recursos precisa ser confirmado em uma sessão do AWS Academy.
