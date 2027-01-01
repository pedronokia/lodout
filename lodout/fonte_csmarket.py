"""Preços do Mercado da Steam pelo CSMarketAPI (desde 01/12/2026).

Por quê: a Steam barra o Mercado para a VM desde 28/11, e o Skinstrack
(`fonte_skinstrack`, 30/11) não traz o NÚMERO de encomendas nem as vendas de
24 h, nem as cápsulas de adesivo; três fatores tinham saído da nota. O
CSMarketAPI (plano grátis: 20 mil créditos por mês, 10 consultas por
segundo) traz, por item e no Mercado da Steam (`STEAMCOMMUNITY`):
  - `/v2/listings/latest/aggregate` (1 crédito): menor anúncio (`ask_price`),
    maior encomenda (`bid_price`), anúncios (`listings`), NÚMERO de
    encomendas (`bid_volume`, o mesmo `cBuyOrders` que a Steam dava) e vendas
    de 24 h (`volume_24h`), com dado de hora em hora;
  - `/v2/sales/history/aggregate` (1 crédito): mediana e volume de vendas
    por dia, desde 2013 -- o histórico de preço que a listing page dava.
Testado em 30/11 (workflow `teste-csmarketapi`).

Gasto: 1 crédito por item por dia (listagem) + o histórico de cada item
uma vez e depois 1x por semana. ~300 itens: ~10.500 créditos por mês. Antes
de gastar, `/v2/account` (grátis) diz quanto resta; o ciclo para
`_RESERVA` créditos antes do fim.

Preços em dólar (a API não tem real), convertidos pela cotação da Steam:
medida uma vez comparando a mediana diária em reais da cópia guardada da
Steam com a mediana diária em dólar daqui, nos mesmos dias, e depois
acompanhada pela PTAX (como no Skinstrack). O histórico inteiro usa a
cotação do dia: muda a escala, não a forma da série.

A chave fica no segredo CSMARKETAPI_KEY do GitHub e chega ao worker como
`LODOUT_CSMARKET_KEY`; vai na URL (`key=`, como a API pede), então nenhuma
URL desta API vai para log.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from lodout import _paths, tentativas
from lodout._ambiente import ambiente

_logger = logging.getLogger(__name__)
# httpx loga a URL de cada pedido em INFO, e a URL desta API leva a chave
# (`key=`): sem isto ela iria para o log do worker (docker logs).
logging.getLogger("httpx").setLevel(logging.WARNING)

URL_API = "https://api.csmarketapi.com"
MERCADO = "STEAMCOMMUNITY"
_RENOVA_H = 20.0
_HIST_RENOVA_DIAS = 7.0
_HIST_INICIO = "2013-01-01"
_PAUSA_S = 0.15          # 10 consultas/s no plano grátis
_RESERVA = 1000          # créditos que o ciclo não gasta
_CALIBRA_MIN = 30
_CALIBRA_DIAS = 10
_CAMBIO_FAIXA = (3.0, 9.0)
_TIMEOUT_S = 60.0
# Sondagem (08/12): em 07/12 a fonte congelou e o ciclo pagou ~280
# listagens antes de cair para a reserva. Agora as `_SONDA_N` primeiras
# listagens pagas do ciclo servem de teste: se nenhuma vier com preço e
# dado da fonte com menos de `_UTIL_H`, o resto não é consultado.
_SONDA_N = 5
_SONDA_FRESCO_H = 12.0
# Hora do dado, na FONTE, até a qual a listagem ainda serve ao ciclo de 24 h
# (24/12, ok do usuário). É a mesma régua dos dois freios e da reserva; a
# volta antecipada (`sondar_volta`) segue pedindo dado de `_SONDA_FRESCO_H`.
_UTIL_H = 24.0
# Dado parado consultado há menos que isto não é pago de novo (a coleta que
# recomeça depois de um restart, por exemplo).
_REBUSCA_MIN_H = 3.0
# 2º freio (22/12): a fonte pode parar só em parte. Em 22/12, das 287
# listagens guardadas, 35 tinham preço e 252 vinham `available: false`
# (dado de 1 a 3 dias atrás); como 1 das 5 sondas veio fresca, o ciclo pagou
# 518 créditos e caiu na reserva do mesmo jeito (17-20/12 e 22/12). Depois
# das `_CORTE_N` primeiras listagens pagas, se menos de `RESERVA_FRACAO_MIN`
# vier fresca, o resto não é consultado: o ciclo vai para a reserva como já
# ia, mas gasta ~30 créditos em vez de ~500.
_CORTE_N = 30

_CONTEXTO: dict = {}


def ligado() -> bool:
    return str(ambiente("FONTE_PRECOS", "steam")).strip().lower() == "csmarket"


def _chave() -> str:
    return str(ambiente("CSMARKET_KEY", "") or "").strip()


def _pasta() -> Path:
    return _paths.DATA_DIR / "csmarket"


def _arq_estado() -> Path:
    return _pasta() / "estado.json"


def _arq_listagens() -> Path:
    return _pasta() / "listagens.json"


def _arq_historico() -> Path:
    return _pasta() / "historico.sqlite3"


def _arq_livro_diario() -> Path:
    return _pasta() / "livro_diario.sqlite3"


def _conectar_livro() -> sqlite3.Connection:
    """Banco do livro de ofertas por dia (para o replay do experimento de
    liquidez, plans/experimento-liquidez-fila.md). WAL: o worker grava e o
    replay lê, sem se bloquear."""
    arq = _arq_livro_diario()
    arq.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(arq), timeout=10)
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS livro (
        dia TEXT NOT NULL,
        nome TEXT NOT NULL,
        dados TEXT NOT NULL,
        ts REAL,
        PRIMARY KEY (dia, nome)
    )""")
    return conn


def gravar_livro_do_dia(listagens: dict, agora: "float | None" = None) -> int:
    """Grava o livro de ofertas do dia por item (ask, bid, encomendas,
    anúncios, vendas 24 h), para o replay.

    Sem isto só existia a listagem MAIS RECENTE de cada item: não havia como
    recalcular a nota de um dia passado com outra regra de liquidez. O dia é
    o de `agora` em UTC e a escrita é idempotente -- a última listagem do dia
    fica, então a rodada rápida só enriquece o dado."""
    if not listagens:
        return 0
    agora = time.time() if agora is None else agora
    dia = time.strftime("%Y-%m-%d", time.gmtime(agora))
    conn = _conectar_livro()
    try:
        with conn:
            conn.executemany(
                "INSERT INTO livro (dia, nome, dados, ts) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(dia, nome) DO UPDATE SET dados=excluded.dados, "
                "ts=excluded.ts",
                [(dia, nome, json.dumps(lst, ensure_ascii=False),
                  float((lst or {}).get("busca_ts") or agora))
                 for nome, lst in listagens.items()])
        return len(listagens)
    finally:
        conn.close()


def historico_dias() -> float:
    """De quantos em quantos dias o histórico de vendas renova. Padrão 7;
    `LODOUT_CSMARKET_HIST_DIAS=2` (24/12, DESLIGADO) renova mais cedo, só com a
    sobra do mês. Muda a nota: só liga com o ok do usuário."""
    try:
        dias = float(ambiente("CSMARKET_HIST_DIAS", "") or _HIST_RENOVA_DIAS)
    except ValueError:
        return _HIST_RENOVA_DIAS
    return min(_HIST_RENOVA_DIAS, max(1.0, dias)) if dias == dias else _HIST_RENOVA_DIAS


def historico_frequente() -> bool:
    return historico_dias() < _HIST_RENOVA_DIAS


def contexto_do_dia(dia: str) -> "dict | None":
    """Contexto no formato de `preparar`, mas de um dia passado, para o
    replay: {ts, cambio, listagens} com a listagem mais recente daquele dia.

    O câmbio é o atual (PTAX): muda a escala da nota, não a forma -- e deixa
    a comparação entre variantes livre de confundimento cambial."""
    conn = _conectar_livro()
    try:
        linhas = conn.execute(
            "SELECT nome, dados, ts FROM livro WHERE dia = ?", (dia,)).fetchall()
    finally:
        conn.close()
    if not linhas:
        return None
    listagens = {}
    ts = 0.0
    for nome, dados, ts_item in linhas:
        lst = json.loads(dados)
        lst["busca_ts"] = ts_item
        listagens[nome] = lst
        ts = max(ts, float(ts_item or 0))
    estado = _ler_estado()
    cambio = estado.get("cambio_ultimo")
    if not isinstance(cambio, (int, float)) or cambio <= 0:
        return None
    # `replay_dia`: `pagina_e_overview` só usa vendas de antes deste dia (24/12:
    # o replay lia também as vendas de depois da nota).
    return {"ts": ts, "cambio": cambio, "listagens": listagens, "replay_dia": dia}


