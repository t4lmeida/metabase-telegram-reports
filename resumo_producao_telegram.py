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

def _fmt_qtd(valor):
    """1234 -> '1.234' (padrão brasileiro)."""
    return f"{int(valor or 0):,}".replace(",", ".")


def _pcs(valor):
    """Quantidade com a unidade no singular/plural: '1 pç', '2.385 pçs'."""
    return f"{_fmt_qtd(valor)} {'pç' if int(valor or 0) == 1 else 'pçs'}"


def _md(texto):
    """Escapa caracteres que quebram o Markdown do Telegram."""
    for ch in ("_", "*", "`", "["):
        texto = texto.replace(ch, "\\" + ch)
    return texto


def _agrupar_por_setor(linhas):
    """[(setor, tipo, qtd), ...] -> {setor: {'Interna': qtd, 'Externa': qtd}} (mantém a ordem)."""
    setores = {}
    for setor, tipo, qtd in linhas:
        nome = setor if setor else "Setor s/ Descrição"
        chave = "Interna" if str(tipo).endswith("Interna") else "Externa"
        por_tipo = setores.setdefault(nome, {})
        por_tipo[chave] = por_tipo.get(chave, 0) + int(qtd or 0)
    return setores


def formatar_mensagem_producao(titulo, dados):
    """Formata os dados de produção para o Telegram."""
    if not dados:
        return f"🏭 *{titulo}*\n⚠️ Erro ao buscar dados ou período sem registros.\n"

    linha = "━━━━━━━━━━━━━━━━━━"
    msg = f"🏭 *{titulo}*\n{linha}\n\n"

    msg += "📋 *PRODUÇÃO POR SETOR*\n"
    setores = _agrupar_por_setor(dados["setores"])
    if setores:
        msg += "🔹 Interna   🔸 Externa\n\n"
        for nome, tipos in setores.items():
            if len(tipos) == 1:
                # Setor com um único tipo de produção: uma linha só
                icone = "🔹" if "Interna" in tipos else "🔸"
                msg += f"{icone} *{_md(nome)}*: {_pcs(sum(tipos.values()))}\n"
            else:
                # Setor com produção interna e externa: total + detalhamento
                msg += f"🔀 *{_md(nome)}*: {_pcs(sum(tipos.values()))}\n"
                msg += f"      🔹 Interna: {_pcs(tipos.get('Interna', 0))}\n"
                msg += f"      🔸 Externa: {_pcs(tipos.get('Externa', 0))}\n"
    else:
        msg += "Nenhum registro no período.\n"

    msg += f"\n{linha}\n"
    msg += "📥 *ENTRADA NO ESTOQUE (OP 90)*\n"
    msg += f"   ✅ 1ª Qualidade: *{_pcs(dados['estoque_q1'])}*\n"
    msg += f"   ⚠️ 2ª Qualidade / LD: *{_pcs(dados['estoque_q2'])}*\n"

    msg += f"\n{linha}\n"
    msg += f"🗑️ *PEÇAS PERDIDAS (GERAL):* {_pcs(dados['total_perdidas'])}\n"

    return msg
