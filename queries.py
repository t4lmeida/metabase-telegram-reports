"""Todas as consultas SQL do projeto.

As instruções utilizam um esquema fictício para demonstração de portfólio,
preservando a lógica original de agregações, CTEs e cálculos de métricas.
A autorização dos usuários é feita exclusivamente na camada do Telegram.
"""

# ---- Vendas ----
SQL_VENDAS = """
SELECT 
    COUNT(DISTINCT p.id_pedido) AS total_pedidos,
    SUM(COALESCE(i.qtd_vendida, 0) + COALESCE(i.qtd_faturada, 0)) AS qtd_total_vendida,
    SUM(COALESCE(i.qtd_vendida, 0)) AS qtd_pendente,
    SUM(COALESCE(i.qtd_faturada, 0)) AS qtd_faturada,
    SUM(COALESCE(i.qtd_cancelada, 0)) AS qtd_cancelada,
    SUM(
        (COALESCE(i.preco_unitario, 0) * (COALESCE(i.qtd_vendida, 0) + COALESCE(i.qtd_faturada, 0))) - 
        (
            (COALESCE(i.preco_unitario, 0) * (COALESCE(i.qtd_vendida, 0) + COALESCE(i.qtd_faturada, 0))) * 
            (COALESCE(p.desconto_percentual + COALESCE(p.desconto_extra, 0), 0) / 100)
        )
    ) AS valor_liq_total
FROM erp_vendas.pedidos p
INNER JOIN erp_vendas.itens_pedido i ON (p.id_pedido = i.id_pedido)
WHERE 1 = 1
  AND (p.data_emissao >= %s) 
  AND (p.data_emissao <= %s)
  AND p.status_periodo >= '0' 
  AND p.status_periodo <= '9999';
"""

# ---- Faturamento ----
SQL_FATURAMENTO = """
WITH consulta_faturamento AS MATERIALIZED (
    -- Captura saídas padrão
    SELECT 
        i.id_fatura,
        i.quantidade,
        i.valor_liquido,
        n.tipo_movimento
    FROM erp_faturamento.notas_fiscais nf  
    INNER JOIN erp_faturamento.itens_nota i 
        ON nf.id_fatura = i.id_fatura AND nf.serie = i.serie 
    LEFT JOIN erp_faturamento.natureza_operacao n 
        ON i.cod_natureza = n.cod_natureza
    WHERE nf.id_filial IN (1, 2, 101, 102)  
      AND i.valor_liquido > 0 
      AND n.tipo_movimento IN ('V', 'D', 'B', 'C') 
      AND i.tipo_item = 'P' 
      AND nf.status_impressao IN ('N', 'S')
      AND (
          (n.tipo_movimento IN ('V', 'D', 'C') AND nf.data_emissao >= %s AND nf.data_emissao <= %s)
          OR
          (n.tipo_movimento = 'B' AND nf.data_saida >= %s AND nf.data_saida <= %s)
      )

    UNION ALL

    -- Captura entradas e devoluções
    SELECT 
        ie.numero_fatura AS id_fatura,
        ie.quantidade,
        ((COALESCE(ie.quantidade, 0) * COALESCE(ie.valor_unitario, 0)) - COALESCE(ie.desconto, 0)) AS valor_liquido,
        ne.tipo_movimento
    FROM erp_faturamento.notas_entrada nfe
    INNER JOIN erp_faturamento.itens_nota_entrada ie 
        ON nfe.numero_fiscal = ie.numero_fatura 
       AND nfe.serie = ie.serie 
       AND nfe.id_credor = ie.id_credor
    LEFT JOIN erp_faturamento.natureza_operacao ne 
        ON ie.cod_natureza = ne.cod_natureza
    WHERE nfe.id_filial IN (1, 2, 101, 102)
      AND ne.tipo_movimento IN ('D', 'C')
      AND ie.tipo_item = 'P'
      AND nfe.data_entrada >= %s 
      AND nfe.data_entrada <= %s
)
SELECT 
    COALESCE(SUM(CASE WHEN tipo_movimento = 'V' THEN quantidade ELSE 0 END), 0) AS qtd_vendas,
    COALESCE(SUM(CASE WHEN tipo_movimento IN ('D', 'C') THEN quantidade ELSE 0 END), 0) AS qtd_devolucoes,
    COALESCE(SUM(CASE WHEN tipo_movimento = 'B' THEN quantidade ELSE 0 END), 0) AS qtd_bonificacoes,
    (
        COALESCE(SUM(CASE WHEN tipo_movimento = 'V' THEN quantidade ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN tipo_movimento IN ('D', 'C') THEN quantidade ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN tipo_movimento = 'B' THEN quantidade ELSE 0 END), 0)
    ) AS qtd_liquida,

    COALESCE(SUM(CASE WHEN tipo_movimento = 'V' THEN valor_liquido ELSE 0 END), 0) AS valor_vendas,
    COALESCE(SUM(CASE WHEN tipo_movimento IN ('D', 'C') THEN valor_liquido ELSE 0 END), 0) AS valor_devolucoes,
    COALESCE(SUM(CASE WHEN tipo_movimento = 'B' THEN valor_liquido ELSE 0 END), 0) AS valor_bonificacoes,
    (
        COALESCE(SUM(CASE WHEN tipo_movimento = 'V' THEN valor_liquido ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN tipo_movimento IN ('D', 'C') THEN valor_liquido ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN tipo_movimento = 'B' THEN valor_liquido ELSE 0 END), 0)
    ) AS receita_liquida
FROM consulta_faturamento;
"""

# ---- Produção ----
SQL_PRODUCAO_SETOR = """
SELECT 
    COALESCE(s.descricao, a.id_ordem) AS setor_desc,
    CASE WHEN a.cod_cliente = '00001' THEN 'Produção Interna' ELSE 'Produção Externa' END AS tipo_producao,
    SUM(
        COALESCE(a.qtd_boa, 0) + 
        COALESCE(a.qtd_segunda_qualidade, 0) + 
        COALESCE(a.qtd_incompleta, 0) + 
        COALESCE(a.qtd_perdida, 0)
    ) AS total_quant
FROM erp_producao.apontamentos a 
LEFT JOIN erp_producao.setores s ON (s.id_setor = a.id_ordem)
WHERE a.data_apontamento >= %s AND a.data_apontamento <= %s
GROUP BY a.id_ordem, s.descricao, tipo_producao
ORDER BY a.id_ordem, tipo_producao;
"""

SQL_ESTOQUE_ENTRADA = """
SELECT 
    COALESCE(SUM(COALESCE(a.qtd_boa, 0)), 0) AS q1,
    COALESCE(SUM(COALESCE(a.qtd_segunda_qualidade, 0)), 0) AS q2
FROM erp_producao.apontamentos a
WHERE a.id_ordem = '90' 
  AND a.data_apontamento >= %s AND a.data_apontamento <= %s;
"""

SQL_PECAS_PERDIDAS = """
SELECT 
    COALESCE(SUM(COALESCE(a.qtd_perdida, 0)), 0) AS total_perdidas
FROM erp_producao.apontamentos a
WHERE a.data_apontamento >= %s AND a.data_apontamento <= %s;
"""