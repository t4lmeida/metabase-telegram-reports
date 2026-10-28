import datetime
import os
import psycopg2

from config import DB_HOST, DB_NAME, DB_USER, DB_PASS, DB_PORT
from queries import SQL_FATURAMENTO


def gerar_resumo_faturamento(data_inicio, data_fim):
    """Executa a conexão com o PostgreSQL e roda a consulta de faturamento."""
    conexao = None
    try:
        conexao = psycopg2.connect(
            host=DB_HOST,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASS,
            port=DB_PORT,
            options="-c search_path=schema_origem,public"
        )
        with conexao.cursor() as cursor:
            cursor.execute(SQL_FATURAMENTO, (
                data_inicio, data_fim,
                data_inicio, data_fim,
                data_inicio, data_fim
            ))
            resultado = cursor.fetchone()

        if not resultado:
            return None

        return {
            "qtd_vendas": resultado[0],
            "qtd_devolucoes": resultado[1],
            "qtd_bonificacoes": resultado[2],
            "qtd_liquida": resultado[3],
            "valor_vendas": resultado[4],
            "valor_devolucoes": resultado[5],
            "valor_bonificacoes": resultado[6],
            "receita_liquida": resultado[7]
        }
    except Exception as e:
        print(f"Erro ao consultar faturamento no banco de dados: {e}")
        return None
    finally:
        if conexao:
            conexao.close()

def formatar_mensagem(titulo, dados):
    """Formata os dados calculados para o Telegram."""
    if not dados:
        return f"📊 *{titulo}*\n⚠️ Erro ao buscar dados ou período sem registros.\n"

    return (
        f"📊 *{titulo}*\n\n"
        f"🛍️ *Faturamento Bruto* R$ {dados['valor_vendas']:,.2f} ({int(dados['qtd_vendas'])} pçs) \n"
        f"↩️ *Devoluções:* R$ {dados['valor_devolucoes']:,.2f} ({int(dados['qtd_devolucoes'])} pçs)\n"
        f"🎁 *Bonificações:* R$ {dados['valor_bonificacoes']:,.2f} ({int(dados['qtd_bonificacoes'])} pçs)\n"
        f"----------------------------------\n"
        f"💰 *Receita Líquida:* *R$ {dados['receita_liquida']:,.2f}* *({int(dados['qtd_liquida'])} pçs)*\n"
    )
