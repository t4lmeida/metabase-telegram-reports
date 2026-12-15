"""Envia resumos diários (vendas, faturamento, produção) para IDs específicos do Telegram.

Pensado para rodar agendado (cron). Cada ID recebe somente os resumos listados
em RESUMO_DIARIO_DESTINOS no .env, por exemplo:

    RESUMO_DIARIO_DESTINOS={"111111111": ["vendas", "faturamento", "producao"], "222222222": ["vendas"]}

Uso:
    python resumo_diario_telegram.py                     # resumo de ontem
    python resumo_diario_telegram.py --dia hoje          # hoje | ontem | AAAA-MM-DD
    python resumo_diario_telegram.py --relatorios vendas # limita aos resumos indicados
    python resumo_diario_telegram.py --dry-run           # mostra no terminal, não envia
"""
import argparse
import datetime
import sys

import requests

from config import TELEGRAM_BOT_TOKEN, RESUMO_DIARIO_DESTINOS, exigir
from resumo_faturamento_telegram import gerar_resumo_faturamento, formatar_mensagem as formatar_faturamento
from resumo_producao_telegram import executar_consultas_producao, formatar_mensagem_producao
from resumo_vendas_telegram import consultar_vendas, formatar_mensagem_vendas

# nome -> (título, função de consulta, função de formatação)
RELATORIOS = {
    "vendas": ("RESUMO DIÁRIO DE VENDAS", consultar_vendas, formatar_mensagem_vendas),
    "faturamento": ("RESUMO DIÁRIO DE FATURAMENTO", gerar_resumo_faturamento, formatar_faturamento),
    "producao": ("RESUMO DIÁRIO DE PRODUÇÃO", executar_consultas_producao, formatar_mensagem_producao),
}

LIMITE_TELEGRAM = 4000  # o Telegram aceita até 4096 caracteres por mensagem


def resolver_data(modo):
    """modo: 'hoje', 'ontem' ou 'AAAA-MM-DD'."""
    hoje = datetime.date.today()
    if modo == "hoje":
        return hoje
    if modo == "ontem":
        return hoje - datetime.timedelta(days=1)
    return datetime.datetime.strptime(modo, "%Y-%m-%d").date()


def validar_destinos(destinos):
    """Garante que o .env só cita resumos que existem."""
    for chat_id, nomes in destinos.items():
        invalidos = [n for n in nomes if n not in RELATORIOS]
        if invalidos:
            raise SystemExit(
                f"RESUMO_DIARIO_DESTINOS: resumo(s) inválido(s) para o ID {chat_id}: {', '.join(invalidos)}. "
                f"Opções: {', '.join(RELATORIOS)}."
            )


def gerar_textos(data, nomes):
    """Consulta o banco uma única vez por resumo e devolve {nome: texto}."""
    data_iso = data.isoformat()
    textos = {}
    for nome in nomes:
        titulo, consultar, formatar = RELATORIOS[nome]
        dados = consultar(data_iso, data_iso)
        textos[nome] = formatar(f"{titulo} ({data:%d/%m/%Y})", dados)
    return textos


def dividir_mensagem(texto):
    """Cada resumo vai em uma mensagem própria. Só divide (nas quebras de linha)
    se um único resumo passar do limite do Telegram."""
    if len(texto) <= LIMITE_TELEGRAM:
        return [texto]
    partes, atual = [], ""
    for linha in texto.split("\n"):
        if atual and len(atual) + len(linha) + 1 > LIMITE_TELEGRAM:
            partes.append(atual)
            atual = linha
        else:
            atual = f"{atual}\n{linha}" if atual else linha
    if atual:
        partes.append(atual)
    return partes


def enviar_mensagem(chat_id, texto):
    """Envia uma mensagem. Se o Markdown falhar, tenta de novo como texto simples."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for parse_mode in ("Markdown", None):
        payload = {"chat_id": chat_id, "text": texto}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        try:
            resp = requests.post(url, json=payload, timeout=30)
        except Exception as e:
            print(f"❌ Erro de conexão ao enviar para {chat_id}: {e}")
            return False
        if resp.status_code == 200:
            return True
        print(f"⚠️ Falha ao enviar para {chat_id} (parse_mode={parse_mode}): {resp.text}")
    return False


def main():
    ap = argparse.ArgumentParser(description="Envia resumos diários para IDs específicos do Telegram.")
    ap.add_argument("--dia", default="ontem", help="hoje | ontem | AAAA-MM-DD (padrão: ontem)")
    ap.add_argument("--relatorios", help="limita aos resumos indicados, separados por vírgula (ex.: vendas,producao)")
    ap.add_argument("--dry-run", action="store_true", help="mostra as mensagens no terminal sem enviar")
    args = ap.parse_args()

    exigir("RESUMO_DIARIO_DESTINOS", "DB_NAME", "DB_USER", "DB_PASS")
    if not args.dry_run:
        exigir("TELEGRAM_BOT_TOKEN")
    validar_destinos(RESUMO_DIARIO_DESTINOS)

    filtro = {n.strip() for n in args.relatorios.split(",")} if args.relatorios else None
    if filtro and not filtro <= set(RELATORIOS):
        raise SystemExit(f"--relatorios inválido. Opções: {', '.join(RELATORIOS)}.")

    data = resolver_data(args.dia)

    # Quem recebe o quê (já aplicando o filtro, se houver)
    plano = {}
    for chat_id, nomes in RESUMO_DIARIO_DESTINOS.items():
        escolhidos = [n for n in nomes if not filtro or n in filtro]
        if escolhidos:
            plano[chat_id] = escolhidos
    if not plano:
        raise SystemExit("Nenhum destino com resumos para enviar.")

    necessarios = [n for n in RELATORIOS if any(n in nomes for nomes in plano.values())]
    print(f"📅 Gerando resumos de {data:%d/%m/%Y}: {', '.join(necessarios)}")
    textos = gerar_textos(data, necessarios)

    falhas = 0
    for chat_id, nomes in plano.items():
        # Uma mensagem por resumo, na ordem definida no .env
        mensagens = [parte for n in nomes for parte in dividir_mensagem(textos[n])]
        for msg in mensagens:
            if args.dry_run:
                print(f"\n--- para {chat_id} ---\n{msg}")
            elif enviar_mensagem(chat_id, msg):
                print(f"✅ Enviado para {chat_id}")
            else:
                falhas += 1

    # Código de saída diferente de zero ajuda o cron/monitoramento a perceber falhas
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
