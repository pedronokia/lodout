"""Histórico da nota de cada item, para 90 dias e 1 ano (pedido 17/11).

O `rankings.json` guarda as últimas 150 fotos do ranking (~37 dias) e é
relido inteiro a cada página: não serve para um ano. Aqui cada foto vira
linhas (item, hora, nota, posição) num SQLite próprio:

- as fotos dos últimos `DIAS_COMPLETOS` ficam inteiras (4 por dia);
- mais velhas, fica a última foto de cada dia (a mesma hora para todos
  os itens, então ainda dá para remontar o Top 20 daquele dia);
- mais velhas que `DIAS_MAX`, apagadas.

`completo`: 1 nas fotos com TODOS os itens (gravadas pelo worker desde
17/11); 0 nas importadas do rankings.json, que só têm o Top 20. O
gráfico de um item usa só as completas (uma foto só do Top 20 mostraria
o item apenas nos dias em que ele estava lá); a comparação do Ranking
usa as duas.

Só o worker grava (a cada coleta completa, junto com `ranking.save_
snapshot`); as páginas só leem. Na primeira gravação, as fotos que já
estavam no `rankings.json` entram aqui (o histórico começa no dia em que
o site entrou no ar: não há como recuperar notas de antes).
"""
from __future__ import annotations

import datetime
import json
import logging
import sqlite3
import threading
import time
from pathlib import Path

from lodout import _paths

_logger = logging.getLogger(__name__)
_INIT_LOCK = threading.Lock()
_INICIALIZADOS: set[tuple[str, int, int]] = set()
_ULTIMO_DIARIO: "tuple[str, float] | None" = None
# Foto diária (22/12): em 22/12 às 07:52 UTC duas gravações falharam com
# "database is locked". O site roda 1 processo com 8 linhas e o gunicorn o
# recicla a cada ~3000 requisições; no processo novo a marca acima volta
# vazia e cada abertura da home ou de um item regravava as ~2.080 linhas
# ao mesmo tempo, e as que esperavam mais de 5 s falhavam. Agora: uma
# linha grava por vez (as outras seguem sem esperar), a foto que já está
# no banco não é regravada, e "banco ocupado" é repetido com espera curta.
_DIARIO_LOCK = threading.Lock()
_DIARIO_ESPERAS_S = (1.0, 3.0)
_FUSO_BR = datetime.timezone(datetime.timedelta(hours=-3))

DIAS_COMPLETOS = 35
DIAS_MAX = 400
_FUSO_BR_S = -3 * 3600  # dia de calendário de Brasília para a compactação


def _caminho() -> Path:
    return Path(_paths.DATA_DIR) / "notas_historico.sqlite3"


def _chave_arquivo(p: Path) -> "tuple[str, int, int] | None":
    try:
        st = p.stat()
    except OSError:
        return None
    if st.st_size == 0:
        return None
    return (str(p.resolve()), st.st_dev, st.st_ino)


def _conectar() -> sqlite3.Connection:
    p = _caminho()
    p.parent.mkdir(parents=True, exist_ok=True)
    chave = _chave_arquivo(p)
    conn = sqlite3.connect(str(p), timeout=5)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        if chave is None or chave not in _INICIALIZADOS:
            with _INIT_LOCK:
                chave = _chave_arquivo(p)
                if chave is None or chave not in _INICIALIZADOS:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("""CREATE TABLE IF NOT EXISTS pontos (
                        name TEXT NOT NULL, ts REAL NOT NULL, score INTEGER NOT NULL,
                        position INTEGER, completo INTEGER NOT NULL DEFAULT 1,
                        PRIMARY KEY (name, ts))""")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_pontos_ts ON pontos (ts)")
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS idx_pontos_completo_ts "
                        "ON pontos (completo, ts)")
                    conn.execute("""CREATE TABLE IF NOT EXISTS diario (
                        day TEXT NOT NULL, name TEXT NOT NULL,
                        price REAL, score INTEGER, motivos_json TEXT,
                        ts REAL, PRIMARY KEY (day, name))""")
                    conn.execute(
                        "CREATE INDEX IF NOT EXISTS idx_diario_name_day "
                        "ON diario (name, day)")
                    conn.commit()
                    nova_chave = _chave_arquivo(p)
                    if nova_chave is not None:
                        _INICIALIZADOS.add(nova_chave)
    except BaseException:
        conn.close()
        raise
    return conn


