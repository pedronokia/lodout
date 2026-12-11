"""Leituras de inventário da Steam: um ponto único, um log e um placar (11/12).

Desde 28/11 a Steam responde 429 a toda leitura de inventário que sai do
IP do servidor. O web (/avaliar e o login) e o worker (sincronização
diária) liam cada um por conta própria, com disjuntores separados, e o
web não deixava rastro: não dava para saber quantas leituras falhavam.

Este módulo:

- `ler(steamid, origem)` faz a leitura (`steam_api.fetch_inventory`),
  escreve UMA linha de log com a origem e o resultado (sem SteamID) e
  soma no placar do dia;
- guarda num SQLite em `DATA_DIR` (web e worker veem o mesmo arquivo) o
  estado "leitura bloqueada desde X": começa no primeiro 429 e acaba na
  primeira resposta da Steam que não é 429;
- enquanto bloqueado, só deixa uma leitura real a cada
  `INTERVALO_SONDA_S` (contando web e worker juntos); as outras
  respondem `rate_limited` na hora, sem tocar na Steam, e entram no
  placar como `sem_consulta`. Assim o bloqueio não ganha tráfego novo e
  o estado ainda descobre sozinho quando a Steam liberar.

Nada aqui guarda inventário nem SteamID: só contagens e horários.
"""
from __future__ import annotations

import logging
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import lodout._paths as _paths
from lodout import steam_api

_logger = logging.getLogger("lodout.inventario")

ORIGENS = ("avaliar", "login", "worker")

# Enquanto a Steam bloqueia, no máximo 1 leitura real a cada 30 min,
# somando web e worker. A Steam mantém o bloqueio há dias: tentar mais
# vezes só acrescenta tráfego a um IP já marcado.
INTERVALO_SONDA_S = 30 * 60
DIAS_GUARDADOS = 30

SEM_CONSULTA = "sem_consulta"

