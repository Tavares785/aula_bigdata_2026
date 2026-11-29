-- Execute no workgroup mercadofacil-aula12 após a execução do Crawler.
SELECT regiao, SUM(itens_entregues) AS entregues,
       SUM(itens_com_prazo) AS com_prazo,
       SUM(itens_atrasados) AS atrasados,
       ROUND(100.0 * SUM(itens_atrasados) / NULLIF(SUM(itens_com_prazo), 0), 2) AS pct_atraso
FROM mercadofacil_aula12.logistica_mensal
GROUP BY regiao
ORDER BY pct_atraso DESC;

SELECT faixa_atraso, itens_com_prazo, itens_avaliados,
       ROUND(1.0 * soma_notas / NULLIF(itens_avaliados, 0), 2) AS nota_media,
       ROUND(100.0 * itens_devolvidos / NULLIF(itens_com_prazo, 0), 2) AS pct_devolucao
FROM mercadofacil_aula12.experiencia_pontualidade;
