"""Contador de visitas simples e privado -- só pra saber se alguém usa.

O total de aberturas não usa cookie nem IP. Desde 28/12 há também a contagem
de pessoas com cookie próprio (fim do arquivo), só no /admin. Total acumulado + série por dia (pro gráfico em /status).
Não é analytics de verdade, é um termômetro.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

from lodout import _paths
from lodout._paths import load_json_record
from lodout.public_site.fmt import FUSO_BR

# Override opcional para testes antigos que fazem monkeypatch em `_DEFAULT_PATH`.
# Quando None, o caminho é resolvido dinamicamente a partir de `_paths.DATA_DIR`.
_DEFAULT_PATH: "Path | None" = None
_DIAS_MANTIDOS = 60
_LOCK = threading.Lock()
# Cache em memória pela identidade do banco/WAL (caminho, stat db, stat wal):
# `_inject_visitas_no_rodape()` consulta `serie_por_dia()` e `total()` em toda
# página HTML -- sem cache, abriria conexão SQLite 2-4x por visita.
# Tupla imutável (chave, total, serie) evita leitura parcial entre threads.
_CACHE: "tuple[tuple, int, tuple[tuple[str, int], ...]] | None" = None


def _resolver_caminhos(path: "Path | str | None" = None) -> "tuple[Path, Path | None]":
    """Retorna `(db_path, legacy_json_path)`.

    Aceita tanto caminhos `.sqlite3` quanto `.json` (testes e fixtures antigas
    passam `visitas.json`), derivando o banco ao lado e preservando o JSON
    legado para migração única na primeira escrita ou leitura antes de migrar."""
    if path is None:
        if _DEFAULT_PATH is not None:
            p = Path(_DEFAULT_PATH)
        else:
            p = Path(_paths.DATA_DIR) / "visitas.sqlite3"
    else:
        p = Path(path)
    if p.suffix == ".json":
        return p.with_suffix(".sqlite3"), p
    if p.suffix == ".sqlite3":
        return p, p.with_suffix(".json")
    return p, None


def limpar_cache() -> None:
    """Descarta o cache em memória (usado por testes)."""
    global _CACHE
    _CACHE = None


def _stat_par(p: Path) -> "tuple[int, int] | None":
    try:
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _chave_banco(db_path: Path) -> "tuple | None":
    db_st = _stat_par(db_path)
    if db_st is None:
        return None
    wal_st = _stat_par(Path(f"{db_path}-wal"))
    return (str(db_path.resolve()), db_st, wal_st)


def _conectar(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _garantir_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS visits_meta ("
        "key TEXT PRIMARY KEY, val INTEGER NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS visits_daily ("
        "day TEXT PRIMARY KEY, count INTEGER NOT NULL)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS item_views ("
        "day TEXT NOT NULL, name TEXT NOT NULL, count INTEGER NOT NULL, "
        "PRIMARY KEY (day, name))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS returns_7d ("
        "day TEXT PRIMARY KEY, count INTEGER NOT NULL)"
    )


def _ler_legado_json(legacy_json: Path) -> "tuple[int, tuple[tuple[str, int], ...]]":
    data = load_json_record(legacy_json, {"total": 0, "por_dia": {}})
    if not isinstance(data, dict):
        return 0, ()
    total_val = int(data.get("total") or 0)
    por_dia = data.get("por_dia") or {}
    if not isinstance(por_dia, dict):
        return total_val, ()
    itens = sorted(
        (str(d), int(c)) for d, c in por_dia.items()
        if isinstance(d, str) and isinstance(c, (int, float)) and int(c) > 0
    )
    return total_val, tuple(itens[-_DIAS_MANTIDOS:])


def _ler_sqlite(db_path: Path) -> "tuple[int, tuple[tuple[str, int], ...]]":
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        row = conn.execute(
            "SELECT val FROM visits_meta WHERE key = 'total'"
        ).fetchone()
        total_val = int(row[0]) if row else 0
        rows = conn.execute(
            "SELECT day, count FROM visits_daily ORDER BY day ASC"
        ).fetchall()
        serie = tuple((str(d), int(c)) for d, c in rows)
        return total_val, serie
    except sqlite3.Error:
        return 0, ()
    finally:
        conn.close()


def _ler(db_path: Path, legacy_json: "Path | None") -> "tuple[int, tuple[tuple[str, int], ...]]":
    global _CACHE
    chave = _chave_banco(db_path)
    if chave is not None:
        cached = _CACHE
        if cached is not None and cached[0] == chave:
            return cached[1], cached[2]
        total_val, serie_val = _ler_sqlite(db_path)
        nova_chave = _chave_banco(db_path)
        if nova_chave is not None:
            _CACHE = (nova_chave, total_val, serie_val)
        return total_val, serie_val

    if legacy_json is not None and legacy_json.exists():
        st_leg = _stat_par(legacy_json)
        chave_leg = ("json", str(legacy_json.resolve()), st_leg) if st_leg else None
        cached = _CACHE
        if chave_leg is not None and cached is not None and cached[0] == chave_leg:
            return cached[1], cached[2]
        total_val, serie_val = _ler_legado_json(legacy_json)
        # Só guarda no cache se o JSON legado não foi movido para quarentena.
        if chave_leg is not None and _stat_par(legacy_json) == st_leg:
            _CACHE = (chave_leg, total_val, serie_val)
        return total_val, serie_val

    return 0, ()


def dia_local(ts: "float | None" = None) -> str:
    """Chave YYYY-MM-DD do dia no horário de Brasília.

    achado 2026-11-08: a série usava gmtime() (UTC) -- o "dia" virava
    às 21h de Brasília, quase 3h antes da meia-noite real do
    visitante, fazendo o contador "hoje" zerar cedo demais."""
    momento = time.time() if ts is None else ts
    return datetime.datetime.fromtimestamp(
        momento, tz=FUSO_BR).strftime("%Y-%m-%d")


def registrar(path: "Path | str | None" = None,
              now: "float | None" = None) -> int:
    """Soma 1 (total e no dia de hoje) em SQLite WAL (sem fsync por visita).
    Migra automaticamente `visitas.json` legado na primeira gravação."""
    global _CACHE
    db_path, legacy_json = _resolver_caminhos(path)
    hoje = dia_local(now)
    with _LOCK:
        conn = None
        try:
            conn = _conectar(db_path)
            _garantir_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            tem_total = conn.execute(
                "SELECT val FROM visits_meta WHERE key = 'total'"
            ).fetchone()
            if tem_total is None and legacy_json is not None and legacy_json.exists():
                leg_total, leg_serie = _ler_legado_json(legacy_json)
                if leg_total > 0 or leg_serie:
                    conn.execute(
                        "INSERT OR REPLACE INTO visits_meta (key, val) VALUES ('total', ?)",
                        (leg_total,),
                    )
                    conn.executemany(
                        "INSERT OR REPLACE INTO visits_daily (day, count) VALUES (?, ?)",
                        leg_serie,
                    )
            conn.execute(
                "INSERT INTO visits_meta (key, val) VALUES ('total', 1) "
                "ON CONFLICT(key) DO UPDATE SET val = val + 1"
            )
            conn.execute(
                "INSERT INTO visits_daily (day, count) VALUES (?, 1) "
                "ON CONFLICT(day) DO UPDATE SET count = count + 1",
                (hoje,),
            )
            conn.execute(
                "DELETE FROM visits_daily WHERE day NOT IN ("
                "SELECT day FROM visits_daily ORDER BY day DESC LIMIT ?)",
                (_DIAS_MANTIDOS,),
            )
            total_val = int(conn.execute(
                "SELECT val FROM visits_meta WHERE key = 'total'"
            ).fetchone()[0])
            rows = conn.execute(
                "SELECT day, count FROM visits_daily ORDER BY day ASC"
            ).fetchall()
            conn.execute("COMMIT")
            conn.close()
            conn = None
            serie_val = tuple((str(d), int(c)) for d, c in rows)
            nova_chave = _chave_banco(db_path)
            _CACHE = (nova_chave, total_val, serie_val) if nova_chave is not None else None
            return total_val
        except (sqlite3.Error, OSError):
            if conn is not None and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            return 0
        finally:
            if conn is not None:
                conn.close()


def total(path: "Path | str | None" = None) -> int:
    """Total atual, sem incrementar."""
    db_path, legacy_json = _resolver_caminhos(path)
    total_val, _serie = _ler(db_path, legacy_json)
    return total_val


def serie_por_dia(path: "Path | str | None" = None) -> list[tuple[str, int]]:
    """[(dia, contagem)] em ordem cronológica, mais antigo primeiro."""
    db_path, legacy_json = _resolver_caminhos(path)
    _total, serie = _ler(db_path, legacy_json)
    return list(serie)


def registrar_item_aberto(name: str, path: "Path | str | None" = None,
                          now: "float | None" = None) -> None:
    """Conta abertura anônima de uma página /item (sem cookie, IP ou usuário)."""
    nome = (name or "").strip()[:160]
    if not nome:
        return
    db_path, _ = _resolver_caminhos(path)
    hoje = dia_local(now)
    corte = dia_local((time.time() if now is None else now) - _DIAS_MANTIDOS * 86400)
    with _LOCK:
        conn = None
        try:
            conn = _conectar(db_path)
            _garantir_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO item_views (day, name, count) VALUES (?, ?, 1) "
                "ON CONFLICT(day, name) DO UPDATE SET count = count + 1",
                (hoje, nome),
            )
            conn.execute("DELETE FROM item_views WHERE day < ?", (corte,))
            conn.execute("COMMIT")
        except (sqlite3.Error, OSError):
            if conn is not None and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
        finally:
            if conn is not None:
                conn.close()


def itens_mais_abertos(dias: int = 7, limite: int = 10,
                       path: "Path | str | None" = None,
                       now: "float | None" = None) -> list[tuple[str, int]]:
    """Top [(nome, aberturas)] nos últimos `dias` dias."""
    db_path, _ = _resolver_caminhos(path)
    if not db_path.exists():
        return []
    momento = time.time() if now is None else now
    corte = dia_local(momento - max(1, int(dias) - 1) * 86400)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        rows = conn.execute(
            "SELECT name, SUM(count) AS total FROM item_views "
            "WHERE day >= ? GROUP BY name ORDER BY total DESC, name ASC LIMIT ?",
            (corte, int(limite)),
        ).fetchall()
        return [(str(n), int(c)) for n, c in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def registrar_retorno_7d(path: "Path | str | None" = None,
                         now: "float | None" = None) -> None:
    """Conta 1 retorno anônimo (visitante que voltou entre 1 e 7 dias depois)."""
    db_path, _ = _resolver_caminhos(path)
    hoje = dia_local(now)
    corte = dia_local((time.time() if now is None else now) - _DIAS_MANTIDOS * 86400)
    with _LOCK:
        conn = None
        try:
            conn = _conectar(db_path)
            _garantir_schema(conn)
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO returns_7d (day, count) VALUES (?, 1) "
                "ON CONFLICT(day) DO UPDATE SET count = count + 1",
                (hoje,),
            )
            conn.execute("DELETE FROM returns_7d WHERE day < ?", (corte,))
            conn.execute("COMMIT")
        except (sqlite3.Error, OSError):
            if conn is not None and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
        finally:
            if conn is not None:
                conn.close()


def retornos_7d(dias: int = 7, path: "Path | str | None" = None,
                now: "float | None" = None) -> int:
    """Total de retornos anônimos registrados nos últimos `dias` dias."""
    db_path, _ = _resolver_caminhos(path)
    if not db_path.exists():
        return 0
    momento = time.time() if now is None else now
    corte = dia_local(momento - max(1, int(dias) - 1) * 86400)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        row = conn.execute(
            "SELECT COALESCE(SUM(count), 0) FROM returns_7d WHERE day >= ?",
            (corte,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


# ── Pessoas únicas por mês (08/12) ───────────────────────────────────
# Pedido do usuário para a candidatura de afiliado do CSFloat, que exige
# "usuários ativos por mês" e não aceita visualizações. Sem cookie e sem
# guardar IP: cada visita vira um código HMAC(sal do mês, IP + navegador).
# O sal é aleatório, só existe no banco durante o mês e é apagado com os
# códigos na virada (ficam só as contagens). Com o sal apagado, não há como
# refazer o código a partir de um IP, nem ligar um mês ao outro.
_UNICOS_DIAS_GUARDADOS = 400
_ROBOS = re.compile(
    r"bot|crawl|spider|slurp|preview|monitor|uptime|curl|wget|python|httpx|"
    r"aiohttp|go-http|java/|okhttp|headless|lighthouse|pagespeed|"
    r"facebookexternalhit|whatsapp|telegram|discord|skype|embedly|scan|"
    r"archive|feed|check", re.I)


def eh_robo(user_agent: "str | None") -> bool:
    """Robô conhecido (ou sem navegador): fora da contagem de pessoas."""
    ua = (user_agent or "").strip()
    return not ua or "mozilla" not in ua.lower() or bool(_ROBOS.search(ua))


def _garantir_schema_unicos(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS unicos_sal ("
                 "mes TEXT PRIMARY KEY, sal BLOB NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS unicos_vistos ("
                 "mes TEXT NOT NULL, dia TEXT NOT NULL, codigo TEXT NOT NULL, "
                 "PRIMARY KEY (dia, codigo))")
    conn.execute("CREATE TABLE IF NOT EXISTS unicos_dia ("
                 "dia TEXT PRIMARY KEY, pessoas INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS unicos_mes ("
                 "mes TEXT PRIMARY KEY, pessoas INTEGER NOT NULL)")
    # Contagem com cookie (28/12), mais abaixo: mesmo sal, mesma virada.
    conn.execute("CREATE TABLE IF NOT EXISTS gente_vistos ("
                 "mes TEXT NOT NULL, dia TEXT NOT NULL, codigo TEXT NOT NULL, "
                 "voltou INTEGER NOT NULL, PRIMARY KEY (dia, codigo))")
    conn.execute("CREATE TABLE IF NOT EXISTS gente_dia (dia TEXT PRIMARY KEY, "
                 "pessoas INTEGER NOT NULL, voltaram INTEGER NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS gente_mes (mes TEXT PRIMARY KEY, "
                 "pessoas INTEGER NOT NULL, voltaram INTEGER NOT NULL)")


def _fechar_meses(conn: sqlite3.Connection, mes: str) -> None:
    """Guarda as contagens dos meses anteriores e apaga códigos e sais."""
    if conn.execute("SELECT 1 FROM unicos_sal WHERE mes < ? LIMIT 1",
                    (mes,)).fetchone() is None:
        return
    conn.execute(
        "INSERT OR REPLACE INTO unicos_dia (dia, pessoas) "
        "SELECT dia, COUNT(*) FROM unicos_vistos WHERE mes < ? GROUP BY dia", (mes,))
    conn.execute(
        "INSERT OR REPLACE INTO unicos_mes (mes, pessoas) "
        "SELECT mes, COUNT(DISTINCT codigo) FROM unicos_vistos WHERE mes < ? "
        "GROUP BY mes", (mes,))
    conn.execute(
        "INSERT OR REPLACE INTO gente_dia (dia, pessoas, voltaram) "
        "SELECT dia, COUNT(*), SUM(voltou) FROM gente_vistos WHERE mes < ? "
        "GROUP BY dia", (mes,))
    conn.execute(
        "INSERT OR REPLACE INTO gente_mes (mes, pessoas, voltaram) "
        "SELECT mes, COUNT(*), SUM(v) FROM (SELECT mes, codigo, MAX(voltou) v "
        "FROM gente_vistos WHERE mes < ? GROUP BY mes, codigo) GROUP BY mes", (mes,))
    conn.execute("DELETE FROM gente_vistos WHERE mes < ?", (mes,))
    conn.execute("DELETE FROM unicos_vistos WHERE mes < ?", (mes,))
    conn.execute("DELETE FROM unicos_sal WHERE mes < ?", (mes,))


def _sal_do_mes(conn: sqlite3.Connection, mes: str, corte: str) -> bytes:
    linha = conn.execute("SELECT sal FROM unicos_sal WHERE mes = ?", (mes,)).fetchone()
    if linha is not None:
        return bytes(linha[0])
    sal = os.urandom(32)
    conn.execute("INSERT INTO unicos_sal (mes, sal) VALUES (?, ?)", (mes, sal))
    conn.execute("DELETE FROM unicos_dia WHERE dia < ?", (corte,))
    conn.execute("DELETE FROM gente_dia WHERE dia < ?", (corte,))
    return sal


def registrar_unico(ip: "str | None", user_agent: "str | None",
                    path: "Path | str | None" = None,
                    now: "float | None" = None) -> bool:
    """Marca a pessoa (IP + navegador) como vista hoje. Devolve True se
    contou. Robô ou sem IP não conta. Falha de disco não derruba a página."""
    if not ip or eh_robo(user_agent):
        return False
    db_path, _ = _resolver_caminhos(path)
    dia = dia_local(now)
    mes = dia[:7]
    momento = time.time() if now is None else now
    corte = dia_local(momento - _UNICOS_DIAS_GUARDADOS * 86400)
    with _LOCK:
        conn = None
        try:
            conn = _conectar(db_path)
            _garantir_schema_unicos(conn)
            conn.execute("BEGIN IMMEDIATE")
            _fechar_meses(conn, mes)
            sal = _sal_do_mes(conn, mes, corte)
            codigo = hmac.new(sal, f"{ip}|{(user_agent or '')[:300]}".encode(),
                              hashlib.sha256).hexdigest()[:24]
            conn.execute("INSERT OR IGNORE INTO unicos_vistos (mes, dia, codigo) "
                          "VALUES (?, ?, ?)", (mes, dia, codigo))
            conn.execute("COMMIT")
            return True
        except (sqlite3.Error, OSError):
            if conn is not None and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            return False
        finally:
            if conn is not None:
                conn.close()


def pessoas_unicas(path: "Path | str | None" = None,
                   now: "float | None" = None, dias: int = 30) -> dict:
    """{mes_atual: {mes, pessoas}, meses: [(mes, pessoas)] fechados, mais
    novo primeiro, por_dia: [(dia, pessoas)] dos últimos `dias` dias}."""
    db_path, _ = _resolver_caminhos(path)
    mes = dia_local(now)[:7]
    vazio = {"mes_atual": {"mes": mes, "pessoas": 0}, "meses": [], "por_dia": []}
    if not db_path.exists():
        return vazio
    momento = time.time() if now is None else now
    corte = dia_local(momento - (max(1, int(dias)) - 1) * 86400)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        _garantir_schema_unicos(conn)
        atual = conn.execute("SELECT COUNT(DISTINCT codigo) FROM unicos_vistos "
                             "WHERE mes = ?", (mes,)).fetchone()[0]
        meses = conn.execute("SELECT mes, pessoas FROM unicos_mes WHERE mes < ? "
                             "ORDER BY mes DESC LIMIT 12", (mes,)).fetchall()
        vivos = conn.execute("SELECT dia, COUNT(*) FROM unicos_vistos WHERE dia >= ? "
                             "GROUP BY dia", (corte,)).fetchall()
        fechados = conn.execute("SELECT dia, pessoas FROM unicos_dia WHERE dia >= ?",
                                (corte,)).fetchall()
    except sqlite3.Error:
        return vazio
    finally:
        conn.close()
    por_dia = {str(d): int(c) for d, c in fechados}
    por_dia.update({str(d): int(c) for d, c in vivos})
    return {"mes_atual": {"mes": mes, "pessoas": int(atual or 0)},
            "meses": [(str(m), int(c)) for m, c in meses],
            "por_dia": sorted(por_dia.items())}


# Pessoas de verdade (28/12, pedido do usuário: "com cookie, o contador deve
# aparecer apenas para o admin"). `unicos_*` acima soma também o robô que se
# passa por navegador (27/12: 8.665 "pessoas" e 1.814 aberturas da home).
# Aqui só entra o navegador que ficou 10 s com a página à vista E rolou, tocou
# ou clicou (static/contagem.js). Um cookie próprio reconhece quem volta.
#
# Regra lida em 28/12: Guia Orientativo de Cookies da ANPD (medição de
# audiência cabe em legítimo interesse com dado agregado, sem cruzar com outra
# finalidade nem repassar; aviso na tela, prazo e forma de recusar) e ficha 16
# da CNIL (no máximo 13 meses). Por isso: o cookie não se liga à conta, o banco
# guarda só HMAC(sal do mês, código), apagado na virada do mês.
COOKIE_VISITA = "lodout_visita"
COOKIE_VISITA_S = 395 * 86400  # 13 meses, contados da 1ª visita (não renova)
VISITA_RECUSADA = "nao"
_VISITA = re.compile(r"([0-9a-f]{32})\.(\d{4}-\d{2}-\d{2})")


def nova_visita(now: "float | None" = None) -> str:
    """Valor do cookie: código aleatório + dia da 1ª visita."""
    return f"{os.urandom(16).hex()}.{dia_local(now)}"


def visita_valida(valor: "str | None") -> bool:
    return bool(_VISITA.fullmatch(valor or ""))


def registrar_pessoa(valor: "str | None", path: "Path | str | None" = None,
                     now: "float | None" = None) -> bool:
    """Marca o navegador do cookie como visto hoje (1x por dia)."""
    m = _VISITA.fullmatch(valor or "")
    if not m:
        return False
    db_path, _ = _resolver_caminhos(path)
    momento = time.time() if now is None else now
    dia = dia_local(now)
    mes = dia[:7]
    corte = dia_local(momento - _UNICOS_DIAS_GUARDADOS * 86400)
    with _LOCK:
        conn = None
        try:
            conn = _conectar(db_path)
            _garantir_schema_unicos(conn)
            conn.execute("BEGIN IMMEDIATE")
            _fechar_meses(conn, mes)
            sal = _sal_do_mes(conn, mes, corte)
            codigo = hmac.new(sal, b"visita|" + m.group(1).encode(),
                              hashlib.sha256).hexdigest()[:24]
            conn.execute("INSERT OR IGNORE INTO gente_vistos (mes, dia, codigo, voltou) "
                         "VALUES (?, ?, ?, ?)", (mes, dia, codigo, int(m.group(2) < dia)))
            conn.execute("COMMIT")
            return True
        except (sqlite3.Error, OSError):
            if conn is not None and conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            return False
        finally:
            if conn is not None:
                conn.close()


def pessoas_reais(path: "Path | str | None" = None,
                  now: "float | None" = None, dias: int = 30) -> dict:
    """{hoje, mes_atual: {mes, pessoas, voltaram}, meses: [(mes, pessoas,
    voltaram)], por_dia: [(dia, pessoas, voltaram)]}. Só o /admin lê."""
    db_path, _ = _resolver_caminhos(path)
    hoje = dia_local(now)
    mes = hoje[:7]
    fim = {"hoje": 0, "mes_atual": {"mes": mes, "pessoas": 0, "voltaram": 0},
           "meses": [], "por_dia": []}
    if not db_path.exists():
        return fim
    momento = time.time() if now is None else now
    corte = dia_local(momento - (max(1, int(dias)) - 1) * 86400)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    try:
        _garantir_schema_unicos(conn)
        n, v = conn.execute(
            "SELECT COUNT(*), SUM(v) FROM (SELECT MAX(voltou) v FROM gente_vistos "
            "WHERE mes = ? GROUP BY codigo)", (mes,)).fetchone()
        meses = conn.execute("SELECT mes, pessoas, voltaram FROM gente_mes WHERE mes < ? "
                             "ORDER BY mes DESC LIMIT 12", (mes,)).fetchall()
        por_dia = conn.execute(
            "SELECT dia, pessoas, voltaram FROM gente_dia WHERE dia >= ? UNION ALL "
            "SELECT dia, COUNT(*), SUM(voltou) FROM gente_vistos WHERE dia >= ? "
            "GROUP BY dia ORDER BY 1", (corte, corte)).fetchall()
    except sqlite3.Error:
        return fim
    finally:
        conn.close()
    fim["mes_atual"].update(pessoas=int(n or 0), voltaram=int(v or 0))
    fim["meses"], fim["por_dia"] = meses, por_dia
    fim["hoje"] = next((q for d, q, _v in por_dia if d == hoje), 0)
    return fim
