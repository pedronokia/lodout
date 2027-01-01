"""Preço de venda de cada dia dos itens com nota (27/12/2026).

Por quê: os ~1.800 itens com "nota parcial" não têm histórico de vendas
confiável (plans/pending/resiliencia-coleta.md, 25/12). O arquivo que o
catálogo já baixa 1x por dia (`fonte_csgotrader`) traz o preço médio de venda
das últimas 24 h e dos últimos 7 dias, mas só a última versão ficava. Aqui
fica 1 ponto por item por dia, em DÓLAR, por `_GUARDA_DIAS` dias. O arquivo
não traz a quantidade vendida.

NADA disto entra na nota: é dado guardado para testar depois das leituras de
31/12 e 14/01. `suspeitos()` compara os preços e só aparece no /admin.
Nenhuma consulta de rede sai daqui.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import statistics
import time
from pathlib import Path

from lodout import _paths, scan_store

_logger = logging.getLogger(__name__)

_GUARDA_DIAS = 400
# Arquivo parado: se quase todos os preços são idênticos aos do último ponto,
# a fonte não atualizou, e repetir inventaria um dia de venda.
_REPETIDO_FRACAO = 0.9
_REPETIDO_MIN = 50
# Medido em 27/12 em 1.952 itens com nota (arquivo público do mesmo formato):
# 24 h contra 7 dias, desvio mediano 2,5%, 90% até 8,7%, 23 itens acima de 30%.
DESVIO_PCT = 30.0
_MIN_PARES = 50
_VALE_H = 48.0

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS nomes (id INTEGER PRIMARY KEY, nome TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS pontos (
    item INTEGER NOT NULL,
    dia INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    p24 REAL NOT NULL,
    p7 REAL,
    PRIMARY KEY (item, dia)
) WITHOUT ROWID;
"""


def _arq() -> Path:
    return _paths.DATA_DIR / "csgotrader" / "vendas_dia.sqlite3"


def _conectar() -> sqlite3.Connection:
    arq = _arq()
    arq.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(arq), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(_ESQUEMA)
    return conn


def _nomes_com_nota() -> "set[str]":
    scan = scan_store.load_last_scan() or {}
    return {r["name"] for r in scan.get("results") or [] if r.get("name")}


