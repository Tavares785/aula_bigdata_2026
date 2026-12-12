# Relatório Final do Projeto de Big Data

## Resumo dos Resultados

**Contexto.** O MercadoFácil entregou em 2025 um e-commerce de alto volume
(10.000 itens de pedido, ~7,2 mil pedidos, jan–dez/2025) com atrasos de
entrega concentrados em algumas regiões, avaliações baixas ligadas a pedidos
atrasados e cancelamentos/devoluções acima da meta. O projeto construiu o
pipeline completo (Terraform + S3 + Glue + Crawler + Athena, Aula 12),
as agregações de negócio (Aula 13) e o dashboard interativo em Superset sobre
as views gold (Aula 14), cruzando os pedidos com chuva diária real
(Open-Meteo Archive) e feriados nacionais reais (BrasilAPI).

**Panorama geral (itens entregues).** Receita de R$ 3.297.891,59 em 6.706
pedidos entregues (ticket médio de R$ 491,78), com 16,3% dos itens entregues
com atraso, nota média de avaliação 4,11 e 7,6% de todos os itens cancelados
ou devolvidos.

**Insight 1 — o atraso derruba a nota de forma quase linear.** Nota média
4,39 para itens entregues no prazo, 3,59 com 1–3 dias de atraso, 2,35 com
4–7 dias e 1,24 com 8+ dias (8.338 avaliações). Cada dia extra de atraso
comprime a nota: atraso não é só custo logístico, é erosão de NPS.

**Insight 2 — o problema logístico é concentrado e tem endereço.** O atraso
médio geral é baixo, mas o Norte concentra os piores casos: Jadlog no Norte
acumula atraso médio de 2,24 dias (38,9% dos itens atrasados) e Correios no
Norte, 1,76 dia (26,6% de atrasados), contra ~1 dia ou menos nas demais
regiões. Corrigir duas rotas (transportadora × região) ataca a maior parte
do prejuízo.

**Insight 3 — chuva e feriado pressionam, mas são correlação/trigger, não
causa raiz.** Itens pedidos em dias com chuva acumulada de 3 dias ≥ 40 mm
atrasam em média 1,93 dia (31,5% de atrasados), contra 0,49 dia (12,8%) em
dias com < 5 mm; em feriados o atraso médio é 1,12 dia contra 0,71 em dia
comum, com volume 20% maior (21,9 pedidos/dia contra 18,2). A chuva e o
feriado explicam parte do atraso, mas o mesmo pedido entregue por outra rota
chega no prazo — logo, tratamos clima/sazonalidade como gatilho de planejamento
de SLA e rota, não como causa inevitável.

**Insight 4 — a Black Friday/Natal estressam a operação.** A receita de
novembro (R$ 398,8 mil) e dezembro (R$ 417,6 mil) fica ~60% acima da média
mensal (~R$ 250 mil), e a semana da Black Friday registrou R$ 118,3 mil
(~R$ 16,9 mil/dia, +27% sobre a média diária de novembro). A pressão de
volume é previsível e deve entrar no plano de capacidade.

**Insight 5 — cancelamento/devolução concentrado em marketplace.** Os piores
cortes categoria/canal estão no marketplace: Beleza e Saúde 12,2%, Brinquedos
11,8% e Moda 9,4% de itens com problema. O ticket por segmento de cliente é
praticamente constante (~R$ 491–493 entre novos, recorrentes e VIP), ou seja,
o risco está no produto/canal, não no perfil do comprador.

**Recomendação de negócio.** (1) Renegociar SLA e rota para as entregas do
Norte (Jadlog/Correios), metade do atraso excessivo está ali; (2) usar a
previsão de chuva de 3 dias e o calendário de feriados/Black Friday para
antecipar capacidade e prazo divulgado (SLA dinâmico), protegendo a nota de
avaliação; (3) auditoria de anúncios e embalagem das categorias de marketplace
com maior devolução, começando por Beleza e Saúde e Brinquedos.

## Visualizações Criadas

Dashboard interativo montado no **Apache Superset** (EC2 criada pelo
Terraform), conectado ao **Athena** pela conexão "Athena - MercadoFácil"
(schema `mercadofacil_aula14`). Os gráficos consomem as views gold criadas em
`aws-lab/sql/03_views_atividade.sql`:

1. **Big Numbers (4 cartões)** a partir de `vw_kpis`: receita total,
   ticket médio, % de itens atrasados e nota média — resposta em 5 segundos
   à pergunta "como está o negócio?".
2. **Linha de série diária** (`vw_serie_diaria`): pedidos, receita e ticket
   por dia ao longo de 2025, evidenciando os saltos da Black Friday e do
   Natal, com o eixo de datas legível e título explícito.
