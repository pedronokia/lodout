"""Cache local de ícone dos itens.

Decisão nova (2a rodada, 2026-10-25): até aqui o `<img>` sempre apontava
direto pro CDN da Steam (`community.cloudflare.steamstatic.com`) de
propósito -- comentário antigo em `server.py` dizia que o site público
"nunca baixa/cacheia o ícone". Isso valia pra evitar qualquer tráfego
NOVO contra endpoint sensível da Steam (ver AGENTS.md: o rate limit real
é no market/inventory, não no CDN de imagem). O CDN de imagem é
infraestrutura pública estática, sem rate limit documentado, e
praticamente todo site que mostra item de CS2 hotlinka nela -- cachear
localmente aqui reduz UMA dependência externa no carregamento da
página (e evita o navegador do visitante mandar referrer pra
`steamstatic.com`), sem reintroduzir o risco que a decisão original
evitava.

Primeira visita busca e cacheia em disco; todas as próximas são leitura
local, sem rede. Falha de rede nunca derruba a página -- quem chama
decide o fallback (redirecionar pro CDN direto).
"""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
import threading
import time

from lodout._paths import DATA_DIR, atomic_write_bytes

_CACHE_DIR = DATA_DIR / "icon_cache"
# `community.cloudflare.steamstatic.com` passou a responder 301 pra este
# host (medido em 2026-10-30) -- e o httpx não segue redirect por padrão,
# então todo cache miss virava None em silêncio.
_CDN_URL_TPL = (
    "https://community.steamstatic.com/economy/image/{hash}/{tamanho}fx{tamanho}f")
# 3 s (era 5): sem resposta, o v4 sai do v3 guardado -- não vale segurar
# uma linha do servidor esperando o CDN.
_TIMEOUT = 3.0
_MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024  # 2 MiB: ícones da Steam ficam abaixo de 200 KB
# 192 é o tamanho original (único até 2026-11-08); 384 (exatamente 2x)
# alimenta o `srcset` "2x" que todo template já declara -- até aqui
# `icon_url_2x` era uma cópia do `icon_url` de 192px (achado da revisão
# de direção visual: o hero/vitrine mostra esse ícone bem maior que o
# nativo, perda de nitidez visível). Lista fechada e pública (sem "_")
# de propósito -- server.py valida a query string `tam` da rota contra
# ESTA MESMA lista antes de chamar `obter()`, uma fonte só pros 2
# lugares não dessincronizar.
# 96 (28/11): miniatura para os quadros de 40px (Ranking, lista, conta),
# que baixavam a de 192 -- 45 ícones, ~380 KB no Ranking. Sai do v4 de
# 384/192 já guardado em disco, sem rede (ver `_gerar`).
# 48 (bloco 82, 04/12): quadro de 40 px em tela comum (densidade 1). Como
# as outras miniaturas, sai da cópia maior já em disco, sem rede.
# 144 (06/12): o mesmo quadro de 40 px em tela de densidade 3 (a maioria
# dos celulares) baixava o de 192, ~2x os bytes do necessário (120 px).
TAMANHOS_PERMITIDOS = (48, 96, 144, 192, 384)
TAMANHO_PADRAO = 192
# Hash de ícone da Steam é base64 url-safe: letras, dígitos, "-" e "_",
# ~200 caracteres. Um filtro só `isalnum()` (até 2026-10-30) arrancava os
# "-"/"_" e cortava em 128 -- a URL montada dava 404 pra TODO item.
_CHARS_HASH = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_MAX_HASH = 512
# Em Linux, NAME_MAX é 255 bytes; `atomic_write_bytes` soma `.v4.384.webp`
# (12 B) + `.XXXXXXXX.tmp` (13 B) = +25 B. Hashes reais da Steam (~200-212 B)
# continuam com o nome direto (preserva cache existente); entradas maiores
# que 220 B viram prefixo fixo SHA-256 para nunca gerar ENAMETOOLONG (500).
_MAX_NOME_DIRETO = 220

# Cache negativo em memória (chaveado por pasta + hash para isolar testes)
# evita bombardear o CDN/disco em cache misses repetidos de hashes inválidos.
_NEG_TTL_S = 300.0
_NEG_MAX = 1000
_NEG_LOCK = threading.Lock()
_NEG_CACHE: dict[tuple[str, str], float] = {}

