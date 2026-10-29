"""Configuração central do projeto.

Todas as credenciais e dados sensíveis vêm de variáveis de ambiente
(ou de um arquivo .env, se o pacote python-dotenv estiver instalado).
Veja o arquivo .env.example para a lista completa.
"""
import json
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv é opcional
    pass


def _lista(nome):
    """Lê uma variável de ambiente separada por vírgulas e devolve uma lista."""
    return [item.strip() for item in os.getenv(nome, "").split(",") if item.strip()]


def exigir(*nomes):
    """Encerra o programa com uma mensagem clara se alguma variável faltar."""
    faltando = [n for n in nomes if not os.getenv(n)]
    if faltando:
        raise SystemExit(
            "Variáveis de ambiente obrigatórias ausentes: " + ", ".join(faltando)
            + "\nCopie .env.example para .env e preencha os valores."
        )


# --- Banco de dados (PostgreSQL) ---
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")

# --- Telegram ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
# IDs de chat que recebem os relatórios automáticos (separados por vírgula)
TELEGRAM_CHAT_IDS = _lista("TELEGRAM_CHAT_IDS")

# Whitelist do bot interativo, em JSON no .env:
#   BOT_PERMISSOES={"ID_DO_USUARIO": ["comercial", "producao"]}
# Só quem estiver aqui consegue usar o bot; cada usuário acessa apenas os módulos listados.
# (Quem consulta essa lista é o telegram_bot.py; os módulos de consulta não validam acesso.)
try:
    PERMISSOES_POR_USUARIO = json.loads(os.getenv("BOT_PERMISSOES", "{}"))
except json.JSONDecodeError as erro:
    raise SystemExit(f"BOT_PERMISSOES no .env não é um JSON válido: {erro}")
USUARIOS_AUTORIZADOS = list(PERMISSOES_POR_USUARIO.keys())

# Destinos do resumo diário, em JSON no .env: cada ID recebe só os resumos listados.
#   RESUMO_DIARIO_DESTINOS={"111111111": ["vendas", "faturamento", "producao"], "222222222": ["vendas"]}
try:
    RESUMO_DIARIO_DESTINOS = json.loads(os.getenv("RESUMO_DIARIO_DESTINOS", "{}"))
except json.JSONDecodeError as erro:
    raise SystemExit(f"RESUMO_DIARIO_DESTINOS no .env não é um JSON válido: {erro}")

# --- Metabase ---
METABASE_URL = os.getenv("METABASE_URL", "http://localhost:3000")
METABASE_USER = os.getenv("METABASE_USER")
METABASE_PASSWORD = os.getenv("METABASE_PASSWORD")

# --- E-mail (SMTP) ---
SMTP_SERVER = os.getenv("SMTP_SERVER")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
EMAIL_REMETENTE = os.getenv("EMAIL_REMETENTE")
EMAILS_DESTINATARIOS = _lista("EMAILS_DESTINATARIOS")
# Recebem um e-mail separado, apenas com o PDF dos painéis marcados com "para_restritos"
# em relatorios_config.py (ex.: só o dashboard GERAL). Opcional.
EMAILS_RESTRITOS = _lista("EMAILS_RESTRITOS")
