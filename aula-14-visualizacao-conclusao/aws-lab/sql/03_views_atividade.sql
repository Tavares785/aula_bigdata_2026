-- Missao 2.3 - Views gold criadas pelo grupo (Athena/Trino).
-- Rode cada CREATE separadamente. Convencao: "receita" = soma de
-- valor_total dos itens ENTREGUES; metricas de atraso/nota usam itens
-- entregues; pct de problemas usa TODOS os itens.

-- A) O atraso derruba a nota? ------------------------------------------
CREATE OR REPLACE VIEW vw_atraso_nota AS
SELECT CASE
           WHEN atraso_dias <= 0 THEN '1) 0 - no prazo'
           WHEN atraso_dias <= 3 THEN '2) 1-3 dias'
           WHEN atraso_dias <= 7 THEN '3) 4-7 dias'
           ELSE '4) 8+ dias'
       END                                          AS faixa_atraso,
       COUNT(*)                                      AS avaliacoes,
       ROUND(AVG(nota_avaliacao), 2)                 AS nota_media
FROM pedidos
WHERE status_pedido = 'entregue'
  AND nota_avaliacao IS NOT NULL
GROUP BY 1
ORDER BY 1;

-- B) Quais categorias/canais tem mais cancelamento e devolucao? --------
CREATE OR REPLACE VIEW vw_problemas_categoria AS
SELECT categoria,
       canal,
       COUNT(*)                                                      AS itens,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'cancelado'
                              THEN 1.0 ELSE 0.0 END), 1)            AS pct_cancelado,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'devolvido'
                              THEN 1.0 ELSE 0.0 END), 1)            AS pct_devolvido
FROM pedidos
GROUP BY categoria, canal;

-- C) Serie diaria: Black Friday e Natal aparecem? ---------------------
CREATE OR REPLACE VIEW vw_serie_diaria AS
SELECT data_pedido                                   AS dia,
       COUNT(DISTINCT pedido_id)                     AS pedidos,
       ROUND(SUM(valor_total), 2)                     AS receita,
       ROUND(SUM(valor_total) / COUNT(DISTINCT pedido_id), 2) AS ticket_medio
FROM pedidos
WHERE status_pedido = 'entregue'
GROUP BY data_pedido
ORDER BY dia;

-- D) KPIs gerais (uma unica linha) ------------------------------------
CREATE OR REPLACE VIEW vw_kpis AS
SELECT (SELECT ROUND(SUM(valor_total), 2)
        FROM pedidos WHERE status_pedido = 'entregue')               AS receita_total,
       (SELECT COUNT(DISTINCT pedido_id)
        FROM pedidos WHERE status_pedido = 'entregue')               AS pedidos,
       (SELECT ROUND(SUM(valor_total) / COUNT(DISTINCT pedido_id), 2)
        FROM pedidos WHERE status_pedido = 'entregue')               AS ticket_medio,
       (SELECT ROUND(100.0 * AVG(CASE WHEN atraso_dias > 0
                                       THEN 1.0 ELSE 0.0 END), 1)
        FROM pedidos WHERE status_pedido = 'entregue')                AS pct_itens_atrasados,
       (SELECT ROUND(AVG(nota_avaliacao), 2)
        FROM pedidos
        WHERE status_pedido = 'entregue' AND nota_avaliacao IS NOT NULL) AS nota_media,
       (SELECT ROUND(100.0 * AVG(CASE WHEN status_pedido
                                        IN ('cancelado', 'devolvido')
                                       THEN 1.0 ELSE 0.0 END), 1)
        FROM pedidos)                                                AS pct_cancelado_devolvido;

-- E) A chuva explica o atraso? (JOIN com chuva_diaria) -----------------
CREATE OR REPLACE VIEW vw_atraso_chuva AS
SELECT CASE
           WHEN c.chuva_3d_mm < 5  THEN '1) sem chuva (<5 mm)'
           WHEN c.chuva_3d_mm < 20 THEN '2) fraca (5-20)'
           WHEN c.chuva_3d_mm < 40 THEN '3) forte (20-40)'
           ELSE '4) muito forte (40+)'
       END                                            AS faixa_chuva,
       COUNT(*)                                       AS itens,
       ROUND(AVG(p.atraso_dias), 2)                    AS atraso_medio_dias,
       ROUND(100.0 * AVG(CASE WHEN p.atraso_dias > 0
                               THEN 1.0 ELSE 0.0 END), 1) AS pct_atrasados
FROM pedidos p
JOIN chuva_diaria c
  ON p.cidade = c.cidade
 AND p.data_pedido = c.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1
ORDER BY 1;

-- F) Feriado muda a operacao? (JOIN com feriados) ----------------------
CREATE OR REPLACE VIEW vw_feriados AS
SELECT CASE WHEN f.dia IS NOT NULL THEN 'feriado' ELSE 'dia comum' END AS tipo_dia,
       COUNT(DISTINCT p.data_pedido)                    AS dias,
       COUNT(DISTINCT p.pedido_id)                      AS pedidos,
       ROUND(COUNT(DISTINCT p.pedido_id)
             / COUNT(DISTINCT p.data_pedido), 1)        AS pedidos_por_dia,
       ROUND(AVG(p.atraso_dias), 2)                     AS atraso_medio_dias
FROM pedidos p
LEFT JOIN (SELECT DISTINCT dia FROM feriados) f
  ON p.data_pedido = f.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1;

-- BONUS) Pergunta do grupo: o perfil do cliente muda o ticket? ----------
CREATE OR REPLACE VIEW vw_segmento_ticket AS
SELECT cliente_segmento,
       COUNT(DISTINCT pedido_id)                       AS pedidos,
       ROUND(SUM(valor_total), 2)                       AS receita,
       ROUND(SUM(valor_total) / COUNT(DISTINCT pedido_id), 2) AS ticket_medio,
       ROUND(AVG(nota_avaliacao), 2)                   AS nota_media
FROM pedidos
WHERE status_pedido = 'entregue'
GROUP BY cliente_segmento;
