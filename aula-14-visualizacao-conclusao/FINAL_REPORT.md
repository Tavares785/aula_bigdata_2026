# Relatório Final do Projeto de Big Data

> Preencha cada seção, substituindo `<PREENCHER>`, e marque os itens do
> checklist trocando `[ ]` por `[x]` conforme forem concluídos. Não
> remova os títulos (`##`).

## Resumo dos Resultados

**Contexto.** A MercadoFácil teve em 2025 reclamações de atraso nas entregas,
notas baixas e cancelamentos/devoluções acima da meta. Usamos a base tratada
(10.000 itens, 6.706 pedidos entregues, jan–dez/2025) cruzada com chuva diária
(Open-Meteo) e feriados nacionais (BrasilAPI), com as views gold em
`aws-lab/sql/03_views_atividade.sql`.

**Big numbers (`vw_kpis`).** Receita de R$ 3,30 mi em itens entregues, 6.706
pedidos, ticket médio de R$ 491,78, **16,3% dos itens entregues com atraso**,
nota média 4,11 e 7,6% dos itens cancelados ou devolvidos.

**Insight 1: o atraso derruba a nota (`vw_atraso_nota`).** Entregas no prazo têm
nota média **4,39**. Com 1–3 dias de atraso a nota cai para 3,59, com 4–7 dias
para **2,35** e com 8+ dias para **1,24**. Cada faixa de atraso custa cerca de um
ponto de nota, então o atraso é a principal alavanca da satisfação.

**Insight 2: Norte e transportadora concentram o problema (`vw_logistica_estado`
e `vw_transportadora_nota`).** O Norte tem 24,2% de itens atrasados (contra
14,4% no Sudeste) e a pior nota (3,88). O pior par transportadora × região é
**Jadlog no Norte (38,9% de atraso, nota 3,66)**, seguido de Correios no
Centro-Oeste (31,3%) e no Norte (26,6%). A Entrega Própria e a Loggi ficam
entre 9% e 18% em quase todas as regiões.

**Insight 3: sazonalidade e chuva (`vw_serie_diaria`, `vw_atraso_chuva`,
`vw_feriados`).** Nov e dez somam cerca de 850 pedidos/mês, contra cerca de 500
nos demais meses. A Black Friday (28/11) teve **142 pedidos** num só dia (média
anual de 18,4/dia). No bimestre, o atraso sobe de 13,7% para **23,6%** dos
itens. A chuva acompanha o atraso: 12,8% de itens atrasados sem chuva e
**31,5% com chuva muito forte (40+ mm em 3 dias)**. Quebrando por região
(`vw_atraso_chuva_regiao`), o efeito aparece *dentro* de cada região (no
Sudeste vai de 10,6% para 33,2%). Portanto não é só porque Manaus e Belém
chovem muito. Mesmo assim, é **correlação**: chuva forte coincide com períodos
de pico e não controlamos volume, transportadora e sazonalidade ao mesmo tempo.
Os feriados têm mais pedidos por dia (21,9 contra 18,2) e mais atraso (1,12
contra 0,71 dia), mas são só 14 dias. É um sinal fraco.

**Problemas por categoria/canal (`vw_problemas_categoria`).** O
marketplace_parceiro tem a maior devolução (5,1%, contra 3,6% no app). Beleza e
Saúde lidera em cancelamento (5,0%), e Brinquedos e Eletrônicos em devolução
(4,6% e 4,4%).

**Recomendação.** (1) Renegociar ou realocar a malha do Norte, tirando volume da
Jadlog e dos Correios nessa região para Loggi/Entrega Própria, com SLA por região
no contrato. (2) Reforçar capacidade e prazos prometidos a partir de meados de
novembro e em alertas de chuva forte, ampliando o `prazo_estimado_dias` exibido
ao cliente em vez de prometer e atrasar, já que a nota cai com o atraso e não
com o prazo. (3) Auditar a descrição e a qualidade dos produtos vendidos via
marketplace parceiro, que concentram devoluções.

## Visualizações Criadas

Dashboard **"MercadoFácil — Logística e Satisfação 2025"**, alimentado pelas
views gold no Athena (banco `mercadofacil_aula14`):

