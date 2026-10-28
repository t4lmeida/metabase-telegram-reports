"""Envia, via Telegram, o resumo de produção do dia anterior (D-1).

Pensado para rodar agendado (cron). Reaproveita as consultas e a
formatação de resumo_producao_telegram.py.
"""
import datetime

import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_IDS, exigir
from resumo_producao_telegram import executar_consultas_producao, formatar_mensagem_producao


def enviar_telegram(mensagem):
    """Envia a mensagem formatada para todos os chats configurados."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for chat_id in TELEGRAM_CHAT_IDS:
        payload = {"chat_id": chat_id, "text": mensagem, "parse_mode": "Markdown"}
        try:
            resposta = requests.post(url, json=payload, timeout=30)
            if resposta.status_code == 200:
                print(f"✅ Relatório enviado com sucesso para o chat {chat_id}!")
            else:
                print(f"⚠️ Erro ao enviar para o chat {chat_id}: {resposta.text}")
        except Exception as e:
            print(f"❌ Erro de conexão ao enviar para {chat_id}: {e}")


if __name__ == "__main__":
    exigir("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_IDS", "DB_NAME", "DB_USER", "DB_PASS")

    dia_anterior = datetime.date.today() - datetime.timedelta(days=1)
    data = dia_anterior.strftime("%Y-%m-%d")

    dados_dia = executar_consultas_producao(data, data)
    msg_dia = formatar_mensagem_producao(
        f"RESUMO DIÁRIO DE PRODUÇÃO ({dia_anterior.strftime('%d/%m/%Y')})", dados_dia
    )

    cabecalho = (
        "🚨 *RELATÓRIO DIÁRIO DE PRODUÇÃO E ESTOQUE* 🚨\n"
        "----------------------------------\n"
    )
    mensagem = f"{cabecalho}\n{msg_dia}\n\n"

    print("\n" + mensagem)
    enviar_telegram(mensagem)
