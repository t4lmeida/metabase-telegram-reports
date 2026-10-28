import os
import re
import html
import shutil
import smtplib
import argparse
import tempfile
import unicodedata
import requests
from pathlib import Path
from datetime import date, datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.utils import formatdate

import img2pdf
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from playwright.sync_api import sync_playwright

# ==========================================
# ENVIO DE RELATÓRIOS DO METABASE POR E-MAIL (PDF + XLSX em anexo)
# ==========================================
# Dependências (no venv):  pip install openpyxl img2pdf
#
# - Abas do tipo "print"  -> viram páginas de UM PDF por painel (uma página por aba)
# - Abas do tipo "tabela" -> viram abas de UM XLSX por painel (todas as linhas)
#
# Credenciais: SOMENTE por variáveis de ambiente / .env (veja .env.example).

# ==========================================
# CONFIGURAÇÕES DE ACESSO (vêm do config.py / variáveis de ambiente)
# ==========================================
from config import (
    METABASE_URL,
    METABASE_USER as USUARIO,
    METABASE_PASSWORD as SENHA,
    TELEGRAM_BOT_TOKEN as TELEGRAM_TOKEN,
    TELEGRAM_CHAT_IDS as TELEGRAM_CHATS,
    SMTP_SERVER,
    SMTP_PORT,
    EMAIL_REMETENTE,
    SMTP_USER as USUARIO_SMTP,
    SMTP_PASSWORD as SENHA_EMAIL_REMETENTE,
    EMAILS_DESTINATARIOS,
    exigir,
)
from relatorios_config import (
    MANTER_ARQUIVOS_LOCAIS,
    LIMITE_LINHAS_API_METABASE,
    CONFIG_PADRAO,
    PAINEIS_E_ABAS,
    FERIADOS,
)

# ==========================================
# TELEGRAM
# ==========================================


def enviar_arquivo_telegram(caminho_arquivo, legenda="", chats=None):
    """Envia um documento (PDF ou XLSX) para os chats informados.

    Se `chats` for None, usa TELEGRAM_CHAT_IDS. Retorna quantos envios deram certo.
    """
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendDocument"
    destinos = TELEGRAM_CHATS if chats is None else chats
    sucessos = 0

    for chat_id in destinos:
        try:
            with open(caminho_arquivo, "rb") as arquivo:
                files = {"document": arquivo}
                data = {
                    "chat_id": chat_id,
                    "caption": legenda,
                    "parse_mode": "Markdown"
                }
                resp = requests.post(url, data=data, files=files, timeout=60)
                if not resp.ok:
                    print(f"    [Erro Telegram PDF] Falha ao enviar para {chat_id}: {resp.text}")
                else:
                    sucessos += 1
                    print(f"    [Telegram] Arquivo {Path(caminho_arquivo).name} enviado com sucesso!")
        except Exception as e:
            print(f"    [Erro Telegram PDF] {e}")
    return sucessos


# ==========================================
# DATA DE REFERÊNCIA
# ==========================================


def dia_util_anterior(hoje=None):
    """Último dia útil antes de hoje (pula sábado, domingo e feriados)."""
    d = (hoje or date.today()) - timedelta(days=1)
    while d.weekday() >= 5 or d.isoformat() in FERIADOS:
        d -= timedelta(days=1)
    return d


def resolver_data_referencia(modo):
    """modo: 'hoje', 'ontem' (último dia útil) ou uma data 'AAAA-MM-DD'."""
    if modo == "hoje":
        return date.today()
    if modo == "ontem":
        return dia_util_anterior()
    return datetime.strptime(modo, "%Y-%m-%d").date()


def aplicar_filtros_na_url(url, data_ref):
    return url.replace("{dia}", data_ref.isoformat()).replace("{mes}", data_ref.strftime("%Y-%m"))


# ------------------------------------------
# Esconde o aviso "filtros de aplicação automática" (sem clicar em Desativar)
# ------------------------------------------
TEXTO_AVISO_FILTROS = "filtros de aplicação automática"