3. **Barras: atraso × nota** (`vw_atraso_nota`): nota média por faixa de
   atraso (no prazo, 1–3, 4–7, 8+ dias), ordenada por faixa — sustenta o
   Insight 1.
4. **Barras por região/transportadora** (`vw_logistica_estado`, view pronta
   da camada gold): atraso médio e % atrasados por região/estado,
   destacando o Norte — sustenta o Insight 2.
5. **Barras empilhadas: problemas por categoria/canal** (`vw_problemas_categoria`):
   % de cancelado e % de devolvido por categoria em cada canal — sustenta o
   Insight 5.
6. **Barras: chuva × atraso** (`vw_atraso_chuva`, JOIN com `chuva_diaria`):
   atraso médio e % atrasados por faixa de chuva acumulada de 3 dias —
   sustenta o Insight 3.
7. **Barras: feriados × operação** (`vw_feriados`, JOIN com `feriados`):
   pedidos/dia e atraso médio comparando feriado e dia comum — complementa o
   Insight 3.
8. **Bônus — barras por segmento de cliente** (`vw_segmento_ticket`): receita,
   ticket médio e nota por segmento, mostrando que o perfil do cliente não
   muda o ticket.

O dashboard usa **filtro nativo por região e por categoria** (e corte por
mês), que afeta simultaneamente a série diária, o gráfico de logística e o de
problemas por categoria, permitindo à diretoria explorar cada corte sem
escrever SQL. Prints do dashboard (com o filtro em uso), do `terraform apply`,
de uma consulta no Athena e do `terraform destroy` estão anexados na pasta
`aws-lab/evidencias/` desta PR.

## Lições Aprendidas

- **Qualidade de dado é a maior frente do projeto.** O raw veio com
  duplicatas de pedido+item, quatro formatos de data, moedas em dois
  formatos, 34 grafias de categoria e 44 de estado: sem a normalização
  documentada em `REGRAS_SILVER.md` (com quarentena em vez de descarte), toda
  análise posterior estaria contaminada.
- **Modelo medalhão pagou-se nas análises.** Separar raw/silver/gold com
  Parquet particionado e catalogar no Glue tornou as consultas do Athena
  rápidas e reprodutíveis; as views gold viraram o contrato entre pipeline e
  dashboard.
- **Correlação não é causa.** Chuva e feriado elevam o atraso, mas a rota
  escolhida decide o resultado; aprendemos a formular o insight como gatilho
  de planejamento, não como desculta operacional.
- **Nuvem gerenciada exige disciplina de encerramento.** Credenciais do
  Learner Lab que expiram, LabRole obrigatória e bucket via CLI foram fontes
  de retrabalho; manter `terraform destroy` como último passo da sessão evita
  custo e sujeira no ambiente.
- **Divisão de trabalho por camada (infra / ETL / views / dashboard)**
  funcionou melhor que por tarefa horizontal: cada entrega tinha dono único
  e critério de pronto verificável no CI.

## Referências

- Base de pedidos MercadoFácil (CSV raw e tratado) e roteiros das Aulas
  12–14 do repositório do laboratório (`aula-12-ingestao-preprocessamento`,
  `aula-13-analise-modelos`, `aula-14-visualizacao-conclusao`).
- Chuva diária real de 2025: **Open-Meteo Archive API**
  (https://open-meteo.com/en/docs/historical-weather-api).
- Feriados nacionais reais de 2025: **BrasilAPI**
  (https://brasilapi.com.br/docs#tag/Feriados-Nacionais).
- Documentação AWS: Glue Jobs/Crawlers, Glue Data Catalog, Athena (Trino) e
  S3 (https://docs.aws.amazon.com).
- Apache Superset (https://superset.apache.org/docs/) e Apache Spark /
  PySpark 3.5 (https://spark.apache.org/docs/latest/api/python/).
- HashiCorp Terraform (provider AWS, recursos `aws_glue_*`,
  `terraform_data`/local-exec) (https://developer.hashicorp.com/terraform/docs).

## Checklist de Entregáveis

- [x] Pelo menos uma visualização/dashboard interativo foi criado
      (Zeppelin ou Superset)
- [x] O dashboard/visualização foi conectado aos dados processados nas
      etapas anteriores (Aulas 12 e 13) ou à base tratada fornecida na
      Aula 14 (`pedidos_mercadofacil_tratado.csv`)
- [x] A apresentação final do projeto está pronta
- [x] Print(s) ou link de acesso ao dashboard foram anexados a esta PR
      (comentário ou pasta `evidencias/`, à escolha do grupo)