def _inserir(conn: sqlite3.Connection, snapshot: dict, completo: int = 1) -> int:
    ts = float(snapshot.get("ts") or 0)
    linhas = [(it["name"], ts, int(it.get("score") or 0), it.get("position"), completo)
              for it in snapshot.get("items") or [] if it.get("name")]
    conn.executemany("INSERT OR REPLACE INTO pontos (name, ts, score, position, completo) "
                     "VALUES (?, ?, ?, ?, ?)", linhas)
    return len(linhas)


def _importar_rankings_json(conn: sqlite3.Connection) -> int:
    from lodout import ranking
    n = 0
    for snap in ranking.load_snapshots():
        if isinstance(snap, dict) and snap.get("ts"):
            n += _inserir(conn, snap, completo=0)
    return n


def compactar(conn: sqlite3.Connection, agora: float) -> None:
    corte = agora - DIAS_COMPLETOS * 86400
    # Mantém, por dia de Brasília, só a última foto (a mesma hora para
    # todos os itens daquele dia).
    conn.execute("""
        DELETE FROM pontos WHERE ts < :corte AND ts NOT IN (
            SELECT MAX(ts) FROM pontos WHERE ts < :corte
            GROUP BY CAST((ts + :fuso) / 86400 AS INTEGER))""",
                 {"corte": corte, "fuso": _FUSO_BR_S})
    conn.execute("DELETE FROM pontos WHERE ts < ?", (agora - DIAS_MAX * 86400,))


_CACHE_RANKING: dict = {}
_CACHE_RANKING_MAX = 16
_CACHE_LOCK = threading.Lock()


def limpar_cache() -> None:
    global _ULTIMO_DIARIO
    _ULTIMO_DIARIO = None
    """Limpa o cache em memória do ranking consistente (usado em gravações/testes)."""
    with _CACHE_LOCK:
        _CACHE_RANKING.clear()


def _identidade_banco() -> "tuple | None":
    """Identidade do SQLite + WAL para invalidar o cache assim que o worker gravar."""
    p = _caminho()
    try:
        st = p.stat()
    except OSError:
        return None
    wal = p.with_name(p.name + "-wal")
    try:
        wst = wal.stat()
        wal_sig = (wst.st_mtime_ns, wst.st_size)
    except OSError:
        wal_sig = (0, 0)
    return (str(p.resolve()), st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size, wal_sig)


def gravar_snapshot(snapshot: dict, agora: "float | None" = None) -> None:
    """Worker: grava uma foto do ranking (e, na primeira vez, as do
    rankings.json). Nunca derruba a coleta: erro vira aviso no log."""
    agora = time.time() if agora is None else agora
    try:
        novo = not _caminho().exists()
        conn = _conectar()
        try:
            with conn:
                if novo or not conn.execute("SELECT 1 FROM pontos LIMIT 1").fetchone():
                    _importar_rankings_json(conn)
                _inserir(conn, snapshot)
                compactar(conn, agora)
        finally:
            conn.close()
        limpar_cache()
    except Exception:
        _logger.warning("histórico da nota: gravação falhou", exc_info=True)


def _garantir_importado() -> None:
    """Antes da 1ª coleta depois do deploy, o banco não existe: a página
    cria e copia as fotos do rankings.json (idempotente)."""
    if _caminho().exists():
        return
    try:
        conn = _conectar()
        try:
            with conn:
                _importar_rankings_json(conn)
        finally:
            conn.close()
        limpar_cache()
    except Exception:
        _logger.warning("histórico da nota: importação falhou", exc_info=True)


def _ler(sql: str, args: tuple) -> list:
    _garantir_importado()
    if not _caminho().exists():
        return []
    try:
        conn = _conectar()
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:
        _logger.warning("histórico da nota: leitura falhou", exc_info=True)
        return []


