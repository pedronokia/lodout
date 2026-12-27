"""Preços do Mercado da Steam pelo Skinstrack (desde 30/11/2026).

Por quê: desde 28/11 a Steam responde 429 a toda consulta do Mercado que sai
de rede de servidor (VM da Oracle, IP novo, Cloudflare); do navegador de uma
casa a mesma página abre normal. O plano grátis do Skinstrack
(`/v2/free/items`) devolve, numa chamada só, o menor preço, quantos anúncios
há e a maior encomenda de cada item do Mercado da Steam, com até 4 h de
atraso. Limite: 50 chamadas por mês; o worker faz 1 por dia.

O que a resposta traz e o que não traz (medido em 30/11, 15.924 itens):
  - `price` e `count` (menor preço e anúncios à venda);
  - `meta.buy_order`, a maior encomenda, que vem SEMPRE em dólar, mesmo
    pedindo `currency=BRL`. Por isso a chamada é em dólar e tudo é
    convertido aqui pela mesma cotação (a diferença entre anúncio e
    encomenda não depende dela);
  - `volume` vem 0 e não há o NÚMERO de encomendas: os fatores de volume
    ("Vende muito perto do que tem à venda", "Muito negociado") e o do livro
    de ofertas ("Bem mais encomendas do que itens à venda") ficam sem dado. Nada é
    inventado no lugar.
  - Nenhum histórico: o histórico de cada item é o da Steam guardado até o
    bloqueio (`scan_engine._ler_pagina_guardada`) mais 1 ponto por dia
    daqui, do mercado INTEIRO (`historico.sqlite3`; ~15.700 itens por dia,
    então SQLite em vez de JSON, que não caberia na memória do worker).
    Item sem cópia da Steam ganha nota quando junta `_DIAS_PARA_NOTA` dias
    (`alvos_com_historico`).

Cotação: reais por dólar medidos uma vez contra a última coleta feita na
Steam (mediana de preço em reais ÷ preço em dólar daqui, nos itens dos dois)
-- é a conversão da própria Steam -- e depois acompanhada pela PTAX do Banco
Central (`cotacao_ptax`), que é pública e grátis.

Junção do histórico: a Steam guarda a MEDIANA das vendas; daqui vem o MENOR
ANÚNCIO, que costuma ficar um pouco acima. Para não criar uma "subida" falsa
na emenda, cada item guarda `ajuste` = mediana ÷ menor preço da sua última
coleta na Steam (mesmo instante), e os pontos novos do histórico usam
`preço × ajuste`. O preço mostrado no site continua o menor anúncio.

Termos do Skinstrack: o uso em projeto que acrescenta valor é permitido;
revender os dados crus ou montar uma API concorrente, não. A chave fica no
segredo SKINSTRACK_API_KEY do GitHub e chega ao worker como
`LODOUT_SKINSTRACK_KEY`; nunca vai para log nem para o disco.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from lodout import _paths
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)

URL = "https://api.skinstrack.com/v2/free/items"
URL_PTAX = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
            "CotacaoDolarPeriodo(dataInicial=@dataInicial,"
            "dataFinalCotacao=@dataFinalCotacao)")

LIMITE_MES = 50
# Sobra do mês para testes à mão e para uma falha ou outra.
_RESERVA_MES = 5
_RENOVA_H_PADRAO = 20.0
# Dado do Skinstrack mais velho que isto não vira coleta nova.
_VALIDADE_H = 36.0
_HIST_DIAS = 400
_AJUSTE_FAIXA = (0.75, 1.05)
_CAMBIO_FAIXA = (3.0, 9.0)
_CALIBRA_MIN_PARES = 30
# Encomenda: a maior encomenda daqui veio ~5% abaixo da medida na Steam em
# 27/11 com o menor preço igual (comparação de 30/11, 49 itens, mediana
# 0,952). Corrigida pela razão medida uma vez, como a cotação.
_ENCOMENDA_MIN_PARES = 15
_ENCOMENDA_FAIXA = (0.9, 1.15)
_TIMEOUT_S = 120.0

# Contexto do ciclo em curso (preenchido por `preparar`).
_CONTEXTO: dict = {}


# ── Caminhos e estado ────────────────────────────────────────────────

def _pasta() -> Path:
    return _paths.DATA_DIR / "skinstrack"


def _arq_ultimo() -> Path:
    return _pasta() / "ultimo.json.gz"


def _arq_historico_gz() -> Path:
    """Formato do primeiro dia (30/11), importado para o SQLite."""
    return _pasta() / "historico.json.gz"


def _arq_historico() -> Path:
    return _pasta() / "historico.sqlite3"


def _arq_estado() -> Path:
    return _pasta() / "estado.json"


def ligado() -> bool:
    return str(ambiente("FONTE_PRECOS", "steam")).strip().lower() == "skinstrack"


def _chave() -> str:
    return str(ambiente("SKINSTRACK_KEY", "") or "").strip()


def _ler_estado() -> dict:
    dados = _paths.load_json_record(_arq_estado(), {})
    return dados if isinstance(dados, dict) else {}


def _gravar_estado(estado: dict) -> None:
    _pasta().mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(_arq_estado(), json.dumps(estado, ensure_ascii=False))


def _ler_gz(arq: Path):
    try:
        return json.loads(gzip.decompress(arq.read_bytes()).decode("utf-8"))
    except FileNotFoundError:
        return None
    except Exception:
        _logger.warning("arquivo ilegível do Skinstrack: %s", arq.name)
        return None


def _gravar_gz(arq: Path, dados) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_bytes(arq, gzip.compress(
        json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))


def _mes(agora: float) -> str:
    return time.strftime("%Y-%m", time.gmtime(agora))


def chamadas_no_mes(estado: dict, agora: float) -> int:
    return int((estado.get("chamadas") or {}).get(_mes(agora)) or 0)


def _ts_iso(texto) -> "float | None":
    if not isinstance(texto, str) or not texto:
        return None
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# ── Download (1 chamada) ─────────────────────────────────────────────

def _http_get(url: str, **kw) -> httpx.Response:
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.get(url, **kw)


def _numero(v) -> "float | None":
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if v > 0 else None


def resumir_resposta(dados: dict) -> "dict[str, dict]":
    """Resposta da API -> {nome: {usd, anuncios, encomenda_usd, liquidez,
    atualizado}}, só com preço da Steam."""
    out: "dict[str, dict]" = {}
    for it in dados.get("items") or []:
        if not isinstance(it, dict):
            continue
        nome = it.get("market_hash_name")
        if not isinstance(nome, str) or not nome:
            continue
        steam = next((p for p in it.get("prices") or []
                      if isinstance(p, dict) and p.get("provider") == "steam"), None)
        if not steam:
            continue
        usd = _numero(steam.get("price"))
        if usd is None:
            continue
        anuncios = steam.get("count")
        out[nome] = {
            "usd": usd,
            "anuncios": (int(anuncios) if isinstance(anuncios, (int, float))
                         and not isinstance(anuncios, bool) else None),
            "encomenda_usd": _numero((steam.get("meta") or {}).get("buy_order")),
            "liquidez": it.get("liquidity") if isinstance(it.get("liquidity"), (int, float)) else None,
            "atualizado": _ts_iso(steam.get("updated_at")),
        }
    return out


def baixar(agora: "float | None" = None) -> dict:
    """Faz a chamada do dia e guarda o resumo em `ultimo.json.gz`.
    Devolve {"ok", "itens"|"erro"}. Conta a chamada antes de fazê-la (uma
    falha também gasta a cota)."""
    agora = time.time() if agora is None else agora
    chave = _chave()
    if not chave:
        return {"ok": False, "erro": "sem chave (LODOUT_SKINSTRACK_KEY)"}
    arq = _arq_estado()
    if arq.exists() and not os.access(arq, os.R_OK | os.W_OK):
        # 30/11: a comparação rodada como root (docker exec) deixou o
        # estado ilegível para o worker, que leu {} e perdeu a contagem do
        # mês. Sem ler a contagem, não arrisca passar da cota.
        _logger.error("Skinstrack: estado.json sem permissão; download recusado")
        return {"ok": False, "erro": "estado sem permissão"}
    estado = _ler_estado()
    usadas = chamadas_no_mes(estado, agora)
    if usadas >= LIMITE_MES - _RESERVA_MES:
        return {"ok": False, "erro": f"cota do mês: {usadas} chamadas"}
    chamadas = dict(estado.get("chamadas") or {})
    chamadas = {m: n for m, n in chamadas.items() if m >= _mes(agora - 62 * 86400)}
    chamadas[_mes(agora)] = usadas + 1
    estado["chamadas"] = chamadas
    estado["ultima_tentativa_ts"] = agora
    _gravar_estado(estado)
    try:
        resp = _http_get(URL, params={"currency": "USD"},
                         headers={"X-API-KEY": chave, "Accept": "application/json"},
                         timeout=_TIMEOUT_S)
    except httpx.HTTPError as e:
        erro = f"rede: {type(e).__name__}"
        estado["ultimo_erro"] = erro
        _gravar_estado(estado)
        return {"ok": False, "erro": erro}
    if resp.status_code != 200:
        erro = f"HTTP {resp.status_code}"
        estado["ultimo_erro"] = erro
        _gravar_estado(estado)
        return {"ok": False, "erro": erro}
    try:
        dados = resp.json()
    except ValueError:
        dados = None
    if not isinstance(dados, dict) or str(dados.get("currency") or "USD").upper() != "USD":
        estado["ultimo_erro"] = "resposta inesperada"
        _gravar_estado(estado)
        return {"ok": False, "erro": "resposta inesperada"}
    itens = resumir_resposta(dados)
    if len(itens) < 1000:
        estado["ultimo_erro"] = f"só {len(itens)} itens"
        _gravar_estado(estado)
        return {"ok": False, "erro": f"só {len(itens)} itens"}
    _gravar_gz(_arq_ultimo(), {"ts": agora, "itens": itens})
    estado["ultimo_ok_ts"] = agora
    estado["ultimo_itens"] = len(itens)
    estado.pop("ultimo_erro", None)
    _gravar_estado(estado)
    _logger.info("Skinstrack: %d itens baixados (%d chamadas no mês)",
                 len(itens), usadas + 1)
    return {"ok": True, "itens": len(itens)}


def carregar_ultimo() -> "dict | None":
    dados = _ler_gz(_arq_ultimo())
    if not isinstance(dados, dict) or not isinstance(dados.get("itens"), dict):
        return None
    return dados


# ── Cotação ──────────────────────────────────────────────────────────

def cotacao_ptax(agora: "float | None" = None) -> "float | None":
    """Dólar PTAX (venda) mais recente dos últimos 7 dias, do Banco Central.
    None se a consulta falhar."""
    agora = time.time() if agora is None else agora
    fim = datetime.fromtimestamp(agora, timezone.utc)
    ini = fim - timedelta(days=7)
    params = {
        "@dataInicial": ini.strftime("'%m-%d-%Y'"),
        "@dataFinalCotacao": fim.strftime("'%m-%d-%Y'"),
        "$format": "json",
        "$select": "cotacaoVenda,dataHoraCotacao",
    }
    try:
        resp = _http_get(URL_PTAX, params=params, timeout=30.0)
        valores = [v for v in (resp.json().get("value") or [])
                   if isinstance(v, dict)] if resp.status_code == 200 else []
    except (httpx.HTTPError, ValueError, AttributeError):
        return None
    if not valores:
        return None
    ultimo = max(valores, key=lambda v: str(v.get("dataHoraCotacao") or ""))
    v = _numero(ultimo.get("cotacaoVenda"))
    return v if v and _CAMBIO_FAIXA[0] <= v <= _CAMBIO_FAIXA[1] else None


def _resultados_da_steam(scan: "dict | None") -> list:
    return [r for r in (scan or {}).get("results") or []
            if isinstance(r, dict) and r.get("fonte") != "skinstrack"
            and not r.get("mantido_do_ciclo_anterior")]


def calibrar(itens: "dict[str, dict]", scan: "dict | None") -> dict:
    """Mede, uma vez, a cotação da Steam (reais do último scan feito na
    Steam ÷ dólar daqui) e o `ajuste` mediana/menor preço de cada item."""
    razoes, ajustes = [], {}
    for r in _resultados_da_steam(scan):
        nome, preco, mediana = r.get("name"), r.get("price"), r.get("median")
        if not isinstance(preco, (int, float)) or preco <= 0:
            continue
        it = itens.get(nome)
        if it and it.get("usd"):
            razoes.append(float(preco) / it["usd"])
        if isinstance(mediana, (int, float)) and mediana > 0:
            k = float(mediana) / float(preco)
            ajustes[nome] = round(min(_AJUSTE_FAIXA[1], max(_AJUSTE_FAIXA[0], k)), 4)
    out: dict = {"pares": len(razoes), "ajustes": ajustes}
    if len(razoes) >= _CALIBRA_MIN_PARES:
        cambio = statistics.median(razoes)
        if _CAMBIO_FAIXA[0] <= cambio <= _CAMBIO_FAIXA[1]:
            out["cambio"] = round(cambio, 4)
    return out


def calibrar_encomenda(itens: "dict[str, dict]", scan: "dict | None",
                       cambio: float) -> dict:
    """Razão maior encomenda da última coleta na Steam ÷ encomenda daqui
    (já em reais pela cotação base), nos itens que têm as duas."""
    razoes = []
    for r in _resultados_da_steam(scan):
        maior = (r.get("encomenda") or {}).get("maior")
        it = itens.get(r.get("name"))
        if (isinstance(maior, (int, float)) and maior > 0 and it
                and it.get("encomenda_usd")):
            razoes.append(float(maior) / (it["encomenda_usd"] * cambio))
    fator = None
    if len(razoes) >= _ENCOMENDA_MIN_PARES:
        f = statistics.median(razoes)
        fator = round(min(_ENCOMENDA_FAIXA[1], max(_ENCOMENDA_FAIXA[0], f)), 4)
    return {"pares": len(razoes), "fator": fator}


def cambio_do_dia(estado: dict, ptax: "float | None") -> "float | None":
    base = estado.get("cambio_base")
    if not isinstance(base, (int, float)):
        return None
    base_ptax = estado.get("ptax_base")
    if ptax and isinstance(base_ptax, (int, float)) and base_ptax > 0:
        return round(float(base) * ptax / float(base_ptax), 4)
    ultimo = estado.get("cambio_ultimo")
    return float(ultimo) if isinstance(ultimo, (int, float)) else float(base)


# ── Histórico diário ─────────────────────────────────────────────────

def _dia(ts: float) -> int:
    return int(ts // 86400)


_ESQUEMA_HIST = """
CREATE TABLE IF NOT EXISTS nomes (id INTEGER PRIMARY KEY, nome TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS pontos (
    item INTEGER NOT NULL,
    dia INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    preco REAL NOT NULL,
    encomenda REAL,
    anuncios INTEGER,
    PRIMARY KEY (item, dia)
) WITHOUT ROWID;
"""


def _conectar_historico() -> sqlite3.Connection:
    arq = _arq_historico()
    arq.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(arq), timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(_ESQUEMA_HIST)
    _migrar_gz(conn)
    return conn


def _gravar_pontos(conn: sqlite3.Connection,
                   pontos: "list[tuple[str, list]]") -> None:
    """[(nome, [ts, reais, encomenda_reais, anuncios])] -> banco, 1 por dia."""
    with conn:
        conn.executemany("INSERT OR IGNORE INTO nomes (nome) VALUES (?)",
                         [(n,) for n, _p in pontos])
        ids = dict(conn.execute("SELECT nome, id FROM nomes"))
        conn.executemany(
            "INSERT OR REPLACE INTO pontos (item, dia, ts, preco, encomenda, anuncios)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [(ids[n], _dia(p[0]), int(p[0]), p[1], p[2], p[3]) for n, p in pontos])


def _migrar_gz(conn: sqlite3.Connection) -> None:
    """O primeiro dia (30/11) foi gravado em JSON compactado: importa uma
    vez e renomeia o arquivo (fica como cópia, `.importado`)."""
    gz = _arq_historico_gz()
    if not gz.exists():
        return
    hist = _ler_gz(gz)
    if isinstance(hist, dict):
        _gravar_pontos(conn, [(nome, p) for nome, serie in hist.items()
                              for p in serie or []
                              if isinstance(p, list) and len(p) >= 4])
    os.replace(gz, gz.with_name(gz.name + ".importado"))


def atualizar_historico(itens: "dict[str, dict]", cambio: float,
                        ts: float) -> int:
    """Um ponto por item por dia (UTC): ts, reais, encomenda em reais (sem
    o fator de correção) e anúncios. Um segundo download no mesmo dia
    substitui o ponto do dia. Guarda `_HIST_DIAS` dias."""
    pontos = []
    for nome, it in itens.items():
        t = it.get("atualizado") or ts
        pontos.append((nome, [round(t), round(it["usd"] * cambio, 2),
                              (round(it["encomenda_usd"] * cambio, 2)
                               if it.get("encomenda_usd") else None),
                              it.get("anuncios")]))
    conn = _conectar_historico()
    try:
        _gravar_pontos(conn, pontos)
        with conn:
            conn.execute("DELETE FROM pontos WHERE dia < ?",
                         (_dia(ts) - _HIST_DIAS,))
    finally:
        conn.close()
    return len(pontos)


def serie(nome: str) -> "list[list]":
    """[[ts, reais, encomenda, anuncios], ...] do item, do mais antigo."""
    if not _arq_historico().exists() and not _arq_historico_gz().exists():
        return []
    conn = _conectar_historico()
    try:
        return [list(r) for r in conn.execute(
            "SELECT p.ts, p.preco, p.encomenda, p.anuncios FROM pontos p"
            " JOIN nomes n ON n.id = p.item WHERE n.nome = ? ORDER BY p.dia",
            (nome,))]
    finally:
        conn.close()


def dias_por_item(minimo: int = 1) -> "dict[str, int]":
    """{nome: dias com ponto} dos itens com pelo menos `minimo` dias."""
    if not _arq_historico().exists():
        return {}
    conn = _conectar_historico()
    try:
        return dict(conn.execute(
            "SELECT n.nome, COUNT(*) FROM pontos p JOIN nomes n ON n.id = p.item"
            " GROUP BY p.item HAVING COUNT(*) >= ?", (minimo,)))
    finally:
        conn.close()


# ── Catálogo e itens novos com nota ──────────────────────────────────

# Item sem histórico da Steam guardado: só ganha nota com isto de dias
# daqui. Antes disso a nota seria quase só "Fácil de comprar e vender"
# (tendência pede 5 dias; média de 15 dias e maior preço, 10; topo
# recente, 30).
_DIAS_PARA_NOTA = 30
_NOVOS_PADRAO = 200
_NOVOS_MAX = 600


def atualizar_catalogo(itens: "dict[str, dict]", ts: float) -> int:
    """Preço (em dólar, como o catálogo guarda) e anúncios do dia nos itens
    que o catálogo já tem, com a hora em que a fonte pegou cada preço na
    Steam. Feito 1x por download (`estado["catalogo_feito"]`)."""
    estado = _ler_estado()
    # `catalogo_feito` (não mais `catalogo_ts`): a 1ª versão (30/11) gravou
    # a hora do download em todos; a chave nova refaz uma vez com a hora de
    # cada item.
    if estado.get("catalogo_feito") == ts:
        return 0
    from lodout.public_site import catalogo
    precos = {nome: (it["usd"], it.get("anuncios"), it.get("atualizado"))
              for nome, it in itens.items()}
    n = catalogo.atualizar_precos(precos, agora=ts)
    # Com a varredura da Steam parada, é por aqui que item NOVO entra no
    # catálogo (01/12: cápsulas Singapore 2026), sem consulta à Steam.
    # Desde 27/12 a ficha (aba, raridade, imagem) vem dos arquivos do jogo.
    from lodout import fichas_itens
    fichas = (fichas_itens.buscar(catalogo.nomes_sem_ficha(precos))
              if fichas_itens.ligado() else {})
    novos = catalogo.inserir_novos(precos, agora=ts, fichas=fichas)
    novos["imagens"] = catalogo.completar_imagens(fichas)
    estado["catalogo_feito"] = ts
    estado["catalogo_itens"] = n
    estado["catalogo_novos"] = novos
    _gravar_estado(estado)
    _logger.info("Skinstrack: %d preços do catálogo atualizados; novos: %s",
                 n, novos)
    return n


def quantidade_novos() -> int:
    try:
        n = int(ambiente("SKINSTRACK_NOVOS", str(_NOVOS_PADRAO)))
    except (TypeError, ValueError):
        n = _NOVOS_PADRAO
    return max(0, min(_NOVOS_MAX, n))


def alvos_com_historico(ja: "set[str]") -> "dict[str, list[str]]":
    """{categoria: [nomes]} dos itens que já juntaram `_DIAS_PARA_NOTA`
    dias aqui e não estão na coleta: os mais anunciados do catálogo, nas
    categorias com nota, a partir de R$ 1."""
    n = quantidade_novos()
    if n <= 0:
        return {}
    prontos = dias_por_item(_DIAS_PARA_NOTA)
    if not prontos:
        return {}
    from lodout.public_site import itens_extras
    out: "dict[str, list[str]]" = {}
    total = 0
    for nome, cat in itens_extras._candidatos(ja, len(prontos) + n):
        if nome in prontos:
            out.setdefault(cat, []).append(nome)
            total += 1
            if total >= n:
                break
    return out


# ── Preparar o ciclo ─────────────────────────────────────────────────

def preparar(agora: "float | None" = None, baixar_se_preciso: bool = True) -> "dict | None":
    """Deixa o contexto do ciclo pronto: baixa se o último download tiver
    mais de `LODOUT_SKINSTRACK_RENOVA_H` horas (padrão 20), calibra a
    cotação na primeira vez e grava o ponto do dia. None se não há dado
    recente o bastante para uma coleta."""
    agora = time.time() if agora is None else agora
    try:
        renova_h = float(ambiente("SKINSTRACK_RENOVA_H", _RENOVA_H_PADRAO))
    except (TypeError, ValueError):
        renova_h = _RENOVA_H_PADRAO
    ultimo = carregar_ultimo()
    novo = False
    if baixar_se_preciso and (not ultimo or agora - float(ultimo["ts"]) >= renova_h * 3600):
        r = baixar(agora)
        if r.get("ok"):
            ultimo, novo = carregar_ultimo(), True
        else:
            _logger.warning("Skinstrack: download falhou (%s)", r.get("erro"))
    if not ultimo or agora - float(ultimo["ts"]) > _VALIDADE_H * 3600:
        _CONTEXTO.clear()
        return None
    itens = ultimo["itens"]
    estado = _ler_estado()
    if not isinstance(estado.get("cambio_base"), (int, float)):
        from lodout import scan_store
        cal = calibrar(itens, scan_store.load_last_scan())
        if "cambio" not in cal:
            _logger.warning("Skinstrack: sem cotação calibrada (%d pares)", cal["pares"])
            _CONTEXTO.clear()
            return None
        estado.update(cambio_base=cal["cambio"], calibrado_ts=agora,
                      calibrado_pares=cal["pares"], ajustes=cal["ajustes"],
                      ptax_base=cotacao_ptax(agora))
    if "fator_encomenda" not in estado:
        from lodout import scan_store
        enc = calibrar_encomenda(itens, scan_store.load_last_scan(),
                                 float(estado["cambio_base"]))
        estado["fator_encomenda"] = enc["fator"] or 1.0
        estado["fator_encomenda_pares"] = enc["pares"]
    ptax = cotacao_ptax(agora) if novo or "cambio_ultimo" not in estado else None
    cambio = cambio_do_dia(estado, ptax)
    if not cambio:
        _CONTEXTO.clear()
        return None
    if ptax:
        estado["ptax_ultimo"] = ptax
    estado["cambio_ultimo"] = cambio
    _gravar_estado(estado)
    if estado.get("historico_ts") != ultimo["ts"]:
        atualizar_historico(itens, cambio, float(ultimo["ts"]))
        estado["historico_ts"] = ultimo["ts"]
        _gravar_estado(estado)
    _CONTEXTO.clear()
    _CONTEXTO.update(ts=float(ultimo["ts"]), novo=novo, cambio=cambio,
                     itens=itens, ajustes=estado.get("ajustes") or {},
                     fator_encomenda=float(estado.get("fator_encomenda") or 1.0))
    return dict(_CONTEXTO)


def complementar_com_precos(
    precos_usd: "dict[str, float]",
    alvos: "list[str] | set[str]",
    agora: "float | None" = None,
) -> int:
    """Complementa o contexto de reserva com preços em dólar (CSGOTrader)
    APENAS para itens em `alvos` que o Skinstrack não trouxe (ex.: cápsulas).
    Nunca sobrescreve um item já presente no Skinstrack e nunca inventa fila
    ou volume (anuncios=None, encomenda_usd=None)."""
    if not precos_usd or not _CONTEXTO.get("cambio"):
        return 0
    itens = _CONTEXTO.get("itens")
    if not isinstance(itens, dict):
        return 0
    agora = time.time() if agora is None else agora
    adicionados: dict[str, dict] = {}
    for nome in alvos:
        if nome in itens:
            continue
        usd = precos_usd.get(nome)
        if isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd > 0:
            adicionados[nome] = {
                "usd": float(usd),
                "anuncios": None,
                "encomenda_usd": None,
                "origem": "csgotrader",
            }
    if not adicionados:
        return 0
    itens.update(adicionados)
    try:
        atualizar_historico(adicionados, float(_CONTEXTO["cambio"]), agora)
    except Exception:
        _logger.warning("Skinstrack+CSGOTrader: falha ao gravar histórico complementar", exc_info=True)
    return len(adicionados)


def preparar_so_csgotrader(
    precos_usd: "dict[str, float]",
    alvos: "list[str] | set[str]",
    agora: "float | None" = None,
) -> "dict | None":
    """Reserva de segundo nível (custo zero) quando tanto CSMarketAPI quanto
    Skinstrack falham: monta contexto mínimo só com CSGOTrader e o último
    câmbio conhecido, sem inventar livro de ofertas."""
    if not precos_usd:
        return None
    agora = time.time() if agora is None else agora
    estado = _ler_estado()
    ptax = cotacao_ptax(agora)
    cambio = cambio_do_dia(estado, ptax)
    if not cambio:
        try:
            from lodout.public_site import catalogo
            cambio = catalogo.cambio()
        except Exception:
            cambio = None
    if not cambio or cambio <= 0:
        return None
    itens: dict[str, dict] = {}
    for nome in alvos:
        usd = precos_usd.get(nome)
        if isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd > 0:
            itens[nome] = {
                "usd": float(usd),
                "anuncios": None,
                "encomenda_usd": None,
                "origem": "csgotrader",
            }
    if not itens:
        return None
    try:
        atualizar_historico(itens, float(cambio), agora)
    except Exception:
        _logger.warning("CSGOTrader (reserva): falha ao gravar histórico", exc_info=True)
    _CONTEXTO.clear()
    _CONTEXTO.update(
        ts=float(agora),
        novo=True,
        cambio=float(cambio),
        itens=itens,
        ajustes=estado.get("ajustes") or {},
        fator_encomenda=float(estado.get("fator_encomenda") or 1.0),
    )
    return dict(_CONTEXTO)


# ── Dados de um item no formato da listing page ──────────────────────

def pagina_e_overview(name: str) -> "tuple[dict | None, dict | None]":
    """(page, overview) como `steam_api` devolveria, montados com o dado do
    ciclo (`preparar`). (None, None) se o item não veio."""
    ctx = _CONTEXTO
    it = (ctx.get("itens") or {}).get(name)
    cambio = ctx.get("cambio")
    if not it or not cambio:
        return None, None
    menor = round(it["usd"] * cambio, 2)
    encomenda = (round(it["encomenda_usd"] * cambio
                       * float(ctx.get("fator_encomenda") or 1.0), 2)
                 if it.get("encomenda_usd") else None)

    from lodout import scan_engine  # import tardio: scan_engine importa este
    guardada = scan_engine._ler_pagina_guardada(name)
    pagina_steam = guardada[1] if guardada else {}
    hist_steam = [p for p in pagina_steam.get("price_history") or []
                  if isinstance(p, dict) and isinstance(p.get("time"), (int, float))]
    fim_steam = max((p["time"] for p in hist_steam), default=0)
    ajuste = float((ctx.get("ajustes") or {}).get(name) or 1.0)
    novos = [{"time": float(p[0]), "price_median": round(p[1] * ajuste, 4),
              "purchases": None}
             for p in serie(name)
             if p[0] > fim_steam and isinstance(p[1], (int, float))]
    livro = {"best_ask": menor, "sell_count": it.get("anuncios"),
             "buy_count": None}
    if encomenda:
        livro["best_bid"] = encomenda
        livro["spread"] = round(menor - encomenda, 2)
    meta = dict(pagina_steam.get("meta") or {})
    page = {"price_history": hist_steam + novos, "order_book": livro,
            "order_book_approx": False, "meta": meta,
            "coletado_em": it.get("atualizado") or ctx.get("ts")}
    overview = {"lowest": menor, "median": None, "volume": None}
    return page, overview


# ── Comparação antes de ligar ────────────────────────────────────────

def comparar(saida=sys.stdout) -> dict:
    """Notas com o Skinstrack ao lado das últimas notas da Steam, para o
    usuário ver antes de ligar. Não grava scan nem ranking; o único efeito
    é o download do dia (se preciso) e o histórico do Skinstrack."""
    from lodout import scan_engine, scan_store, signals

    ctx = preparar()
    if not ctx:
        print("Sem dado do Skinstrack (veja a chave e a cota).", file=saida)
        return {}
    scan = scan_store.load_last_scan() or {}
    antigos = {r["name"]: r for r in scan.get("results") or [] if r.get("name")}
    gravadores = ("record_item_price", "record_item_volume", "record_item_supply")
    originais = {g: getattr(signals, g) for g in gravadores}
    for g in gravadores:
        setattr(signals, g, lambda *a, **k: None)
    novos = {}
    try:
        for nome, r in antigos.items():
            try:
                novo = scan_engine.scan_item(nome, category=r.get("category"),
                                             fonte="skinstrack")
            except Exception as e:  # um item ruim não derruba a comparação
                print(f"erro em {nome}: {type(e).__name__}", file=saida)
                novo = None
            if novo:
                novos[nome] = novo
    finally:
        for g, f in originais.items():
            setattr(signals, g, f)

    pares = [(antigos[n], novos[n]) for n in novos]
    difs = [nv["score"] - av.get("score", 0) for av, nv in pares
            if isinstance(av.get("score"), (int, float))]
    razao_preco = [nv["price"] / av["price"] for av, nv in pares
                   if isinstance(av.get("price"), (int, float)) and av["price"] > 0]
    razao_enc = [nv["encomenda"]["maior"] / av["encomenda"]["maior"]
                 for av, nv in pares
                 if (av.get("encomenda") or {}).get("maior")
                 and (nv.get("encomenda") or {}).get("maior")]

    def _fatores(rs):
        c: dict = {}
        for r in rs:
            for b in r.get("breakdown") or []:
                c[b["factor"]] = c.get(b["factor"], 0) + 1
        return c

    def _pares_fator(prs, fator):
        """Quantos itens tinham cada ponto do fator antes x agora."""
        c: dict = {}
        for a, n in prs:
            da = next((b["delta"] for b in a.get("breakdown") or []
                       if b.get("factor") == fator), 0)
            dn = next((b["delta"] for b in n.get("breakdown") or []
                       if b.get("factor") == fator), 0)
            chave = f"{da:+g} -> {dn:+g}"
            c[chave] = c.get(chave, 0) + 1
        return dict(sorted(c.items(), key=lambda kv: -kv[1]))

    def _q(vals, q):
        if not vals:
            return None
        s = sorted(vals)
        return round(s[min(len(s) - 1, int(q * len(s)))], 3)

    def _top(rs):
        return [r["name"] for r in sorted(rs, key=lambda r: -(r.get("score") or 0))[:20]]

    top_antigo = _top([a for a, _n in pares])
    top_novo = _top([n for _a, n in pares])
    resumo = {
        "cambio": ctx["cambio"],
        "itens_antes": len(antigos),
        "itens_com_dado": len(novos),
        "sem_dado": sorted(set(antigos) - set(novos)),
        "fora_do_skinstrack": sorted(n for n in set(antigos) - set(novos)
                                     if n not in ctx["itens"]),
        "spread_antes_agora": _pares_fator(pares, "spread"),
        "book_antes": _pares_fator(pares, "book"),
        "dif_nota": {"media": round(statistics.mean(difs), 1) if difs else None,
                     "mediana": _q(difs, 0.5),
                     "p10": _q(difs, 0.1), "p90": _q(difs, 0.9),
                     "iguais": sum(1 for d in difs if d == 0),
                     "ate_5": sum(1 for d in difs if abs(d) <= 5),
                     "mais_de_15": sum(1 for d in difs if abs(d) > 15)},
        "nota_media": {"antes": round(statistics.mean(a.get("score") or 0 for a, _ in pares), 1) if pares else None,
                       "agora": round(statistics.mean(n["score"] for _, n in pares), 1) if pares else None},
        "preco_novo_sobre_antigo": {"p10": _q(razao_preco, 0.1), "mediana": _q(razao_preco, 0.5),
                                    "p90": _q(razao_preco, 0.9)},
        "encomenda_nova_sobre_antiga": {"itens": len(razao_enc), "p10": _q(razao_enc, 0.1),
                                        "mediana": _q(razao_enc, 0.5), "p90": _q(razao_enc, 0.9)},
        "fatores_antes": _fatores([a for a, _ in pares]),
        "fatores_agora": _fatores([n for _, n in pares]),
        "top20_antes": top_antigo,
        "top20_agora": top_novo,
        "top20_em_comum": len(set(top_antigo) & set(top_novo)),
        "exemplos": [{"item": a["name"], "antes": a.get("score"), "agora": n["score"],
                      "preco_antes": a.get("price"), "preco_agora": n["price"],
                      "fatores_agora": [b["label"] for b in n.get("breakdown") or []]}
                     for a, n in sorted(pares, key=lambda p: -(p[1]["score"]))[:10]],
    }
    _paths.atomic_write_text(_pasta() / "comparacao.json",
                             json.dumps(resumo, ensure_ascii=False, indent=1))
    print(json.dumps(resumo, ensure_ascii=False, indent=1), file=saida)
    return resumo


def _principal(args: "list[str]") -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args == ["comparar"]:
        comparar()
    elif args == ["estado"]:
        e = _ler_estado()
        print(json.dumps({k: v for k, v in e.items() if k != "ajustes"},
                         ensure_ascii=False, indent=1))
    else:
        print("uso: python -m lodout.fonte_skinstrack comparar|estado")


if __name__ == "__main__":  # pragma: no cover - uso pela manutenção da VM
    # Com `python -m`, este arquivo roda como `__main__` e o scan_engine
    # importa OUTRA cópia (`lodout.fonte_skinstrack`): o contexto preparado
    # aqui ficaria invisível para a nota (30/11, comparação com 0 itens).
    # Chama a cópia que o scan_engine enxerga.
    from lodout import fonte_skinstrack as _modulo
    _modulo._principal(sys.argv[1:])
