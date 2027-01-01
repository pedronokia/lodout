"""O veredito que o agente da coleta lê (01/01/2027)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("vigia_coleta", _RAIZ / "scripts" / "vigia_coleta.py")
vigia = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vigia)

_AGORA = 1_800_000_000.0


def _ciclo(horas_atras, **extra):
    return {"ts": _AGORA - horas_atras * 3600, "sucesso": True, "alvos": 279,
            "itens": 275, "do_dia": 270, **extra}


@pytest.mark.parametrize("ciclo,esperado", [
    (_ciclo(1), "OK"),
    (_ciclo(1, do_dia=212), "PARCIAL"),
    (_ciclo(1, reserva=True), "RESERVA"),
    (_ciclo(1, sucesso=False, itens=0), "FALHA"),
    (_ciclo(25), "OK"),
    (_ciclo(26), "PAROU"),
])
def test_veredito(ciclo, esperado):
    assert vigia.avaliar([_ciclo(200, sucesso=False), ciclo], _AGORA)[0] == esperado


def test_sem_nenhuma_coleta_e_parada():
    assert vigia.avaliar([], _AGORA)[0] == "PAROU"


def test_script_roda_ate_o_fim_sem_dados(capsys, monkeypatch, tmp_path):
    monkeypatch.setattr(vigia.scan_store, "_HISTORICO_PATH", tmp_path / "ciclos.json")
    monkeypatch.setattr(vigia.scan_store, "_DEFAULT_PATH", tmp_path / "scan.json")
    vigia.main()
    saida = capsys.readouterr().out
    assert saida.startswith("VEREDITO PAROU") and "NO_SITE" in saida


def test_o_workflow_chama_o_vigia():
    yml = (_RAIZ / ".github/workflows/manutencao-vm.yml").read_text(encoding="utf-8")
    assert "scripts/vigia_coleta.py" in yml and "vigia-coleta" in yml
    # Sem baixar o repositório, o script vai vazio e o veredito some em silêncio.
    passo = next(l for l in yml.splitlines() if "if: inputs.acao ==" in l and "simular-nota-estavel" in l)
    assert "'vigia-coleta'" in passo