def registrar(tendencias: "dict[str, list]", ts: "float | None" = None) -> dict:
    """Grava o ponto do dia (UTC) dos itens com nota e dos que já têm
    histórico aqui. `tendencias`: {nome: [24 h, 7 d, 30 d, 90 d]} em dólar.
    Outra gravação no mesmo dia substitui o ponto."""
    ts = time.time() if ts is None else ts
    dia = int(ts // 86400)
    conn = _conectar()
    try:
        ids = dict(conn.execute("SELECT nome, id FROM nomes"))
        novos = {n: tendencias[n] for n in _nomes_com_nota() | set(ids)
                 if n in tendencias and tendencias[n][0]}
        antes = dict(conn.execute(
            "SELECT n.nome, p.p24 FROM pontos p JOIN nomes n ON n.id = p.item"
            " WHERE p.dia = (SELECT MAX(dia) FROM pontos WHERE dia < ?)", (dia,)))
        pares = [n for n in novos if n in antes]
        iguais = sum(novos[n][0] == antes[n] for n in pares)
        if len(pares) >= _REPETIDO_MIN and iguais >= _REPETIDO_FRACAO * len(pares):
            _logger.warning("Vendas do dia: arquivo repetido (%d de %d iguais);"
                            " nada gravado", iguais, len(pares))
            return {"gravados": 0, "repetido": True}
        with conn:
            conn.executemany("INSERT OR IGNORE INTO nomes (nome) VALUES (?)",
                             [(n,) for n in novos])
            ids = dict(conn.execute("SELECT nome, id FROM nomes"))
            conn.executemany(
                "INSERT OR REPLACE INTO pontos (item, dia, ts, p24, p7)"
                " VALUES (?, ?, ?, ?, ?)",
                [(ids[n], dia, int(ts), p[0], p[1]) for n, p in novos.items()])
            conn.execute("DELETE FROM pontos WHERE dia < ?", (dia - _GUARDA_DIAS,))
        _logger.info("Vendas do dia: %d itens gravados", len(novos))
        return {"gravados": len(novos), "repetido": False}
    finally:
        conn.close()


def _ler(sql: str, args: tuple = ()) -> list:
    """Leitura sem criar o banco (a tela do /admin não escreve)."""
    if not _arq().exists():
        return []
    try:
        conn = sqlite3.connect(f"file:{_arq()}?mode=ro", uri=True, timeout=5)
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        _logger.warning("Vendas do dia: banco ilegível", exc_info=True)
        return []


def ligado_na_coleta() -> bool:
    """A venda do dia como último recurso da coleta (01/01/2027). Muda o preço e a
    nota do item que nenhuma outra fonte trouxe: só com o ok do usuário."""
    return os.environ.get("LODOUT_RESERVA_VENDA", "").strip() == "1"


def do_dia(nomes: "list[str]", agora: "float | None" = None) -> "dict[str, dict]":
    """{nome: {usd, ts}} com o ponto de menos de 20 h. Arquivo repetido não vira
    ponto (`registrar`), então preço parado não passa por novo."""
    agora = time.time() if agora is None else agora
    querem = set(nomes)
    return {n: {"usd": p, "ts": float(ts)} for n, p, ts in _ler(
        "SELECT n.nome, p.p24, p.ts FROM pontos p JOIN nomes n ON n.id = p.item WHERE p.ts > ?",
        (int(agora - 20 * 3600),)) if n in querem and p}


def serie(nome: str) -> "list[tuple[int, float]]":
    """[(ts, dólar)] do item, do mais antigo para o mais novo."""
    return _ler("SELECT p.ts, p.p24 FROM pontos p JOIN nomes n ON n.id = p.item"
                " WHERE n.nome = ? ORDER BY p.dia", (nome,))


def suspeitos(resultados: "list[dict] | None" = None,
              agora: "float | None" = None) -> "list[dict]":
    """Itens cujo preço destoa mais de `DESVIO_PCT`, do maior desvio ao menor:
    `venda`: a venda de 24 h contra a de 7 dias;
    `anuncio`: o nosso preço contra a venda de 24 h. A referência é a mediana
    das razões do dia, que já traz o câmbio e a diferença normal entre menor
    anúncio e venda. Só pede conferência; não prova erro."""
    agora = time.time() if agora is None else agora
    ultimo = _ler("SELECT n.nome, p.p24, p.p7, p.ts FROM pontos p JOIN nomes n"
                  " ON n.id = p.item WHERE p.dia = (SELECT MAX(dia) FROM pontos)")
    ultimo = [u for u in ultimo if agora - u[3] < _VALE_H * 3600]
    if not ultimo:
        return []
    if resultados is None:
        resultados = (scan_store.load_last_scan() or {}).get("results") or []
    nosso = {r["name"]: r["price"] for r in resultados
             if r.get("name") and isinstance(r.get("price"), (int, float))
             and r["price"] > 0}
    razoes = {n: nosso[n] / p24 for n, p24, _p7, _ts in ultimo if n in nosso}
    ref = statistics.median(razoes.values()) if len(razoes) >= _MIN_PARES else None
    achados = []
    for nome, p24, p7, _ts in ultimo:
        if p7:
            d = 100 * (p24 / p7 - 1)
            if abs(d) > DESVIO_PCT:
                achados.append({"nome": nome, "tipo": "venda", "desvio_pct": round(d, 1)})
        if ref and nome in razoes:
            d = 100 * (razoes[nome] / ref - 1)
            if abs(d) > DESVIO_PCT:
                achados.append({"nome": nome, "tipo": "anuncio", "desvio_pct": round(d, 1)})
    achados.sort(key=lambda a: -abs(a["desvio_pct"]))
    return achados


def resumo(agora: "float | None" = None) -> dict:
    """Para o /admin e o /admin/saude (nunca para o público)."""
    linha = _ler("SELECT COUNT(DISTINCT dia), MIN(dia), MAX(ts) FROM pontos")
    if not linha or not linha[0][0]:
        return {"dias": 0, "itens_no_ultimo_dia": 0, "suspeitos": []}
    dias, primeiro, ultimo_ts = linha[0]
    itens = _ler("SELECT COUNT(*) FROM pontos WHERE dia = ?", (int(ultimo_ts // 86400),))
    return {"dias": dias,
            "desde": time.strftime("%Y-%m-%d", time.gmtime(primeiro * 86400)),
            "ultimo_ts": ultimo_ts,
            "itens_no_ultimo_dia": itens[0][0] if itens else 0,
            "suspeitos": suspeitos(agora=agora)}
