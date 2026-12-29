"""Teste só de leitura da Steam Data API (scripts/comparar_steamdata.py)."""
import base64
import gzip
import importlib.util
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "comparar_steamdata", RAIZ / "scripts" / "comparar_steamdata.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

HORA = "2026-12-30T15:00:00Z"
TS = m._ts(HORA)


def _planilha(**troca):
    x = {"marketHashName": "A", "prices": {"latest": 1000, "buyorder": 900},
         "sold24h": 5, "priceUpdatedAt": HORA, **troca}
    return {"data": [x], "baixado_ts": TS + 3600}


def _nosso(**troca):
    return {"A": {"ask": 10.0, "bid": 9.0, "vendas_24h": 5, "ts": TS, **troca}, "B": {}}


def test_centavos_viram_dolar_e_zero_nao_e_preco():
    a = m.itens(_planilha(prices={"latest": 1234, "buyorder": 0}))["A"]
    assert a["ask"] == 12.34 and a["bid"] is None and a["ts"] == TS


def test_mesma_leitura_so_com_hora_e_numeros_iguais():
    r = m.comparar(_planilha(), _nosso())
    assert (r["nossos"], r["achados"], r["completos_24h"], r["mesma_leitura"]) == (2, 1, 1, 1)
    assert m.comparar(_planilha(), _nosso(ts=TS - 3600))["mesma_leitura"] == 0
    assert m.comparar(_planilha(), _nosso(bid=8.5))["mesma_leitura"] == 0


def test_dado_de_dia_diferente_nao_entra_na_diferenca():
    r = m.comparar(_planilha(), _nosso(ts=TS - 20 * 3600))
    assert r["hora_proxima"] == 0 and "ask" not in r


def test_le_o_log_do_actions():
    t = base64.b64encode(gzip.compress(json.dumps({"listagens": {"A": 1}}).encode())).decode()
    log = f"print('EXPORTA ' + t[i:i + 4000])\n2026-12-30 EXPORTA {t[:10]}\n2026-12-30 EXPORTA {t[10:]}\n"
    assert m.ler_exporta(log) == {"listagens": {"A": 1}}


def test_sem_chave_nao_consulta(monkeypatch, tmp_path):
    monkeypatch.delenv("STEAMDATAAPI_KEY", raising=False)
    monkeypatch.setattr(m, "_pedir", lambda *a: 1 / 0)
    assert m.baixar(str(tmp_path / "x.gz")) == 1


def test_erro_nao_repete_nem_mostra_a_chave(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("STEAMDATAAPI_KEY", "sdk_segredo")
    vezes = []
    monkeypatch.setattr(m, "_pedir", lambda c, k: vezes.append(c) or (429, b"cota sdk_segredo"))
    assert m.baixar(str(tmp_path / "x.gz")) == 1
    assert len(vezes) == 1 and "sdk_segredo" not in capsys.readouterr().out


def test_baixar_grava_e_faz_duas_consultas(monkeypatch, tmp_path):
    monkeypatch.setenv("STEAMDATAAPI_KEY", "sdk_segredo")
    vezes = []
    corpo = json.dumps({k: v for k, v in _planilha().items() if k == "data"}).encode()
    monkeypatch.setattr(m, "_pedir", lambda c, k: vezes.append(c) or (200, corpo))
    alvo = tmp_path / "x.gz"
    assert m.baixar(str(alvo)) == 0 and len(vezes) == 2
    texto = gzip.decompress(alvo.read_bytes()).decode()
    assert "sdk_segredo" not in texto and json.loads(texto)["data"][0]["marketHashName"] == "A"


def test_so_a_reserva_desligada_conhece_a_fonte():
    # 29/12 (ok do usuário): preparada como reserva; em produção segue em 0.
    usam = {p.name for p in (RAIZ / "lodout").rglob("*.py")
            if "steamdataapi.com" in p.read_text(encoding="utf-8").lower()}
    assert usam == {"fonte_steamdata.py"}
    assert "- LODOUT_RESERVA_STEAMDATA=0" in (
        RAIZ / "docker-compose.oracle.yml").read_text(encoding="utf-8")


def test_escala_nao_insiste_sem_cota_e_nao_mostra_a_chave(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("STEAMDATAAPI_KEY", "sdk_segredo")
    monkeypatch.setenv("NOMES", "A | B (Factory New)\n\nC\nD\n")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    vezes = []

    def pedir(caminho, chave, corpo=None):
        vezes.append((caminho, corpo))
        return (429, b"sdk_segredo sem cota") if "source=steam" in caminho else (200, b'{"ok": 1}')
    monkeypatch.setattr(m, "_pedir", pedir)
    alvo = tmp_path / "e.gz"
    assert m.escala(str(alvo)) == 0
    assert sum("source=steam" in c for c, _ in vezes) == 1
    assert vezes[0][1]["names"] == ["A | B (Factory New)", "C", "D"]
    assert "sdk_segredo" not in capsys.readouterr().out
    assert len(json.loads(gzip.decompress(alvo.read_bytes()))["itens"]) == 3
