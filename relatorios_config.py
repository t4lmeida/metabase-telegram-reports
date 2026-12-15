"""Configurações dos relatórios do Metabase (tempos, limites, painéis, feriados).

Edite aqui para ajustar o vendas_diretoria.py sem mexer na lógica."""
from config import METABASE_URL

# E-mail: todos os painéis vão em UM e-mail só (PDFs de cada dashboard).
# True  = anexa também as planilhas XLSX (aba "tabela") ao e-mail completo
# False = só os PDFs
ANEXAR_XLSX_NO_EMAIL = True
# Se o total de anexos passar disso, o e-mail é dividido em partes (por painel)
LIMITE_EMAIL_MB = 20

# True  = guarda PDF/XLSX/PNG em ./saidas/AAAA-MM-DD/ (útil para conferir)
# False = usa pasta temporária e apaga tudo depois do envio
MANTER_ARQUIVOS_LOCAIS = False

# O Metabase devolve no máximo 2000 linhas por cartão de dashboard
LIMITE_LINHAS_API_METABASE = 2000

# ==========================================
# TEMPOS E LIMITES (milissegundos, exceto os de SMTP em segundos)
# ==========================================
# Podem ser sobrescritos por painel ("config": {...}) ou por aba (chaves direto no item).
CONFIG_PADRAO = {
    # --- Login ---
    "timeout_login_ms": 30000,
    # --- Carregamento do dashboard ---
    "timeout_goto_ms": 60000,
    "timeout_titulo_inicial_ms": 75000,
    "espera_apos_carregar_ms": 5000,
    # --- Troca de aba ---
    "timeout_titulo_aba_ms": 90000,
    "espera_render_aba_ms": 20000,
    # --- Print da página inteira ---
    "scroll_passo_px": 400,
    "scroll_pausa_ms": 400,
    "scroll_pausa_final_ms": 1500,
    "espera_redesenho_ms": 5000,
    "viewport_largura": 1440,
    "viewport_altura": 900,
    "escala_print": 1.5,                  # nitidez do print (1 = normal, 2 = bem nítido e mais pesado)
    "altura_maxima_print_px": 10000,      # em px CSS; (altura x escala) não deve passar de ~16000
    "margem_altura_print_px": 100,
    # --- SMTP (segundos) ---
    "timeout_smtp_s": 120,
}

# Cada painel/aba pode ter chaves extras para sobrescrever o padrão, ex.:
#   {"aba": "Analítico", "tipo": "tabela", "espera_render_aba_ms": 40000}
#   {"nome_dashboard": "...", "url": "...", "config": {"timeout_goto_ms": 120000}, "itens": [...]}
#
# Use {dia} e {mes} nas URLs: são trocados pela data de referência (--modo).
PAINEIS_E_ABAS = [
    {
        "nome_dashboard": "GERAL - Acompanhamento Mensal de Vendas",
        "para_restritos": True,   # o PDF deste painel também vai para EMAILS_RESTRITOS
        "url": f"{METABASE_URL}/dashboard/16-acompanhamento-mensal-de-vendas-geral?data={{mes}}&dia={{dia}}&representante=&tab=50-meta-por-qtde&tipo_rep=00&tipo_rep=01",
        "itens": [
            {"aba": "Meta Por Qtde", "tipo": "print"},
            {"aba": "Vendas Por RC", "tipo": "print"},
            {"aba": "Vendas Diárias", "tipo": "print"},
            {"aba": "Analítico", "tipo": "tabela"},
        ],
    },
    {
        "nome_dashboard": "INTERNAS - Acompanhamento Mensal de Vendas",
        "url": f"{METABASE_URL}/dashboard/18?data={{mes}}&data_1={{dia}}&dia={{dia}}&representante=&tab=54-meta-por-qtde&vendas_internas=01",
        "itens": [
            {"aba": "Meta Por Qtde", "tipo": "print"},
            {"aba": "Vendas Por RC", "tipo": "print"},
            {"aba": "Vendas Diárias", "tipo": "print"},
            {"aba": "Analítico", "tipo": "tabela"},
        ],
    },
    {
        "nome_dashboard": "REPRESENTANTES - Acompanhamento Mensal de Vendas",
        "url": f"{METABASE_URL}/dashboard/19?data={{mes}}&data_1={{dia}}&dia={{dia}}&representante=&tab=54-meta-por-qtde&vendas_internas=01",

        "itens": [
            {"aba": "Meta Por Qtde", "tipo": "print"},
            {"aba": "Vendas Por RC", "tipo": "print"},
            {"aba": "Vendas Diárias", "tipo": "print"},
            {"aba": "Analítico", "tipo": "tabela"},
        ],
    },
]


# Feriados (AAAA-MM-DD) ignorados ao calcular o "último dia útil"
FERIADOS = {
    # "2026-11-02",
    # "2026-11-15",
}
