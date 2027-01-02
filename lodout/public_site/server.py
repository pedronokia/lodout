"""Fábrica Flask do site público.

Serve só o que `worker.py` (processo separado) já escreveu em
`scan_store.json`/`rankings.json`. NUNCA fala com a Steam por requisição
de visitante. As rotas pessoais usam autenticação e armazenamento por
conta; a página pública chama `recommendations.buy_candidates` com
`owned_names=set()` para apresentar o ranking geral.
"""
from __future__ import annotations

import functools
import json
import logging
import logging.handlers
import math
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
# Relógio da medição Server-Timing importado à parte: o roteiro dos testes
# visuais troca o módulo `time` deste arquivo por um relógio congelado
# (só com time()), e a home quebrava com 500 lá.
from time import perf_counter as _relogio
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from xml.sax.saxutils import escape as _xml_escape

# A stdlib não conhece woff2 e a fonte sairia como
# "application/octet-stream" (alguns navegadores reclamam disso no
# console). Registra o tipo certo uma vez, global.
mimetypes.add_type("font/woff2", ".woff2")

from flask import (
    Flask, Response, g, jsonify, make_response, redirect, render_template,
    request, send_from_directory, session, url_for,
)
from jinja2 import pass_context
from markupsafe import Markup
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from lodout import (
    __version__, cases, cotacoes, gamedata, portfolio, precos_lojas, ranking,
    recommendations, scan_store, scan_targets, signals, steam_news, vendas_dia,
)
from lodout._paths import DATA_DIR, atomic_write_bytes
from lodout.localization import localize_name as _localize_name_pt
from lodout.localization import nome_colecao as _nome_colecao_pt


def localize_name(nome: str) -> str:
    """Nome do item para mostrar: em português (tradução do desgaste e da
    caixa) ou, com a visita em inglês, o nome original do Mercado."""
    return (nome or "") if i18n.ingles() else _localize_name_pt(nome)
from lodout.public_site import (
    afiliados, aquecimento, backtest_diario, buscas, caixa_conteudo, caixa_do_dia, catalogo, changelog, charts, db_backup,
    discord_notify, encomenda,
    erro_stats, estaticos_minificados, fmt, guias, i18n, icon_cache, latencia, mercado,
    leituras_inventario,
    perfil_steam,
    float_info, lojas_info, notas_historico, og_cards, onde_vender, online,
    profile_fetcher,
    raridade, rate_limit, reserva,
    scan_progress, skins_paginas, top_estavel, user_store, uptime, visits,
    variacao,
)
from lodout.public_site.auth import csrf_token, csrf_valid

_MARKET_LISTING_URL = "https://steamcommunity.com/market/listings/730/{name}"
# Troca de moeda (07/12): opções do rodapé e rotas que ficam em reais.
_MOEDAS_ESCOLHA = ("BRL", "USD", "EUR")
_ROTAS_SEMPRE_REAIS = ("/api/", "/og/", "/feed", "/rss", "/sitemap", "/admin",
                       "/static/", "/icone/", "/robots", "/preferencias/")
# O /trade-up fica fora da lista (ela também desliga o inglês): o modelo
# usa só o filtro `reais`, porque o preço é digitado em reais.
_COOKIE_MOEDA_S = 365 * 24 * 3600
# Sugestões da busca rápida: cache privado (do navegador da pessoa), então
# seguem o idioma e a moeda da visita; a busca_topo.js põe os dois no
# endereço para o cache não misturar.
_API_NA_ESCOLHA_DA_VISITA = ("/api/sugestoes",)
# Ícone: CDN estático da Steam (steamstatic.com), não o market/inventory
# rate-limited -- cacheado localmente via `icon_cache.py` (2a rodada,
# 2026-10-25) pela rota `/icone/<hash>.webp` abaixo. Esta constante
# continua servindo de FALLBACK (redirect) quando o cache falha.
_ICON_CDN_URL_2X = (
    "https://community.steamstatic.com/economy/image/"
    "{hash}/{tamanho}fx{tamanho}f"
)
_STEAMDB_SEARCH_URL = "https://steamdb.info/search/?q={name}"
from lodout.public_site.account import bp as account_bp
from lodout.public_site.history_routes import bp as history_bp
from lodout.public_site.rewards_routes import bp as rewards_bp
from lodout.public_site import user_rewards
from lodout.public_site.trades_routes import bp as trades_bp
from lodout.public_site.watchlist_routes import bp as watchlist_bp
from lodout._ambiente import ambiente

_STATIC_DIR = Path(__file__).parent / "static"
_TEMPLATES_DIR = Path(__file__).parent / "templates"

_LIMIT_CANDIDATOS = 20
# Escolhas da lista de itens. No endereço da página inicial (onde a lista
# morou até 30/12), levam ao Catálogo.
_PARAMS_DO_CATALOGO = (
    "q", "categoria", "catalogo", "arma", "nota_min", "preco_min", "preco_max",
    "liquidez_min", "exterior", "raridade", "versao", "ordenar", "ver", "pagina",
    "so_skins", "desconto", "abrir_filtros")

# Mínimo de skins no grupo "Skins" do Top da home (22/12): se o Top 20 tiver
# menos, entram as próximas skins da lista, com a posição real.
_TOP_SKINS_MIN = 6


def _eh_container_home(c: dict) -> bool:
    """Caixa, cápsula, pacote ou terminal (filtro "Só skins" e grupos do Top)."""
    low = (c.get("name") or "").lower()
    return (
        bool(c.get("is_container"))
        or cases.is_container(c.get("name") or "")
        or low.startswith("sealed ")
        or "terminal" in low
        or "package" in low
    )
_CATEGORIAS_SKIN = frozenset({"Rifles", "Pistolas", "Facas", "Luvas", "SMGs"})
_PREFIXOS_NAO_SKIN = ("sticker |", "patch |", "sealed graffiti |", "charm |",
                      "music kit |", "stattrak™ music kit |")


def _eh_skin_home(c: dict) -> bool:
    """Skin de arma, faca ou luva (destaque da home, 22/12). Caixa, cápsula,
    adesivo, patch, grafite, chaveiro e kit de música ficam de fora; agente
    também, quando a categoria da coleta existe e não é de arma."""
    if _eh_container_home(c):
        return False
    cat = c.get("category")
    if cat:
        return cat in _CATEGORIAS_SKIN
    low = (c.get("name") or "").lower()
    if low.startswith(_PREFIXOS_NAO_SKIN):
        return False
    return low.startswith("★") or " | " in low


# 12: fecha a grade da vitrine em 4, 3 e 2 colunas (com 10, a última
# fileira de 4 colunas ficava com 2 cartões e 2 buracos).
_PAGINA_TAMANHO = 12
_INTERVALO_HORAS_DEFAULT = 6.0


def _proximo_scan_extenso(txt: str | None) -> str | None:
    """Converte 'em ~9 h' / 'em ~20 min' para forma por extenso na Home."""
    if not txt:
        return txt
    m = re.fullmatch(r"em ~(\d+) h", txt.strip())
    if m:
        n = int(m.group(1))
        return f"em aproximadamente {n} {'hora' if n == 1 else 'horas'}"
    m = re.fullmatch(r"em ~(\d+) min", txt.strip())
    if m:
        n = int(m.group(1))
        return f"em aproximadamente {n} {'minuto' if n == 1 else 'minutos'}"
    return txt
_SECRET_KEY_PATH = DATA_DIR / "public_site_secret.key"
_ERROR_LOG_PATH = DATA_DIR / "errors.log"
# Gravado pelo Dockerfile a cada build (data/hora do build, UTC) -- sem
# isso __version__ fica preso em "1.0.0" pra sempre, sem jeito de saber
# SE um deploy novo de fato subiu. Ausente fora de Docker (dev local).
_BUILD_ID_PATH = Path(__file__).parent.parent.parent / "BUILD_ID"
# Senha do /admin: o hash pronto (ADMIN_PASSWORD_HASH, gerado com
# scripts/hash_admin_password.py) ou, mais simples pro dono, a própria
# senha (ADMIN_PASSWORD, vinda de um secret do GitHub pelo deploy), que
# vira hash aqui na subida. Senha curta demais é ignorada: sem senha
# válida o /admin finge não existir (404), nunca abre "sem senha".
_ADMIN_SENHA_MIN = 12
# Arquivo de verificação do Google Search Console (nome não é segredo).
_GOOGLE_VERIFICACAO = "google828fe430d38de239"


def _hash_senha_admin() -> str:
    pronto = ambiente("ADMIN_PASSWORD_HASH", "") or ""
    if pronto:
        return pronto
    senha = ambiente("ADMIN_PASSWORD", "") or ""
    if len(senha) >= _ADMIN_SENHA_MIN:
        return generate_password_hash(senha)
    if senha:
        logging.getLogger("lodout.site").warning(
            "ADMIN_PASSWORD com menos de %d caracteres: /admin desligado",
            _ADMIN_SENHA_MIN)
    return ""


_ADMIN_PASSWORD_HASH = _hash_senha_admin()


def _build_id() -> "str | None":
    via_env = (ambiente("BUILD_ID", "") or "").strip()
    if via_env:
        return via_env
    try:
        return _BUILD_ID_PATH.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _configurar_log_erros(app: Flask) -> None:
    """Grava exceções não tratadas em `DATA_DIR/errors.log`, separado do
    stdout do gunicorn -- achado de hoje (pedido do usuário): sem isso,
    um 500 em produção só aparece se alguém for catar `docker logs` na
    hora certa. Rotativo (1MB x 3 arquivos) pra nunca crescer sem limite."""
    handler = logging.handlers.RotatingFileHandler(
        _ERROR_LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setLevel(logging.ERROR)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s"))
    app.logger.addHandler(handler)


_NAO_ARMAS = frozenset({
    "Sticker", "Patch", "Music Kit", "Sealed Graffiti", "Charm", "Agent",
    "Pin", "Collectible", "Tag", "Gift", "Pass", "Case", "Capsule",
})


def _extrair_arma(name: str) -> "str | None":
    """Extrai o nome da arma/luva/faca antes de ' | ', sem prefixos StatTrak/Souvenir/★."""
    if not name or " | " not in name:
        return None
    parte = name.split(" | ", 1)[0].strip()
    mudou = True
    while mudou:
        mudou = False
        for pref in ("★ ", "StatTrak™ ", "Souvenir "):
            if parte.startswith(pref):
                parte = parte[len(pref):].strip()
                mudou = True
    if len(parte) < 2 or parte in _NAO_ARMAS:
        return None
    return parte


def _eh_bot_ou_prefetch() -> bool:
    """Evita contar pré-carregamento do navegador ou robôs simples nas aberturas de item."""
    if request.method != "GET":
        return True
    purpose = (request.headers.get("Purpose") or request.headers.get("Sec-Purpose") or "").lower()
    if "prefetch" in purpose or "prerender" in purpose:
        return True
    ua = (request.headers.get("User-Agent") or "").lower()
    return any(b in ua for b in ("bot", "spider", "crawler", "curl/", "wget/", "python-requests", "headless"))


def _parse_float_arg(nome: str) -> float | None:
    """Lê um query param numérico opcional. Vazio/inválido/não-finito ->
    None -- nunca `or 0`, que confundiria "não informado" com "zero"."""
    valor = request.args.get(nome)
    if valor is None or valor == "":
        return None
    try:
        numero = float(valor)
    except ValueError:
        return None
    return numero if math.isfinite(numero) else None


def _parse_int_arg(nome: str, default: int) -> int:
    valor = request.args.get(nome)
    if valor is None or valor == "":
        return default
    try:
        return max(1, int(valor))
    except ValueError:
        return default


def _paginas_visiveis(pagina: int, total_paginas: int, janela: int = 2) -> list:
    """Números de página a mostrar na paginação: a atual +/- `janela`,
    sempre com a primeira e a última, e `None` marcando uma lacuna (vira
    reticências no template). Ex.: pagina=9, total=20 -> [1, None, 7, 8,
    9, 10, 11, None, 20]. Com poucas páginas, não cria lacuna nenhuma."""
    if total_paginas <= 1:
        return [1] if total_paginas == 1 else []
    nums = sorted(set(
        [1, total_paginas]
        + list(range(max(1, pagina - janela), min(total_paginas, pagina + janela) + 1))
    ))
    visiveis: list = []
    anterior = None
    for n in nums:
        if anterior is not None and n - anterior > 1:
            visiveis.append(None)
        visiveis.append(n)
        anterior = n
    return visiveis


def _destaques_comparar(itens: list, campo: str) -> "tuple[set, set]":
    """Nomes com o menor e o maior valor de `campo` entre os itens do
    /comparar -- conjuntos vazios com menos de 2 itens ou se todos
    empatarem (marcar um entre valores iguais seria arbitrário, não
    informativo). Puramente descritivo ("maior/menor valor desta
    linha"), nunca "melhor escolha" -- ver AGENTS.md."""
    valores = [(it.get("name"), it.get(campo)) for it in itens
               if it.get(campo) is not None]
    if len(valores) < 2:
        return set(), set()
    nums = [v for _, v in valores]
    if min(nums) == max(nums):
        return set(), set()
    minimo, maximo = min(nums), max(nums)
    return ({n for n, v in valores if v == minimo},
            {n for n, v in valores if v == maximo})


def _load_or_create_secret_key() -> bytes:
    """Chave de assinatura da sessão do Flask, gerada uma vez e persistida.

    Sem isto, toda troca de processo (ou um `app.secret_key` hardcoded no
    código) invalidaria sessões -- ou peor, usaria a mesma chave previsível
    em toda instalação. Gerada com `secrets.token_bytes` (criptográfico),
    gravada com `atomic_write_bytes` (mesma disciplina de escrita atômica
    de sempre).

    0o600 (achado de auditoria, 2026-11-22): `atomic_write_bytes` não
    restringe permissão -- sem isto, o arquivo ficava no umask padrão
    (normalmente legível por qualquer usuário local), e quem o lesse
    poderia forjar cookie de sessão de qualquer pessoa. `chmod` roda
    nos dois caminhos (recém-criado e já existente) pra corrigir
    sozinho uma instalação de antes desta mudança; falha de permissão
    (ex. sistema de arquivos que não suporta, Windows) não derruba o
    site -- a chave continua funcionando, só sem esse reforço."""
    if _SECRET_KEY_PATH.exists():
        chave = _SECRET_KEY_PATH.read_bytes()
    else:
        chave = secrets.token_bytes(32)
        atomic_write_bytes(_SECRET_KEY_PATH, chave)
    try:
        os.chmod(_SECRET_KEY_PATH, 0o600)
    except OSError:
        pass
    return chave


def _admin_required(view):
    """Nega como 404 (não 403/redirect) sem hash configurado ou sem
    sessão `admin` -- mesmo padrão de `auth.login_required`, mas sem
    redirecionar pro login: estas rotas não devem nem revelar que
    existem pra quem não é o dono (achado de auditoria da skill
    flask-python, 2026-11-05: o mesmo bloco de 2 linhas estava
    duplicado em `admin_logout`, `admin_testar_webhook`,
    `admin_backup_download` e `admin_log_bruto`).

    NÃO usar em `admin()`: ali, sem sessão (mas COM hash configurado)
    redireciona pro login em vez de 404 -- comportamento diferente de
    propósito, pra guiar o dono de volta ao login em vez de escondê-lo."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not _ADMIN_PASSWORD_HASH or not _admin_ativo():
            return render_template("404.html"), 404
        return view(*args, **kwargs)
    return wrapped


_ADMIN_SESSAO_MAX_S = 12 * 3600


def _admin_ativo() -> bool:
    """Sessão de admin com prazo próprio: o cookie do site dura 30 dias
    (login da Steam), o admin não. Guarda a hora do login; valor antigo
    (True, de antes do prazo) não vale mais."""
    quando = session.get("admin")
    if isinstance(quando, bool) or not isinstance(quando, (int, float)):
        return False
    return 0 <= time.time() - quando < _ADMIN_SESSAO_MAX_S


_PARAMS_RASTREIO = frozenset({"fbclid", "gclid", "msclkid", "dclid", "yclid", "mc_eid"})

# ── /avaliar: avaliador público de inventário (Fase 2) ──────────────────
#
# Sem login, sem cookie de identificação, sem salvar inventário no servidor.
# O usuário cola o link do inventário público da Steam (SteamID64 ou vanity URL).
# Cache em memória 5 min por SteamID. Rate limit por IP.

_STEAMID64_RE = re.compile(r"^7656119\d{10}$")
_VANITY_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?steamcommunity\.com/(id|profiles)/([^/?#\s]+)",
    re.IGNORECASE
)

# Cache simples em memória: {steamid: {"ts": float, "data": {...}}}
_AVALIAR_CACHE: dict = {}
_AVALIAR_CACHE_TTL_S = 300.0  # 5 min


def _interpretar_entrada(entrada: str) -> tuple[str | None, str | None]:
    """Lê o que a pessoa colou. Devolve ("steamid", SteamID64),
    ("nome", nome de /id/seu-nome) ou (None, None).

    Aceita o SteamID64 direto e o endereço do perfil ou do inventário,
    com número (/profiles/7656119...) ou com nome (/id/seu-nome), com ou
    sem /inventory no fim (11/12)."""
    if not entrada:
        return None, None
    entrada = entrada.strip()
    if _STEAMID64_RE.match(entrada):
        return "steamid", entrada
    m = _VANITY_URL_RE.match(entrada)
    if not m:
        return None, None
    tipo, valor = m.group(1).lower(), m.group(2)
    if tipo == "profiles":
        return ("steamid", valor) if _STEAMID64_RE.match(valor) else (None, None)
    return "nome", valor


def _extrair_steamid(entrada: str) -> str | None:
    """SteamID64 quando a entrada já o traz (sem resolver nome)."""
    tipo, valor = _interpretar_entrada(entrada)
    return valor if tipo == "steamid" else None


_MSG_ENTRADA_INVALIDA = (
    "Cole o link do inventário público da Steam (ex.: "
    "https://steamcommunity.com/id/seu-nome/inventory ou "
    "https://steamcommunity.com/profiles/76561198xxxxxxxxx/inventory) "
    "ou o SteamID64 (76561198...).")
_MSG_PERFIL_NAO_ENCONTRADO = (
    "Não achamos esse perfil na Steam. Confira o nome no endereço "
    "(steamcommunity.com/id/seu-nome) ou cole o link com o número.")
_MSG_NOME_SEM_RESOLVER = (
    "Não deu para converter o endereço com nome agora. Abra o seu perfil, "
    "vá em Inventário e copie o endereço com o número, ou cole só o "
    "SteamID64.")


def _steamid_da_entrada(entrada: str) -> tuple[str | None, str | None]:
    """(steamid, erro). Endereço com nome passa pelo ResolveVanityURL.

    Com a leitura bloqueada a resolução continua (11/12, pedido do
    usuário): só ela diz se o perfil existe, e um /id/ inválido recebe o
    erro de perfil não encontrado, não o aviso de bloqueio. Nome fora do
    formato da Steam responde sem chamada. Nada é guardado: o SteamID64
    resolvido segue para a avaliação e não é gravado em lugar nenhum."""
    tipo, valor = _interpretar_entrada(entrada)
    if tipo == "steamid":
        return valor, None
    if tipo != "nome":
        return None, _MSG_ENTRADA_INVALIDA
    resultado, steamid = perfil_steam.resolver(valor)
    if resultado == perfil_steam.OK and steamid:
        return steamid, None
    if resultado == perfil_steam.NAO_ENCONTRADO:
        return None, _MSG_PERFIL_NAO_ENCONTRADO
    return None, _MSG_NOME_SEM_RESOLVER


def _preco_do_dia_publico(positions: list[dict]) -> callable:
    """price_fn para portfolio.evaluate_portfolio: usa scan + catálogo.
    Igual a account._preco_do_dia mas sem user_portfolio/PriceCache legados."""
    scan = scan_store.load_last_scan()
    do_scan: dict = {}
    scan_ts = None
    if scan:
        scan_ts = scan.get("ts")
        for r in scan.get("results") or []:
            nome_r = r.get("name")
            preco_r = r.get("price")
            if nome_r and isinstance(preco_r, (int, float)):
                do_scan[nome_r] = float(preco_r)
    # catálogo para itens fora do scan
    from lodout.public_site import catalogo
    nomes = [p.get("name") for p in positions if p.get("name")]
    faltam = [n for n in nomes if n and n not in do_scan]
    do_catalogo = catalogo.precos(faltam) if faltam else {}

    def _preco(nome: str):
        if nome in do_scan:
            return do_scan[nome]
        return do_catalogo.get(nome)

    _preco._scan_ts = scan_ts
    _preco._do_scan = do_scan
    _preco._do_catalogo = do_catalogo
    return _preco


def _avaliar_inventario(steamid: str) -> dict:
    """Busca inventário público e avalia. Retorna dict com resultado ou erro."""
    from lodout import steam_api
    from lodout import portfolio as portfolio_mod

    # Rate limit da Steam (inventory) - usa o disjuntor do módulo
    if steam_api.em_cooldown("inventory"):
        return {"erro": "steam_rate_limited", "mensagem": "A Steam pediu pausa na leitura de inventários. Tente novamente em alguns minutos."}

    # Leitura pelo ponto único (11/12): log com origem e resultado, placar
    # do dia e o bloqueio compartilhado com o worker.
    status, itens = leituras_inventario.ler(steamid, "avaliar")

    if status == steam_api.INV_PRIVATE:
        return {"erro": "private", "mensagem": "Este inventário está privado. Na Steam: Perfil → Editar perfil → Privacidade → Inventário: Público."}
    if status == steam_api.INV_EMPTY:
        return {"erro": "empty", "mensagem": "O inventário não tem itens vendíveis no Mercado da Steam (Counter-Strike 2)."}
    if status == steam_api.INV_RATE_LIMITED:
        return {"erro": "steam_rate_limited", "mensagem": "A Steam não deixou ler o inventário agora. O Lodout tenta de novo sozinho de tempos em tempos; volte mais tarde."}
    if status == steam_api.INV_TIMEOUT:
        return {"erro": "steam_timeout", "mensagem": "A Steam não respondeu a tempo. Tente novamente em alguns minutos."}
    if status != steam_api.INV_OK or not itens:
        return {"erro": "error", "mensagem": "A Steam não respondeu agora. Tente novamente em alguns minutos."}

    # Converte para formato de posições (sem custo, source="steam")
    positions = []
    for it in itens:
        positions.append({
            "name": it["name"],
            "cost": None,
            "quantity": int(it.get("quantity") or 1),
            "source": "steam",
            "icon": it.get("icon"),
        })

    # Avalia com portfolio.evaluate_portfolio
    preco_fn = _preco_do_dia_publico(positions)
    avaliacao = portfolio_mod.evaluate_portfolio(positions, preco_fn)

    # Enriquece linhas com nota, ícone, rótulos
    scan = scan_store.load_last_scan()
    scan_by_name = {r["name"]: r for r in (scan.get("results") or [])} if scan else {}
    # Sem imagem na coleta nem no inventário: tenta o catálogo do Mercado
    # (leitura local, sem rede), como em /conta.
    sem_imagem = [r["name"] for r in avaliacao["rows"]
                  if not (scan_by_name.get(r["name"]) or {}).get("icon")
                  and not r.get("icon")]
    do_catalogo = (raridade.completar_com_catalogo({}, sem_imagem)
                   if sem_imagem else {})

    for row in avaliacao["rows"]:
        raw = scan_by_name.get(row["name"])
        row["score"] = raw.get("score") if raw else None
        row["has_score"] = row["score"] is not None
        row["price_fmt"] = fmt.brl(row.get("price"))
        row["valor_total_fmt"] = fmt.brl((row.get("price") or 0) * (row.get("quantity") or 1))
        row["name_fmt"] = localize_name(row["name"])
        # Imagem (12/12): até aqui o template montava /static/icone/<hash>,
        # que não existe (404) -- o ícone é servido pela rota /icone/<hash>.
        # Mesma montagem de /conta: coleta, senão catálogo, senão o hash que
        # o próprio inventário trouxe. Sem hash nenhum, fica o quadro vazio.
        base = dict(raw or do_catalogo.get(row["name"]) or {})
        if not base.get("icon"):
            base["icon"] = (row.get("icon")
                            or (do_catalogo.get(row["name"]) or {}).get("icon"))
        row.update(raridade.icone_raridade(base))
        # Rótulo "Dado limitado" ou "Sem nota no Lodout"
        if raw and recommendations.selo_do_dado(raw) == "limitado":
            row["aviso_dado"] = "Dado limitado"
        elif not raw:
            row["aviso_dado"] = "Sem nota no Lodout"
        else:
            row["aviso_dado"] = None

    # Do mais valioso ao mais barato; sem preço no fim (11/12).
    avaliacao["rows"].sort(key=lambda r: (
        r.get("price") is None,
        -((r.get("price") or 0) * (r.get("quantity") or 1)),
    ))

    # Totais
    t = avaliacao["totals"]
    total_bruto = t.get("market", 0.0)
    total_liquido = t.get("net_if_sold", 0.0)
    com_preco = sum(1 for r in avaliacao["rows"] if r.get("price") is not None)
    sem_preco = len(avaliacao["rows"]) - com_preco
    com_nota = sum(1 for r in avaliacao["rows"] if r.get("has_score"))
    sem_nota = len(avaliacao["rows"]) - com_nota

    return {
        "ok": True,
        "steamid": steamid,
        "positions": avaliacao["rows"],
        "totais": {
            "bruto_fmt": fmt.brl(total_bruto),
            "liquido_fmt": fmt.brl(total_liquido),
            "itens": len(avaliacao["rows"]),
            "com_preco": com_preco,
            "sem_preco": sem_preco,
            "com_nota": com_nota,
            "sem_nota": sem_nota,
        },
        "idade_precos": scan_store.idade_txt(preco_fn._scan_ts) if preco_fn._scan_ts else None,
    }


def _limpar_cache_avaliar(agora: "float | None" = None) -> None:
    """Apaga da memória toda avaliação com 5 min ou mais (11/12): antes a
    entrada vencida só deixava de ser usada e ficava no processo até ele
    reiniciar, o que não batia com a promessa de não guardar dados."""
    agora = time.time() if agora is None else agora
    for sid, entry in list(_AVALIAR_CACHE.items()):
        if agora - entry["ts"] >= _AVALIAR_CACHE_TTL_S:
            _AVALIAR_CACHE.pop(sid, None)


def _expirar_avaliacao(steamid: str, ts: float) -> None:
    """Chamado pelo timer: apaga a entrada se ainda for a mesma gravação."""
    entry = _AVALIAR_CACHE.get(steamid)
    if entry is not None and entry["ts"] == ts:
        _AVALIAR_CACHE.pop(steamid, None)


def _bloqueio_para_exibir() -> "dict | None":
    """Bloqueio da leitura de inventários com a data no idioma da visita."""
    b = leituras_inventario.bloqueio()
    if not b:
        return None
    dt = datetime.fromtimestamp(b["desde"], tz=fmt.FUSO_BR)
    return {
        "desde_txt": (dt.strftime("%b %d, %H:%M") if i18n.ingles()
                      else dt.strftime("%d/%m, %Hh%M")),
        "desde_iso": dt.isoformat(timespec="minutes"),
    }


def _avaliar_com_cache(steamid: str) -> dict:
    """Wrapper com cache em memória (5 min). Cada entrada é apagada aos
    5 min por um timer e, de garantia, a cada nova avaliação."""
    agora = time.time()
    _limpar_cache_avaliar(agora)
    entry = _AVALIAR_CACHE.get(steamid)
    if entry:
        return {"cached": True, **entry["data"]}
    resultado = _avaliar_inventario(steamid)
    if resultado.get("ok"):
        _AVALIAR_CACHE[steamid] = {"ts": agora, "data": resultado}
        timer = threading.Timer(_AVALIAR_CACHE_TTL_S, _expirar_avaliacao,
                                args=(steamid, agora))
        timer.daemon = True
        timer.start()
    return {"cached": False, **resultado}


def _a_cada_visita(filtro):
    """Filtro do Jinja que nunca é calculado na compilação do modelo."""
    @pass_context
    def novo(_contexto, *args, **kwargs):
        return filtro(*args, **kwargs)
    return novo


def create_app() -> Flask:
    app = Flask(
        __name__,
        static_folder=str(_STATIC_DIR),
        template_folder=str(_TEMPLATES_DIR),
    )
    app.config["JSON_AS_ASCII"] = False
    # Achado de auditoria (2026-10-24): sem isso, o CSS/favicon saiam com
    # "Cache-Control: no-cache" -- o navegador revalidava (ETag) em toda
    # visita em vez de usar o cache direto por um tempo. 1 ano agora que
    # `static_v()` (acima) faz cache-busting via `?v=<build>` -- sem o
    # cache-busting, 1 ano deixaria visitante com CSS/JS velho até expirar
    # mesmo depois de um deploy; com ele, é seguro ir longe (2026-10-25).
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 365 * 24 * 3600
    app.secret_key = _load_or_create_secret_key()
    _configurar_log_erros(app)
    app.register_blueprint(account_bp)
    app.register_blueprint(trades_bp)
    app.register_blueprint(watchlist_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(rewards_bp)

    # Em produção, um proxy (Render/Fly.io/nginx) termina o HTTPS e fala
    # com o gunicorn em texto puro -- sem isto, `request.url_root` (usado
    # pelo login Steam OpenID pra montar `realm`/`return_to`) reportaria
    # "http://" mesmo com o visitante em "https://", e a Steam devolveria
    # a um endereço que não bate com o que foi mandado. Inócuo localmente:
    # sem cabeçalho X-Forwarded-*, não muda nada.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Login da Steam dura 30 dias ou até "Sair" (revisão 2026-11-16; antes
    # acabava ao fechar o navegador). account.login_callback marca a sessão
    # como permanente; o admin tem limite próprio (_admin_ativo, 12 h).
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # Teto de corpo de requisição (256 KB): qualquer formulário ou POST JSON
    # do site ocupa poucos KB; limita abuso contra os 512 MB do container.
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
    # "Secure" exige HTTPS -- ligar sempre quebraria o dev local (http).
    # Produção seta LODOUT_PUBLIC_SITE_SECURE_COOKIES=1 (ver
    # lodout/public_site/README.md).
    app.config["SESSION_COOKIE_SECURE"] = (
        ambiente("PUBLIC_SITE_SECURE_COOKIES") == "1")

    @app.context_processor
    def _inject_versao():
        build = _build_id()

        def static_v(filename: str) -> str:
            """`url_for('static', ...)` + `?v=<build>` -- cache-busting pro
            `SEND_FILE_MAX_AGE_DEFAULT` de 1 ano (pedido, 2026-10-25): sem
            isso, aumentar o cache-control faria o navegador ficar com
            `style.css`/`app.js` velhos até expirar, mesmo depois de um
            deploy. Cada build/modificação muda o `?v=`, então o navegador sempre busca
            de novo quando o conteúdo de fato mudou."""
            filepath = Path(app.static_folder or "") / filename
            try:
                mtime = int(filepath.stat().st_mtime)
                v = f"{build}-{mtime}" if build else str(mtime)
            except OSError:
                v = build or "dev"
            return f"{url_for('static', filename=filename)}?v={v}"

        return {
            "versao": f"{__version__} ({build})" if build else __version__,
            "static_v": static_v,
            "fonte_do_sistema_apple": _fonte_do_sistema_apple(),
        }

    @app.context_processor
    def _inject_usuario():
        """`usuario` (nome/avatar) disponível em TODO template, não só
        nas rotas que já passavam explicitamente -- sem isto,
        `_conta_link.html` mostrava "Minha conta" genérico em vez do
        nome de verdade fora de `/conta` (2026-10-26). Uma rota que já
        passa `usuario=...` explicitamente (ex. `account.conta`) apenas
        sobrescreve este valor com o mesmo dado -- sem conflito."""
        steamid = session.get("steamid")
        if not steamid:
            return {}
        try:
            from lodout.public_site.watchlist_routes import contar_novidades
            novidades_favoritos = contar_novidades(steamid)
        except Exception:  # o menu nunca derruba a página
            logging.getLogger(__name__).warning(
                "contagem de novidades dos favoritos falhou", exc_info=True)
            novidades_favoritos = 0
        return {
            "usuario": user_store.get_user(steamid),
            "novidades_favoritos": novidades_favoritos,
            "avatar_local": profile_fetcher.caminho_avatar(steamid) is not None,
            "avatar_borda_classe": user_rewards.classe_borda_ativa(steamid),
        }

    @app.context_processor
    def _inject_visitas_no_rodape():
        """Expõe totais de visitas pro rodapé e templates globais.

        `visits.registrar()` já soma a visita na rota `/`, então o dado de
        hoje e total está sempre disponível para todos os templates sem
        que cada rota passe isso manualmente."""
        serie = visits.serie_por_dia()
        hoje = visits.dia_local()
        visitas_hoje = next((qtd for dia, qtd in serie if dia == hoje), 0)
        return {
            "visitas_total": visits.total(),
            "visitas_hoje": visitas_hoje,
            "online_agora": online.contar(),
        }

    @app.context_processor
    def _inject_frescor_no_rodape():
        """"Dados atualizados há 2 h" no rodapé de toda página. Só um
        stat do arquivo da coleta (nada de decodificar o JSON por
        página). "Dados" e não "Preços": o arquivo também é gravado
        pela rodada rápida do Top 20 (20 itens), então o horário vale
        para os dados como um todo, não para a coleta completa.
        Atrasada = mesmo critério do banner da home (2x o intervalo
        configurado)."""
        ts = scan_store.ts_ultima_gravacao()
        if ts is None:
            return {}
        intervalo_horas = float(ambiente("WORKER_INTERVAL_HORAS", _INTERVALO_HORAS_DEFAULT))
        return {
            "coleta_quando": scan_store.idade_txt(ts),
            "coleta_atrasada": (time.time() - ts) > intervalo_horas * 3600 * 2,
        }

    @app.context_processor
    def _inject_reserva():
        """Aviso da home e do Ranking quando a última coleta saiu pela
        reserva, sem a fila de encomendas (11/12). Cache de 60 s em
        `reserva.ativa()`: não lê o histórico a cada página."""
        estado = reserva.estado() or {}
        return {"coleta_na_reserva": reserva.ativa(),
                "coleta_estado": reserva.estado(),
                "coleta_parcial": estado.get("resultado") == "parcial",
                "coleta_dia": _dia_da_coleta(estado.get("ts")),
                "coleta_minimo_pct": round(100 * scan_store.PARCIAL_FRACAO)}

    @app.context_processor
    def _inject_legenda_raridade():
        """Lista fixa (7 raridades) disponível em todo template -- só a
        home e o Ranking usam hoje (popover perto da tabela), mas é
        global pra não precisar repassar manualmente se outra tela
        quiser o mesmo popover no futuro."""
        return {"legenda_raridade": raridade.legenda_raridade()}

    # Filtros Jinja: nota_classe/risco_nivel/risco_label -- centraliza a
    # classificação de nota e o rótulo de risco, repetida em 4 templates
    # até 2026-10-26 (index/item/comparar/ranking). Um filtro só precisa
    # ser registrado uma vez pra ficar disponível em todos os templates,
    # ao contrário de uma macro Jinja (que exige `{% import %}` em cada
    # arquivo).
    app.jinja_env.filters["icone_mini"] = _icone_mini
    app.jinja_env.filters["icone_3x"] = _icone_3x
    app.jinja_env.filters["icone_1x"] = _icone_1x
    app.jinja_env.filters["icone_grande"] = _icone_grande
    app.jinja_env.filters["nota_classe"] = _nota_classe
    app.jinja_env.filters["nota_rotulo"] = _nota_rotulo
    app.jinja_env.globals["nota_rotulo_html"] = _nota_rotulo_html
    app.jinja_env.globals["skins_da_coleta"] = _skins_da_coleta
    app.jinja_env.filters["raridade_curta"] = raridade.raridade_curta
    app.jinja_env.filters["raridade_titulo_exibido"] = raridade.raridade_titulo_exibido
    app.jinja_env.filters["raridade_basico"] = raridade.raridade_cinza_basico
    app.jinja_env.filters["ficha_da_caixa"] = _ficha_da_caixa
    app.jinja_env.filters["rotulo_caixa_partes"] = _rotulo_caixa_partes
    app.jinja_env.filters["nota_anel"] = _nota_anel
    app.jinja_env.filters["risco_nivel"] = _risco_nivel
    app.jinja_env.filters["risco_label"] = _risco_label
    app.jinja_env.filters["rotulo_caixa"] = _rotulo_caixa
    app.jinja_env.filters["rotulo_caixa_curto"] = _rotulo_caixa_curto
    app.jinja_env.filters["motivo_sem_pontos"] = _motivo_sem_pontos
    app.jinja_env.filters["motivo_pontos"] = _motivo_pontos
    app.jinja_env.filters["trad"] = i18n.traduzir
    app.jinja_env.filters["pontos_fmt"] = _pontos_fmt
    app.jinja_env.filters["milhar"] = _milhar
    app.jinja_env.filters["preco_mono"] = _preco_mono
    app.jinja_env.filters["motivo_fmt"] = _motivo_fmt
    app.jinja_env.filters["silhueta_img"] = _silhueta_img
    app.jinja_env.filters["formato_img"] = _formato_img
    app.jinja_env.globals["motivo_da_nota"] = _motivo_da_nota
    app.jinja_env.globals["selo_dado_visivel"] = _selo_dado_visivel
    # Globais (não só contexto): macros importadas sem `with context`,
    # como as de _hero_base.html, também traduzem.
    app.jinja_env.globals.update(t=i18n.t, tn=i18n.tn, th=i18n.th)
    app.jinja_env.filters["liquidez_label"] = _liquidez_label
    app.jinja_env.filters["titulo_sem_pipe_orfao"] = _titulo_sem_pipe_orfao
    app.jinja_env.filters["titulo_com_desgaste"] = _titulo_com_desgaste
    app.jinja_env.filters["id_html"] = _id_html
    app.jinja_env.filters["desgaste_nome"] = (
        lambda ingles: ingles if i18n.ingles() else dict(_ORDEM_DESGASTES).get(ingles, ingles))
    app.jinja_env.filters["nome_pt"] = localize_name
    app.jinja_env.filters["data_extenso"] = _data_extenso
    app.jinja_env.filters["reais"] = fmt.reais
    app.jinja_env.filters["brl"] = fmt.brl
    app.jinja_env.filters["pct1"] = fmt.pct
    app.jinja_env.filters["idade_ts"] = scan_store.idade_txt

    def _raridade_tu(nome_pt):
        from lodout.public_site import tradeup
        return tradeup.nome_raridade(nome_pt or "")
    app.jinja_env.filters["raridade_tu"] = _raridade_tu
    # O Jinja calcula na compilação o filtro sobre um valor fixo
    # ("{{ 120.0|reais }}") e guarda o texto: o idioma e a moeda de quem abriu
    # a página primeiro valiam para todo mundo (01/01/2027).
    for nome in ("trad", "milhar", "preco_mono", "motivo_fmt", "risco_label",
                 "liquidez_label", "titulo_com_desgaste", "desgaste_nome", "nome_pt",
                 "data_extenso", "reais", "brl", "pct1", "idade_ts",
                 "raridade_curta", "raridade_titulo_exibido", "raridade_tu"):
        app.jinja_env.filters[nome] = _a_cada_visita(app.jinja_env.filters[nome])
    app.jinja_env.globals["explicar_encomenda"] = encomenda.explicacao
    app.jinja_env.globals["simulacao_encomenda"] = encomenda.simulacao

    def _url_canonica() -> str:
        """Endereço oficial da página, escrito como no mapa do site e nos
        links. `request.base_url` deixava "|", "™" e "★" sem codificar, e o
        mesmo item tinha dois endereços (02/01/2027)."""
        return request.url_root.rstrip("/") + url_for(
            request.endpoint, **(request.view_args or {}))

    app.jinja_env.globals["url_canonica"] = _url_canonica
    app.jinja_env.globals["fonte_skinstrack_ativa"] = _fonte_skinstrack_ativa
    app.jinja_env.globals["fonte_precos"] = _fonte_precos

    @app.before_request
    def _marcar_inicio_latencia():
        g.inicio_ts = time.time()

    @app.before_request
    def _moeda_da_visita():
        """Troca de moeda (07/12): o cookie `pref_moeda` decide em que moeda
        `fmt.brl` MOSTRA os preços desta visita. Fica em reais: a conta
        (blueprints: o valor pago é digitado em reais), a API, a imagem de
        compartilhamento (cache público), feed, sitemap e admin, e qualquer
        moeda sem cotação válida."""
        g.moeda = "BRL"
        g.cotacao = None
        fmt.usar_moeda("BRL", 1.0)
        codigo = (request.cookies.get("pref_moeda") or "").upper()
        if codigo not in _MOEDAS_ESCOLHA or codigo == "BRL":
            return None
        if request.blueprint or (request.path.startswith(_ROTAS_SEMPRE_REAIS)
                                 and request.path not in _API_NA_ESCOLHA_DA_VISITA):
            return None
        if request.path in ("/trade-up", "/onde-vender-skins"):  # preço digitado em reais (12/12)
            return None
        cot = cotacoes.ler().get(codigo)
        if not cot:
            return None
        fmt.usar_moeda(codigo, cot["brl"])
        g.moeda = codigo
        g.cotacao = cot
        return None

    @app.teardown_request
    def _moeda_volta_a_real(_exc=None):
        fmt.usar_moeda("BRL", 1.0)

    @app.before_request
    def _idioma_da_visita():
        """Idioma (07/12): o cookie `pref_idioma` decide a língua do topo,
        do rodapé e das páginas já traduzidas (`i18n.PAGINAS_TRADUZIDAS`).
        API, imagem, feeds e admin ficam em português."""
        i18n.usar_idioma("pt")
        if (request.path.startswith(_ROTAS_SEMPRE_REAIS)
                and request.path not in _API_NA_ESCOLHA_DA_VISITA):
            return None
        if request.cookies.get("pref_idioma") == "en":
            i18n.usar_idioma("en")
        return None

    @app.teardown_request
    def _idioma_volta_ao_portugues(_exc=None):
        i18n.usar_idioma("pt")

    def _destino_seguro(voltar: "str | None") -> str:
        voltar = voltar or "/"
        # 01/01/2027 (auditoria): o navegador apaga TAB e quebra de linha do
        # endereço, e "/<TAB>/outro.site" virava "//outro.site" (outro site).
        if (not voltar.startswith("/") or voltar.startswith("//")
                or "\\" in voltar or len(voltar) > 600
                or any(ord(c) < 32 or ord(c) == 127 for c in voltar)):
            return "/"
        return voltar

    @app.route("/preferencias")
    def escolher_preferencias():
        """Grava idioma e/ou moeda (seletor do rodapé e do topo) e volta
        para a mesma página. GET de propósito: é só uma preferência de
        exibição (como `pref_ver`), sem dado da pessoa, e assim quem não
        entrou não ganha cookie de sessão por causa do seletor."""
        resp = redirect(_destino_seguro(request.args.get("voltar")), code=303)
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex"
        seguro = app.config["SESSION_COOKIE_SECURE"]
        codigo = (request.args.get("moeda") or "").upper()
        if codigo == "BRL":
            resp.delete_cookie("pref_moeda", samesite="Lax", secure=seguro)
        elif codigo in _MOEDAS_ESCOLHA:
            resp.set_cookie("pref_moeda", codigo, max_age=_COOKIE_MOEDA_S,
                            samesite="Lax", httponly=True, secure=seguro)
        # Português também fica gravado (07/12): é a escolha que tira a
        # sugestão "Lodout is also in English" de quem tem o navegador em
        # inglês (`_sugerir_ingles`).
        idioma = (request.args.get("idioma") or "").lower()
        if idioma in i18n.IDIOMAS:
            resp.set_cookie("pref_idioma", idioma, max_age=_COOKIE_MOEDA_S,
                            samesite="Lax", httponly=True, secure=seguro)
        return resp

    @app.route("/preferencias/moeda")
    def escolher_moeda():
        """Endereço da 1ª versão do seletor (só moeda)."""
        return escolher_preferencias()

    @app.context_processor
    def _inject_moeda():
        disponiveis = cotacoes.ler()
        escolhida = (request.cookies.get("pref_moeda") or "BRL").upper()
        # Nome da moeda; o código (BRL, USD, EUR) vai ao lado no menu do
        # topo (07/12, pedido do usuário: "R$ trocar para BRL").
        opcoes = [("BRL", i18n.t("Real"))]
        opcoes += [(c, i18n.t(r)) for c, r in (("USD", "Dólar"), ("EUR", "Euro"))
                   if c in disponiveis]
        ingles = i18n.ingles()
        traduzida = request.endpoint in i18n.PAGINAS_TRADUZIDAS
        return {
            "idioma": i18n.idioma_atual(),
            "idioma_opcoes": list(i18n.IDIOMAS.items()),
            "html_lang": "en" if ingles and traduzida else "pt-BR",
            # Página ainda em português com topo e rodapé em inglês.
            "lang_cromo": ' lang="en"' if ingles and not traduzida else "",
            "aviso_idioma": ingles and not traduzida,
            "sugerir_ingles": _sugerir_ingles(traduzida),
            "t": i18n.t, "tn": i18n.tn, "th": i18n.th,
            "moeda_atual": getattr(g, "moeda", "BRL"),
            "moeda_escolhida": escolhida if escolhida in dict(opcoes) else "BRL",
            "moeda_opcoes": opcoes,
            "moeda_cotacao": getattr(g, "cotacao", None),
            "voltar_pref": _voltar_sem_rastreio(),
        }

    def _sugerir_ingles(traduzida: bool) -> bool:
        """Sugere o inglês (07/12) a quem ainda não escolheu idioma e tem o
        navegador preferindo inglês a português (o primeiro dos dois no
        Accept-Language, que já vem ordenado pela preferência). Sem o
        cabeçalho (robôs de busca), nada muda na página."""
        if not traduzida or request.cookies.get("pref_idioma"):
            return False
        for valor, _q in request.accept_languages:
            base = valor.lower().split("-")[0]
            if base in ("pt", "en"):
                return base == "en"
        return False

    @app.after_request
    def _varia_com_idioma_do_navegador(resp):
        """A sugestão do inglês depende do Accept-Language: cache nenhum
        pode entregar a página de uma pessoa para outra."""
        if (resp.mimetype == "text/html" and request.endpoint in i18n.PAGINAS_TRADUZIDAS
                and not request.cookies.get("pref_idioma")):
            resp.vary.add("Accept-Language")
        return resp

    def _voltar_sem_rastreio() -> str:
        """Página atual para o seletor de idioma e moeda voltar, sem
        utm_*/fbclid/gclid: o link vai no HTML e o canonical da página
        ignora esses parâmetros (teste de 21/11)."""
        # Só a home e o Ranking guardam a consulta (filtros, página,
        # período); nas outras páginas a volta é o caminho (o /comparar
        # repetia no HTML nomes digitados no endereço).
        if request.endpoint not in ("index", "catalogo_page", "ranking_page"):
            return request.path
        # Cada valor com no máximo 120 caracteres, como a busca (teste de
        # limites do pacote B): o endereço não repete texto gigante.
        pares = [(k[:40], v[:120]) for k, v in request.args.items(multi=True)
                 if not (k.startswith("utm_") or k in _PARAMS_RASTREIO)][:20]
        if not pares:
            return request.path
        return request.path + "?" + urllib.parse.urlencode(pares)

    @app.before_request
    def _estatico_minificado():
        """style.css/app.js sem comentários (ver estaticos_minificados)."""
        if request.method not in ("GET", "HEAD") or not request.path.startswith("/static/"):
            return None
        nome = request.path[len("/static/"):]
        achado = estaticos_minificados.conteudo(Path(app.static_folder), nome)
        if achado is None:
            return None
        dados, etag = achado
        resp = Response(dados, mimetype=estaticos_minificados.ARQUIVOS[nome])
        cc = f"public, max-age={app.config['SEND_FILE_MAX_AGE_DEFAULT']}"
        if request.args.get("v"):
            cc += ", immutable"
        resp.headers["Cache-Control"] = cc
        resp.set_etag(etag)
        return resp.make_conditional(request)

    @app.after_request
    def _contar_pessoa(resp):
        """Pessoas únicas por mês (08/12, `visits.registrar_unico`): só
        página HTML aberta com sucesso, fora do admin; sem cookie e sem
        guardar IP."""
        if (request.method == "GET" and resp.status_code == 200
                and resp.mimetype == "text/html"
                and not request.path.startswith(("/admin", "/ir/"))):
            try:
                visits.registrar_unico(request.remote_addr,
                                       request.headers.get("User-Agent"))
            except Exception:  # pragma: no cover - contagem nunca derruba a página
                _logger.warning("contagem de pessoas falhou", exc_info=True)
        return resp

    @app.after_request
    def _registrar_latencia(resp):
        inicio = g.get("inicio_ts")
        if inicio is not None and request.endpoint:
            latencia.registrar(request.endpoint, (time.time() - inicio) * 1000)
        return resp

    @app.after_request
    def _sem_copia_com_login(resp):
        """Página vista com login não fica guardada no navegador: depois
        de "Sair", o botão Voltar mostraria a conta (valores pagos, lista)
        a quem usar o mesmo computador (revisão 2026-11-16). Só olha a
        sessão se o cookie existe, para não marcar toda visita anônima."""
        if ("Cache-Control" not in resp.headers and resp.mimetype == "text/html"
                and request.cookies.get(app.config["SESSION_COOKIE_NAME"])
                and (session.get("steamid") or _admin_ativo())):
            resp.headers["Cache-Control"] = "private, no-store"
        # HTML para usuários anônimos: não cachear, sempre revalidar
        elif resp.mimetype == "text/html" and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp

    @app.route("/")
    def index():
        # 30/12 (pedido do usuário): a lista de itens saiu da página inicial e
        # virou o Catálogo. Link antigo com busca, filtro ou página cai lá.
        if any(nome in request.args for nome in _PARAMS_DO_CATALOGO):
            alvo = url_for("catalogo_page")
            consulta = request.query_string.decode("utf-8", "replace")
            return redirect(f"{alvo}?{consulta}", code=302)
        return _pagina_de_itens(inicial=True)

    @app.route("/catalogo")
    def catalogo_page():
        """Lista de itens com abas, filtros, busca e páginas."""
        return _pagina_de_itens(inicial=False)

    def _pagina_de_itens(inicial: bool):
        # Server-Timing (2026-11-14): a home levava ~0,6 s a mais que as
        # outras páginas em produção e 6 ms localmente -- o custo está em
        # disco/IO do servidor. Cada etapa sai no cabeçalho (só durações,
        # nenhum dado) pra medir em vez de adivinhar.
        _t = [("", _relogio())]

        def _marca(nome: str) -> None:
            _t.append((nome, _relogio()))

        if inicial and request.method != "HEAD":
            visits.registrar()
        _marca("visitas")
        scan = scan_store.load_last_scan()
        if scan:
            notas_historico.registrar_snapshot_diario(scan)
        _marca("coleta")
        categoria = request.args.get("categoria") or None
        nota_min = _parse_float_arg("nota_min")
        preco_min = _parse_float_arg("preco_min")
        if preco_min is not None and preco_min < 0:
            preco_min = None
        preco_max = _parse_float_arg("preco_max")
        arma = (request.args.get("arma") or "").strip()[:60] or None
        busca = (request.args.get("q") or "").strip()[:120] or None
        liquidez_min = request.args.get("liquidez_min") or None
        if liquidez_min not in (None, *_LIQUIDEZ_ORDEM):
            liquidez_min = None
        exterior = request.args.get("exterior") or None
        if exterior not in _EXTERIORES:
            exterior = None
        raridade_sel = request.args.get("raridade") or None
        if raridade_sel not in raridade._RARIDADE_LABELS:
            raridade_sel = None
        versao = request.args.get("versao") or None
        if versao not in _VERSOES:
            versao = None
        filtros_steam = {"exterior": exterior, "raridade_sel": raridade_sel,
                         "versao": versao}
        # "ordenar" usa cookie de preferência: query param manda quando
        # presente, senão cai pro último escolhido (sem isso, re-ordenar
        # por preço não sobrevivia a uma nova visita).
        ordenar = (request.args.get("ordenar") if "ordenar" in request.args
                  else request.cookies.get("pref_ordenar")) or "nota"
        if ordenar not in ("nota", "preco"):
            ordenar = "nota"
        # Como mostrar a lista (revisão de direção visual 2026-11-08,
        # rodada 2): "vitrine" é a grade de cards com imagem grande;
        # "lista" é a tabela densa de sempre. Cookie guarda a escolha
        # (igual `pref_ordenar`) pra sobreviver a filtros e paginação --
        # sem isso, todo link interno voltaria pro modo padrão.
        ver = (request.args.get("ver") if "ver" in request.args
               else request.cookies.get("pref_ver")) or "vitrine"
        if ver not in ("vitrine", "lista"):
            ver = "vitrine"
        if inicial:  # as escolhas guardadas são da lista do Catálogo
            ordenar, ver = "nota", "vitrine"
        pagina = _parse_int_arg("pagina", 1)
        if busca:
            buscas.registrar(busca)

        base_candidatos = _base_guardada(scan)  # só leitura
        # Abas de categoria contam o que a pessoa VAI VER ao clicar: a
        # mesma lista filtrada (busca, nota, preço, liquidez), só sem a
        # categoria. Filtra uma vez só (sem formatar os ~270 itens fora da
        # página) e deriva a aba selecionada da própria lista.
        # Uma vaga por skin no ranking por nota (01/12): 4 desgastes da mesma
        # AK não são 4 recomendações. Com busca, ou filtrando um desgaste ou
        # uma versão (StatTrak/Souvenir), a pessoa está procurando variantes
        # de propósito -- aí a lista continua mostrando todas.
        dedup_ativo = (ordenar == "nota" and not busca
                       and not exterior and not versao and not arma)
        sem_filtros_scan = (
            ordenar == "nota" and nota_min is None and preco_min is None
            and preco_max is None and not busca and not liquidez_min
            and not arma and not any(filtros_steam.values())
        )
        if sem_filtros_scan:
            sem_categoria = _sem_categoria_padrao(scan, base_candidatos)
        else:
            sem_categoria = _candidatos_filtrados(
                scan, None, nota_min, preco_max, busca, ordenar, liquidez_min,
                com_historico=False, com_icone=False, formatar=False,
                base_candidatos=base_candidatos, dedup_skin=dedup_ativo,
                preco_min=preco_min, arma=arma,
                completos_primeiro=dedup_ativo,
                **filtros_steam)
        fonte_armas = sem_categoria if busca else base_candidatos
        armas_set = {
            w for w in (_extrair_arma(c.get("name") or "") for c in fonte_armas)
            if w
        }
        if arma:
            armas_set.add(arma)
        armas_opcoes = sorted(armas_set)
        def _eh_desconto_curto(c: dict) -> bool:
            if c.get("is_container"):
                return False
            if any(b.get("factor") == "desconto_curto" for b in (c.get("breakdown") or [])):
                return True
            zs = c.get("zscore")
            return (
                isinstance(zs, dict)
                and isinstance(zs.get("z"), (int, float))
                and zs["z"] <= -1.5
                and (c.get("volume") or 0) >= 20
            )

        desconto_sel = request.args.get("desconto") == "1"
        so_skins_sel = request.args.get("so_skins") == "1"
        desconto_curto_n = sum(1 for c in sem_categoria if _eh_desconto_curto(c))
        todos = ([c for c in sem_categoria if c.get("category") == categoria]
                 if categoria else sem_categoria)
        if so_skins_sel:
            todos = [c for c in todos if not _eh_container_home(c)]
        if desconto_sel:
            todos = [c for c in todos if _eh_desconto_curto(c)]
        if dedup_ativo and (categoria or so_skins_sel or desconto_sel):
            # As 20 vagas dos itens completos eram da lista inteira: numa parte
            # dela, as que sobravam saíam fora de ordem (82, 80, 78, 82...).
            # Agora são da lista à vista; com menos de 20 completos nela, vale
            # só a ordem da nota.
            pos_nota = {c["name"]: i for i, c in enumerate(base_candidatos)}
            todos = recommendations.completos_primeiro(
                sorted(todos, key=lambda c: pos_nota.get(c["name"], len(pos_nota))),
                vagas=_LIMIT_CANDIDATOS)
        total_geral = len(sem_categoria)
        # Itens coletados que a lista nunca mostra (risco alto de alta
        # artificial, descartados em `buy_candidates`). A linha de status
        # conta o scan inteiro; sem isto ela dizia 183 e a aba "Todas" 173,
        # sem explicar a diferença (2026-11-14).
        ocultos_risco = (len(scan["results"]) - len(base_candidatos)) if scan else 0
        contagem_abas: dict = {}
        for c in sem_categoria:
            if c.get("category"):
                contagem_abas[c["category"]] = contagem_abas.get(c["category"], 0) + 1
        # Catálogo amplo (plans/archive/catalogo-grande.md, fase 2): com
        # busca ou com os filtros "da Steam", a lista continua com os itens
        # que têm nota e depois traz o resto do mercado, "sem nota ainda".
        # Nota mínima e liquidez só existem nos itens com nota. Sem busca
        # nem filtro, a home fica igual (as notas de hoje). Só SQLite local.
        catalogo_completo = request.args.get("catalogo") == "1"
        filtros_extras_cat = bool(
            busca or exterior or raridade_sel or versao
            or preco_max is not None or preco_min is not None or arma
        )
        usa_catalogo = bool(
            categoria or catalogo_completo or filtros_extras_cat
        ) and nota_min is None and not liquidez_min and not desconto_sel and not so_skins_sel
        filtros_cat = {"busca": busca, "categoria": categoria,
                       "exterior": exterior, "raridade": raridade_sel,
                       "versao": versao, "preco_min": preco_min,
                       "preco_max": preco_max, "arma": arma}
        nomes_com_nota = ([r["name"] for r in scan["results"]]
                          if scan else [])
        total_cat = 0
        total_mercado_catalogo = 0
        if usa_catalogo:
            # Uma contagem só, por categoria (revisão 17/11: a busca contava
            # o catálogo duas vezes, 0,1-0,4 s): sem filtros extras usa o
            # cache leve por mtime do SQLite.
            por_categoria = (
                catalogo.contar_por_categoria(filtros_cat, nomes_com_nota)
                if filtros_extras_cat
                else _contagem_catalogo_total(nomes_com_nota)
            )
            total_cat = (por_categoria.get(categoria, 0) if categoria
                         else sum(por_categoria.values()))
            for cat, n in por_categoria.items():
                contagem_abas[cat] = contagem_abas.get(cat, 0) + n
                total_geral += n
        somente_catalogo: set[str] = set()
        if not usa_catalogo and nota_min is None and not liquidez_min and catalogo.tem_dados():
            por_cat_mercado = _contagem_catalogo_total(nomes_com_nota)
            total_mercado_catalogo = sum(por_cat_mercado.values())
            for cat, n in por_cat_mercado.items():
                if cat not in contagem_abas and n > 0:
                    contagem_abas[cat] = n
                    somente_catalogo.add(cat)
        total_itens = len(todos) + total_cat
        # Busca vazia por erro de digitação: "Você quis dizer" (29/11).
        sugestao_busca = None
        if busca and not total_itens:
            # Bloco 91 (04/12): conta o termo (anônimo, só a palavra) para
            # descobrir o que falta na busca em português; aparece no /admin.
            buscas.registrar_sem_resultado(busca)
            sugestao_busca = catalogo.sugerir_busca(busca, _palavras_da_coleta(scan))
        total_paginas = max(1, -(-total_itens // _PAGINA_TAMANHO))
        # Link antigo (?pagina=15 depois que a lista encolheu) ou digitado
        # à mão: mostra a última página que existe em vez de uma lista
        # vazia sem explicação.
        pagina = min(max(1, pagina), total_paginas)
        inicio = (pagina - 1) * _PAGINA_TAMANHO
        # A página inicial não mostra a lista: nada a formatar nem histórico a ler.
        candidatos_pagina = [] if inicial else todos[inicio:inicio + _PAGINA_TAMANHO]
        _enriquecer_formatacao(candidatos_pagina)
        itens_catalogo_pagina: list = []
        falta = _PAGINA_TAMANHO - len(candidatos_pagina)
        if usa_catalogo and falta > 0 and total_cat:
            # Com busca, o bloco do catálogo (os itens "sem nota ainda") vai por
            # relevância: o nome exato que a pessoa digitou vem antes dos itens
            # mais anunciados -- como nas sugestões (item #2 do plano). A ordem
            # por preço (escolha da pessoa) continua mandando.
            ordenar_cat = ("relevancia" if busca and ordenar == "nota"
                           else ordenar)
            nomes_excluir_consulta = (
                [r["name"] for r in (scan or {}).get("results") or []
                 if r.get("name") and r.get("category") == categoria]
                if categoria else nomes_com_nota
            )
            _total_ignorado, linhas = catalogo.consultar(
                filtros_cat, nomes_excluir_consulta, ordenar_cat, limite=falta,
                offset=max(0, inicio - len(todos)), contar=False)
            itens_catalogo_pagina = [_cartao_do_catalogo(r) for r in linhas]
            _enriquecer_buff163_lista(itens_catalogo_pagina)
        _marca("filtro")
        _enriquecer_com_historico(candidatos_pagina)
        _marca("historico")
        _enriquecer_com_icone(candidatos_pagina)
        _marca("icones")
        _por_lojas = _lojas_por_item(candidatos_pagina, scan)
        for _c in candidatos_pagina:
            _c["lojas"] = _por_lojas.get(_c.get("name") or "")
        intervalo_horas = float(ambiente("WORKER_INTERVAL_HORAS", _INTERVALO_HORAS_DEFAULT))
        # Banner de "dado pode estar desatualizado" -- pedido depois do
        # bloqueio real de 429 que durou horas (2026-10-25): sem isto, a
        # tabela mostra dado velho em silêncio, como se fosse de agora.
        # 2x o intervalo configurado é a margem (um ciclo atrasado não
        # é anormal; dois seguidos geralmente é bloqueio da Steam).
        scan_desatualizado = bool(
            scan and (time.time() - scan["ts"]) > intervalo_horas * 3600 * 2)
        # Resumo "o que mudou hoje" (item #19 da lista de melhorias) -- só
        # na visão principal (página 1, sem filtro algum): com filtro ou
        # paginação ativos, o item citado podia nem aparecer na lista
        # abaixo, confuso. Reaproveita o MESMO snapshot do Top 20 que o
        # Ranking já usa (_resumo_do_dia) -- sem inventar uma segunda
        # fonte de comparação histórica.
        sem_filtro_ativo = not (categoria or catalogo_completo or nota_min is not None
                                or preco_min is not None
                                or preco_max is not None or busca
                                or liquidez_min or exterior or raridade_sel
                                or versao or arma or desconto_sel or so_skins_sel)
        resumo_do_dia = None
        if inicial:
            snaps = ranking.load_snapshots()
            resumo_do_dia = _resumo_do_dia(snaps[-1] if snaps else None)
        _marca("ranking")
        # Hero "nota mais alta hoje" (revisão de direção visual
        # 2026-11-08) -- a home abria direto no formulário de filtro, sem
        # nenhum "rosto". Mesma condição de resumo_do_dia (só na visão
        # principal, sem filtro/busca, senão o item destacado podia nem
        # estar na lista abaixo) + ordenar == "nota": candidatos_pagina[0]
        # só é de fato "o maior nota" quando a ordenação é por nota.
        # Tom deliberadamente factual ("nota mais alta", não "melhor" ou
        # "destaque") -- é uma leitura do dado, não uma recomendação (ver
        # AGENTS.md, "não promete retorno").
        # 22/12 (pedido do dono): o destaque é sempre a SKIN de maior nota
        # da lista (a 1ª skin na mesma ordem), não o item geral, que pode ser
        # uma caixa. Sem skin com nota, sem destaque. Nada muda de ordem.
        destaque_hero = None
        if inicial and todos:
            skins_com_nota = [c for c in todos if _eh_skin_home(c)
                              and c.get("score") is not None]
            destaque_hero = skins_com_nota[0] if skins_com_nota else None
            if top_estavel.ligado() and skins_com_nota:
                # A lista vai pela média; o rótulo diz "maior nota hoje".
                destaque_hero = max(skins_com_nota, key=lambda c: c["score"])
            if destaque_hero is not None and all(
                    c is not destaque_hero for c in candidatos_pagina):
                _enriquecer_formatacao([destaque_hero])
                _enriquecer_com_icone([destaque_hero])
        # 26/12: o destaque é lido como cotação: preço, variação de 7 dias
        # (histórico guardado, sem rede; sem período coberto, não aparece).
        destaque_var_7d = (variacao.variacao_pct(_historico_do_item(destaque_hero["name"]), 7)
                           if destaque_hero is not None else None)
        # Página de entrada (22/12, pedido do dono): na visão principal a
        # home abre com as duas ferramentas e o Top 20 de hoje, antes do
        # catálogo. O Top 20 são os 20 primeiros da MESMA lista (mesma
        # ordem, nota e critério de /api/recommendations); só os que passam
        # da 1ª página ganham formatação e ícone, sem ler histórico.
        home_entrada = inicial
        top_hoje: list = []
        top_skins: list = []
        top_caixas: list = []
        mais_skins: list = []
        mercado_7d = _mercado_na_home() if home_entrada else None
        # 28/12 (ideia do dono: o Top 20 confundia): com altas e quedas de
        # dado recente, elas abrem a home e o Top 20 não aparece.
        if (home_entrada and not (mercado_7d and mercado_7d["listas"])
                and ordenar == "nota" and dedup_ativo
                and ver != "lista" and todos):
            top_hoje = todos[:_LIMIT_CANDIDATOS]
            # Top em dois grupos (22/12, pedido do dono: "não passar impressão
            # de site só de caixa"): os MESMOS 20, na mesma ordem e com a
            # posição real, separados em skins e caixas/cápsulas. Abaixo das
            # skins do Top, as próximas skins da lista (posição 21 em diante),
            # até somar `_TOP_SKINS_MIN`. Nota, ordem e critério não mudam.
            for pos, c in enumerate(top_hoje, start=1):
                (top_caixas if _eh_container_home(c) else top_skins).append((pos, c))
            falta = _TOP_SKINS_MIN - len(top_skins)
            if falta > 0:
                mais_skins = [(pos, c) for pos, c in
                              enumerate(todos[_LIMIT_CANDIDATOS:], start=_LIMIT_CANDIDATOS + 1)
                              if not _eh_container_home(c)][:falta]
            na_pagina = {id(c) for c in candidatos_pagina}
            extras = [c for c in top_hoje + [c for _p, c in mais_skins]
                      if id(c) not in na_pagina]
            if extras:
                _enriquecer_formatacao(extras)
                _enriquecer_com_icone(extras)
        resp = make_response(render_template(
            "index.html",
            candidatos=candidatos_pagina,
            destaque_hero=destaque_hero,
            destaque_var_7d=destaque_var_7d,
            mercado_7d=mercado_7d,
            caixa_home=_caixa_do_dia(scan) if home_entrada and scan else None,
            top_hoje=top_hoje,
            top_skins=top_skins,
            top_pela_media=bool(top_hoje) and top_estavel.ordenar(
                [], (scan or {}).get("results") or [], (scan or {}).get("ts")) is not None,
            top_caixas=top_caixas,
            mais_skins=mais_skins,
            home_entrada=home_entrada,
            inicial=inicial,
            scan=scan,
            resumo_do_dia=resumo_do_dia,
            idade=scan_store.idade_txt(scan["ts"]) if scan else None,
            proximo_scan=(scan_store.proxima_txt(scan["ts"], intervalo_horas)
                         if scan else None),
            proximo_scan_extenso=(
                _proximo_scan_extenso(
                    scan_store.proxima_txt(scan["ts"], intervalo_horas))
                if scan else None),
            scan_desatualizado=scan_desatualizado,
            # Coleta atrasada: o destaque diz de que dia é a nota (escolha do
            # usuário, 29/11: "manter e datar").
            destaque_dia=(fmt.dia_mes_br(scan["ts"]) if scan and scan_desatualizado else None),
            sugestao_busca=sugestao_busca,
            # A faixa de atraso já aparece; o rodapé não repete (28/11).
            aviso_atraso_na_pagina=bool(scan and scan_desatualizado),
            ocultos_risco=ocultos_risco,
            frescor=_frescor_coleta(scan, intervalo_horas),
            categorias=sorted(set(scan_targets.SCAN_BY_CATEGORY.keys())
                              | set(contagem_abas.keys())),
            **_abas_categoria(sorted(set(scan_targets.SCAN_BY_CATEGORY.keys())
                                     | set(contagem_abas.keys())),
                              contagem_abas, categoria,
                              somente_catalogo=somente_catalogo),
            contagem_categorias=_contagem_por_categoria(scan),
            contagem_abas=contagem_abas,
            filtro_alem_da_categoria=bool(
                nota_min is not None or preco_min is not None
                or preco_max is not None or busca
                or liquidez_min or exterior or raridade_sel or versao
                or arma or desconto_sel or so_skins_sel),
            desconto_sel=desconto_sel,
            so_skins_sel=so_skins_sel,
            desconto_curto_n=desconto_curto_n,
            exterior_sel=exterior,
            raridade_filtro_sel=raridade_sel,
            versao_sel=versao,
            exterior_opcoes={k: v[1] for k, v in _EXTERIORES.items()},
            raridade_opcoes=raridade._RARIDADE_LABELS,
            versao_opcoes=_VERSOES,
            # O filtro de Versão só aparece quando há itens StatTrak™/
            # Souvenir para filtrar: na coleta com nota (checado antes em
            # memória para não abrir SQLite à toa) ou no catálogo.
            mostrar_versao=bool(versao) or any(
                _versao_do_item(r.get("name") or "") != "normal"
                for r in (scan or {}).get("results") or []
            ) or catalogo.tem_dados(),
            total_acompanhados=len(scan["results"]) if scan else 0,
            total_geral=total_geral,
            # 22/12: sem catálogo na conta, a 1ª aba só conta itens com nota
            # e se chama "Com nota"; com categoria, busca ou filtro da Steam
            # ela soma o catálogo (itens só com preço) e segue "Todas".
            categoria_sel=categoria,
            nota_min_sel=nota_min,
            preco_min_sel=preco_min,
            preco_max_sel=preco_max,
            arma_sel=arma,
            armas_opcoes=armas_opcoes,
            liquidez_min_sel=liquidez_min,
            liquidez_opcoes=_LIQUIDEZ_ORDEM,
            busca_sel=busca,
            paginas_da_busca=(_paginas_da_busca(scan, busca)
                              if busca and pagina == 1 and not inicial else []),
            ordenar_sel=ordenar,
            ver_sel=ver,
            pagina=pagina,
            primeiro_item=inicio + 1,
            ultimo_item=inicio + len(candidatos_pagina) + len(itens_catalogo_pagina),
            tem_proxima_pagina=total_itens > inicio + _PAGINA_TAMANHO,
            tem_pagina_anterior=pagina > 1,
            total_candidatos=total_itens,
            itens_catalogo=itens_catalogo_pagina,
            total_com_nota=len(todos),
            total_catalogo=total_cat,
            catalogo_sel=catalogo_completo,
            total_mercado_catalogo=total_mercado_catalogo,
            total_paginas=total_paginas,
            paginas_visiveis=_paginas_visiveis(pagina, total_paginas),
        ))
        _UM_ANO_S = 365 * 24 * 3600
        if "ordenar" in request.args:
            # `secure` segue a mesma config do cookie de sessão -- fixo
            # em True quebraria o dev local (http); achado 2026-11-01:
            # esse cookie não tinha a flag nenhuma, inconsistente com
            # SESSION_COOKIE_SECURE.
            resp.set_cookie("pref_ordenar", ordenar, max_age=_UM_ANO_S,
                            samesite="Lax",
                            secure=app.config["SESSION_COOKIE_SECURE"])
        if "ver" in request.args:
            resp.set_cookie("pref_ver", ver, max_age=_UM_ANO_S,
                            samesite="Lax",
                            secure=app.config["SESSION_COOKIE_SECURE"])
        _marca("pagina")
        resp.headers["Server-Timing"] = ", ".join(
            f"{nome};dur={(fim - ini) * 1000:.1f}"
            for (_, ini), (nome, fim) in zip(_t, _t[1:]))
        return resp

    @app.route("/item/<name>")
    def item_detail(name: str):
        """Página por item -- permalink compartilhável. Enxuta desde 21/11
        (pedido do usuário): resumo, simulador e motivos da nota, sem
        gráficos nem listas extras. Sem chamada à Steam: os mesmos dados já
        calculados em `_candidatos_filtrados`, filtrados pelo nome.

        `com_historico=False` (2026-10-27): esta rota nunca usou
        `tendencia`/`sparkline` dos ~150 candidatos. Mesmo bug que o `index()` já teve
        corrigido em 2026-10-26 (ler histórico de TODOS os candidatos
        quando só um é exibido), que não tinha se propagado pra cá."""
        scan = scan_store.load_last_scan()
        item = _candidato_por_nome(scan, name)
        if item is None:
            # Item do catálogo amplo, sem nota ainda (catalogo-grande.md,
            # fase 2): página simples com preço do dia e a conta da revenda.
            # Item que tem nota mas está fora da lista (risco alto de alta
            # artificial) não vira "sem nota ainda": continua como antes.
            no_scan = next((r for r in (scan or {}).get("results") or []
                            if r.get("name") == name), None)
            linha = catalogo.item(name)
            if no_scan is not None:
                # 12/12 (AK-47 | Frontside Misty FT): item com alerta de
                # alta rápida demais sai da lista com nota, mas a busca
                # rápida do topo e as sugestões mostram a coleta inteira, e
                # a página respondia "Não achamos esse item". Agora abre a
                # página simples com o preço, sem a nota e dizendo por quê.
                linha = _linha_de_item_oculto(no_scan, linha, scan)
            if linha is None or linha.get("preco") is None:
                # Nome errado ou link antigo (revisão 17/11): diz qual item
                # não achou, deixa o nome na busca e sugere parecidos.
                parecidos = [] if no_scan else [
                    _cartao_do_catalogo(r) for r in catalogo.parecidos(name)
                    if r.get("nome") != name]
                return render_template(
                    "404.html", item_procurado=name[:120],
                    item_procurado_fmt=localize_name(name)[:120],
                    parecidos=parecidos), 404
            item_cat = _cartao_do_catalogo(linha)
            item_cat["alerta_alta"] = no_scan is not None
            na_conta = _na_sua_conta(name)
            return _resposta_item(render_template(
                "item_catalogo.html", item=item_cat,
                skin_endereco=_endereco_da_skin(name),
                sem_anuncio=item_cat["sem_anuncio"],
                variacao_txt=_variacao_do_catalogo(name),
                preco_empate=fmt.reais(portfolio.break_even_price(item_cat["price"])),
                encomenda_sugestao=encomenda.sugestao(
                    item_cat.get("price"), {"maior": item_cat.get("encomenda_brl")},
                    encomenda.precos_recentes(name)),
                fila_encomenda=({"maior": item_cat["encomenda_brl"]}
                                if item_cat.get("encomenda_brl") else None),
                taxa_steam_pct=round(portfolio.STEAM_FEE * 100),
                na_conta=na_conta,
                parceiros_compra=_parceiros_com_preco(name),
                ref_buff163=_referencia_buff163(name, item_cat.get("price"))), na_conta)
        # Página enxuta (21/11, pedido do usuário): sem gráficos, parecidos,
        # outras versões e histórico no ranking. Ícone só deste item.
        if scan:
            notas_historico.registrar_snapshot_diario(scan)
        if not _eh_bot_ou_prefetch():
            visits.registrar_item_aberto(name)
        _enriquecer_com_icone([item])
        hist = _historico_do_item(name)
        preco_max_hist_fmt = _preco_maximo_historico_fmt(item, hist)
        periodo_arg = request.args.get("periodo", "30")
        periodo_hist = int(periodo_arg) if periodo_arg in ("7", "30", "90") else 30
        hist_pontos = notas_historico.historico_combinado(
            name, dias=periodo_hist, price_hist=hist)
        # Dias cuja nota veio de coleta pela reserva (20/12): marcados no
        # gráfico; o valor da nota não muda. Mesma marca do Ranking.
        _reserva_ts = reserva.tempos()
        for _p in hist_pontos:
            _p["reserva"] = bool(_p.get("score") is not None
                                 and reserva.foi_reserva(_p.get("score_ts"), _reserva_ts))
        n_dias_reserva = sum(1 for _p in hist_pontos if _p["reserva"])
        precos_h = [p["price"] for p in hist_pontos if p.get("price") is not None]
        notas_h = [p["score"] for p in hist_pontos if p.get("score") is not None]
        preco_var_pct = None
        if len(precos_h) >= 2 and precos_h[0] > 0:
            preco_var_pct = round(((precos_h[-1] - precos_h[0]) / precos_h[0]) * 100.0, 1)
        nota_delta = (notas_h[-1] - notas_h[0]) if len(notas_h) >= 2 else None
        extremos = variacao.extremos(hist_pontos, periodo_hist, visto_em=item.get("coletado_em"))
        hist_resumo = {
            "n_pontos": len(hist_pontos),
            # 29/12: o dia do menor e do maior preço, na barra do preço.
            "preco_min_dia": _dia_curto(extremos["min_dia"]) if extremos else None,
            "preco_max_dia": _dia_curto(extremos["max_dia"]) if extremos else None,
            "preco_desde": _dia_curto(extremos["desde"]) if extremos and extremos["desde"] else None,
            "n_precos": extremos["n"] if extremos else 0,
            "n_notas": len(notas_h),
            "preco_min_fmt": fmt.brl(min(precos_h)) if precos_h else None,
            "preco_max_fmt": fmt.brl(max(precos_h)) if precos_h else None,
            "preco_var_pct": preco_var_pct,
            "faixa_x": _posicao_na_faixa(item.get("price"), precos_h),
            # Quanto o maior preço passa do menor, em %: abaixo de 5%, as
            # perguntas do item dizem "variou pouco" (29/12).
            "faixa_pct": ((max(precos_h) / min(precos_h) - 1) * 100
                          if precos_h and min(precos_h) > 0 else 0.0),
            "nota_min": min(notas_h) if notas_h else None,
            "nota_max": max(notas_h) if notas_h else None,
            "nota_delta": nota_delta,
            "dias_sem_coleta": sum(len(f) for _, f in charts.lacunas_de_coleta(hist_pontos)),
        }
        # 26/12: variação de cada período, no botão dele e junto do preço.
        variacoes = {d: variacao.variacao_pct(hist, d) for d in (7, 30, 90)}
        _args_grafico = dict(
            price_formatter=fmt.brl,
            rotulo_preco=i18n.t("Preço"),
            rotulo_nota=i18n.t("Nota"),
            rotulo_sem_coleta=i18n.t("Sem coleta"),
            rotulo_reserva=i18n.t("Nota sem a fila de encomendas"),
            aria_label=i18n.t(
                "Histórico de preço e nota de {nome} nos últimos {dias} dias",
                nome=item["name_fmt"], dias=periodo_hist,
            ),
        )
        # A calha do eixo é medida para o maior texto que o CSS dá ao
        # gráfico largo (12 unidades, de 901 a 1099 px de tela; D4, 22/12).
        grafico_duplo_svg = charts.dual_history_chart_svg(hist_pontos, height=270, fonte_eixo=12.0, **_args_grafico)
        # Celular (13/12): o desenho de 640 encolhia para ~110 px de altura a
        # 390 px, com o texto do eixo do tamanho de um título. A versão
        # compacta tem a proporção da tela do celular, 3 datas e texto na
        # escala real; o CSS mostra uma ou outra pela largura.
        grafico_duplo_compacto = charts.dual_history_chart_svg(
            hist_pontos, width=360, height=230, rotulos_x=3, fonte_eixo=11.0,
            css_class="grafico-duplo grafico-duplo-compacto",
            id_grad="grad-duplo-preco-compacto", **_args_grafico,
        ) if grafico_duplo_svg else ""
        na_conta = _na_sua_conta(name)
        fila_encomenda = next((r.get("encomenda") for r in (scan or {}).get("results") or []
                               if r.get("name") == name), None)
        outros_desgastes = _outros_desgastes_da_skin(scan, name)
        tabela_desgastes = _tabela_desgastes(scan, name)
        url_comparar_desgastes = _url_comparar_desgastes(outros_desgastes, name)
        if url_comparar_desgastes:
            similares_comparar, url_comparar_similares = [], None
        else:
            similares_comparar, url_comparar_similares = _similares_para_comparar(scan, item)
        return _resposta_item(render_template(
            "item.html",
            item=item,
            periodo_hist=periodo_hist,
            grafico_duplo_svg=grafico_duplo_svg,
            grafico_duplo_compacto=grafico_duplo_compacto,
            n_dias_reserva=n_dias_reserva,
            hist_resumo=hist_resumo,
            variacoes=variacoes,
            faixa_desgaste=variacao.faixa_de_desgaste(name),
            caixa_conteudo=caixa_conteudo.conteudo(name),
            preco_max_hist_fmt=preco_max_hist_fmt,
            outros_desgastes=outros_desgastes,
            desgastes_extremos=_desgastes_extremos(outros_desgastes),
            tabela_desgastes=tabela_desgastes,
            skin_endereco=_endereco_da_skin(name),
            itens_parecidos=_itens_parecidos(scan, item),
            origem=_origem_com_links(scan, name),
            vendas_por_dia=_vendas_por_dia(name),
            url_comparar_desgastes=url_comparar_desgastes,
            similares_comparar=similares_comparar,
            url_comparar_similares=url_comparar_similares,
            na_conta=na_conta,
            tempo_aposentadoria=_tempo_desde_aposentadoria(item.get("case_retired_at")),
            saiu_em="/".join(reversed((item.get("case_retired_at") or "").split("-"))),
            eventos_jogo=_eventos_do_jogo(set(), so_do_item=name),
            itens_da_caixa=cases.skins_in_case(item.get("case")),
            # "Para revender sem prejuízo" (2026-11-15): quem entra no site
            # compra pensando em vender mais caro depois, e muito iniciante
            # não sabe que a Steam fica com ~15% de cada venda. Mesma conta
            # da carteira (portfolio.break_even_price).
            preco_empate=(fmt.reais(portfolio.break_even_price(item["price"]))
                          if item.get("price") else None),
            sobra_hoje=(fmt.reais(encomenda.liquido(item["price"])).replace(" ", "\u00a0")
                        if item.get("price") else None),
            # Em reais, como a sobra e o empate (29/12, perguntas do item).
            preco_reais_txt=fmt.reais(item["price"]) if item.get("price") else None,
            preco_empate_encomenda=(
                fmt.reais(portfolio.break_even_price(fila_encomenda["maior"]))
                if (isinstance(fila_encomenda, dict)
                    and isinstance(fila_encomenda.get("maior"), (int, float))
                    and fila_encomenda["maior"] > 0
                    and item.get("price")
                    and fila_encomenda["maior"] < item["price"])
                else None
            ),
            # A mesma sugestão do Ranking, pelo histórico do item (28/12).
            encomenda_sugestao=encomenda.sugestao(
                item.get("price"), fila_encomenda, encomenda.precos_recentes(name)),
            # O simulador compara a oferta com a maior encomenda real (sem
            # isto, a sugestão de +R$ 0,01 aparecia como "empatado no topo").
            fila_encomenda=fila_encomenda,
            negociacao=_negociacao_do_dia(item, fila_encomenda),
            taxa_steam_pct=round(portfolio.STEAM_FEE * 100),
            # Preço mais recente DESTE item específico -- cada item do
            # scan é coletado em instantes diferentes dentro do ciclo de
            # ~25min (ver scan_engine.run_full_scan), então isto é mais
            # preciso que a idade do scan como um todo.
            # Pelo Skinstrack (30/11) a hora certa é a do dado (quando a
            # fonte pegou o preço na Steam, algumas horas antes), não a do
            # ciclo que o gravou no histórico.
            preco_coletado_txt=_idade_do_preco(item, hist),
            texto_compartilhar=_texto_para_compartilhar(
                item, request.url_root + "item/" + urllib.parse.quote(name, safe=""), item.get("coletado_em") or (scan or {}).get("ts"),
                bool(_sem_anuncio(item.get("supply"), None))),
            # JSON-LD (bloco 80): oferta só com preço de até 36 h.
            preco_fresco=_preco_fresco(item, scan),
            sem_anuncio=_sem_anuncio(
                item.get("supply"), item.get("coletado_em") or (scan or {}).get("ts")),
            parceiros_compra=_parceiros_com_preco(name),
            ref_buff163=_referencia_buff163(name, item.get("price")),
        ), na_conta)

    @app.route("/ir/<slug>", methods=["GET", "POST"])
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def ir_parceiro(slug: str):
        """Redireciona para uma loja parceira ativa e conta o clique de forma
        anônima. Allowlist fechada em `afiliados.PARCEIROS`: slug desconhecido
        ou sem código configurado responde 404 (sem open redirect).

        Só o clique com cara de pessoa segue direto
        (`afiliados.clique_de_pessoa`, 28/12). O resto vê a página com o
        botão, que envia um POST: ninguém fica sem saída, e o robô que só
        abre links para ali. O POST não pode redirecionar para fora (CSP
        `form-action 'self'`), então ele responde uma página que abre a loja."""
        item_name = request.args.get("item", "")
        destino = afiliados.destino_parceiro(slug, item_name, request.args.get("pagina", ""))
        if destino is None:
            return render_template("404.html"), 404
        pelo_botao = (request.method == "POST" and request.headers.get(
            "Sec-Fetch-Site", "same-origin") == "same-origin")
        if pelo_botao or (request.method == "GET"
                          and afiliados.clique_de_pessoa(request.headers)):
            afiliados.registrar_clique(slug, item_name, pelo_botao=pelo_botao)
            resp = (make_response(render_template(
                        "ir_loja.html", loja=afiliados.nome_da_loja(slug), destino=destino))
                    if pelo_botao else redirect(destino, code=302))
        else:
            if request.method == "GET":
                afiliados.registrar_barrado()
            resp = make_response(render_template(
                "ir_loja.html", loja=afiliados.nome_da_loja(slug), destino=None))
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    def _na_sua_conta(name: str):
        """"Na sua conta" na página do item (só com login)."""
        from lodout.public_site import account as _conta
        try:
            return _conta.resumo_na_conta(session.get("steamid"), name)
        except Exception:
            _logger.warning("resumo da conta no item falhou", exc_info=True)
            return None

    def _resposta_item(html: str, na_conta):
        """Com dados da conta na página, a resposta é só desta pessoa:
        nada de cache compartilhado."""
        resp = make_response(html)
        if na_conta:
            resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.route("/og/item.png")
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def og_item():
        """Imagem de prévia (1200x630) do item, pra quando o link dele é
        compartilhado. Só dado já guardado: o ícone sai do cache local
        (nunca busca no CDN da Steam aqui) e a imagem fica em cache em
        disco até nota/preço mudarem. Nome fora da lista do site: 404."""
        nome = request.args.get("nome") or ""
        scan = scan_store.load_last_scan()
        item = _candidato_por_nome(scan, nome)
        if item is None:
            return "", 404
        icone = None
        hash_icone = item.get("icon")
        if hash_icone:
            # Só disco (v4, ou gerado do v3 guardado): a prévia nunca
            # depende do CDN da Steam.
            for tamanho in (384, icon_cache.TAMANHO_PADRAO):
                icone = icon_cache.ler_local(hash_icone, tamanho)
                if icone:
                    break
        dados = og_cards.cartao_item_em_cache(
            item.get("name_fmt") or nome, item.get("score"),
            item.get("price_fmt") or "",
            raridade.raridade_suffix(item) or None, icone,
            [m for m in (item.get("reasons") or []) if isinstance(m, str)][:3],
            _dia_do_preco(item.get("coletado_em") or (scan or {}).get("ts")))
        resp = Response(dados, mimetype="image/png")
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/avaliar", methods=["GET", "POST"])
    @rate_limit.rate_limited(10, 60.0)  # 10 req/min por IP
    def avaliar():
        """Avaliador público de inventário Steam."""
        erro = None
        resultado = None
        entrada_usuario = ""

        if request.method == "POST":
            entrada_usuario = (request.form.get("steam_input") or "").strip()
            steamid, erro = _steamid_da_entrada(entrada_usuario)
            if steamid:
                resultado = _avaliar_com_cache(steamid)
                if not resultado.get("ok"):
                    erro = resultado.get("mensagem", "Erro ao avaliar inventário.")

        # Exemplo de resultado (pedido 11/12): mostra o que a pessoa vai
        # ver antes de colar o link. Valores fixos e marcados como
        # exemplo; o líquido passa pela mesma conta da taxa da Steam.
        exemplo_bruto = 1240.50
        exemplo = {
            "itens": 37,
            "com_nota": 21,
            "bruto_fmt": fmt.brl(exemplo_bruto),
            "liquido_fmt": fmt.brl(portfolio.net_proceeds(exemplo_bruto)),
        }
        # Bloqueio da leitura (11/12): estado compartilhado com o worker,
        # avisado antes de a pessoa colar o link. Lido depois do POST para
        # já refletir o resultado desta tentativa.
        bloqueio = _bloqueio_para_exibir()
        return render_template(
            "avaliar.html",
            erro=erro,
            resultado=resultado,
            entrada_usuario=entrada_usuario,
            taxa_steam_pct=round(portfolio.STEAM_FEE * 100),
            exemplo=exemplo,
            bloqueio=bloqueio,
        )

    @app.route("/comparar")
    def comparar():
        """Até 3 itens lado a lado -- resolve `?nomes=A,B,C`, aceita
        `?adicionar=Item` direto da página (redirecionando pra URL
        canônica compartilhável) e oferece sugestões do último scan.

        `com_historico=False` + `_enriquecer_com_historico` só nos até 3
        itens exibidos (2026-10-27): `comparar.html` usa `tendencia`
        (não `sparkline`), mas só dos itens comparados."""
        scan = scan_store.load_last_scan()
        resultados = (scan.get("results") or []) if scan else []
        nomes: list[str] = []
        for n in (request.args.get("nomes") or "").split(","):
            n_limpo = n.strip()
            if n_limpo and n_limpo not in nomes:
                nomes.append(n_limpo)
            if len(nomes) >= 3:
                break

        erro_adicionar = None
        adicionar = (request.args.get("adicionar") or "").strip()
        if adicionar and len(nomes) < 3:
            alvo_low = adicionar.lower()
            achado = None
            for r in resultados:
                r_nome = r.get("name") or ""
                if not r_nome:
                    continue
                if r_nome.lower() == alvo_low or localize_name(r_nome).lower() == alvo_low:
                    achado = r_nome
                    break
            if achado is None:
                # Fallback por substring única ou primeira correspondência
                for r in resultados:
                    r_nome = r.get("name") or ""
                    if not r_nome:
                        continue
                    if alvo_low in r_nome.lower() or alvo_low in localize_name(r_nome).lower():
                        achado = r_nome
                        break
            if achado:
                if achado not in nomes:
                    nomes.append(achado)
                return redirect(url_for("comparar", nomes=",".join(nomes)))
            erro_adicionar = "Item não encontrado entre os itens com nota da última coleta."

        itens = []
        if scan and nomes:
            nomes_set = set(nomes)
            alvos = [r for r in resultados if r.get("name") in nomes_set]
            base = (recommendations.buy_candidates(
                alvos, owned_names=set(), limit=len(alvos) or 1)
                if alvos else [])
            por_nome = {
                c["name"]: _formatar_candidato(
                    dict(c), com_icone=False, com_historico=False)
                for c in base
            }
            itens = [por_nome[n] for n in nomes if n in por_nome]
        _enriquecer_com_historico(itens)
        _enriquecer_com_icone(itens)
        por_nome_raw = {r.get("name"): r for r in resultados if r.get("name")}
        melhores_lojas = _melhor_desconto_por_item(itens, minimo_pct=1.0)
        for it in itens:
            raw_r = por_nome_raw.get(it["name"]) or {}
            it["preco_empate_fmt"] = (
                fmt.reais(portfolio.break_even_price(it["price"]))
                if it.get("price") else None
            )
            sug_enc = encomenda.sugestao(it.get("price"), raw_r.get("encomenda"),
                                         encomenda.precos_recentes(it["name"]))
            it["encomenda_sug"] = sug_enc
            it["encomenda_empate_fmt"] = (
                fmt.reais(portfolio.break_even_price(sug_enc["valor"]))
                if isinstance(sug_enc, dict) and sug_enc.get("valor") else None
            )
            ref_buff = _referencia_buff163(it["name"], it.get("price"))
            it["ref_buff163"] = ref_buff
            it["_buff_premio"] = (
                ref_buff["steam_premio_pct"]
                if ref_buff and ref_buff.get("steam_premio_pct") is not None
                else None
            )
            ml = melhores_lojas.get(it["name"])
            it["melhor_loja"] = ml
            it["_desconto_loja"] = ml["desconto_pct"] if ml else None
            if ml and it.get("price") and ml.get("preco_reais"):
                it["melhor_loja_calc_url"] = url_for(
                    "calculadora_page",
                    steam=f"{float(it['price']):.2f}",
                    loja=f"{float(ml['preco_reais']):.2f}",
                    item=it["name"],
                )
            else:
                it["melhor_loja_calc_url"] = None

        menor_preco, _ = _destaques_comparar(itens, "price")
        _, maior_nota = _destaques_comparar(itens, "score")
        menor_premio_buff, _ = _destaques_comparar(itens, "_buff_premio")
        _, maior_desconto_loja = _destaques_comparar(itens, "_desconto_loja")
        for it in itens:
            it["preco_destaque"] = it.get("name") in menor_preco
            it["nota_destaque"] = it.get("name") in maior_nota
            it["buff_destaque"] = it.get("name") in menor_premio_buff
            it["loja_destaque"] = it.get("name") in maior_desconto_loja
        tem_buff163 = any(it.get("ref_buff163") for it in itens)
        tem_melhor_loja = any(it.get("melhor_loja") for it in itens)

        nomes_escolhidos = [it["name"] for it in itens]
        nomes_escolhidos_set = set(nomes_escolhidos)
        opcoes_comparar = []
        if len(itens) < 3 and resultados:
            vistos_op: set[str] = set()
            for r in resultados:
                rn = r.get("name") or ""
                if not rn or rn in nomes_escolhidos_set or rn in vistos_op:
                    continue
                vistos_op.add(rn)
                opcoes_comparar.append({
                    "name": rn,
                    "name_fmt": localize_name(rn),
                })
            opcoes_comparar.sort(key=lambda x: x["name_fmt"].lower())

        prontas = _comparacoes_prontas(scan) if not itens and resultados else []

        # Idade da coleta na frase do topo (auditoria 29/11: dizia só "da
        # última coleta", sem quando).
        return render_template(
            "comparar.html",
            itens=itens,
            tem_buff163=tem_buff163,
            tem_melhor_loja=tem_melhor_loja,
            nomes_atuais=nomes_escolhidos,
            opcoes_comparar=opcoes_comparar,
            prontas=prontas,
            erro_adicionar=erro_adicionar,
            idade_coleta=scan_store.idade_txt(scan["ts"]) if scan and scan.get("ts") else None,
            parceiros_compra=afiliados.com_busca_por_item(),
        )

    @app.route("/api/recommendations")
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def api_recommendations():
        scan = scan_store.load_last_scan()
        candidatos = _candidatos_filtrados(
            scan, com_historico=False, com_icone=False, formatar=False,
            dedup_skin=True, completos_primeiro=True)[:_LIMIT_CANDIDATOS]
        _enriquecer_formatacao(candidatos)
        _enriquecer_com_historico(candidatos)
        _enriquecer_com_icone(candidatos)
        resp = jsonify({
            "api_version": 1,
            "ultimo_scan": {
                "categoria": scan["category"] if scan else None,
                "ts": scan["ts"] if scan else None,
            },
            "candidatos": [_item_para_api(c) for c in candidatos],
        })
        # O dado só muda quando um ciclo do worker termina (até 6h) --
        # cache curto evita reprocessar `_candidatos_filtrados` (passa
        # por `recommendations.buy_candidates` + localize_name por item)
        # a cada poll de quem consome a API programaticamente.
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.route("/healthz")
    def healthz():
        return jsonify({"ok": True})

    @app.route("/readyz")
    def readyz():
        """Diferente de `/healthz` (só "o processo está de pé"): confere
        se dá pra abrir o banco de contas (quando existe) sem exceção --
        pensado pro orquestrador saber se pode receber tráfego de
        verdade, não só se o container iniciou. `scan_store` nunca
        levanta exceção por design (ver `load_last_scan`), então só o
        banco é checado de fato."""
        motivos = []
        for rotulo, caminho_db in (
            ("banco", db_backup._DB_PATH),
            ("notas", notas_historico._caminho()),
        ):
            if caminho_db.exists():
                conn = None
                try:
                    conn = sqlite3.connect(str(caminho_db), timeout=3.0)
                    conn.execute("PRAGMA busy_timeout=3000")
                    # Força ler o cabeçalho/schema de verdade -- "SELECT 1"
                    # não toca em nenhuma página do arquivo, então um banco
                    # corrompido passava como "pronto" (achado escrevendo o
                    # teste, 2026-10-25).
                    conn.execute("SELECT count(*) FROM sqlite_master")
                except sqlite3.Error as e:
                    motivos.append(f"{rotulo}: {e}")
                finally:
                    if conn is not None:
                        conn.close()
        # 22/12: logo depois de subir, espera o 1º aquecimento da home e do
        # Ranking (com teto, ver `aquecimento.TETO_S`), para o teste
        # pós-deploy não abrir a home junto com o aquecimento.
        if not aquecimento.pronto():
            motivos.append("aquecendo a página inicial e o Ranking")
        if motivos:
            return jsonify({"ready": False, "motivos": motivos}), 503
        return jsonify({"ready": True})


    @app.route("/pricing")
    @app.route("/como-funciona")
    @app.route("/simulador")
    def _redirects_legado():
        """URLs antigas/externas: redireciona para destinos atuais."""
        destino = {
            "/pricing": url_for("metodo"),
            "/como-funciona": url_for("metodo"),
            "/simulador": url_for("index"),
        }.get(request.path, url_for("index"))
        return redirect(destino, code=301)

    @app.route("/api/health")
    def api_health():
        """Saúde pública e enxuta (05/12, pedido do usuário: "temos que nos
        proteger"): o site está no ar, a idade da última coleta e o teste
        da nota (público por decisão dele). Os bastidores da coleta (fonte,
        créditos, catálogo, rodadas, backups) ficam em /admin/saude.
        `ok`, `scan` e `intervalo_horas_configurado` são lidos pelo
        health-check externo (scripts/check_site_health.py)."""
        resp = jsonify(saude_publica())
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/admin/saude")
    @_admin_required
    def admin_saude():
        """O /api/health completo de antes de 05/12, só para o dono."""
        resp = jsonify(saude_completa())
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex"
        return resp

    @app.route("/icone/<hash_icone>.webp")
    def icone_cache(hash_icone: str):
        """Ícone servido do próprio domínio (ver `icon_cache.py`) --
        cache em disco, só busca do CDN da Steam na primeira vez que
        aquele hash aparece (reencodando PNG/JPEG pra WebP, preservando
        transparência). Nunca 500: cache miss + rede fora
        vira redirect pro CDN direto, nunca erro pro visitante.

        `?tam=` (2026-11-08) escolhe entre os tamanhos de
        `icon_cache.TAMANHOS_PERMITIDOS` -- valor fora da lista (ou
        ausente) cai no padrão de 192px, nunca erro. Alimenta o
        `srcset` 2x que os templates já declaram (ver `icon_url_2x`).

        Rate limit (2026-10-27): sem login, cache miss grava arquivo
        novo em disco pra QUALQUER hash -- sem isto, um script batendo
        com hash diferente a cada chamada enche o disco sem fim (ver
        rate_limit.ICON_MAX_HITS). Desde 24/12 só a imagem que ainda NÃO
        está guardada conta: o limite valia para todas, três páginas
        seguidas passavam de 120 por minuto e o 429 deixava a página sem
        imagem nenhuma. Acima do limite, vai direto para a Steam."""
        tamanho = _parse_int_arg("tam", icon_cache.TAMANHO_PADRAO)
        if tamanho not in icon_cache.TAMANHOS_PERMITIDOS:
            tamanho = icon_cache.TAMANHO_PADRAO
        hash_limpo = icon_cache._sanitizar(hash_icone)
        if not hash_limpo:
            return "", 404
        dados = icon_cache.guardado(hash_limpo, tamanho)
        if dados is None and rate_limit.allow(
                f"icone_novo:{request.remote_addr or 'desconhecido'}",
                rate_limit.ICON_MAX_HITS, rate_limit.ICON_WINDOW_S):
            dados = icon_cache.obter(hash_limpo, tamanho)
        if dados is None:
            resp = redirect(
                _ICON_CDN_URL_2X.format(hash=hash_limpo, tamanho=tamanho))
            resp.headers["Cache-Control"] = "no-store"
            return resp
        resp = Response(dados, mimetype="image/webp")
        resp.headers["Cache-Control"] = "public, max-age=2592000, immutable"
        return resp

    @app.route("/offline")
    def offline():
        """Página mostrada pelo service worker quando o app abre sem
        internet (28/11). Fica guardada no aparelho; não tem preço nem
        nota, só o aviso."""
        resp = make_response(render_template("offline.html"))
        resp.headers["X-Robots-Tag"] = "noindex"
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/sw.js")
    def service_worker():
        """Fora de `/static/` de propósito: um service worker só
        controla (scope) o diretório onde é servido, a menos que o
        servidor mande `Service-Worker-Allowed` -- rota própria na raiz
        é mais simples que configurar esse header por cima do
        `/static/` do Flask."""
        resp = send_from_directory(_STATIC_DIR, "sw.js", max_age=0)
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["Service-Worker-Allowed"] = "/"
        return resp

    # Verificação de propriedade do Google Search Console (método
    # "Arquivo HTML", propriedade https://lodout.com/). O Google pede que
    # o arquivo continue no ar depois de verificado. O conteúdo é o padrão
    # fixo do Google: "google-site-verification: <nome do arquivo>".
    @app.route(f"/{_GOOGLE_VERIFICACAO}.html")
    def google_verificacao():
        return Response(
            f"google-site-verification: {_GOOGLE_VERIFICACAO}.html",
            mimetype="text/html")

    @app.route("/api/sugestoes")
    @rate_limit.rate_limited(rate_limit.SUGESTAO_MAX_HITS, rate_limit.SUGESTAO_WINDOW_S)
    def sugestoes_de_nome():
        """Nomes exatos do Mercado enquanto a pessoa digita (formulários de
        Watchlist, Trades e "Adicionar um item à mão", pedido 17/11), em
        português ou inglês, com o preço de hoje. Só o banco local: o
        catálogo e a última coleta; nunca a Steam."""
        q = (request.args.get("q") or "").strip()[:80]
        if len(q) < 2 or not catalogo._termos_busca_or(q):
            return jsonify([])
        scan = scan_store.load_last_scan() or {}

        def buscar(q: str) -> list:
            grupos_busca = _compilar_busca(q)
            candidatos: list = []
            vistos: set = set()
            for r in scan.get("results") or []:
                nome = r.get("name") or ""
                if not nome or nome in vistos:
                    continue
                nome_pt = localize_name(nome)
                if _busca_bate_compilada(
                        _texto_busca(_nome_para_busca(nome, nome_pt)),
                        grupos_busca):
                    score = r.get("score")
                    tem_score = isinstance(score, (int, float))
                    candidatos.append((
                        catalogo.relevancia_busca(nome, nome_pt, q),
                        0 if tem_score else 1,
                        -float(score) if tem_score else 1.0,
                        0,
                        nome.lower(),
                        "scan",
                        nome,
                        nome_pt,
                        r,
                    ))
                    vistos.add(nome)
            _total, linhas = catalogo.consultar(
                {"busca": q}, list(vistos), ordenar="relevancia",
                limite=24, contar=False,
            )
            for linha in linhas:
                nome_cat = linha["nome"]
                if not nome_cat or nome_cat in vistos:
                    continue
                vistos.add(nome_cat)
                nome_pt_cat = localize_name(nome_cat)
                a_venda = int(linha.get("a_venda") or 0)
                candidatos.append((
                    catalogo.relevancia_busca(nome_cat, nome_pt_cat, q),
                    1,
                    1.0,
                    -a_venda,
                    nome_cat.lower(),
                    "catalogo",
                    nome_cat,
                    nome_pt_cat,
                    linha,
                ))
            candidatos.sort(key=lambda c: c[:5])
            out = []
            for _rk, _ts, _sc, _av, _nl, origem, nome, nome_pt, dado in candidatos[:8]:
                if origem == "scan":
                    preco_num = dado.get("price") if isinstance(dado.get("price"), (int, float)) else None
                    h = dado.get("icon")
                    score = dado.get("score")
                    rar_cls = _raridade_classe(dado)
                else:
                    preco_num = dado.get("preco")
                    h = dado.get("icon")
                    score = int(dado["nota"]) if dado.get("nota") is not None else None
                    rar_cls = f"raridade-{dado['raridade']}" if dado.get("raridade") else ""
                out.append({
                    "nome": nome,
                    "nome_pt": nome_pt,
                    "preco": preco_num,
                    "preco_fmt": fmt.brl(preco_num) if preco_num is not None else None,
                    "score": score,
                    "icon_url": url_for("icone_cache", hash_icone=h, v=3) if h else None,
                    "raridade_classe": rar_cls,
                    "formato_img": _formato_img(nome), "silhueta_img": _silhueta_img(nome),
                    "url": url_for("item_detail", name=nome),
                })
            return out

        out = buscar(q)
        # 01/01/2027: a busca rápida (e não os formulários da conta, que pedem
        # o nome exato do item) mostra antes a página única da skin.
        paginas = _paginas_da_busca(scan, q) if request.args.get("paginas") == "1" else []
        if not out and not paginas:
            # Erro de digitação ("asimov"): tenta a palavra mais parecida
            # dos nomes que o site conhece (auditoria 29/11).
            corrigida = catalogo.sugerir_busca(q, _palavras_da_coleta(scan))
            if corrigida:
                out = buscar(corrigida)
                if request.args.get("paginas") == "1":
                    paginas = _paginas_da_busca(scan, corrigida)
        resp = jsonify([{
            "nome": p["name"], "nome_pt": p["name"], "pagina": True,
            "sub": i18n.t("Todos os desgastes"), "preco": None, "score": None,
            "preco_fmt": p["preco_txt"], "icon_url": p.get("icon_url"),
            "raridade_classe": p["raridade_classe"],
            "formato_img": _formato_img(p["name"]), "silhueta_img": _silhueta_img(p["name"]),
            "url": url_for("skin_page", endereco=p["endereco"]),
        } for p in paginas] + out)
        resp.headers["Cache-Control"] = "private, max-age=300"
        return resp

    @app.route("/api/online", methods=["POST"])
    @rate_limit.rate_limited(rate_limit.ONLINE_MAX_HITS, rate_limit.ONLINE_WINDOW_S)
    def online_agora():
        """"Estou aqui" de uma aba aberta (static/online.js, pedido do
        usuário 17/11): guarda só um código aleatório da aba e a hora, e
        devolve quantas abas estão no site agora. Sem sessão nem CSRF: não
        mexe em dado de ninguém."""
        dados = request.get_json(silent=True) or {}
        codigo = dados.get("id") if isinstance(dados, dict) else None
        if not online.id_valido(codigo):
            return jsonify({"erro": "código inválido"}), 400
        try:
            online.marcar(codigo)
        except Exception:
            _logger.warning("registro de quem está no site falhou", exc_info=True)
        return jsonify({"agora": online.contar()})

    @app.route("/api/visita", methods=["POST"])
    @rate_limit.rate_limited(rate_limit.ONLINE_MAX_HITS, rate_limit.ONLINE_WINDOW_S)
    def registrar_visita_api():
        """Contagem de pessoas com cookie (28/12, `visits.registrar_pessoa`).
        `{}` conta; `{"contar": false}` recusa; `{"contar": true}` volta a
        contar. Só JSON do próprio site (outro site não consegue enviar JSON
        sem CORS). O número não volta na resposta: só o /admin vê."""
        dados = request.get_json(silent=True)
        if (not isinstance(dados, dict)
                or request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
            return jsonify({"erro": "pedido inválido"}), 400
        atual = request.cookies.get(visits.COOKIE_VISITA)
        escolha = dados.get("contar")
        novo = None
        if escolha is False:
            novo = visits.VISITA_RECUSADA
        elif atual == visits.VISITA_RECUSADA and escolha is not True:
            pass
        elif not (_admin_ativo() or visits.eh_robo(request.headers.get("User-Agent"))):
            if not visits.visita_valida(atual):
                atual = novo = visits.nova_visita()
            visits.registrar_pessoa(atual)
        resp = jsonify({"ok": True})
        resp.headers["Cache-Control"] = "no-store"
        if novo:
            resp.set_cookie(visits.COOKIE_VISITA, novo, max_age=visits.COOKIE_VISITA_S,
                            samesite="Lax", httponly=True,
                            secure=app.config["SESSION_COOKIE_SECURE"])
        return resp

    @app.route("/api/retorno", methods=["POST"])
    @rate_limit.rate_limited(rate_limit.ONLINE_MAX_HITS, rate_limit.ONLINE_WINDOW_S)
    def registrar_retorno_api():
        """Conta retorno anônimo em até 7 dias (Fase 0). Sem cookie, sem IP,
        sem identificador pessoal: o navegador só envia no máximo 1x/dia."""
        visits.registrar_retorno_7d()
        return jsonify({"ok": True})

    @app.route("/api/resumo-itens", methods=["GET"])
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def resumo_itens_api():
        """Resumo enxuto de preço (R$) e nota para alertas locais do navegador.
        Lê apenas do último scan salvo em disco (zero chamada à Steam)."""
        brutos = []
        for bloco in request.args.getlist("nomes"):
            brutos.extend(bloco.split(","))
        for bloco in request.args.getlist("nome"):
            brutos.append(bloco)
        nomes = []
        vistos = set()
        for n in brutos:
            n_limpo = n.strip()
            if n_limpo and n_limpo not in vistos:
                vistos.add(n_limpo)
                nomes.append(n_limpo)
            if len(nomes) >= 50:
                break
        scan = scan_store.load_last_scan() or {}
        indice = {
            r.get("name"): r for r in (scan.get("results") or [])
            if isinstance(r, dict) and r.get("name")
        }
        itens = {}
        for nome in nomes:
            r = indice.get(nome)
            if not r:
                continue
            preco = r.get("price")
            itens[nome] = {
                "price": float(preco) if preco is not None else None,
                "price_fmt": fmt.brl(preco) if preco is not None else None,
                "score": int(r["score"]) if r.get("score") is not None else None,
                "name_fmt": localize_name(nome),
            }
        resp = jsonify({"ts": scan.get("ts"), "itens": itens})
        resp.headers["Cache-Control"] = "public, max-age=120"
        return resp

    @app.route("/favicon.ico")
    def favicon_ico():
        """Navegadores antigos, leitores de feed e alguns apps pedem o
        ícone neste endereço fixo, sem ler o <link rel="icon"> (revisão
        17/11: dava "página não encontrada"). Vai o .ico com 16, 32 e 48 px."""
        resp = send_from_directory(_STATIC_DIR, "favicon.ico",
                                   mimetype="image/x-icon")
        resp.cache_control.public = True
        resp.cache_control.max_age = 86400
        return resp

    @app.route("/robots.txt")
    def robots():
        # Disallow /admin em defesa de profundidade (2026-10-25) -- o token
        # já nega sem ele (ver rota `admin` abaixo), isto só evita que um
        # crawler sequer tente a URL ou a indexe se alguém linkar por engano.
        texto = (
            "User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /ir\n"
            # O do catálogo antes: o principal fica por último (bloco 76).
            f"Sitemap: {request.url_root}sitemap-catalogo.xml\n"
            f"Sitemap: {request.url_root}sitemap.xml\n")
        resp = Response(texto, mimetype="text/plain")
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/api/csp-report", methods=["POST"])
    @rate_limit.rate_limited(
        rate_limit.CSP_REPORT_MAX_HITS, rate_limit.CSP_REPORT_WINDOW_S)
    def csp_report():
        """Endpoint de `report-uri` do CSP (Caddyfile) -- sem isto, uma
        violação de política só aparecia se um visitante abrisse o
        DevTools e reclamasse. Registrado como erro (mesmo pipeline do
        `/admin`) pra aparecer nos "Últimos erros" sem precisar de SSH.
        Sem CSRF/sessão: é o navegador que posta isto sozinho, nunca um
        formulário."""
        try:
            corpo = request.get_data(as_text=True)[:2000]
            app.logger.error("CSP violation: %s", corpo)
        except Exception:
            pass
        return "", 204

    @app.route("/mercado")
    def mercado_page():
        """Como os preços andaram: índice, categorias, altas e quedas. Só lê
        o resumo já calculado (`mercado.atualizar`)."""
        dados = mercado.resumo()
        periodos = [p for p in mercado.PERIODOS
                    if dados and str(p) in dados["periodos"]]
        if not periodos:
            return render_template("mercado.html", dados=None)
        try:
            dias = int(request.args.get("dias", ""))
        except ValueError:
            dias = 0
        if dias not in periodos:
            dias = 7 if 7 in periodos else periodos[0]
        p = dados["periodos"][str(dias)]
        # Categorias numa aba à parte, que também filtra as listas (31/12).
        categorias = [c for c in p["categorias"] if "altas" in c]
        escolhida = next((c for c in categorias
                          if c["nome"] == request.args.get("categoria")), None)
        if categorias and not escolhida and request.args.get("ver") == "categorias":
            escolhida = categorias[0]
        aba = escolhida is not None
        # Filtro de preço só na aba Geral (01/01/2027): a da categoria já filtra.
        faixas = p.get("faixas") or {}
        preco = request.args.get("preco") if not aba else None
        preco = preco if preco in faixas else None
        fonte = escolhida or faixas.get(preco) or p
        metas = catalogo.metadados([i["name"] for i in fonte["altas"] + fonte["quedas"]])
        listas = []
        for chave in ("altas", "quedas"):
            itens = [{**i, "icon": (metas.get(i["name"]) or {}).get("icon"),
                      "price": i["preco"]} for i in fonte[chave]]
            _enriquecer_formatacao(itens)
            _enriquecer_com_icone(itens)
            listas.append((chave, itens))
        return render_template(
            "mercado.html", dados=dados, periodo=p, dias=dias,
            periodos=periodos, listas=listas, tom=mercado.tom,
            categorias=categorias, escolhida=(escolhida or {}).get("nome"), aba=aba,
            faixas=faixas, preco=preco,
            dia_txt=_dia_do_mercado, atrasado=not mercado.recente(dados))

    @app.route("/guias")
    def guias_index():
        """Hub de guias vivos em pt-BR (e EN) com contagens reais do último scan."""
        scan = scan_store.load_last_scan()
        def montar():
            candidatos = _candidatos_filtrados(
                scan, com_historico=False, com_icone=False, formatar=False,
                dedup_skin=True,
            ) if scan else []
            lista = []
            descontos_lojas = _melhor_desconto_por_item(candidatos, minimo_pct=5.0)
            perto_buff = _itens_perto_da_buff163(candidatos, limite=50)
            ja_mostrados: "set[str]" = set()
            for g in guias.GUIAS:
                if g.slug == "mais-baratos-fora-da-steam":
                    itens_g = [c for c in candidatos if c["name"] in descontos_lojas]
                    itens_g.sort(key=lambda c: -descontos_lojas[c["name"]]["desconto_pct"])
                elif g.slug == "perto-da-buff163":
                    itens_g = perto_buff
                else:
                    itens_g = guias.filtrar_itens(g.slug, candidatos, limite=50)
                total_g = len(itens_g)
                amostra = _amostra_do_guia(itens_g, ja_mostrados)
                lista.append({
                    "amostra": amostra,
                    "slug": g.slug,
                    "titulo": g.titulo,
                    "descricao": g.descricao,
                    "total": total_g,
                    "link_filtro": g.link_filtro,
                })
            total_caixas = sum(1 for c in candidatos if c.get("category") == "Caixas")
            total_capsulas = sum(
                1 for c in candidatos
                if c.get("category") in ("Cápsulas", "Cápsulas de autógrafo")
            )
            return lista, total_caixas, total_capsulas

        lista, total_caixas, total_capsulas = _lista_pronta("guias", scan, montar)
        return render_template(
            "guias.html",
            guias_lista=lista,
            total_caixas=total_caixas,
            total_capsulas=total_capsulas,
            idade=scan_store.idade_txt(scan["ts"]) if scan else None,
        )

    @app.route("/guias/<slug>")
    def guia_detalhe(slug: str):
        """Página SEO de lista curada viva a partir do último scan."""
        guia = guias.GUIAS_POR_SLUG.get(slug)
        if guia is None:
            return render_template("404.html"), 404
        scan = scan_store.load_last_scan()
        candidatos = _candidatos_filtrados(
            scan, com_historico=False, com_icone=False, formatar=False,
            dedup_skin=True,
        ) if scan else []
        if slug == "mais-baratos-fora-da-steam":
            descontos_lojas = _melhor_desconto_por_item(candidatos, minimo_pct=5.0)
            itens = []
            for c in candidatos:
                info = descontos_lojas.get(c.get("name") or "")
                if info:
                    copia = dict(c)
                    copia["melhor_loja"] = {
                        **info,
                        "url_ir": url_for("ir_parceiro", slug=info["slug"], item=c["name"]),
                        "url_calc": url_for(
                            "calculadora_page",
                            steam=f"{float(c['price']):.2f}",
                            loja=f"{float(info['preco_reais']):.2f}",
                            item=c["name"],
                        ),
                    }
                    eh_cont = bool(c.get("is_container")) or c.get("category") in (
                        "Caixas", "Cápsulas", "Cápsulas de autógrafo"
                    )
                    copia["grupo_oferta"] = "container" if eh_cont else "skin"
                    itens.append(copia)
            itens.sort(key=lambda x: (-x["melhor_loja"]["desconto_pct"], -(x.get("score") or 0)))
            itens = itens[:40]
        elif slug == "perto-da-buff163":
            itens = _itens_perto_da_buff163(candidatos, limite=40)
        else:
            itens = guias.filtrar_itens(slug, candidatos, limite=30)
            if slug == "abaixo-da-media":
                enriquecidos = []
                for c in itens:
                    copia = dict(c)
                    zs = c.get("zscore") if isinstance(c.get("zscore"), dict) else None
                    mean = zs.get("mean") if zs else None
                    price = c.get("price")
                    if price and mean and float(mean) > float(price):
                        pct_m = int(round((1.0 - float(price) / float(mean)) * 100.0))
                        if pct_m >= 1:
                            copia["desvio_media_pct"] = pct_m
                    enriquecidos.append(copia)
                itens = enriquecidos
            elif slug == "melhores-rifles":
                enriquecidos = []
                mapa_armas = {
                    "AK-47": "ak47",
                    "M4A1-S": "m4a1s",
                    "M4A4": "m4a4",
                    "AWP": "awp",
                }
                for c in itens:
                    copia = dict(c)
                    arma = (c.get("name") or "").split(" | ", 1)[0].replace("StatTrak™ ", "").replace("Souvenir ", "").strip()
                    copia["arma_grupo"] = mapa_armas.get(arma, "outros")
                    enriquecidos.append(copia)
                itens = enriquecidos
        _enriquecer_formatacao(itens)
        _enriquecer_com_icone(itens)
        outros_guias = [g for g in guias.GUIAS if g.slug != slug]
        return render_template(
            "guia_detalhe.html",
            guia=guia,
            itens=itens,
            outros_guias=outros_guias,
            idade=scan_store.idade_txt(scan["ts"]) if scan else None,
        )

    @app.route("/caixas")
    def caixas_page():
        """Hub interativo de caixas de Counter-Strike 2 (ativas e descontinuadas)."""
        scan = scan_store.load_last_scan()
        def montar():
            candidatos = _candidatos_filtrados(
                scan, com_historico=False, com_icone=False, formatar=False,
                dedup_skin=True,
            ) if scan else []
            caixas = [dict(c) for c in candidatos if c.get("category") == "Caixas"]
            descontos = _melhor_desconto_por_item(caixas, minimo_pct=5.0)
            # Contagem (13/12): só conta como "Drop ativo" o que o registro das
            # caixas diz que está no drop (status "active"). Pacotes de lembrança,
            # caixas de música e de grafite, patches e caixa sem registro iam
            # para "Drop ativo" por exclusão (133 de 170); agora ficam em "Outros".
            total_ativas = 0
            total_descontinuadas = 0
            total_outras = 0
            for cx in caixas:
                nome = cx.get("name") or ""
                st = cases.case_status(nome)
                eh_desc = bool(st.get("is_discontinued")) or st.get("status") in ("discontinued", "rare")
                if eh_desc:
                    cx["caixa_status"] = "descontinuada"
                    total_descontinuadas += 1
                elif st.get("status") == "active" or cases.entrada_no_jogo(nome):
                    # Fever vem do Arsenal e os terminais caem no drop semanal
                    # (24/12): `caixa_entrada` diz por onde.
                    cx["caixa_status"] = "ativa"
                    cx["caixa_entrada"] = cases.entrada_no_jogo(nome) or "drop"
                    total_ativas += 1
                else:
                    cx["caixa_status"] = "outra"
                    total_outras += 1
                cx["caixa_ano"] = st.get("year") or 0
                info = descontos.get(nome)
                if info:
                    cx["melhor_loja"] = {
                        **info,
                        "url_ir": url_for("ir_parceiro", slug=info["slug"], item=nome),
                        "url_calc": url_for(
                            "calculadora_page",
                            steam=f"{float(cx['price']):.2f}",
                            loja=f"{float(info['preco_reais']):.2f}",
                            item=nome,
                        ),
                    }

            _enriquecer_formatacao(caixas)
            _enriquecer_com_icone(caixas)
            for cx in caixas:
                # Só caixas de armas e terminais: ler o histórico dos ~130
                # pacotes a cada visita pesaria na VM.
                if cx["caixa_status"] != "outra":
                    cx["var_7d"] = variacao.variacao_pct(_historico_do_item(cx["name"]), 7)
                cx["empate_fmt"] = (
                    fmt.reais(portfolio.break_even_price(cx["price"]))
                    if cx.get("price") else None
                )
            tem_buff_caixas = _enriquecer_buff163_lista(caixas)
            caixas.sort(key=lambda x: (-(x.get("score") or 0), float(x.get("price") or 0)))
            url_comparar_top3 = (
                url_for("comparar", nomes=",".join(x["name"] for x in caixas[:3]))
                if len(caixas) >= 2 else None
            )
            return (caixas, total_ativas, total_descontinuadas,
                    total_outras, tem_buff_caixas, url_comparar_top3)

        (caixas, total_ativas, total_descontinuadas, total_outras,
         tem_buff_caixas, url_comparar_top3) = _lista_pronta("caixas", scan, montar)

        return render_template(
            "caixas.html",
            caixas=caixas,
            total_caixas=len(caixas),
            total_ativas=total_ativas,
            total_descontinuadas=total_descontinuadas,
            total_outras=total_outras,
            tem_buff163=tem_buff_caixas,
            url_comparar_top3=url_comparar_top3,
            idade=scan_store.idade_txt(scan["ts"]) if scan else None,
        )

    @app.route("/capsulas")
    def capsulas_page():
        """Hub interativo de cápsulas de adesivos e autógrafos de Counter-Strike 2."""
        scan = scan_store.load_last_scan()
        candidatos = _candidatos_filtrados(
            scan, com_historico=False, com_icone=False, formatar=False,
            dedup_skin=True,
        ) if scan else []
        capsulas = [
            dict(c) for c in candidatos
            if c.get("category") in ("Cápsulas", "Cápsulas de autógrafo")
        ]
        descontos = _melhor_desconto_por_item(capsulas, minimo_pct=5.0)
        total_adesivos = 0
        total_autografos = 0
        for cap in capsulas:
            nome = cap.get("name") or ""
            eh_autografo = cap.get("category") == "Cápsulas de autógrafo"
            cap["capsula_tipo"] = "autografo" if eh_autografo else "adesivo"
            if eh_autografo:
                total_autografos += 1
            else:
                total_adesivos += 1
            st = cases.case_status(nome)
            ano = st.get("year")
            if not ano:
                m_ano = re.search(r"\b(20\d{2})\b", nome)
                ano = int(m_ano.group(1)) if m_ano else 0
            cap["capsula_ano"] = ano or 0
            info = descontos.get(nome)
            if info:
                cap["melhor_loja"] = {
                    **info,
                    "url_ir": url_for("ir_parceiro", slug=info["slug"], item=nome),
                    "url_calc": url_for(
                        "calculadora_page",
                        steam=f"{float(cap['price']):.2f}",
                        loja=f"{float(info['preco_reais']):.2f}",
                        item=nome,
                    ),
                }

        _enriquecer_formatacao(capsulas)
        _enriquecer_com_icone(capsulas)
        for cap in capsulas:
            cap["empate_fmt"] = (
                fmt.reais(portfolio.break_even_price(cap["price"]))
                if cap.get("price") else None
            )
        tem_buff_caps = _enriquecer_buff163_lista(capsulas)
        capsulas.sort(key=lambda x: (-(x.get("score") or 0), float(x.get("price") or 0)))
        url_comparar_top3 = (
            url_for("comparar", nomes=",".join(x["name"] for x in capsulas[:3]))
            if len(capsulas) >= 2 else None
        )

        return render_template(
            "capsulas.html",
            capsulas=capsulas,
            total_capsulas=len(capsulas),
            total_adesivos=total_adesivos,
            total_autografos=total_autografos,
            tem_buff163=tem_buff_caps,
            url_comparar_top3=url_comparar_top3,
            idade=scan_store.idade_txt(scan["ts"]) if scan else None,
        )

    @app.route("/calculadora")
    def calculadora_page():
        """Calculadora de taxa da Steam (~15%) e revenda loja externa -> Steam."""
        from lodout import portfolio as _portfolio

        def _parse_val(chave: str) -> "float | None":
            bruto = (request.args.get(chave) or "").strip()
            if not bruto or len(bruto) > 20:
                return None
            bruto = bruto.replace(",", ".")
            try:
                v = float(bruto)
            except ValueError:
                return None
            if not math.isfinite(v) or v <= 0 or v > 1_000_000:
                return None
            return round(v, 2)

        def _fmt_input(val: "float | None", padrao: str) -> str:
            if val is None:
                return padrao
            s = f"{val:.2f}"
            return s if i18n.idioma_atual() == "en" else s.replace(".", ",")

        taxa_steam = float(_portfolio.STEAM_FEE)
        cambio_usd = catalogo.cambio()
        cambio_real = cambio_usd is not None and cambio_usd > 0
        cambio_valor = round(float(cambio_usd), 2) if cambio_real else 5.50
        taxa_de_100 = 100 - _portfolio.recebe(100)

        q_steam = _parse_val("steam")
        q_loja = _parse_val("loja")
        q_custo = _parse_val("custo")
        q_item = (request.args.get("item") or "").strip()[:140]
        item_no_scan = False
        if q_item:
            scan = scan_store.load_last_scan() or {}
            item_no_scan = any(
                isinstance(r, dict) and r.get("name") == q_item
                for r in (scan.get("results") or [])
            )

        sep = "." if i18n.idioma_atual() == "en" else ","
        prefill_steam = _fmt_input(q_steam, f"100{sep}00")
        prefill_custo = _fmt_input(q_custo if q_custo is not None else q_loja, "")
        prefill_loja = _fmt_input(q_loja, f"75{sep}00")
        prefill_loja_steam = _fmt_input(q_steam, f"100{sep}00")

        return render_template(
            "calculadora.html",
            taxa_steam_pct=round(taxa_steam * 100),
            sobra_de_100=_sobra_de_100(),
            cambio_usd=cambio_valor,
            cambio_txt=_fmt_input(cambio_valor, ""),
            recebe_de_100=_portfolio.recebe(100),
            taxa_de_100=taxa_de_100,
            cambio_real=cambio_real,
            prefill_steam=prefill_steam,
            prefill_custo=prefill_custo,
            prefill_loja=prefill_loja,
            prefill_loja_steam=prefill_loja_steam,
            prefill_item=q_item,
            prefill_item_valido=item_no_scan,
        )

    @app.route("/onde-vender-skins")
    def onde_vender_page():
        """Quanto sobra ao vender em cada loja (01/01/2027). Sem rede: taxas
        fixas em `onde_vender`, lidas na página de cada loja. Sempre em reais,
        como o /trade-up: o preço é digitado em reais."""
        valor = onde_vender.ler_valor(request.args.get("valor"))
        ativos = {p["slug"] for p in afiliados.ativos()}

        def linha(l: "onde_vender.Loja") -> dict:
            return {
                "nome": l.nome, "fonte": l.fonte, "taxas": l.taxas,
                "prazo": l.prazo, "observacao": l.observacao,
                "de": fmt.reais(onde_vender.sobra(valor, l.pior)) if l.pior else "",
                "ate": fmt.reais(onde_vender.sobra(valor, l.melhor)) if l.melhor else "",
                "afiliado": l.slug if l.slug in ativos else "",
            }

        campo = f"{valor:.2f}"
        return render_template(
            "onde_vender.html",
            valor_campo=campo if i18n.idioma_atual() == "en" else campo.replace(".", ","),
            valor_txt=fmt.reais(valor),
            steam=fmt.reais(onde_vender.sobra_na_steam(valor)),
            anunciar=[linha(l) for l in onde_vender.ANUNCIAR],
            direto=[linha(l) for l in onde_vender.VENDER_DIRETO],
            de_fora=[linha(l) for l in onde_vender.DE_FORA],
            perguntas=onde_vender.PERGUNTAS,
            conferido_em=onde_vender.CONFERIDO_EM,
        )

    @app.route("/onde-comprar-skins")
    def onde_comprar_page():
        """Como cada loja cobra, entrega e devolve (01/01/2027). Sem rede."""
        ativos = {p["slug"] for p in afiliados.ativos()}
        return render_template(
            "onde_comprar.html", ativos=ativos, perguntas=lojas_info.PERGUNTAS,
            do_brasil=[l for l in lojas_info.LOJAS if l.brasil],
            de_fora=[l for l in lojas_info.LOJAS if not l.brasil],
            conferido_em=lojas_info.CONFERIDO_EM)

    @app.route("/lojas/<endereco>")
    def loja_confiavel(endereco: str):
        """"X é confiável?": fatos com a fonte, sem veredito (01/01/2027)."""
        loja = lojas_info.POR_ENDERECO.get(endereco)
        if loja is None:
            return render_template("404.html"), 404
        return render_template(
            "loja_confiavel.html", loja=loja, receita=lojas_info.RECEITA_CNPJ,
            afiliado=loja.slug in {p["slug"] for p in afiliados.ativos()},
            outras=[l for l in lojas_info.LOJAS if l is not loja],
            conferido_em=lojas_info.CONFERIDO_EM)

    @app.route("/float")
    def float_page():
        """O que é float e a faixa de cada skin (01/01/2027). Só lê os
        arquivos do jogo guardados aqui: nenhuma consulta de rede."""
        from lodout.public_site import tradeup

        def com_cor(linhas: "list[dict]") -> "list[dict]":
            return [{**l, "raridade_classe": _raridade_classe({"name": l["nome"]})} for l in linhas]

        busca = (request.args.get("q") or "").strip()[:60]
        return render_template(
            "float.html", busca=busca, numero=float_info.desgaste_do_numero(busca),
            achadas=com_cor(float_info.buscar(busca)),
            procuradas=com_cor(float_info.procuradas()), desgastes=tradeup.DESGASTES,
            perguntas=float_info.PERGUNTAS)

    @app.route("/caixa-do-dia")
    def caixa_do_dia_page():
        """Caixa do dia (02/01/2027): bônus de parceira e duas skins. Só lê a
        coleta e o banco das lojas: nenhuma consulta de rede."""
        caixa = _caixa_do_dia(scan_store.load_last_scan())
        bonus = next((p for p in afiliados.ativos()
                      if p["slug"] == caixa_do_dia.LOJA_DO_BONUS and p["codigo"]), None)
        return render_template("caixa_do_dia.html", bonus=bonus, **caixa)

    @app.route("/skins")
    def skins_index():
        """As skins com página única, por arma (01/01/2027)."""
        scan = scan_store.load_last_scan()
        grupos = _lista_pronta("skins", scan, lambda: _grupos_de_skins(scan))
        return render_template("skins.html", grupos=grupos)

    @app.route("/skin/<endereco>")
    def skin_page(endereco: str):
        """Uma skin com todos os desgastes e versões (01/01/2027). Só lê a
        coleta, o catálogo e o banco das lojas: nenhuma consulta de rede."""
        nome = skins_paginas.POR_ENDERECO.get(endereco)
        if nome is None:
            return render_template("404.html"), 404
        scan = scan_store.load_last_scan()
        return render_template("skin.html", skin=_dados_da_skin(scan, nome),
                               origem=_origem_com_links(scan, nome))

    @app.route("/trade-up")
    def trade_up():
        """Calculadora de trade-up (12/12). Tudo pela URL (GET): os itens
        (`n`), o float (`f`) e o preço (`p`) de cada um, na ordem; os
        atalhos (`acao`, `add`) redirecionam para o endereço limpo, que é
        o link para compartilhar. Lê a base do jogo sob demanda e o
        catálogo local; nenhuma consulta de rede."""
        from lodout import tradeup_base
        from lodout.public_site import tradeup

        nomes = [n.strip()[:160] for n in request.args.getlist("n")][:20]
        floats = request.args.getlist("f")
        precos_q = request.args.getlist("p")
        entradas = []
        for i, nome in enumerate(nomes):
            if not nome:
                continue
            entradas.append({
                "nome": nome,
                "f_txt": (floats[i] if i < len(floats) else "")[:20],
                "p_txt": (precos_q[i] if i < len(precos_q) else "")[:20],
            })

        def _endereco(lista):
            if not lista:
                return url_for("trade_up")
            params = {"n": [e["nome"] for e in lista]}
            for chave, campo in (("f", "f_txt"), ("p", "p_txt")):
                valores = [e.get(campo) or "" for e in lista]
                if any(valores):  # posição a posição; vazio inteiro sai
                    params[chave] = valores
            endereco = url_for("trade_up", **params)
            # 22/12: em português, float e preço do link com vírgula, como
            # nos campos (o leitor aceita os dois; vírgula é válida na URL).
            if not i18n.ingles():
                endereco = endereco.replace("%2C", ",")
            return endereco

        acao = (request.args.get("acao") or "").strip()[:20]
        adicionar = (request.args.get("add") or "").strip()[:160]
        if acao == "exemplo":
            ex_nome = "AK-47 | Slate (Field-Tested)"
            if not tradeup_base.skin(ex_nome):
                ach = tradeup.buscar("AK-47", limite=1)
                ex_nome = ach[0]["nome"] if ach else ""
            nova = ([{"nome": ex_nome, "f_txt": "", "p_txt": ""}] * 10) if ex_nome else []
            return redirect(_endereco(nova), code=303)
        if acao or adicionar:
            nova = tradeup.aplicar_acao(entradas, acao or "add",
                                        adicionar or None,
                                        maximo=tradeup.maximo_do_primeiro(entradas))
            return redirect(_endereco(nova), code=303)

        # Catálogo: preço com data das entradas e, para StatTrak, se cada
        # saída existe em StatTrak (um só acesso ao banco).
        candidatos = []
        for e in entradas:
            candidatos.append(e["nome"])
            info = tradeup_base.skin(e["nome"])
            # Ocultos (faca/luva): os nomes das saídas só se sabem depois
            # do float; o preço delas vem em `_precos_saidas`.
            if info and info["raridade"] is not None and info["raridade"] <= 4:
                for c in info["colecoes"]:
                    for s_ in tradeup_base.saidas(c, info["raridade"]):
                        for d, _a, _b in tradeup.DESGASTES:
                            candidatos.append(tradeup.nome_mercado(s_["nome"], d, False))
                            candidatos.append(tradeup.nome_mercado(s_["nome"], d, True))
        cat = catalogo.precos_datados(candidatos)
        existe = set(cat)

        for e in entradas:
            linha = cat.get(e["nome"]) or {}
            preco_cat = linha.get("preco")
            p_digitado = tradeup.ler_numero(e["p_txt"], 1_000_000)
            if p_digitado is not None and (preco_cat is None
                                           or abs(p_digitado - preco_cat) >= 0.005):
                e["preco"], e["preco_ts"], e["preco_editado"] = round(p_digitado, 2), None, True
            else:
                e["preco"], e["preco_ts"] = preco_cat, linha.get("ts")
            e["float"] = tradeup.ler_numero(e["f_txt"], 1.0)

        aceitos, recusados = tradeup.montar(entradas, existe.__contains__)

        def _precos_saidas(nomes_saida):
            faltam_nomes = [n for n in nomes_saida if n not in cat]
            if faltam_nomes:
                cat.update(catalogo.precos_datados(faltam_nomes))
            return {n: (cat[n]["preco"], cat[n]["ts"]) for n in nomes_saida
                    if n in cat and cat[n].get("preco")}

        resultado = tradeup.calcular(aceitos, existe.__contains__, _precos_saidas)

        def _icone(nome):
            h = (cat.get(nome) or {}).get("icon")
            return url_for("icone_cache", hash_icone=h, v=3, tam=96) if h else None

        for a in aceitos:
            a["icone"] = _icone(a["nome"])
            a["preco_data"] = _data_hora_do_preco(a["preco_ts"]) if a["preco_ts"] else None
            a["float_txt"] = f"{a['float']:.4f}".rstrip("0").rstrip(".") if a["float"] is not None else ""
            a["preco_txt"] = (f"{a['preco']:.2f}".replace(".", "," if not i18n.ingles() else ".")
                              if a["preco"] is not None else "")
        if resultado:
            for s_ in resultado["saidas"]:
                s_["icone"] = _icone(s_["nome"])
                s_["preco_data"] = _data_hora_do_preco(s_["preco_ts"]) if s_["preco_ts"] else None
                s_["preco_referencia_data"] = (_data_hora_do_preco(s_["preco_referencia_ts"])
                                               if s_.get("preco_referencia_ts") else None)

        # Link para compartilhar: só o que difere do padrão.
        limpos = []
        for a in aceitos:
            padrao = tradeup.float_inicial(a["nome"])
            f_txt = "" if padrao is not None and abs((a["float"] or 0) - padrao) < 5e-5 \
                else f"{a['float']:.6f}".rstrip("0").rstrip(".")
            p_txt = f"{a['preco']:.2f}" if a["preco_editado"] else ""
            if not i18n.ingles():
                f_txt, p_txt = f_txt.replace(".", ","), p_txt.replace(".", ",")
            limpos.append({"nome": a["nome"], "f_txt": f_txt, "p_txt": p_txt})
        link = request.url_root.rstrip("/") + _endereco(limpos)

        # Busca: só itens elegíveis do catálogo (e, com o 1º item, da mesma
        # raridade e versão).
        q = (request.args.get("q") or "").strip()[:80]
        achados = []
        if q:
            ref = aceitos[0] if aceitos else None
            filtros = {"busca": q}
            if ref is not None and ref["stattrak"]:
                filtros["versao"] = "stattrak"
            _t, linhas = catalogo.consultar(filtros, ordenar="relevancia",
                                            limite=120, contar=False)
            for li in linhas:
                nome = li.get("nome") or ""
                if tradeup.motivo_inelegivel(nome):
                    continue
                info = tradeup_base.skin(nome)
                if ref is not None and info["raridade"] != ref["raridade"]:
                    continue
                # Contrato normal aceita normal e Souvenir (maio de 2026); o
                # StatTrak só StatTrak (filtrado na consulta).
                if ref is not None and not ref["stattrak"] and info["versao"] == "stattrak":
                    continue
                achados.append({"nome": nome, "preco": li.get("preco"),
                                "raridade": tradeup.RARIDADES_PT[info["raridade"]],
                                "icone": (url_for("icone_cache", hash_icone=li["icon"], v=3, tam=96)
                                          if li.get("icon") else None)})
                if len(achados) >= 12:
                    break

        max_itens = tradeup.maximo_para(aceitos[0]["raridade"] if aceitos else None)
        return render_template(
            "trade_up.html",
            aceitos=aceitos,
            recusados=recusados,
            resultado=resultado,
            faltam=max(0, max_itens - len(aceitos)),
            max_itens=max_itens,
            q=q,
            achados=achados,
            link=link if aceitos else None,
            taxa_pct=round(tradeup.TAXA * 100),
            ref=aceitos[0] if aceitos else None,
            nomes_colecao={a["colecao"]: (tradeup_base.colecao(a["colecao"]) or {}).get("nome")
                           for a in aceitos},
        )

    @app.route("/sitemap.xml")
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def sitemap():
        base = request.url_root.rstrip("/")
        paginas = ["/", "/privacidade", "/cookies", "/status", "/changelog", "/api",
                  "/ranking", "/novidades", "/metodo", "/sobre", "/termos", "/transparencia", "/faq",
                  "/glossario", "/como-usar", "/guias", "/caixas", "/capsulas", "/calculadora",
                  "/trade-up", "/onde-vender-skins", "/onde-comprar-skins", "/mercado", "/catalogo",
                  "/skins", "/float", "/caixa-do-dia", *(f"/skin/{e}" for e in skins_paginas.POR_ENDERECO),
                  *(f"/lojas/{e}" for e in lojas_info.POR_ENDERECO),
                  *(f"/guias/{g.slug}" for g in guias.GUIAS)]
        urls_xml = "\n".join(
            f"  <url><loc>{_xml_escape(base + p)}</loc></url>" for p in paginas)
        # Páginas de item -- cada uma já tem título/descrição/JSON-LD
        # própria, mas sem link aqui um crawler só as acha indiretamente
        # via paginação da home (mais lento e menos confiável do que
        # listar direto). Mesma lista que `item_detail` usa -- um nome
        # fora dela dá 404, então o sitemap não pode divergir.
        scan = scan_store.load_last_scan()
        if scan:
            candidatos = _candidatos_filtrados(
                scan, com_historico=False, com_icone=False, formatar=False)
            itens_xml = "\n".join(
                f"  <url><loc>{_xml_escape(base + url_for('item_detail', name=c['name']))}</loc></url>"
                for c in candidatos)
            if itens_xml:
                urls_xml = urls_xml + "\n" + itens_xml
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls_xml}\n"
            "</urlset>\n"
        )
        resp = Response(xml, mimetype="application/xml")
        resp.headers["Cache-Control"] = "public, max-age=300"
        return resp

    @app.route("/sitemap-catalogo.xml")
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def sitemap_catalogo():
        """Itens do catálogo (sem nota) com preço dentro da validade da busca
        (30 dias), com `lastmod` = data do preço (bloco 76, 04/12). O
        `/sitemap.xml` principal segue com as páginas e os itens com nota;
        os mesmos nomes não se repetem aqui."""
        base = request.url_root.rstrip("/")
        scan = scan_store.load_last_scan()
        com_nota = {r.get("name") for r in (scan or {}).get("results") or []}
        linhas = []
        for nome, ts in catalogo.nomes_para_sitemap(excluir=com_nota):
            dia = time.strftime("%Y-%m-%d", time.gmtime(ts))
            loc = _xml_escape(base + url_for("item_detail", name=nome))
            linhas.append(f"  <url><loc>{loc}</loc><lastmod>{dia}</lastmod></url>")
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + ("\n".join(linhas) + "\n" if linhas else "")
            + "</urlset>\n"
        )
        resp = Response(xml, mimetype="application/xml")
        # O preço do catálogo muda 1x por dia: 1 h de cache poupa o banco.
        resp.headers["Cache-Control"] = "public, max-age=3600"
        return resp

    @app.route("/opensearch.xml")
    def opensearch():
        """Descrição OpenSearch -- deixa o navegador oferecer "Adicionar
        mecanismo de busca: lodout" na barra de endereço, usando a
        própria busca por nome (`q=`) que a página inicial já tem."""
        base = request.url_root.rstrip("/")
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/">\n'
            "  <ShortName>lodout</ShortName>\n"
            "  <Description>Buscar uma skin de Counter-Strike 2 por nome no Lodout"
            "</Description>\n"
            f"  <Image width=\"32\" height=\"32\" type=\"image/png\">{_xml_escape(base)}/static/favicon-32.png</Image>\n"
            f"  <Url type=\"text/html\" template=\"{_xml_escape(base)}/catalogo?q={{searchTerms}}\"/>\n"
            "  <InputEncoding>UTF-8</InputEncoding>\n"
            "</OpenSearchDescription>\n"
        )
        return Response(xml, mimetype="application/xml")

    @app.errorhandler(404)
    def pagina_nao_encontrada(_erro):
        if request.path.startswith("/api/"):
            return jsonify({"api_version": 1, "erro": "nao_encontrado",
                            "mensagem": "Rota não existe."}), 404
        return render_template("404.html"), 404

    @app.errorhandler(403)
    def acesso_negado(_erro):
        """Hoje só o CSRF responde 403 com página: formulário de uma aba
        aberta antes de sair e entrar de novo. Antes era o "Forbidden" em
        inglês do Flask (revisão 2026-11-16)."""
        if request.path.startswith("/api/"):
            return jsonify({"api_version": 1, "erro": "acesso_negado",
                            "mensagem": "Acesso negado."}), 403
        # Volta à página de onde veio o formulário, se for deste site.
        voltar = None
        origem = urllib.parse.urlparse(request.referrer or "")
        if (origem.netloc == request.host and origem.path.startswith("/")
                and not origem.path.startswith("//")):
            voltar = origem.path + (f"?{origem.query}" if origem.query else "")
        if not voltar:
            voltar = url_for("account.conta") if session.get("steamid") else url_for("index")
        return render_template("403.html", voltar=voltar), 403

    @app.errorhandler(500)
    def erro_interno(erro):
        app.logger.error("500 em %s: %r", request.path, erro, exc_info=erro)
        if request.path.startswith("/api/"):
            return jsonify({"api_version": 1, "erro": "erro_interno",
                            "mensagem": "Erro interno do servidor."}), 500
        return render_template("500.html"), 500

    @app.errorhandler(429)
    def limite_excedido(_erro):
        # Achado da skill api-and-interface-design (2026-11-05): os três
        # handlers devolviam HTML mesmo pra /api/* -- quem consome a API
        # programaticamente (ver /api) recebia uma página inteira em vez
        # de JSON num erro, quebrando qualquer client que só espera JSON.
        if request.path.startswith("/api/"):
            resp = make_response(jsonify({
                "api_version": 1,
                "erro": "limite_excedido",
                "mensagem": "Muitas tentativas. Tente de novo mais tarde.",
            }), 429)
        else:
            resp = make_response(render_template("429.html"), 429)
        resp.headers["Retry-After"] = "60"
        return resp

    @app.errorhandler(413)
    def corpo_grande_demais(_erro):
        if request.path.startswith("/api/"):
            return jsonify({
                "api_version": 1,
                "erro": "corpo_grande_demais",
                "mensagem": "Requisição maior que o limite permitido.",
            }), 413
        return "Requisição grande demais.", 413

    @app.route("/privacidade")
    def privacidade():
        return render_template("privacidade.html")

    @app.route("/cookies")
    def cookies():
        return render_template("cookies.html")

    @app.route("/changelog")
    def changelog_page():
        return render_template(
            "changelog.html", entradas=changelog.entradas_com_ancora())

    # O rodapé chama a página de "Mudanças"; quem digita /mudancas caía na
    # página não encontrada (bloco 87, 04/12).
    @app.route("/mudancas")
    def mudancas():
        return redirect(url_for("changelog_page"), code=301)

    @app.route("/changelog.xml")
    def changelog_feed():
        base = request.url_root.rstrip("/")
        link_changelog = f"{base}/changelog"
        itens_xml = "\n".join(
            "    <item>\n"
            f"      <title>{_xml_escape(e['data'])} — {_xml_escape(e['titulo'])}</title>\n"
            f"      <link>{_xml_escape(link_changelog + '#' + e['ancora'])}</link>\n"
            f"      <description>{_xml_escape('; '.join(e['itens']))}</description>\n"
            f"      <guid isPermaLink=\"false\">{_xml_escape(e['guid'])}</guid>\n"
            "    </item>"
            for e in changelog.entradas_com_ancora()
        )
        rss = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0"><channel>\n'
            "  <title>Lodout — Mudanças</title>\n"
            f"  <link>{_xml_escape(link_changelog)}</link>\n"
            "  <description>O que mudou no site, por data.</description>\n"
            "  <language>pt-BR</language>\n"
            f"{itens_xml}\n"
            "</channel></rss>\n"
        )
        return Response(rss, mimetype="application/rss+xml",
                        headers={"Cache-Control": "public, max-age=3600"})

    @app.route("/metodo")
    def metodo():
        # "Como a nota se saiu" (Wave 17, rascunho): desligada até o usuário
        # aprovar com o resultado de 17/12 (resultado_nota.ligada()).
        from lodout.public_site import resultado_nota, versoes_nota
        from lodout import fonte_csgotrader
        return render_template("metodo.html", resultado=resultado_nota.para_o_metodo(),
                               top_pela_media=top_estavel.ligado(),
                               versoes=versoes_nota.VERSOES,
                               csgotrader_em_uso=fonte_csgotrader.em_uso())

    @app.route("/faq")
    def faq():
        return render_template("faq.html")

    @app.route("/glossario")
    def glossario():
        return render_template("glossario.html", sobra_de_100=_sobra_de_100())

    # Guia para iniciantes (pedido do usuário, 26/11): resume e linka o
    # Método e o Glossário, que continuam sendo a fonte completa.
    @app.route("/como-usar")
    def como_usar():
        return render_template("como_usar.html")

    @app.route("/sobre")
    def sobre():
        return render_template("sobre.html")

    @app.route("/termos")
    def termos():
        return render_template("termos.html")

    @app.route("/transparencia")
    def transparencia():
        # As lojas parceiras pelo nome (18/12, verdade de rótulo): as que
        # têm código ativo neste servidor, na ordem em que aparecem no site.
        return render_template(
            "transparencia.html",
            lojas_parceiras=[p["nome"] for p in afiliados.ativos()],
            loja_que_compra=afiliados.loja_que_compra())

    @app.route("/novidades")
    def novidades():
        """Mudanças detectadas nos arquivos do jogo + anúncios oficiais
        do CS2. Só lê o que o worker já gravou -- abrir esta página não
        faz nenhuma requisição externa."""
        # Só vira link o nome que `item_detail` aceita (mesma lista dele);
        # um nome fora dela daria 404.
        nomes = _nomes_com_pagina(scan_store.load_last_scan())
        try:
            estado = gamedata.load_state() or {}
        except Exception:
            estado = {}
        conferido_ts = estado.get("checked_at") or estado.get("fetched_at")
        eventos = _eventos_do_jogo(nomes)
        ultima_mudanca = next((e["data"] for e in eventos if e.get("data")), None)
        return render_template(
            "novidades.html",
            eventos=eventos,
            ultima_mudanca=ultima_mudanca,
            # Os resumos dos anúncios vêm só em inglês: em português a
            # página mostra o título e o link, sem o parágrafo em inglês.
            resumo_dos_anuncios=i18n.ingles(),
            noticias=_noticias_oficiais(),
            arquivos_conferidos_txt=(
                scan_store.idade_txt(conferido_ts)
                if isinstance(conferido_ts, (int, float)) else None),
            # Data e hora exatas da última conferência (22/12), horário de
            # Brasília, e se ela passou de 2 dias (a página diz, sem esconder).
            arquivos_conferidos_data=(
                _data_hora_do_preco(conferido_ts)
                if isinstance(conferido_ts, (int, float)) else None),
            conferencia_atrasada=(
                isinstance(conferido_ts, (int, float))
                and time.time() - float(conferido_ts) > 48 * 3600),
        )

    @app.route("/ranking")
    def ranking_page():
        """Os melhores de forma consistente (pedido do usuário, 17/11): quem
        quer comprar procura o que se mantém bem avaliado, não o que bateu
        100 numa coleta. Ordem pela nota média no período; embaixo, o que
        mudou no Top 20 desde ontem."""
        periodo = request.args.get("periodo") or _PERIODO_CONSISTENCIA_PADRAO
        if periodo not in _PERIODOS_CONSISTENCIA:
            periodo = _PERIODO_CONSISTENCIA_PADRAO
        tipo_sel = (request.args.get("tipo") or "todos").strip().lower()
        if tipo_sel not in ("todos", "skins", "caixas"):
            tipo_sel = "todos"
        dias = _PERIODOS_CONSISTENCIA[periodo][0]
        consistente = (
            notas_historico.ranking_consistente(dias, top=120)
            if tipo_sel != "todos"
            else notas_historico.ranking_consistente(dias)
        )
        def _eh_caixa_ou_pacote(nome: str) -> bool:
            low = (nome or "").lower()
            return (
                cases.is_container(nome)
                or low.startswith("sealed ")
                or "terminal" in low
                or "package" in low
            )

        if tipo_sel == "skins":
            consistente = {
                **consistente,
                "itens": [it for it in consistente["itens"]
                          if not _eh_caixa_ou_pacote(it.get("name") or "")][:20],
            }
        elif tipo_sel == "caixas":
            consistente = {
                **consistente,
                "itens": [it for it in consistente["itens"]
                          if _eh_caixa_ou_pacote(it.get("name") or "")][:20],
            }
        # Composição do Top (22/12): com "Todos", uma linha diz quantas são
        # caixas/cápsulas e quantas são skins, com o atalho para a aba Skins.
        # Só conta; a ordem e a lista não mudam.
        composicao_top = None
        if tipo_sel == "todos" and consistente.get("itens"):
            n_cx = sum(1 for it in consistente["itens"]
                       if _eh_caixa_ou_pacote(it.get("name") or ""))
            composicao_top = {"caixas": n_cx,
                              "skins": len(consistente["itens"]) - n_cx}
        scan = scan_store.load_last_scan()
        por_nome_scan = {r["name"]: r for r in (scan or {}).get("results") or []}
        com_pagina = _nomes_com_pagina(scan)
        # O que mudou desde ontem (24 h), como antes, numa seção menor.
        snaps = ranking.load_snapshots()
        atual = snaps[-1] if snaps else None
        anterior = _snapshot_de_comparacao(atual)
        # Item que a coleta trouxe sem imagem: completa com a do catálogo
        # (leitura local; antes ficava um quadrado vazio, achado 17/11).
        por_nome_scan = raridade.completar_com_catalogo(por_nome_scan, list({
            it["name"] for fonte in (consistente["itens"], (atual or {}).get("items") or [],
                                     (anterior or {}).get("items") or [])
            for it in fonte if it.get("name")}))
        nomes_rk = [it["name"] for it in consistente["itens"] if it.get("name")]
        try:
            lote_buff_rk = (
                precos_lojas.precos_dos_itens(nomes_rk, ["buff163"])
                if nomes_rk else {}
            )
            cambio_rk = catalogo.cambio() if lote_buff_rk else None
        except Exception:
            lote_buff_rk, cambio_rk = {}, None
        usa_usd_rk = fmt.moeda_atual() == "USD"

        lista = []
        for pos, it in enumerate(consistente["itens"], start=1):
            atual_scan = por_nome_scan.get(it["name"])
            # Encomenda sugerida, copiável, pelo histórico do item (28/12).
            sugestao_enc = encomenda.sugestao(
                (atual_scan or {}).get("price"), (atual_scan or {}).get("encomenda"),
                encomenda.precos_recentes(it["name"]))
            preco_hoje_num = (atual_scan or {}).get("price")
            buff_rk = None
            pr_buff = (lote_buff_rk.get(it["name"]) or {}).get("buff163")
            if pr_buff and cambio_rk and pr_buff.get("usd") and float(pr_buff["usd"]) > 0:
                buff_usd = float(pr_buff["usd"])
                buff_brl = buff_usd * cambio_rk
                premio_rk = None
                if (
                    preco_hoje_num
                    and 0 < float(preco_hoje_num) <= 8000.0
                    and 0 < buff_brl <= 8000.0
                ):
                    premio_rk = int(round((float(preco_hoje_num) / buff_brl - 1.0) * 100.0))
                buff_rk = {
                    "preco_txt": fmt.usd(buff_usd) if usa_usd_rk else fmt.brl(buff_brl),
                    "steam_premio_pct": premio_rk,
                }
            _zs_rk = (atual_scan or {}).get("zscore")
            _desc_rk = bool(
                atual_scan
                and not _eh_caixa_ou_pacote(it["name"])
                and (
                    any(b.get("factor") == "desconto_curto" for b in (atual_scan.get("breakdown") or []))
                    or (
                        isinstance(_zs_rk, dict)
                        and isinstance(_zs_rk.get("z"), (int, float))
                        and _zs_rk["z"] <= -1.5
                        and (atual_scan.get("volume") or 0) >= 20
                    )
                )
            )
            hist_rk = _historico_do_item(it["name"])
            lista.append({
                "var_periodo": variacao.variacao_pct(hist_rk, dias),
                "encomenda": sugestao_enc,
                "buff163": buff_rk,
                "tem_preco_hoje": preco_hoje_num is not None and float(preco_hoje_num) > 0,
                "preco_hoje_fmt": fmt.brl((atual_scan or {}).get("price")),
                "tendencia": (atual_scan or {}).get("tendencia"),
                "variacao_pct": (atual_scan or {}).get("variacao_pct"),
                "desconto_curto": _desc_rk,
                "liquidity_depth": (atual_scan or {}).get("liquidity_depth"),
                "market_url": _MARKET_LISTING_URL.format(
                    name=urllib.parse.quote(it["name"], safe="")),
                **it,
                "position": pos,
                "name_fmt": localize_name(it["name"]),
                "media_int": int(round(it["media"])),
                "nota_hoje": atual_scan.get("score") if atual_scan else None,
                # Nota de hoje sem nenhum fator = só o ponto de partida (crítica
                # 29/11: 7 de 20 itens com "50" que parecia nota média).
                "nota_hoje_sem_fatores": bool(atual_scan) and atual_scan.get("breakdown") == [],
                "tem_pagina": it["name"] in com_pagina,
                **_icone_raridade(atual_scan),
                # Selo "Dado limitado" / "Nota parcial" da nota de hoje (20/12),
                # o mesmo da home: só diz o que falta, não muda nota nem ordem.
                **_selo_da_nota_de_hoje(atual_scan),
            })
        itens_antigos = {it["name"]: it for it in (anterior or {}).get("items") or []}
        # Uma das duas fotos saiu pela reserva, sem a fila (11/12, pedido do
        # usuário): a diferença de nota vem da falta da fila, não do mercado.
        # As posições ficam; a nota de antes some e a tela diz o porquê.
        quando_comp = _quando_comparacao(atual, anterior)
        reserva_na_comparacao = None
        if atual and anterior and not reserva.mesma_regua(atual["ts"], anterior["ts"]):
            reserva_na_comparacao = (quando_comp["atual_quando"]
                                     if reserva.foi_reserva(atual["ts"])
                                     else quando_comp["anterior_quando"])
        itens = []
        if atual:
            for it in atual["items"]:
                delta = ranking.position_delta(it["name"], it["position"], anterior)
                velho = itens_antigos.get(it["name"])
                itens.append({
                    "name": it["name"], "name_fmt": localize_name(it["name"]),
                    "position": it["position"], "score": it["score"],
                    "tem_pagina": it["name"] in com_pagina,
                    "nota_diff": ((it.get("score", 0) - velho.get("score", 0))
                                  if velho and not reserva_na_comparacao else None),
                    **delta, **_icone_raridade(por_nome_scan.get(it["name"])),
                })
        movimento = None
        if anterior is not None:
            saidas = _saidas_do_top(atual, anterior, por_nome_scan, com_pagina)
            if reserva_na_comparacao:
                saidas = [{**it, "prev_score": None} for it in saidas]
            movimento = {
                "entraram": [it for it in itens if it.get("label") == "NOVO"],
                "saidas": saidas,
                # Coleta sem fila (crítica 29/11, 3ª rodada): 15 saídas "nota
                # era 100 -> 50" pareciam colapso do mercado. Conta quantas
                # saíram com a nota de hoje sem nenhum fator.
                # Só as que ficaram sem NENHUM fator (30/11: as outras saídas
                # mantinham a fila e caíram por preço caindo/oferta alta, que é
                # mercado -- dizer "falta de dado" para todas seria falso).
                "saidas_sem_fatores": sum(1 for it in saidas if it["sem_fatores"]),
                "subiram": sorted([it for it in itens if it.get("delta", 0) > 0],
                                  key=lambda it: (-it["delta"], it["position"])),
                "cairam": sorted([it for it in itens if it.get("delta", 0) < 0],
                                 key=lambda it: (it["delta"], it["position"])),
            }
        return render_template(
            "ranking.html",
            lista=lista,
            modo=consistente["modo"],
            coletas=consistente["coletas"],
            coletas_sem_fila=consistente.get("fotos_reserva") or 0,
            coletas_por_item=consistente.get("fotos_por_item") or 0,
            completados_na_media=consistente.get("completados_na_media") or [],
            desde=fmt.dia_mes_br(consistente["desde"]) if consistente.get("desde") else None,
            dias_minimos=notas_historico.MIN_DIAS_COMPLETOS,
            quando=scan_store.idade_txt(atual["ts"]) if atual else None,
            periodo_sel=periodo,
            dias_periodo=dias,
            periodos=_PERIODOS_CONSISTENCIA,
            tipo_sel=tipo_sel,
            composicao_top=composicao_top,
            movimento=movimento,
            reserva_na_comparacao=reserva_na_comparacao,
            **quando_comp,
            # A foto "de agora" pode ser de outro dia quando a coleta para
            # (29/11: título "desde ontem" com a foto de 28/11 contra 27/11).
            top_de_hoje=bool(atual) and fmt.data_hora_br(atual["ts"])[:10] == fmt.data_hora_br(time.time())[:10],
            sem_encomenda_n=sum(1 for it in lista if not it["encomenda"]),
            tamanho_top=len((atual or {}).get("items") or []),
            visiveis_por_bloco=_MOVIMENTO_VISIVEIS,
            url_comparar_top3=(
                url_for(
                    "comparar",
                    nomes=",".join(
                        [x["name"] for x in lista if x.get("tem_pagina")][:3]
                    ),
                )
                if sum(1 for x in lista if x.get("tem_pagina")) >= 2
                else None
            ),
        )

    @app.route("/admin/login", methods=["GET", "POST"])
    @rate_limit.rate_limited(rate_limit.LOGIN_MAX_HITS, rate_limit.LOGIN_WINDOW_S)
    def admin_login():
        """Login real (usuário único -- é literalmente o dono do site,
        não precisa de conta/"esqueci a senha"). Troca o token fixo em
        URL (vazava em log/referrer) por sessão + senha com hash
        (`werkzeug.security`, PBKDF2/scrypt, zero dependência nova --
        ver `scripts/hash_admin_password.py`). Sem hash configurado,
        a rota nem existe pro visitante: sempre 404, nunca abre
        "sem senha" por padrão."""
        if not _ADMIN_PASSWORD_HASH:
            return render_template("404.html"), 404
        erro = None
        if request.method == "POST":
            senha = request.form.get("senha") or ""
            if check_password_hash(_ADMIN_PASSWORD_HASH, senha):
                session.pop("csrf_token", None)
                session["admin"] = time.time()
                return redirect(url_for("admin"))
            erro = "Senha incorreta."
        return render_template("admin_login.html", erro=erro)

    @app.route("/admin/logout", methods=["POST"])
    @_admin_required
    def admin_logout():
        if not csrf_valid(request.form.get("csrf_token")):
            return "", 403
        session.pop("admin", None)
        session.pop("csrf_token", None)
        return redirect(url_for("index"))

    @app.route("/admin")
    def admin():
        """Painel só pro dono -- ver `admin_login` pra como a sessão é
        criada. Sem hash configurado OU sem sessão válida, a rota
        sempre nega (404), nunca abre "sem senha" por padrão."""
        if not _ADMIN_PASSWORD_HASH:
            return render_template("404.html"), 404
        if not _admin_ativo():
            return redirect(url_for("admin_login"))
        erros = []
        erros_agregados = []
        grafico_erros = ""
        if _ERROR_LOG_PATH.exists():
            linhas = _ERROR_LOG_PATH.read_text(encoding="utf-8",
                                               errors="replace").splitlines()
            erros = linhas[-30:]
            # Mais linhas pra agregação (tipo/dia) que pro tail cru --
            # a tendência importa mais que as últimas 30 exatas aqui.
            linhas_agregacao = linhas[-500:]
            erros_agregados = erro_stats.agregar_por_tipo(linhas_agregacao)
            serie_erros = erro_stats.serie_por_dia(linhas_agregacao)
            # Mesmo padrão de tooltip por ponto (<title> nativo do SVG) já
            # usado em /item, /conta/historico e /status.
            grafico_erros = charts.line_chart_svg(
                [{"total": qtd} for _dia, qtd in serie_erros],
                rotulos=[
                    f"{date.fromisoformat(dia).strftime('%d/%m/%Y')} — {qtd} "
                    f"{'erro' if qtd == 1 else 'erros'}"
                    for dia, qtd in serie_erros])
        _backup_re = re.compile(
            r"^(?:public_site-\d{8}-\d{6}\.db|notas_historico-\d{8}-\d{6}\.sqlite3|json-\d{8}-\d{6}\.zip)$"
        )
        backups = sorted(
            (p for p in db_backup._BACKUP_DIR.iterdir()
             if p.is_file() and _backup_re.match(p.name)),
            key=lambda p: p.stat().st_mtime,
        ) if db_backup._BACKUP_DIR.exists() else []
        progresso = scan_progress.carregar()
        if progresso:
            progresso = dict(progresso, idade=scan_store.idade_txt(progresso["ts"]))
        # Mesmo padrão de `quando` que /status já usa pro histórico de
        # ciclos -- sem isto o admin mostrava `c.ts` cru (epoch em
        # segundos, tipo "1792500195") em vez de "há 20 min" (achado
        # 2026-10-27: os dois templates leem a mesma lista, só o /status
        # formatava).
        ciclos_admin = list(reversed(scan_store.load_historico_ciclos()))[:10]
        for c in ciclos_admin:
            c["quando"] = scan_store.idade_txt(c["ts"])
            # 31/12 (pedido do usuário): a conta inteira de cada coleta fica
            # aqui, já que a superfície pública ficou curta.
            c["dia_hora"] = datetime.fromtimestamp(float(c["ts"]), tz=fmt.FUSO_BR).strftime("%d/%m, %Hh%M")
            c["resultado"] = scan_store.resultado_do_ciclo(c)
            c["contas"] = scan_store.contas_do_ciclo(c)
        visitas_total = visits.total()
        # Visitas por dia: saiu do /status público em 05/12 (pedido do
        # usuário) e ficou só aqui. Últimos 30 dias, barras com o dia.
        serie_visitas = visits.serie_por_dia()[-30:]
        grafico_visitas = charts.bar_chart_svg(
            [qtd for _dia, qtd in serie_visitas],
            [date.fromisoformat(dia).strftime("%d/%m") for dia, _q in serie_visitas],
            [f"{date.fromisoformat(dia).strftime('%d/%m/%Y')} — {qtd} "
             f"{'visita' if qtd == 1 else 'visitas'}"
             for dia, qtd in serie_visitas],
            aria_label="Visitas por dia") if serie_visitas else None
        # Pessoas únicas (08/12): base do pedido de afiliado do CSFloat
        # ("2.000 usuários ativos por mês"; visualizações não contam).
        pessoas = visits.pessoas_unicas(dias=30)
        grafico_pessoas = charts.bar_chart_svg(
            [qtd for _dia, qtd in pessoas["por_dia"]],
            [date.fromisoformat(dia).strftime("%d/%m") for dia, _q in pessoas["por_dia"]],
            [f"{date.fromisoformat(dia).strftime('%d/%m/%Y')} — {qtd} "
             f"{'pessoa' if qtd == 1 else 'pessoas'}"
             for dia, qtd in pessoas["por_dia"]],
            aria_label="Pessoas por dia") if pessoas["por_dia"] else None
        gente = visits.pessoas_reais(dias=30)
        grafico_gente = charts.bar_chart_svg(
            [qtd for _dia, qtd, _v in gente["por_dia"]],
            [date.fromisoformat(dia).strftime("%d/%m") for dia, _q, _v in gente["por_dia"]],
            [f"{date.fromisoformat(dia).strftime('%d/%m/%Y')} — {qtd} "
             f"{'pessoa' if qtd == 1 else 'pessoas'}, {volta} já tinham vindo antes"
             for dia, qtd, volta in gente["por_dia"]],
            aria_label="Pessoas de verdade por dia") if gente["por_dia"] else None
        usuarios_info = _resumo_usuarios_admin()
        return render_template(
            "admin.html",
            gente=gente,
            grafico_gente=grafico_gente,
            pessoas=pessoas,
            grafico_pessoas=grafico_pessoas,
            build=_build_id(),
            visitas=visitas_total,
            visitas_fmt=f"{visitas_total:,}".replace(",", "."),
            retornos_7d=visits.retornos_7d(7),
            itens_mais_abertos_7d=visits.itens_mais_abertos(7, 15),
            mais_buscados=buscas.mais_buscados(limite=20),
            buscas_sem_resultado=buscas.sem_resultado(limite=20),
            afiliados_info=afiliados.resumo_admin(),
            erros=erros,
            erros_agregados=erros_agregados,
            grafico_erros=grafico_erros,
            grafico_visitas=grafico_visitas,
            backups=[b.name for b in reversed(backups)],
            ciclos=ciclos_admin,
            # Bastidores que saíram do /status público em 05/12.
            cobertura=_cobertura_coleta(
                (scan_store.load_historico_ciclos() or [None])[-1]),
            rodada_top=scan_store.load_rodada_top(),
            vendas_dia=vendas_dia.resumo(),
            medicao=_medicao_da_nota(),
            progresso=progresso,
            latencias=latencia.resumo(),
            disco=_disco_info(),
            usuarios=usuarios_info["total"],
            usuarios_info=usuarios_info,
            webhook_configurado=bool(
                ambiente("ADMIN_DISCORD_WEBHOOK")),
            teste_webhook_msg=request.args.get("teste_webhook"),
            csrf_token=csrf_token(),
        )

    @app.route("/admin/testar-webhook", methods=["POST"])
    @rate_limit.rate_limited(rate_limit.LOGIN_MAX_HITS, rate_limit.LOGIN_WINDOW_S)
    @_admin_required
    def admin_testar_webhook():
        # CSRF checado aqui dentro (não via @csrf_protect) de propósito:
        # @_admin_required já roda antes do corpo da view (mais perto
        # de `def`, executa por último entre os decorators, logo antes
        # da função); um @csrf_protect precisaria ficar ENTRE
        # @_admin_required e `def` pra manter essa ordem, e inline é
        # mais simples que empilhar mais um decorator só pra isso. Sem
        # essa ordem, uma visita anônima sem csrf_token nenhum na sessão
        # levaria 403 em vez de 404 -- vazando que a rota existe pra
        # quem não é admin.
        if not csrf_valid(request.form.get("csrf_token")):
            return "", 403
        webhook = ambiente("ADMIN_DISCORD_WEBHOOK", "")
        enviado = discord_notify.enviar(
            webhook, "🔧 Lodout: alerta de teste do painel admin. Se você "
            "está lendo isto, os alertas do site chegam neste canal.")
        flash_msg = ("Alerta de teste enviado — confira o canal no Discord."
                     if enviado else
                     "Não chegou: o Discord recusou ou o webhook está "
                     "incompleto. Confira se o secret ADMIN_DISCORD_WEBHOOK "
                     "tem a URL inteira do webhook e faça um novo deploy.")
        return redirect(url_for("admin", teste_webhook=flash_msg,
                                _anchor="alertas"))

    @app.route("/admin/backup/<nome>")
    @_admin_required
    def admin_backup_download(nome: str):
        """Download de um backup gerado por `db_backup.py` -- valida `nome`
        contra os formatos EXATOS (whitelist por regex, não só confiar no
        `send_from_directory` resolver o path)."""
        if not re.fullmatch(
            r"(?:public_site-\d{8}-\d{6}\.db|notas_historico-\d{8}-\d{6}\.sqlite3|json-\d{8}-\d{6}\.zip)",
            nome,
        ):
            return render_template("404.html"), 404
        caminho = db_backup._BACKUP_DIR / nome
        if not caminho.is_file():
            return render_template("404.html"), 404
        resp = send_from_directory(
            db_backup._BACKUP_DIR, nome,
            as_attachment=True, mimetype="application/octet-stream", max_age=0)
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.route("/admin/log-bruto")
    @_admin_required
    def admin_log_bruto():
        """Download do errors.log completo -- as 30 últimas linhas no
        painel bastam pro dia a dia, mas investigar um padrão (quantas
        vezes um erro específico apareceu ao longo de dias) pede o
        arquivo inteiro."""
        if not _ERROR_LOG_PATH.exists():
            return render_template("404.html"), 404
        resp = send_from_directory(
            _ERROR_LOG_PATH.parent, _ERROR_LOG_PATH.name,
            as_attachment=True, mimetype="text/plain", max_age=0)
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.route("/api")
    def api_docs():
        return render_template(
            "api_docs.html",
            exemplo_url=f"{request.url_root}api/recommendations")

    @app.route("/status")
    def status():
        ciclos = list(reversed(scan_store.load_historico_ciclos()))
        for c in ciclos:
            c["quando"] = scan_store.idade_txt(c["ts"])
            # Data e hora exatas por linha (11/12, pedido do usuário): "há
            # 2 dias" em todas as linhas não separava uma coleta da outra.
            dt = datetime.fromtimestamp(float(c["ts"]), tz=fmt.FUSO_BR)
            c["quando_exato"] = (dt.strftime("%b %d, %H:%M") if i18n.ingles()
                                 else dt.strftime("%d/%m, %Hh%M"))
            c["quando_iso"] = dt.isoformat(timespec="minutes")
        desde = uptime.no_ar_desde()
        # Visitas fora do /status (05/12, pedido do usuário): ficam no /admin.
        # 24/12: coleta pela reserva (sem a fila) e coleta parcial apareciam
        # como "Sucesso" (08 a 23/12). Cada uma diz o que é.
        for c in ciclos:
            c["resultado"] = scan_store.resultado_do_ciclo(c)
            c["contas"] = scan_store.contas_do_ciclo(c)
        ciclos_ok = sum(1 for c in ciclos if c["resultado"] == "ok")
        ciclos_completos = sum(
            1 for c in ciclos
            if scan_store.ciclo_completo(c)
            and scan_store.ciclo_sem_pausa(c))
        resumo_top = scan_store.resumo_rodadas_top()
        rodada_top = scan_store.load_rodada_top()
        top20_quando = None
        if rodada_top:
            rodada_top = dict(rodada_top,
                              quando=scan_store.idade_txt(rodada_top["ts"]))
            # A coleta completa também atualiza o Top 20 (04/12): o cartão
            # dizia "há 13 h" com a coleta de 7 h atrás. Vale a mais recente.
            scan_top = scan_store.load_last_scan() or {}
            top20_quando = scan_store.idade_txt(
                max(float(rodada_top["ts"]), float(scan_top.get("ts") or 0)))
        # Mesmos números e mesmo rótulo de frescor da home (11/12, auditoria
        # de confiança): "288 itens" aqui e "1.127 de 32.550" lá, sem dizer
        # o que cada um conta, pareciam contradição.
        scan_atual = scan_store.load_last_scan()
        intervalo_h = float(ambiente("WORKER_INTERVAL_HORAS",
                                     _INTERVALO_HORAS_DEFAULT))
        return render_template(
            "status.html",
            frescor=_frescor_coleta(scan_atual, intervalo_h),
            rodada_top=rodada_top,
            top20_quando=top20_quando,
            cobertura=_cobertura_coleta(ciclos[0] if ciclos else None),
            estado_scan=_estado_do_scan(
                scan_progress.carregar(), ciclos,
                float(ambiente("WORKER_INTERVAL_HORAS",
                               _INTERVALO_HORAS_DEFAULT))),
            no_ar_desde_txt=scan_store.idade_txt(desde),
            ciclos=ciclos,
            ciclos_sucesso_txt=(
                f"{ciclos_ok} de {len(ciclos)} coletas completas"
                if ciclos else None),
            ciclos_completos_txt=(
                f"Dessas, {ciclos_completos} "
                f"{'terminou' if ciclos_completos == 1 else 'terminaram'} "
                "com todos os itens e sem pausa da Steam."
                if ciclos else None),
            top20_falhas_recentes=resumo_top["falhas"],
            top20_total_recentes=resumo_top["total"],
        )

    @app.route("/feed.xml")
    @rate_limit.rate_limited(rate_limit.API_MAX_HITS, rate_limit.API_WINDOW_S)
    def feed():
        categoria = request.args.get("categoria") or None
        if categoria and categoria not in scan_targets.SCAN_BY_CATEGORY:
            categoria = None
        scan = scan_store.load_last_scan()
        # O RSS não exibe tendência nem sparkline -- ler o histórico dos
        # ~150 candidatos custava ~3s por request (medido 2026-10-29).
        candidatos = _candidatos_filtrados(
            scan, categoria, com_historico=False,
            com_icone=False, formatar=False)[:_LIMIT_CANDIDATOS]
        _enriquecer_formatacao(candidatos)
        base = request.url_root.rstrip("/")
        itens_xml = "\n".join(
            "    <item>\n"
            f"      <title>{_xml_escape(c['name_fmt'])} — nota {c['score']}</title>\n"
            # Pra página do item no próprio site, não pra listagem da
            # Steam -- achado 2026-11-01: quem clicava a partir do feed
            # pulava direto pra Steam, sem ver a nota/motivo que é o
            # diferencial do feed.
            f"      <link>{_xml_escape(base + url_for('item_detail', name=c['name']))}</link>\n"
            f"      <guid isPermaLink=\"false\">{_xml_escape(c['name'])}</guid>\n"
            "      <description>"
            f"{_xml_escape(c['price_fmt'])} — "
            f"{_xml_escape('; '.join(c['reasons']) if c['reasons'] else 'Nota neutra')}"
            "</description>\n"
            "    </item>"
            for c in candidatos
        )
        titulo = (f"Lodout — Preços e notas de {_xml_escape(categoria)}"
                  if categoria else "Lodout — análise do mercado de skins de Counter-Strike 2")
        link_self = f"{base}/feed.xml" + (
            f"?categoria={urllib.parse.quote(categoria)}" if categoria else "")
        rss = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0"><channel>\n'
            f"  <title>{titulo}</title>\n"
            f"  <link>{_xml_escape(link_self)}</link>\n"
            "  <description>Análise do mercado de skins de Counter-Strike 2, com notas"
            " e o motivo de cada uma.</description>\n"
            "  <language>pt-BR</language>\n"
            f"{itens_xml}\n"
            "</channel></rss>\n"
        )
        return Response(rss, mimetype="application/rss+xml",
                        headers={"Cache-Control": "public, max-age=300"})

    return app


def _contagem_por_categoria(scan: "dict | None") -> dict:
    """{categoria: quantidade} a partir do scan cru -- alimenta os rótulos
    do dropdown de filtro ("Facas (12)"). Conta `scan["results"]` direto
    (não `buy_candidates`), então é uma aproximação -- itens filtrados por
    pump_risk no dropdown continuam contados aqui. Suficiente pra dar
    noção de tamanho, não precisa ser exato."""
    if not scan:
        return {}
    contagem: dict = {}
    for r in scan["results"]:
        cat = r.get("category")
        if cat:
            contagem[cat] = contagem.get(cat, 0) + 1
    return contagem


_texto_busca = catalogo.texto_busca


def _compilar_busca(busca: "str | None") -> "tuple[tuple[str, ...], ...] | None":
    """Normaliza a consulta de busca uma vez só (em vez de repetir por item).
    Devolve `None` quando a consulta está vazia (qualquer item casa)."""
    if not busca:
        return None
    limpo = " ".join(_texto_busca(busca).split())
    grupos = [g for g in limpo.split(" or ") if g.strip()]
    if not grupos:
        return None
    return tuple(tuple(catalogo.palavras_da_busca(grupo)) for grupo in grupos)


def _busca_bate_compilada(
        alvo_norm: str,
        grupos: "tuple[tuple[str, ...], ...] | None") -> bool:
    if grupos is None:
        return True
    for palavras in grupos:
        if palavras and all(p in alvo_norm for p in palavras):
            return True
    return False


def _busca_bate(nome: str, busca: "str | None") -> bool:
    """A busca funciona como a do Mercado da Steam, que é de onde vem quem
    usa o site (2026-11-14): `nome` traz o nome em português E o original
    em inglês ("Testada em Campo" e "Field-Tested"), sem diferença de
    acento ou hífen, e cada palavra digitada pode estar em qualquer
    ordem ("redline ak" acha "AK-47 | Redline").

    "termo1 OR termo2" continua valendo (qualquer um dos dois basta)."""
    grupos = _compilar_busca(busca)
    if grupos is None:
        return True
    return _busca_bate_compilada(_texto_busca(nome), grupos)


_nome_para_busca = catalogo.nome_para_busca


@functools.lru_cache(maxsize=6000)
def _texto_pesquisavel(nome: str, name_fmt: str) -> str:
    """Texto de busca de um item, guardado (26/12): só depende do nome, e a
    busca o refazia para os ~2.000 itens com nota a cada visita."""
    return _texto_busca(_nome_para_busca(nome, name_fmt))


_PALAVRAS_COLETA: dict = {}  # idioma -> (versão da coleta, palavras)


def _palavras_da_coleta(scan: "dict | None") -> frozenset:
    """Palavras dos nomes dos itens com nota, para o "Você quis dizer".
    Guardadas por coleta e idioma (26/12): cada busca sem resultado as
    refazia, e na VM isso levava mais de 1 s."""
    versao, idioma = scan_store.versao(scan), i18n.ingles()
    guardado = _PALAVRAS_COLETA.get(idioma)
    if versao is not None and guardado and guardado[0] == versao:
        return guardado[1]
    palavras = catalogo.palavras_de(
        _texto_pesquisavel(r["name"], localize_name(r["name"]))
        for r in (scan or {}).get("results") or [] if r.get("name"))
    if versao is not None:
        _PALAVRAS_COLETA[idioma] = (versao, palavras)
    return palavras


def aquecer_busca() -> None:
    """Deixa pronto o que a 1ª busca montava na hora (26/12): o índice do
    catálogo, o texto dos itens com nota nos dois idiomas e as palavras do
    "Você quis dizer"."""
    catalogo.preparar_busca()
    for r in (scan_store.load_last_scan() or {}).get("results") or []:
        nome = r.get("name")
        if nome:
            _texto_pesquisavel(nome, _localize_name_pt(nome))
            _texto_pesquisavel(nome, nome)
    _palavras_da_coleta(scan_store.load_last_scan())
    catalogo._vocabulario()


# Listas prontas de /guias e /caixas (26/12). Cada visita refazia a conta com
# os ~2.000 itens: 1,5 a 2,4 s na VM, com picos de 9 s. Vale para a MESMA
# coleta (`scan_store.versao`), os mesmos preços de loja, a
# mesma moeda e o mesmo idioma, por até 15 min (os textos dizem "há N h").
_LISTAS_TTL_S = 15 * 60
_LISTAS_PRONTAS: dict = {}


def _lista_pronta(nome: str, scan: "dict | None", montar):
    """`montar()` guardado. Quem recebe só lê: não altere o resultado."""
    coleta = scan_store.versao(scan)
    if coleta is None:
        return montar()
    try:
        lojas = precos_lojas._arq_banco().stat().st_mtime_ns
    except OSError:
        lojas = 0
    chave = (nome, fmt.moeda_atual(), i18n.ingles())
    versao = (coleta, lojas, tuple(p["slug"] for p in afiliados.ativos()))
    agora = time.time()
    guardada = _LISTAS_PRONTAS.get(chave)
    if (guardada and guardada[0] == versao
            and 0 <= agora - guardada[1] < _LISTAS_TTL_S):
        return guardada[2]
    dados = montar()
    _LISTAS_PRONTAS[chave] = (versao, agora, dados)
    return dados


def _quando_comparacao(atual: "dict | None", anterior: "dict | None") -> dict:
    """Datas das duas fotos do Top 20 comparadas no Ranking. Crítica 29/11:
    as fotos ficam a ~22-24 h uma da outra e podem cair no mesmo dia --
    saía "de 27/11 para 27/11". No mesmo dia, vai também a hora."""
    def dia(snap):
        return fmt.data_hora_br(snap["ts"])[:5] if snap else None

    def dia_hora(snap):
        d = fmt.data_hora_br(snap["ts"])
        return f"{d[:5]}, {int(d[11:13])}h{d[14:16]}"

    a, b = dia(atual), dia(anterior)
    if a and b and a == b:
        a, b = dia_hora(atual), dia_hora(anterior)
    return {"atual_quando": a, "anterior_quando": b}


_ABAS_VISIVEIS = 3


def _abas_categoria(
    categorias: list,
    contagem: dict,
    sel: "str | None",
    somente_catalogo: "set[str] | None" = None,
) -> dict:
    """Abas de categoria da home (crítica 29/11: 9 abas à vista). Ficam à
    vista as 3 maiores (priorizando categorias com nota) e a escolhida, na
    ordem de sempre; o resto vai para "Mais categorias". Sobrando só 1,
    mostra todas (o botão não vale)."""
    so_cat = somente_catalogo or set()
    abas = [c for c in categorias if contagem.get(c) or c == sel]
    maiores = set(
        sorted(abas, key=lambda c: (1 if c in so_cat else 0, -contagem.get(c, 0), c))[:_ABAS_VISIVEIS]
    )
    visiveis = [c for c in abas if c in maiores or c == sel]
    extras = [c for c in abas if c not in visiveis]
    if len(extras) <= 1:
        visiveis, extras = abas, []
    return {"abas_visiveis": visiveis, "abas_extras": extras}


def _tendencia_do_historico(hist: list) -> "str | None":
    if len(hist) < 2:
        return None
    anterior, atual = hist[-2]["price"], hist[-1]["price"]
    if not anterior or atual == anterior:
        return None
    pct = (atual - anterior) / anterior * 100
    if round(abs(pct), 1) < 0.1:
        return None
    if atual > anterior:
        return "alta"
    if atual < anterior:
        return "baixa"
    return None


def _variacao_pct_do_historico(hist: list) -> "float | None":
    """Variação % entre os 2 últimos preços registrados -- o mesmo par que
    `_tendencia_do_historico` compara. Só "Subiu"/"Caiu" não dizia quanto:
    uma oscilação de centavos e uma de 30% apareciam iguais na tabela."""
    if len(hist) < 2:
        return None
    anterior, atual = hist[-2]["price"], hist[-1]["price"]
    if not anterior or atual == anterior:
        return None
    pct = (atual - anterior) / anterior * 100
    if round(abs(pct), 1) < 0.1:
        return None
    return pct


_PONTOS_NO_FIM_RE = re.compile(r"\s*\(([+-]\d+(?:\.\d+)?)\)\s*$")


def _motivo_da_nota(c: dict) -> "str | None":
    """O motivo que combina com a nota, para a linha de uma lista (18/12,
    verdade de rótulo): `reasons` só traz os fatores que SOMARAM pontos,
    e uma cápsula com nota 0 mostrava "+10 pts". Nota fraca (< 45) mostra
    o fator que mais tirou pontos (do extrato); as outras, o 1º motivo de
    sempre. Nota fraca sem fator negativo: nenhum motivo."""
    motivos = [m for m in (c.get("reasons") or []) if isinstance(m, str) and m]
    nota = c.get("score")
    if not isinstance(nota, (int, float)) or nota >= 45:
        return motivos[0] if motivos else None
    negativos = [b for b in (c.get("breakdown") or [])
                 if isinstance(b, dict) and b.get("label")
                 and isinstance(b.get("delta"), (int, float)) and b["delta"] < 0]
    if not negativos:
        return None
    return min(negativos, key=lambda b: b["delta"])["label"]


def _motivo_fmt(texto: "str | None") -> str:
    """"Preço 22% abaixo do típico (+26)" -> "... · +26 pts". O número
    entre parênteses é a contribuição do fator pra nota, mas solto assim
    lia como outra porcentagem. Só reformata a exibição; o rótulo
    original continua vindo de `signals` (compartilhado com o app).

    Casa decimal opcional no número -- `signals.enhanced_score` usa uma
    casa (em vez de arredondar pra "0") quando a contribuição de um
    fator é pequena o bastante pra virar "(+0)"/"(-0)" no inteiro, que
    lia como contradição (0 pontos, mas pintado de verde/vermelho).

    Espaços fixos (\\u00a0) entre "·", o número e "pts" -- achado
    2026-10-30: com espaço normal, a quebra de linha na coluna "Por
    quê" às vezes deixava só "pts" sozinho numa linha. Desde 2026-11-14
    o espaço ANTES do "·" também é fixo: com ele normal, a quebra caía
    ali e a linha de baixo começava com "· +20 pts" solto. Agora a
    última palavra do motivo desce junto ("comprar · +20 pts")."""
    if not texto:
        return ""
    return _PONTOS_NO_FIM_RE.sub(" · \\1 pts", _janela_do_preco_maximo(i18n.traduzir(texto)))


def _tamanho_fmt(bytes_: int) -> str:
    """"1,2 MB"/"340 KB" -- só pro painel admin, não precisa de precisão."""
    valor = float(bytes_)
    for unidade in ("B", "KB", "MB", "GB"):
        if valor < 1024 or unidade == "GB":
            return (f"{valor:.1f} {unidade}".replace(".", ",")
                    if unidade != "B" else f"{int(valor)} B")
        valor /= 1024
    return f"{valor:.1f} GB".replace(".", ",")


def _disco_info() -> dict:
    """Espaço em disco da partição de `DATA_DIR` + tamanho dos arquivos
    de registro -- pensado pra avisar ANTES de faltar espaço pros
    backups, não depois (achado: numa VM pequena, 1-2GB livres somem
    rápido com `ssr_cache`/backups acumulando)."""
    try:
        uso = shutil.disk_usage(DATA_DIR)
        livre_pct = round(100 * uso.free / uso.total, 1) if uso.total else 0.0
    except OSError:
        uso = None
        livre_pct = None
    def _tamanho_pasta(pasta: Path) -> int:
        if not pasta.exists():
            return 0
        total_b = 0
        try:
            for p in pasta.iterdir():
                try:
                    if p.is_file():
                        total_b += p.stat().st_size
                except OSError:
                    continue
        except OSError:
            return 0
        return total_b

    def _tamanho_arquivo(p: Path) -> int:
        try:
            return p.stat().st_size if p.exists() else 0
        except OSError:
            return 0

    db_tamanho = _tamanho_arquivo(db_backup._DB_PATH)
    backups_tamanho = _tamanho_pasta(db_backup._BACKUP_DIR)
    catalogo_tamanho = _tamanho_arquivo(catalogo._caminho_banco())
    notas_tamanho = _tamanho_arquivo(notas_historico._caminho())
    icones_tamanho = _tamanho_pasta(icon_cache._CACHE_DIR)
    og_cache_tamanho = _tamanho_pasta(og_cards._dir_cache())
    return {
        "livre_fmt": _tamanho_fmt(uso.free) if uso else "—",
        "total_fmt": _tamanho_fmt(uso.total) if uso else "—",
        "livre_pct": livre_pct,
        "db_fmt": _tamanho_fmt(db_tamanho),
        "backups_fmt": _tamanho_fmt(backups_tamanho),
        "catalogo_fmt": _tamanho_fmt(catalogo_tamanho),
        "notas_fmt": _tamanho_fmt(notas_tamanho),
        "icones_fmt": _tamanho_fmt(icones_tamanho),
        "og_cache_fmt": _tamanho_fmt(og_cache_tamanho),
    }


def _resumo_usuarios_admin(
    path: "Path | str | None" = None,
    now: "float | None" = None,
    limite: int = 50,
) -> dict:
    """Resumo operacional das contas com login Steam para o painel /admin.

    Lê apenas `users` e contagens agregadas de `user_data` (portfólio,
    watchlist, webhook) sem nunca expor valores pagos ou lucro individual.
    """
    vazio = {
        "total": 0,
        "ativos_24h": 0,
        "ativos_7d": 0,
        "ativos_30d": 0,
        "novos_24h": 0,
        "novos_7d": 0,
        "novos_30d": 0,
        "com_portfolio": 0,
        "com_watchlist": 0,
        "com_webhook": 0,
        "ultimo_login_txt": None,
        "grafico_novos": "",
        "contas": [],
        "exibidas": 0,
    }
    p = Path(path) if path is not None else db_backup._DB_PATH
    if not p.exists():
        return vazio
    agora = time.time() if now is None else float(now)
    conn = None
    try:
        conn = sqlite3.connect(str(p), timeout=3.0)
        conn.execute("PRAGMA busy_timeout=3000")
        linhas = conn.execute(
            "SELECT steamid, persona_name, created_ts, last_login_ts "
            "FROM users "
            "ORDER BY COALESCE(last_login_ts, created_ts, 0) DESC"
        ).fetchall()
        try:
            dados_rows = conn.execute(
                "SELECT steamid, kind, payload FROM user_data "
                "WHERE kind IN ('portfolio', 'watchlist', 'webhook')"
            ).fetchall()
        except sqlite3.Error:
            dados_rows = []
    except sqlite3.Error:
        return vazio
    finally:
        if conn is not None:
            conn.close()

    if not linhas:
        return vazio

    itens_por_conta: dict[str, int] = {}
    watch_contas: set[str] = set()
    webhook_contas: set[str] = set()
    for sid, kind, payload in dados_rows:
        try:
            obj = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if kind == "portfolio" and isinstance(obj, list):
            if obj:
                itens_por_conta[sid] = len(obj)
        elif kind == "watchlist" and isinstance(obj, list) and obj:
            watch_contas.add(sid)
        elif kind == "webhook":
            url = obj.get("url") if isinstance(obj, dict) else obj
            if isinstance(url, str) and url.strip():
                webhook_contas.add(sid)

    corte_24h = agora - 86400
    corte_7d = agora - 7 * 86400
    corte_30d = agora - 30 * 86400
    ativos_24h = ativos_7d = ativos_30d = 0
    novos_24h = novos_7d = novos_30d = 0
    ultimo_login_ts: float | None = None
    novos_por_dia: dict[date, int] = {}
    contas: list[dict] = []

    for sid, nome, created_ts, last_login_ts in linhas:
        sid_str = str(sid or "")
        cts = float(created_ts) if isinstance(created_ts, (int, float)) else None
        lts = float(last_login_ts) if isinstance(last_login_ts, (int, float)) else cts
        if lts is not None:
            if ultimo_login_ts is None or lts > ultimo_login_ts:
                ultimo_login_ts = lts
            if lts >= corte_24h:
                ativos_24h += 1
            if lts >= corte_7d:
                ativos_7d += 1
            if lts >= corte_30d:
                ativos_30d += 1
        if cts is not None:
            if cts >= corte_24h:
                novos_24h += 1
            if cts >= corte_7d:
                novos_7d += 1
            if cts >= corte_30d:
                novos_30d += 1
            dia = datetime.fromtimestamp(cts, tz=fmt.FUSO_BR).date()
            novos_por_dia[dia] = novos_por_dia.get(dia, 0) + 1
        if len(contas) < max(1, int(limite)):
            n_itens = itens_por_conta.get(sid_str, 0)
            tem_w = sid_str in watch_contas
            tem_wh = sid_str in webhook_contas
            uso_partes = []
            if n_itens:
                uso_partes.append(f"{n_itens} {'item' if n_itens == 1 else 'itens'}")
            if tem_w:
                uso_partes.append("alertas")
            if tem_wh:
                uso_partes.append("Discord")
            contas.append({
                "steamid": sid_str,
                "perfil_url": (f"https://steamcommunity.com/profiles/{sid_str}"
                               if sid_str.isdigit() else None),
                "nome": (str(nome).strip() if nome else "") or "Sem nome",
                "criado_em": (datetime.fromtimestamp(cts, tz=fmt.FUSO_BR)
                              .strftime("%d/%m/%Y") if cts is not None else "—"),
                "ultimo_login": (scan_store.idade_txt(lts, now=agora)
                                 if lts is not None else "—"),
                "itens_portfolio": n_itens,
                "tem_watchlist": tem_w,
                "tem_webhook": tem_wh,
                "uso_resumo": " · ".join(uso_partes) if uso_partes else "—",
            })

    grafico_novos = ""
    if len(novos_por_dia) >= 2:
        hoje = datetime.fromtimestamp(agora, tz=fmt.FUSO_BR).date()
        inicio_janela = max(min(novos_por_dia), hoje - timedelta(days=29))
        dias_serie = []
        d_atual = inicio_janela
        while d_atual <= hoje:
            dias_serie.append((d_atual, novos_por_dia.get(d_atual, 0)))
            d_atual += timedelta(days=1)
        if len(dias_serie) >= 2:
            grafico_novos = charts.bar_chart_svg(
                [q for _d, q in dias_serie],
                [d.strftime("%d/%m") for d, _q in dias_serie],
                [f"{d.strftime('%d/%m/%Y')} — {q} "
                 f"{'nova conta' if q == 1 else 'novas contas'}"
                 for d, q in dias_serie],
                aria_label="Novas contas por dia",
            )

    sids_validos = {str(r[0] or "") for r in linhas}
    return {
        "total": len(linhas),
        "ativos_24h": ativos_24h,
        "ativos_7d": ativos_7d,
        "ativos_30d": ativos_30d,
        "novos_24h": novos_24h,
        "novos_7d": novos_7d,
        "novos_30d": novos_30d,
        "com_portfolio": sum(1 for s in itens_por_conta if s in sids_validos),
        "com_watchlist": sum(1 for s in watch_contas if s in sids_validos),
        "com_webhook": sum(1 for s in webhook_contas if s in sids_validos),
        "ultimo_login_txt": (scan_store.idade_txt(ultimo_login_ts, now=agora)
                             if ultimo_login_ts is not None else None),
        "grafico_novos": grafico_novos,
        "contas": contas,
        "exibidas": len(contas),
    }


_RISCO_LABELS = {"low": "Baixo", "medium": "Médio", "high": "Alto"}

# `signals.liquidity_depth()` já calcula isto em todo scan (dias de
# listagens no ritmo atual) mas não aparecia em lugar nenhum da UI até
# 2026-11-02 -- achado numa pesquisa de como outros sites de skin
# expõem liquidez. Rótulo só pra exibição; a lógica/faixas já vêm
# prontas de `signals.py`.
_LIQUIDEZ_LABELS = {
    "muito_liquido": "Muito líquida",
    "liquido": "Líquida",
    "moderado": "Moderada",
    "fino": "Baixa liquidez",
    "iliquido": "Ilíquida",
}


def _liquidez_label(band: "str | None") -> str:
    return i18n.t(_LIQUIDEZ_LABELS[band]) if band in _LIQUIDEZ_LABELS else ""


_PONTOS_NO_FIM = re.compile(r"\s*\([+\-\u2212]?\d+(?:[.,]\d+)?\)\s*$")


def _pontos_fmt(delta) -> str:
    """Etiqueta de pontos do "Por quê": "+20", "−15" (sinal de menos de
    verdade) ou "0" -- fatores fracionários (-0.3) arredondam."""
    try:
        n = round(float(delta or 0))
    except (TypeError, ValueError):
        n = 0
    return f"+{n}" if n > 0 else (f"\u2212{-n}" if n < 0 else "0")


def _motivo_pontos(label: "str | None") -> str:
    """"Preço 22% abaixo do típico (+26)" -> "+26" (sinal de menos de
    verdade no negativo); "" quando o motivo não traz pontos. É a etiqueta
    dos motivos do destaque da home, igual à do "Por quê" do item."""
    m = _PONTOS_NO_FIM_RE.search(label or "")
    return _pontos_fmt(m.group(1)) if m else ""


# Os dois "maiores preços" da nota usam janelas diferentes: o rel_ath
# olha a série inteira e o drawdown só os últimos 90 dias. Com os rótulos
# de `signals` ("já registrado" x "recente"), "Está em 3% do maior preço já
# registrado" e "58% abaixo do maior preço recente" pareciam se contradizer
# (pedido do usuário, 11/12). Só a exibição muda; `signals` e a nota não.
_PRECO_MAXIMO_TROCAS = (
    ("do maior preço já registrado", "do maior preço histórico"),
    ("maior preço recente", "maior preço dos últimos 90 dias"),
    ("the recent high", "the 90-day high"),
)
_PRECO_HISTORICO_RE = re.compile(
    r"(?:do maior preço histórico|of the all-time high)$")


def _janela_do_preco_maximo(texto: str, preco_max_fmt: "str | None" = None) -> str:
    for antes, depois in _PRECO_MAXIMO_TROCAS:
        if antes in texto:
            texto = texto.replace(antes, depois)
    if preco_max_fmt and _PRECO_HISTORICO_RE.search(texto):
        texto = f"{texto} ({preco_max_fmt})"
    return texto


def _motivo_sem_pontos(label: "str | None",
                       preco_max_fmt: "str | None" = None) -> str:
    """"Mais gente querendo comprar (+20)" -> "Mais gente querendo
    comprar": no "Por quê" os pontos vão numa etiqueta própria.

    `preco_max_fmt` (só na página do item) põe o maior preço histórico ao
    lado do motivo "Está em X% do maior preço histórico"."""
    return _janela_do_preco_maximo(
        i18n.traduzir(_PONTOS_NO_FIM.sub("", label or "")), preco_max_fmt)


_STATUS_PT = {
    "discontinued": "Descontinuada",
    "rare": "Rara",
    "active": "Ativa",
    "collection": "Coleção",
}


_SAIDA_REGISTRADA = re.compile(r"aposentada em \d{2}/\d{2}/\d{4}", re.I)


def _situacao_e_ano(nome: str, resto: str) -> "tuple[str, str]":
    """("Descontinuada", "2015"): a situação da caixa e o ano de lançamento."""
    status, _, ano = resto.rstrip(")").partition(", ")
    status = status.strip()
    if _SAIDA_REGISTRADA.fullmatch(status):
        status = "descontinuada"
        ano = str(cases.case_status(nome).get("year") or "")
    status_pt = _STATUS_PT.get(status.lower(), status[:1].upper() + status[1:])
    return i18n.traduzir(status_pt), ano


def _ficha_da_caixa(case_label: "str | None",
                    item_name: "str | None" = None) -> "dict | None":
    """{situacao, ano} quando o item É a própria caixa ou cápsula (29/12,
    pedido do usuário): a página dela mostra uma ficha com um dado por
    coluna, no lugar da frase corrida."""
    nome, _sep, resto = (case_label or "").partition(" (")
    if not resto or nome != item_name:
        return None
    situacao, ano = _situacao_e_ano(nome, resto)
    return {"situacao": situacao, "ano": ano} if situacao else None


def _situacao_da_caixa(nome: str, resto: str) -> str:
    """"Descontinuada · lançada em 2015", no mesmo formato para toda caixa.

    29/12: o ano de `cases.py` é o de LANÇAMENTO; "Descontinuada · 2015"
    dizia que a caixa saiu do jogo em 2015. E a que tem data de saída
    registrada aparecia em outro formato ("Aposentada em 11/03/2026"); o dia
    da saída fica na página do item."""
    texto, ano = _situacao_e_ano(nome, resto)
    return f"{texto} · {i18n.t('lançada em {ano}', ano=ano)}" if (texto and ano) else texto


def _rotulo_caixa(case_label: "str | None",
                  item_name: "str | None" = None) -> str:
    """Traduz o nome da caixa em "X Case (descontinuada, lançada em 2014)" com o mesmo
    `localize_name` da coluna Item -- sem isso a linha mostrava "Caixa
    CS:GO Weapon" no nome e "CS:GO Weapon Case" ao lado.

    Com `item_name` igual à própria caixa/cápsula, devolve só o status
    ("Descontinuada · lançada em 2024"): repetir o nome que já está na
    coluna Item ocupava a célula sem dizer nada novo."""
    if not case_label:
        return ""
    nome, _sep, resto = case_label.partition(" (")
    if not resto:
        return localize_name(nome)
    situacao = _situacao_da_caixa(nome, resto)
    if item_name and nome == item_name:
        return situacao
    situacao = situacao[:1].lower() + situacao[1:].replace(" · ", ", ")
    return f"{localize_name(nome)} ({situacao})"


def _rotulo_caixa_partes(case_label: "str | None",
                         item_name: "str | None" = None) -> "tuple[str, str]":
    """(nome da caixa, "Descontinuada · lançada em 2019") para a lista: o selo guarda
    só o status, e o nome fica em texto comum ao lado (crítica 29/11, 3ª
    rodada: o selo com "Caixa Prisma (descontinuada, 2019)" inteiro partia
    "descontinuad/a" na coluna estreita). Nome vazio quando o item é a
    própria caixa."""
    if not case_label:
        return "", ""
    nome, _sep, resto = case_label.partition(" (")
    return ("" if (item_name and nome == item_name) else localize_name(nome),
            _situacao_da_caixa(nome, resto) if resto else "")


def _rotulo_caixa_curto(case_label: "str | None",
                        item_name: "str | None" = None) -> str:
    """Versão concisa de `_rotulo_caixa` para cartões da vitrine onde o espaço
    é compacto. Remove prefixos óbvios como "Caixa de Armas do ", "Caixa ", etc.,
    mostrando apenas o nome distintivo e o ano (ex: "Bravo · 2013", "Prisma",
    "Sonhos e Pesadelos"). O atributo title no HTML mantém o nome completo."""
    rotulo = _rotulo_caixa(case_label, item_name)
    if not rotulo:
        return ""
    nome, sep, resto = rotulo.partition(" (")
    curto = re.sub(
        r"^(Caixa de Armas da Operação|Caixa da Operação|Caixa Operação|Caixa de Armas do|Caixa de Armas|Caixa de|Caixa|Cápsula de Autógrafos de|Cápsula de Autógrafo de|Cápsula de|Coleção da Operação|Coleção de|Coleção|The)\s+",
        "",
        nome,
        flags=re.I,
    )
    curto = re.sub(r"^(Operação da|Operação de|Operação|Operation)\s+", "", curto, flags=re.I)
    curto = re.sub(r"\s+(Case|Collection)$", "", curto, flags=re.I).strip()
    if resto:
        return f"{curto} · {resto.rstrip(')').split(', ')[0]}"
    return curto


# Maior palavra real conhecida logo após o "|" num nome de item (ex.
# "Asiimov", "Redline", "Doppler") fica bem abaixo disto -- serve só de
# limite de segurança (ver docstring de `_titulo_sem_pipe_orfao`).
_PIPE_COLADO_MAX = 20


def _titulo_sem_pipe_orfao(nome_fmt: "str | None") -> Markup:
    """Cola o "|" na palavra seguinte -- só pros títulos grandes (hero
    da home, h1 da página do item). Sem isso, o nome quebra de linha
    logo depois do separador "|" (ex. "Five-SeveN |" numa linha,
    "Monkey Business" na outra): a barra sozinha no fim da linha lê
    mal. Espaço duro (\xa0) sozinho NÃO resolve -- testado ao vivo: o
    motor de layout ainda abre uma quebra bem ali, com ou sem
    text-wrap:balance/overflow-wrap:anywhere na regra. Só um <span>
    com white-space:nowrap (.pipe-colado no CSS) prende os dois de
    verdade -- mas `white-space:nowrap` NÃO tem fallback de overflow
    (testado: nem `overflow-wrap:break-word` o destrava), então um
    nome fora do padrão (sem espaço nenhum ali) vazaria da caixa.
    `_PIPE_COLADO_MAX` existe só por isso: fora do comum, cai pro texto
    normal (ainda quebra mal, mas não estoura layout). Escopado nesta
    função, não em `localize_name`, de propósito -- name_fmt alimenta a
    API JSON e o texto que "Copiar nome" cola na área de transferência;
    HTML ali mudaria o contrato dos dois sem necessidade."""
    if not nome_fmt:
        return Markup("")
    antes, sep, depois = nome_fmt.partition("| ")
    if not sep:
        return Markup.escape(nome_fmt)
    palavra, _, resto = depois.partition(" ")
    if len(palavra) > _PIPE_COLADO_MAX:
        return Markup.escape(nome_fmt)
    pedaco = Markup('<span class="pipe-colado"><span class="titulo-pipe">|</span>\xa0{}</span>').format(palavra)
    return Markup("{}{}{}{}").format(antes, pedaco, " " if resto else "", resto)


# Em inglês (07/12) o nome é o do Mercado: o desgaste vem com o nome
# original e também desce para a linha menor.
_DESGASTE_RE = re.compile(
    r"\s+(\((?:Nova de Fábrica|Pouco Usada|Testada em Campo|Bem Desgastada|Veterana de Guerra"
    r"|Factory New|Minimal Wear|Field-Tested|Well-Worn|Battle-Scarred)\))$"
)


def _id_html(texto) -> str:
    """Texto (ou Markup com <span>) -> id HTML seguro: só letras sem
    acento, números e hífen. O título do destaque vem com spans
    (pipe colado, desgaste); usado cru no id, as aspas do span fechavam
    o atributo e o HTML vazava na tela (04/12)."""
    import re
    import unicodedata
    plano = Markup(str(texto or "")).striptags()
    plano = unicodedata.normalize("NFKD", plano).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", plano.lower()).strip("-") or "titulo"


def _titulo_com_desgaste(nome_fmt: "str | None") -> Markup:
    """Aplica `_titulo_sem_pipe_orfao` e separa o desgaste final em
    `<span class="titulo-desgaste">` para hierarquia tipográfica mais limpa
    na Vitrine e no hero do item, mantendo o texto completo no DOM."""
    if not nome_fmt:
        return Markup("")
    m = _DESGASTE_RE.search(nome_fmt)
    if not m:
        return _titulo_sem_pipe_orfao(nome_fmt)
    base = _titulo_sem_pipe_orfao(nome_fmt[:m.start()])
    desgaste = m.group(1)
    return Markup('{0} <span class="titulo-desgaste">{1}</span>').format(base, desgaste)


_MESES_PT = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro")


def _sobra_de_100() -> str:
    """"R$ 87": o que sobra de uma venda de R$ 100 (29/12), da mesma taxa das
    contas do site. Saldo que não se saca: ajuda oficial da Steam
    (61F0-72B7-9A18-C70B, lida em 29/12)."""
    return f"R$\u00a0{portfolio.net_proceeds(100):.0f}"


def _dia_do_preco(ts) -> str:
    """"29/12/2026" (Brasília), para a imagem de prévia, que é sempre em português."""
    try:
        return datetime.fromtimestamp(float(ts), tz=fmt.FUSO_BR).strftime("%d/%m/%Y")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _idade_do_preco(item: dict, hist: "list[dict] | None") -> "str | None":
    """"há 6 h" do preço do item: a hora do dado quando ele vem do
    Skinstrack (`coletado_em` = updated_at da fonte); senão, o último
    ponto do histórico, como sempre."""
    coletado = item.get("coletado_em")
    # CSMarketAPI (01/12) também: `coletado_em` é a hora do dado na fonte.
    if item.get("fonte") in ("skinstrack", "csmarket") and isinstance(coletado, (int, float)):
        return scan_store.idade_txt(coletado)
    return scan_store.idade_txt(hist[-1]["ts"]) if hist else None


# Mesma folga do rótulo "Preço do dia" do catálogo: a fonte renova 1x/dia.
_PRECO_FRESCO_S = 36 * 3600


# Vendas do dia ao lado da fila (bloco 85, 04/12). A página mostrava só
# "1.390 pedidos" de encomenda; sem as vendas, a fila parecia procura de
# verdade (caso da Desert Eagle | Blaze: 1 venda em 24 h). Só descreve o
# dado -- a nota não muda (pesos travados até o teste de 17/12). "Fila
# grande e pouca venda" = 100+ encomendas e 10x ou mais as vendas do dia.
_FILA_GRANDE_MIN = 100
_FILA_SOBRE_VENDAS = 10
# 06/12: "pouca venda" também precisa ser pouco em número. A Caixa de Luvas
# (1.482 vendas em 24 h e 441 mil encomendas) passava na razão de 10x e
# ganhava o aviso, que só faz sentido para quem vende quase nada.
_POUCA_VENDA_MAX = 50


def _int_br(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _negociacao_do_dia(item: dict, fila: "dict | None") -> "dict | None":
    """Bloco 93 (04/12): além de `texto` (frase inteira), devolve `partes`
    [(trecho, termo do Glossário ou None)] para o template ligar
    "encomendas" ao Glossário sem montar HTML aqui."""
    if item.get("fora_da_fonte"):
        # Valores antigos da Steam: não são "das últimas 24 h" (25/12).
        return None
    if item.get("fila_guardada_ts"):
        # Reserva por item (24/12): a fila é de até 3 dias atrás e as vendas
        # são média; não é uma leitura só.
        return None
    vendas = item.get("volume")
    if not isinstance(vendas, (int, float)) or isinstance(vendas, bool) or vendas < 0:
        return None
    vendas = int(vendas)
    # 31/12 (pedido do usuário): "Agora: N encomendas" afirmava um frescor que
    # a fonte não informa. A única hora que ela dá é a do preço, que já está ao
    # lado dele; aqui, tudo é "da última leitura", venha de onde vier.
    trechos = [[(f"{_int_br(vendas)} {'venda' if vendas == 1 else 'vendas'} em 24 h", None)]]
    pedidos = (fila or {}).get("pedidos")
    pedidos = (int(pedidos) if isinstance(pedidos, (int, float))
               and not isinstance(pedidos, bool) and pedidos >= 0 else None)
    if pedidos is not None:
        trechos.append([(f"{_int_br(pedidos)} ", None),
                        ("encomenda" if pedidos == 1 else "encomendas", "termo-encomenda")])
    oferta = item.get("supply")
    if isinstance(oferta, (int, float)) and not isinstance(oferta, bool) and oferta >= 0:
        trechos.append([(f"{_int_br(int(oferta))} à venda", None)])
    partes = [("Na última leitura: ", None)]
    for i, trecho in enumerate(trechos):
        if i:
            partes.append((" e " if i == len(trechos) - 1 else ", ", None))
        partes.extend(trecho)
    partes.append((".", None))
    contraste = (pedidos is not None and pedidos >= _FILA_GRANDE_MIN
                 and vendas < _POUCA_VENDA_MAX
                 and pedidos >= _FILA_SOBRE_VENDAS * max(vendas, 1))
    return {"texto": "".join(t for t, _ in partes), "partes": partes, "contraste": contraste}


# Variação do item do catálogo (bloco 81, 04/12): uma linha de texto, não
# gráfico (página enxuta, pedido de 21/11). Janela de até 7 dias; precisa
# de pelo menos 2 dias de diferença entre o primeiro e o último ponto.
_VARIACAO_DIAS = 7
_VARIACAO_MIN_DIAS = 2
_VARIACAO_ESTAVEL_PCT = 1.0


def _posicao_na_faixa(preco: float | None, precos: list[float]) -> float | None:
    """Posição (0 a 100) do preço de hoje entre o mínimo e o máximo do período.

    None quando não dá para desenhar: sem preço, menos de 3 pontos, tudo
    igual, ou preço de hoje fora da faixa guardada.
    """
    if not preco or len(precos) < 3:
        return None
    menor, maior = min(precos), max(precos)
    if maior <= menor or not menor * 0.999 <= preco <= maior * 1.001:
        return None
    return round(min(100.0, max(0.0, (preco - menor) / (maior - menor) * 100)), 1)


def _variacao_do_catalogo(nome: str, agora: "float | None" = None) -> "str | None":
    """"Nos últimos 7 dias, o menor anúncio subiu 3,1%." pelo histórico
    diário que o worker guarda do mercado inteiro (fonte_skinstrack). Compara
    só pontos da própria série (mesma fonte e conversão). None sem dado."""
    try:
        from lodout import fonte_skinstrack
        pontos = fonte_skinstrack.serie(nome)
    except Exception:
        return None
    agora = time.time() if agora is None else agora
    pontos = [p for p in pontos if isinstance(p[1], (int, float)) and p[1] > 0]
    # Conta do último preço, como em /mercado (01/01/2027): contando de agora, à
    # noite o primeiro dia saía e a mesma skin tinha 56% lá e 15% aqui. Preço
    # parado há mais de 3 dias segue contando de agora.
    if pontos and 0 <= agora - pontos[-1][0] <= 3 * 86400:
        agora = pontos[-1][0]
    janela = [p for p in pontos if p[0] >= agora - (_VARIACAO_DIAS + 0.5) * 86400]
    if len(janela) < 2 or janela[-1][0] - janela[0][0] < _VARIACAO_MIN_DIAS * 86400:
        return None
    pct = (janela[-1][1] - janela[0][1]) / janela[0][1] * 100
    dias = round((janela[-1][0] - janela[0][0]) / 86400)
    # datetime, não time.strftime: a regressão visual troca o `time` deste
    # módulo por um relógio fixo que só tem time().
    from datetime import datetime as _dt
    quando = (f"Nos últimos {dias} dias" if dias >= _VARIACAO_DIAS
              else "Desde " + _dt.fromtimestamp(janela[0][0]).strftime("%d/%m"))
    if abs(pct) < _VARIACAO_ESTAVEL_PCT:
        return f"{quando}, o menor anúncio ficou estável (variação abaixo de 1%)."
    verbo = "subiu" if pct > 0 else "caiu"
    valor = f"{abs(pct):.1f}".replace(".", ",")
    return f"{quando}, o menor anúncio {verbo} {valor}%."


# 07/12 (pedido do usuário): o preço das lojas parceiras aparece no bloco
# "Onde comprar". A Tradeit fica só com o link (decisão do usuário: o preço
# dela costuma ser quase o dobro do da Steam).
_LOJAS_COM_PRECO = frozenset(precos_lojas.LOJAS_API) | frozenset(precos_lojas.LOJAS_ARQUIVO)


def _melhor_desconto_por_item(
    candidatos: "list[dict]",
    minimo_pct: float = 5.0,
    agora: "float | None" = None,
) -> "dict[str, dict]":
    """Encontra, em uma única leitura do SQLite de lojas, a loja parceira
    ativa mais barata que a Steam para cada candidato (`>= minimo_pct`%)."""
    ativos = [p for p in afiliados.ativos() if p["slug"] in _LOJAS_COM_PRECO]
    if not ativos or not candidatos:
        return {}
    slugs = [p["slug"] for p in ativos]
    nomes_loja = {p["slug"]: p["nome"] for p in ativos}
    nomes_itens = [c["name"] for c in candidatos if c.get("name")]
    try:
        lote = precos_lojas.precos_dos_itens(nomes_itens, slugs, agora=agora)
        cambio = catalogo.cambio() if lote else None
    except Exception:
        _logger.warning("preço das lojas (descontos): leitura falhou", exc_info=True)
        return {}
    if not lote or not cambio:
        return {}
    out: dict[str, dict] = {}
    for c in candidatos:
        nome = c.get("name")
        steam_brl = c.get("price")
        if not nome or not steam_brl or steam_brl <= 0:
            continue
        lojas_item = lote.get(nome)
        if not lojas_item:
            continue
        melhor = None
        for slug, pr in lojas_item.items():
            preco_reais = pr["usd"] * cambio
            if preco_reais <= 0 or preco_reais >= steam_brl:
                continue
            pct = round((1.0 - preco_reais / steam_brl) * 100.0, 1)
            if pct < minimo_pct:
                continue
            if melhor is None or preco_reais < melhor["preco_reais"]:
                melhor = {
                    "slug": slug,
                    "loja_nome": nomes_loja.get(slug, slug),
                    "preco_reais": preco_reais,
                    "preco_txt": (fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD"
                                  else fmt.brl(preco_reais)),
                    "preco_usd_txt": fmt.usd(pr["usd"]),
                    "desconto_pct": pct,
                    "desconto_int": int(round(pct)),
                    "idade_txt": scan_store.idade_txt(pr["ts"], now=agora),
                }
        if melhor is not None:
            out[nome] = melhor
    return out


def _lojas_por_item(candidatos: "list[dict]", scan: "dict | None" = None,
                    agora: "float | None" = None) -> "dict[str, list[dict]]":
    """Preços da Steam e das lojas parceiras de cada item da página, do menor
    ao maior (29/12: o preço do cartão abre esta lista). Uma leitura só do
    banco das lojas, sem rede. Item sem preço de loja de até 36 h, ou sem
    anúncio na Steam (o preço dela é antigo), fica de fora: nada muda nele."""
    ativos = {p["slug"]: p for p in afiliados.ativos() if p["slug"] in _LOJAS_COM_PRECO}
    if not ativos or not candidatos:
        return {}
    try:
        lote = precos_lojas.precos_dos_itens(
            [c["name"] for c in candidatos if c.get("name")], list(ativos), agora=agora)
        cambio = catalogo.cambio() if lote else None
    except Exception:
        _logger.warning("preço das lojas (cartões): leitura falhou", exc_info=True)
        return {}
    if not lote or not cambio:
        return {}
    out: "dict[str, list[dict]]" = {}
    for c in candidatos:
        nome, steam = c.get("name"), c.get("price")
        da_loja = lote.get(nome)
        if not da_loja or not steam or steam <= 0 or _sem_anuncio(c.get("supply"), None):
            continue
        ts = c.get("coletado_em") or (scan or {}).get("ts")
        linhas = [{"slug": "", "nome": "", "reais": float(steam), "preco_txt": fmt.brl(steam),
                   "idade": scan_store.idade_txt(ts, now=agora) if ts else ""}]
        for slug, pr in da_loja.items():
            reais = pr["usd"] * cambio
            linhas.append({
                "slug": slug, "nome": ativos[slug]["nome"], "logo": ativos[slug].get("logo"),
                "reais": reais,
                "preco_txt": fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD" else fmt.brl(reais),
                "pct": int(round((reais / steam - 1) * 100)),
                "idade": scan_store.idade_txt(pr["ts"], now=agora)})
        out[nome] = sorted(linhas, key=lambda x: x["reais"])
    return out


def _referencia_buff163(
    name: str,
    steam_brl: "float | None" = None,
    agora: "float | None" = None,
) -> "dict | None":
    """Referência global de liquidez na Buff163 (via Pricempire), lida só do
    SQLite local (zero chamada externa por visitante)."""
    try:
        precos = precos_lojas.precos_do_item(name, ["buff163"], agora=agora)
        pr = precos.get("buff163")
        cambio = catalogo.cambio() if pr else None
    except Exception:
        return None
    if not pr or not cambio:
        return None
    reais = pr["usd"] * cambio
    steam_premio_pct = None
    # Evita distorção do teto de anúncio da Steam (~R$ 8.000+)
    if steam_brl and 0 < float(steam_brl) <= 8000.0 and 0 < reais <= 8000.0:
        steam_premio_pct = int(round((float(steam_brl) / reais - 1.0) * 100.0))
    return {
        "preco_reais": reais,
        "preco_txt": fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD" else fmt.brl(reais),
        "preco_usd_txt": fmt.usd(pr["usd"]),
        "anuncios": pr.get("anuncios"),
        "steam_premio_pct": steam_premio_pct,
        "idade": scan_store.idade_txt(pr["ts"], now=agora),
    }





_CACHE_CONTAGEM_CAT: dict = {"chave": None, "dados": {}}
_CACHE_BASE_CANDIDATOS: dict = {"chave": None, "dados": ()}
_CACHE_SEM_CAT_PADRAO: dict = {"chave": None, "dados": ()}


def _base_candidatos_scan(scan: "dict | None") -> "list[dict]":
    """Cópias dos itens de `_base_guardada`, para quem altera."""
    return [dict(c) for c in _base_guardada(scan)]


def _base_guardada(scan: "dict | None") -> "tuple":
    """SÓ PARA LER (26/12): os próprios itens guardados, sem cópia. A busca
    copiava os ~2.000 três vezes por visita para mostrar 12.

    Cache em memória de `buy_candidates(scan["results"])` por identidade do
    scan carregado (~115 ms -> <1 ms na Home e abas de categoria)."""
    if not scan:
        return ()
    resultados = scan.get("results") or []
    chave = (
        id(recommendations.buy_candidates),
        scan_store.versao(scan),
        scan.get("ts"),
        len(resultados),
        resultados[0].get("name") if resultados else None,
        resultados[-1].get("name") if resultados else None,
    )
    if _CACHE_BASE_CANDIDATOS["chave"] != chave:
        calculados = recommendations.buy_candidates(
            resultados, owned_names=set(), limit=len(resultados) or 1
        )
        # Dados antes da chave: outra linha nunca lê a chave nova com o dado velho.
        _CACHE_BASE_CANDIDATOS["dados"] = tuple(calculados)
        _CACHE_BASE_CANDIDATOS["chave"] = chave
    return _CACHE_BASE_CANDIDATOS["dados"]


def _sem_categoria_padrao(scan: "dict | None", base_candidatos: "list[dict]") -> "list[dict]":
    """Cache da lista dedup/ordenada padrão (ordenar=nota, sem filtros extras)."""
    if not scan:
        return []
    resultados = scan.get("results") or []
    chave = (
        id(recommendations.buy_candidates),
        scan_store.versao(scan),
        scan.get("ts"),
        len(resultados),
        len(base_candidatos),
        resultados[0].get("name") if resultados else None,
        resultados[-1].get("name") if resultados else None,
    )
    if _CACHE_SEM_CAT_PADRAO["chave"] != chave:
        calc = _candidatos_filtrados(
            scan, None, None, None, "", "nota", None,
            com_historico=False, com_icone=False, formatar=False,
            base_candidatos=base_candidatos, dedup_skin=True,
            preco_min=None, arma="", completos_primeiro=True,
        )
        _CACHE_SEM_CAT_PADRAO["chave"] = chave
        _CACHE_SEM_CAT_PADRAO["dados"] = tuple(calc)
    return [dict(c) for c in _CACHE_SEM_CAT_PADRAO["dados"]]


def _preco_mono(texto) -> Markup:
    """Preço grande em mono (13/12): na fonte mono a vírgula e o ponto ocupam
    a largura de um dígito e o número parecia espaçado. Envolve os dois
    separadores num <span class="num-sep"> que o CSS estreita. Só formata:
    o texto lido (e copiado) é o mesmo."""
    from markupsafe import escape
    seguro = str(escape(texto or ""))
    return Markup(re.sub(r"(?<=\d)([.,])(?=\d)", r'<span class="num-sep">\1</span>', seguro))


def _milhar(n) -> str:
    """1127 -> "1.127" (inglês: "1,127")."""
    try:
        txt = f"{int(n):,}"
    except (TypeError, ValueError):
        return str(n)
    return txt if i18n.ingles() else txt.replace(",", ".")


def _dia_da_coleta(ts: "float | None", agora: "float | None" = None) -> "str | None":
    """"hoje", "ontem" ou None (mais antiga, ou sem hora), no horário de
    Brasília: o aviso curto (31/12) não pode dizer "hoje" da coleta de ontem."""
    if not isinstance(ts, (int, float)):
        return None
    dias = (datetime.fromtimestamp(time.time() if agora is None else agora, tz=fmt.FUSO_BR).date()
            - datetime.fromtimestamp(ts, tz=fmt.FUSO_BR).date()).days
    return {0: "hoje", 1: "ontem"}.get(dias)


def _frescor_coleta(scan: "dict | None", intervalo_horas: float,
                    agora: "float | None" = None) -> "dict | None":
    """Idade da coleta de preços que está no site, com um rótulo só para a
    home e o /status (11/12): antes, o /status dizia "Preços em dia" com
    a coleta de 15 h atrás. Atrasada = mesmo critério da faixa da home
    (2x o intervalo configurado)."""
    if not scan or not scan.get("ts"):
        return None
    agora = time.time() if agora is None else agora
    ts = float(scan["ts"])
    return {
        "quando": scan_store.idade_txt(ts, now=agora),
        "atrasada": (agora - ts) > intervalo_horas * 3600 * 2,
        # 31/12: o rótulo dizia "Coleta completa" sem olhar como ela saiu.
        "resultado": (reserva.estado() or {}).get("resultado"),
    }


def _contagem_catalogo_total(nomes_com_nota: "list[str]") -> "dict[str, int]":
    """Contagem por categoria do catálogo sem filtros, com cache em memória
    invalidado pelo mtime de `catalogo.sqlite3` e quantidade de itens com nota."""
    if not catalogo.tem_dados():
        return {}
    try:
        arq = catalogo._caminho_banco()
        mtime = arq.stat().st_mtime if arq.exists() else 0.0
    except OSError:
        arq, mtime = "", 0.0
    chave = (str(arq), mtime, len(nomes_com_nota))
    if _CACHE_CONTAGEM_CAT["chave"] == chave:
        return dict(_CACHE_CONTAGEM_CAT["dados"])
    dados = catalogo.contar_por_categoria({}, nomes_com_nota)
    _CACHE_CONTAGEM_CAT["chave"] = chave
    _CACHE_CONTAGEM_CAT["dados"] = dict(dados)
    return dados


def _enriquecer_buff163_lista(itens: "list[dict]", agora: "float | None" = None) -> bool:
    """Anexa `ref_buff163` em lote (1 leitura SQLite, zero chamada externa) em
    uma lista de itens com `name` e `price`. Retorna True se ao menos um item
    tiver diferença percentual Steam vs. Buff163 calculável."""
    if not itens:
        return False
    nomes = list(dict.fromkeys(it.get("name") for it in itens if it.get("name")))
    if not nomes:
        return False
    try:
        lote = precos_lojas.precos_dos_itens(nomes, ["buff163"], agora=agora)
        cambio = catalogo.cambio() if lote else None
    except Exception:
        return False
    if not lote or not cambio:
        return False
    usa_usd = fmt.moeda_atual() == "USD"
    tem_premio = False
    for it in itens:
        nome = it.get("name") or ""
        pr = (lote.get(nome) or {}).get("buff163")
        if not pr or not pr.get("usd") or float(pr["usd"]) <= 0:
            continue
        usd = float(pr["usd"])
        brl = usd * cambio
        steam_brl = it.get("price")
        premio = None
        if steam_brl and 0 < float(steam_brl) <= 8000.0 and 0 < brl <= 8000.0:
            premio = int(round((float(steam_brl) / brl - 1.0) * 100.0))
            tem_premio = True
        it["ref_buff163"] = {
            "preco_reais": brl,
            "preco_txt": fmt.usd(usd) if usa_usd else fmt.brl(brl),
            "steam_premio_pct": premio,
        }
    return tem_premio


def _itens_perto_da_buff163(
    candidatos: "list[dict]",
    limite: int = 40,
    agora: "float | None" = None,
) -> "list[dict]":
    """Itens acompanhados (dentro do teto normal da Steam) com o menor prêmio
    do Mercado da Steam frente à referência Buff163."""
    if not candidatos:
        return []
    nomes = [c["name"] for c in candidatos if c.get("name")]
    try:
        lote = precos_lojas.precos_dos_itens(nomes, ["buff163"], agora=agora)
        cambio = catalogo.cambio() if lote else None
    except Exception:
        return []
    if not lote or not cambio:
        return []
    out = []
    for c in candidatos:
        nome = c.get("name")
        steam_brl = c.get("price")
        if not nome or not steam_brl or not (0 < float(steam_brl) <= 8000.0):
            continue
        pr = (lote.get(nome) or {}).get("buff163")
        if not pr:
            continue
        buff_brl = pr["usd"] * cambio
        if not (0 < buff_brl <= 8000.0):
            continue
        premio = round((float(steam_brl) / buff_brl - 1.0) * 100.0, 1)
        if not (-15.0 <= premio <= 25.0):
            continue
        copia = dict(c)
        copia["buff163_cmp"] = {
            "preco_reais": buff_brl,
            "preco_txt": fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD" else fmt.brl(buff_brl),
            "preco_usd_txt": fmt.usd(pr["usd"]),
            "premio_pct": premio,
            "premio_int": int(round(premio)),
            "url_calc": url_for(
                "calculadora_page",
                steam=f"{float(steam_brl):.2f}",
                loja=f"{float(buff_brl):.2f}",
                item=nome,
            ),
        }
        out.append(copia)
    out.sort(key=lambda x: (x["buff163_cmp"]["premio_pct"], -(x.get("score") or 0)))
    return out[:limite]


def _parceiros_com_preco(name: str, agora: "float | None" = None) -> "list[dict]":
    """Parceiros ativos do item, com `preco_txt` e `preco_idade` quando a
    loja tem preço de até 36 h. Com preço vêm primeiro, do mais barato ao
    mais caro; sem preço ficam na ordem de sempre. Só lê o banco: abrir o
    item nunca consulta loja nenhuma."""
    parceiros = afiliados.links_do_item(name)
    slugs = [p["slug"] for p in parceiros if p["slug"] in _LOJAS_COM_PRECO]
    if not slugs:
        return parceiros
    try:
        precos = precos_lojas.precos_do_item(name, slugs, agora=agora)
        cambio = catalogo.cambio() if precos else None
    except Exception:
        _logger.warning("preço das lojas: leitura falhou", exc_info=True)
        return parceiros
    if not precos or not cambio:
        return parceiros
    for p in parceiros:
        pr = precos.get(p["slug"])
        if pr:
            p["preco_reais"] = pr["usd"] * cambio
            # Com o dólar escolhido, o preço da loja é o próprio dólar dela
            # (ida e volta por duas cotações mudaria o valor).
            p["preco_txt"] = (fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD"
                              else fmt.brl(p["preco_reais"]))
            p["preco_usd_txt"] = fmt.usd(pr["usd"])
            p["preco_idade"] = scan_store.idade_txt(pr["ts"], now=agora)
            p["preco_ts"] = pr["ts"]
    com = sorted((p for p in parceiros if "preco_reais" in p), key=lambda p: p["preco_reais"])
    return com + [p for p in parceiros if "preco_reais" not in p]


def _preco_fresco(item: dict, scan: "dict | None",
                  agora: "float | None" = None) -> bool:
    """O preço do item é de até 36 h? Item mantido de outra fonte
    (`fora_da_fonte`, ex.: preço da Steam de 27/11) nunca é. Sem
    `coletado_em`, vale a hora da coleta inteira. (Bloco 80, 04/12: o
    JSON-LD publicava esse preço velho como oferta de hoje.)"""
    if item.get("fora_da_fonte"):
        return False
    coletado = item.get("coletado_em") or (scan or {}).get("ts")
    if not isinstance(coletado, (int, float)):
        return False
    agora = time.time() if agora is None else agora
    return agora - float(coletado) < _PRECO_FRESCO_S


# Nomes das réguas do teste "para a frente" sem a fonte de cada período
# (05/12: o /api/health público não diz de onde vêm os preços).
_REGUA_PUBLICA = {
    "steam_pesos_antigos": "ate_21_11",
    "steam_pesos_novos": "de_22_a_29_11",
    "skinstrack_sem_livro": "em_30_11",
    "csmarket_livro_completo": "desde_01_12",
    "reserva_sem_livro": "dias_sem_fila",
    "reserva_por_item": "dias_fila_guardada",
    # 06/12: a contagem por série do para-frente (`fontes`) também dizia o
    # nome do fornecedor.
    "csmarket": "vendas_diarias",
}
# 06/12: o texto `moeda` do para-frente citava o fornecedor entre
# parênteses; qualquer nome de fornecedor em texto público sai daqui.
_NOME_FONTE_EM_TEXTO = re.compile(
    r"\s*\((?:CSMarketAPI|CSMarket|Skinstrack|CSGOTrader|Steam ?Data ?API|steamdata)\)"
    r"|\b(?:CSMarketAPI|CSMarket|Skinstrack|CSGOTrader|Steam ?Data ?API|steamdata)\b", re.IGNORECASE)


def _sem_nome_de_fonte(valor):
    if isinstance(valor, dict):
        return {_REGUA_PUBLICA.get(k, k): _sem_nome_de_fonte(v)
                for k, v in valor.items()}
    if isinstance(valor, list):
        return [_sem_nome_de_fonte(v) for v in valor]
    if isinstance(valor, str):
        return _NOME_FONTE_EM_TEXTO.sub("", valor)
    return valor


# Campos do item que contam os bastidores da coleta (06/12: a API pública
# devolvia `"fonte": "csmarket"` em cada item).
_CAMPOS_FORA_DA_API = ("fonte", "fonte_atrasada", "faltas_nota", "fila_guardada_ts",
                      "vendas_do_dia")


def _item_para_api(item: dict) -> dict:
    limpo = {k: v for k, v in item.items() if k not in _CAMPOS_FORA_DA_API}
    if isinstance(limpo.get("variantes"), list):
        limpo["variantes"] = [
            _item_para_api(v) if isinstance(v, dict) else v
            for v in limpo["variantes"]]
    return limpo


_REGRA_ROTULO = {
    "nota": "Maior nota", "mais_vendidos": "Mais vendidos em 7 dias",
    "mais_baratos": "Mais baratos", "mais_caros": "Mais caros",
    "mais_cairam_30d": "Mais caíram em 30 dias",
    "mais_subiram_30d": "Mais subiram em 30 dias",
}


def _medicao_da_nota() -> "list[dict]":
    """Linhas do quadro "A nota separa os itens?" do /admin (27/12)."""
    pf = backtest_diario.ler().get("para_frente")
    out = []
    for h in ("7", "30"):
        r = pf.get(h) if isinstance(pf, dict) else None
        m = r.get("dia_a_dia") if isinstance(r, dict) else None
        if not isinstance(m, dict) or not m.get("regras"):
            continue
        out.append({**m, "horizonte": h, "linhas": [
            {**m["regras"][k], "rotulo": rotulo}
            for k, rotulo in _REGRA_ROTULO.items() if k in m["regras"]]})
    return out


def _backtest_publico(dados: dict) -> dict:
    """O backtest sem a medição dia a dia (27/12): essa é só do /admin."""
    pf = dados.get("para_frente")
    if not isinstance(pf, dict):
        return dados
    return {**dados, "para_frente": {
        h: {k: v for k, v in r.items() if k != "dia_a_dia"} if isinstance(r, dict) else r
        for h, r in pf.items()}}


def saude_publica() -> dict:
    """O que qualquer um vê em /api/health (05/12)."""
    scan = scan_store.load_last_scan()
    return {
        "ok": True,
        "api_version": 2,
        "scan": {
            "disponivel": scan is not None,
            "idade_segundos": (
                round(time.time() - scan["ts"], 1) if scan else None),
            "itens": len(scan["results"]) if scan else 0,
        },
        "intervalo_horas_configurado": float(
            ambiente("WORKER_INTERVAL_HORAS", _INTERVALO_HORAS_DEFAULT)),
        "no_ar_desde": uptime.no_ar_desde(),
        # "A nota acertou no passado?" (backtest_diario.py): público por
        # decisão do usuário, sem o nome da fonte de cada régua.
        "backtest": _sem_nome_de_fonte(_backtest_publico(backtest_diario.ler())),
    }


def saude_completa() -> dict:
    """Tudo o que o /api/health mostrava até 05/12: só em /admin/saude e
    em `python -m lodout.public_site.saude` (workflow manutencao-vm ->
    saude). Pensado pra saber SE dá pra confiar no dado agora, não só se
    o processo está de pé (achado de 2026-10-25)."""
    ciclos = scan_store.load_historico_ciclos()
    ultimo_ciclo = ciclos[-1] if ciclos else None
    if ultimo_ciclo is not None:
        ultimo_ciclo = dict(ultimo_ciclo)
        ultimo_ciclo.update({
            "pausas_429": int(ultimo_ciclo.get("pausas_429") or 0),
            "encerrou_por_429": bool(ultimo_ciclo.get("encerrou_por_429")),
            "ciclo_completo": scan_store.ciclo_completo(ultimo_ciclo),
            "ciclo_sem_pausa": scan_store.ciclo_sem_pausa(ultimo_ciclo),
        })
    rodadas_top = scan_store.resumo_rodadas_top()
    dados = saude_publica()
    dados.update({
        "backtest": backtest_diario.ler(),
        "ultimo_ciclo_worker": ultimo_ciclo,
        # Cobertura da coleta (01/12): quantos vieram com preço novo e
        # quanto a fonte gastou, pra medir saúde sem olhar o container.
        "cobertura": _cobertura_coleta(ultimo_ciclo),
        # Catálogo amplo (plans/archive/catalogo-grande.md): tamanho,
        # páginas, bloqueios e tamanho real da página da Steam.
        "catalogo": catalogo.resumo(),
        # Preço das lojas parceiras (07/12): verba, consultas e itens com
        # preço de até 36 h por loja.
        "lojas": precos_lojas.resumo(),
        # Preço de venda de cada dia e itens com preço a conferir (27/12).
        "vendas_dia": vendas_dia.resumo(),
        "ultima_rodada_top": scan_store.load_rodada_top(),
        # 26/11: histórico recente, incluindo rodadas cortadas por 429,
        # pra medir "falha recorrente" sem SSH.
        "ultimas_rodadas_top": rodadas_top["rodadas"],
        "top20_total_recentes": rodadas_top["total"],
        "top20_falhas_recentes": rodadas_top["falhas"],
        # Idade em horas do backup mais recente de cada grupo
        # (banco/notas/json), ou None se nunca houve um. Mesmo dado que
        # alimenta o alerta de backup atrasado (worker_alert.py).
        "backups": db_backup.idade_dos_backups(),
        "visitas_total": visits.total(),
        # Leituras de inventário (11/12): bloqueio compartilhado e placar
        # diário de tentativas/ok/429 por origem (avaliar, login, worker).
        "inventarios": leituras_inventario.resumo(),
    })
    return dados


def _cobertura_coleta(ultimo_ciclo: "dict | None") -> dict:
    """Cobertura da última coleta + gasto da fonte, sem precisar de SSH.

    Responde duas perguntas do dia a dia: quantos itens vieram com preço
    novo (e quantos ficaram de fora) e se o plano grátis aguenta o ritmo.
    `ultimo_ciclo` no formato do histórico de ciclos do worker."""
    if not ultimo_ciclo:
        return {}
    from lodout import fonte_csmarket, fonte_steamdata
    alvos = int(ultimo_ciclo.get("alvos") or 0)
    itens = int(ultimo_ciclo.get("itens") or 0)
    mantidos = int(ultimo_ciclo.get("mantidos") or 0)
    falhas = ultimo_ciclo.get("falhas") or []
    gasto = fonte_csmarket._ler_estado().get("ultimo_ciclo") or {}
    parada = fonte_csmarket.fonte_parada()
    gastos = int(gasto.get("listagens") or 0) + int(gasto.get("historicos") or 0)
    cobertura = round(100 * itens / alvos, 1) if alvos else None
    estimado = gastos * 30 if gastos else None
    return {
        "alvos": alvos,
        "itens_com_dado_novo": itens,
        "mantidos_do_ciclo_anterior": mantidos,
        "falhas": len(falhas),
        "cobertura_pct": cobertura,
        "abaixo_de_97_pct": cobertura is not None and cobertura < 97,
        "creditos_ultimo_ciclo": gastos or None,
        "creditos_estimados_mes": estimado,
        "plano_creditos_mes": 20000,
        "estimativa_acima_do_plano": estimado is not None and estimado > 20000,
        # Sondagem de 08/12: a fonte respondeu, mas com dado parado.
        "fonte_parada": parada,
        "segunda_fonte": fonte_steamdata.painel(),
        "fonte_parada_desde_txt": (
            datetime.fromtimestamp(float(parada["desde"]), timezone.utc).strftime("%d/%m %H:%M UTC")
            if parada and isinstance(parada.get("desde"), (int, float)) else None),
    }


def _fonte_precos() -> "str | None":
    """De onde vieram os preços da última coleta: "csmarket" (01/12),
    "skinstrack" (30/11) ou None (Steam direto). Lido do próprio scan (o web
    não tem a variável do worker): a fonte da maioria dos itens que vieram
    nesta coleta. load_last_scan tem cache por data do arquivo, então chamar
    em cada página é barato."""
    scan = scan_store.load_last_scan() or {}
    contagem: "dict[str, int]" = {}
    for r in scan.get("results") or []:
        if not r.get("mantido_do_ciclo_anterior"):
            f = r.get("fonte") or "steam"
            contagem[f] = contagem.get(f, 0) + 1
    if not contagem:
        return None
    fonte = max(contagem, key=contagem.get)
    return None if fonte == "steam" else fonte


def _fonte_skinstrack_ativa() -> bool:
    return _fonte_precos() == "skinstrack"


def _data_extenso(iso: str) -> str:
    """"2026-11-20" -> "20 de novembro de 2026" (texto da página Mudanças).
    Data inválida volta como veio, em vez de quebrar a página."""
    try:
        d = date.fromisoformat(str(iso))
    except ValueError:
        return str(iso)
    if i18n.ingles():
        meses = ("January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December")
        return f"{meses[d.month - 1]} {d.day}, {d.year}"
    return f"{d.day} de {_MESES_PT[d.month - 1]} de {d.year}"


_UA_APPLE = re.compile(r"iPhone|iPad|iPod|Macintosh")


def _fonte_do_sistema_apple() -> bool:
    """iPhone, iPad e Mac desenham o texto com a fonte do sistema
    (`data-so="apple"` no <html>, ver `--font-topo` no style.css): neles a
    Inter nunca é usada, e o preload dela baixava 72 KB à toa (06/12)."""
    try:
        ua = request.headers.get("User-Agent", "")
    except RuntimeError:
        return False
    return bool(_UA_APPLE.search(ua))


def _icone_1x(url: "str | None") -> "str | None":
    """Ícone em 48px para quadros de 40px em tela de densidade 1 (bloco 82,
    04/12): antes a tela comum baixava o de 96 (faltava a opção 1x)."""
    if not url or "/icone/" not in url or "tam=" in url:
        return url
    return url + ("&" if "?" in url else "?") + "tam=48"


def _icone_mini(url: "str | None") -> "str | None":
    """Endereço do ícone em 96px para quadros de 40px (28/11). Só mexe nos
    ícones servidos pelo próprio site (`/icone/...` sem `tam`); qualquer
    outro endereço volta igual."""
    if not url or "/icone/" not in url or "tam=" in url:
        return url
    return url + ("&" if "?" in url else "?") + "tam=96"


def _icone_3x(url: "str | None") -> "str | None":
    """Ícone em 144px para quadros de 40px em tela de densidade 3 (06/12):
    antes o 3x do `srcset` era o de 192, quase o dobro dos bytes."""
    if not url or "/icone/" not in url or "tam=" in url:
        return url
    return url + ("&" if "?" in url else "?") + "tam=144"


def _icone_grande(url: "str | None") -> "str | None":
    """Ícone em 384px (30/12): o Ranking mostra a arte em 80px com zoom, e as
    cópias de 48 e 96 saíam embaçadas, principalmente as caixas."""
    if not url or "/icone/" not in url or "tam=" in url:
        return url
    return url + ("&" if "?" in url else "?") + "tam=384"


def _nota_classe(score: "int | float | None") -> str:
    """"alta"/"media"/"baixa" -- mesma faixa repetida em 4 templates
    (index/item/comparar/ranking) até 2026-10-26; centralizado aqui como
    filtro Jinja pra não divergir se a faixa mudar um dia."""
    score = score or 0
    if score >= 70:
        return "alta"
    if score >= 45:
        return "media"
    return "baixa"


_NOTA_ROTULOS = {"alta": "forte", "media": "neutra", "baixa": "fraca"}


def _nota_rotulo(score: "int | float | None") -> str:
    """Palavra da faixa da nota (12/12, reforma visual): a cor nunca é o
    único sinal. Mesma faixa de `_nota_classe`; em português (passa por
    `t()` na hora de mostrar)."""
    return _NOTA_ROTULOS[_nota_classe(score)]


def _nota_rotulo_html(score: "int | float | None", classe_extra: str = "") -> Markup:
    """`<span class="nota-rotulo ...">forte</span>` traduzido. Só para item
    COM nota: "sem nota ainda" continua com o próprio selo, para nota baixa
    não parecer item sem dado."""
    if score is None:
        return Markup("")
    cls = _nota_classe(score)
    extra = f" {classe_extra}" if classe_extra else ""
    return Markup('<span class="nota-rotulo nota-rotulo-{}{}">{}</span>').format(
        cls, extra, i18n.t(_NOTA_ROTULOS[cls]))


# Raridade (cor da borda no ícone) fatorada em raridade.py 2026-11-07,
# pra watchlist/trades reusarem sem importar o módulo inteiro de rotas
# -- watchlist_routes.py e trades_routes.py cruzam pelo nome com o scan
# atual do mesmo jeito que ranking_page() já fazia.
_RARIDADE_PELA_BASE = ("consumer", "industrial", "milspec", "restricted",
                       "classified", "covert", "dourado")


_ARMAS_DA_BASE: "frozenset | None" = None


def _formato_img(nome: "str | None") -> str:
    """Formato do desenho na imagem quadrada da Steam (23/12, só exibição),
    para a caixa ampliar a imagem sem cortar: armas, facas e luvas ocupam
    no máximo ~72% da altura ("larga"), caixas e cápsulas ~70%
    ("media") e o resto (adesivos, agentes, grafites) pode ir até
    ~90% ("alta"). Vai no atributo `data-img` da caixa da imagem. Medido em 23/12 nas imagens servidas pelo site."""
    global _ARMAS_DA_BASE
    nome = (nome or "").strip()
    if not nome:
        return "alta"
    if nome.startswith("★"):
        return "larga"
    if cases.is_container(nome):
        return "media"
    if " | " in nome:
        if _ARMAS_DA_BASE is None:
            try:
                from lodout import tradeup_base
                _ARMAS_DA_BASE = frozenset(
                    k.split(" | ", 1)[0] for k in (tradeup_base.carregar().get("skins") or {}))
            except Exception:
                _ARMAS_DA_BASE = frozenset()
        arma = nome.split(" | ", 1)[0]
        for prefixo in ("StatTrak™ ", "Souvenir "):
            if arma.startswith(prefixo):
                arma = arma[len(prefixo):]
        if arma in _ARMAS_DA_BASE:
            return "larga"
    return "alta"


def _silhueta_img(nome: str) -> str:
    """Silhueta da espera da imagem (23/12): "faca", "luva" ou "" (a do
    formato, pelo `data-img`). Faca e luva são os ★: luva pelo nome do tipo
    de luva, o resto é faca. Só exibição."""
    nome = str(nome or "")
    if not nome.startswith("★"):
        return ""
    return "luva" if any(p in nome for p in ("Gloves", "Hand Wraps")) else "faca"


def _raridade_classe(item: dict) -> str:
    """Classe de raridade para a tela. Vem da cor que a coleta trouxe; sem
    ela, da raridade da skin nos arquivos do jogo (`tradeup_base`, a mesma
    base da calculadora) e, para faca ou luva (★), "dourado". Sem nenhuma
    das duas, vazio: nunca palpite. Decisão do usuário de 23/12: só
    exibição; dado, nota e ordem não mudam."""
    classe = raridade.raridade_classe(item)
    if classe:
        return classe
    nome = (item.get("name") or "").strip()
    if not nome:
        return ""
    if nome.startswith("★") or nome.startswith("StatTrak™ ★"):
        return "raridade-dourado"
    try:
        from lodout import tradeup_base
        reg = tradeup_base.skin(nome)
    except Exception:
        reg = None
    idx = (reg or {}).get("raridade")
    if isinstance(idx, int) and 0 <= idx < len(_RARIDADE_PELA_BASE):
        return "raridade-" + _RARIDADE_PELA_BASE[idx]
    return ""
_raridade_titulo = raridade.raridade_titulo
_icone_raridade = raridade.icone_raridade


# Anel de progresso da nota (0-100) em SVG, gerado no servidor (mesmo
# padrão do sparkline) -- `stroke-dasharray` é atributo de apresentação do
# SVG, não `style=""`, então passa no CSP `style-src 'self'` sem problema.
_NOTA_ANEL_RAIO = 16


def _nota_anel(score) -> str:
    s = max(0, min(100, round(score or 0)))
    circ = 2 * math.pi * _NOTA_ANEL_RAIO
    dash = circ * s / 100
    return (
        f'<svg class="nota-anel" viewBox="0 0 40 40" aria-hidden="true" '
        f'focusable="false">'
        f'<circle class="nota-anel-fundo" cx="20" cy="20" r="{_NOTA_ANEL_RAIO}">'
        f'</circle>'
        f'<circle class="nota-anel-progresso" cx="20" cy="20" r="{_NOTA_ANEL_RAIO}" '
        f'stroke-dasharray="{dash:.2f} {circ:.2f}"></circle></svg>'
    )


def _risco_nivel(pump_risk: "dict | None") -> str:
    return (pump_risk or {}).get("level", "low")


def _risco_label(pump_risk: "dict | None") -> str:
    return i18n.t(_RISCO_LABELS[_risco_nivel(pump_risk)])


def _tempo_desde_aposentadoria(data_iso: "str | None") -> "str | None":
    """"2.3 anos"/"40 dias" desde a aposentadoria registrada (ver
    `lodout/retirements.py` -- é o mesmo dado que já alimenta o
    score, só formatado pra leitura humana). None sem data registrada
    -- a maioria das caixas descontinuadas antigas não tem; o registro
    só começou em 2026-10-17."""
    if not data_iso:
        return None
    try:
        dia = date.fromisoformat(data_iso)
    except ValueError:
        return None
    # Dia de hoje no Brasil (o servidor roda em UTC) e vírgula decimal
    # (auditoria técnica 29/11: saía "2.3 anos").
    hoje = datetime.now(fmt.FUSO_BR).date()
    dias = (hoje - dia).days
    if dias < 0:
        return None
    anos = dias / 365.25
    return (f"{anos:.1f} anos".replace(".", ",") if anos >= 1
            else f"{dias} dia{'s' if dias != 1 else ''}")


# Quantos itens aparecem nos cards de "maiores mudanças de nota" (home).
_MOVIMENTOS_DESTAQUE = 3


# /ranking = os melhores de forma consistente (pedido 17/11): nota média no
# período (notas_historico.ranking_consistente). chave -> (dias, rótulo).
_PERIODOS_CONSISTENCIA = {
    "7d": (7, "7 dias"),
    "30d": (30, "30 dias"),
    "90d": (90, "90 dias"),
    "365d": (365, "1 ano"),
}
_PERIODO_CONSISTENCIA_PADRAO = "7d"
# Folga pra um ciclo que terminou um pouco mais cedo ainda contar como
# "de 24h atrás" (é a mesma régua de 20h que `_resumo_do_dia` já usava).
_FOLGA_PERIODO_H = 4


def _snapshot_de_comparacao(atual: "dict | None") -> "dict | None":
    """Snapshot de ~24h atrás, contra o qual o /ranking e o resumo da home
    comparam. None quando ainda não existe um velho o suficiente -- a tela
    diz isso em vez de comparar com um mais recente e chamar de "24h"."""
    if not atual:
        return None
    alvo = atual["ts"] - (24 - _FOLGA_PERIODO_H) * 3600
    antigo = ranking.latest_before(alvo)
    if antigo is None:
        # Mais velho que o rankings.json guarda: a foto do dia no histórico
        # da nota, cortada no Top 20 (a base de comparação de sempre).
        antigo = notas_historico.snapshot_ate(alvo)
        if antigo:
            antigo = {"ts": antigo["ts"], "items": [
                it for it in antigo["items"] if (it.get("position") or 99) <= 20]}
    return antigo


def _resumo_do_dia(atual: "dict | None") -> "dict | None":
    """Resumo factual do Top 20 comparado com o snapshot de ~1 dia atrás
    (nunca previsão). None sem
    snapshot velho o suficiente (site novo ou só 1 scan até agora)."""
    if not atual:
        return None
    return _resumo_entre(atual, _snapshot_de_comparacao(atual))


def _resumo_entre(atual: "dict | None",
                  antigo: "dict | None") -> "dict | None":
    """Resumo factual (nunca previsão) do Top 20 `atual` contra `antigo`."""
    if not atual or not antigo:
        return None
    itens_antigos = {it["name"]: it for it in antigo.get("items", [])}
    novos = [it for it in atual["items"] if it["name"] not in itens_antigos]
    maior_alta = None
    maior_queda = None
    # `movimentos` alimenta os mini-cards da home (item #19 da lista de
    # melhorias): os maiores vaivens de nota, pra alta E pra baixa, sem
    # escolher "vencedor". Fica só com o que realmente mudou -- item que
    # repetiu a mesma nota não é notícia e só gastaria card.
    movimentos = []
    for it in atual["items"]:
        velho = itens_antigos.get(it["name"])
        if not velho:
            continue
        diff = it.get("score", 0) - velho.get("score", 0)
        if diff:
            movimentos.append({
                "name": it["name"],
                "name_fmt": localize_name(it["name"]),
                "diff": diff,
                "de": velho.get("score"),
                "para": it.get("score"),
            })
        if diff > 0 and (maior_alta is None or diff > maior_alta["diff"]):
            maior_alta = {
                "name_fmt": localize_name(it["name"]),
                "diff": diff,
                "de": velho.get("score"),
                "para": it.get("score"),
            }
        if diff < 0 and (maior_queda is None or diff < maior_queda["diff"]):
            maior_queda = {
                "name_fmt": localize_name(it["name"]),
                "diff": diff,
                "de": velho.get("score"),
                "para": it.get("score"),
            }
    # Maior mudança primeiro (em módulo); empate resolvido pelo nome só
    # pra ordem ser estável entre renders com os mesmos dados.
    movimentos.sort(key=lambda m: (-abs(m["diff"]), m["name"]))
    return {
        "novos_no_top": len(novos),
        "maior_alta": maior_alta,
        "maior_queda": maior_queda,
        "movimentos": movimentos[:_MOVIMENTOS_DESTAQUE],
        "quando": scan_store.idade_txt(antigo["ts"]),
        "desde": _desde_txt(antigo["ts"]),
        "dia_ref": _desde_txt(antigo["ts"]).removeprefix("desde "),
    }


def _desde_txt(ts: float) -> str:
    """ "desde ontem" para o ranking de ~1 dia atrás; senão a data
    (revisão 17/11: "desde o ranking salvo há 1 dia" era jargão)."""
    idade = time.time() - float(ts)
    if 0 <= idade < 48 * 3600 and fmt.dia_mes_br(ts) == fmt.dia_mes_br(time.time() - 86400):
        return "desde ontem"
    return "desde " + fmt.dia_mes_br(ts)


_logger = logging.getLogger("lodout.site")

# Eventos detectados nos arquivos do jogo (gamedata.py, gravados pelo
# worker) em português de quem está começando: o que mudou + o que isso
# quer dizer na prática. Descreve o fato, não prevê preço.
_EVENTOS_JOGO = {
    "drop_pool_added": (
        "entrou no drop semanal",
        "Jogadores voltam a receber itens desta coleção nos drops "
        "semanais, então novas unidades entram no jogo por esse caminho."),
    "drop_pool_removed": (
        "saiu do drop semanal",
        "A coleção deixou de cair nos drops semanais: novas unidades "
        "param de entrar no jogo por esse caminho."),
    "xpshop_added": (
        "entrou no Arsenal",
        "Passou a poder ser resgatado no Arsenal, a loja de recompensas "
        "do passe."),
    "xpshop_removed": (
        "saiu do Arsenal",
        "Deixou de poder ser resgatado no Arsenal. Quando é uma caixa, "
        "o Lodout passa a tratá-la como aposentada nesta data."),
    "new_container": (
        "apareceu nos arquivos do jogo",
        "Caixa nova nos arquivos do jogo. Pode ainda não estar à venda "
        "no Mercado da Steam."),
}
_EVENTOS_JOGO_MAX = 30
_INTERNO_VALIDADE_S = 14 * 86400

# Tipo do item novo pelo nome (ou pelo código interno dos arquivos), para
# não chamar cápsula de "caixa" (18/12, verdade de rótulo).
_NOVO_CONTAINER_TEXTO = {
    "capsula": ("Cápsula nova nos arquivos do jogo. Pode ainda não estar à "
                "venda no Mercado da Steam."),
    "pacote": ("Pacote de lembrança novo nos arquivos do jogo. Pode ainda não "
               "estar à venda no Mercado da Steam."),
    "caixa": ("Caixa nova nos arquivos do jogo. Pode ainda não estar à venda "
              "no Mercado da Steam."),
    "outro": ("Item novo nos arquivos do jogo. Pode ainda não estar à venda "
              "no Mercado da Steam."),
}
_SEM_NOME_PUBLICO = {
    "capsula": "Cápsula ainda sem nome público",
    "pacote": "Pacote de lembrança ainda sem nome público",
    "caixa": "Caixa ainda sem nome público",
    "outro": "Item ainda sem nome público",
}


def _tipo_do_container(nome: str) -> str:
    n = (nome or "").lower()
    if "capsule" in n or "sticker_pack" in n or "autograph" in n:
        return "capsula"
    if "souvenir" in n or "package" in n:
        return "pacote"
    if n.endswith(" case") or " case " in n or n.startswith("crate_") or "terminal" in n:
        return "caixa"
    return "outro"


def _data_do_evento(ev: dict) -> "float | None":
    """Data do commit dos arquivos (quando a Valve mudou), com a data da
    detecção como reserva."""
    bruto = ev.get("commit_date")
    if isinstance(bruto, str) and bruto:
        try:
            return datetime.fromisoformat(bruto.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    ts = ev.get("ts")
    return float(ts) if isinstance(ts, (int, float)) else None


def _eventos_do_jogo(nomes_no_site: "set[str]",
                     so_do_item: "str | None" = None) -> "list[dict]":
    """Eventos de `gamedata.load_events_log()` prontos pro template, do
    mais novo pro mais antigo. Só vira link o nome que o site acompanha."""
    try:
        brutos = gamedata.load_events_log()
    except Exception:
        _logger.warning("log de eventos do jogo ilegível", exc_info=True)
        return []
    out = []
    for ev in brutos:
        if not isinstance(ev, dict) or ev.get("type") not in _EVENTOS_JOGO:
            continue
        nome = str(ev.get("name") or "")
        if not nome or (so_do_item is not None and nome != so_do_item):
            continue
        ts = _data_do_evento(ev)
        verbo, explicacao = _EVENTOS_JOGO[ev["type"]]
        # Código interno dos arquivos ("crate_souvenirs_singapore2026_all")
        # quando a Valve ainda não deu nome público (crítica 29/11).
        interno = bool(re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)+", nome))
        # 18/12: código interno com mais de 14 dias sai da lista. A essa
        # altura o item já ganhou nome e aparece com ele em outra linha;
        # "ainda sem nome" de um mês atrás deixou de ser verdade.
        if interno and ts and time.time() - ts > _INTERNO_VALIDADE_S:
            continue
        tipo = _tipo_do_container(nome)
        if ev["type"] == "new_container":
            explicacao = _NOVO_CONTAINER_TEXTO[tipo]
        out.append({
            "nome": nome,
            "nome_fmt": _SEM_NOME_PUBLICO[tipo] if interno else localize_name(nome),
            "verbo": verbo,
            "explicacao": explicacao,
            "ts": ts or 0.0,
            "data": (datetime.fromtimestamp(ts, tz=fmt.FUSO_BR).strftime("%d/%m/%Y")
                     if ts else None),
            "no_site": nome in nomes_no_site,
        })
    out.sort(key=lambda e: -e["ts"])
    return out[:_EVENTOS_JOGO_MAX]


def _noticias_oficiais() -> "list[dict]":
    try:
        itens = steam_news.carregar_noticias()
    except Exception:
        _logger.warning("cache de notícias ilegível", exc_info=True)
        return []
    out = []
    for n in itens:
        if not isinstance(n, dict) or not n.get("titulo"):
            continue
        ts = n.get("ts")
        titulo = str(n["titulo"])
        out.append({
            # "Counter-Strike 2 Update" é o título de toda nota de
            # atualização: vai traduzido. Os outros títulos são da Valve e
            # ficam como vieram, marcados como inglês.
            "titulo": i18n.t("Atualização do Counter-Strike 2")
            if titulo.strip() == "Counter-Strike 2 Update" else titulo,
            "titulo_traduzido": titulo.strip() == "Counter-Strike 2 Update",
            "resumo": steam_news.limpar_resumo(n.get("resumo") or ""),
            "url": n.get("url"),
            "data": (datetime.fromtimestamp(ts, tz=fmt.FUSO_BR).strftime("%d/%m/%Y")
                     if isinstance(ts, (int, float)) else None),
        })
    return out


# Progresso gravado há mais que isto não é "agora": o worker grava a cada
# item (~9 s), então 3 min sem atualizar = ciclo parado ou já terminou.
_PROGRESSO_VIVO_S = 180


def _estado_do_scan(progresso: "dict | None", ciclos: "list[dict]",
                    intervalo_horas: float,
                    now: "float | None" = None) -> dict:
    """O que o /status diz do scan agora: em andamento (item N de M, com
    previsão pelo ritmo do último ciclo) ou a próxima rodada prevista.
    `ciclos` vem do mais novo pro mais antigo (como em /status)."""
    agora = time.time() if now is None else now
    if (progresso and agora - float(progresso.get("ts") or 0) <= _PROGRESSO_VIVO_S
            and int(progresso.get("indice") or 0) < int(progresso.get("total") or 0)):
        indice, total = int(progresso["indice"]), int(progresso["total"])
        faltam_txt = None
        ultimo = next((c for c in ciclos if c.get("sucesso")
                       and c.get("itens")), None)
        if ultimo and ultimo.get("duracao_min"):
            por_item_s = float(ultimo["duracao_min"]) * 60 / max(
                1, int(ultimo.get("alvos") or ultimo["itens"]))
            faltam_min = max(1, round((total - indice) * por_item_s / 60))
            faltam_txt = f"~{faltam_min} min"
        return {"rodando": True, "indice": indice, "total": total,
                "item_fmt": localize_name(str(progresso.get("item") or "")),
                "faltam_txt": faltam_txt}
    if not ciclos:
        return {"rodando": False, "proximo_txt": None}
    return {"rodando": False,
            "proximo_txt": scan_store.proxima_txt(
                ciclos[0]["ts"], intervalo_horas, now=agora)}


def _nomes_com_pagina(scan: "dict | None") -> "set[str]":
    """Nomes que têm página em /item/<nome> -- a mesma lista filtrada
    que `item_detail` usa."""
    if not scan:
        return set()
    return {c["name"] for c in _candidatos_filtrados(
        scan, com_historico=False, com_icone=False, formatar=False)}


def _saidas_do_top(atual: "dict | None", anterior: "dict | None",
                   por_nome_scan: dict,
                   com_pagina: "set[str]") -> "list[dict]":
    """Quem estava no Top 20 de `anterior` e não está no `atual`, na
    ordem da posição antiga -- a outra metade do selo NOVO."""
    if not atual or not anterior:
        return []
    nomes_atuais = {it["name"] for it in atual.get("items", [])}
    out = []
    for it in sorted(anterior.get("items", []),
                     key=lambda i: i.get("position") or 0):
        if it["name"] in nomes_atuais:
            continue
        agora = por_nome_scan.get(it["name"])
        out.append({
            "name": it["name"],
            "name_fmt": localize_name(it["name"]),
            "prev_pos": it.get("position"),
            "prev_score": it.get("score"),
            "score": agora.get("score") if agora else None,
            # Saiu porque a nota de hoje ficou no ponto de partida (nenhum
            # fator): falta de dado, não mudança de mercado (crítica 29/11).
            "sem_fatores": bool(agora) and agora.get("breakdown") == [],
            "tem_pagina": it["name"] in com_pagina,
            **_icone_raridade(agora),
        })
    return out


# "O que mudou desde ontem": quantas linhas cada bloco mostra antes do
# "ver mais" (17/11: com 17 entradas num dia, o bloco ficava 3x mais alto
# que os vizinhos e empurrava "Saíram" para longe).
_MOVIMENTO_VISIVEIS = 5


_HISTORICO_CURTO_LIMIAR = 5


def _sparkline_do_historico(hist: list, nome_item: str = "") -> str:
    pontos = [{"total": p["price"]} for p in hist[-20:] if p.get("price")]
    aria = i18n.t("Histórico de preço de {nome}", nome=nome_item) if nome_item else i18n.t("Histórico de preço")
    return charts.line_chart_svg(
        pontos, width=120, height=28, padding=2, css_class="mini-sparkline", aria_label=aria)


def _enriquecer_com_icone(candidatos: list[dict]) -> None:
    """Preenche `icon_url`/`icon_url_2x` -- feito à parte de
    `_candidatos_filtrados` (mesma ideia de `_enriquecer_com_historico`,
    acima) de propósito: cada `url_for` aqui builda uma URL via o
    roteador do Flask, caro à toa pros ~150-180 candidatos quando só
    uma fatia pequena é exibida de verdade. Profiling 2026-11-09: 42%
    do tempo de `/` inteiro vinha dessas duas chamadas rodando pra
    TODOS os candidatos, mesmo só 10 aparecendo na página -- mesmo
    desperdício que `_enriquecer_com_historico` já corrigiu pro
    histórico em 2026-10-26, nunca estendido ao ícone. Só chamar com a
    fatia que vai renderizar de verdade."""
    for c in candidatos:
        c["icon_url"] = (
            url_for("icone_cache", hash_icone=c["icon"], v=3)
            if c.get("icon") else None)
        c["icon_url_2x"] = (
            url_for("icone_cache", hash_icone=c["icon"], v=3, tam=384)
            if c.get("icon") else None)




def _preco_maximo_historico_fmt(item: dict, hist: "list[dict]") -> "str | None":
    """Maior preço histórico (em R$ ou na moeda da visita) para pôr ao
    lado do motivo "Está em X% do maior preço histórico". Só aparece se a
    série guardada der o MESMO percentual do motivo: com outra cópia da
    série, o valor ao lado contradiria a frase."""
    m = None
    for b in item.get("breakdown") or []:
        if isinstance(b, dict) and b.get("factor") == "rel_ath":
            m = re.search(r"(\d+)% do maior preço", str(b.get("label") or ""))
            break
    if not m or not hist:
        return None
    serie = [{"time": float(p.get("ts") or 0), "price_median": float(p["price"])}
             for p in hist if isinstance(p, dict) and p.get("price")]
    try:
        rta = signals.relative_to_ath(serie)
    except Exception:
        return None
    if not rta or round(rta["pct_of_ath"] * 100) != int(m.group(1)):
        return None
    return fmt.brl(rta["ath"])


def _historico_do_item(name: str) -> "list[dict]":
    """Lê o histórico de preço do item (`item_history.json`); para itens da
    expansão Skinstrack (que não gravam no JSON para não inflá-lo), recorre à
    série diária local de `skinstrack/historico.sqlite3`."""
    hist = signals.load_item_history(name)
    if len(hist) >= 2 or not name:
        return hist
    try:
        from lodout import fonte_skinstrack as _fs
        pts = _fs.serie(name)
    except Exception:
        return hist
    if len(pts) > len(hist):
        return [{"ts": float(p[0]), "price": float(p[1])} for p in pts if len(p) >= 2 and p[1]]
    return hist


def _enriquecer_com_historico(candidatos: list[dict]) -> None:
    """Preenche `tendencia`/`sparkline` -- feito à parte de
    `_candidatos_filtrados` (acima) de propósito: ler o histórico de
    TODOS os candidatos (até ~150) quando só 10 aparecem na página é
    caro à toa (2 leituras de disco por item, uma pra cada campo, antes
    desta função existir). Só chamar com a fatia que vai renderizar de
    verdade (a página atual, ou o grupo aberto)."""
    for c in candidatos:
        hist = _historico_do_item(c.get("name") or "")
        c["tendencia"] = _tendencia_do_historico(hist)
        c["variacao_pct"] = _variacao_pct_do_historico(hist)
        c["var_7d"] = variacao.variacao_pct(hist, 7)
        c["sparkline"] = _sparkline_do_historico(hist, c["name"])
        # A cor da linha segue o próprio desenho (31/12): pela última coleta,
        # uma linha que subia aparecia vermelha.
        desenho = [p["price"] for p in hist[-20:] if p.get("price")]
        c["linha_direcao"] = (None if len(desenho) < 2 or desenho[-1] == desenho[0]
                              else "alta" if desenho[-1] > desenho[0] else "baixa")
        # Com poucos pontos a linha fica tão "confiante" quanto uma de
        # 20 -- sem aviso, parece preço estável em vez de "ainda não
        # temos dado suficiente" (achado 2026-11-02, pesquisa de
        # padrões de sites de skin). Não esconde o gráfico, só avisa.
        n_pontos = sum(1 for p in hist[-20:] if p.get("price"))
        c["historico_curto"] = 0 < n_pontos < _HISTORICO_CURTO_LIMIAR
        c["historico_pontos"] = n_pontos


_LIQUIDEZ_ORDEM = ["iliquido", "fino", "moderado", "liquido", "muito_liquido"]

# Filtros como os do Mercado da Steam (2026-11-14): Exterior, Raridade e
# Versão. As regras de nome ficam em catalogo.py (o catálogo usa as mesmas).
_EXTERIORES = catalogo.EXTERIORES
_VERSOES = catalogo.VERSOES
_versao_do_item = catalogo.versao_do_item


def _texto_para_compartilhar(item: dict, url: str, ts, sem_anuncio: bool = False) -> str:
    """Mensagem pronta do "Compartilhar" (29/12): nome, nota, preço COM a data
    e o link (todo codificado: "|" e ")" soltos cortariam o endereço na
    conversa). A data vai junto porque a mensagem fica guardada na conversa."""
    nota = item.get("score")
    linhas = [item.get("name_fmt") or item.get("name") or ""]
    if nota is not None:
        rotulo = i18n.t("Nota parcial") if item.get("nota_parcial") else i18n.t("Nota")
        linhas.append(f"{rotulo}: {nota} ({i18n.t(_nota_rotulo(nota))})")
    if item.get("price"):
        quando = _data_hora_do_preco(ts) if ts else None
        linhas.append((i18n.t("Último preço na Steam") if sem_anuncio else i18n.t("Preço na Steam"))
                      + f": {item.get('price_fmt') or fmt.brl(item['price'])}"
                      + (f" ({quando})" if quando else ""))
    return "\n".join([*linhas, url])


def _dia_curto(dia) -> str:
    """"03/12" / "Dec 3"."""
    return f"{dia:%b} {dia.day}" if i18n.ingles() else dia.strftime("%d/%m")


def _data_hora_do_preco(ts) -> "str | None":
    """"11/12, 14h30" (horário de Brasília) / "Dec 11, 14:30"."""
    try:
        dt = datetime.fromtimestamp(float(ts), tz=fmt.FUSO_BR)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    return dt.strftime("%b %d, %H:%M") if i18n.ingles() else dt.strftime("%d/%m, %Hh%M")


def _sem_anuncio(a_venda, ts) -> "dict | None":
    """{quando} se a última contagem deu ZERO anúncios na Steam (25/12).
    Contagem ausente (None) não é zero: a página não afirma nada."""
    if isinstance(a_venda, bool) or not isinstance(a_venda, (int, float)) or a_venda != 0:
        return None
    return {"quando": (scan_store.idade_txt(ts)
                       if isinstance(ts, (int, float)) and ts > 0 else None)}


def _linha_de_item_oculto(r_scan: dict, linha: "dict | None",
                          scan: "dict | None") -> dict:
    """Linha no formato do catálogo para um item da coleta que a lista com
    nota esconde (alerta de alta rápida demais, `buy_candidates`). Usa o
    catálogo quando ele tem preço; senão, o preço da própria coleta. A nota
    e os motivos ficam de fora: a lista não os mostra enquanto o alerta
    durar, e a página não deve mostrar o que a lista esconde."""
    if linha is not None and linha.get("preco") is not None:
        base = dict(linha)
    else:
        preco = r_scan.get("price")
        if not isinstance(preco, (int, float)) or preco <= 0:
            return linha
        base = {"nome": r_scan.get("name"), "preco": float(preco),
                "icon": r_scan.get("icon"), "raridade": None,
                "a_venda": r_scan.get("supply"),
                "categoria": r_scan.get("category"),
                # 25/12: a hora do preço DESTE item. Com a hora da coleta, um
                # preço de novembro mantido aparecia com a data de hoje.
                "atualizado_em": (r_scan.get("coletado_em")
                                  or (scan or {}).get("ts"))}
    base.update({"nota": None, "breakdown_json": None, "motivo": None,
                 "risco": None})
    return base


def _cartao_do_catalogo(r: dict) -> dict:
    """Item do catálogo amplo (sem nota) no formato que os templates
    usam: nome, preço e a data dele, quantos à venda, imagem e raridade."""
    icon = r.get("icon")
    suf = r.get("raridade") or ""
    atualizado = r.get("atualizado_em")
    idade_txt = scan_store.idade_txt(atualizado) if atualizado else None
    # 36 h: a fonte renova o preço 1x/dia (20-24 h), com folga. Desde 01/12
    # só ~47% do catálogo recebe preço diário; o resto está parado desde
    # 23-27/11 e NÃO pode aparecer como "Preço do dia".
    fresco = bool(atualizado) and (time.time() - float(atualizado)) < 36 * 3600
    # Wave 18 (05/12): item que o Skinstrack não renova recebe o preço de
    # VENDA das últimas 24 h do CSGOTrader, não o menor anúncio. O site diz
    # isso e não publica `Offer` com ele (não é um preço à venda).
    venda_24h = r.get("fonte_preco") == "csgotrader"
    if venda_24h:
        origem = "Preço de venda no Mercado da Steam nas últimas 24 h"
    else:
        origem = "Menor anúncio no Mercado da Steam"
    nota_cat = int(r["nota"]) if r.get("nota") is not None else None
    risco_cat = r.get("risco") or "low"
    bd_cat: list = []
    if r.get("breakdown_json"):
        try:
            parsed_bd = json.loads(r["breakdown_json"])
            if isinstance(parsed_bd, list):
                bd_cat = parsed_bd
        except Exception:
            bd_cat = []
    nota_soma_cat = (
        50 + sum(int(b.get("delta") or 0) for b in bd_cat if isinstance(b, dict))
        if nota_cat is not None else None
    )
    motivo_cat = (r.get("motivo") or "").strip()
    if not motivo_cat and bd_cat:
        top_b = max(bd_cat, key=lambda b: abs(float(b.get("delta") or 0)))
        motivo_cat = str(top_b.get("label") or "")
    enc_brl_cat = (
        float(r["encomenda_brl"])
        if isinstance(r.get("encomenda_brl"), (int, float)) and r["encomenda_brl"] > 0
        else None
    )
    return {
        "catalogo": True,
        "name": r["nome"],
        "score": nota_cat,
        "nota_soma": nota_soma_cat,
        "breakdown": bd_cat,
        "motivo_catalogo": motivo_cat,
        "pump_risk": {"level": risco_cat},
        "encomenda_brl": enc_brl_cat,
        # Tradução atual, não a gravada na varredura (17/11: "Bastante
        # Usada" virou "Bem Desgastada", o nome da Steam).
        "name_fmt": localize_name(r["nome"]),
        "price": r.get("preco"),
        "price_fmt": fmt.brl(r.get("preco")),
        "a_venda": ("—" if r.get("a_venda") is None else
                    f"{int(r['a_venda']):,}".replace(",", ".")),
        # Com preço de outra fonte, a contagem é mais velha que o preço:
        # sem data para ela.
        "sem_anuncio": _sem_anuncio(r.get("a_venda"),
                                    None if venda_24h else atualizado),
        "category": r.get("categoria"),
        "icon_url": url_for("icone_cache", hash_icone=icon, v=3) if icon else None,
        "icon_url_2x": (url_for("icone_cache", hash_icone=icon, v=3, tam=384)
                        if icon else None),
        "raridade_classe": ("raridade-" + suf if suf
                            else _raridade_classe({"name": r["nome"]})),
        "raridade_titulo": ("Raridade: " + raridade._RARIDADE_LABELS[suf]
                            if suf in raridade._RARIDADE_LABELS else ""),
        "market_url": _MARKET_LISTING_URL.format(
            name=urllib.parse.quote(r["nome"], safe="")),
        "atualizado_txt": idade_txt,
        # JSON-LD (bloco 75): só preço de até 36 h vira `Offer`.
        "preco_fresco": fresco and not venda_24h,
        "preco_venda_24h": venda_24h,
        "preco_origem": origem,
        "preco_rotulo": (("Venda nas últimas 24 h" if venda_24h else "Preço do dia")
                         if fresco else
                         (f"Preço atualizado {idade_txt}" if idade_txt
                          else "Preço sem data")),
    }


def _passa_filtros_steam(c: dict, exterior: "str | None",
                         raridade_sel: "str | None",
                         versao: "str | None") -> bool:
    nome = c.get("name") or ""
    if exterior and not nome.endswith(_EXTERIORES[exterior][0]):
        return False
    if raridade_sel and raridade.raridade_suffix(c) != raridade_sel:
        return False
    if versao and _versao_do_item(nome) != versao:
        return False
    return True


def _selo_da_nota_de_hoje(r: "dict | None") -> dict:
    """Campos do selo de dado (`partials/_selo_dado.html`) para um resultado
    cru da coleta, sem passar pelo `_formatar_candidato` inteiro."""
    selo = recommendations.selo_do_dado(r) if r else None
    return {
        "faltas_nota": recommendations.faltas_da_nota(r) if selo else [],
        "confianca_baixa": selo == "limitado",
        "nota_parcial": selo == "parcial",
        "dado_frases": (_frases_do_dado(r, recommendations.faltas_da_nota(r))
                        if selo else []),
    }


# Faltas que o aviso do topo (`partials/_aviso_reserva.html`) já diz para
# a coleta inteira quando ela sai pela reserva (23/12).
_FALTAS_DO_AVISO_DA_RESERVA = frozenset({"fila", "vendas"})


def _selo_dado_visivel(c: dict) -> bool:
    """Mostra o selo "Dado limitado" / "Nota parcial" nas listas?

    23/12 (pedido do usuário): com a coleta na reserva, o aviso do topo já
    diz que faltam a fila de encomendas e as vendas do dia em TODO item, e
    o selo "Nota parcial" repetido em cada linha era ruído. Nesse caso ele
    só aparece no item a que falta mais alguma coisa (histórico curto,
    oferta...), isto é, onde a nota difere do resto. "Dado limitado"
    aparece sempre, e fora da reserva nada muda. Só exibição: o dado, a
    nota e a ordem são os mesmos."""
    if c.get("confianca_baixa"):
        return True
    if not c.get("nota_parcial"):
        return False
    if not reserva.ativa():
        return True
    faltas = set(c.get("faltas_nota") or ())
    return not faltas or not faltas <= _FALTAS_DO_AVISO_DA_RESERVA


def _frases_do_dado(c: dict, faltas: "list[str]") -> "list[str]":
    """Frases do selo "Dado limitado" / "Nota parcial", uma por falta, em
    português (cada uma passa por `|trad` no modelo). Fala do histórico
    de preço sem dizer de onde ele vem: na expansão ele não é da Steam."""
    dq = c.get("data_quality") or {}
    n = dq.get("n") or 0
    frases: "list[str]" = []
    if "sem_historico" in faltas:
        frases.append("Sem histórico de preço guardado para este item.")
    elif "historico_curto" in faltas:
        dias = dq.get("dias") or 0
        desde = dq.get("desde_ts")
        if dias and isinstance(desde, (int, float)):
            data = datetime.fromtimestamp(desde, tz=timezone.utc).strftime("%d/%m/%Y")
            frases.append(f"Histórico de preço curto: {dias} dia"
                          f"{'s' if dias != 1 else ''}, desde {data}.")
        else:
            frases.append(f"Histórico de preço curto: {n} ponto"
                          f"{'s' if n != 1 else ''} de preço.")
        if n < recommendations.SELO_MIN_PONTOS:
            frases.append(
                f"Com menos de {recommendations.SELO_MIN_PONTOS} dias, ficam "
                "de fora a média dos últimos 15 dias, o maior preço já "
                "registrado e o maior preço recente.")
        else:
            frases.append(
                f"Com menos de {recommendations.HIST_MIN_PONTOS} dias, fica "
                "de fora o maior preço recente.")
    if "historico_velho" in faltas:
        idade = round(dq.get("age_days") or 0)
        frases.append(f"O preço mais recente do histórico é de {idade} dias "
                      "atrás: a tendência pode não ser a de agora.")
    if "fila" in faltas:
        frases.append("Sem a fila de encomendas: fica de fora o fator de "
                      "quem quer comprar ou vender.")
    if "vendas" in faltas:
        frases.append("Sem as vendas do dia: ficam de fora “Muito negociado” "
                      "e a comparação entre vendas e anúncios.")
    if "oferta" in faltas:
        frases.append("Sem a quantidade à venda.")
    return frases


def _formatar_candidato(c: dict, *, com_icone: bool = False,
                        com_historico: bool = False,
                        name_fmt: "str | None" = None) -> dict:
    """Preenche os campos de exibição de um candidato (preço/nome formatados,
    raridade, margem de nota, confiança, URLs e selo de descontinuada).

    Mantido à parte de `_candidatos_filtrados(..., formatar=False)` para que
    rotas paginadas ou de item único só formatem os itens exibidos de fato.
    """
    nome = c.get("name") or ""
    c["price_fmt"] = fmt.brl(c.get("price"))
    c["name_fmt"] = name_fmt if name_fmt is not None else localize_name(nome)
    c["raridade_classe"] = _raridade_classe(c)
    c["raridade_titulo"] = _raridade_titulo(c)
    _corrigir_caixa_pela_origem(c)
    # Nota crua (signals.raw_score) sem o corte em [0, 100] -- achado
    # 2026-11-04: a soma dos fatores passa de 100 (ou de 0) com
    # frequência pra item muito bom (ou muito ruim), e o corte faz
    # vários itens diferentes mostrarem o mesmo "100"/"0" na tela,
    # mesmo a ORDEM deles já sendo correta por dentro (buy_candidates
    # já desempata por isto). margem != 0 só quando o corte realmente
    # aconteceu -- pra nota normal (1-99) a nota crua bate exatamente
    # com a exibida, margem sempre 0, não aparece nada. Exige
    # `breakdown` não-vazio: sem ele não dá pra confiar que bate com
    # `score` (ex.: dado sintético de teste que só define `score`).
    c["nota_margem"] = None
    # Extrato do "Por quê" (29/11): ponto de partida 50 + os pontos COMO
    # APARECEM (arredondados) = soma. Igual à nota, menos quando o corte
    # do limite aconteceu (aí o template explica).
    c["nota_soma"] = None
    if isinstance(c.get("breakdown"), list):
        try:
            c["nota_soma"] = 50 + sum(round(float(b.get("delta") or 0))
                                      for b in c["breakdown"] if isinstance(b, dict))
        except (TypeError, ValueError):
            c["nota_soma"] = None
        # Conta que não bate com a nota (dado antigo ou parcial): sem extrato,
        # para nunca mostrar uma soma que não dá a nota da tela.
        if (c["nota_soma"] is not None and isinstance(c.get("score"), (int, float))
                and max(0, min(100, c["nota_soma"])) != round(c["score"])):
            c["nota_soma"] = None
    if c.get("breakdown"):
        margem = round(signals.raw_score(c["breakdown"])) - (c.get("score") or 0)
        c["nota_margem"] = margem if margem != 0 else None
    # O que falta para a nota ter todos os fatores (11/12): "Dado limitado"
    # só quando o histórico não deixa os fatores de preço rodarem; com
    # fatores faltando (fila, vendas, oferta, histórico de 10 a 29 dias),
    # "Nota parcial". O texto diz o que falta e desde quando, sem nome de
    # fonte (`recommendations.faltas_da_nota` / `selo_do_dado`).
    selo = recommendations.selo_do_dado(c)
    c["confianca_baixa"] = selo == "limitado"
    c["nota_parcial"] = selo == "parcial"
    c["faltas_nota"] = recommendations.faltas_da_nota(c) if selo else []
    c["dado_frases"] = (_frases_do_dado(c, c["faltas_nota"])
                        if selo else [])
    c["confianca_baixa_titulo"] = " ".join(c["dado_frases"]) or None
    # icon_url_2x pede 384px (2x de 192) -- até 2026-11-08 era cópia
    # do icon_url de 192px (achado da revisão de direção visual: o
    # hero/vitrine mostra esse ícone bem maior que o nativo, perda
    # de nitidez visível). Mesmo hash, cache separado por tamanho
    # (ver icon_cache.py) -- o navegador já escolhe sozinho qual
    # usar pelo density do visitante, sem mudar nenhum template.
    if com_icone:
        c["icon_url"] = (
            url_for("icone_cache", hash_icone=c["icon"], v=3)
            if c.get("icon") else None)
        c["icon_url_2x"] = (
            url_for("icone_cache", hash_icone=c["icon"], v=3, tam=384)
            if c.get("icon") else None)
    else:
        c["icon_url"] = None
        c["icon_url_2x"] = None
    nome_url = urllib.parse.quote(nome, safe="")
    c["market_url"] = _MARKET_LISTING_URL.format(name=nome_url)
    c["coletado_txt"] = (
        scan_store.idade_txt(c["coletado_em"])
        if isinstance(c.get("coletado_em"), (int, float)) else None)
    c["steamdb_url"] = _STEAMDB_SEARCH_URL.format(name=nome_url)
    # achado 2026-10-30: quando tem data exata registrada em
    # retirements.py, cases.py gera "aposentada em DD/MM/AAAA" em
    # vez de "descontinuada" -- esse rótulo (o mais confiável, por
    # ter fonte factual) ficava sem o selo .selo-descontinuada.
    _rotulo_cx = c.get("case_label") or ""
    c["descontinuada"] = (
        "descontinuada" in _rotulo_cx or "aposentada" in _rotulo_cx)
    if com_historico:
        _enriquecer_com_historico([c])
    return c


def _enriquecer_formatacao(candidatos: list[dict], *,
                           com_icone: bool = False,
                           com_historico: bool = False) -> None:
    """Aplica `_formatar_candidato` só na fatia que vai ser exibida."""
    for c in candidatos:
        _formatar_candidato(c, com_icone=com_icone, com_historico=com_historico)


_ORDEM_DESGASTES = (
    ("Factory New", "Nova de Fábrica"),
    ("Minimal Wear", "Pouco Usada"),
    ("Field-Tested", "Testada em Campo"),
    ("Well-Worn", "Bem Desgastada"),
    ("Battle-Scarred", "Veterana de Guerra"),
)


def _outros_desgastes_da_skin(scan: "dict | None", name: str) -> list[dict]:
    """Compara os desgastes da mesma skin usando apenas scan + catálogo local."""
    if not name or not _SUFIXO_DESGASTE_RE.search(name):
        return []
    prefixo = _SUFIXO_DESGASTE_RE.sub("", name).strip()
    indice_scan = {
        r.get("name"): r for r in ((scan or {}).get("results") or [])
        if isinstance(r, dict) and r.get("name")
    }
    variantes: list[dict] = []
    for wear_en, wear_pt in _ORDEM_DESGASTES:
        cand_nome = f"{prefixo} ({wear_en})"
        rotulo = wear_en if i18n.ingles() else wear_pt
        r = indice_scan.get(cand_nome)
        if r is not None:
            preco = r.get("price")
            variantes.append({
                "name": cand_nome,
                "desgaste": rotulo,
                "price_fmt": fmt.brl(preco) if preco is not None else "—",
                "preco": preco,
                "score": int(r["score"]) if r.get("score") is not None else None,
                "atual": cand_nome == name,
            })
            continue
        linha = catalogo.item(cand_nome)
        if linha and linha.get("preco") is not None:
            cartao = _cartao_do_catalogo(linha)
            variantes.append({
                "name": cand_nome,
                "desgaste": rotulo,
                "price_fmt": cartao.get("price_fmt") or "—",
                "preco": cartao.get("price"),
                "score": None,
                "atual": cand_nome == name,
            })
    return variantes if len(variantes) >= 2 else []


def _desgastes_extremos(variantes: "list[dict] | None") -> "dict | None":
    """O desgaste mais barato e o mais caro da skin (29/12, perguntas do
    item). None com menos de dois preços ou diferença que some no
    arredondamento ("1,0 vezes o preço" não diz nada)."""
    com = [v for v in variantes or [] if v.get("preco")]
    if len(com) < 2:
        return None
    menor, maior = min(com, key=lambda v: v["preco"]), max(com, key=lambda v: v["preco"])
    vezes = round(maior["preco"] / menor["preco"], 1)
    if vezes < 1.1:
        return None
    txt = f"{vezes:.1f}" if vezes < 10 else f"{vezes:.0f}"
    return {"menor": menor, "maior": maior,
            "vezes_txt": txt if i18n.ingles() else txt.replace(".", ",")}




_VERSOES_ITEM = (("", "Normal"), ("StatTrak™ ", "StatTrak™"), ("Souvenir ", "Souvenir"))


def _partes_do_nome(nome: str) -> "tuple[str, str, str] | None":
    """("★ " ou "", versão "StatTrak™ "/"Souvenir "/"", skin sem desgaste)
    de um nome com desgaste; None se o nome não tem desgaste."""
    if not nome or not _SUFIXO_DESGASTE_RE.search(nome):
        return None
    n = nome.strip()
    estrela = ""
    if n.startswith("★ "):
        estrela, n = "★ ", n[2:]
    versao = next((v for v, _r in _VERSOES_ITEM if v and n.startswith(v)), "")
    n = n[len(versao):]
    return estrela, versao, _SUFIXO_DESGASTE_RE.sub("", n).strip()


def _tabela_desgastes(scan: "dict | None", name: str) -> "dict | None":
    """Preço por desgaste com StatTrak™ e Souvenir lado a lado (11/12,
    item 17 do checklist). Só scan + catálogo local, sem rede. Coluna só
    aparece se tiver ao menos um preço; célula sem item fica "—" (não
    existe ou não temos preço), nunca um valor estimado."""
    partes = _partes_do_nome(name)
    if partes is None:
        return None
    estrela, _versao, base = partes
    indice = {r.get("name"): r for r in ((scan or {}).get("results") or [])
              if isinstance(r, dict) and r.get("name")}
    linhas, usadas, total = [], set(), 0
    for wear_en, wear_pt in _ORDEM_DESGASTES:
        celulas = []
        for prefixo, _rotulo in _VERSOES_ITEM:
            cand = f"{estrela}{prefixo}{base} ({wear_en})"
            r = indice.get(cand)
            cel = None
            if r is not None and r.get("price") is not None:
                cel = {"name": cand, "price_fmt": fmt.brl(float(r["price"])),
                       "score": int(r["score"]) if r.get("score") is not None else None}
            else:
                linha = catalogo.item(cand)
                if linha and linha.get("preco") is not None:
                    cel = {"name": cand,
                           "price_fmt": _cartao_do_catalogo(linha).get("price_fmt") or "—",
                           "score": None}
            if cel is not None:
                cel["atual"] = cand == name
                usadas.add(prefixo)
                total += 1
            celulas.append(cel)
        linhas.append({"desgaste": wear_en if i18n.ingles() else wear_pt, "celulas": celulas})
    if total < 2:
        return None
    idx = [i for i, (pref, _r) in enumerate(_VERSOES_ITEM) if pref in usadas]
    linhas = [{"desgaste": ln["desgaste"], "celulas": [ln["celulas"][i] for i in idx]}
              for ln in linhas if any(ln["celulas"][i] for i in idx)]
    return {"colunas": [_VERSOES_ITEM[i][1] for i in idx], "linhas": linhas}


def _nomes_da_skin(nome: str) -> "list[tuple[str, int, int]]":
    """(nome no Mercado, índice do desgaste, índice da versão) de "AK-47 | Redline"."""
    estrela = "★ " if nome.startswith("★ ") else ""
    base = nome[len(estrela):]
    return [(f"{estrela}{prefixo}{base} ({wear})", i, j)
            for i, (wear, _pt) in enumerate(_ORDEM_DESGASTES)
            for j, (prefixo, _r) in enumerate(_VERSOES_ITEM)]


def _endereco_da_skin(nome: str) -> "str | None":
    """Endereço da página única da skin deste item, se ela tiver uma."""
    partes = _partes_do_nome(nome)
    end = skins_paginas.endereco(partes[2]) if partes else None
    return end if end in skins_paginas.POR_ENDERECO else None


def _celulas_de_skin(nomes: "list[str]", no_scan: dict, no_catalogo: dict,
                     scan: "dict | None") -> "dict[str, dict]":
    """Preço da Steam de cada nome: o da coleta ou, sem ele, o do catálogo. A
    nota só vai nos itens que a lista pública mostra (`buy_candidates`)."""
    linhas = [no_scan[n] for n in nomes if n in no_scan]
    visiveis = {c["name"] for c in recommendations.buy_candidates(
        linhas, owned_names=set(), limit=len(linhas))} if linhas else set()
    agora, out = time.time(), {}
    for n in nomes:
        r, cat = no_scan.get(n), no_catalogo.get(n)
        if r is not None and r.get("price"):
            preco, a_venda, venda = float(r["price"]), r.get("supply"), False
            ts = r.get("coletado_em") or (scan or {}).get("ts")
        elif cat and cat.get("preco"):
            preco, a_venda, ts = float(cat["preco"]), cat.get("a_venda"), cat.get("atualizado_em")
            venda = cat.get("fonte_preco") == "csgotrader"
        else:
            continue
        sem = _sem_anuncio(a_venda, None) is not None
        fresco = bool(ts) and agora - float(ts) < 36 * 3600
        out[n] = {
            "name": n, "preco": preco, "price_fmt": fmt.brl(preco),
            "score": (int(r["score"]) if r is not None and n in visiveis
                      and r.get("score") is not None else None),
            "sem_anuncio": sem, "idade": "" if fresco or not ts else scan_store.idade_txt(ts),
            "oferta": fresco and not venda and not sem}
    return out


def _dados_da_skin(scan: "dict | None", nome: str) -> dict:
    """Tudo o que a página /skin/<endereço> mostra."""
    combos = _nomes_da_skin(nome)
    nomes = [n for n, _i, _j in combos]
    procurados = set(nomes)
    no_scan = {r["name"]: r for r in (scan or {}).get("results") or []
               if isinstance(r, dict) and r.get("name") in procurados}
    no_cat = catalogo.itens(nomes)
    cels = _celulas_de_skin(nomes, no_scan, no_cat, scan)
    versoes = sorted({j for n, _i, j in combos if n in cels})
    linhas = []
    for i, (en, pt) in enumerate(_ORDEM_DESGASTES):
        da_linha = {j: cels.get(n) for n, ii, j in combos if ii == i}
        if any(da_linha.values()):
            linhas.append({"desgaste": en if i18n.ingles() else pt,
                           "celulas": [da_linha[j] for j in versoes]})
    normais = [(n, i) for n, i, j in combos if j == 0]
    com_preco = [cels[n] for n, _i in normais if n in cels and not cels[n]["sem_anuncio"]]
    barato = min(com_preco, key=lambda c: c["preco"]) if com_preco else None
    caro = max(com_preco, key=lambda c: c["preco"]) if com_preco else None
    desgaste = {n: (_ORDEM_DESGASTES[i][0] if i18n.ingles() else _ORDEM_DESGASTES[i][1])
                for n, i in normais}
    icone = next((x["icon"] for n in nomes for x in (no_scan.get(n), no_cat.get(n))
                  if x and x.get("icon")), skins_paginas.ICONES.get(nome))
    dado = {"name": nome, "icon": icone,
            "name_color": next((r["name_color"] for r in no_scan.values() if r.get("name_color")), None)}
    _enriquecer_com_icone([dado])
    classe = _raridade_classe(dado) or next(
        ("raridade-" + r["raridade"] for r in no_cat.values() if r.get("raridade")), "")
    faixa = next((f for f in (variacao.faixa_de_desgaste(n) for n in nomes) if f), None)
    ofertas = [c["preco"] for c in cels.values() if c["oferta"]]
    return {
        **dado, "raridade_classe": classe, "arma": skins_paginas.arma(nome),
        "titulo": nome.removeprefix("★ ").replace(" | ", " "),
        "nome_curto": nome.partition(" | ")[2],
        "colunas": [_VERSOES_ITEM[j][1] for j in versoes], "linhas": linhas,
        "barato": barato and {**barato, "desgaste": desgaste[barato["name"]]},
        "caro": caro and {**caro, "desgaste": desgaste[caro["name"]]},
        "faixa": faixa, "tem_fases": "Doppler" in nome,
        "stattrak": 1 in versoes, "souvenir": 2 in versoes,
        "ofertas": ({"menor": min(ofertas), "maior": max(ofertas), "n": len(ofertas)}
                    if ofertas else None),
        "lojas": _lojas_da_skin(normais, cels, desgaste),
        "outras": [{"nome": n.partition(" | ")[2], "endereco": skins_paginas.endereco(n)}
                   for n in dict(skins_paginas.por_arma())[skins_paginas.arma(nome)] if n != nome][:12],
    }


def _lojas_da_skin(normais, cels: dict, desgaste: dict) -> "list[dict]":
    """A loja parceira mais barata de cada desgaste (versão normal), com o
    preço de até 36 h. Sempre pelo menor preço, nunca por comissão."""
    ativos = {p["slug"]: p for p in afiliados.ativos() if p["slug"] in _LOJAS_COM_PRECO}
    if not ativos:
        return []
    try:
        lote = precos_lojas.precos_dos_itens([n for n, _i in normais], list(ativos))
        cambio = catalogo.cambio() if lote else None
    except Exception:
        _logger.warning("preço das lojas (skin): leitura falhou", exc_info=True)
        return []
    if not cambio:
        return []
    out = []
    for n, _i in normais:
        if not lote.get(n):
            continue
        slug, pr = min(lote[n].items(), key=lambda x: x[1]["usd"])
        reais, steam = pr["usd"] * cambio, cels.get(n)
        out.append({
            "name": n, "desgaste": desgaste[n], "slug": slug, "loja": ativos[slug]["nome"],
            "logo": ativos[slug].get("logo"),
            "preco_txt": fmt.usd(pr["usd"]) if fmt.moeda_atual() == "USD" else fmt.brl(reais),
            "pct": (round((reais / steam["preco"] - 1) * 100)
                    if steam and not steam["idade"] and not steam["sem_anuncio"] else None),
            "idade": scan_store.idade_txt(pr["ts"])})
    return out


def _grupos_de_skins(scan: "dict | None") -> "list[dict]":
    """/skins: cada skin com imagem e o menor preço na versão normal."""
    combos = {s: [n for n, _i, j in _nomes_da_skin(s) if j == 0] for s in skins_paginas.SKINS}
    nomes = [n for lista in combos.values() for n in lista]
    procurados = set(nomes)
    no_scan = {r["name"]: r for r in (scan or {}).get("results") or []
               if isinstance(r, dict) and r.get("name") in procurados}
    no_cat = catalogo.itens(nomes)
    cels = _celulas_de_skin(nomes, no_scan, no_cat, scan)
    grupos = []
    for arma, skins in skins_paginas.por_arma():
        itens = []
        for s in skins:
            linhas = [x for n in combos[s] for x in (no_scan.get(n), no_cat.get(n)) if x]
            com = [cels[n] for n in combos[s]
                   if n in cels and not cels[n]["sem_anuncio"] and not cels[n]["idade"]]
            it = {"name": s, "endereco": skins_paginas.endereco(s),
                  "nome_curto": s.partition(" | ")[2],
                  "icon": next((x["icon"] for x in linhas if x.get("icon")),
                               skins_paginas.ICONES.get(s)),
                  "preco": min(com, key=lambda c: c["preco"])["price_fmt"] if com else ""}
            it["raridade_classe"] = _raridade_classe(it) or next(
                ("raridade-" + x["raridade"] for x in linhas if x.get("raridade")), "")
            itens.append(it)
        _enriquecer_com_icone(itens)
        grupos.append({"arma": arma, "itens": itens})
    return grupos


_PAGINAS_NA_BUSCA_MAX = 4


def _paginas_da_busca(scan: "dict | None", busca: "str | None") -> "list[dict]":
    """Páginas únicas de skin que a busca identifica (01/01/2027). "dragon lore"
    só mostrava adesivos: a AWP não tem anúncio na Steam, e por isso não está no
    catálogo, mas tem página. Busca ampla ("awp", "karambit") não mostra nenhuma."""
    grupos = _compilar_busca(busca)
    if not grupos:
        return []
    achadas = [s for s in skins_paginas.SKINS
               if _busca_bate_compilada(
                   _texto_busca(_nome_para_busca(s, localize_name(s))), grupos)]
    if not achadas or len(achadas) > _PAGINAS_NA_BUSCA_MAX:
        return []
    # Nome mais curto antes: em "butterfly fade", a Fade vem antes da Marble Fade.
    achadas.sort(key=lambda s: len(s.split()))
    prontas = {it["name"]: it for g in _lista_pronta("skins", scan, lambda: _grupos_de_skins(scan))
               for it in g["itens"]}
    return [{**prontas[s], "preco_txt": (
        i18n.t("a partir de {preco}", preco=prontas[s]["preco"]) if prontas[s]["preco"] else "")}
        for s in achadas if s in prontas]


def _arma_do_item(nome: str) -> str:
    """"AK-47" de "StatTrak™ AK-47 | Redline (Field-Tested)"; "" sem " | "."""
    n = (nome or "").strip()
    for prefixo in ("★ ", "StatTrak™ ", "Souvenir "):
        if n.startswith(prefixo):
            n = n[len(prefixo):]
    arma, sep, _resto = n.partition(" | ")
    return arma.strip() if sep else ""


def _itens_parecidos(scan: "dict | None", item: dict, limite: int = 4) -> "list[dict]":
    """Até 4 itens com nota da mesma coleção (caixa de origem) ou da mesma
    arma (11/12, item 17). Uma versão por skin (a de maior nota), fora a
    própria skin (os desgastes dela já estão na tabela). Primeiro os da
    mesma coleção; dentro de cada grupo, maior nota primeiro. Só itens que
    a lista pública mostra (o mesmo filtro da página do item)."""
    if not scan or not item.get("name"):
        return []
    # Coleção pelos arquivos do jogo (16/12): só armas têm coleção; faca e
    # luva vêm do sorteio raro de várias caixas e não são "da mesma
    # coleção" de nada. Nunca por trecho do nome.
    bruta = _origem_bruta(item["name"])
    sids = bruta[0] if bruta else frozenset()
    arma = _arma_do_item(item["name"])
    if not sids and not arma:
        return []
    proprio = _skin_base(item["name"])
    brutos = []
    for r in scan.get("results") or []:
        if not isinstance(r, dict) or not r.get("name") or r.get("score") is None:
            continue
        if r.get("price") is None or _skin_base(r["name"]) == proprio:
            continue
        b_r = _origem_bruta(r["name"]) if sids else None
        mesma_colecao = bool(b_r) and bool(sids & b_r[0])
        mesma_arma = bool(arma) and _arma_do_item(r["name"]) == arma
        if mesma_colecao or mesma_arma:
            brutos.append((r, mesma_colecao))
    if not brutos:
        return []
    visiveis = {c["name"] for c in recommendations.buy_candidates(
        [r for r, _m in brutos], owned_names=set(), limit=len(brutos))}
    melhores: "dict[str, tuple[dict, bool]]" = {}
    for r, mesma_colecao in brutos:
        if r["name"] not in visiveis:
            continue
        chave = _skin_base(r["name"])
        atual = melhores.get(chave)
        if atual is None or int(r["score"]) > int(atual[0]["score"]):
            melhores[chave] = (r, mesma_colecao)
    ordem = sorted(melhores.values(), key=lambda x: (not x[1], -int(x[0]["score"]), x[0]["name"]))
    cols = _indice_origem()["colecoes"]

    def _motivo_txt(r: dict, mesma_colecao: bool) -> str:
        if not mesma_colecao:
            return i18n.t("Mesma arma")
        comum = sorted(sids & _origem_bruta(r["name"])[0])
        nome_col = cols.get(comum[0], {}).get("nome") if comum else ""
        rotulo = i18n.t("Mesma coleção")
        return f"{rotulo} · {_nome_colecao(nome_col)}" if nome_col else rotulo

    return [{
        "name": r["name"],
        "name_fmt": localize_name(r["name"]),
        "price_fmt": fmt.brl(float(r["price"])),
        "score": int(r["score"]),
        "motivo": "Mesma coleção" if mesma_colecao else "Mesma arma",
        "motivo_txt": _motivo_txt(r, mesma_colecao),
        # 22/12: imagem da skin no cartão (ícone já guardado pelo worker).
        "icon_url": (url_for("icone_cache", hash_icone=r["icon"], v=3, tam=96)
                     if r.get("icon") else None),
        "icon_url_2x": (url_for("icone_cache", hash_icone=r["icon"], v=3)
                        if r.get("icon") else None),
        "raridade_classe": _raridade_classe(r),
    } for r, mesma_colecao in ordem[:limite]]


_VENDAS_DIAS = 14
_VENDAS_VALIDADE_DIAS = 30


def _vendas_por_dia(nome: str, hoje: "date | None" = None) -> "dict | None":
    """Os últimos 14 dias do histórico diário de vendas do Mercado da Steam
    (mediana e número de vendas), já guardado pelo worker; a página só lê o
    SQLite, sem rede. Sem dado, ou com o último dia de mais de 30 dias
    atrás, devolve None e a seção não aparece. Dia que falta na janela
    fica "sem dado", nunca um valor estimado. A mediana vem em dólar e é
    convertida pela cotação do Banco Central guardada (sem cotação, fica
    em dólar)."""
    from lodout import cotacoes, fonte_csmarket
    try:
        linhas = fonte_csmarket.vendas(nome)
    except Exception:
        _logger.warning("vendas por dia: leitura falhou", exc_info=True)
        return None
    por_dia = {}
    for dia, mediana, volume in linhas:
        try:
            por_dia[date.fromisoformat(str(dia))] = (float(mediana), int(volume or 0))
        except (TypeError, ValueError):
            continue
    if not por_dia:
        return None
    hoje = hoje or datetime.now(timezone.utc).date()
    ultimo = max(por_dia)
    if (hoje - ultimo).days > _VENDAS_VALIDADE_DIAS:
        return None
    cot = (cotacoes.ler().get("USD") or {}).get("brl")
    em_ingles = i18n.ingles()
    dias = []
    for i in range(_VENDAS_DIAS):
        d = ultimo - timedelta(days=i)
        valor = por_dia.get(d)
        rotulo = d.strftime("%b %d") if em_ingles else d.strftime("%d/%m")
        if valor is None:
            dias.append({"dia": rotulo, "iso": d.isoformat(), "mediana_fmt": None, "vendas": None})
            continue
        mediana_usd, vendas_n = valor
        dias.append({
            "dia": rotulo, "iso": d.isoformat(), "vendas": vendas_n,
            "mediana_fmt": fmt.brl(mediana_usd * cot) if cot else fmt.usd(mediana_usd),
        })
    com_dado = [x for x in dias if x["mediana_fmt"] is not None]
    return {
        "dias": dias,
        "dias_com_dado": len(com_dado),
        "total_vendas": sum(x["vendas"] or 0 for x in com_dado),
        "ate": dias[0]["dia"],
        "em_dolar": not cot,
    }


def _url_comparar_desgastes(outros_desgastes: "list[dict]", atual_nome: str) -> "str | None":
    """Monta link 1-clique para /comparar com o desgaste atual + até 2 outros
    desgastes desta mesma skin presentes no último scan (com nota)."""
    com_nota = [dg["name"] for dg in outros_desgastes if dg.get("score") is not None]
    if atual_nome not in com_nota or len(com_nota) < 2:
        return None
    outros = [n for n in com_nota if n != atual_nome]
    escolhidos = [atual_nome] + outros[:2]
    return url_for("comparar", nomes=",".join(escolhidos))


def _similares_para_comparar(scan: "dict | None", item: dict) -> "tuple[list[dict], str | None]":
    """Para itens sem múltiplos desgastes com nota (caixas, cápsulas ou skins
    com 1 desgaste), sugere até 2 itens da mesma categoria na faixa de preço
    mais próxima para comparação lado a lado com 1 clique."""
    if not scan or not item.get("name"):
        return [], None
    atual_nome = item["name"]
    atual_cat = (item.get("category") or "").strip().lower()
    atual_preco = float(item.get("price") or 0)
    if atual_preco <= 0:
        return [], None
    candidatos = []
    vistos: set[str] = {atual_nome}
    for r in scan.get("results") or []:
        if not isinstance(r, dict):
            continue
        rn = r.get("name") or ""
        rp = r.get("price")
        rs = r.get("score")
        if not rn or rn in vistos or rp is None or float(rp) <= 0 or rs is None:
            continue
        rcat = (r.get("category") or "").strip().lower()
        if atual_cat and rcat != atual_cat:
            continue
        vistos.add(rn)
        diff_rel = abs(float(rp) - atual_preco) / max(atual_preco, 0.01)
        candidatos.append((diff_rel, -int(rs), {
            "name": rn,
            "name_fmt": localize_name(rn),
            "price_fmt": fmt.brl(float(rp)),
            "score": int(rs),
            "icon_url": (url_for("icone_cache", hash_icone=r["icon"], v=3, tam=96)
                         if r.get("icon") else None),
            "icon_url_2x": (url_for("icone_cache", hash_icone=r["icon"], v=3)
                            if r.get("icon") else None),
            "raridade_classe": _raridade_classe(r),
            "url_comparar": url_for("comparar", nomes=f"{atual_nome},{rn}"),
        }))
    if not candidatos:
        return [], None
    candidatos.sort(key=lambda x: (x[0], x[1]))
    top2 = [c[2] for c in candidatos[:2]]
    nomes_todos = [atual_nome] + [c["name"] for c in top2]
    return top2, url_for("comparar", nomes=",".join(nomes_todos))


def _candidato_por_nome(scan: "dict | None", name: str) -> "dict | None":
    """Encontra e formata um único item público do scan pelo nome exato,
    aplicando exatamente o filtro de `buy_candidates` sem formatar os demais."""
    if not scan or not name:
        return None
    alvos = [r for r in scan.get("results") or [] if r.get("name") == name]
    if not alvos:
        return None
    base = recommendations.buy_candidates(alvos, owned_names=set(), limit=1)
    if not base:
        return None
    return _formatar_candidato(dict(base[0]), com_icone=False, com_historico=False)


_SUFIXO_DESGASTE_RE = re.compile(
    r"\s*\((?:Factory New|Minimal Wear|Field-Tested|Well-Worn|"
    r"Battle-Scarred)\)\s*$")


def _skins_da_coleta(n: int = 4) -> list:
    """Skins reais da última coleta, para dar rosto às páginas de texto
    (/avaliar, /entrar, /sobre, /novidades; 23/12). As de maior nota, uma
    por skin, só arma, faca ou luva com imagem e sem alerta de alta. Só lê
    o arquivo já guardado (sem rede); sem coleta, lista vazia e a página
    segue sem imagens. Não é recomendação: a página diz o que são."""
    try:
        scan = scan_store.load_last_scan() or {}
    except Exception:
        return []
    itens = sorted((r for r in scan.get("results") or []
                    if r.get("icon") and r.get("score") is not None
                    and _eh_skin_home(r)
                    and _risco_nivel(r.get("pump_risk")) in ("low", "medium")),
                   key=lambda r: -(r.get("score") or 0))
    vistos: set = set()
    saida: list = []
    for r in itens:
        base = _skin_base(r.get("name") or "")
        if base in vistos:
            continue
        vistos.add(base)
        saida.append({
            "name": r["name"],
            "name_fmt": localize_name(r["name"]),
            "score": r.get("score"),
            "icon_url": url_for("icone_cache", hash_icone=r["icon"], v=3),
            "raridade_classe": _raridade_classe(r),
        })
        if len(saida) >= n:
            break
    return saida


def _skin_base(nome: str) -> str:
    """O MESMO skin, ignorando variante (StatTrak/Souvenir/★) e desgaste.

    Usado para o Top 20 não gastar 4 das 20 vagas com 4 desgastes da mesma
    AK-47 (01/12, com o CSMarketAPI trazendo livro de ofertas para quase
    todos). A nota de cada variante não muda: só a vitrine agrupa.
    """
    n = (nome or "").strip()
    for prefixo in ("StatTrak™ ", "Souvenir ", "★ "):
        if n.startswith(prefixo):
            n = n[len(prefixo):]
            break
    return _SUFIXO_DESGASTE_RE.sub("", n).strip().lower()


_CONTEUDO_CAIXAS: "dict[str, frozenset] | None" = None
_CONTEUDO_CAIXAS_LOCK = threading.Lock()


def _dia_do_mercado(dia: int) -> str:
    """Dia do histórico (dias desde 1970, UTC) como "25/12"."""
    return fmt.dia_mes_br(dia * 86400 + 43200)


# Altas e quedas na abertura da home (28/12): quantas, e o mínimo para mostrar.
_MOV_N = 5
_MOV_MIN = 3


def _mercado_na_home() -> "dict | None":
    """O bloco "Mercado em 7 dias" da home; None sem dado recente. Só lê o
    resumo já calculado, o mesmo da página Mercado."""
    dados = mercado.resumo()
    p = ((dados or {}).get("periodos") or {}).get("7")
    if not p or not mercado.recente(dados):
        return None
    saida = {"pct": p["pct"], "subiram": p["subiram"], "cairam": p["cairam"],
             "subiram_pct": round(p["subiram"] * 100 / p["n"]),
             "cairam_pct": round(p["cairam"] * 100 / p["n"]), "listas": [],
             "baratos": bool(((p.get("faixas") or {}).get("ate10") or {}).get("altas"))}
    if min(len(p["altas"]), len(p["quedas"])) < _MOV_MIN:
        return saida  # sem lista que preste: fica a linha e o Top 20
    metas = catalogo.metadados([i["name"] for c in ("altas", "quedas")
                                for i in p[c][:_MOV_N]])
    for chave in ("altas", "quedas"):
        itens = [{**i, "icon": (metas.get(i["name"]) or {}).get("icon"),
                  "price": i["preco"]} for i in p[chave][:_MOV_N]]
        _enriquecer_formatacao(itens)
        _enriquecer_com_icone(itens)
        saida["listas"].append((chave, itens))
    return saida


def _caixa_do_dia(scan: "dict | None") -> dict:
    """As duas skins da caixa do dia, prontas para mostrar (página e home)."""
    hoje = caixa_do_dia.dia(time.time())

    def montar() -> dict:
        itens = caixa_do_dia.skins(_candidatos_filtrados(
            scan, com_historico=False, com_icone=False, formatar=False))
        caros = [c for c in itens if c["price"] >= caixa_do_dia.PRECO_MIN]
        fora = caixa_do_dia.mais_barata_fora(caros, _lojas_por_item(caros, scan), hoje)
        barata = caixa_do_dia.boa_e_barata(itens, hoje, fora and fora["name"])
        escolhidas = {"fora": fora and dict(fora), "barata": barata and dict(barata)}
        prontas = [c for c in escolhidas.values() if c]
        _enriquecer_formatacao(prontas)
        _enriquecer_com_icone(prontas)
        return escolhidas

    if not scan:
        return {"fora": None, "barata": None}
    return _lista_pronta(f"caixa-{hoje}", scan, montar)


def _amostra_do_guia(itens: "list[dict]", ja_mostrados: "set[str]", n: int = 3) -> "list[dict]":
    """Até `n` itens da própria lista do guia, só para a imagem do cartão em
    /guias (26/12). Prefere os que ainda não apareceram noutro guia: as
    listas se repetem no começo. Quem não tem imagem fica de fora."""
    com_icone = [c for c in itens if c.get("icon")]
    novos = [c for c in com_icone if c["name"] not in ja_mostrados]
    escolhidos = [dict(c) for c in (novos if len(novos) >= n else com_icone)[:n]]
    ja_mostrados.update(c["name"] for c in escolhidos)
    _enriquecer_formatacao(escolhidos)
    _enriquecer_com_icone(escolhidos)
    return escolhidos


def _comparacoes_prontas(scan: dict) -> "list[dict]":
    """Até 3 comparações para quem abre /comparar sem item (26/12): o Top 3,
    as caixas com mais vendas no dia e uma skin do Top em desgastes
    diferentes. Só itens com nota, os mesmos da lista."""
    cands = _candidatos_filtrados(
        scan, com_historico=False, com_icone=False, formatar=False,
        dedup_skin=True, completos_primeiro=True)
    todos = _candidatos_filtrados(
        scan, com_historico=False, com_icone=False, formatar=False)
    grupos = [("Comparar Top {n} de hoje", cands[:3])]
    caixas = [c for c in todos if c.get("volume") and cases.is_container(c["name"])
              and _skins_da_caixa(c["name"])]
    caixas.sort(key=lambda c: -c["volume"])
    grupos.append(("As {n} caixas mais vendidas do dia", caixas[:3]))
    for topo in cands:
        if cases.is_container(topo["name"]) or " (" not in topo["name"]:
            continue
        base = topo["name"].rsplit(" (", 1)[0]
        irmas = [c for c in todos if c["name"].rsplit(" (", 1)[0] == base]
        if len(irmas) >= 2:
            grupos.append(("A mesma skin em {n} desgastes",
                           sorted(irmas, key=lambda c: -(c.get("price") or 0))[:3]))
            break
    prontas = []
    for titulo, itens in grupos:
        if len(itens) < 2:
            continue
        copia = [dict(c) for c in itens]
        _enriquecer_formatacao(copia)
        _enriquecer_com_icone(copia)
        prontas.append({"titulo": titulo, "nomes": [c["name"] for c in copia],
                        "itens": copia})
    return prontas


def _skins_da_caixa(nome_caixa: str) -> "frozenset | None":
    """Skins diferentes que a caixa pode dar, pelos arquivos do jogo: as
    armas da coleção dela (`tradeup_base.json`) e as facas e luvas do
    sorteio raro (`tradeup_raros.json`; cada fase conta uma vez, pelo
    nome). Chaves de `_skin_distinta`. None se a caixa não estiver na base
    (pacotes de lembrança, caixas fora do jogo): melhor não mostrar número
    do que mostrar um errado. Montado 1x por processo, sob demanda."""
    global _CONTEUDO_CAIXAS
    with _CONTEUDO_CAIXAS_LOCK:
        if _CONTEUDO_CAIXAS is None:
            from lodout import tradeup_base, tradeup_raros
            base, raros = tradeup_base.carregar(), tradeup_raros.carregar()
            por_colecao: dict[str, set] = {}
            for nome_skin, dados in (base.get("skins") or {}).items():
                for sid in (dados.get("col") or {}):
                    por_colecao.setdefault(sid, set()).add(_skin_distinta(nome_skin))
            listas = raros.get("listas") or {}
            for sid, info in (raros.get("colecoes") or {}).items():
                for entrada in listas.get(info.get("lista"), []):
                    por_colecao.setdefault(sid, set()).add(_skin_distinta(entrada[0]))
            mapa: dict[str, set] = {}
            for sid, col in (base.get("colecoes") or {}).items():
                for cont in col.get("containers") or []:
                    if cont.get("tipo") == "caixa":
                        mapa.setdefault(cont.get("nome"), set()).update(por_colecao.get(sid, ()))
            _CONTEUDO_CAIXAS = {k: frozenset(v) for k, v in mapa.items() if v}
        return _CONTEUDO_CAIXAS.get(nome_caixa)


_ORIGEM_IDX: "dict | None" = None
_ORIGEM_LOCK = threading.Lock()


def _indice_origem() -> dict:
    """Índice da origem de cada skin pelos arquivos do jogo (16/12, pedido
    do usuário: "nunca atribua caixa por trecho do nome"). Mesma fonte do
    /caixas: `tradeup_base.json` (arma -> coleção) e `tradeup_raros.json`
    (faca/luva -> coleções cujo sorteio raro a traz). Chaves de
    `_skin_distinta`. Montado 1x por processo, sob demanda."""
    global _ORIGEM_IDX
    with _ORIGEM_LOCK:
        if _ORIGEM_IDX is None:
            from lodout import tradeup_base, tradeup_raros
            base, raros = tradeup_base.carregar(), tradeup_raros.carregar()
            armas: dict[str, set] = {}
            for nome_skin, dados in (base.get("skins") or {}).items():
                armas.setdefault(_skin_distinta(nome_skin), set()).update(
                    (dados.get("col") or {}).keys())
            raro: dict[str, set] = {}
            listas = raros.get("listas") or {}
            for sid, info in (raros.get("colecoes") or {}).items():
                for entrada in listas.get(info.get("lista"), []):
                    raro.setdefault(_skin_distinta(entrada[0]), set()).add(sid)
            colecoes = {}
            for sid, col in (base.get("colecoes") or {}).items():
                colecoes[sid] = {
                    "nome": col.get("nome") or "",
                    # Caixas e os terminais lacrados (Sealed ... Terminal,
                    # marcados "outro" na base, mas abrem como caixa).
                    "caixas": [c.get("nome") for c in col.get("containers") or []
                               if c.get("nome") and (c.get("tipo") == "caixa" or (
                                   c.get("tipo") == "outro"
                                   and c["nome"].endswith(" Terminal")))],
                }
            _ORIGEM_IDX = {"armas": armas, "raro": raro, "colecoes": colecoes}
        return _ORIGEM_IDX


def _nome_colecao(nome_en: str) -> str:
    """"The Anubis Collection" -> "Coleção Anubis" (em inglês fica o nome
    oficial). Em português, o nome dos arquivos do jogo (24/12)."""
    if i18n.ingles():
        return nome_en
    return _nome_colecao_pt(nome_en)


def _ano_da_caixa(nome_caixa: str) -> int:
    try:
        return int(cases.case_status(nome_caixa).get("year") or 9999)
    except Exception:  # noqa: BLE001 -- só ordena; caixa sem registro vai pro fim
        return 9999


@functools.lru_cache(maxsize=8192)
def _origem_bruta(nome: str) -> "tuple | None":
    """Parte da origem que não depende do idioma: (sids das coleções da
    arma, sids das coleções cujo sorteio raro traz a faca/luva, caixas em
    inglês da mais antiga para a mais nova). None fora da base."""
    if not nome or cases.is_container(nome):
        return None
    idx = _indice_origem()
    chave = _skin_distinta(nome)
    sids_arma = frozenset(idx["armas"].get(chave) or ())
    sids_raro = frozenset() if sids_arma else frozenset(idx["raro"].get(chave) or ())
    if not sids_arma and not sids_raro:
        return None
    cols = idx["colecoes"]
    nomes_caixas = {cx for sid in (sids_arma or sids_raro)
                    for cx in cols.get(sid, {}).get("caixas", [])}
    caixas = tuple(sorted(nomes_caixas, key=lambda c: (_ano_da_caixa(c), c)))
    return sids_arma, sids_raro, caixas


def _origem_do_item(nome: "str | None") -> "dict | None":
    """Caixa(s) e coleção de um item pelos arquivos do jogo, ou None.

    Arma: a(s) coleção(ões) dela e as caixas dessas coleções. Faca/luva: as
    caixas cujo sorteio raro a traz (sem coleção: ela não é de coleção
    nenhuma). Item que está em várias caixas aparece em TODAS, da mais
    antiga para a mais nova -- o mesmo critério do /caixas, onde a skin
    conta em cada caixa que pode dá-la. Caixa, cápsula, adesivo e o que não
    está na base: None (a página mostra "—", nunca um nome chutado)."""
    bruta = _origem_bruta(nome or "")
    if bruta is None:
        return None
    sids_arma, sids_raro, caixas_en = bruta
    cols = _indice_origem()["colecoes"]
    colecoes = sorted(
        ({"sid": sid, "nome_en": cols[sid]["nome"], "nome": _nome_colecao(cols[sid]["nome"])}
         for sid in sids_arma if sid in cols and cols[sid]["nome"]),
        key=lambda c: c["nome_en"])
    caixas = [{"nome_en": cx, "nome": localize_name(cx)} for cx in caixas_en]
    return {"colecoes": colecoes, "caixas": caixas, "raro": bool(sids_raro),
            "sids": sids_arma or sids_raro}


def _origem_com_links(scan: "dict | None", nome: str) -> "dict | None":
    """`_origem_do_item` com o link de cada caixa que tem página no site
    (na coleta ou no catálogo); sem página, o nome vai sem link."""
    origem = _origem_do_item(nome)
    if not origem:
        return None
    na_coleta = {r.get("name") for r in (scan or {}).get("results") or []
                 if isinstance(r, dict)}
    for cx in origem["caixas"]:
        tem_pagina = cx["nome_en"] in na_coleta
        if not tem_pagina:
            try:
                tem_pagina = catalogo.item(cx["nome_en"]) is not None
            except Exception:  # noqa: BLE001 -- sem banco: só sem link
                tem_pagina = False
        cx["url"] = url_for("item_detail", name=cx["nome_en"]) if tem_pagina else None
    return origem


def _corrigir_caixa_pela_origem(c: dict) -> None:
    """Troca a caixa que a coleta deduziu por TRECHO do nome
    (`cases.case_status`: "Sport Gloves" -> Glove Case) pela dos arquivos
    do jogo (16/12, verdade de rótulo). Só exibição: a nota não muda.
    Uma caixa só: rótulo e status dela. Várias caixas ou coleção sem
    caixa: sem rótulo curto (a página do item lista todas). Arma, faca ou
    luva fora da base: sem rótulo, nunca um palpite. Caixas, cápsulas e
    adesivos ficam como vieram."""
    nome = c.get("name") or ""
    if not nome or cases.is_container(nome):
        return
    bruta = _origem_bruta(nome)
    if bruta is None:
        if " | " in nome or nome.startswith("★"):
            if not nome.startswith(("Sticker", "Patch", "Charm", "Graffiti",
                                    "Sealed Graffiti", "Music Kit")):
                c["case_label"] = ""
                c["case"] = None
                c["case_retired_at"] = None
        return
    caixas = bruta[2]
    if len(caixas) == 1:
        st = cases.case_status(caixas[0])
        c["case"] = caixas[0]
        c["case_label"] = st.get("label") or caixas[0]
        c["case_retired_at"] = st.get("retired_at")
    else:
        c["case"] = None
        c["case_label"] = ""
        c["case_retired_at"] = None


def _skin_distinta(nome: str) -> str:
    """Chave de UMA skin para contar skins distintas: tira todos os
    prefixos de versão (inclusive "★ StatTrak™ ", que `_skin_base` só
    descasca pela metade) e o desgaste. "★ StatTrak™ Karambit | Fade
    (Factory New)" e "★ Karambit | Fade (Minimal Wear)" dão a mesma chave."""
    n = (nome or "").strip()
    mudou = True
    while mudou:
        mudou = False
        for prefixo in ("StatTrak™ ", "Souvenir ", "★ "):
            if n.startswith(prefixo):
                n = n[len(prefixo):]
                mudou = True
    return _SUFIXO_DESGASTE_RE.sub("", n).strip().lower()


def _candidatos_filtrados(
        scan: "dict | None", categoria: "str | None" = None,
        nota_min: "float | None" = None,
        preco_max: "float | None" = None,
        busca: "str | None" = None,
        ordenar: str = "nota",
        liquidez_min: "str | None" = None,
        com_historico: bool = True,
        com_icone: bool = True,
        exterior: "str | None" = None,
        raridade_sel: "str | None" = None,
        versao: "str | None" = None,
        base_candidatos: "list[dict] | None" = None,
        formatar: bool = True,
        dedup_skin: bool = False,
        preco_min: "float | None" = None,
        arma: "str | None" = None,
        completos_primeiro: bool = False) -> list[dict]:
    """Candidatos públicos: sem dono (sem login ainda), já filtrados.

    `completos_primeiro` (11/12): no ranking por nota da home e no Top 20
    da API, as 20 primeiras vagas são dos itens com todos os fatores da
    nota (`recommendations.completos_primeiro(..., vagas=20)`); da 21ª em
    diante volta a ordem da nota para todos. Busca, Ranking e página do
    item não mudam.

    Sem limite aqui de propósito -- a paginação é responsabilidade de quem
    chama (a rota), não desta função. `buy_candidates` já ordena por nota
    (desc); `ordenar="preco"` reordena por preço (asc) depois.

    `com_historico=False` pula tendência/sparkline (2 leituras de disco
    por item) -- usar quando quem chama só vai exibir uma FATIA do
    resultado (ex. uma página de 10 em até ~150 candidatos) e vai chamar
    `_enriquecer_com_historico` só nessa fatia depois. Achado 2026-10-26:
    o `index()` lia o histórico de TODOS os candidatos em toda visita,
    mesmo mostrando só uma página por vez.

    `com_icone=False` pula `icon_url`/`icon_url_2x` (2 `url_for` por
    item, caro -- envolve o roteador do Flask) pelo mesmo motivo; usar
    `_enriquecer_com_icone` só na fatia exibida depois. Achado
    2026-11-09 (profiling ao vivo): essas duas chamadas pra TODOS os
    candidatos eram 42% do tempo da home inteira.

    `formatar=False` pula também os campos derivados de exibição (URLs
    escapadas, raridade, `fmt.brl`, `raw_score` e `localize_name` quando
    não há busca) -- quem exibe uma fatia chama `_enriquecer_formatacao`
    depois só nos itens que aparecem na tela.

    `liquidez_min` usa a mesma faixa nomeada de `signals.liquidity_depth`
    (pedido numa pesquisa de como outros sites de skin expõem liquidez,
    2026-11-02) -- item sem o dado (volume/histórico insuficiente) fica
    de fora quando o filtro está ativo: não dá pra confirmar que atende
    o mínimo pedido, mesmo critério "não promete o que não sabe" do
    resto do site.
    """
    if not scan:
        return []
    # Não altere `candidatos`: podem ser os itens guardados. A cópia é feita
    # no laço, só de quem passa nos filtros.
    candidatos = (base_candidatos
                  if base_candidatos is not None
                  else _base_guardada(scan)
                  if scan_store.versao(scan) is not None
                  else recommendations.buy_candidates(
                      scan["results"], owned_names=set(),
                      limit=len(scan["results"]) or 1))
    grupos_busca = _compilar_busca(busca) if busca else None
    liquidez_idx = (_LIQUIDEZ_ORDEM.index(liquidez_min)
                    if liquidez_min and liquidez_min in _LIQUIDEZ_ORDEM
                    else None)
    out = []
    for c in candidatos:
        if categoria and c.get("category") != categoria:
            continue
        if nota_min is not None and (c.get("score") or 0) < nota_min:
            continue
        if preco_min is not None and (c.get("price") is None or c["price"] < preco_min):
            continue
        if preco_max is not None and (c.get("price") or 0) > preco_max:
            continue
        if arma and _extrair_arma(c.get("name") or "") != arma:
            continue
        if liquidez_idx is not None:
            band = (c.get("liquidity_depth") or {}).get("band")
            if band not in _LIQUIDEZ_ORDEM:
                continue
            if _LIQUIDEZ_ORDEM.index(band) < liquidez_idx:
                continue
        if not _passa_filtros_steam(c, exterior, raridade_sel, versao):
            continue
        name_fmt = None
        if grupos_busca is not None:
            nome = c.get("name") or ""
            name_fmt = localize_name(nome)
            if not _busca_bate_compilada(
                    _texto_pesquisavel(nome, name_fmt),
                    grupos_busca):
                continue
        c = dict(c)
        if formatar:
            _formatar_candidato(c, com_icone=com_icone,
                                com_historico=com_historico, name_fmt=name_fmt)
        out.append(c)
    if ordenar == "preco":
        out.sort(key=lambda c: c.get("price") if c.get("price") is not None
                 else float("inf"))
    reservar = completos_primeiro and ordenar == "nota"
    if reservar:
        universo = scan.get("results") or []
        pos_nota = {id(c): i for i, c in enumerate(out)}
        # Top 20 pela média de 5 dias (28/12, DESLIGADO: top_estavel.py).
        pela_media = top_estavel.ordenar(out, universo, scan.get("ts"))
        if pela_media is not None:
            out = pela_media
        # Antes da vaga por skin: se a skin tem um desgaste com todos os
        # fatores, é ele que a representa no ranking da home.
        out = recommendations.completos_primeiro(out, universo=universo)
    if dedup_skin:
        # Uma vaga por skin: a lista já vem ordenada (nota desc, desempate
        # pela nota crua), então a 1ª variante de cada skin é a melhor.
        vistos, unicos = set(), []
        for c in out:
            base = _skin_base(c.get("name") or "")
            if base in vistos:
                continue
            vistos.add(base)
            unicos.append(c)
        out = unicos
    if reservar:
        # Só as 20 primeiras vagas são dos itens completos; da 21ª em
        # diante volta a ordem da nota para todos (pedido de 11/12).
        if pela_media is not None:
            frente = [c for c in out if recommendations.fatores_completos(c)
                      ][:_LIMIT_CANDIDATOS]
            na_frente = {id(c) for c in frente}
            return frente + sorted((c for c in out if id(c) not in na_frente),
                                   key=lambda c: pos_nota[id(c)])
        out.sort(key=lambda c: pos_nota[id(c)])
        out = recommendations.completos_primeiro(
            out, universo=universo, vagas=_LIMIT_CANDIDATOS)
    return out


def run(host: str = "127.0.0.1", port: int = 5050) -> None:
    """Dev server do Flask. Produção troca por gunicorn/waitress (Fase 3)."""
    create_app().run(host=host, port=port, debug=False)


if __name__ == "__main__":
    run()
