"""Cálculo da madrugada em pedaços (01/01/2027): cabe na cota da VM."""
import time

import pytest

from lodout.public_site import backtest_diario as b


def _conta(n):
    total = 0
    for i in range(n):
        total = (total * 31 + i) % 1_000_003
    return total


def _gastar(cpu_s):
    fim = time.process_time() + cpu_s
    while time.process_time() < fim:
        _conta(2000)


def test_pausas_seguram_o_processador_sem_mudar_a_conta():
    livre = _conta(3_000_000)
    desligar = b.ligar_pausas(0.25)
    try:
        cpu, rel = time.process_time(), time.monotonic()
        com_pausas = _conta(3_000_000)
        _gastar(0.4)
        cpu, rel = time.process_time() - cpu, time.monotonic() - rel
    finally:
        desligar()
    assert com_pausas == livre
    assert cpu / rel < 0.4  # sem pausas seria perto de 1


def test_desligar_para_as_pausas():
    b.ligar_pausas(0.05)()
    dormiu = []
    original, time.sleep = time.sleep, dormiu.append
    try:
        _gastar(0.3)
    finally:
        time.sleep = original
    assert dormiu == []


def test_depois_do_limite_termina_sem_pausas(monkeypatch):
    dormiu = []
    monkeypatch.setattr(b, "_PAUSA_MAX_S", 0.0)
    monkeypatch.setattr(b.time, "sleep", dormiu.append)
    desligar = b.ligar_pausas(0.17)
    try:
        _gastar(0.5)
    finally:
        desligar()
    assert len(dormiu) == 1


@pytest.mark.parametrize("valor,esperado", [
    (None, b.CPU_FRACAO), ("0.1", 0.1), ("0", 0.0), ("1", 0.0), ("x", b.CPU_FRACAO)])
def test_ritmo_pelo_ambiente(monkeypatch, valor, esperado):
    monkeypatch.delenv("LODOUT_BACKTEST_CPU", raising=False)
    if valor is not None:
        monkeypatch.setenv("LODOUT_BACKTEST_CPU", valor)
    assert b._cpu_fracao() == esperado


def test_cabe_na_madrugada():
    # 1.773 s de processador medidos na VM em 01/01.
    assert 1773 / b.CPU_FRACAO < 3.5 * 3600
    assert b.CPU_FRACAO < 0.25


def test_o_processo_fecha_sem_ser_derrubado_pela_pausa():
    # 01/01: o relógio seguia ligado ao fechar e o filho saía com -27.
    import subprocess
    import sys
    codigo = (
        "import time\n"
        "from lodout.public_site import backtest_diario as b\n"
        "b._FATIA_CPU_S = 0.001\n"
        "desligar = b.ligar_pausas(0.9)\n"
        "fim = time.process_time() + 0.05\n"
        "while time.process_time() < fim: pass\n"
        "desligar()\n"
        "import signal; signal.raise_signal(signal.SIGPROF)\n")
    for _ in range(3):
        assert subprocess.run([sys.executable, "-c", codigo], timeout=60).returncode == 0
