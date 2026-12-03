-- Consultas no Athena sobre o banco mercadofacil_aula12
-- (workgroup: output athena_workgroup do Terraform)

-- 1) Conferencia da silver: linhas, pedidos e status
SELECT status_pedido, COUNT(*) AS itens, COUNT(DISTINCT pedido_id) AS pedidos
FROM pedidos
GROUP BY status_pedido
ORDER BY itens DESC;

-- 2) Quarentena: quantas linhas e por qual motivo
SELECT motivo_quarentena, COUNT(*) AS linhas
FROM pedidos_quarentena
GROUP BY motivo_quarentena
ORDER BY linhas DESC;

-- 3) Gold: o atraso derruba a nota?
SELECT * FROM atraso_nota ORDER BY faixa_atraso;

-- 4) Gold: regioes/transportadoras com mais atraso (ano todo)
SELECT regiao,
       transportadora,
       SUM(itens_entregues)                                             AS itens,
       ROUND(SUM(pct_atrasados * itens_entregues) / SUM(itens_entregues), 1) AS pct_atrasados
FROM atraso_logistica
GROUP BY regiao, transportadora
ORDER BY pct_atrasados DESC
LIMIT 10;

-- 5) Gold: categorias com mais cancelamento + devolucao
SELECT categoria,
       SUM(itens)                                                              AS itens,
       ROUND(SUM((pct_cancelado + pct_devolvido) * itens) / SUM(itens), 1)     AS pct_problemas
FROM problemas_categoria_canal
GROUP BY categoria
ORDER BY pct_problemas DESC;

-- 6) Gold: top dias de venda (Black Friday / Natal)
SELECT * FROM vendas_diarias ORDER BY receita DESC LIMIT 10;