JS_ESCONDER_AVISO = """
() => {
    if (!document.body) return;
    const TEXTO = %r;
    const todos = Array.from(document.querySelectorAll('body *'));
    const folhas = todos.filter(el =>
        (el.textContent || '').includes(TEXTO) &&
        !Array.from(el.children).some(c => (c.textContent || '').includes(TEXTO))
    );
    folhas.forEach(el => {
        let n = el;
        while (n && n !== document.body) {
            if (getComputedStyle(n).position === 'fixed') {
                n.style.setProperty('display', 'none', 'important');
                return;
            }
            n = n.parentElement;
        }
        if (el.parentElement && el.parentElement !== document.body) {
            el.parentElement.style.setProperty('display', 'none', 'important');
        }
    });
}
""" % TEXTO_AVISO_FILTROS


def esconder_aviso_filtros(page):
    try:
        page.evaluate(JS_ESCONDER_AVISO)
    except Exception:
        pass


def montar_config(*camadas):
    """Mescla CONFIG_PADRAO com sobrescritas (painel e aba). A última vence."""
    cfg = dict(CONFIG_PADRAO)
    for camada in camadas:
        if camada:
            cfg.update({k: v for k, v in camada.items() if k in CONFIG_PADRAO})
    return cfg


def slug(texto):
    """Nome seguro para arquivo: sem acentos nem caracteres especiais."""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_")
    return t or "relatorio"


# ------------------------------------------
# Print da página inteira
# ------------------------------------------
def capturar_pagina_inteira(page, caminho, cfg):
    """Rola o container interno (que é quem realmente rola no Metabase) para
    carregar todos os cartões, depois aumenta o viewport até a altura do
    conteúdo e tira o print."""
    altura = page.evaluate("""
        async ({passo, pausa, pausaFinal}) => {
            const sleep = ms => new Promise(r => setTimeout(r, ms));
            const candidatos = Array.from(document.querySelectorAll('*')).filter(el => {
                const s = getComputedStyle(el);
                return (s.overflowY === 'auto' || s.overflowY === 'scroll')
                    && el.scrollHeight > el.clientHeight + 20;
            });
            candidatos.sort((a, b) => b.scrollHeight - a.scrollHeight);
            const sc = candidatos[0] || document.scrollingElement;

            for (let y = 0; y < sc.scrollHeight; y += passo) {
                sc.scrollTo(0, y);
                await sleep(pausa);
            }
            await sleep(pausaFinal);
            sc.scrollTo(0, 0);
            return sc.scrollHeight;
        }
    """, {
        "passo": cfg["scroll_passo_px"],
        "pausa": cfg["scroll_pausa_ms"],
        "pausaFinal": cfg["scroll_pausa_final_ms"],
    })
    print(f"    Altura do conteúdo: {altura}px")
    nova_altura = min(int(altura) + cfg["margem_altura_print_px"], cfg["altura_maxima_print_px"])
    page.set_viewport_size({"width": cfg["viewport_largura"], "height": nova_altura})
    page.wait_for_timeout(cfg["espera_redesenho_ms"])
    esconder_aviso_filtros(page)
    page.wait_for_timeout(300)
    page.screenshot(path=str(caminho))
    page.set_viewport_size({"width": cfg["viewport_largura"], "height": cfg["viewport_altura"]})


# ------------------------------------------
# Geração de PDF (um PDF por painel, uma página por aba "print")
# ------------------------------------------
def gerar_pdf(caminhos_png, destino):
    with open(destino, "wb") as f:
        f.write(img2pdf.convert([str(c) for c in caminhos_png]))


# ------------------------------------------
# Geração de XLSX (um arquivo por painel, uma planilha por aba "tabela")
# ------------------------------------------
_RE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")


def _converter_valor(v):
    """Números já chegam como número da API. Datas em texto viram datas do Excel."""
    if v is None:
        return None, None
    if isinstance(v, str) and _RE_DATA.match(v):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=None)
            if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
                return dt.date(), "DD/MM/YYYY"
            return dt, "DD/MM/YYYY HH:MM"
        except ValueError:
            return v, None
    if isinstance(v, (dict, list)):
        return str(v), None
    return v, None


