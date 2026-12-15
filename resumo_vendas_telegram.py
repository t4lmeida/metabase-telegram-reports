import os
import psycopg2

from config import DB_HOST, DB_NAME, DB_USER, DB_PASS, DB_PORT
from queries import SQL_VENDAS

def consultar_vendas(data_inicio, data_fim):
    """Executa a consulta SQL de Vendas para o período."""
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
        query = SQL_VENDAS
        with conexao.cursor() as cursor:
            cursor.execute(query, (data_inicio, data_fim))
            resultado = cursor.fetchone()

        if not resultado:
            return None

        return {
            "total_pedidos": resultado[0] or 0,
            "qtd_total_vendida": resultado[1] or 0,
            "qtd_pendente": resultado[2] or 0,
            "qtd_faturada": resultado[3] or 0,
            "qtd_cancelada": resultado[4] or 0,
            "valor_liq_total": resultado[5] or 0.0,
        }
    except Exception as e:
        print(f"Erro ao consultar vendas no banco de dados: {e}")
        return None
    finally:
        if conexao:
            conexao.close()


def formatar_mensagem_vendas(titulo, dados):
    """Formata os dados de vendas para o Telegram."""
    if not dados:
        return f"🛍️ *{titulo}*\n⚠️ Erro ao buscar dados ou período sem registros.\n"

    return (
        f"🛍️ *{titulo}*\n\n"
        f"📦 Total de Pedidos: *{dados['total_pedidos']}*\n"
        f"🛒 Qtd Total Vendida: *{int(dados['qtd_total_vendida'])} pçs*\n"
        f"   • Pendentes: {int(dados['qtd_pendente'])} pçs\n"
        f"   • Faturadas: {int(dados['qtd_faturada'])} pçs\n"
        f"   • Canceladas: {int(dados['qtd_cancelada'])} pçs\n"
        f"----------------------------------\n"
        f"💰 *Valor Líquido Total:* *R$ {dados['valor_liq_total']:,.2f}*"
    )
