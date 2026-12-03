-- Missao 2.3 - Views da camada gold (Athena / Trino)
-- RA 6325300
--
-- Convencoes (mesmas de 02_views_prontas.sql):
--   * "receita" = soma de valor_total dos itens ENTREGUES;
--   * metricas de atraso e nota usam so itens ENTREGUES;
--   * percentuais de cancelamento/devolucao usam TODOS os itens.
-- As faixas recebem um prefixo numerico ('1) ...') para ordenar no grafico.
-- Rode cada CREATE separadamente no console do Athena.

-- ---------------------------------------------------------------------------
-- A) vw_atraso_nota  ->  o atraso derruba a nota?
--    Colunas: faixa_atraso, avaliacoes, nota_media
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_atraso_nota AS
SELECT CASE
           WHEN atraso_dias <= 0 THEN '1) 0 - no prazo'
           WHEN atraso_dias <= 3 THEN '2) 1-3 dias'
           WHEN atraso_dias <= 7 THEN '3) 4-7 dias'
           ELSE '4) 8+ dias'
       END                                 AS faixa_atraso,
       COUNT(*)                            AS avaliacoes,
       ROUND(AVG(nota_avaliacao), 2)       AS nota_media
FROM pedidos
WHERE status_pedido = 'entregue'
  AND nota_avaliacao IS NOT NULL
  AND atraso_dias IS NOT NULL
GROUP BY 1;


-- ---------------------------------------------------------------------------
-- B) vw_problemas_categoria  ->  cancelamento e devolucao por categoria/canal
--    Colunas: categoria, canal, itens, pct_cancelado, pct_devolvido
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_problemas_categoria AS
SELECT categoria,
       canal,
       COUNT(*)                                                                     AS itens,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'cancelado' THEN 1.0 ELSE 0.0 END), 1) AS pct_cancelado,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'devolvido' THEN 1.0 ELSE 0.0 END), 1) AS pct_devolvido
FROM pedidos
GROUP BY 1, 2;


-- ---------------------------------------------------------------------------
-- C) vw_serie_diaria  ->  Black Friday e Natal aparecem?
--    Colunas: dia, pedidos, receita, ticket_medio
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_serie_diaria AS
SELECT data_pedido                                              AS dia,
       COUNT(DISTINCT pedido_id)                                AS pedidos,
       ROUND(SUM(valor_total), 2)                               AS receita,
       ROUND(SUM(valor_total) / COUNT(DISTINCT pedido_id), 2)   AS ticket_medio
FROM pedidos
WHERE status_pedido = 'entregue'
GROUP BY 1;


-- ---------------------------------------------------------------------------
-- D) vw_kpis  ->  Big Numbers (uma unica linha)
--    Colunas: receita_total, pedidos, ticket_medio, pct_itens_atrasados,
--             nota_media, pct_cancelado_devolvido
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_kpis AS
WITH entregues AS (
    SELECT ROUND(SUM(valor_total), 2)                                              AS receita_total,
           COUNT(DISTINCT pedido_id)                                               AS pedidos,
           ROUND(SUM(valor_total) / COUNT(DISTINCT pedido_id), 2)                  AS ticket_medio,
           ROUND(100.0 * AVG(CASE WHEN atraso_dias > 0 THEN 1.0 ELSE 0.0 END), 1)  AS pct_itens_atrasados,
           ROUND(AVG(nota_avaliacao), 2)                                           AS nota_media
    FROM pedidos
    WHERE status_pedido = 'entregue'
),
todos AS (
    SELECT ROUND(100.0 * AVG(CASE WHEN status_pedido IN ('cancelado', 'devolvido')
                                  THEN 1.0 ELSE 0.0 END), 1)                       AS pct_cancelado_devolvido
    FROM pedidos
)
SELECT e.receita_total,
       e.pedidos,
       e.ticket_medio,
       e.pct_itens_atrasados,
       e.nota_media,
       t.pct_cancelado_devolvido
FROM entregues e
CROSS JOIN todos t;