def _nome_planilha(nome, usados):
    base = re.sub(r"[\[\]\*\?\/\\:]", " ", nome).strip()[:31] or "Planilha"
    n, i = base, 2
    while n in usados:
        sufixo = f" ({i})"
        n = base[: 31 - len(sufixo)] + sufixo
        i += 1
    usados.add(n)
    return n


def gerar_xlsx(tabelas, destino):
    """tabelas: lista de (nome_aba, payload_da_api)."""
    wb = Workbook()
    wb.remove(wb.active)
    usados = set()
    cab_fonte = Font(bold=True, color="FFFFFF")
    cab_fundo = PatternFill("solid", fgColor="0056B3")

    for nome_aba, payload in tabelas:
        ws = wb.create_sheet(_nome_planilha(nome_aba, usados))
        cols = [c.get("display_name") or c.get("name") for c in payload["data"]["cols"]]
        ws.append([str(c) for c in cols])
        for celula in ws[1]:
            celula.font = cab_fonte
            celula.fill = cab_fundo
            celula.alignment = Alignment(vertical="center")

        larguras = [len(str(c)) for c in cols]
        for linha in payload["data"]["rows"]:
            ws.append([None] * len(cols))
            r = ws.max_row
            for j, v in enumerate(linha, start=1):
                valor, formato = _converter_valor(v)
                c = ws.cell(row=r, column=j, value=valor)
                if formato:
                    c.number_format = formato
                larguras[j - 1] = max(larguras[j - 1], len(str(valor)) if valor is not None else 0)

        for j, w in enumerate(larguras, start=1):
            ws.column_dimensions[get_column_letter(j)].width = min(max(w + 2, 8), 50)
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions

    wb.save(destino)


# ------------------------------------------
# Captura principal
# ------------------------------------------
def criar_pasta_saida(data_ref, nome_painel):
    if MANTER_ARQUIVOS_LOCAIS:
        pasta = Path(os.path.dirname(os.path.abspath(__file__))) / "saidas" / data_ref.isoformat() / slug(nome_painel)
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta
    return Path(tempfile.mkdtemp(prefix="metabase_"))


