-- Execute cada CREATE separadamente no Athena, no banco da Aula 14.
-- Taxas no nível de item; pedidos e ticket usam pedido_id distinto.

CREATE OR REPLACE VIEW vw_atraso_nota AS
SELECT CASE
           WHEN atraso_dias <= 0 THEN '0 - no prazo'
           WHEN atraso_dias <= 3 THEN '1-3 dias'
           WHEN atraso_dias <= 7 THEN '4-7 dias'
           ELSE '8+ dias'
       END AS faixa_atraso,
       COUNT(*) AS avaliacoes,
       ROUND(AVG(nota_avaliacao), 2) AS nota_media
FROM pedidos
WHERE status_pedido = 'entregue'
  AND nota_avaliacao IS NOT NULL
  AND atraso_dias IS NOT NULL
GROUP BY 1;

CREATE OR REPLACE VIEW vw_problemas_categoria AS
SELECT categoria,
       canal,
       COUNT(*) AS itens,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'cancelado' THEN 1 ELSE 0 END), 2) AS pct_cancelado,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'devolvido' THEN 1 ELSE 0 END), 2) AS pct_devolvido
FROM pedidos
GROUP BY 1, 2;

CREATE OR REPLACE VIEW vw_serie_diaria AS
SELECT data_pedido AS dia,
       COUNT(DISTINCT pedido_id) AS pedidos,
       ROUND(SUM(valor_total), 2) AS receita,
       ROUND(SUM(valor_total) / NULLIF(COUNT(DISTINCT pedido_id), 0), 2) AS ticket_medio
FROM pedidos
WHERE status_pedido = 'entregue'
GROUP BY 1;

CREATE OR REPLACE VIEW vw_kpis AS
WITH totais AS (
    SELECT SUM(CASE WHEN status_pedido = 'entregue' THEN valor_total END) AS receita,
           COUNT(DISTINCT CASE WHEN status_pedido = 'entregue' THEN pedido_id END) AS pedidos,
           AVG(CASE WHEN status_pedido = 'entregue'
                    THEN CASE WHEN atraso_dias > 0 THEN 1 ELSE 0 END END) AS taxa_atraso,
           AVG(CASE WHEN status_pedido = 'entregue' THEN nota_avaliacao END) AS nota,
           AVG(CASE WHEN status_pedido IN ('cancelado', 'devolvido') THEN 1 ELSE 0 END) AS taxa_problemas
    FROM pedidos
)
SELECT ROUND(receita, 2) AS receita_total,
       pedidos,
       ROUND(receita / NULLIF(pedidos, 0), 2) AS ticket_medio,
       ROUND(100.0 * taxa_atraso, 2) AS pct_itens_atrasados,
       ROUND(nota, 2) AS nota_media,
       ROUND(100.0 * taxa_problemas, 2) AS pct_cancelado_devolvido
FROM totais;

CREATE OR REPLACE VIEW vw_atraso_chuva AS
SELECT CASE
           WHEN c.chuva_3d_mm < 5  THEN '1) sem chuva (<5 mm)'
           WHEN c.chuva_3d_mm < 20 THEN '2) fraca (5-20)'
           WHEN c.chuva_3d_mm < 40 THEN '3) forte (20-40)'
           ELSE '4) muito forte (40+)'
       END AS faixa_chuva,
       COUNT(*) AS itens,
       ROUND(AVG(p.atraso_dias), 2) AS atraso_medio_dias,
       ROUND(100.0 * AVG(CASE WHEN p.atraso_dias > 0 THEN 1 ELSE 0 END), 2) AS pct_atrasados
FROM pedidos p
JOIN chuva_diaria c ON p.cidade = c.cidade AND p.data_pedido = c.dia
WHERE p.status_pedido = 'entregue' AND c.chuva_3d_mm IS NOT NULL
GROUP BY 1;

CREATE OR REPLACE VIEW vw_feriados AS
SELECT CASE WHEN f.dia IS NULL THEN 'dia comum' ELSE 'feriado' END AS tipo_dia,
       COUNT(DISTINCT p.data_pedido) AS dias,
       COUNT(DISTINCT p.pedido_id) AS pedidos,
       ROUND(CAST(COUNT(DISTINCT p.pedido_id) AS DOUBLE) / COUNT(DISTINCT p.data_pedido), 2) AS pedidos_por_dia,
       ROUND(AVG(p.atraso_dias), 2) AS atraso_medio_dias
FROM pedidos p
LEFT JOIN (SELECT DISTINCT dia FROM feriados) f ON p.data_pedido = f.dia
WHERE p.status_pedido = 'entregue'
GROUP BY 1;

-- Bônus: entre itens que tiveram entrega, a devolução é mais frequente
-- após o prazo prometido?
CREATE OR REPLACE VIEW vw_devolucao_atraso AS
SELECT CASE WHEN atraso_dias > 0 THEN 'atrasado' ELSE 'no prazo' END AS pontualidade,
       COUNT(*) AS itens,
       SUM(CASE WHEN status_pedido = 'devolvido' THEN 1 ELSE 0 END) AS devolvidos,
       ROUND(100.0 * AVG(CASE WHEN status_pedido = 'devolvido' THEN 1 ELSE 0 END), 2) AS pct_devolvido
FROM pedidos
WHERE status_pedido IN ('entregue', 'devolvido') AND atraso_dias IS NOT NULL
GROUP BY 1;