# Trava por hash em voo: requisições concorrentes pro mesmo ícone sem cache
# fazem um único download + encode WebP.
_INFLIGHT_LOCK = threading.Lock()
_INFLIGHT: dict[tuple[str, str], list] = {}


def _sanitizar(hash_icone: str) -> str:
    return "".join(c for c in (hash_icone or "") if c in _CHARS_HASH)[:_MAX_HASH]


def _chave_arquivo(hash_seguro: str) -> str:
    if len(hash_seguro) <= _MAX_NOME_DIRETO:
        return hash_seguro
    digest = hashlib.sha256(hash_seguro.encode("ascii", "ignore")).hexdigest()[:32]
    return f"h_{digest}"


def _caminho(hash_icone: str, tamanho: int) -> Path:
    return _CACHE_DIR / f"{_chave_arquivo(_sanitizar(hash_icone))}.v4.{tamanho}.webp"


def _caminho_antigo(hash_icone: str, tamanho: int) -> Path:
    """Cache v3 (sem enquadramento, WebP q80): só fonte de reserva pra
    gerar o v4 sem rede quando o CDN não responde."""
    return _CACHE_DIR / f"{_chave_arquivo(_sanitizar(hash_icone))}.v3.{tamanho}.webp"


def _em_cache_negativo(hash_seguro: str) -> bool:
    chave = (str(_CACHE_DIR), hash_seguro)
    agora = time.monotonic()
    with _NEG_LOCK:
        ts = _NEG_CACHE.get(chave)
        if ts is None:
            return False
        if (agora - ts) < _NEG_TTL_S:
            return True
        _NEG_CACHE.pop(chave, None)
        return False


def _registrar_negativo(hash_seguro: str) -> None:
    chave = (str(_CACHE_DIR), hash_seguro)
    agora = time.monotonic()
    with _NEG_LOCK:
        if len(_NEG_CACHE) >= _NEG_MAX:
            expiradas = [k for k, ts in _NEG_CACHE.items() if (agora - ts) >= _NEG_TTL_S]
            for k in expiradas:
                _NEG_CACHE.pop(k, None)
            if len(_NEG_CACHE) >= _NEG_MAX:
                mais_antiga = min(_NEG_CACHE.items(), key=lambda par: par[1])[0]
                _NEG_CACHE.pop(mais_antiga, None)
        _NEG_CACHE[chave] = agora


def limpar_cache_negativo() -> None:
    with _NEG_LOCK:
        _NEG_CACHE.clear()


class _TravaHash:
    def __init__(self, chave: tuple[str, str]):
        self._chave = chave
        self._lock: "threading.Lock | None" = None

    def __enter__(self):
        with _INFLIGHT_LOCK:
            entrada = _INFLIGHT.get(self._chave)
            if entrada is None:
                entrada = [threading.Lock(), 0]
                _INFLIGHT[self._chave] = entrada
            entrada[1] += 1
            self._lock = entrada[0]
        self._lock.acquire()
        return self

    def __exit__(self, *exc):
        if self._lock is not None:
            self._lock.release()
        with _INFLIGHT_LOCK:
            entrada = _INFLIGHT.get(self._chave)
            if entrada is not None:
                entrada[1] -= 1
                if entrada[1] <= 0:
                    _INFLIGHT.pop(self._chave, None)
        return False


# v4 (2026-11-14): a Steam entrega a arte num quadro com margem
# transparente que varia muito -- caixas ocupavam 49-63% do lado, skins
# ~86% -- e o cartão mostrava as caixas pequenas e "soltas", cada item de
# um tamanho. Agora: recorta a margem e centraliza a arte ocupando a
# mesma fração do quadro em todo item; WebP q92 (era 80, com marcas
# visíveis em bordas e letras finas, ex. o "CS:GO" das caixas).
_OCUPACAO = 0.88
_AMPLIACAO_MAX = 2.0
_WEBP_QUALIDADE_V4 = 95