def _ler_estado() -> dict:
    dados = _paths.load_json_record(_arq_estado(), {})
    return dados if isinstance(dados, dict) else {}


def _gravar_json(arq: Path, dados) -> None:
    arq.parent.mkdir(parents=True, exist_ok=True)
    _paths.atomic_write_text(arq, json.dumps(dados, ensure_ascii=False))


def _ts_iso(texto) -> "float | None":
    if not isinstance(texto, str) or not texto:
        return None
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _num(v) -> "float | None":
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


# ── Rede ─────────────────────────────────────────────────────────────

def _http_get(url: str, **kw) -> httpx.Response:
    """Ponto único de rede (os testes trocam por um falso)."""
    return httpx.get(url, **kw)


def _get(caminho: str, params: dict) -> "tuple[int, object]":
    """(status, json ou None). 0 = erro de rede. Nunca loga a URL (tem a chave)."""
    try:
        resp = _http_get(URL_API + caminho, params={**params, "key": _chave()},
                         timeout=_TIMEOUT_S)
    except httpx.HTTPError as e:
        _logger.warning("CSMarketAPI %s: rede (%s)", caminho, type(e).__name__)
        return 0, None
    try:
        dados = resp.json()
    except ValueError:
        dados = None
    return resp.status_code, dados


def creditos_restantes() -> "int | None":
    """Quanto resta no mês (`/v2/account`, não gasta crédito)."""
    status, dados = _get("/v2/account", {})
    if status != 200 or not isinstance(dados, dict):
        return None
    resta = (dados.get("usage") or {}).get("remaining")
    return int(resta) if isinstance(resta, (int, float)) else None


def buscar_listagem(nome: str) -> "tuple[int, dict | None]":
    status, dados = _get("/v2/listings/latest/aggregate", {
        "market_hash_name": nome, "markets": MERCADO, "currency": "USD"})
    if status != 200 or not isinstance(dados, dict):
        return status, None
    steam = next((l for l in dados.get("listings") or []
                  if isinstance(l, dict) and l.get("market") == MERCADO), None)
    if not steam:
        return status, {}
    return status, {
        "ask": _num(steam.get("ask_price")),
        "bid": _num(steam.get("bid_price")),
        "anuncios": steam.get("listings"),
        "encomendas": steam.get("bid_volume"),
        "vendas_24h": steam.get("volume_24h"),
        "mediana": _num(steam.get("median_price")),
        "disponivel": bool(steam.get("available")),
        "ts": _ts_iso(steam.get("timestamp")),
    }


def buscar_vendas(nome: str, inicio: str) -> "tuple[int, list | None]":
    """[(dia 'AAAA-MM-DD', mediana em dólar, volume)] do Mercado da Steam."""
    status, dados = _get("/v2/sales/history/aggregate", {
        "market_hash_name": nome, "markets": MERCADO, "start": inicio,
        "currency": "USD"})
    if status != 200 or not isinstance(dados, list):
        return status, None
    out = []
    for d in dados:
        if not isinstance(d, dict) or not isinstance(d.get("day"), str):
            continue
        venda = next((v for v in d.get("sales") or []
                      if isinstance(v, dict) and v.get("market") == MERCADO), None)
        if not venda:
            continue
        mediana = _num(venda.get("median_price"))
        if mediana and mediana > 0:
            vol = venda.get("volume")
            out.append((d["day"], mediana, int(vol) if isinstance(vol, (int, float)) else 0))
    return status, out


