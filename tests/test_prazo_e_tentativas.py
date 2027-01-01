"""Worker que se religa quando trava e o histórico das tentativas (01/01/2027)."""
from __future__ import annotations

import time

import pytest

from lodout import _paths, fonte_steamdata as sd, scan_store, tentativas
from lodout.public_site import prazo_worker as pw, worker


@pytest.fixture(autouse=True)
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "ciclos.json")
    monkeypatch.setattr(pw, "_atual", None)
    monkeypatch.setattr(pw, "_desistiu", False)
    return tmp_path


def test_etapa_no_prazo_nao_derruba():
    saidas = []
    assert pw.conferir(saidas.append) is False  # esperando: sem etapa, sem prazo
    with pw.etapa("coleta", 90):
        assert pw.conferir(saidas.append) is False
    assert not saidas and not tentativas.ler()


def test_etapa_travada_sai_para_o_docker_religar():
    saidas = []
    with pw.etapa("coleta", -1):
        assert pw.conferir(saidas.append) is True
    assert saidas == [1]
    assert [(t["oque"], t["ok"], t["etapa"]) for t in tentativas.ler()] == [("travou", True, "coleta")]
    assert pw.conferir(saidas.append) is False  # a etapa acabou


def test_desiste_de_religar_quando_trava_sempre():
    for _ in range(3):
        tentativas.registrar("travou", True, etapa="coleta")
    saidas = []
    with pw.etapa("coleta", -1):
        assert pw.conferir(saidas.append) is False
        assert pw.conferir(saidas.append) is False  # e anota uma vez só
    assert not saidas
    assert [t["ok"] for t in tentativas.ler()] == [True, True, True, False]


def test_etapa_de_dentro_devolve_o_prazo_da_de_fora():
    with pw.etapa("fora", 90):
        with pw.etapa("dentro", 1):
            assert pw._atual[0] == "dentro"
        assert pw._atual[0] == "fora"
    with pytest.raises(ValueError):
        with pw.etapa("quebra", 1):
            raise ValueError
    assert pw._atual is None


def test_o_processo_travado_sai_de_verdade(tmp_path):
    """Sem falso: um processo preso num `sleep` sai com código 1."""
    import subprocess
    import sys
    codigo = ("import time, pathlib\n"
              "from lodout import _paths\n"
              f"_paths.DATA_DIR = pathlib.Path({str(tmp_path)!r})\n"
              "from lodout.public_site import prazo_worker as p\n"
              "p._CONFERE_S = 0.1\n"
              "p.ligar()\n"
              "with p.etapa('coleta', 0.005): time.sleep(30)\n")
    inicio = time.monotonic()
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, timeout=25)
    assert r.returncode == 1 and time.monotonic() - inicio < 20, r.stderr[-500:]
    assert tentativas.ler()[-1]["etapa"] == "coleta"


def test_pela_steam_nao_ha_prazo(monkeypatch):
    monkeypatch.setattr(worker, "_fonte_externa", lambda: None)
    with worker._com_prazo("coleta", 1):
        assert pw._atual is None
    monkeypatch.setattr(worker, "_fonte_externa", lambda: "csmarket")
    with worker._com_prazo("coleta", 1):
        assert pw._atual[0] == "coleta"


def test_coleta_vai_para_o_historico_mesmo_quando_quebra(monkeypatch):
    def boa():
        scan_store.registrar_ciclo(40, 5.0, alvos=40, extras={"do_dia": 39})
        return [1]
    monkeypatch.setattr(worker, "run_once", boa)
    assert worker._coletar() is True
    monkeypatch.setattr(worker, "run_once", lambda: 1 / 0)
    monkeypatch.setattr(worker.time, "time", lambda t=time.time() + 60: t)
    assert worker._coletar() is False
    a, b = tentativas.ler()
    assert (a["oque"], a["ok"], a["resultado"], a["contas"]["novos"]) == ("coleta", True, "ok", 39)
    assert (b["ok"], b["resultado"], b["erro"], b["contas"]) == (False, "falha", "ZeroDivisionError", None)


def test_segunda_fonte_que_falha_diz_o_motivo(monkeypatch):
    def cai(*a, **k):
        raise sd.httpx.ConnectTimeout("https://segredo?key=abc")
    monkeypatch.setattr(sd, "_stream", cai)
    monkeypatch.setenv("LODOUT_STEAMDATA_KEY", "abc")
    assert sd._baixar({"A"}, time.time(), {}) is None
    t = tentativas.ler()[-1]
    assert (t["oque"], t["ok"], t["motivo"], t["no_mes"]) == ("segunda", False, "ConnectTimeout", 1)
    assert "abc" not in str(t)


def test_historico_tem_teto_e_falha_ao_gravar_nao_derruba(monkeypatch):
    monkeypatch.setattr(tentativas, "_MAX", 5)
    for i in range(8):
        tentativas.registrar("x", True, i=i)
    assert [t["i"] for t in tentativas.ler()] == [3, 4, 5, 6, 7]
    monkeypatch.setattr(_paths, "atomic_write_text", lambda *a: 1 / 0)
    tentativas.registrar("x", True)
