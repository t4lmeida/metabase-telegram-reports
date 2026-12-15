import os
import asyncio
import logging
import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# Importação dos scripts modulares auxiliares
from resumo_faturamento_telegram import gerar_resumo_faturamento, formatar_mensagem as formatar_faturamento
from resumo_vendas_telegram import consultar_vendas, formatar_mensagem_vendas
from resumo_producao_telegram import executar_consultas_producao, formatar_mensagem_producao
from periodos import PERIODOS, calcular_periodo, formatar_intervalo

# Configuração de Logs
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Token e permissões vêm do config.py (variáveis de ambiente)
from config import TELEGRAM_BOT_TOKEN, PERMISSOES_POR_USUARIO, USUARIOS_AUTORIZADOS, exigir

# ==========================================
# SEGURANÇA
# ==========================================
# Camada 1: só usuários listados em BOT_PERMISSOES podem falar com o bot.
# Camada 2: cada usuário acessa apenas os módulos listados para ele.
# Exemplo de BOT_PERMISSOES (JSON):
#   {"111111111": ["comercial", "producao"], "222222222": ["comercial"]}
# Evita rodar dois relatórios completos (pesados) ao mesmo tempo
_lock_relatorio_pdf = asyncio.Lock()

# Estados da Conversa
MENU_PRINCIPAL, MENU_COMERCIAL, MENU_PRODUCAO, SUBMENU_PERIODO = range(4)

# Relatórios disponíveis. Todos usam o mesmo menu de períodos.
RELATORIOS = {
    "faturamento": {
        "nome": "📊 Faturamento", "titulo": "FATURAMENTO", "modulo": "comercial",
        "consultar": gerar_resumo_faturamento, "formatar": formatar_faturamento,
    },
    "vendas": {
        "nome": "🛍️ Vendas", "titulo": "RELATÓRIO DE VENDAS", "modulo": "comercial",
        "consultar": consultar_vendas, "formatar": formatar_mensagem_vendas,
        "pdf": True,  # mostra também a opção de relatório completo em PDF
    },
    "producao": {
        "nome": "🏭 Resumo Geral da Produção", "titulo": "RESUMO DE PRODUÇÃO", "modulo": "producao",
        "consultar": executar_consultas_producao, "formatar": formatar_mensagem_producao,
    },
}


# ==========================================
# HANDLERS E FLUXO DO BOT
# ==========================================

