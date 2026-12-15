"""Todas as consultas SQL do projeto, em um só lugar.

Este módulo contém apenas texto SQL (parâmetros %s = datas inicial/final).
Não há nenhuma regra de acesso aqui: a autorização dos usuários é feita
somente no telegram_bot.py.
"""

# ---- Vendas ----
SQL_VENDAS = """
SELECT 
    COUNT(DISTINCT PEDIDO.NUMERO) AS total_pedidos,
    SUM(COALESCE(PED_ITEN.QTDE, 0) + COALESCE(PED_ITEN.QTDE_F, 0)) AS qtd_total_vendida,
    SUM(COALESCE(PED_ITEN.QTDE, 0)) AS qtd_pendente,
    SUM(COALESCE(PED_ITEN.QTDE_F, 0)) AS qtd_faturada,
    SUM(COALESCE(PED_ITEN.QTDE_CANC, 0)) AS qtd_cancelada,
    SUM(
        (COALESCE(PED_ITEN.PRECO, 0) * (COALESCE(PED_ITEN.QTDE, 0) + COALESCE(PED_ITEN.QTDE_F, 0))) - 
        (
            (COALESCE(PED_ITEN.PRECO, 0) * (COALESCE(PED_ITEN.QTDE, 0) + COALESCE(PED_ITEN.QTDE_F, 0))) * 
            (COALESCE(PEDIDO.PER_DESC + COALESCE(PEDIDO.PERC_DESC_EMPENHO, 0), 0) / 100)
        )
    ) AS valor_liq_total
FROM schema_origem.pedidos PEDIDO
INNER JOIN schema_origem.itens_pedido PED_ITEN ON (PEDIDO.NUMERO = PED_ITEN.NUMERO)
WHERE 1 = 1
  AND (PEDIDO.DT_EMISSAO >= %s) 
  AND (PEDIDO.DT_EMISSAO <= %s)
  AND PEDIDO.PERIODO >= '0' 
  AND PEDIDO.PERIODO <= '9999';
"""

