# Bot de Relatórios no Telegram

Conjunto de scripts em Python que consulta um banco PostgreSQL (ERP) e um
dashboard Metabase e entrega relatórios de **vendas**, **faturamento** e
**produção** via Telegram e e-mail.

## Componentes

|Arquivo|Função|
|-|-|
|`telegram\_bot.py`|Bot interativo com menus (Comercial / Produção) e controle de acesso por usuário|
|`resumo\_vendas\_telegram.py`|Consulta e formatação do resumo de vendas|
|`resumo\_faturamento\_telegram.py`|Consulta e formatação do faturamento (vendas, devoluções, bonificações)|
|`resumo\_producao\_telegram.py`|Consulta e formatação da produção por setor, estoque e perdas|
|`resumo\_diario\_producao\_telegram.py`|Envio automático do resumo de produção do dia anterior (para cron)|
|`vendas\_diretoria.py`|Captura dashboards do Metabase (PDF + XLSX) e envia por e-mail e Telegram|
|`config.py`|Leitura centralizada das variáveis de ambiente (`.env`)|
|`queries.py`|Todas as consultas SQL (sem nenhuma regra de acesso)|
|`relatorios\_config.py`|Tempos, limites, painéis do Metabase e feriados do `vendas\_diretoria.py`|

## Instalação

```bash
python -m venv venv \&\& source venv/bin/activate
pip install -r requirements.txt
playwright install chromium      # apenas para vendas\_diretoria.py
cp .env.example .env             # e preencha os valores
```

## Uso

```bash
python telegram\_bot.py                          # bot interativo
python resumo\_diario\_producao\_telegram.py       # resumo D-1 (agendar no cron)
python vendas\_diretoria.py --modo ontem         # hoje | ontem | AAAA-MM-DD
```

## Configuração

Todas as credenciais ficam em variáveis de ambiente (ou `.env`). Veja
`.env.example`. A whitelist fica em `BOT\_PERMISSOES` (`.env`, lida pelo `config.py`) e é aplicada pelo `telegram\_bot.py`; os módulos de consulta não validam usuários.

## Observações

* As consultas SQL usam tabelas de um ERP específico (`ERP\_VENDAS`, `ERP\_FATURAMENTO`...). Adapte-as ao seu esquema.
* Nunca faça commit do arquivo `.env`.