# Resultados que são uma resposta da Steam diferente de 429: encerram o
# bloqueio. Timeout e erro de rede não dizem nada sobre o bloqueio.
_LIBERA = frozenset({steam_api.INV_OK, steam_api.INV_EMPTY,
                     steam_api.INV_PRIVATE})

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS contagem (
    dia TEXT NOT NULL,
    origem TEXT NOT NULL,
    resultado TEXT NOT NULL,
    n INTEGER NOT NULL,
    PRIMARY KEY (dia, origem, resultado)
);
CREATE TABLE IF NOT EXISTS estado (
    chave TEXT PRIMARY KEY,
    valor REAL
);
"""


def _caminho() -> Path:
    return _paths.DATA_DIR / "leituras_inventario.sqlite3"


def _conectar() -> sqlite3.Connection:
    caminho = _caminho()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(caminho), timeout=10)
    conn.execute("PRAGMA busy_timeout=10000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(_ESQUEMA)
    return conn


def _dia(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _ler_estado(conn: sqlite3.Connection) -> dict:
    return {k: v for k, v in conn.execute("SELECT chave, valor FROM estado")}


def _gravar(chave: str, valor: "float | None", conn: sqlite3.Connection) -> None:
    if valor is None:
        conn.execute("DELETE FROM estado WHERE chave = ?", (chave,))
    else:
        conn.execute(
            "INSERT INTO estado (chave, valor) VALUES (?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, float(valor)))


def bloqueio() -> "dict | None":
    """{"desde": ts, "ultimo_429": ts} se a leitura está bloqueada; senão
    None. Só lê o SQLite (nenhuma consulta à Steam)."""
    try:
        conn = _conectar()
    except sqlite3.Error:
        _logger.warning("Inventário: estado do bloqueio ilegível", exc_info=True)
        return None
    try:
        est = _ler_estado(conn)
    finally:
        conn.close()
    desde = est.get("bloqueado_desde")
    if not desde:
        return None
    return {"desde": float(desde),
            "ultimo_429": float(est.get("ultimo_429_ts") or desde)}


def pode_consultar(agora: "float | None" = None) -> bool:
    """True se uma leitura agora iria mesmo à Steam (sem bloqueio, ou já
    passou `INTERVALO_SONDA_S` da última tentativa). Só lê; quem vai ler
    usa `ler`, que reserva a vez."""
    agora = time.time() if agora is None else agora
    try:
        conn = _conectar()
        try:
            est = _ler_estado(conn)
        finally:
            conn.close()
    except sqlite3.Error:
        return True
    if not est.get("bloqueado_desde"):
        return True
    ultima = max(float(est.get("ultima_sonda_ts") or 0),
                 float(est.get("ultimo_429_ts") or 0))
    return agora - ultima >= INTERVALO_SONDA_S


def _reservar_sonda(agora: float) -> bool:
    """True se pode fazer a leitura real agora. Bloqueado: reserva a vez
    (grava `ultima_sonda_ts`) numa transação, para web e worker não
    sondarem juntos."""
    conn = _conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        est = _ler_estado(conn)
        if not est.get("bloqueado_desde"):
            conn.execute("COMMIT")
            return True
        ultima = max(float(est.get("ultima_sonda_ts") or 0),
                     float(est.get("ultimo_429_ts") or 0))
        if agora - ultima < INTERVALO_SONDA_S:
            conn.execute("COMMIT")
            return False
        _gravar("ultima_sonda_ts", agora, conn)
        conn.execute("COMMIT")
        return True
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()


def _registrar(origem: str, resultado: str, agora: float) -> None:
    conn = _conectar()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO contagem (dia, origem, resultado, n) VALUES (?, ?, ?, 1) "
            "ON CONFLICT(dia, origem, resultado) DO UPDATE SET n = n + 1",
            (_dia(agora), origem, resultado))
        if resultado == steam_api.INV_RATE_LIMITED:
            est = _ler_estado(conn)
            if not est.get("bloqueado_desde"):
                _gravar("bloqueado_desde", agora, conn)
            _gravar("ultimo_429_ts", agora, conn)
        elif resultado in _LIBERA:
            _gravar("bloqueado_desde", None, conn)
            _gravar("ultima_sonda_ts", None, conn)
            _gravar("ultima_resposta_ts", agora, conn)
        corte = _dia(agora - DIAS_GUARDADOS * 86400)
        conn.execute("DELETE FROM contagem WHERE dia < ?", (corte,))
        conn.execute("COMMIT")
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()


def ler(steamid: str, origem: str) -> "tuple[str, list[dict]]":
    """Lê o inventário público respeitando o bloqueio compartilhado.

    Devolve o mesmo (status, itens) de `steam_api.fetch_inventory`.
    Falha ao gravar o placar nunca impede a leitura nem a resposta."""
    if origem not in ORIGENS:
        raise ValueError(f"origem desconhecida: {origem}")
    agora = time.time()
    try:
        liberado = _reservar_sonda(agora)
    except sqlite3.Error:
        _logger.warning("Inventário: estado do bloqueio ilegível", exc_info=True)
        liberado = True
    if not liberado:
        _logger.info("Inventário: origem=%s resultado=%s (bloqueio ativo, "
                     "Steam não consultada)", origem, SEM_CONSULTA)
        _registrar_sem_falhar(origem, SEM_CONSULTA, agora)
        return steam_api.INV_RATE_LIMITED, []
    inicio = time.monotonic()
    status, itens = steam_api.fetch_inventory(steamid)
    duracao = time.monotonic() - inicio
    nivel = logging.INFO if status in _LIBERA else logging.WARNING
    _logger.log(nivel, "Inventário: origem=%s resultado=%s em %.1fs",
                origem, status, duracao)
    _registrar_sem_falhar(origem, status, time.time())
    return status, itens


def _registrar_sem_falhar(origem: str, resultado: str, agora: float) -> None:
    try:
        _registrar(origem, resultado, agora)
    except sqlite3.Error:
        _logger.warning("Inventário: não foi possível gravar o placar",
                        exc_info=True)


def resumo(dias: int = 7) -> dict:
    """Para o /admin/saude: o bloqueio e o placar dos últimos `dias`
    (UTC), por dia e por origem. Só contagens."""
    est: dict = {}
    linhas: list = []
    try:
        conn = _conectar()
        try:
            est = _ler_estado(conn)
            corte = _dia(time.time() - (dias - 1) * 86400)
            linhas = conn.execute(
                "SELECT dia, origem, resultado, n FROM contagem WHERE dia >= ? "
                "ORDER BY dia DESC", (corte,)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        _logger.warning("Inventário: placar ilegível", exc_info=True)
    por_dia: dict = {}
    for dia, origem, resultado, n in linhas:
        d = por_dia.setdefault(dia, {
            "dia": dia, "tentativas": 0, "ok": 0, "bloqueio_429": 0,
            "privado": 0, "outros": 0, "sem_consulta": 0, "por_origem": {}})
        o = d["por_origem"].setdefault(origem, {})
        o[resultado] = o.get(resultado, 0) + n
        if resultado == SEM_CONSULTA:
            d["sem_consulta"] += n
            continue
        d["tentativas"] += n
        if resultado in (steam_api.INV_OK, steam_api.INV_EMPTY):
            d["ok"] += n
        elif resultado == steam_api.INV_RATE_LIMITED:
            d["bloqueio_429"] += n
        elif resultado == steam_api.INV_PRIVATE:
            d["privado"] += n
        else:
            d["outros"] += n

    def _iso(chave):
        v = est.get(chave)
        return (datetime.fromtimestamp(float(v), tz=timezone.utc)
                .isoformat(timespec="seconds") if v else None)

    return {
        "bloqueada": bool(est.get("bloqueado_desde")),
        "bloqueada_desde": _iso("bloqueado_desde"),
        "ultimo_429": _iso("ultimo_429_ts"),
        "ultima_resposta_sem_429": _iso("ultima_resposta_ts"),
        "intervalo_sonda_min": INTERVALO_SONDA_S // 60,
        "por_dia": sorted(por_dia.values(), key=lambda d: d["dia"],
                          reverse=True),
    }