def _enquadrar(im):
    """Recorta a margem transparente e centraliza a arte num quadro
    quadrado, ocupando `_OCUPACAO` do lado. Imagem sem transparência
    (nada a recortar com segurança) volta como está."""
    from PIL import Image
    if im.mode != "RGBA":
        return im
    caixa = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not caixa:
        return im
    lado = max(im.size)
    arte = im.crop(caixa)
    alvo = lado * _OCUPACAO
    fator = min(alvo / arte.width, alvo / arte.height, _AMPLIACAO_MAX)
    nova = (max(1, round(arte.width * fator)), max(1, round(arte.height * fator)))
    if nova != arte.size:
        arte = arte.resize(nova, Image.LANCZOS)
    quadro = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    quadro.paste(arte, ((lado - arte.width) // 2, (lado - arte.height) // 2), arte)
    return quadro


def _processar(fonte: bytes, tamanho: int) -> "bytes | None":
    """PNG/JPEG/WebP de origem -> WebP v4 do `tamanho` pedido."""
    from PIL import Image
    try:
        with Image.open(BytesIO(fonte)) as origem:
            transparente = (origem.mode in ("RGBA", "LA", "PA")
                            or "transparency" in origem.info)
            im = origem.convert("RGBA" if transparente else "RGB")
        im = _enquadrar(im)
        if im.size != (tamanho, tamanho):
            im = im.resize((tamanho, tamanho), Image.LANCZOS)
        buf = BytesIO()
        # method=4 (padrão): o 6 custava bem mais CPU por quase nada de
        # tamanho a menos, e gerar ícone não pode segurar o servidor.
        im.save(buf, format="WEBP", quality=_WEBP_QUALIDADE_V4, method=4)
        return buf.getvalue()
    except Exception:
        return None


def _baixar_original(hash_seguro: str) -> "bytes | None":
    """O PNG de 384px do CDN de imagem da Steam (sem perda). Uma busca
    serve os dois tamanhos: o de 192 sai dele, reduzido aqui."""
    try:
        import httpx
        resp = httpx.get(_CDN_URL_TPL.format(hash=hash_seguro, tamanho=384),
                         timeout=_TIMEOUT, follow_redirects=True)
        if resp.status_code != 200 or not resp.content:
            return None
        if len(resp.content) > _MAX_DOWNLOAD_BYTES:
            return None
        headers = getattr(resp, "headers", None)
        if headers:
            ct = headers.get("content-type") or headers.get("Content-Type") or ""
            if ct and not str(ct).lower().split(";")[0].strip().startswith("image/"):
                return None
        return resp.content
    except Exception:
        pass
    return None


def _gravar(p: Path, dados: bytes) -> None:
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(p, dados)
    except OSError:
        pass


def _gerar(hash_seguro: str, tamanho: int, com_rede: bool) -> "bytes | None":
    """Gera (e grava) o v4. Fonte: o original do CDN (melhor qualidade);
    sem rede ou com falha, o v3 já guardado em disco."""
    fonte = None
    if tamanho < TAMANHO_PADRAO:
        # Miniatura: reduz o v4 maior que já está em disco (o enquadrar de
        # novo dá o mesmo quadro); só vai à rede se ele não existir.
        for tam in (384, TAMANHO_PADRAO):
            try:
                fonte = _caminho(hash_seguro, tam).read_bytes()
                break
            except OSError:
                pass
    da_rede = False
    if fonte is None and com_rede:
        fonte = _baixar_original(hash_seguro)
        da_rede = fonte is not None
    if fonte is None:
        for tam in (384, tamanho):
            antigo = _caminho_antigo(hash_seguro, tam)
            try:
                fonte = antigo.read_bytes()
                break
            except OSError:
                pass
    if fonte is None:
        return None
    pedido = None
    # Do original da rede saem os dois tamanhos de uma vez (uma busca só).
    for tam in (TAMANHOS_PERMITIDOS if da_rede else (tamanho,)):
        dados = _processar(fonte, tam)
        if dados is None:
            continue
        _gravar(_caminho(hash_seguro, tam), dados)
        if tam == tamanho:
            pedido = dados
    return pedido


def guardado(hash_icone: str, tamanho: int) -> "bytes | None":
    """Só a imagem pronta em disco: não gera, não grava e não usa rede."""
    hash_seguro = _sanitizar(hash_icone)
    if not hash_seguro:
        return None
    try:
        return _caminho(hash_seguro, tamanho).read_bytes()
    except OSError:
        return None


def ler_local(hash_icone: str, tamanho: int = 384) -> "bytes | None":
    """v4 do disco, ou gerado na hora a partir do v3 -- NUNCA usa rede
    (cartão de prévia, que não pode depender do CDN)."""
    hash_seguro = _sanitizar(hash_icone)
    if not hash_seguro or tamanho not in TAMANHOS_PERMITIDOS:
        return None
    p = _caminho(hash_seguro, tamanho)
    try:
        return p.read_bytes()
    except OSError:
        return _gerar(hash_seguro, tamanho, com_rede=False)


def obter(hash_icone: str, tamanho: int = TAMANHO_PADRAO) -> "bytes | None":
    """Bytes da imagem (WebP), do cache de disco ou buscando do CDN da
    Steam e reencodando antes de cachear. None se o hash for
    inválido ou a busca/reencode falhar -- quem chama decide o
    fallback.

    `tamanho` fora de `TAMANHOS_PERMITIDOS` cai no padrão (192) em vez
    de erro -- mesma postura defensiva do resto do arquivo, nunca 500
    pro visitante por um parâmetro inesperado.

    A rota `/icone/<hash>.webp` (server.py) passa o `<hash>` da URL direto
    pra cá, sem validar nada -- é QUALQUER visitante, sem login. Até
    2026-10-27 só `_caminho()` sanitizava (pro nome do arquivo em disco);
    a requisição de rede usava `hash_icone` cru, sem passar pelo mesmo
    filtro. O host de destino é fixo (`_CDN_URL_TPL` já tem o domínio
    embutido antes do `{hash}`, então não dá pra redirecionar pra outro
    host por aqui), mas um hash arbitrário ainda fazia o servidor buscar
    (e cachear em disco) qualquer path dentro de steamstatic.com por
    conta de qualquer um -- sanitiza ANTES de usar nos dois lugares,
    não só no caminho do arquivo."""
    if tamanho not in TAMANHOS_PERMITIDOS:
        tamanho = TAMANHO_PADRAO
    hash_seguro = _sanitizar(hash_icone)
    if not hash_seguro:
        return None
    p = _caminho(hash_seguro, tamanho)
    try:
        return p.read_bytes()
    except OSError:
        pass
    if _em_cache_negativo(hash_seguro):
        return None
    with _TravaHash((str(_CACHE_DIR), hash_seguro)):
        try:
            return p.read_bytes()
        except OSError:
            pass
        if _em_cache_negativo(hash_seguro):
            return None
        dados = _gerar(hash_seguro, tamanho, com_rede=True)
        if dados is None:
            _registrar_negativo(hash_seguro)
        return dados


# 6000 (era 4000): desde 28/11 cada ícone tem até 3 tamanhos. 7500 desde
# 06/12 (5 tamanhos): mantém ~1500 ícones guardados, como com 4.
_CACHE_MAX_ARQUIVOS = 40000
_LEGADO_DIAS_MAX = 30


def limpar_antigos(
        cache_dir: "Path | str | None" = None,
        max_arquivos: int = _CACHE_MAX_ARQUIVOS,
        dias_legado: int = _LEGADO_DIAS_MAX,
        now: "float | None" = None) -> int:
    """Mantém `icon_cache/` sob controle de disco (chamado no pós-ciclo
    do worker):
    1. Remove arquivos de versões antigas (ex. `.v3.`) quando o `.v4.`
       equivalente já existe ou quando passaram de `dias_legado` dias.
    2. Se os `.v4.*.webp` passarem de `max_arquivos`, apaga os mais
       antigos por `mtime`.
    Retorna quantos arquivos foram removidos."""
    import time

    pasta = Path(cache_dir) if cache_dir is not None else _CACHE_DIR
    if not pasta.exists():
        return 0
    agora = time.time() if now is None else now
    corte_legado = agora - dias_legado * 86400
    removidos = 0
    v4_ativos: list[tuple[float, Path]] = []

    try:
        entradas = list(pasta.iterdir())
    except OSError:
        return 0

    nomes_v4 = {p.name for p in entradas if ".v4." in p.name and p.suffix == ".webp"}
    for p in entradas:
        if not p.is_file():
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if p.name in nomes_v4:
            v4_ativos.append((mtime, p))
            continue
        # Legado (.v3., .v2., .jpg etc.): apaga se já tem v4 correspondente ou se envelheceu.
        equivalente_v4 = p.name.replace(".v3.", ".v4.")
        if (".v3." in p.name and equivalente_v4 in nomes_v4) or mtime < corte_legado:
            try:
                p.unlink(missing_ok=True)
                removidos += 1
            except OSError:
                pass

    if max_arquivos >= 0 and len(v4_ativos) > max_arquivos:
        v4_ativos.sort(key=lambda par: par[0])
        excesso = len(v4_ativos) - max_arquivos
        for _mtime, antigo in v4_ativos[:excesso]:
            try:
                antigo.unlink(missing_ok=True)
                removidos += 1
            except OSError:
                pass

    return removidos
