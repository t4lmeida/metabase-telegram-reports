"""
Funções compartilhadas pela varredura retroativa (retroativo.py) e pelo listener (listener.py):
configuração, classificação com o Gemini, histórico, cache e envio pelo bot do Telegram.
"""
import asyncio
import hashlib
import json
import os
import re
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib import error, parse, request

from dotenv import load_dotenv
from google import genai
from google.genai import types
from telethon import TelegramClient

load_dotenv()


def _obrigatoria(nome: str) -> str:
    valor = os.environ.get(nome, "").strip()
    if not valor:
        raise SystemExit(f"Variável {nome} ausente. Copie .env.example para .env e preencha.")
    return valor


# ---------------------------------------------------------------- configuração (.env)
API_ID = int(_obrigatoria("TG_API_ID"))
API_HASH = _obrigatoria("TG_API_HASH")
GRUPO_VAGAS = int(_obrigatoria("TG_GRUPO_VAGAS"))  # grupo de ORIGEM (onde as vagas são postadas)
BOT_TOKEN = _obrigatoria("BOT_TOKEN")
MEU_CHAT_ID = _obrigatoria("MEU_CHAT_ID")  # seu chat pessoal com o bot (avisos e cópia das vagas)
GEMINI_API_KEY = _obrigatoria("GEMINI_API_KEY")

GRUPO_DESTINO_ID = os.environ.get("GRUPO_DESTINO_ID", "").strip()  # grupo/canal de DESTINO (opcional)
RODAPE = os.environ.get("RODAPE", "").strip()  # ex.: "Fonte: grupo X - t.me/xxxx" (opcional)
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
SESSION_NAME = os.environ.get("SESSION_NAME", "sessao_usuario_vagas")

# Textos das mensagens (personalize para o seu nicho)
ROTULO_DIRETA = os.environ.get("ROTULO_DIRETA", "✅ Vaga relevante")
ROTULO_ADJACENTE = os.environ.get("ROTULO_ADJACENTE", "🔎 Vaga adjacente")
NOME_AREA = os.environ.get("NOME_AREA", "área de interesse")  # usado no resumo diário

