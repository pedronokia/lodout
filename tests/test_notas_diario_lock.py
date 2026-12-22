"""Foto diária das notas (22/12): "database is locked" não perde a foto,
não duplica linha e não regrava 2 mil linhas a cada processo novo."""
import sqlite3
import threading
import time

import pytest

from lodout.public_site import notas_historico as nh


@pytest.fixture(autouse=True)
def _isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(nh._paths, "DATA_DIR", tmp_path)
    nh.limpar_cache()
    yield
    nh.limpar_cache()


def _scan(n=50, ts=None):
    return {"ts": ts or time.time(), "results": [
        {"name": f"Item {i}", "price": 1.0 + i, "score": 40 + i % 50, "breakdown": []}
        for i in range(n)]}


def _linhas(dia=None):
    c = sqlite3.connect(str(nh._caminho()))
    try:
        if dia:
            return c.execute("SELECT COUNT(*), COUNT(DISTINCT name) FROM diario WHERE day = ?",
                             (dia,)).fetchone()
        return c.execute("SELECT COUNT(*), COUNT(DISTINCT day || name) FROM diario").fetchone()
    finally:
        c.close()


def test_banco_ocupado_repete_e_grava_a_foto_sem_duplicar(monkeypatch):
    s = _scan()
    nh.registrar_snapshot_diario(_scan(ts=s["ts"] - 3 * 86400))  # cria o banco
    esperas = []
    monkeypatch.setattr(nh.time, "sleep", esperas.append)
    real = nh._conectar
    falhas = {"n": 2}

    def conectar_ocupado():
        if falhas["n"]:
            falhas["n"] -= 1
            raise sqlite3.OperationalError("database is locked")
        return real()
    monkeypatch.setattr(nh, "_conectar", conectar_ocupado)
    assert nh.registrar_snapshot_diario(s) == 50
    assert esperas == list(nh._DIARIO_ESPERAS_S)
    total, distintos = _linhas()
    assert total == distintos == 100  # 2 dias x 50, sem linha repetida


def test_lock_real_de_outra_conexao_e_esperado(monkeypatch):
    nh.registrar_snapshot_diario(_scan(ts=time.time() - 3 * 86400))
    monkeypatch.setattr(nh, "_DIARIO_ESPERAS_S", (0.2, 0.5))
    outra = sqlite3.connect(str(nh._caminho()), timeout=1, isolation_level=None,
                            check_same_thread=False)
    outra.execute("BEGIN IMMEDIATE")  # segura a escrita, como o worker
    threading.Timer(1.0, lambda: outra.execute("COMMIT")).start()
    s = _scan()
    assert nh.registrar_snapshot_diario(s) == 50
    outra.close()
    assert _linhas(nh._dia_br(s["ts"])) == (50, 50)


def test_ocupado_o_tempo_todo_nao_marca_e_a_proxima_visita_grava(monkeypatch, caplog):
    monkeypatch.setattr(nh.time, "sleep", lambda s: None)
    real = nh._conectar
    monkeypatch.setattr(nh, "_conectar", lambda: (_ for _ in ()).throw(
        sqlite3.OperationalError("database is locked")))
    s = _scan()
    assert nh.registrar_snapshot_diario(s) == 0
    assert "tentativa 3 de 3" in caplog.text
    monkeypatch.setattr(nh, "_conectar", real)
    assert nh.registrar_snapshot_diario(s) == 50


def test_processo_novo_nao_regrava_a_foto_ja_gravada():
    s = _scan()
    assert nh.registrar_snapshot_diario(s) == 50
    c = sqlite3.connect(str(nh._caminho()))
    c.execute("UPDATE diario SET price = 999 WHERE name = 'Item 0'")
    c.commit()
    c.close()
    nh.limpar_cache()  # como o gunicorn reciclando o processo
    assert nh.registrar_snapshot_diario(s) == 0
    c = sqlite3.connect(str(nh._caminho()))
    assert c.execute("SELECT price FROM diario WHERE name = 'Item 0'").fetchone()[0] == 999
    c.close()


def test_visitas_ao_mesmo_tempo_gravam_uma_vez():
    s = _scan(n=500)
    nh.registrar_snapshot_diario(_scan(ts=s["ts"] - 3 * 86400))
    nh.limpar_cache()
    res, barreira = [], threading.Barrier(6)

    def visita():
        barreira.wait()
        res.append(nh.registrar_snapshot_diario(s))
    ts = [threading.Thread(target=visita) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(res).count(500) == 1 and res.count(0) == 5
    assert _linhas(nh._dia_br(s["ts"])) == (500, 500)
