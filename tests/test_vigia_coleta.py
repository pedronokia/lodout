"""O veredito que o agente da coleta lê (01/01/2027)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from lodout.fonte_steamdata import LIMITE_MES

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


def test_alertas_tecnicos():
    ruins = [_ciclo(h, do_dia=100) for h in (50, 26, 2)]
    t = vigia.tecnico(ruins, [30.0, 15.0], {"mes": "2027-01", "chamadas": LIMITE_MES}, _AGORA)
    assert t["principal_sem_dado_novo_ha_h"] == 15.0
    assert t["do_dia_por_coleta"] == ["100/279"] * 3
    assert {"fonte principal congelada", "cota da segunda fonte acabou",
            "3 coletas seguidas sem fechar completa"} <= set(t["alertas"])
    assert vigia.tecnico([_ciclo(9)], [2.0], {"mes": "2027-01", "chamadas": 3}, _AGORA)["alertas"] == []


def test_resumo_das_tentativas():
    t = lambda h, oque, ok, **k: {"ts": _AGORA - h * 3600, "oque": oque, "ok": ok, **k}
    r = vigia.resumo_tentativas([t(60, "segunda", False), t(30, "segunda", False, motivo="HTTP 503"),
                                 t(5, "segunda", True), t(2, "travou", True, etapa="coleta")], _AGORA)
    assert (r["segunda"]["certas"], r["segunda"]["falhas"]) == (1, 1)
    assert r["segunda"]["ultima_falha"]["motivo"] == "HTTP 503"
    assert r["travou"]["ultima_falha"]["etapa"] == "coleta"


def test_precos_que_destoam():
    a = {n: {"ask": 1.0, "ts": _AGORA} for n in ("Igual", "Dobro", "Velho")}
    b = {"Igual": {"ask": 1.1, "ts": _AGORA}, "Dobro": {"ask": 2.0, "ts": _AGORA},
         "Velho": {"ask": 2.0, "ts": _AGORA - 86400}}
    assert vigia.destoam(a, b) == [("Dobro", 1.0, 2.0, 100)]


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