DATA_DIR = Path(os.environ.get("DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
ARQUIVO_HISTORICO = DATA_DIR / "vagas_enviadas.json"
ARQUIVO_CACHE = DATA_DIR / "cache_classificacao.json"
ARQUIVO_CRITERIO = Path(os.environ.get("CRITERIO_ARQUIVO", Path(__file__).parent / "criterio.txt"))

MAX_IMAGENS_POR_POSTAGEM = 4
MIMES_ACEITOS = {"image/jpeg", "image/png", "image/webp"}
EXTENSAO = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}

client = TelegramClient(str(DATA_DIR / SESSION_NAME), API_ID, API_HASH)
gemini = genai.Client(api_key=GEMINI_API_KEY)


# ---------------------------------------------------------------- prompt (critério editável)
PROMPT_BASE = """
Analise a postagem (texto e/ou imagens de vagas de emprego). As imagens vêm numeradas
("Imagem 1", "Imagem 2"...). Responda APENAS com um ARRAY JSON válido, com UM objeto POR VAGA.
Uma mesma imagem ou texto pode listar várias vagas, e um álbum pode ter várias imagens com
vagas de áreas diferentes: devolva um objeto separado para cada vaga encontrada.
Cada objeto tem exatamente estas chaves:
{
  "is_job": boolean,
  "evidencia": string | null,
  "relevancia": "direta" | "adjacente" | "nenhuma",
  "area": "administrativo_financeiro" | "comercial_vendas" | "atendimento_varejo" | "industria_producao" | "logistica_transporte" | "construcao_manutencao" | "saude" | "educacao" | "tecnologia" | "alimentacao_hotelaria" | "servicos_gerais_seguranca" | "juridico" | "marketing_comunicacao" | "engenharia" | "agro" | "outros",
  "categoria": string,
  "cargo": string,
  "empresa": string | null,
  "modalidade": "presencial" | "hibrido" | "remoto" | "nao_informado",
  "tipo_contrato": "clt" | "pj" | "estagio" | "aprendiz" | "temporario" | "autonomo" | "nao_informado",
  "senioridade": "estagio" | "operacional" | "junior" | "pleno" | "senior" | "gestao" | "nao_informado",
  "escolaridade": "fundamental" | "medio" | "tecnico" | "superior" | "nao_informado",
  "local": string,
  "cidade": string | null,
  "uf": string | null,
  "salario_min": number | null,
  "salario_max": number | null,
  "beneficios": string | null,
  "canal_candidatura": "email" | "whatsapp" | "link" | "presencial" | "outro" | "nao_informado",
  "resumo": string,
  "imagem": integer | null
}
Regras gerais:
- "imagem" é o número da imagem em que ESSA vaga aparece; use null se a vaga vier só no texto.
- "area" é a área real da vaga, escolhida UMA vez na lista acima, independentemente do critério do usuário
  ("tecnologia" só para vagas de TI de fato). "categoria" é a subárea em 1 a 3 palavras (ex.: "redes", "caixa").
- "relevancia" mede o quanto a vaga se encaixa no CRITÉRIO DO USUÁRIO descrito mais abaixo.
- Use SOMENTE o que está na postagem (texto, prévia do link e imagens). Não suponha nem invente atividades,
  área, requisitos ou empresa. Se a postagem for só um link ou logotipo, sem informar a área nem as
  atividades da vaga, use "relevancia": "nenhuma" e escreva no "resumo" apenas o que está escrito.
- "evidencia": trecho curto (até 15 palavras) copiado do texto, da prévia do link ou lido na imagem que
  PROVA o encaixe no critério. Preencha SEMPRE antes de decidir a "relevancia". "direta" e "adjacente"
  exigem evidência explícita; palavras soltas como "programa", "sistema", "processos", "tecnologia",
  "digital" ou "start" NÃO são evidência. Se não houver evidência, "evidencia": null e "relevancia": "nenhuma".
- "empresa": nome da empresa contratante, só se aparecer na postagem; null se não aparecer ou for sigilosa.
- "cidade" e "uf" (sigla de 2 letras) quando informados; "local" é o texto livre do local.
- "salario_min" e "salario_max": valores MENSAIS em reais, apenas números (sem R$). Faixa -> mínimo e máximo;
  valor único -> os dois iguais; "a combinar", só comissão ou valor por hora/dia -> null.
- "beneficios": resumo curto dos benefícios citados (ex.: "vale-transporte, plano de saúde") ou null.
- PRIVACIDADE: nunca escreva telefones, e-mails, links de contato nem nomes de pessoas (recrutadores) em
  nenhum campo, inclusive em "resumo". Em "canal_candidatura" indique só o TIPO de canal.
- "resumo": 1 a 2 frases objetivas com as atividades e os requisitos principais.
- Avalie cada vaga individualmente: numa lista com vagas de áreas diferentes, só a vaga que
  se encaixa no critério recebe "relevancia" diferente de "nenhuma".
- Se a postagem não tiver nenhuma vaga (aviso, conversa, artigo), responda com um array de um
  único objeto com "is_job": false e "relevancia": "nenhuma" (demais chaves null ou "nao_informado").

CRITÉRIO DO USUÁRIO:
{criterio}
"""


def carregar_criterio() -> str:
    if not ARQUIVO_CRITERIO.exists():
        raise SystemExit(
            f"Arquivo de critério não encontrado: {ARQUIVO_CRITERIO}. "
            "Crie o criterio.txt (veja a pasta exemplos/)."
        )
    return ARQUIVO_CRITERIO.read_text(encoding="utf-8").strip()


PROMPT_CLASSIFICACAO = PROMPT_BASE.replace("{criterio}", carregar_criterio())
# O cache vale só para o prompt atual: mudou o criterio.txt, o cache antigo é descartado sozinho.
VERSAO_PROMPT = hashlib.sha256(PROMPT_CLASSIFICACAO.encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------- erros e limites
class ModeloIndisponivel(Exception):
    pass


class CotaDiariaEsgotada(Exception):
    pass


COTA = {"esgotada": False}


class LimitadorRPM:
    """Espaça as chamadas para não passar do limite de requisições por minuto."""

    def __init__(self, rpm: int) -> None:
        self.intervalo = 60.0 / max(rpm, 1)
        self._lock = asyncio.Lock()
        self._proximo = 0.0

    async def esperar(self) -> None:
        async with self._lock:
            agora = time.monotonic()
            inicio = max(agora, self._proximo)
            self._proximo = inicio + self.intervalo
        if inicio > agora:
            await asyncio.sleep(inicio - agora)


# ---------------------------------------------------------------- histórico e cache
def carregar_historico() -> set[str]:
    if ARQUIVO_HISTORICO.exists():
        return set(json.loads(ARQUIVO_HISTORICO.read_text(encoding="utf-8")))
    return set()


def salvar_historico(hashes: set[str]) -> None:
    ARQUIVO_HISTORICO.write_text(json.dumps(sorted(hashes)), encoding="utf-8")


def carregar_cache() -> dict:
    if ARQUIVO_CACHE.exists():
        dados = json.loads(ARQUIVO_CACHE.read_text(encoding="utf-8"))
        if dados.get("__versao__") == VERSAO_PROMPT:
            return dados
    return {"__versao__": VERSAO_PROMPT}


def salvar_cache(cache: dict) -> None:
    ARQUIVO_CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- mensagens e imagens
async def baixar_imagem(msg) -> tuple[bytes, str] | None:
    """Retorna (bytes, mime) se a mensagem tiver foto ou imagem enviada como arquivo."""
    if msg.photo:
        return await msg.download_media(bytes), "image/jpeg"
    if msg.document and msg.document.mime_type in MIMES_ACEITOS:
        return await msg.download_media(bytes), msg.document.mime_type
    return None


def texto_da_mensagem(msg) -> str:
    """Texto da mensagem MAIS o título e a descrição da prévia do link (quando houver).
    Em posts só com link, é na prévia que está o conteúdo da vaga."""
    partes = []
    if getattr(msg, "raw_text", None) and msg.raw_text.strip():
        partes.append(msg.raw_text.strip())
    previa = getattr(msg, "web_preview", None) or getattr(getattr(msg, "media", None), "webpage", None)
    if previa is not None:
        detalhes = [getattr(previa, c, None) for c in ("site_name", "title", "description")]
        detalhes = [" ".join(str(d).split()) for d in detalhes if d]
        if detalhes:
            partes.append("[Prévia do link] " + " | ".join(detalhes))
    return "\n".join(partes)


def calcular_hash(texto: str, imagens: list[tuple[bytes, str]]) -> str:
    # Com link no texto, o link identifica a vaga: a imagem da prévia costuma ser só o logotipo da
    # empresa, igual para vagas diferentes, e não pode ser usada para detectar repetição.
    if imagens and not re.search(r"https?://", texto):
        h = hashlib.sha256()
        for dados, _ in imagens:
            h.update(hashlib.sha256(dados).digest())
        return h.hexdigest()
    normalizado = " ".join(texto.strip().lower().split())
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- classificação
def classificar_vaga(texto: str, imagens: list[tuple[bytes, str]]) -> list[dict]:
    """Devolve uma lista com um dict por vaga encontrada na postagem."""
    contents: list = []
    for n, (d, m) in enumerate(imagens, 1):
        contents.append(f"Imagem {n}:")
        contents.append(types.Part.from_bytes(data=d, mime_type=m))
    contents.append(f"Texto da postagem:\n{texto.strip() or '(sem legenda)'}")

    for tentativa in range(3):
        try:
            response = gemini.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=PROMPT_CLASSIFICACAO,
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
            dados = json.loads(response.text)
            # o modelo pode devolver um objeto ou uma lista (várias vagas na mesma imagem)
            if isinstance(dados, dict):
                return [dados]
            return [d for d in dados if isinstance(d, dict)]
        except Exception as exc:
            msg_erro = str(exc)
            if "NOT_FOUND" in msg_erro or "404" in msg_erro:
                raise ModeloIndisponivel(msg_erro) from exc  # repetir não adianta
            if "PerDay" in msg_erro:
                raise CotaDiariaEsgotada(msg_erro) from exc
            if tentativa == 2:
                raise
            if "429" in msg_erro or "RESOURCE_EXHAUSTED" in msg_erro:
                time.sleep(20 * (tentativa + 1))  # limite por minuto: espera a janela liberar
            else:
                time.sleep(3 * (tentativa + 1))
    return []


def eh_vaga_relevante(r: dict) -> bool:
    """Vaga que se encaixa no critério (direta ou adjacente): as duas vão para o bot."""
    if r.get("is_job") is not True:
        return False
    evidencia = r.get("evidencia")
    if not (isinstance(evidencia, str) and len(evidencia.strip()) >= 3):
        return False  # sem evidência explícita, não passa (evita "achismo" do modelo)
    return str(r.get("relevancia", "")).strip().lower() in ("direta", "adjacente")


# ---------------------------------------------------------------- envio pelo bot
def link_original(msg_id: int) -> str:
    s = str(GRUPO_VAGAS)
    return f"https://t.me/c/{s[4:]}/{msg_id}" if s.startswith("-100") else ""


def montar_mensagem(dados: dict, texto_original: str, msg_id: int, data: datetime) -> str:
    adjacente = str(dados.get("relevancia")).lower() == "adjacente"
    msg = (
        f"{ROTULO_ADJACENTE if adjacente else ROTULO_DIRETA}\n"
        f"Cargo: {dados.get('cargo') or 'Não informado'}\n"
        f"Categoria: {dados.get('categoria') or 'não informada'}\n"
        f"Modalidade: {dados.get('modalidade') or 'nao_informado'}\n"
        f"Local: {dados.get('local') or 'Não informado'}\n"
        f"Postada em: {data.astimezone().strftime('%d/%m/%Y %H:%M')}\n"
        f"Resumo: {dados.get('resumo') or ''}"
    )
    if texto_original.strip():
        msg += f"\n\nTexto original:\n{texto_original.strip()[:1500]}"
    link = link_original(msg_id)
    if link:
        msg += f"\n\n🔗 {link}"
    if RODAPE:
        msg += f"\n{RODAPE}"
    return msg


def _post(metodo: str, corpo: bytes, content_type: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{metodo}"
    for tentativa in range(4):
        req = request.Request(url, data=corpo, method="POST", headers={"Content-Type": content_type})
        try:
            with request.urlopen(req, timeout=30) as resp:
                resp.read()
            return
        except error.HTTPError as exc:
            # o Telegram explica o motivo no corpo da resposta (ex.: "chat not found")
            bruto = exc.read().decode("utf-8", "replace")[:300]
            descricao, espera = bruto, 5
            try:
                dados = json.loads(bruto)
                descricao = dados.get("description", bruto)
                espera = int(dados.get("parameters", {}).get("retry_after", espera))
            except Exception:
                pass
            if exc.code == 429 and tentativa < 3:
                # limite de mensagens por minuto (grupos aceitam ~20/min): espera e tenta de novo
                time.sleep(min(espera, 60) + 1)
                continue
            raise RuntimeError(f"Telegram HTTP {exc.code}: {descricao}") from exc


def enviar_texto(texto: str, chat_id: str | None = None) -> None:
    """Sem chat_id, envia para o seu chat pessoal (MEU_CHAT_ID)."""
    corpo = parse.urlencode({"chat_id": chat_id or MEU_CHAT_ID, "text": texto[:4096]}).encode("utf-8")
    _post("sendMessage", corpo, "application/x-www-form-urlencoded")


def enviar_foto(imagem: bytes, mime: str, legenda: str, chat_id: str | None = None) -> None:
    boundary = uuid.uuid4().hex
    partes = []
    for campo, valor in {"chat_id": chat_id or MEU_CHAT_ID, "caption": legenda[:1024]}.items():
        partes.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{campo}"\r\n\r\n{valor}\r\n'.encode("utf-8")
        )
    nome = f"vaga.{EXTENSAO.get(mime, 'jpg')}"
    partes.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{nome}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
        + imagem
        + b"\r\n"
    )
    partes.append(f"--{boundary}--\r\n".encode("utf-8"))
    _post("sendPhoto", b"".join(partes), f"multipart/form-data; boundary={boundary}")


def enviar_vaga(dados: dict, postagem: dict, destinos: list[str]) -> None:
    """Envia a vaga (com a imagem, se houver) para cada destino. Só levanta erro se TODOS falharem."""
    texto = montar_mensagem(dados, postagem["texto"], postagem["id"], postagem["data"])
    imagem = mime = None
    if postagem["imagens"]:
        idx = dados.get("imagem")
        if not (isinstance(idx, int) and 1 <= idx <= len(postagem["imagens"])):
            idx = 1  # sem indicação válida: usa a primeira
        imagem, mime = postagem["imagens"][idx - 1]

    falhas = []
    for chat_id in destinos:
        try:
            if imagem:
                # legenda de foto aceita só 1024 caracteres: se o texto for maior,
                # manda o texto completo em seguida
                enviar_foto(imagem, mime, texto, chat_id)
                if len(texto) > 1024:
                    enviar_texto(texto, chat_id)
            else:
                enviar_texto(texto, chat_id)
        except Exception as exc:
            falhas.append(f"{chat_id}: {exc}")
            print(f"[ERRO ENVIO] destino {chat_id}: {exc}")
    if len(falhas) == len(destinos):
        raise RuntimeError("; ".join(falhas))