# ── Histórico de vendas (SQLite) ─────────────────────────────────────

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS vendas (
    nome TEXT NOT NULL, dia TEXT NOT NULL, mediana REAL NOT NULL,
    volume INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (nome, dia)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS buscas (nome TEXT PRIMARY KEY, ts REAL NOT NULL);
"""


def _conectar() -> sqlite3.Connection:
    arq = _arq_historico()
    arq.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(arq), timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_ESQUEMA)
    return conn


def gravar_vendas(nome: str, dias: list, ts: float) -> None:
    # Dias em quarentena (ponto de centavos num item de milhares, 12/12,
    # lodout/quarentena_precos.py) não voltam com a renovação semanal.
    from lodout import quarentena_precos
    pular = quarentena_precos.dias_vendas().get(nome) or ()
    conn = _conectar()
    try:
        with conn:
            conn.executemany(
                "INSERT OR REPLACE INTO vendas (nome, dia, mediana, volume) VALUES (?, ?, ?, ?)",
                [(nome, d, m, v) for d, m, v in dias if d not in pular])
            conn.execute("INSERT OR REPLACE INTO buscas (nome, ts) VALUES (?, ?)", (nome, ts))
    finally:
        conn.close()


def vendas(nome: str) -> "list[tuple[str, float, int]]":
    if not _arq_historico().exists():
        return []
    conn = _conectar()
    try:
        return [tuple(r) for r in conn.execute(
            "SELECT dia, mediana, volume FROM vendas WHERE nome = ? ORDER BY dia", (nome,))]
    finally:
        conn.close()


def series_diarias(desde: str) -> "dict[str, list[dict]]":
    """{nome: [{"time", "price_median"}]} em dólar, um ponto por dia desde
    `desde` ('AAAA-MM-DD'), no formato de `price_history`, para o teste
    "para a frente" (backtest_diario.teste_para_frente).

    Fonte: a mediana diária de vendas (`vendas`, renovada 1x/semana); os
    dias que ela ainda não tem saem da mediana da listagem guardada no
    livro do dia (`livro`, desde 01/12). Cada ponto leva a hora do FIM do
    dia (UTC): a mediana só existe depois de o dia acabar, então uma nota
    dada no meio do dia nunca usa o preço daquele mesmo dia como base."""
    pontos: "dict[str, dict[str, float]]" = {}
    if _arq_historico().exists():
        conn = _conectar()
        try:
            for nome, dia, mediana in conn.execute(
                    "SELECT nome, dia, mediana FROM vendas WHERE dia >= ?", (desde,)):
                if mediana and mediana > 0:
                    pontos.setdefault(nome, {})[dia] = float(mediana)
        finally:
            conn.close()
    if _arq_livro_diario().exists():
        conn = _conectar_livro()
        try:
            linhas = conn.execute(
                "SELECT nome, dia, dados FROM livro WHERE dia >= ?", (desde,)).fetchall()
        finally:
            conn.close()
        for nome, dia, dados in linhas:
            try:
                mediana = _num((json.loads(dados) or {}).get("mediana"))
            except (ValueError, TypeError, AttributeError):
                continue
            if mediana and mediana > 0:
                pontos.setdefault(nome, {}).setdefault(dia, mediana)
    return {nome: [{"time": _dia_ts(d) + 86399, "price_median": m}
                   for d, m in sorted(dias.items())]
            for nome, dias in pontos.items()}


def _buscas() -> "dict[str, float]":
    if not _arq_historico().exists():
        return {}
    conn = _conectar()
    try:
        return dict(conn.execute("SELECT nome, ts FROM buscas"))
    finally:
        conn.close()


def _ultimo_dia(nome: str) -> "str | None":
    conn = _conectar()
    try:
        r = conn.execute("SELECT MAX(dia) FROM vendas WHERE nome = ?", (nome,)).fetchone()
        return r[0] if r else None
    finally:
        conn.close()


def _dia_ts(dia: str) -> float:
    return datetime.strptime(dia, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


# ── Cotação ──────────────────────────────────────────────────────────

def calibrar(nomes: "list[str]") -> dict:
    """Reais por dólar da Steam: para cada item com cópia guardada da Steam
    e histórico daqui, a mediana das razões (mediana diária em reais da
    Steam ÷ mediana diária em dólar daqui) nos últimos `_CALIBRA_DIAS` dias
    que os dois têm; depois a mediana entre itens."""
    from lodout import scan_engine, signals
    por_item, ultimo_ts = [], 0.0
    for nome in nomes:
        copia = scan_engine._ler_pagina_guardada(nome)
        if not copia:
            continue
        brl = {time.strftime("%Y-%m-%d", time.gmtime(p["time"])): p["price_median"]
               for p in signals.daily_series(copia[1].get("price_history") or [])}
        usd = {d: m for d, m, _v in vendas(nome)}
        comuns = sorted(set(brl) & set(usd))[-_CALIBRA_DIAS:]
        razoes = [brl[d] / usd[d] for d in comuns if usd[d] > 0 and brl[d] > 0]
        if len(razoes) >= 3:
            por_item.append(statistics.median(razoes))
            ultimo_ts = max(ultimo_ts, _dia_ts(comuns[-1]))
    out: dict = {"itens": len(por_item), "dia_ts": ultimo_ts or None}
    if len(por_item) >= _CALIBRA_MIN:
        c = statistics.median(por_item)
        if _CAMBIO_FAIXA[0] <= c <= _CAMBIO_FAIXA[1]:
            out["cambio"] = round(c, 4)
    return out


# ── Preparar o ciclo ─────────────────────────────────────────────────

# `available: false` não é "sem anúncio": a API marca assim todo item que o
# mercado não atualiza há 6 horas, e manda o corpo completo (preço,
# encomendas e vendas do dia). Até 24/12 isso era jogado fora: em 07, 22 e
# 24/12 a coleta perdeu a fila com o dado da fonte ali, de 7 a 24 h. Agora
# vale a hora do dado. Marcado com dado de MENOS de 6 h é outra coisa: o
# item está sem anúncio de verdade. (0,25 h de folga: a hora da fonte anda de
# 15 em 15 min.)
_MARCA_ATRASO_H = 5.75


def tem_preco(lst: "dict | None", agora: "float | None" = None) -> bool:
    """A listagem traz preço de verdade, mesmo que a fonte a marque como
    atrasada? Não diz se o dado é novo: para isso, `listagem_fresca`.
    `agora` só vale para a listagem que ainda não tem `busca_ts`."""
    if not lst or not lst.get("ask"):
        return False
    if lst.get("disponivel"):
        return True
    ts, busca = lst.get("ts"), lst.get("busca_ts") or agora
    return (isinstance(ts, (int, float)) and isinstance(busca, (int, float))
            and lst.get("anuncios") != 0
            and float(busca) - float(ts) >= _MARCA_ATRASO_H * 3600)


def listagem_fresca(lst: "dict | None", agora: float,
                    horas: float = _SONDA_FRESCO_H) -> bool:
    """Listagem com preço e com dado da fonte de menos de `horas`. Sem a
    hora da fonte, vale o `disponivel` (a API sempre a mandou até aqui)."""
    if not tem_preco(lst, agora):
        return False
    ts = lst.get("ts")
    return not isinstance(ts, (int, float)) or agora - float(ts) < horas * 3600


# Dado da fonte de até tantos dias = ela costuma trazer o item; a falta de
# hoje é atraso. Faca rara e item fora da base dela passam disso.
_COBRE_DIAS = 7.0


def itens_cobertos(agora: "float | None" = None) -> "set[str]":
    """Itens que a fonte trouxe com preço há até `_COBRE_DIAS` dias, pelas
    listagens guardadas (sem rede)."""
    agora = time.time() if agora is None else agora
    return {n for n, l in _carregar_listagens().items()
            if isinstance(l, dict) and isinstance(l.get("ts"), (int, float))
            and listagem_fresca(l, agora, _COBRE_DIAS * 24)}


def fonte_parada() -> "dict | None":
    """{desde, detectado_em, sondas} se a última sondagem achou a fonte
    parada; None se ela respondeu com dado fresco."""
    dados = _ler_estado().get("fonte_parada")
    return dados if isinstance(dados, dict) else None


# Volta antecipada (24/12): com a fonte parada, o ciclo pela reserva valia
# por 24 h mesmo que ela voltasse meia hora depois. O worker sonda a cada
# passo da rodada rápida (6 h, `_SONDA_N` créditos) e coleta de novo assim
# que a maioria vier fresca. Maioria, e não 1: em 22/12 uma das cinco veio
# fresca com 252 de 287 itens sem preço.
_VOLTA_MIN_FRESCAS = 3
_AMOSTRA_DIAS = 21


def _amostra_da_sonda(agora: float) -> "list[str]":
    """Itens que a fonte costuma trazer (com preço no livro das últimas
    semanas), espalhados entre os mais anunciados: item raro sem anúncio não
    pode fazer a fonte parecer parada."""
    if not _arq_livro_diario().exists():
        return []
    desde = time.strftime("%Y-%m-%d", time.gmtime(agora - _AMOSTRA_DIAS * 86400))
    anuncios: "dict[str, float]" = {}
    conn = _conectar_livro()
    try:
        for nome, dados in conn.execute(
                "SELECT nome, dados FROM livro WHERE dia >= ?", (desde,)):
            try:
                lst = json.loads(dados) or {}
            except ValueError:
                continue
            # Só o que ELA trouxe: a amostra testa esta fonte.
            if tem_preco(lst) and lst.get("origem") != "segunda":
                anuncios[nome] = max(anuncios.get(nome, 0.0), _num(lst.get("anuncios")) or 0.0)
    finally:
        conn.close()
    maiores = sorted(anuncios, key=lambda n: (-anuncios[n], n))[:_SONDA_N * 5]
    passo = max(1, len(maiores) // _SONDA_N)
    return maiores[::passo][:_SONDA_N]


def _ordem_com_teste(nomes: "list[str]", agora: float) -> "list[str]":
    """Os mesmos `nomes`, com os que decidem os freios na frente: a amostra
    de itens que a fonte costuma trazer e depois um de cada trecho da lista.
    A fila do ciclo começa pelos que faltaram ontem, e entre eles estão os que
    a fonte quase nunca traz: eles sozinhos faziam a fonte parecer parada."""
    if len(nomes) <= _CORTE_N:
        return nomes
    na_lista = set(nomes)
    frente = [n for n in _amostra_da_sonda(agora) if n in na_lista]
    if not frente:
        return nomes
    frente += [n for n in nomes[::max(1, len(nomes) // _CORTE_N)] if n not in frente]
    ja = set(frente)
    return frente + [n for n in nomes if n not in ja]


def sondar_volta(agora: "float | None" = None) -> bool:
    """Com `fonte_parada`, gasta até `_SONDA_N` créditos para saber se a
    fonte voltou. True (e tira a marca) se a maioria veio fresca."""
    agora = time.time() if agora is None else agora
    if not _chave() or not fonte_parada():
        return False
    nomes = _amostra_da_sonda(agora)
    if len(nomes) < _SONDA_N:
        return False
    resta = creditos_restantes()
    if resta is None or resta - _RESERVA < _CORTE_N:
        return False
    listagens = _carregar_listagens()
    frescas = 0
    for nome in nomes:
        status, lst = buscar_listagem(nome)
        time.sleep(_PAUSA_S)
        if status == 429:
            break
        if listagem_fresca(lst, agora):
            frescas += 1
            # Só a fresca é guardada: o ciclo a seguir a aproveita sem pagar
            # de novo, e a parada continua a ser consultada.
            listagens[nome] = {**lst, "busca_ts": agora}
    voltou = frescas >= _VOLTA_MIN_FRESCAS
    estado = _ler_estado()
    if voltou:
        estado.pop("fonte_parada", None)
        _gravar_json(_arq_listagens(), listagens)
    elif isinstance(estado.get("fonte_parada"), dict):
        estado["fonte_parada"]["ultima_sonda"] = agora
    _gravar_json(_arq_estado(), estado)
    _logger.info("CSMarketAPI: sondagem da volta: %d de %d listagens frescas",
                 frescas, len(nomes))
    tentativas.registrar("teste_da_volta", voltou, com_dado_novo=frescas, testados=len(nomes))
    return voltou


def sondar_faltantes(nomes: "list[str]", agora: "float | None" = None) -> bool:
    """Depois de uma coleta que não fechou completa (01/01/2027): a fonte soltou
    dado novo dos itens que faltaram? Gasta até `_SONDA_N` créditos. Ela publica
    em lotes, em horas soltas: em 28/12 a coleta das 12h25 achou 13 itens do dia,
    mais de 240 saíram das 15h às 19h, e nada voltou a olhar por 24 h."""
    agora = time.time() if agora is None else agora
    if not _chave():
        return False
    listagens, cobertos = _carregar_listagens(), itens_cobertos(agora)
    faltam = [n for n in nomes if n in cobertos
              and not listagem_fresca(listagens.get(n), agora, _RENOVA_H)]
    if len(faltam) < _SONDA_N:
        return False
    frescas = 0
    for nome in faltam[::len(faltam) // _SONDA_N][:_SONDA_N]:
        status, lst = buscar_listagem(nome)
        time.sleep(_PAUSA_S)
        if status == 429:
            break
        if listagem_fresca(lst, agora):
            frescas += 1
            listagens[nome] = {**lst, "busca_ts": agora}
    if frescas:
        _gravar_json(_arq_listagens(), listagens)
    _logger.info("CSMarketAPI: dos itens que faltaram, %d de %d com dado novo",
                 frescas, _SONDA_N)
    tentativas.registrar("teste_dos_que_faltaram", frescas >= _VOLTA_MIN_FRESCAS,
                         com_dado_novo=frescas, testados=_SONDA_N, faltavam=len(faltam))
    return frescas >= _VOLTA_MIN_FRESCAS


def _carregar_listagens() -> dict:
    dados = _paths.load_json_record(_arq_listagens(), {})
    return dados if isinstance(dados, dict) else {}


def _renovar_historico(nome: str, agora: float) -> "tuple[int, bool]":
    """(status, gravou). Busca as vendas desde 3 dias antes do último dia
    guardado (tudo, no item novo). 1 crédito."""
    ultimo = _ultimo_dia(nome)
    inicio = (time.strftime("%Y-%m-%d", time.gmtime(_dia_ts(ultimo) - 3 * 86400))
              if ultimo else _HIST_INICIO)
    status, dias = buscar_vendas(nome, inicio)
    time.sleep(_PAUSA_S)
    if status == 429 or dias is None:
        return status, False
    gravar_vendas(nome, dias, agora)
    return status, True


def _renovar_historicos_cedo(nomes: "list[str]", agora: float) -> int:
    """Renova antes dos 7 dias os históricos de `historico_dias()` ou mais, do
    mais velho para o mais novo. Roda depois da coleta e só com a sobra do
    mês: nunca tira crédito das listagens nem da renovação semanal."""
    from lodout import precos_lojas
    # 1 h de folga: o ciclo de 24 h não pode empurrar "2 dias" para 3.
    corte = agora - historico_dias() * 86400 + 3600
    buscas = _buscas()
    vencidos = sorted((n for n in nomes if n in buscas and float(buscas[n]) <= corte),
                      key=lambda n: float(buscas[n]))
    verba = precos_lojas.sobra_do_mes() if vencidos else 0
    feitos = 0
    for nome in vencidos:
        if feitos >= verba:
            break
        status, gravou = _renovar_historico(nome, agora)
        if status == 429:
            break
        feitos += gravou
    return feitos


def _precisa_buscar(lst: "dict | None", agora: float, renova_h: float,
                    ciclo: bool) -> bool:
    """A listagem guardada venceu? No ciclo completo vale também a hora do
    DADO: em 28/12 a fonte voltou 19 h depois da coleta anterior, que tinha
    guardado dado parado, e a regra das 20 h pulou 275 dos 288 itens."""
    idade_s = agora - float((lst or {}).get("busca_ts") or 0)
    if idade_s >= renova_h * 3600:
        return True
    return (ciclo and idade_s >= _REBUSCA_MIN_H * 3600
            and not listagem_fresca(lst, agora, _UTIL_H))


def preparar(nomes: "list[str]", agora: "float | None" = None,
             gastar: bool = True, renovar_h: "float | None" = None,
             com_historico: bool = True,
             registrar_em: str = "ultimo_ciclo",
             com_freio: bool = True) -> "dict | None":
    """Busca a listagem do dia (e o histórico, 1x por semana) dos `nomes`,
    na ordem dada, dentro dos créditos que restam. None sem chave, sem
    cotação ou sem nenhuma listagem recente.

    `renovar_h` muda a janela de reutilização da listagem (padrão
    `_RENOVA_H`, 20 h): a rodada rápida do Top 20 passa uma janela menor
    para trazer preço novo a cada poucas horas. `com_historico=False` pula
    o histórico semanal (a rodada rápida custa só 1 crédito por item).
    `registrar_em` escolhe a chave do estado que recebe o gasto -- a rodada
    rápida grava em `ultima_rodada_top` para não apagar o `ultimo_ciclo`
    que o painel de cobertura lê. `com_freio=False` desliga a sondagem e o
    2º freio: a rodada dos faltantes consulta justamente os itens que não
    vieram, e a falta deles não quer dizer que a fonte parou."""
    from lodout import fonte_skinstrack as _st  # cotacao_ptax, a mesma
    agora = time.time() if agora is None else agora
    if not _chave():
        _logger.warning("CSMarketAPI: sem chave (LODOUT_CSMARKET_KEY)")
        return None
    listagens = _carregar_listagens()
    buscas = _buscas()
    renova = _RENOVA_H if renovar_h is None else float(renovar_h)
    gastos = {"listagens": 0, "historicos": 0, "erros": 0}
    sonda = {"feitas": 0, "frescas": 0, "mais_novo": None}
    corte = {"feitas": 0, "frescas": 0}
    parada = False
    parcial = False
    if gastar:
        resta = creditos_restantes()
        if resta is None:
            _logger.warning("CSMarketAPI: conta não respondeu; só dado guardado")
            orcamento = 0
        else:
            orcamento = max(0, resta - _RESERVA)
        if com_freio and com_historico:
            nomes = _ordem_com_teste(nomes, agora)
        for nome in nomes:
            if orcamento <= 0:
                break
            if _precisa_buscar(listagens.get(nome), agora, renova,
                               ciclo=renovar_h is None):
                status, lst = buscar_listagem(nome)
                time.sleep(_PAUSA_S)
                if status == 429:
                    _logger.warning("CSMarketAPI: limite (429); parando o ciclo de busca")
                    break
                if lst is not None:
                    listagens[nome] = {**lst, "busca_ts": agora}
                    orcamento -= 1
                    gastos["listagens"] += 1
                    if com_freio and sonda["feitas"] < _SONDA_N:
                        sonda["feitas"] += 1
                        sonda["frescas"] += listagem_fresca(lst, agora, _UTIL_H)
                        ts = lst.get("ts")
                        if isinstance(ts, (int, float)):
                            sonda["mais_novo"] = max(sonda["mais_novo"] or 0.0, float(ts))
                        if sonda["feitas"] == _SONDA_N and not sonda["frescas"]:
                            parada = True
                            _logger.warning(
                                "CSMarketAPI: %d listagens de teste sem dado fresco "
                                "(mais novo: %s); parando as consultas deste ciclo",
                                _SONDA_N, sonda["mais_novo"])
                            break
                    if com_freio and corte["feitas"] < _CORTE_N:
                        corte["feitas"] += 1
                        corte["frescas"] += listagem_fresca(lst, agora, _UTIL_H)
                        if (corte["feitas"] == _CORTE_N
                                and corte["frescas"] < RESERVA_FRACAO_MIN * _CORTE_N):
                            parada = parcial = True
                            _logger.warning(
                                "CSMarketAPI: só %d de %d listagens com dado fresco; "
                                "parando as consultas deste ciclo",
                                corte["frescas"], _CORTE_N)
                            break
                    # Grava aos poucos: uma parada no meio (30/11: a
                    # comparação passou dos 10 min da manutenção) não joga
                    # fora os créditos já gastos.
                    if gastos["listagens"] % 25 == 0:
                        _gravar_json(_arq_listagens(), listagens)
                else:
                    gastos["erros"] += 1
            if (com_historico and orcamento > 0
                    and agora - float(buscas.get(nome) or 0)
                    >= _HIST_RENOVA_DIAS * 86400):
                status, gravou = _renovar_historico(nome, agora)
                if status == 429:
                    break
                if gravou:
                    orcamento -= 1
                    gastos["historicos"] += 1
        else:
            # Só com a lista toda percorrida (sem 429, sem fonte parada).
            if com_historico and historico_frequente():
                gastos["historicos"] += _renovar_historicos_cedo(nomes, agora)
        _gravar_json(_arq_listagens(), listagens)
        _logger.info("CSMarketAPI: %s", gastos)
        tentativas.registrar(
            "principal", not parada and resta is not None,
            quando=registrar_em.replace("ultimo_", "").replace("ultima_", ""), pedidos=len(nomes),
            do_dia=sum(listagem_fresca(listagens.get(n), agora, _RENOVA_H) for n in nomes),
            buscados=gastos["listagens"], erros=gastos["erros"], creditos=resta)
    estado = _ler_estado()
    # Cotação = PTAX do dia (30/11). A calibração pelo histórico de vendas
    # (`calibrar`) deu 5,89 com a PTAX em 5,55: os preços saíam ~7% altos
    # (Redline TC R$ 156 contra R$ 145 na Steam em 27/11; pela PTAX, R$ 147).
    # Sem PTAX, a última usada.
    ptax = _st.cotacao_ptax(agora)
    ultima = estado.get("cambio_ultimo") if estado.get("cambio_fonte") == "ptax" else None
    cambio = ptax or (float(ultima) if isinstance(ultima, (int, float)) else None)
    estado["cambio_fonte"] = "ptax"
    if not cambio:
        _CONTEXTO.clear()
        return None
    if ptax:
        estado["ptax_ultimo"] = ptax
    estado["cambio_ultimo"] = cambio
    estado[registrar_em] = {"ts": agora, **gastos, "fonte_parada": parada}
    if parada:
        anterior = estado.get("fonte_parada") if isinstance(estado.get("fonte_parada"), dict) else {}
        estado["fonte_parada"] = {
            "desde": anterior.get("desde") or sonda["mais_novo"],
            "detectado_em": anterior.get("detectado_em") or agora,
            "ultima_sonda": agora,
            "sondas": _CORTE_N if parcial else _SONDA_N}
        if parcial:
            estado["fonte_parada"]["parcial"] = {
                "frescas": corte["frescas"], "consultadas": _CORTE_N}
    elif sonda["frescas"]:
        if estado.pop("fonte_parada", None):
            _logger.info("CSMarketAPI: fonte voltou com dado fresco")
    _gravar_json(_arq_estado(), estado)
    recentes = {n: l for n, l in listagens.items()
                if agora - float(l.get("busca_ts") or 0) < 36 * 3600}
    if not recentes:
        _CONTEXTO.clear()
        return None
    try:
        # O livro do dia alimenta o replay do experimento de liquidez
        # (plans/experimento-liquidez-fila.md); a falha aqui não pode
        # derrubar a coleta.
        gravar_livro_do_dia(recentes, agora)
    except Exception:
        _logger.warning("livro diário não gravado", exc_info=True)
    _CONTEXTO.clear()
    _CONTEXTO.update(ts=agora, cambio=cambio, listagens=recentes)
    return dict(_CONTEXTO)


# ── Reserva quando a fonte para (08/12) ─────────────────────────────
# Em 07/12 a fonte parou de atualizar às 05:30 UTC: seguia respondendo
# (HTTP 200, créditos cobrados), mas com `available: false` em TODO item,
# até Glove Case com 21 mil anúncios. O ciclo encerrava com 0 itens e o site
# ficou sem preço novo por mais de um dia. Com menos da metade dos alvos
# utilizável, o worker usa a fonte do catálogo nesse ciclo (escolha do
# usuário, 08/12) e grava a hora aqui, para o teste "para a frente" não
# misturar essas notas (sem fila de encomendas) com as de livro completo.
RESERVA_FRACAO_MIN = 0.5
_RESERVA_GUARDA_DIAS = 400


def _arq_reserva() -> Path:
    return _pasta() / "reserva.json"


def _serve_ao_ciclo(lst: "dict | None", ctx: "dict | None") -> bool:
    """A listagem marcada como atrasada pela fonte só entra com dado de até
    `_UTIL_H` horas; a disponível entra como sempre entrou."""
    if not tem_preco(lst):
        return False
    return bool(lst.get("disponivel")) or listagem_fresca(
        lst, float((ctx or {}).get("ts") or time.time()), _UTIL_H)


def disponiveis(ctx: "dict | None", nomes) -> int:
    """Quantos dos `nomes` têm preço utilizável no contexto do ciclo."""
    lst = (ctx or {}).get("listagens") or {}
    return sum(1 for n in nomes
               if _serve_ao_ciclo(lst.get(n), ctx))


def uteis_no_ciclo(ctx: "dict | None", nomes, agora: "float | None" = None) -> int:
    """Quantos dos `nomes` têm preço da fonte de menos de `_UTIL_H` horas: é
    a conta que decide a reserva. Em 24/12 a fonte estava parada e as 205
    listagens de ontem passavam por utilizáveis: a reserva não entrava e
    quatro coletas seguidas fecharam com 0 itens."""
    agora = time.time() if agora is None else agora
    lst = (ctx or {}).get("listagens") or {}
    return sum(1 for n in nomes if listagem_fresca(lst.get(n), agora, _UTIL_H))


def do_dia(ctx: "dict | None", nomes, agora: "float | None" = None) -> int:
    """Quantos dos `nomes` têm dado da FONTE de menos de `_RENOVA_H` horas.
    Em 16/12 a coleta fechou com 265 itens, todos com o dado de 15/12 05:15:
    a fonte estava parada e a listagem guardada ainda servia."""
    agora = time.time() if agora is None else agora
    lst = (ctx or {}).get("listagens") or {}
    return sum(1 for n in nomes if listagem_fresca(lst.get(n), agora, _RENOVA_H))


def recomecar_listagens(nomes) -> None:
    """Tira os `nomes` do contexto: a rodada do Top 20 quer o dado de agora, e
    o da coleta da manhã, ainda fresco, não seria trocado."""
    listagens = dict(_CONTEXTO.get("listagens") or {})
    for n in nomes:
        listagens.pop(n, None)
    _CONTEXTO["listagens"] = listagens


def inteiros(ctx: "dict | None", nomes, agora: "float | None" = None) -> "dict[str, dict]":
    """{nome: listagem} completados por outra fonte que têm tudo o que a nota usa:
    preço de menos de `_RENOVA_H` horas, anúncios, vendas e a contagem de
    encomendas (01/01/2027). A contagem pode ser de até `_FILA_GUARDADA_H`, e a
    página do item diz de quando é (`fila_guardada_ts`)."""
    agora = time.time() if agora is None else agora
    lst = (ctx or {}).get("listagens") or {}
    return {n: lst[n] for n in nomes
            if (lst.get(n) or {}).get("origem") in ("segunda", "catalogo")
            and lst[n].get("encomendas") and lst[n].get("anuncios")
            and lst[n].get("vendas_24h") is not None
            and listagem_fresca(lst[n], agora, _RENOVA_H)}


def dado_mais_novo(ctx: "dict | None") -> "float | None":
    """Hora (da fonte) do dado mais recente entre as listagens do ciclo."""
    tss = [float(l["ts"]) for l in ((ctx or {}).get("listagens") or {}).values()
           if isinstance(l, dict) and isinstance(l.get("ts"), (int, float))]
    return max(tss) if tss else None


def registrar_nota_estavel(ts: float) -> None:
    """Hora de uma foto de nota tirada com `nota_estavel` ligada."""
    dados = _paths.load_json_record(_arq_reserva(), {})
    dados = dados if isinstance(dados, dict) else {}
    _gravar_json(_arq_reserva(), {**dados, "estavel": sorted(
        [t for t in tempos_de_nota_estavel() if ts - t < _RESERVA_GUARDA_DIAS * 86400]
        + [float(ts)])})


def tempos_de_nota_estavel() -> "list[float]":
    dados = _paths.load_json_record(_arq_reserva(), {})
    tss = dados.get("estavel") if isinstance(dados, dict) else None
    return [float(t) for t in tss or [] if isinstance(t, (int, float))]


def registrar_reserva(ts: float, por_item: bool = False) -> None:
    """Hora de uma foto de nota tirada pela reserva. `por_item`: a fila foi
    completada com a última contagem guardada (24/12), lista à parte."""
    listas = {"ts": tempos_de_reserva(), "por_item": tempos_de_reserva(por_item=True)}
    listas["por_item" if por_item else "ts"].append(float(ts))
    listas["estavel"] = tempos_de_nota_estavel()
    _gravar_json(_arq_reserva(), {
        k: sorted(t for t in v if ts - t < _RESERVA_GUARDA_DIAS * 86400)
        for k, v in listas.items() if v})


def tempos_de_reserva(por_item: bool = False) -> "list[float]":
    dados = _paths.load_json_record(_arq_reserva(), {})
    tss = dados.get("por_item" if por_item else "ts") if isinstance(dados, dict) else None
    return [float(t) for t in tss or [] if isinstance(t, (int, float))]


def _arq_completados() -> Path:
    return _pasta() / "completados.json"


def completados_por_coleta() -> "list[tuple[float, int, int]]":
    """[(hora, itens completados pela reserva por item, itens buscados)]."""
    dados = _paths.load_json_record(_arq_completados(), {})
    out = []
    for r in (dados.get("coletas") if isinstance(dados, dict) else None) or []:
        if isinstance(r, list) and len(r) == 3 and all(isinstance(x, (int, float)) for x in r):
            out.append((float(r[0]), int(r[1]), int(r[2])))
    return out


def registrar_completados(ciclos: "list[dict]") -> None:
    """Guarda quantos itens cada coleta teve completados pela reserva (31/12,
    pedido do usuário). O histórico de coletas só tem as 20 últimas, e a marca
    de régua só existe a partir de 10% (`POR_ITEM_REGUA_MIN`): 19 de 288 não
    aparecia em lugar nenhum. Recebe o histórico inteiro e só acrescenta."""
    antes = completados_por_coleta()
    todos = {round(ts, 3): (n, alvos) for ts, n, alvos in antes}
    for c in ciclos:
        n = c.get("completados_por_item")
        if c.get("sucesso") and not c.get("reserva") and isinstance(n, int) and n > 0:
            todos[round(float(c["ts"]), 3)] = (n, int(c.get("alvos") or 0))
    if len(todos) == len(antes):
        return
    limite = max(todos) - _RESERVA_GUARDA_DIAS * 86400
    _gravar_json(_arq_completados(), {"coletas": [
        [ts, *v] for ts, v in sorted(todos.items()) if ts > limite]})


# ── Reserva por item (24/12; ligada em produção em 25/12, com o ok do
# usuário, em docker-compose.oracle.yml; o padrão do código é desligada) ──
# Em vez de trocar a coleta inteira de régua, só o item sem listagem fresca
# é completado: preço, maior encomenda e anúncios do dia pela fonte do
# catálogo; NÚMERO de encomendas da última contagem guardada (até
# `_FILA_GUARDADA_H`) e vendas do dia pela média dos últimos 7 dias. Item sem
# fila guardada não é completado: se faltar para a maioria, o ciclo cai na
# reserva de sempre. Muda a nota desses itens. "Fresca" é a mesma régua de
# `uteis_no_ciclo` (`_UTIL_H`): em 26/12 o corte aqui era 36 h, o dado tinha
# 25 h, e nenhum item era completado nem contava como útil.
# 01/01/2027 (pedido do usuário: de graça e sem conserto todo dia): de 3 para 21
# dias. A nota só usa a contagem num corte grosso (encomendas ÷ anúncios acima de
# 5 ou abaixo de 0,2), e ela quase não envelhece. Medido no livro de dezembro
# (`manutencao-vm` -> `medir-contagem`): trocar a contagem do dia pela antiga
# muda o ponto em 0,5% dos casos com 3 dias, 1,2% com 14 e 2,2% com 21 (1.400 pares).
_FILA_GUARDADA_H = 21 * 24.0
_ANUNCIOS_GUARDADOS_H = 7 * 24.0
_VENDAS_MEDIA_DIAS = 7
_VENDAS_VELHAS_DIAS = 10
_SEGUNDA_SALTO = 3.0
# Fração dos alvos completados a partir da qual a foto vai para régua própria
# no teste "para a frente".
POR_ITEM_REGUA_MIN = 0.1


def reserva_por_item_ligada() -> bool:
    return str(ambiente("RESERVA_POR_ITEM", "0")).strip() == "1"


def filas_guardadas(agora: float) -> "dict[str, tuple[float, int]]":
    """{nome: (hora do dado, encomendas)} da contagem mais nova do livro
    diário com até `_FILA_GUARDADA_H` horas."""
    return {n: (ts, int(_num(lst["encomendas"])))
            for n, (ts, lst) in _livro_guardado(agora).items()}


def _livro_guardado(agora: float) -> "dict[str, tuple[float, dict]]":
    """{nome: (hora do dado, listagem)} por trás de `filas_guardadas`."""
    if not _arq_livro_diario().exists():
        return {}
    limite = agora - _FILA_GUARDADA_H * 3600
    out: "dict[str, tuple[float, dict]]" = {}
    conn = _conectar_livro()
    try:
        linhas = conn.execute(
            "SELECT nome, dados, ts FROM livro WHERE dia >= ?",
            (time.strftime("%Y-%m-%d", time.gmtime(limite)),)).fetchall()
    finally:
        conn.close()
    for nome, dados, busca in linhas:
        try:
            lst = json.loads(dados) or {}
        except ValueError:
            continue
        n = _num(lst.get("encomendas"))
        # A contagem pode ser mais velha que o preço da mesma linha.
        ts = _num(lst.get("encomendas_ts")) or _num(lst.get("ts")) or _num(busca)
        if (not tem_preco(lst) or n is None or n <= 0 or not ts
                or ts < limite or ts > agora + 3600):
            continue
        if nome not in out or ts > out[nome][0]:
            out[nome] = (ts, lst)
    return out


def vendas_media(nome: str, agora: float) -> "float | None":
    """Média de vendas por dia nos `_VENDAS_MEDIA_DIAS` dias até o último
    guardado (dia sem linha = nenhuma venda). Se a série parou há mais de
    `_VENDAS_VELHAS_DIAS` dias, a média das vendas de 24 h do livro diário, que
    as outras fontes também alimentam (01/01/2027). None sem nenhuma das duas."""
    serie = vendas(nome)
    if serie:
        fim = _dia_ts(serie[-1][0])
        if agora - fim <= (_VENDAS_VELHAS_DIAS + 1) * 86400:
            inicio = fim - (_VENDAS_MEDIA_DIAS - 1) * 86400
            return sum(v or 0 for d, _m, v in serie if _dia_ts(d) >= inicio) / _VENDAS_MEDIA_DIAS
    if not _arq_livro_diario().exists():
        return None
    desde = time.strftime("%Y-%m-%d", time.gmtime(agora - _VENDAS_VELHAS_DIAS * 86400))
    conn = _conectar_livro()
    try:
        linhas = conn.execute("SELECT dados FROM livro WHERE nome = ? AND dia >= ? "
                              "ORDER BY dia DESC LIMIT ?",
                              (nome, desde, _VENDAS_MEDIA_DIAS)).fetchall()
    finally:
        conn.close()
    dias = []
    for (dados,) in linhas:
        try:
            v = _num((json.loads(dados) or {}).get("vendas_24h"))
        except (ValueError, TypeError, AttributeError):
            continue
        if v is not None:
            dias.append(v)
    return sum(dias) / len(dias) if dias else None


_REFERENCIA_MAX_H = 30 * 24.0
# Preço de venda que destoa mais que isto do último anúncio não é usado: uma venda
# só de um adesivo raro ou de um float especial não é o preço do item.
_VENDA_SALTO = 1.5


def _fila_da_reserva(do_livro, s: "dict | None", ultima: "dict | None", agora: float,
                     aberta: "dict | None" = None) -> "tuple[float, dict] | None":
    """(hora da contagem, listagem com ela): a mais nova entre a do livro, a da
    segunda fonte (30/12) e a da fonte aberta (01/01/2027). A listagem serve
    para conferir o preço: a do livro, a última de até 30 dias ou a da fonte
    aberta. Anúncios de mais de `_ANUNCIOS_GUARDADOS_H` saem."""
    fila = do_livro
    base = do_livro[1] if do_livro else None
    if not base:
        visto = _num((ultima or {}).get("ts"))
        if visto and tem_preco(ultima) and agora - visto <= _REFERENCIA_MAX_H * 3600:
            base = {**ultima, "anuncios": None}
        elif aberta:
            base = aberta
    if not base:
        return None
    for o in (s, aberta):
        n, ts = _num((o or {}).get("encomendas")), _num((o or {}).get("encomendas_ts"))
        if (n and ts and -3600 < agora - ts < _FILA_GUARDADA_H * 3600
                and (not fila or ts > fila[0])):
            fila = (ts, {**base, "encomendas": n})
    if not fila:
        return None
    vistos = [(ts, a) for ts, a in (
        (_num(base.get("ts")), base.get("anuncios")),
        (_num((aberta or {}).get("ts")), (aberta or {}).get("anuncios")))
        if ts and a and agora - ts < _ANUNCIOS_GUARDADOS_H * 3600]
    return fila[0], {**fila[1], "anuncios": max(vistos)[1] if vistos else None}


def completar_com_reserva(ctx_sk: dict, nomes: "list[str]",
                          agora: "float | None" = None,
                          segunda: "dict[str, dict] | None" = None,
                          abertas: "dict[str, dict] | None" = None,
                          vendidas: "dict[str, dict] | None" = None) -> int:
    """Completa, só no contexto do ciclo, os `nomes` sem listagem fresca.
    `segunda` (29/12: lodout/fonte_steamdata.py) tem preferência
    sobre a fonte do catálogo, porque traz a venda do dia e, conforme o
    plano, o número de encomendas (`_fila_da_reserva`); preço dela que
    destoa mais de `_SEGUNDA_SALTO` vezes do guardado é descartado.
    `abertas` (01/01/2027: lodout/fonte_aberta.py) completa a contagem e os
    anúncios, e vale como segunda fonte onde o dado dela é do dia.
    `vendidas` (01/01/2027: `vendas_dia.do_dia`) é o último recurso: o preço de
    VENDA do dia, só no item que nenhuma das outras trouxe, e sem a maior
    encomenda, que o arquivo não tem. A página diz que é preço de venda.
    Nada disso vai para as listagens nem para o livro guardados: a fila
    reaproveitada não pode virar "nova" amanhã. Devolve quantos completou."""
    agora = time.time() if agora is None else agora
    itens, cambio_sk = ctx_sk.get("itens") or {}, ctx_sk.get("cambio")
    if not cambio_sk:
        itens = {}
    abertas = abertas or {}
    segunda = {**{n: a for n, a in abertas.items()
                  if -3600 < agora - a["ts"] < _RENOVA_H * 3600}, **(segunda or {})}
    vendidas = vendidas or {}
    if not itens and not segunda and not vendidas:
        return 0
    # A segunda fonte é em dólar da Steam, como a principal: a mesma PTAX.
    cambio = (_CONTEXTO.get("cambio")
              or (_num(_ler_estado().get("cambio_ultimo")) if segunda or vendidas else None) or cambio_sk)
    if not cambio:
        return 0
    listagens = dict(_CONTEXTO.get("listagens") or {})
    fator_bid = float(ctx_sk.get("fator_encomenda") or 1.0)
    livro = _livro_guardado(agora)
    ultimas = _carregar_listagens() if abertas or any(
        s.get("encomendas") for s in segunda.values()) else {}
    n = da_segunda = 0
    for nome in nomes:
        fila = _fila_da_reserva(livro.get(nome), segunda.get(nome), ultimas.get(nome), agora,
                                abertas.get(nome))
        atual = listagens.get(nome)
        if not fila or listagem_fresca(atual, agora, _RENOVA_H):
            continue
        it, s = itens.get(nome) or {}, segunda.get(nome)
        # De 20 a 24 h o dado da principal serve, mas não conta como do dia: em
        # 01/01/2027, 60 itens ficaram assim com o dado de hoje da segunda na mão.
        # Só o dado do dia e inteiro dela o substitui; senão, fica o que está.
        serve = listagem_fresca(atual, agora, _UTIL_H)
        encomendas = int(_num(fila[1]["encomendas"]))
        if (s and s["ask"] < fila[1]["ask"] * _SEGUNDA_SALTO
                and s["ask"] * _SEGUNDA_SALTO > fila[1]["ask"]):
            media = vendas_media(nome, agora) if s["vendas_24h"] is None else None
            listagens[nome] = {
                "disponivel": True, "ask": s["ask"], "bid": s["bid"],
                "anuncios": (s.get("anuncios") or it.get("anuncios")
                             or fila[1].get("anuncios")),
                "encomendas": encomendas, "encomendas_ts": fila[0],
                "vendas_24h": (s["vendas_24h"] if s["vendas_24h"] is not None
                               else None if media is None else int(round(media))),
                "vendas_do_dia": s["vendas_24h"] is not None,
                "mediana": s.get("mediana"), "busca_ts": agora, "ts": s["ts"],
                "origem": "segunda",
                # Os quatro dados são de hoje: não há fila guardada a avisar.
                **({} if s["vendas_24h"] is not None and agora - fila[0] < _UTIL_H * 3600
                   else {"fila_guardada_ts": fila[0]})}
            if serve and (s["vendas_24h"] is None
                          or not inteiros({"listagens": listagens}, [nome], agora)):
                listagens[nome] = atual
                continue
            n += 1
            da_segunda += 1
            continue
        v = vendidas.get(nome)
        if (not serve and not it.get("usd") and v and -3600 < agora - v["ts"] < _RENOVA_H * 3600
                and fila[1]["ask"] / _VENDA_SALTO < v["usd"] < fila[1]["ask"] * _VENDA_SALTO):
            media = vendas_media(nome, agora)
            listagens[nome] = {
                "disponivel": True, "ask": v["usd"], "bid": None,
                "anuncios": fila[1].get("anuncios"),
                "encomendas": encomendas, "encomendas_ts": fila[0],
                "vendas_24h": None if media is None else int(round(media)),
                "mediana": None, "busca_ts": agora, "ts": v["ts"], "origem": "venda",
                "preco_venda": True, "fila_guardada_ts": fila[0]}
            n += 1
            continue
        if serve or not it.get("usd"):
            continue
        escala = cambio_sk / cambio  # mesmo valor em reais da outra fonte
        media = vendas_media(nome, agora)
        listagens[nome] = {
            "disponivel": True, "ask": it["usd"] * escala,
            "bid": (it["encomenda_usd"] * escala * fator_bid
                    if it.get("encomenda_usd") else None),
            "anuncios": it.get("anuncios") or fila[1].get("anuncios"),
            "encomendas": encomendas, "encomendas_ts": fila[0],
            "vendas_24h": None if media is None else int(round(media)),
            "mediana": None, "busca_ts": agora,
            "ts": it.get("atualizado") or ctx_sk.get("ts") or agora, "origem": "catalogo",
            "fila_guardada_ts": fila[0]}
        n += 1
    if n:
        _CONTEXTO.setdefault("ts", agora)
        _CONTEXTO.update(cambio=cambio, listagens=listagens)
        _logger.info("Reserva por item: %d itens completados com a fila guardada "
                     "(%d pela segunda fonte)", n, da_segunda)
    return n


# ── Nota mais estável (24/12, DESLIGADA: lodout/nota_estavel.py) ──────

_RECENTES: dict = {}


def _spread_pct(lst: "dict | None") -> "float | None":
    ask, bid = _num((lst or {}).get("ask")), _num((lst or {}).get("bid"))
    return (ask - bid) / ask * 100 if ask and bid and ask >= bid else None


def _listagens_recentes(ate: float) -> "dict[str, list[dict]]":
    """{nome: listagens do livro diário dos últimos 10 dias, até `ate`}, uma
    por hora de dado: a mesma foto repetida em dois dias conta uma vez só.
    Lida 1x por ciclo; sem lookahead no replay de um dia passado."""
    if _RECENTES.get("ate") == ate:
        return _RECENTES["itens"]
    out: "dict[str, dict[float, dict]]" = {}
    if _arq_livro_diario().exists():
        conn = _conectar_livro()
        try:
            linhas = conn.execute(
                "SELECT nome, dados, ts FROM livro WHERE dia >= ? AND dia <= ?",
                (time.strftime("%Y-%m-%d", time.gmtime(ate - 10 * 86400)),
                 time.strftime("%Y-%m-%d", time.gmtime(ate)))).fetchall()
        finally:
            conn.close()
        for nome, dados, busca in linhas:
            try:
                lst = json.loads(dados) or {}
            except ValueError:
                continue
            ts = _num(lst.get("ts"))
            if ts and ts <= ate and tem_preco(lst, _num(busca)):
                out.setdefault(nome, {})[ts] = {
                    k: lst.get(k) for k in ("ts", "ask", "bid", "mediana", "vendas_24h")}
    itens = {n: [d[t] for t in sorted(d)] for n, d in out.items()}
    _RECENTES.clear()
    _RECENTES.update(ate=ate, itens=itens)
    return itens


def _completar_historico(hist: "list[dict]", recentes: "list[dict]", c: float) -> "list[dict]":
    """O histórico semanal mais um ponto por dia que ele ainda não tem, pela
    mediana da listagem guardada (erro típico de 2% a 3% contra as vendas do
    dia). Mediana 5x fora do último preço conhecido é descartada."""
    if not hist:
        return hist
    ultimo = hist[-1]
    dias: "dict[int, dict]" = {}
    for l in recentes:
        m = _num(l.get("mediana"))
        dia = int(l["ts"] // 86400) * 86400
        if m and dia > ultimo["time"] and 0.2 <= m * c / ultimo["price_median"] <= 5:
            dias[dia] = {"time": float(dia), "price_median": round(m * c, 4),
                         "purchases": int(_num(l.get("vendas_24h")) or 0)}
    return hist + [dias[d] for d in sorted(dias)]


def pagina_e_overview(name: str) -> "tuple[dict | None, dict | None]":
    """(page, overview) no formato do `steam_api`, com o dado do ciclo.
    (None, None) se o item não veio ou está sem anúncio agora."""
    ctx = _CONTEXTO
    lst = (ctx.get("listagens") or {}).get(name)
    c = ctx.get("cambio")
    if not c or not _serve_ao_ciclo(lst, ctx):
        return None, None
    menor = round(lst["ask"] * c, 2)
    lance = round(lst["bid"] * c, 2) if lst.get("bid") else None
    livro = {"best_ask": menor, "sell_count": lst.get("anuncios"),
             "buy_count": lst.get("encomendas")}
    if lance:
        livro["best_bid"] = lance
        livro["spread"] = round(menor - lance, 2)
    hist = [{"time": _dia_ts(d), "price_median": round(m * c, 4), "purchases": v}
            for d, m, v in vendas(name)
            if not ctx.get("replay_dia") or d < ctx["replay_dia"]]
    from lodout import scan_engine
    copia = scan_engine._ler_pagina_guardada(name)
    meta = dict((copia[1].get("meta") if copia else None) or {})
    page = {"price_history": hist, "order_book": livro, "order_book_approx": False,
            "meta": meta, "coletado_em": lst.get("ts") or lst.get("busca_ts")}
    if lst.get("fila_guardada_ts"):
        page["fila_guardada_ts"] = lst["fila_guardada_ts"]
        page["vendas_do_dia"] = bool(lst.get("vendas_do_dia"))
        page["preco_venda"] = bool(lst.get("preco_venda"))
    from lodout import nota_estavel
    if nota_estavel.ligada():
        agora = float(ctx.get("ts") or time.time())
        recentes = [l for l in _listagens_recentes(agora).get(name, [])
                    if l["ts"] != lst.get("ts")]
        if _num(lst.get("ts")):
            recentes.append(lst)
        if nota_estavel.ligada("spread"):
            pontos = {l["ts"]: _spread_pct(l) for l in recentes
                      if agora - l["ts"] <= nota_estavel.SPREAD_MAX_H * 3600}
            page["spread_pct_estavel"] = nota_estavel.spread_mediano(
                {t: s for t, s in pontos.items() if s is not None})
        if nota_estavel.ligada("historico"):
            page["price_history"] = _completar_historico(hist, recentes, c)
    overview = {"lowest": menor,
                "median": round(lst["mediana"] * c, 2) if lst.get("mediana") else None,
                "volume": lst.get("vendas_24h")}
    return page, overview


# ── Comparação antes de ligar ────────────────────────────────────────

def comparar(saida=sys.stdout) -> dict:
    """Notas daqui ao lado das notas da Steam de 27/11 (histórico de notas)
    e das notas de agora (Skinstrack). Gasta créditos (listagem + histórico
    dos itens do scan); não grava scan nem ranking."""
    from lodout import scan_engine, scan_store, signals
    from lodout.public_site import notas_historico

    scan = scan_store.load_last_scan() or {}
    atuais = {r["name"]: r for r in scan.get("results") or [] if r.get("name")}
    ctx = preparar(list(atuais))
    if not ctx:
        print("Sem dado do CSMarketAPI (veja a chave e os créditos).", file=saida)
        return {}
    corte = datetime(2026, 11, 28, tzinfo=timezone.utc).timestamp()
    foto = notas_historico.snapshot_ate(corte) or {"items": []}
    steam = {i["name"]: i["score"] for i in foto["items"]}
    gravadores = ("record_item_price", "record_item_volume", "record_item_supply")
    originais = {g: getattr(signals, g) for g in gravadores}
    for g in gravadores:
        setattr(signals, g, lambda *a, **k: None)
    novos = {}
    try:
        for nome, r in atuais.items():
            try:
                n = scan_engine.scan_item(nome, category=r.get("category"), fonte="csmarket")
            except Exception as e:
                print(f"erro em {nome}: {type(e).__name__}", file=saida)
                n = None
            if n:
                novos[nome] = n
    finally:
        for g, f in originais.items():
            setattr(signals, g, f)

    def _dif(ref: dict) -> dict:
        difs = [novos[n]["score"] - ref[n] for n in novos if isinstance(ref.get(n), (int, float))]
        if not difs:
            return {}
        s = sorted(difs)
        return {"itens": len(difs), "media": round(statistics.mean(difs), 1),
                "mediana": s[len(s) // 2], "ate_5": sum(1 for d in difs if abs(d) <= 5),
                "mais_de_15": sum(1 for d in difs if abs(d) > 15)}

    def _top(notas: dict) -> list:
        return [n for n, _s in sorted(notas.items(), key=lambda kv: -kv[1])[:20]]

    def _fatores(rs) -> dict:
        c: dict = {}
        for r in rs:
            for b in r.get("breakdown") or []:
                c[b["factor"]] = c.get(b["factor"], 0) + 1
        return c

    notas_novas = {n: r["score"] for n, r in novos.items()}
    em_steam = {n: s for n, s in steam.items() if n in notas_novas}
    agora_sk = {n: r.get("score") for n, r in atuais.items()
                if r.get("fonte") == "skinstrack" and n in notas_novas}
    resumo = {
        "cambio": ctx["cambio"],
        "estado": {k: v for k, v in _ler_estado().items() if k != "ajustes"},
        "itens_no_scan": len(atuais), "itens_com_dado": len(novos),
        "sem_dado": sorted(set(atuais) - set(novos)),
        "foto_steam_ts": foto.get("ts"),
        "contra_steam_27_11": _dif(steam),
        "contra_skinstrack": _dif({n: r.get("score") for n, r in atuais.items()
                                   if r.get("fonte") == "skinstrack"}),
        "nota_media": {"steam": round(statistics.mean(em_steam.values()), 1) if em_steam else None,
                       "skinstrack": round(statistics.mean(agora_sk.values()), 1) if agora_sk else None,
                       "csmarket": round(statistics.mean(notas_novas.values()), 1) if notas_novas else None},
        "top20_em_comum_com_steam": len(set(_top(em_steam)) & set(_top(notas_novas))),
        "top20_steam": _top(em_steam), "top20_csmarket": _top(notas_novas),
        "fatores_csmarket": _fatores(novos.values()),
        "fatores_skinstrack": _fatores(r for n, r in atuais.items() if r.get("fonte") == "skinstrack"),
        "exemplos": [{"item": n, "steam": steam.get(n), "skinstrack": (atuais.get(n) or {}).get("score"),
                      "csmarket": r["score"], "preco": r["price"],
                      "fatores": [b["label"] for b in r.get("breakdown") or []]}
                     for n, r in sorted(novos.items(), key=lambda kv: -kv[1]["score"])[:12]],
    }
    resumo["diagnostico_oferta"] = _diagnostico_oferta(atuais)
    _gravar_json(_pasta() / "comparacao.json", resumo)
    print(json.dumps(resumo, ensure_ascii=False, indent=1), file=saida)
    return resumo


def _diagnostico_oferta(itens: dict) -> dict:
    """A Steam dava a quantidade à venda (cSellOrders) de skins, ou só de
    caixas e cápsulas? E o volume de 24 h daqui bate com o da Steam? Lido
    das cópias guardadas da Steam, sem consulta."""
    from lodout import cases, scan_engine
    cont = {"caixas_com_oferta": 0, "caixas_sem": 0, "skins_com_oferta": 0, "skins_sem": 0}
    razoes_volume, razoes_oferta, razoes_encomendas = [], [], []
    for nome in itens:
        copia = scan_engine._ler_pagina_guardada(nome)
        if not copia:
            continue
        livro = copia[1].get("order_book") or {}
        tipo = "caixas" if cases.is_container(nome) else "skins"
        tem = isinstance(livro.get("sell_count"), (int, float))
        cont[f"{tipo}_com_oferta" if tem else f"{tipo}_sem"] += 1
        hist = [p for p in copia[1].get("price_history") or []
                if isinstance(p.get("time"), (int, float))]
        lst = (_CONTEXTO.get("listagens") or {}).get(nome) or {}
        if tem and livro["sell_count"] and isinstance(lst.get("anuncios"), (int, float)):
            razoes_oferta.append(lst["anuncios"] / livro["sell_count"])
        if (isinstance(livro.get("buy_count"), (int, float)) and livro["buy_count"]
                and isinstance(lst.get("encomendas"), (int, float))):
            razoes_encomendas.append(lst["encomendas"] / livro["buy_count"])
        if hist and lst.get("vendas_24h"):
            fim = max(p["time"] for p in hist)
            v_steam = sum(int(p.get("purchases") or 0) for p in hist if p["time"] > fim - 86400)
            if v_steam:
                razoes_volume.append(lst["vendas_24h"] / v_steam)
    for chave, valores in (("volume_aqui_sobre_steam", razoes_volume),
                           ("oferta_aqui_sobre_steam", razoes_oferta),
                           ("encomendas_aqui_sobre_steam", razoes_encomendas)):
        if valores:
            r = sorted(valores)
            cont[chave] = {"itens": len(r), "p25": round(r[len(r) // 4], 2),
                           "mediana": round(r[len(r) // 2], 2),
                           "p75": round(r[3 * len(r) // 4], 2)}
    return cont


def _principal(args: "list[str]") -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args == ["comparar"]:
        comparar()
    elif args == ["estado"]:
        estado = _ler_estado()
        estado["creditos_restantes"] = creditos_restantes() if _chave() else "sem chave aqui"
        estado["itens_com_listagem"] = len(_carregar_listagens())
        estado["itens_com_historico"] = len(_buscas())
        print(json.dumps(estado, ensure_ascii=False, indent=1))
    else:
        print("uso: python -m lodout.fonte_csmarket comparar|estado")


if __name__ == "__main__":  # pragma: no cover - uso pela manutenção da VM
    from lodout import fonte_csmarket as _modulo  # a cópia que o scan_engine vê
    _modulo._principal(sys.argv[1:])
