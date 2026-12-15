# Telegram Reporting Bot

🇧🇷 [Versão em português](README.pt-BR.md)

A set of Python scripts that queries a PostgreSQL database (ERP) and a Metabase
dashboard and delivers **sales**, **billing** and **production** reports through
Telegram and e-mail.

## Components

| File | Purpose |
|---|---|
| `telegram_bot.py` | Interactive bot with menus (Commercial / Production), period selection and per-user access control |
| `resumo_vendas_telegram.py` | Sales summary query and formatting |
| `resumo_faturamento_telegram.py` | Billing summary (sales, returns, bonuses) query and formatting |
| `resumo_producao_telegram.py` | Production by sector, stock entry and lost pieces: query and formatting |
| `resumo_diario_producao_telegram.py` | Sends the previous day's production summary (for cron) |
| `resumo_diario_telegram.py` | Daily summary (sales, billing, production) sent to specific Telegram IDs; for cron |
| `vendas_diretoria.py` | Captures Metabase dashboards (PDF + XLSX) and sends them by e-mail and Telegram |
| `config.py` | Central reading of environment variables (`.env`) |
| `periodos.py` | Period calculation for the bot (today, yesterday, current/last week from Sunday to Saturday, current/last month) |
| `queries.py` | All SQL queries (no access rules in here) |
| `relatorios_config.py` | Timeouts, limits, Metabase dashboards and holidays used by `vendas_diretoria.py` |

## Installation

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
playwright install chromium      # only needed for vendas_diretoria.py
cp .env.example .env             # then fill in the values
```

## Usage

```bash
python telegram_bot.py                                  # interactive bot
python resumo_diario_producao_telegram.py               # previous-day production summary (schedule with cron)
python resumo_diario_telegram.py                        # yesterday's summaries for the IDs in .env
python resumo_diario_telegram.py --dia hoje --dry-run   # print only, do not send
python vendas_diretoria.py --modo ontem                 # hoje | ontem | YYYY-MM-DD
```

## Configuration

All credentials live in environment variables (or in a `.env` file). See
`.env.example`. **Each variable must fit on a single line**; lists are
comma-separated, without quotes (e.g. `TELEGRAM_CHAT_IDS=111111111,222222222`).

The user whitelist is defined in `BOT_PERMISSOES` (`.env`, read by `config.py`) and is
enforced by `telegram_bot.py`. The query modules do not validate users.

Example:

```
BOT_PERMISSOES={"111111111": ["comercial", "producao"], "222222222": ["comercial"]}
```

## Scheduling (cron)

Daily summary at 07:00, Tuesday to Saturday (covers Monday to Friday activity):

```cron
0 7 * * 2-6  cd /path/to/project && venv/bin/python resumo_diario_telegram.py
```

Who receives each summary is set in `RESUMO_DIARIO_DESTINOS` (`.env`):

```
RESUMO_DIARIO_DESTINOS={"111111111": ["vendas", "faturamento", "producao"], "222222222": ["vendas"]}
```

Each summary is sent as its own Telegram message.

## Metabase e-mails (`vendas_diretoria.py`)

- All dashboards go out in **a single e-mail** to `EMAILS_DESTINATARIOS`, with the PDF of each
  dashboard (plus the XLSX spreadsheets if `ANEXAR_XLSX_NO_EMAIL = True` in `relatorios_config.py`).
- `EMAILS_RESTRITOS` (optional) receives a separate e-mail with **only the PDF** of the dashboards
  flagged with `"para_restritos": True` in `relatorios_config.py` (by default, the GERAL dashboard).
  Anyone listed in both lists only receives the full e-mail.
- If the attachments exceed `LIMITE_EMAIL_MB`, the e-mail is split into parts (a dashboard is never cut in half).

## Adding a new summary

The daily summary script (`resumo_diario_telegram.py`) and the bot both use a `RELATORIOS`
dictionary, so a new summary takes four steps:

1. **SQL query** in `queries.py`, using `%s` for the start and end dates.
2. **Two functions** in a new file (use `resumo_vendas_telegram.py` as a template):
   - `consultar_xxx(data_inicio, data_fim)`: receives `YYYY-MM-DD` dates and returns a dictionary (or `None` on error);
   - `formatar_mensagem_xxx(titulo, dados)`: returns the text in Telegram Markdown.
3. **Registration** in `resumo_diario_telegram.py`, in the `RELATORIOS` dictionary:
   ```python
   "estoque": ("RESUMO DIÁRIO DE ESTOQUE", consultar_estoque, formatar_mensagem_estoque),
   ```
4. **Recipients** in `.env`:
   ```
   RESUMO_DIARIO_DESTINOS={"111111111": ["vendas", "estoque"]}
   ```

Test it with `python resumo_diario_telegram.py --relatorios estoque --dry-run`.

To also show it in the interactive bot, add an entry to `RELATORIOS` in `telegram_bot.py`, a button in
the module menu and the click handling. The period menu works automatically for the new report.

## Notes

- The SQL queries target a specific ERP schema (`schema_origem`, `pedidos`,
  `notas_fiscais`, `producao_terceirizada`...). Adapt them to your own schema.
- Never commit the `.env` file.