1. **Big Numbers** (`vw_kpis`): receita total, pedidos, ticket médio,
   % de itens atrasados, nota média e % cancelado/devolvido. Responde "como está
   o negócio?" e serve de linha de base para metas.
2. **Linha** (`vw_serie_diaria`): pedidos e receita por dia. Mostra o pico da
   Black Friday e o patamar alto de dezembro e apoia o planejamento de
   capacidade.
3. **Barras** (`vw_atraso_nota`): nota média por faixa de atraso. Mostra a queda
   de 4,39 para 1,24 e justifica priorizar prazo.
4. **Barras por região/estado** (`vw_logistica_estado`): % de atraso e nota por
   estado e transportadora. Aponta onde e com quem renegociar.
5. **Barras empilhadas** (`vw_problemas_categoria`): % cancelado + % devolvido
   por categoria, empilhado por canal. Prioriza as categorias e canais a
   auditar.
6. **Barras** (`vw_atraso_chuva`): atraso médio e % atrasados por faixa de
   chuva, com versão por região (`vw_atraso_chuva_regiao`). Separa o efeito da
   chuva do efeito da região.
7. **Tabela/heatmap bônus** (`vw_transportadora_nota`): transportadora × região
   com % atraso, nota e % de notas ≤ 2.

**Filtros nativos:** região e categoria, aplicados aos gráficos de logística,
problemas e chuva. Plano B: `aws-lab/scripts/dashboard_local.py` gera um HTML
local com os mesmos indicadores.

## Lições Aprendidas

- **Qualidade de dados vem antes da análise:** na Aula 12 a base bruta tinha
  datas em vários formatos, valores com "R$" e vírgula, status com variações
  ("ENTREGUE", "delivered", "entregue ") e duplicados. Sem a camada silver,
  todas as métricas acima sairiam erradas.
- **Arquitetura medalhão + catálogo:** separar raw, silver e gold, e expor a
  gold como views no Athena, deixou o dashboard simples. Cada gráfico tem uma
  view com uma pergunta.
- **Infra como código no Learner Lab:** criar bucket via AWS CLI (sem
  `aws_s3_bucket`), usar a LabRole e sempre rodar `terraform destroy` evitou
  bloqueios de permissão e custo.
- **Denominador importa:** receita, nota e atraso usam só itens entregues; %
  cancelado/devolvido usa todos os itens. Errar isso muda os KPIs.
- **Correlação ≠ causalidade:** o cruzamento com chuva mostrou como uma
  variável de confusão (região, sazonalidade) pode enganar; quebrar por região
  foi essencial.
- **O que faríamos diferente:** começar o dashboard mais cedo, em paralelo ao
  ETL, e controlar volume diário no modelo de atraso para isolar o efeito da
  chuva.

## Referências

- Base `pedidos_mercadofacil.csv` / `pedidos_mercadofacil_tratado.csv`
  (material da disciplina, dados fictícios).
- Open-Meteo Historical Weather API: https://open-meteo.com/en/docs/historical-weather-api
- BrasilAPI — Feriados Nacionais: https://brasilapi.com.br/docs#tag/Feriados-Nacionais
- Amazon Athena (Trino SQL): https://docs.aws.amazon.com/athena/latest/ug/what-is.html
- AWS Glue (Jobs, Crawlers, Data Catalog): https://docs.aws.amazon.com/glue/
- Terraform AWS Provider 5.31.0: https://registry.terraform.io/providers/hashicorp/aws/5.31.0/docs
- Apache Superset: https://superset.apache.org/docs/intro
- Apache Spark (PySpark, MLlib): https://spark.apache.org/docs/3.5.1/

## Checklist de Entregáveis

- [ ] Pelo menos uma visualização/dashboard interativo foi criado
      (Zeppelin ou Superset)
- [ ] O dashboard/visualização foi conectado aos dados processados nas
      etapas anteriores (Aulas 12 e 13) ou à base tratada fornecida na
      Aula 14 (`pedidos_mercadofacil_tratado.csv`)
- [ ] A apresentação final do projeto está pronta
- [ ] Print(s) ou link de acesso ao dashboard foram anexados a esta PR
      (comentário ou pasta `evidencias/`, à escolha do grupo)
