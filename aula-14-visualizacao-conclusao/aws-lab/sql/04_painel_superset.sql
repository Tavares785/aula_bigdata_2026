-- Granularidade de item para aplicar os filtros antes de calcular os indicadores.
CREATE OR REPLACE VIEW vw_painel_itens AS
SELECT p.pedido_id,
       p.data_pedido,
       p.regiao,
       p.canal,
       p.estado,
       p.transportadora,
       p.categoria,
       p.status_pedido,
       p.valor_total,
       p.atraso_dias,
       p.nota_avaliacao,
       CASE
           WHEN p.atraso_dias IS NULL THEN NULL
           WHEN p.atraso_dias <= 0 THEN '0 - no prazo'
           WHEN p.atraso_dias <= 3 THEN '1-3 dias'
           WHEN p.atraso_dias <= 7 THEN '4-7 dias'
           ELSE '8+ dias'
       END AS faixa_atraso,
       CASE
           WHEN c.chuva_3d_mm IS NULL THEN NULL
           WHEN c.chuva_3d_mm < 5 THEN '1) sem chuva (<5 mm)'
           WHEN c.chuva_3d_mm < 20 THEN '2) fraca (5-20)'
           WHEN c.chuva_3d_mm < 40 THEN '3) forte (20-40)'
           ELSE '4) muito forte (40+)'
       END AS faixa_chuva,
       CASE WHEN f.dia IS NULL THEN 'dia comum' ELSE 'feriado' END AS tipo_dia,
       CASE
           WHEN p.atraso_dias IS NULL THEN NULL
           WHEN p.atraso_dias > 0 THEN 'atrasado'
           ELSE 'no prazo'
       END AS pontualidade
FROM pedidos p
LEFT JOIN chuva_diaria c ON p.cidade = c.cidade AND p.data_pedido = c.dia
LEFT JOIN (SELECT DISTINCT dia FROM feriados) f ON p.data_pedido = f.dia;
