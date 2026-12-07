# Relatório Final do Projeto de Big Data

> Preencha cada seção, substituindo `<PREENCHER>`, e marque os itens do
> checklist trocando `[ ]` por `[x]` conforme forem concluídos. Não
> remova os títulos (`##`).

**Autora:** Eloísa Brandão — RA 2325096 (projeto individual)
**Dashboard:** Apache Superset 3.1.3 na EC2 criada pelo Terraform, ligado ao Athena
(dashboard *"MercadoFácil 2025 — Entregas, Avaliações e Sazonalidade"*). O Plano B
(`dashboard_local.py`) **não** foi necessário.
**Apresentação:** [`apresentacao/apresentacao_aula14.pdf`](apresentacao/apresentacao_aula14.pdf)
(11 slides para o pitch de 8 min). O roteiro de fala cronometrado e as respostas da
arguição técnica estão em [`apresentacao/ROTEIRO.md`](apresentacao/ROTEIRO.md).
**Evidências:** pasta [`evidencias/`](evidencias/EVIDENCIAS.md).

## Resumo dos Resultados

**Contexto.** A diretoria da MercadoFácil quer saber *onde e por que as entregas
atrasam, quanto o atraso custa em nota e devoluções, e como a Black Friday e o
Natal pressionam a operação*. A base tratada de 2025 tem 10.000 itens
(6.706 pedidos), cruzada com chuva diária real (Open-Meteo) e feriados
nacionais (BrasilAPI). Em 2025 a empresa faturou **R$ 3.297.891,59**, com ticket
médio de **R$ 491,78**, nota média **4,11** e **7,56 %** dos itens cancelados ou
devolvidos. **16,27 %** dos itens entregues chegaram atrasados.

**O que os dados mostram (números do Athena):**

1. **O atraso derruba a nota e gera devolução.** Entregas no prazo têm nota média
   **4,39** (6.964 avaliações). Com 1–3 dias de atraso a nota cai para **3,59**,
   com 4–7 dias para **2,35** e com 8 dias ou mais para **1,24**. A taxa de
   devolução sobe de **3,03 %** (no prazo) para **16,20 %** (8+ dias). Os itens
   atrasados respondem por **R$ 65.358,77** dos R$ 154.008,17 devolvidos (**42 %**
   do valor devolvido).
2. **O atraso tem endereço e transportadora.** O Norte tem **24,2 %** de itens
   atrasados, contra **14,4 %** no Sudeste. Por estado, lideram **PA (25,5 %)** e
   **AM (22,9 %)**. A pior combinação é PA + Jadlog, com **41,2 %**. Entre as
   transportadoras, os **Correios** atrasam **20,1 %** dos itens (nota 4,03), e a
   **Entrega Própria** atrasa **11,0 %** (nota 4,21).
3. **Chuva e feriados andam junto com o atraso, mas isso é correlação, não causa
   comprovada.** Com até 5 mm de chuva no destino (dia do pedido + 2 dias),
   **12,8 %** dos itens atrasam. Com chuva fraca são **15,7 %**, com chuva forte
   **24,4 %** e com chuva muito forte (40 mm ou mais) **31,5 %**. O padrão se mantém
   dentro de cada região: com chuva muito forte o atraso é sempre maior que sem
   chuva. No Sudeste passa de 10,6 % para 33,2 %, no Norte de 14,7 % para 31,7 % e
   no Nordeste de 17,9 % para 32,9 %. A curva não é perfeitamente monótona: no
   Nordeste e no Centro-Oeste a chuva "fraca" fica abaixo de "sem chuva", e no Sul
   a "muito forte" (25,5 %) fica abaixo da "forte" (27,3 %). Mesmo dentro
   da região, a chuva coincide com o verão e com novembro/dezembro, quando o volume
   de pedidos explode. A análise é observacional, não controla essa sazonalidade
   nem o volume, e por isso **não prova causa**. Nos feriados há **21,93**
   pedidos/dia contra **18,23** em dia comum, e o atraso médio é de **1,12** dia
   contra **0,71**. Também é correlação: são só 14 dias, e vários caem em
   novembro/dezembro.
4. **Black Friday e Natal pressionam a operação.** Em **28/11/2025** (Black Friday)
   foram **142 pedidos**, cerca de 7,7 vezes a média de **18,4 pedidos/dia**.
   Novembro (R$ 398,8 mil) e dezembro (R$ 417,6 mil) somam **24,8 %** da receita do
   ano. Dezembro faturou cerca de 1,7 vez a média mensal de janeiro a outubro
   (R$ 248,1 mil).