def varrer_e_capturar_paineis(data_ref, enviar_email=True, chats_telegram=None):
    """Captura os painéis. Retorna o nº de PDFs enviados ao Telegram.

    enviar_email: se False, não envia e-mail (usado pelo bot).
    chats_telegram: lista de chats de destino; None = TELEGRAM_CHAT_IDS.
    """
    obrigatorias = ["METABASE_USER", "METABASE_PASSWORD", "TELEGRAM_BOT_TOKEN"]
    if chats_telegram is None:
        obrigatorias.append("TELEGRAM_CHAT_IDS")
    if enviar_email:
        obrigatorias += ["SMTP_SERVER", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_REMETENTE", "EMAILS_DESTINATARIOS"]
    exigir(*obrigatorias)
    enviados = 0

    cfg_global = montar_config()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": cfg_global["viewport_largura"], "height": cfg_global["viewport_altura"]},
            device_scale_factor=cfg_global["escala_print"],
        )
        context.add_init_script("setInterval(" + JS_ESCONDER_AVISO + ", 500);")
        page = context.new_page()

        # Guarda as respostas JSON das queries dos cartões do dashboard
        respostas = []

        def ao_responder(resp):
            if "/dashcard/" in resp.url and "/query" in resp.url:
                try:
                    j = resp.json()
                    if isinstance(j, dict) and "data" in j and "rows" in j["data"]:
                        respostas.append(j)
                except Exception:
                    pass

        page.on("response", ao_responder)

        try:
            print("Realizando login no Metabase...")
            page.goto(f"{METABASE_URL}/auth/login")
            page.fill('input[name="username"]', USUARIO)
            page.fill('input[name="password"]', SENHA)
            page.click('button[type="submit"]')
            page.wait_for_url("**/", timeout=cfg_global["timeout_login_ms"])

            for painel in PAINEIS_E_ABAS:
                cfg_painel = montar_config(painel.get("config"))
                nome_painel = painel["nome_dashboard"]
                print(f"\nAcessando dashboard: {nome_painel} (data de referência: {data_ref:%d/%m/%Y})")
                page.set_viewport_size(
                    {"width": cfg_painel["viewport_largura"], "height": cfg_painel["viewport_altura"]}
                )
                page.goto(aplicar_filtros_na_url(painel["url"], data_ref), timeout=cfg_painel["timeout_goto_ms"])

                try:
                    page.wait_for_function(
                        "() => !document.title.includes('loaded')",
                        timeout=cfg_painel["timeout_titulo_inicial_ms"],
                    )
                except Exception:
                    pass
                page.wait_for_timeout(cfg_painel["espera_apos_carregar_ms"])

                # Limpeza visual
                page.evaluate("""
                    () => {
                        document.querySelectorAll('.DashboardHeader, header, nav')
                            .forEach(el => el.style.setProperty('display', 'none', 'important'));
                    }
                """)

                pasta = criar_pasta_saida(data_ref, nome_painel)
                pngs = []        # prints (viram o PDF)
                tabelas = []     # (aba, payload) (viram o XLSX)
                avisos = []

                try:
                    for item in painel["itens"]:
                        aba_nome = item["aba"]
                        tipo = item["tipo"]
                        cfg = montar_config(painel.get("config"), item)
                        print(f" -> Processando aba [{tipo.upper()}]: {aba_nome}")

                        try:
                            esconder_aviso_filtros(page)

                            respostas.clear()
                            clicou = page.evaluate("""
                                (nomeAba) => {
                                    const norm = s => (s || '').trim().toLowerCase();
                                    const elementos = Array.from(document.querySelectorAll('button, [role="tab"], .tab, a'));
                                    const aba = elementos.find(el => norm(el.innerText || el.textContent) === norm(nomeAba));
                                    if (aba) { aba.click(); return true; }
                                    return false;
                                }
                            """, aba_nome)
                            print(f"    Clique na aba: {'OK' if clicou else 'NÃO ENCONTRADA'}")

                            try:
                                page.wait_for_function(
                                    "() => !document.title.includes('loaded')",
                                    timeout=cfg["timeout_titulo_aba_ms"],
                                )
                            except Exception:
                                print("    [Aviso] Timeout no título atingido, prosseguindo...")

                            page.wait_for_timeout(cfg["espera_render_aba_ms"])

                            if tipo == "print":
                                png = pasta / f"{len(pngs) + 1:02d}_{slug(aba_nome)}.png"
                                capturar_pagina_inteira(page, png, cfg)
                                pngs.append(png)

                            elif tipo == "tabela":
                                if respostas:
                                    # se houver mais de um cartão, usa o que tem mais linhas
                                    melhor = max(respostas, key=lambda r: len(r["data"]["rows"]))
                                    tabelas.append((aba_nome, melhor))
                                    n = len(melhor["data"]["rows"])
                                    print(f"    {n} linhas capturadas")
                                    if n >= LIMITE_LINHAS_API_METABASE:
                                        avisos.append(
                                            f"A aba '{aba_nome}' atingiu o limite de {LIMITE_LINHAS_API_METABASE} "
                                            "linhas do Metabase; a planilha pode estar incompleta."
                                        )
                                else:
                                    print("    [Aviso] Nenhuma resposta de dados capturada")
                                    avisos.append(f"A tabela da aba '{aba_nome}' não foi localizada.")

                        except Exception as err_aba:
                            print(f"    [Erro] Falha ao processar a aba '{aba_nome}': {err_aba}")
                            avisos.append(f"Falha ao processar a aba '{aba_nome}'.")

                    # Monta os anexos
                    anexos = []
                    base = f"{slug(nome_painel)}_{data_ref:%Y-%m-%d}"
                    if pngs:
                        pdf = pasta / f"{base}.pdf"
                        gerar_pdf(pngs, pdf)
                        anexos.append(pdf)
                    if tabelas:
                        xlsx = pasta / f"{base}.xlsx"
                        gerar_xlsx(tabelas, xlsx)
                        anexos.append(xlsx)

                    if anexos:
                        if enviar_email:
                            enviar_email_com_anexos(nome_painel, anexos, avisos, cfg_painel, data_ref)
                        for anexo in anexos:
                            caminho_anexo = Path(anexo)
                            if caminho_anexo.suffix.lower() == ".pdf":
                                legenda = f"📊 *{nome_painel}*\nReferência: {data_ref:%d/%m/%Y}"
                                if enviar_arquivo_telegram(anexo, legenda, chats_telegram):
                                    enviados += 1

                    else:
                        print("    [Aviso] Nada para enviar neste painel.")
                finally:
                    if not MANTER_ARQUIVOS_LOCAIS:
                        shutil.rmtree(pasta, ignore_errors=True)

        except Exception as e:
            print(f"Erro geral no processo: {e}")
        finally:
            browser.close()

    return enviados