# ---- Faturamento ----
SQL_FATURAMENTO = """
WITH consulta_tela AS MATERIALIZED (
    SELECT 
        NOTAITEN.FATURA,
        NOTAITEN.QTDE,
        NOTAITEN.VALOR_LIQ,
        NATUREZA.TIPO
    FROM schema_origem.notas_fiscais NOTA  
    INNER JOIN schema_origem.itens_nota_fiscal NOTAITEN 
        ON NOTA.FATURA = NOTAITEN.FATURA AND NOTA.SERIE = NOTAITEN.SERIE 
    INNER JOIN schema_origem.empresas EMPRESA 
        ON EMPRESA.EMP_ID = NOTA.EMP_ID 
    LEFT JOIN schema_origem.naturezas_operacao NATUREZA 
        ON NOTAITEN.NATUREZA = NATUREZA.NATUREZA
    WHERE NOTA.EMP_ID IN (1, 2, 101, 102)  
      AND NOTAITEN.VALOR > 0 
      AND NOTAITEN.EMPENHO = 'N' 
      AND (NATUREZA.TIPO = 'V' OR NATUREZA.TIPO = 'D' OR NATUREZA.TIPO = 'B' OR NATUREZA.TIPO = 'C') 
      AND NOTAITEN.TIPO_IT = 'P' 
      AND (NOTA.IMPRESSO = 'N' OR NOTA.IMPRESSO = 'S')
      AND (
          (NATUREZA.TIPO IN ('V', 'D', 'C') AND NOTA.DT_EMISSAO >= %s AND NOTA.DT_EMISSAO <= %s)
          OR
          (NATUREZA.TIPO = 'B' AND NOTA.DT_SAIDA >= %s AND NOTA.DT_SAIDA <= %s)
      )

    UNION ALL

    SELECT 
        NOTAITEN.NUMERO AS FATURA,
        NOTAITEN.QTDE,
        ((COALESCE(NOTAITEN.QTDE, 0) * COALESCE(NOTAITEN.VALOR, 0)) - COALESCE(NOTAITEN.DESCONTO, 0)) AS VALOR_LIQ,
        NATUREZA.TIPO
    FROM schema_origem.notas_entrada NOTA
    INNER JOIN schema_origem.empresas EMPRESA 
        ON EMPRESA.EMP_ID = NOTA.EMP_ID
    INNER JOIN schema_origem.itens_nota_entrada NOTAITEN 
        ON NOTA.NOTAFISCAL = NOTAITEN.NUMERO 
       AND NOTA.SERIE = NOTAITEN.SERIE 
       AND NOTA.CREDOR = NOTAITEN.CODCRE
    LEFT JOIN schema_origem.naturezas_operacao NATUREZA 
        ON NOTAITEN.NATUREZA = NATUREZA.NATUREZA
    WHERE NOTA.EMP_ID IN (1, 2, 101, 102)
      AND NATUREZA.TIPO IN ('D', 'C')
      AND NOTAITEN.TIPO = 'P'
      AND NOTA.DT_ENTRADA >= %s 
      AND NOTA.DT_ENTRADA <= %s
)
SELECT 
    COALESCE(SUM(CASE WHEN TIPO = 'V' THEN QTDE ELSE 0 END), 0) AS qtd_vendas,
    COALESCE(SUM(CASE WHEN TIPO = 'D' OR TIPO = 'C' THEN QTDE ELSE 0 END), 0) AS qtd_devolucoes,
    COALESCE(SUM(CASE WHEN TIPO = 'B' THEN QTDE ELSE 0 END), 0) AS qtd_bonificacoes,
    (
        COALESCE(SUM(CASE WHEN TIPO = 'V' THEN QTDE ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN TIPO = 'D' OR TIPO = 'C' THEN QTDE ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN TIPO = 'B' THEN QTDE ELSE 0 END), 0)
    ) AS qtd_liquida,

    COALESCE(SUM(CASE WHEN TIPO = 'V' THEN VALOR_LIQ ELSE 0 END), 0) AS valor_vendas,
    COALESCE(SUM(CASE WHEN TIPO = 'D' OR TIPO = 'C' THEN VALOR_LIQ ELSE 0 END), 0) AS valor_devolucoes,
    COALESCE(SUM(CASE WHEN TIPO = 'B' THEN VALOR_LIQ ELSE 0 END), 0) AS valor_bonificacoes,
    (
        COALESCE(SUM(CASE WHEN TIPO = 'V' THEN VALOR_LIQ ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN TIPO = 'D' OR TIPO = 'C' THEN VALOR_LIQ ELSE 0 END), 0) -
        COALESCE(SUM(CASE WHEN TIPO = 'B' THEN VALOR_LIQ ELSE 0 END), 0)
    ) AS receita_liquida
FROM consulta_tela;
"""

# ---- Produção ----
SQL_PRODUCAO_SETOR = """
SELECT 
    COALESCE(fluxo.descricao, fc31.op) AS setor_desc,
    CASE WHEN fc31.CODCLI = '00001' THEN 'Produção Interna' ELSE 'Produção Externa' END AS tipo_producao,
    SUM(
        COALESCE(fc31.QUANT, 0) + 
        COALESCE(fc31.QUANT_2, 0) + 
        COALESCE(fc31.QUANT_I, 0) + 
        COALESCE(fc31.QUANT_F, 0)
    ) AS total_quant
FROM schema_origem.producao_terceirizada fc31 
LEFT JOIN schema_origem.fluxos_producao fluxo ON (fluxo.codigo = fc31.op)
WHERE fc31.dt_lan >= %s AND fc31.dt_lan <= %s
GROUP BY fc31.op, fluxo.descricao, tipo_producao
ORDER BY fc31.op, tipo_producao;
"""

SQL_ESTOQUE_ENTRADA = """
SELECT 
    COALESCE(SUM(COALESCE(fc31.QUANT, 0)), 0) AS q1,
    COALESCE(SUM(COALESCE(fc31.QUANT_2, 0)), 0) AS q2
FROM schema_origem.producao_terceirizada fc31
WHERE fc31.op = '90' 
  AND fc31.dt_lan >= %s AND fc31.dt_lan <= %s;
"""

SQL_PECAS_PERDIDAS = """
SELECT 
    COALESCE(SUM(COALESCE(fc31.QUANT_F, 0)), 0) AS total_perdidas
FROM schema_origem.producao_terceirizada fc31
WHERE fc31.dt_lan >= %s AND fc31.dt_lan <= %s;
"""