def serie(name: str, dias: float, agora: "float | None" = None) -> "list[dict]":
    """[{ts, score}] do item nos últimos `dias`, do mais antigo ao mais novo."""
    agora = time.time() if agora is None else agora
    return [{"ts": ts, "score": score} for ts, score in _ler(
        "SELECT ts, score FROM pontos WHERE name = ? AND ts >= ? AND completo = 1 ORDER BY ts",
        (name, agora - dias * 86400))]


def primeiro_ts_completo() -> "float | None":
    """Desde quando há nota de todos os itens (início do gráfico do item)."""
    linha = _ler("SELECT MIN(ts) FROM pontos WHERE completo = 1", ())
    return linha[0][0] if linha and linha[0][0] else None


def snapshot_ate(ts_alvo: float) -> "dict | None":
    """A foto mais recente até `ts_alvo`, no formato do rankings.json
    ({ts, items: [{name, score, position}]}). None se não há tão antiga."""
    linha = _ler("SELECT MAX(ts) FROM pontos WHERE ts <= ?", (ts_alvo,))
    ts = linha[0][0] if linha else None
    if not ts:
        return None
    itens = _ler("SELECT name, score, position FROM pontos WHERE ts = ? "
                 "ORDER BY position", (ts,))
    return {"ts": ts, "items": [{"name": n, "score": s, "position": p}
                                for n, s, p in itens]}


def fotos_diarias(ate_ts: float) -> "list[tuple[str, float, int]]":
    """(name, ts, nota) da última foto completa de cada dia de Brasília,
    até `ate_ts`. Uma por item por dia: é o que sobra depois da
    compactação, e evita contar 4x o mesmo dia no teste "para a frente"
    (backtest_diario.teste_para_frente)."""
    return [(n, ts, s) for n, ts, s in _ler("""
        SELECT name, ts, score FROM pontos WHERE completo = 1 AND ts <= :ate
          AND ts IN (SELECT MAX(ts) FROM pontos WHERE completo = 1 AND ts <= :ate
                     GROUP BY CAST((ts + :fuso) / 86400 AS INTEGER))""",
        {"ate": ate_ts, "fuso": _FUSO_BR_S})]


# ── Ranking "os melhores de forma consistente" (pedido 17/11) ─────────
# Quem quer comprar procura o que SE MANTÉM bem avaliado, não o que bateu
# 100 numa coleta (parte da nota vem de retratos do livro de ofertas, que
# oscilam muito). O /ranking ordena pela nota média no período.
MIN_DIAS_COMPLETOS = 7     # com menos histórico completo que isso, usa a presença no Top 20
MIN_PRESENCA = 0.5         # item precisa aparecer em metade dos dias do período


def _copiar_ranking(res: dict) -> dict:
    return {**res, "itens": [dict(i) for i in res["itens"]]}


def _fotos_da_reserva(conn, desde: float) -> "tuple[list[float], list[float]]":
    """Horas das fotos do período que ficam fora da média: (pela reserva
    inteira, sem a fila de encomendas; pela reserva por item, 10% ou mais dos
    itens completados). Mesmas marcas do teste para a frente (folga de 15
    min). Até 31/12 só a primeira saía, e a média misturava as duas réguas.
    Ler a marca não pode derrubar o ranking: sem ela, nada é excluído."""
    try:
        from lodout.public_site import reserva
        inteira, por_item = reserva.tempos(), reserva.tempos(por_item=True)
    except Exception:  # pragma: no cover - leitura defensiva
        _logger.warning("histórico da nota: marcas da reserva ilegíveis", exc_info=True)
        return [], []
    if not inteira and not por_item:
        return [], []
    tss = [r[0] for r in conn.execute(
        "SELECT DISTINCT ts FROM pontos WHERE ts >= ?", (desde,)).fetchall()]
    sem_fila = [t for t in tss if reserva.foi_reserva(t, inteira)]
    fora = set(sem_fila)
    return sem_fila, [t for t in tss if t not in fora and reserva.foi_reserva(t, por_item)]


def _completados_na_media(conn, desde: float, fora: "list[float]") -> "list[int]":
    """Quantos itens a reserva completou em cada coleta que ENTRA na média
    (31/12): menos de 10%, sem marca de régua, mas declarado na página."""
    try:
        from lodout.public_site import reserva
        lista = reserva.completados()
    except Exception:  # pragma: no cover - leitura defensiva
        return []
    if not lista:
        return []
    fora_set = set(fora)
    tss = [r[0] for r in conn.execute(
        "SELECT DISTINCT ts FROM pontos WHERE completo = 1 AND ts >= ?", (desde,)).fetchall()
        if r[0] not in fora_set]
    return sorted(n for ts, n, _alvos in lista if reserva.foi_reserva(ts, tss))