# ------------------------------------------
# E-mail
# ------------------------------------------
def montar_email(nome_painel, anexos, avisos, data_ref):
    msg = MIMEMultipart()
    msg["Subject"] = f"📊 {nome_painel} - {data_ref:%d/%m/%Y}"
    msg["From"] = EMAIL_REMETENTE
    msg["To"] = ", ".join(EMAILS_DESTINATARIOS)
    msg["Date"] = formatdate(localtime=True)

    lista = "".join(
        f"<li>{html.escape(Path(a).name)} ({Path(a).stat().st_size / 1024 / 1024:.1f} MB)</li>" for a in anexos
    )
    bloco_avisos = ""
    if avisos:
        bloco_avisos = (
            "<p style='color:#b00020;'><b>Atenção:</b></p><ul>"
            + "".join(f"<li>{html.escape(a)}</li>" for a in avisos)
            + "</ul>"
        )

    corpo = f"""
    <html><body style="font-family: Arial, sans-serif; color: #333;">
    <p>Olá, prezados(as),</p>
    <p>Segue em anexo o relatório do painel <b>{html.escape(nome_painel)}</b>,
    referente a <b>{data_ref:%d/%m/%Y}</b>.</p>
    <p>Arquivos anexados:</p>
    <ul>{lista}</ul>
    {bloco_avisos}
    <p><em>Relatório gerado automaticamente pelo sistema corporativo interno.</em></p>
    </body></html>
    """
    msg.attach(MIMEText(corpo, "html", "utf-8"))

    tipos = {".pdf": "pdf", ".xlsx": "vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    for caminho in anexos:
        caminho = Path(caminho)
        with open(caminho, "rb") as f:
            parte = MIMEApplication(f.read(), _subtype=tipos[caminho.suffix.lower()])
        parte.add_header("Content-Disposition", "attachment", filename=caminho.name)
        msg.attach(parte)
    return msg


def enviar_email_com_anexos(nome_painel, anexos, avisos, cfg, data_ref):
    print(f"Enviando e-mail para o painel: {nome_painel}")
    msg = montar_email(nome_painel, anexos, avisos, data_ref)
    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=cfg["timeout_smtp_s"]) as server:
            server.starttls()
            server.login(USUARIO_SMTP, SENHA_EMAIL_REMETENTE)
            server.sendmail(EMAIL_REMETENTE, EMAILS_DESTINATARIOS, msg.as_string())
        print("    [Sucesso] E-mail enviado com sucesso!")

    except Exception as e:
        print(f"    [Erro] Falha ao enviar e-mail: {e}")


def gerar_relatorio_completo(data_ref=None, chats=None):
    """Usado pelo bot: gera os PDFs de todos os painéis e envia só aos `chats`
    informados (sem e-mail). Retorna a quantidade de PDFs enviados."""
    return varrer_e_capturar_paineis(
        data_ref or date.today(), enviar_email=False, chats_telegram=chats
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Envia painéis do Metabase por e-mail (PDF + XLSX).")
    ap.add_argument(
        "--modo", default="hoje",
        help="hoje | ontem (último dia útil) | AAAA-MM-DD  (padrão: hoje)",
    )
    args = ap.parse_args()
    varrer_e_capturar_paineis(resolver_data_referencia(args.modo))