**O que fazer (recomendação).**
- **Atacar o atraso onde ele se concentra:** renegociar SLA ou trocar de
  transportadora nas rotas do Norte (PA/AM com Jadlog e Correios). Testar a
  Entrega Própria ou a Loggi, que atrasam 11–13 %, nas rotas críticas.
- **Prometer prazo realista:** somar dias ao prazo estimado quando a previsão
  indicar chuva forte no destino e no pico de nov/dez. Avisar o cliente de forma
  proativa, porque um atraso comunicado custa menos nota do que uma surpresa.
- **Planejar capacidade para a Black Friday e o Natal:** reforçar centro de
  distribuição e transportadoras a partir de meados de novembro.
- **Meta sugerida:** levar o % de itens atrasados de 16,3 % para menos de 12 %.
  Hoje o atraso responde por R$ 65 mil em devoluções no ano e derruba a nota de
  4,4 para 1,2 nos piores casos. Antes de investir com base na chuva, rodar um
  teste controlado (por exemplo, prazo dinâmico só em parte das rotas) para
  separar causa de correlação.

## Visualizações Criadas

Ferramenta: **Apache Superset 3.1.3**, com a conexão "Athena - MercadoFácil" e
11 datasets (um por view do schema `mercadofacil_aula14`). Um único dashboard,
**"MercadoFácil 2025 — Entregas, Avaliações e Sazonalidade"**, tem 14 gráficos e
um bloco de texto com o contexto.

| # | Gráfico (tipo) | View | O que mostra | Decisão que apoia | Filtro nativo |
|---|---|---|---|---|---|
| 1–4 | **Big Numbers**: Receita total, Ticket médio, % itens atrasados, Nota média | `vw_kpis` | Saúde do negócio em 2025 (R$ 3,30 mi · R$ 491,78 · 16,27 % · 4,11) | Linha de base e metas | — |
| 5 | **Linha** (série diária com zoom) | `vw_serie_diaria` | Pedidos por dia; pico de 142 na Black Friday e platô em dezembro | Planejar capacidade sazonal | — |
| 6 | **Tabela** | `vw_feriados` | Feriado × dia comum: pedidos/dia e atraso médio | Escala de equipe em feriados | — |
| 7 | **Barras** | `vw_atraso_nota` | Nota média por faixa de atraso (4,39 → 1,24) | Priorizar a pontualidade como alavanca de satisfação | — |
| 8 | **Barras** | `vw_atraso_devolucao` (bônus) | % devolvido por faixa de atraso (3,0 % → 16,2 %) | Quantificar o custo do atraso | — |
| 9 | **Barras ordenadas** | `vw_transportadora_nota` (bônus) | % de itens atrasados por transportadora | Renegociar ou trocar transportadora | — |
| 10 | **Barras por estado** (ordenadas) | `vw_logistica_estado` | % de itens atrasados por UF (média ponderada pelos itens entregues) | Onde atacar primeiro (PA, AM, CE...) | **Região** |
| 11 | **Barras** | `vw_atraso_chuva` | % de itens atrasados por faixa de chuva no destino | Prazo dinâmico em dias de chuva | — |
| 12 | **Barras agrupadas** (região × faixa de chuva) | `vw_atraso_chuva_regiao` | Teste "chuva ou região?": o efeito aparece dentro de cada região | Separar o efeito do clima do efeito da rota | **Região** |
| 13 | **Barras empilhadas** (% cancelado + % devolvido) | `vw_problemas_categoria` | Problemas pós-venda por categoria (ponderado por itens) | Revisar descrição de produto e qualidade por categoria | **Categoria** |
| 14 | **Área empilhada** (receita mensal por categoria) | `vw_vendas_mensal` | Receita mês a mês; salto em nov/dez | Mix de estoque para a alta temporada | **Categoria** |

**Filtros interativos (filtros nativos do dashboard):**
- **Região** (`regiao`, multiseleção) afeta os gráficos 10 e 12. No print
  `03b`, com "Norte" aplicado, sobram apenas PA (25,5 %) e AM (22,9 %), e a chuva
  no Norte vai de 14,7 % para 31,7 %.
- **Categoria** (`categoria`, multiseleção) afeta os gráficos 13 e 14.
- Os gráficos de linha e de área permitem zoom e as legendas são clicáveis.

Todos os gráficos têm título em forma de pergunta ou afirmação e eixos nomeados
com a unidade (%, nota 1–5, R$, dias).

## Lições Aprendidas