def ranking_consistente(dias: float, agora: "float | None" = None, top: int = 20) -> dict:
    """{"modo": "media"|"presenca"|None, "itens": [...], "coletas": n,
    "desde": ts}. Cada item: name, valor (nota média, ou % das coletas no
    Top 20), media, presenca_pct, dias_no_top.

    "media": quando há pelo menos `MIN_DIAS_COMPLETOS` dias de fotos com
    todos os itens; média diária das notas no período (cada dia de
    Brasília tem o mesmo peso, mesmo com 4 coletas nos últimos 35 dias e
    1 foto/dia nos dias compactados), só para quem aparece em pelo menos
    `MIN_PRESENCA` dos dias com coleta. "presenca": antes disso, % das
    coletas do período em que o item esteve no Top 20 (dado que existe
    desde o lançamento), desempate pela média da nota nessas vezes.

    20/12 (pedido do usuário): no modo "media", as fotos tiradas pela
    reserva ficam FORA da média, da contagem de coletas e dos dias com
    coleta -- a nota delas sai sem a fila de encomendas e as vendas do
    dia e não se compara com a das outras. `dias_reserva` diz quantos
    dias do período tiveram foto da reserva e `fotos_reserva` quantas
    fotos saíram; quem fica com presença de menos (abaixo de
    `MIN_PRESENCA` dos dias que sobraram) sai da lista, sem número
    inventado. Nada é apagado do banco.

    31/12 (pedido do usuário): as fotos em que a reserva por item completou
    10% ou mais dos itens saem do mesmo jeito (`fotos_por_item`)."""
    usar_cache = agora is None
    agora_ts = time.time() if agora is None else agora
    _garantir_importado()
    chave_cache = None
    if usar_cache:
        ident = _identidade_banco()
        if ident is not None:
            chave_cache = (ident, float(dias), int(top), int(agora_ts // 300))
            with _CACHE_LOCK:
                cached = _CACHE_RANKING.get(chave_cache)
            if cached is not None:
                return _copiar_ranking(cached)

    desde = agora_ts - dias * 86400
    fuso = _FUSO_BR_S
    if not _caminho().exists():
        return {"modo": None, "itens": [], "coletas": 0, "desde": desde}

    # Uma única conexão para todas as consultas do ranking (antes abria e
    # fechava o SQLite 4–5 vezes por visita ao /ranking).
    try:
        conn = _conectar()
        try:
            row_inicio = conn.execute(
                "SELECT MIN(ts) FROM pontos WHERE completo = 1").fetchone()
            inicio_completo = row_inicio[0] if row_inicio and row_inicio[0] else None
            dias_completos = (agora_ts - inicio_completo) / 86400 if inicio_completo else 0
            if dias_completos >= MIN_DIAS_COMPLETOS:
                desde_media = max(desde, inicio_completo)
                # Fotos da reserva fora da conta (20/12). Tabela temporária
                # em vez de "NOT IN (?, ?, ...)": o período de 1 ano pode
                # juntar centenas de fotos.
                reserva_ts, por_item_ts = _fotos_da_reserva(conn, desde_media)
                conn.execute("CREATE TEMP TABLE IF NOT EXISTS fora_da_media (ts REAL PRIMARY KEY)")
                conn.execute("DELETE FROM fora_da_media")
                conn.executemany("INSERT OR IGNORE INTO fora_da_media (ts) VALUES (?)",
                                 [(t,) for t in reserva_ts + por_item_ts])
                sem_reserva = "ts NOT IN (SELECT ts FROM fora_da_media)"
                dias_reserva = len({int((t + fuso) // 86400) for t in reserva_ts})
                dias_top = {n: d for n, d in conn.execute(
                    "SELECT name, COUNT(DISTINCT CAST((ts + ?) / 86400 AS INTEGER)) FROM pontos "
                    f"WHERE ts >= ? AND position <= 20 AND {sem_reserva} GROUP BY name",
                    (fuso, desde_media)).fetchall()}
                coletas = (conn.execute(
                    "SELECT COUNT(DISTINCT ts) FROM pontos WHERE completo = 1 AND ts >= ? "
                    f"AND {sem_reserva}",
                    (desde_media,)).fetchone() or (0,))[0]
                dias_com_coleta = (conn.execute(
                    "SELECT COUNT(DISTINCT CAST((ts + ?) / 86400 AS INTEGER)) FROM pontos "
                    f"WHERE completo = 1 AND ts >= ? AND {sem_reserva}",
                    (fuso, desde_media)).fetchone() or (0,))[0]
                linhas = conn.execute(f"""
                    SELECT name, AVG(media_dia), COUNT(*) FROM (
                        SELECT name,
                               CAST((ts + ?) / 86400 AS INTEGER) AS dia,
                               AVG(score) AS media_dia
                        FROM pontos
                        WHERE completo = 1 AND ts >= ? AND {sem_reserva}
                        GROUP BY name, dia
                    )
                    GROUP BY name""", (fuso, desde_media)).fetchall()
                itens = [{"name": n, "valor": round(m, 1), "media": round(m, 1),
                          "presenca_pct": round(100 * d / dias_com_coleta) if dias_com_coleta else 0,
                          "dias_no_top": dias_top.get(n, 0)}
                         for n, m, d in linhas
                         if dias_com_coleta and d >= MIN_PRESENCA * dias_com_coleta]
                itens.sort(key=lambda i: (-i["media"], -i["dias_no_top"], i["name"]))
                resultado = {"modo": "media", "itens": itens[:top],
                             "coletas": coletas, "desde": desde_media,
                             "dias_reserva": dias_reserva,
                             "fotos_reserva": len(reserva_ts),
                             "fotos_por_item": len(por_item_ts),
                             "completados_na_media": _completados_na_media(
                                 conn, desde_media, reserva_ts + por_item_ts)}
            else:
                dias_top = {n: d for n, d in conn.execute(
                    "SELECT name, COUNT(DISTINCT CAST((ts + ?) / 86400 AS INTEGER)) FROM pontos "
                    "WHERE ts >= ? AND position <= 20 GROUP BY name",
                    (fuso, desde)).fetchall()}
                coletas = (conn.execute(
                    "SELECT COUNT(DISTINCT ts) FROM pontos WHERE ts >= ?",
                    (desde,)).fetchone() or (0,))[0]
                linhas = conn.execute(
                    "SELECT name, COUNT(DISTINCT ts), AVG(score) FROM pontos "
                    "WHERE ts >= ? AND position <= 20 GROUP BY name",
                    (desde,)).fetchall()
                if not coletas or not linhas:
                    resultado = {"modo": None, "itens": [], "coletas": coletas, "desde": desde}
                else:
                    itens = [{"name": n, "valor": round(100 * c / coletas), "media": round(m, 1),
                              "presenca_pct": round(100 * c / coletas),
                              "dias_no_top": dias_top.get(n, 0)}
                             for n, c, m in linhas]
                    itens.sort(key=lambda i: (-i["presenca_pct"], -i["media"], i["name"]))
                    primeiro = (conn.execute(
                        "SELECT MIN(ts) FROM pontos WHERE ts >= ?",
                        (desde,)).fetchone() or (None,))[0]
                    resultado = {"modo": "presenca", "itens": itens[:top],
                                 "coletas": coletas, "desde": primeiro or desde}
        finally:
            conn.close()
    except sqlite3.Error:
        _logger.warning("histórico da nota: leitura do ranking falhou", exc_info=True)
        return {"modo": None, "itens": [], "coletas": 0, "desde": desde}

    if chave_cache is not None:
        with _CACHE_LOCK:
            if len(_CACHE_RANKING) >= _CACHE_RANKING_MAX:
                _CACHE_RANKING.clear()
            _CACHE_RANKING[chave_cache] = _copiar_ranking(resultado)
    return resultado


def _dia_br(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, tz=_FUSO_BR).strftime("%Y-%m-%d")


def _compactar_motivos(item: dict) -> str:
    """Serializa os motivos do dia (breakdown ou reasons) em JSON enxuto."""
    bd = item.get("breakdown")
    if isinstance(bd, list) and bd:
        lista = []
        for b in bd[:10]:
            if not isinstance(b, dict):
                continue
            lista.append({
                "factor": b.get("factor") or "",
                "delta": b.get("delta"),
                "label": str(b.get("label") or "")[:140],
            })
        return json.dumps(lista, ensure_ascii=False, separators=(",", ":"))
    reasons = item.get("reasons")
    if isinstance(reasons, list) and reasons:
        return json.dumps([str(r)[:140] for r in reasons[:6]],
                          ensure_ascii=False, separators=(",", ":"))
    return "[]"


def registrar_snapshot_diario(scan: "dict | None") -> int:
    """Guarda 1 ponto por dia por item com preço (R$), nota e motivos do dia.

    Idempotente por timestamp do scan: grava no máximo 1 vez por coleta nova
    (evita escrita repetida a cada requisição de página). Não depende de
    reiniciar o worker: roda de forma transparente quando o site lê um scan."""
    global _ULTIMO_DIARIO
    if not isinstance(scan, dict):
        return 0
    try:
        ts = float(scan.get("ts") or 0)
    except (TypeError, ValueError):
        return 0
    results = scan.get("results") or []
    if ts <= 0 or not results:
        return 0
    chave_mem = (str(_caminho()), ts)
    if _ULTIMO_DIARIO == chave_mem:
        return 0

    dia = _dia_br(ts)
    corte_dia = _dia_br(ts - DIAS_MAX * 86400)
    linhas = []
    for r in results:
        if not isinstance(r, dict):
            continue
        nome = r.get("name")
        if not nome:
            continue
        preco = r.get("price")
        try:
            preco_val = float(preco) if preco is not None else None
        except (TypeError, ValueError):
            preco_val = None
        nota = r.get("score")
        try:
            nota_val = int(nota) if nota is not None else None
        except (TypeError, ValueError):
            nota_val = None
        linhas.append((dia, str(nome), preco_val, nota_val, _compactar_motivos(r), ts))
    if not linhas:
        return 0

    # Só uma linha grava por vez; a outra segue sem esperar (a que grava
    # marca a foto como feita, e se falhar a próxima visita tenta de novo).
    if not _DIARIO_LOCK.acquire(blocking=False):
        return 0
    try:
        if _ULTIMO_DIARIO == chave_mem:
            return 0
        tentativas = len(_DIARIO_ESPERAS_S) + 1
        for tentativa in range(tentativas):
            try:
                conn = _conectar()
                try:
                    # Processo novo depois de reciclar: a foto desta coleta já
                    # está no banco, então só marca (sem regravar 2 mil linhas).
                    ja = conn.execute(
                        "SELECT COUNT(*) FROM diario WHERE day = ? AND ts = ?",
                        (dia, ts)).fetchone()[0]
                    if ja >= len(linhas):
                        _ULTIMO_DIARIO = chave_mem
                        return 0
                    with conn:
                        conn.executemany(
                            "INSERT OR REPLACE INTO diario "
                            "(day, name, price, score, motivos_json, ts) "
                            "VALUES (?, ?, ?, ?, ?, ?)",
                            linhas,
                        )
                        conn.execute("DELETE FROM diario WHERE day < ?", (corte_dia,))
                finally:
                    conn.close()
                _ULTIMO_DIARIO = chave_mem
                return len(linhas)
            except sqlite3.OperationalError as e:
                ocupado = "locked" in str(e) or "busy" in str(e)
                if not ocupado or tentativa == tentativas - 1:
                    _logger.warning("histórico diário: falha ao gravar snapshot "
                                    "(tentativa %d de %d)", tentativa + 1, tentativas,
                                    exc_info=True)
                    return 0
                _logger.info("histórico diário: banco ocupado, nova tentativa em %.0f s",
                             _DIARIO_ESPERAS_S[tentativa])
                time.sleep(_DIARIO_ESPERAS_S[tentativa])
            except sqlite3.Error:
                _logger.warning("histórico diário: falha ao gravar snapshot", exc_info=True)
                return 0
        return 0
    finally:
        _DIARIO_LOCK.release()


def historico_combinado(name: str, dias: int = 30,
                        price_hist: "list[dict] | None" = None,
                        agora: "float | None" = None) -> list[dict]:
    """Une preço real (item_history.json + diario) e nota real (pontos + diario)
    no mesmo eixo de datas (1 ponto por dia de Brasília, só dados reais).

    Retorna lista ordenada por `day`:
    [{"day": "YYYY-MM-DD", "label": "DD/MM", "ts": float,
      "price": float|None, "score": int|None, "motivos": list|None}]
    """
    agora_ts = time.time() if agora is None else float(agora)
    dias_n = max(1, int(dias))
    desde_ts = agora_ts - dias_n * 86400
    desde_dia = _dia_br(desde_ts)
    por_dia: dict[str, dict] = {}

    def _slot(dia_str: str) -> dict:
        s = por_dia.get(dia_str)
        if s is None:
            dt = datetime.date.fromisoformat(dia_str)
            s = {
                "day": dia_str,
                "label": dt.strftime("%d/%m"),
                "ts": 0.0,
                "price": None,
                "score": None,
                "motivos": None,
                "_p_ts": -1.0,
                "_s_ts": -1.0,
            }
            por_dia[dia_str] = s
        return s

    # 1) Histórico de preço (item_history.json)
    for p in (price_hist or []):
        if not isinstance(p, dict):
            continue
        try:
            p_ts = float(p.get("ts") or 0)
            p_val = float(p["price"]) if p.get("price") is not None else None
        except (TypeError, ValueError, KeyError):
            continue
        if p_ts < desde_ts or p_val is None or p_val <= 0:
            continue
        dia_str = _dia_br(p_ts)
        s = _slot(dia_str)
        if p_ts >= s["_p_ts"]:
            s["price"] = p_val
            s["_p_ts"] = p_ts
            s["ts"] = max(s["ts"], p_ts)

    # 2) Histórico de nota (pontos completos) e snapshot diário consolidado
    if _caminho().exists():
        try:
            conn = _conectar()
            try:
                rows_p = conn.execute(
                    "SELECT ts, score FROM pontos "
                    "WHERE name = ? AND completo = 1 AND ts >= ? ORDER BY ts ASC",
                    (name, desde_ts),
                ).fetchall()
                for row_ts, row_score in rows_p:
                    r_ts = float(row_ts)
                    dia_str = _dia_br(r_ts)
                    s = _slot(dia_str)
                    if r_ts >= s["_s_ts"]:
                        s["score"] = int(row_score)
                        s["_s_ts"] = r_ts
                        s["ts"] = max(s["ts"], r_ts)

                rows_d = conn.execute(
                    "SELECT day, price, score, motivos_json, ts FROM diario "
                    "WHERE name = ? AND day >= ? ORDER BY day ASC",
                    (name, desde_dia),
                ).fetchall()
                for dia_str, d_price, d_score, d_motivos, d_ts in rows_d:
                    r_ts = float(d_ts or 0)
                    s = _slot(str(dia_str))
                    if d_price is not None and float(d_price) > 0 and r_ts >= s["_p_ts"]:
                        s["price"] = float(d_price)
                        s["_p_ts"] = r_ts
                    if d_score is not None and r_ts >= s["_s_ts"]:
                        s["score"] = int(d_score)
                        s["_s_ts"] = r_ts
                    if d_motivos:
                        try:
                            s["motivos"] = json.loads(d_motivos)
                        except ValueError:
                            pass
                    s["ts"] = max(s["ts"], r_ts)
            finally:
                conn.close()
        except sqlite3.Error:
            _logger.warning("histórico combinado: leitura falhou", exc_info=True)

    saida = []
    for dia_str in sorted(por_dia.keys()):
        s = por_dia[dia_str]
        if s["price"] is None and s["score"] is None:
            continue
        saida.append({
            "day": s["day"],
            "label": s["label"],
            "ts": s["ts"],
            "price": s["price"],
            "score": s["score"],
            # Hora da coleta que deu a nota do dia (20/12): a página do item
            # usa para marcar os dias tirados pela reserva.
            "score_ts": s["_s_ts"] if s["_s_ts"] >= 0 else None,
            "motivos": s["motivos"],
        })
    return saida
