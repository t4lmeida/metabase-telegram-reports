import datetime
import os
import psycopg2

from config import DB_HOST, DB_NAME, DB_USER, DB_PASS, DB_PORT
from queries import SQL_PRODUCAO_SETOR, SQL_ESTOQUE_ENTRADA, SQL_PECAS_PERDIDAS




def executar_consultas_producao(data_inicio, data_fim):
    """Executa as consultas no PostgreSQL para a Produção."""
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
            cursor.execute(SQL_PRODUCAO_SETOR, (data_inicio, data_fim))
            setores = cursor.fetchall()

            cursor.execute(SQL_ESTOQUE_ENTRADA, (data_inicio, data_fim))
            estoque = cursor.fetchone()

            cursor.execute(SQL_PECAS_PERDIDAS, (data_inicio, data_fim))
            perdas = cursor.fetchone()

        return {
            "setores": setores,
            "estoque_q1": estoque[0] if estoque else 0,
            "estoque_q2": estoque[1] if estoque else 0,
            "total_perdidas": perdas[0] if perdas else 0
        }
    except Exception as e:
        print(f"Erro ao consultar produção: {e}")
        return None
    finally:
        if conexao:
            conexao.close()

def formatar_mensagem_producao(titulo, dados):
    """Formata os dados de produção para o Telegram."""
    if not dados:
        return f"🏭 *{titulo}*\n⚠️ Erro ao buscar dados ou período sem registros.\n"

    msg = f"🏭 *{titulo}*\n\n"
    msg += "📋 *Produção por Setor:*\n"
    if dados["setores"]:
        for setor, tipo, qtd in dados["setores"]:
            setor_nome = setor if setor else "Setor s/ Descrição"
            msg += f"• {setor_nome} ({tipo}): *{int(qtd):,} pçs*\n".replace(",", ".")
    else:
        msg += "• Nenhum registro no período.\n"

    msg += "\n"
    msg += f"📥 *Entrada no Estoque (OP 90):*\n"
    msg += f"   - 1ª Qualidade: *{int(dados['estoque_q1']):,} pçs*\n".replace(",", ".")
    msg += f"   - 2ª Qualidade / LD: *{int(dados['estoque_q2']):,} pçs*\n".replace(",", ".")
    
    msg += "\n"
    msg += f"🗑️ *Peças Perdidas (Geral):* *{int(dados['total_perdidas']):,} pçs*\n".replace(",", ".")
    msg += "----------------------------------"
    
    return msg