- **Terraform no Learner Lab:** um `terraform apply` sobe tudo (S3 com upload dos
  CSVs, Glue Catalog com 3 tabelas, workgroup do Athena e EC2 com Superset), e um
  `destroy` apaga tudo. Isso dá reprodutibilidade e controle de custo. As
  credenciais do Learner Lab expiram (`ExpiredToken`) e precisam ser renovadas em
  `~/.aws/credentials` antes de cada sessão. O `meu_ip_cidr` restringe o acesso
  ao Superset ao meu IP, então trocar de rede exige um novo `apply`.
- **Terraform no Windows:** os `local-exec` do `main.tf` usam sintaxe bash, mas no
  Windows o Terraform os executa pelo `cmd`. Precisei adicionar
  `interpreter = ["bash", "-c"]` (só localmente) e manter esse ajuste até depois
  do `destroy`, que também usa o `local-exec`. O `core.autocrlf=true` do Git
  converte os arquivos para **CRLF**. O `superset_user_data.sh.tftpl` com `\r`
  quebra o script de instalação na EC2 (Linux), por isso converti para **LF**
  (`sed -i 's/\r$//'`). No Git Bash, caminhos começando por `/` em comandos AWS
  exigem `MSYS_NO_PATHCONV=1`.
- **Qualidade de dados:** campos vazios são esperados (cancelado não tem entrega
  nem nota, e nem todo cliente avalia). Por isso cada métrica precisa do
  denominador certo: nota média só sobre avaliações, % de atraso só sobre itens
  entregues. Ao reagregar percentuais (por região ou categoria), usei a **média
  ponderada** pelo número de itens, não a média simples dos percentuais.
- **Athena e views:** criar a camada gold como **views** deixa a regra de negócio
  versionada em SQL (`03_views_atividade.sql`), revisável e única para todos os
  gráficos. O Superset só agrega resultados pequenos. Validei os números das
  views localmente contra os CSVs e depois no Athena. O JOIN com a chuva
  (cidade + data) e o *workgroup* certo (sem ele o Athena pede o local dos
  resultados) foram os pontos de atenção.
- **Correlação × causa:** a view `vw_atraso_chuva_regiao` mostrou que a relação
  chuva → atraso aparece dentro de cada região. Mesmo assim, chuva e pico de
  vendas coincidem no calendário, então a conclusão honesta é de correlação.
- **Superset:** cadastrei datasets, gráficos e o dashboard com filtros nativos
  pela API REST 3.1.3 (login, CSRF, datasets, charts, dashboard), o que deixa a
  montagem repetível. O escopo do filtro precisa listar só os gráficos que têm a
  coluna filtrada.
- **O que eu faria diferente:** particionar a base por mês no S3 (Parquet) para
  reduzir o custo de varredura do Athena; versionar a criação do dashboard
  (export/import do Superset) junto com o Terraform; e começar pelas perguntas
  de negócio para desenhar as views a partir delas.

## Referências

- Base tratada fornecida pelo professor: `aws-lab/data/pedidos_mercadofacil_tratado.csv`
  (MercadoFácil, 2025, sem dados pessoais), repositório `Tavares785/aula_bigdata_2026`.
- Open-Meteo — Historical Weather API (chuva diária por cidade, 2025):
  https://open-meteo.com/en/docs/historical-weather-api
- BrasilAPI — Feriados Nacionais: https://brasilapi.com.br/docs#tag/Feriados-Nacionais
- Amazon Athena — documentação (CREATE VIEW, workgroups, Presto/Trino SQL):
  https://docs.aws.amazon.com/athena/latest/ug/what-is.html
- AWS Glue Data Catalog: https://docs.aws.amazon.com/glue/latest/dg/catalog-and-crawler.html
- Apache Superset — documentação e API REST: https://superset.apache.org/docs/intro e
  https://superset.apache.org/docs/api
- Terraform — AWS Provider e provisioner `local-exec` (`interpreter`):
  https://registry.terraform.io/providers/hashicorp/aws/latest/docs e
  https://developer.hashicorp.com/terraform/language/resources/provisioners/local-exec
- Knaflic, C. N. (2015). *Storytelling with Data*. Wiley.
- Reis, J.; Housley, M. (2022). *Fundamentals of Data Engineering*. O'Reilly.

## Checklist de Entregáveis

- [x] Pelo menos uma visualização/dashboard interativo foi criado
      (Zeppelin ou Superset)
- [x] O dashboard/visualização foi conectado aos dados processados nas
      etapas anteriores (Aulas 12 e 13) ou à base tratada fornecida na
      Aula 14 (`pedidos_mercadofacil_tratado.csv`)
- [x] A apresentação final do projeto está pronta
- [x] Print(s) ou link de acesso ao dashboard foram anexados a esta PR
      (comentário ou pasta `evidencias/`, à escolha do grupo)
