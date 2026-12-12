# Checkpoint de Progresso - Aula 13: Análise e Construção de Modelos

## Análise/modelo implementado

Em `src/analise.py`, `build_model_or_analysis` roda as agregações de negócio
sobre a camada gold tratada (`pedidos_mercadofacil_tratado.csv`, 10.000
itens): logística por região/transportadora (itens, % atrasados, atraso
médio), efeito do atraso na nota por faixa (no prazo, 1–3, 4–7, 8+ dias),
problemas por categoria/canal (cancelamento + devolução) e KPIs gerais
(receita, ticket médio, % atrasados, nota média). `summarize_results`
produz o resumo legível com os números; a mesma lógica está expressa nas
views gold da Aula 14 e nas agregações do ETL Spark da Aula 12.

## Principais resultados até agora

Receita dos itens entregues de R$ 3.297.891,59 em 6.706 pedidos (ticket
médio R$ 491,78), com 16,3% dos itens entregues atrasados, nota média 4,11
e 7,6% dos itens cancelados/devolvidos. O atraso derruba a nota de forma
monotônica: nota média 4,39 no prazo, 3,59 com 1–3 dias, 2,35 com 4–7 dias
e 1,24 com 8+ dias (8.338 avaliações no total). A logística crítica
concentra-se no Norte: Jadlog na região tem atraso médio de 2,24 dias
(38,9% dos itens atrasados) e Correios no Norte, 1,76 dia (26,6%),
contra ~1 dia ou menos nas demais regiões. Cancelamento/devolução
concentram-se em marketplace (Beleza e Saúde 12,2%, Brinquedos 11,8%,
Moda 9,4%).

## Iterações e ajustes feitos

A primeira versão da análise lia apenas colunas direto do CSV tratado;
ajustamos a tipagem (moedas como double, prazos/nota como inteiros), o
tratamento de nulos (cancelados sem entrega/nota) e a derivação de região
por UF para viabilizar o corte por região, além de ordenar os rankings por
% de problemas e por atraso médio para destacar os piores casos primeiro.

## Próxima etapa (Aula 14)

Criar as views gold no Athena (`vw_atraso_nota`, `vw_problemas_categoria`,
`vw_serie_diaria`, `vw_kpis`, `vw_atraso_chuva`, `vw_feriados`) já
esboçadas em `aws-lab/sql/03_views_atividade.sql`, montar o dashboard
Superset com filtro nativo, cruzar chuva/feriado para discutir causa x
correlação e fechar o `FINAL_REPORT.md` com insights numerados.
