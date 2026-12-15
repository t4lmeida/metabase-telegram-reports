# Bot de Relatórios no Telegram

Conjunto de scripts em Python que consulta um banco PostgreSQL (ERP) e um
dashboard Metabase e entrega relatórios de **vendas**, **faturamento** e
**produção** via Telegram e e-mail.

## Componentes

| Arquivo | Função |
|---|---|
| `telegram_bot.py` | Bot interativo com menus (Comercial / Produção) e controle de acesso por usuário |
| `resumo_vendas_telegram.py` | Consulta e formatação do resumo de vendas |
| `resumo_faturamento_telegram.py` | Consulta e formatação do faturamento (vendas, devoluções, bonificações) |
| `resumo_producao_telegram.py` | Consulta e formatação da produção por setor, estoque e perdas |
| `resumo_diario_producao_telegram.py` | Envio automático do resumo de produção do dia anterior (para cron) |
| `resumo_diario_telegram.py` | Resumo diário (vendas, faturamento, produção) enviado a IDs específicos; para cron |
| `vendas_diretoria.py` | Captura dashboards do Metabase (PDF + XLSX) e envia por e-mail e Telegram |
| `config.py` | Leitura centralizada das variáveis de ambiente (`.env`) |
| `periodos.py` | Cálculo dos períodos do bot (hoje, ontem, semana atual/passada, de domingo a sábado,, mês atual/passado) |
| `queries.py` | Todas as consultas SQL (sem nenhuma regra de acesso) |
| `relatorios_config.py` | Tempos, limites, painéis do Metabase e feriados do `vendas_diretoria.py` |

## Instalação

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
playwright install chromium      # apenas para vendas_diretoria.py
cp .env.example .env             # e preencha os valores
```

## Uso

```bash
python telegram_bot.py                          # bot interativo
python resumo_diario_producao_telegram.py       # resumo D-1 (agendar no cron)
python resumo_diario_telegram.py                # resumo de ontem para os IDs do .env
python resumo_diario_telegram.py --dia hoje --dry-run   # só mostra, não envia
python vendas_diretoria.py --modo ontem         # hoje | ontem | AAAA-MM-DD
```

## Configuração

Todas as credenciais ficam em variáveis de ambiente (ou `.env`). Veja
`.env.example`. A whitelist fica em `BOT_PERMISSOES` (`.env`, lida pelo `config.py`) e é aplicada pelo `telegram_bot.py`; os módulos de consulta não validam usuários.

## Agendamento (cron)

Resumo diário às 07:00, de terça a sábado (cobre o movimento de segunda a sexta):

```cron
0 7 * * 2-6  cd /caminho/do/projeto && venv/bin/python resumo_diario_telegram.py
```

Quem recebe cada resumo é definido em `RESUMO_DIARIO_DESTINOS` (`.env`).

## E-mail dos painéis do Metabase (`vendas_diretoria.py`)

- Todos os painéis saem em **um único e-mail** para `EMAILS_DESTINATARIOS`, com o PDF de cada dashboard
  (e as planilhas XLSX, se `ANEXAR_XLSX_NO_EMAIL = True` em `relatorios_config.py`).
- `EMAILS_RESTRITOS` (opcional) recebe um e-mail separado **apenas com o PDF** dos painéis marcados
  com `"para_restritos": True` em `relatorios_config.py` (por padrão, o dashboard GERAL).
  Quem estiver nas duas listas recebe só o e-mail completo.
- Se os anexos passarem de `LIMITE_EMAIL_MB`, o e-mail é dividido em partes (um painel nunca é cortado).

## Como adicionar um novo resumo

O resumo diário (`resumo_diario_telegram.py`) e o bot usam um dicionário `RELATORIOS`, então um resumo
novo exige quatro passos:

1. **Consulta SQL** em `queries.py`, usando `%s` para a data inicial e a final.
2. **Duas funções** em um arquivo novo (copie o `resumo_vendas_telegram.py` como base):
   - `consultar_xxx(data_inicio, data_fim)`: recebe datas `AAAA-MM-DD` e devolve um dicionário (ou `None` em caso de erro);
   - `formatar_mensagem_xxx(titulo, dados)`: devolve o texto em Markdown do Telegram.
3. **Registro** em `resumo_diario_telegram.py`, no dicionário `RELATORIOS`:
   ```python
   "estoque": ("RESUMO DIÁRIO DE ESTOQUE", consultar_estoque, formatar_mensagem_estoque),
   ```
4. **Destinatários** no `.env`:
   ```
   RESUMO_DIARIO_DESTINOS={"111111111": ["vendas", "estoque"]}
   ```

Teste com `python resumo_diario_telegram.py --relatorios estoque --dry-run`.

Para aparecer também no bot interativo, adicione a entrada em `RELATORIOS` do `telegram_bot.py`, o botão
no menu do módulo e o tratamento do clique. O menu de períodos funciona sozinho para o novo relatório.

## Observações

- As consultas SQL usam tabelas de um ERP específico (`schema_origem`, `pedidos`,
  `notas_fiscais`, `producao_terceirizada`...). Adapte-as ao seu esquema.
- Nunca faça commit do arquivo `.env`.