async def entrada_mensagem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ponto de entrada do bot via /start, /menu ou texto livre."""
    user = update.effective_user
    user_id = str(user.id)
    user_name = user.full_name

    logger.info(f"⚠️ Acesso detectado | Nome: {user_name} | ID: {user_id}")

    # Camada 1: Valida se o usuário tem permissão básica para falar com o bot
    if user_id not in USUARIOS_AUTORIZADOS:
        if update.message:
            await update.message.reply_text("⛔ Acesso não autorizado. Contate o administrador.")
        return ConversationHandler.END

    teclado = [
        [InlineKeyboardButton("💼 Comercial", callback_data="menu_comercial")],
        [InlineKeyboardButton("🏭 Produção", callback_data="menu_producao")],
        [InlineKeyboardButton("❌ Sair / Cancelar", callback_data="acao_cancelar")]
    ]
    reply_markup = InlineKeyboardMarkup(teclado)
    texto_boas_vindas = f"👋 Olá, *{user_name}*!\n\nSelecione o departamento desejado abaixo:"

    if update.message:
        await update.message.reply_text(texto_boas_vindas, reply_markup=reply_markup, parse_mode="Markdown")
    elif update.callback_query:
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(text=texto_boas_vindas, reply_markup=reply_markup, parse_mode="Markdown")

    return MENU_PRINCIPAL


async def _mostrar_menu_comercial(query):
    teclado = [
        [InlineKeyboardButton("📊 Faturamento", callback_data="com_faturamento")],
        [InlineKeyboardButton("🛍️ Vendas", callback_data="com_vendas")],
        [InlineKeyboardButton("⬅️ Voltar ao Início", callback_data="voltar_inicio")]
    ]
    await query.edit_message_text(
        text="💼 *Módulo Comercial*\n\nEscolha a opção desejada:",
        reply_markup=InlineKeyboardMarkup(teclado),
        parse_mode="Markdown"
    )
    return MENU_COMERCIAL


async def _mostrar_menu_producao(query):
    teclado = [
        [InlineKeyboardButton("📋 Resumo Geral da Produção", callback_data="prod_geral")],
        [InlineKeyboardButton("⬅️ Voltar ao Início", callback_data="voltar_inicio")]
    ]
    await query.edit_message_text(
        text="🏭 *Módulo de Produção*\n\nSelecione a opção desejada:",
        reply_markup=InlineKeyboardMarkup(teclado),
        parse_mode="Markdown"
    )
    return MENU_PRODUCAO


async def _mostrar_menu_periodo(query, context, relatorio):
    """Menu de períodos, igual para Faturamento, Vendas e Produção."""
    cfg = RELATORIOS[relatorio]
    context.user_data["relatorio"] = relatorio

    def botao(codigo):
        emoji, rotulo = PERIODOS[codigo]
        return InlineKeyboardButton(f"{emoji} {rotulo}", callback_data=f"per_{codigo}")

    teclado = [
        [botao("hoje"), botao("ontem")],
        [botao("semana_atual"), botao("semana_passada")],
        [botao("mes_atual"), botao("mes_passado")],
    ]
    if cfg.get("pdf"):
        teclado.append([InlineKeyboardButton("🌐 Todos (Relatório Completo em PDF)", callback_data="vendas_todos")])
    teclado.append([InlineKeyboardButton("⬅️ Voltar", callback_data="voltar_modulo")])

    await query.edit_message_text(
        text=f"{cfg['nome']}\n\nEscolha o período:",
        reply_markup=InlineKeyboardMarkup(teclado),
        parse_mode="Markdown"
    )
    return SUBMENU_PERIODO


async def tratar_menu_principal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Navegação no Menu Principal com validação dinâmica da Camada 2."""
    query = update.callback_query
    await query.answer()
    dados = query.data
    user_id = str(query.from_user.id)

    if dados == "acao_cancelar":
        await query.edit_message_text(text="❌ Sessão encerrada. Envie /start ou /menu para reiniciar.")
        return ConversationHandler.END

    # Validação Genérica e Dinâmica da Camada 2 (Ex: 'menu_comercial' -> verifica 'comercial')
    if dados.startswith("menu_"):
        modulo_solicitado = dados.replace("menu_", "")
        modulos_permitidos = PERMISSOES_POR_USUARIO.get(user_id, [])

        if modulo_solicitado not in modulos_permitidos:
            await query.answer("⛔ Você não possui acesso a este módulo específico.", show_alert=True)
            return MENU_PRINCIPAL

    if dados == "menu_comercial":
        return await _mostrar_menu_comercial(query)

    elif dados == "menu_producao":
        return await _mostrar_menu_producao(query)