-- ---------------------------------------------------------------------------
-- E) vw_atraso_chuva  ->  a chuva explica o atraso? (JOIN com chuva_diaria)
--    Colunas: faixa_chuva, itens, atraso_medio_dias, pct_atrasados
--    (a variante por regiao, para separar o efeito da chuva do efeito da
--     regiao, esta no final do arquivo: vw_atraso_chuva_regiao)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_atraso_chuva AS
SELECT CASE
           WHEN c.chuva_3d_mm < 5  THEN '1) sem chuva (<5 mm)'
           WHEN c.chuva_3d_mm < 20 THEN '2) fraca (5-20)'
           WHEN c.chuva_3d_mm < 40 THEN '3) forte (20-40)'
           ELSE '4) muito forte (40+)'
       END                                                                     AS faixa_chuva,
       COUNT(*)                                                                AS itens,
       ROUND(AVG(p.atraso_dias), 2)                                            AS atraso_medio_dias,
       ROUND(100.0 * AVG(CASE WHEN p.atraso_dias > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_atrasados
FROM pedidos p
JOIN chuva_diaria c
  ON p.cidade = c.cidade
 AND p.data_pedido = c.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1;


-- ---------------------------------------------------------------------------
-- F) vw_feriados  ->  feriado muda a operacao? (JOIN com feriados)
--    Colunas: tipo_dia, dias, pedidos, pedidos_por_dia, atraso_medio_dias
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_feriados AS
SELECT CASE WHEN f.dia IS NOT NULL THEN 'feriado' ELSE 'dia comum' END       AS tipo_dia,
       COUNT(DISTINCT p.data_pedido)                                          AS dias,
       COUNT(DISTINCT p.pedido_id)                                            AS pedidos,
       ROUND(1.0 * COUNT(DISTINCT p.pedido_id) / COUNT(DISTINCT p.data_pedido), 2) AS pedidos_por_dia,
       ROUND(AVG(p.atraso_dias), 2)                                           AS atraso_medio_dias
FROM pedidos p
LEFT JOIN (SELECT DISTINCT dia FROM feriados) f
       ON p.data_pedido = f.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1;


-- ---------------------------------------------------------------------------
-- E2) Apoio ao item E: chuva x regiao.
--     Mesmas faixas de chuva, quebradas por regiao. Se o atraso sobe com a
--     chuva DENTRO de cada regiao, ha sinal de efeito da chuva; se a diferenca
--     aparece so ENTRE regioes, o efeito e da regiao (rede logistica).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_atraso_chuva_regiao AS
SELECT p.regiao,
       CASE
           WHEN c.chuva_3d_mm < 5  THEN '1) sem chuva (<5 mm)'
           WHEN c.chuva_3d_mm < 20 THEN '2) fraca (5-20)'
           WHEN c.chuva_3d_mm < 40 THEN '3) forte (20-40)'
           ELSE '4) muito forte (40+)'
       END                                                                     AS faixa_chuva,
       COUNT(*)                                                                AS itens,
       ROUND(AVG(p.atraso_dias), 2)                                            AS atraso_medio_dias,
       ROUND(100.0 * AVG(CASE WHEN p.atraso_dias > 0 THEN 1.0 ELSE 0.0 END), 1) AS pct_atrasados
FROM pedidos p
JOIN chuva_diaria c
  ON p.cidade = c.cidade
 AND p.data_pedido = c.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1, 2;


-- ---------------------------------------------------------------------------
-- BONUS) vw_transportadora_nota
--    Pergunta do grupo: qual transportadora entrega pior, e quanto isso custa
--    em nota? Cruza transportadora x regiao (a mesma transportadora pode ir
--    bem numa regiao e mal em outra).
--    Colunas: transportadora, regiao, itens_entregues, atraso_medio_dias,
--             pct_atrasados, nota_media, pct_nota_baixa (nota <= 2)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_transportadora_nota AS
SELECT transportadora,
       regiao,
       COUNT(*)                                                                 AS itens_entregues,
       ROUND(AVG(atraso_dias), 2)                                               AS atraso_medio_dias,
       ROUND(100.0 * AVG(CASE WHEN atraso_dias > 0 THEN 1.0 ELSE 0.0 END), 1)   AS pct_atrasados,
       ROUND(AVG(nota_avaliacao), 2)                                            AS nota_media,
       ROUND(100.0 * AVG(CASE WHEN nota_avaliacao <= 2 THEN 1.0
                              WHEN nota_avaliacao IS NULL THEN NULL
                              ELSE 0.0 END), 1)                                 AS pct_nota_baixa
FROM pedidos
WHERE status_pedido = 'entregue'
GROUP BY 1, 2;
