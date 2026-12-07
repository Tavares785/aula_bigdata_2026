# Roteiro do pitch (8 min) — Eloísa Brandão, RA 2325096

Slides: [`apresentacao_aula14.pdf`](apresentacao_aula14.pdf) (11 páginas; a última é o
apêndice da arguição técnica).

| Tempo | Slides | Bloco |
|---|---|---|
| 0:00–1:00 | 1–2 | Problema |
| 1:00–3:00 | 3 | Arquitetura |
| 3:00–7:00 | 4–8 (+ dashboard ao vivo) | Demonstração e insights |
| 7:00–8:00 | 9–10 | Recomendação e lições aprendidas |

## 1. Problema (1 min) — slides 1 e 2

> "A diretoria da MercadoFácil fez três perguntas: onde e por que as entregas
> atrasam, quanto esse atraso custa em nota e em devolução, e como a Black Friday
> e o Natal pressionam a operação. Em 2025 foram R$ 3,3 milhões de receita e
> 6.706 pedidos, com ticket médio de R$ 491,78 e nota média 4,11. Mas 16,27 % dos
> itens entregues chegaram atrasados, e é isso que eu vou destrinchar."

## 2. Arquitetura (2 min) — slide 3

> "Tudo sobe com um `terraform apply`. Ele cria o bucket S3, envia os três CSVs
> (pedidos, chuva diária da Open-Meteo e feriados da BrasilAPI), registra as
> tabelas no Glue Catalog, cria o workgroup do Athena e uma EC2 com o Superset já
> ligado ao Athena, aberta só para o meu IP. A camada gold são 11 views no Athena:
> as 6 pedidas, as 2 de exemplo, o teste 'chuva ou região' e 2 bônus, de devolução
> e de transportadora. Rodando no Windows, aprendi que os `local-exec` precisam do
> `interpreter` bash e que o script da EC2 tem que estar em LF. No fim, um
> `terraform destroy` apaga tudo."

## 3. Demonstração ao vivo (4 min) — slides 4 a 8 + Superset

Abrir o Superset → **Dashboards → "MercadoFácil 2025 — Entregas, Avaliações e
Sazonalidade"**.

1. **KPIs (20 s):** "Os quatro números do slide 2 vêm direto da `vw_kpis`."
2. **Linha diária (40 s):** dar zoom em novembro. "O pico é 28/11, a Black Friday:
   142 pedidos contra uma média de 18,4 por dia. Dezembro fica num platô alto:
   nov e dez somam 24,8 % da receita do ano."
3. **Atraso → nota → devolução (50 s):** "No prazo, a nota é 4,39; com 8 dias ou
   mais de atraso, cai para 1,24. A devolução vai de 3 % para 16,2 %, e R$ 65 mil
   do valor devolvido vêm de itens atrasados."
4. **Transportadora e estado (40 s):** "Correios atrasam 20,1 %, a Entrega
   Própria 11 %. Por estado, PA e AM lideram."
5. **Filtro Região = Norte (50 s):** aplicar no painel da esquerda. "O filtro
   atualiza dois gráficos ao mesmo tempo: sobram PA e AM, e no gráfico de chuva
   por região o Norte vai de 14,7 % sem chuva para 31,7 % com chuva muito forte."
   Depois, limpar o filtro.
6. **Chuva e feriados (30 s):** "Com chuva forte, o atraso vai de 12,8 % para
   31,5 %, e isso aparece dentro de todas as regiões. Mas é correlação: a chuva
   coincide com o verão e o pico de vendas. Feriados têm mais pedidos por dia
   (21,9 contra 18,2) e mais atraso (1,12 contra 0,71 dia), também correlação."
7. **Filtro Categoria (10 s):** mostrar que cancelamento/devolução e receita
   mensal mudam juntos.

Se a rede falhar, usar os prints `evidencias/03-dashboard-superset.png` e
`03b-dashboard-filtro-regiao-norte.png` (slide 8).

## 4. Recomendação e lições (1 min) — slides 9 e 10

> "Recomendo três coisas: renegociar ou trocar a transportadora nas rotas do
> Norte, usar prazo dinâmico em dias de chuva forte e em nov/dez, e reforçar a
> capacidade a partir de meados de novembro. A meta é levar o atraso de 16,3 %
> para menos de 12 %. Antes de investir na tese da chuva, eu rodaria um teste
> controlado. Das lições: infraestrutura como código no Learner Lab e no Windows,
> o denominador certo nas métricas e separar correlação de causa."

## Arguição técnica — respostas preparadas

**Por que Athena + Superset?**
O Athena é serverless e cobra por dado lido. Com 10 mil linhas o custo é quase
zero, e não há cluster ligado nem manutenção. O Superset é open source, conecta
ao Athena via PyAthena, tem filtros nativos que afetam vários gráficos e roda
numa EC2 que o Terraform cria e destrói.

**Por que views e não tabelas?**
A regra de negócio fica num só lugar, em SQL versionado (`03_views_atividade.sql`)
e revisável no PR. Todos os gráficos usam a mesma definição, e a view sempre lê
o dado atual. O Superset só agrega resultados pequenos. Com volume grande, eu
materializaria com CTAS em Parquet particionado por mês para reduzir a varredura.

**A chuva causa o atraso?**
Não dá para afirmar. O `% atrasados` sobe de 12,8 % para 31,5 %, e com chuva muito
forte o atraso é maior que sem chuva em todas as regiões (`vw_atraso_chuva_regiao`).
Isso descarta a explicação "é só a região". Mas a chuva coincide com o verão e
com o pico de nov/dez, e a análise é observacional. Para falar em causa eu
controlaria mês e volume (por exemplo, uma regressão com mês, região e
transportadora) ou faria um teste A/B de prazo dinâmico.

**Como garantir o destroy?**
Todos os recursos (S3 com os objetos, Glue, workgroup do Athena, security group
e EC2) foram criados pelo Terraform e estão no state. O `terraform destroy`
remove tudo, e conferi "Destroy complete!" (print `04`). O ajuste local do
`interpreter` no `main.tf` só foi desfeito depois do destroy, porque o destroy
também executa o `local-exec`. Como redundância, dá para conferir no console
que não sobrou EC2 nem bucket.

**Como os percentuais são agregados no dashboard?**
Por região e por categoria, uso a média ponderada pelos itens
(Σ pct × itens / Σ itens), não a média simples dos percentuais das linhas.

**Qual foi o maior problema técnico?**
Rodar no Windows: o Terraform executava os `local-exec` pelo `cmd` (resolvido
com `interpreter = ["bash", "-c"]`), e o `core.autocrlf` deixava o script de
instalação da EC2 com CRLF, o que quebra o bash no Linux (resolvido convertendo
para LF).