async def tratar_menu_comercial(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Trata Faturamento vs Vendas."""
    query = update.callback_query
    await query.answer()
    dados = query.data

    if dados == "voltar_inicio":
        return await entrada_mensagem(update, context)
    elif dados == "com_faturamento":
        return await _mostrar_menu_periodo(query, context, "faturamento")
    elif dados == "com_vendas":
        return await _mostrar_menu_periodo(query, context, "vendas")


async def tratar_submenu_periodo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Trata a escolha do período (e o PDF completo, nas Vendas)."""
    query = update.callback_query
    await query.answer()
    dados = query.data
    user_id = str(query.from_user.id)

    relatorio = context.user_data.get("relatorio")
    if relatorio not in RELATORIOS:
        await query.edit_message_text(text="⌛ Sessão expirada. Envie /menu para reiniciar.")
        return ConversationHandler.END
    cfg = RELATORIOS[relatorio]

    # Camada 2: reconfere o módulo a cada ação (botões antigos continuam clicáveis)
    if cfg["modulo"] not in PERMISSOES_POR_USUARIO.get(user_id, []):
        await query.answer("⛔ Você não possui acesso a este módulo específico.", show_alert=True)
        return SUBMENU_PERIODO

    if dados == "voltar_modulo":
        if cfg["modulo"] == "comercial":
            return await _mostrar_menu_comercial(query)
        return await _mostrar_menu_producao(query)

    # PDF completo: primeiro pergunta se é de hoje ou de ontem
    if dados == "vendas_todos" and cfg.get("pdf"):
        teclado = [
            [
                InlineKeyboardButton("📅 Hoje", callback_data="pdf_hoje"),
                InlineKeyboardButton("⏪ Ontem", callback_data="pdf_ontem"),
            ],
            [InlineKeyboardButton("⬅️ Voltar", callback_data="pdf_voltar")],
        ]
        await query.edit_message_text(
            text="🌐 *Relatório Completo em PDF*\n\nDe qual dia deseja o relatório?",
            reply_markup=InlineKeyboardMarkup(teclado),
            parse_mode="Markdown"
        )
        return SUBMENU_PERIODO

    if dados == "pdf_voltar":
        return await _mostrar_menu_periodo(query, context, relatorio)

    if dados in ("pdf_hoje", "pdf_ontem") and cfg.get("pdf"):
        if _lock_relatorio_pdf.locked():
            await query.answer("⏳ Já há um relatório em geração. Aguarde terminar.", show_alert=True)
            return SUBMENU_PERIODO

        data_ref, _ = calcular_periodo(dados[4:])
        chat_id = query.message.chat_id
        message_id = query.message.message_id
        await query.edit_message_text(
            text=f"🌐 *Gerando relatório completo de vendas em PDF ({data_ref:%d/%m/%Y})...*\n"
                 "⏳ Isso pode levar alguns minutos. Os arquivos chegarão neste chat.",
            parse_mode="Markdown"
        )
        # Roda em segundo plano para não travar o bot enquanto o relatório é gerado
        context.application.create_task(
            _gerar_e_enviar_pdf(context.bot, chat_id, message_id, data_ref)
        )
        return ConversationHandler.END

    if dados.startswith("per_") and dados[4:] in PERIODOS:
        codigo = dados[4:]
        inicio, fim = calcular_periodo(codigo)
        await query.edit_message_text(text="⏳ Consultando...")

        # A consulta ao banco é bloqueante: roda em thread para não travar o bot
        resultado = await asyncio.to_thread(cfg["consultar"], inicio.isoformat(), fim.isoformat())
        titulo = f"{cfg['titulo']} - {PERIODOS[codigo][1].upper()} ({formatar_intervalo(inicio, fim)})"
        await query.edit_message_text(text=cfg["formatar"](titulo, resultado), parse_mode="Markdown")
        return ConversationHandler.END

    return SUBMENU_PERIODO


async def _gerar_e_enviar_pdf(bot, chat_id, message_id, data_ref):
    """Gera os PDFs dos painéis do Metabase e envia somente ao solicitante."""
    async with _lock_relatorio_pdf:
        try:
            # Importa aqui para que playwright/img2pdf só sejam exigidos nesta opção
            from vendas_diretoria import gerar_relatorio_completo
            enviados = await asyncio.to_thread(gerar_relatorio_completo, data_ref, [chat_id])
            if enviados:
                texto = f"✅ Relatório completo gerado: {enviados} PDF(s) enviado(s)."
            else:
                texto = "⚠️ Não foi possível gerar o relatório. Verifique os logs do servidor."
        except SystemExit as e:  # variáveis de ambiente ausentes
            logger.error(f"Configuração incompleta para o relatório PDF: {e}")
            texto = "⚠️ Configuração do relatório incompleta. Contate o administrador."
        except Exception:
            logger.exception("Erro ao gerar relatório completo em PDF")
            texto = "⚠️ Erro ao gerar o relatório. Contate o administrador."
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=texto)


async def tratar_menu_producao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Trata as rotas do Módulo de Produção."""
    query = update.callback_query
    await query.answer()
    dados = query.data

    if dados == "voltar_inicio":
        return await entrada_mensagem(update, context)
    elif dados == "prod_geral":
        return await _mostrar_menu_periodo(query, context, "producao")


async def cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Cancela e reseta o bot."""
    if update.message:
        await update.message.reply_text("❌ Operação cancelada. Envie /start ou /menu para reiniciar.")
    elif update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(text="❌ Operação cancelada. Envie /start ou /menu para reiniciar.")
    return ConversationHandler.END


async def post_init(application):
    """Configura o botão Menu azul no Telegram."""
    comandos = [
        BotCommand("start", "Iniciar assistente corporativo"),
        BotCommand("menu", "Abrir menu principal"),
        BotCommand("cancelar", "Cancelar operação atual")
    ]
    await application.bot.set_my_commands(comandos)


def main():
    exigir("TELEGRAM_BOT_TOKEN", "BOT_PERMISSOES")
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()

    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler(["start", "menu"], entrada_mensagem),
            MessageHandler(filters.TEXT & ~filters.COMMAND, entrada_mensagem)
        ],
        states={
            MENU_PRINCIPAL: [CallbackQueryHandler(tratar_menu_principal)],
            MENU_COMERCIAL: [CallbackQueryHandler(tratar_menu_comercial)],
            SUBMENU_PERIODO: [CallbackQueryHandler(tratar_submenu_periodo)],
            MENU_PRODUCAO: [CallbackQueryHandler(tratar_menu_producao)],
        },
        fallbacks=[
            CommandHandler("cancelar", cancelar),
            CommandHandler("start", entrada_mensagem)
        ],
    )

    app.add_handler(conv_handler)
    logger.info("🤖 Bot corporativo rodando com sucesso...")
    app.run_polling()


if __name__ == "__main__":
    main()
