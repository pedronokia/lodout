"""Top 20 pela nota média de 5 dias (28/12), desligado por padrão."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from lodout import ranking, scan_store
from lodout.public_site import notas_historico, reserva, server, top_estavel
from tests.test_completude_nota import _cliente, _completo, _expansao

_DIA = 86400
_TS = 1_798_459_200.0  # 28/12/2026 12:00 UTC (9h em Brasília)
A = "AK-47 | Slate (Field-Tested)"
B = "M4A4 | Temukau (Field-Tested)"


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.delenv("LODOUT_TOP_ESTAVEL", raising=False)
    reserva.limpar_cache()
    top_estavel._CACHE.update(chave=None, dados={})
    yield
    reserva.limpar_cache()


def _itens():
    # A tem a maior nota de hoje, mas só hoje; B é bem avaliado todo dia.
    return ([_completo(A, 95), _completo(B, 88)]
            + [_completo(f"Glock-18 | Skin {i} (Field-Tested)", 80 - i) for i in range(20)]
            + [_expansao("AWP | Atheris (Field-Tested)", 70)])


def _foto(dias_atras, a=40, b=88, ts=_TS):
    itens = [{"name": r["name"], "score": r["score"], "position": i}
             for i, r in enumerate(_itens(), 1)]
    itens[0]["score"], itens[1]["score"] = a, b
    quando = ts - dias_atras * _DIA
    notas_historico.gravar_snapshot({"ts": quando, "items": itens}, agora=ts)


def _nomes(itens, n=2):
    return [r["name"] for r in itens[:n]]


def test_desligado_nao_muda_nada():
    _foto(1)
    assert not top_estavel.ligado()
    assert top_estavel.ordenar(_itens(), _itens(), _TS) is None


def test_quem_e_bom_todo_dia_passa_na_frente(monkeypatch):
    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", "1")
    for d in range(1, 5):
        _foto(d)
    itens = _itens()
    out = top_estavel.ordenar(itens, itens, _TS)
    assert _nomes(out, 1) == [B]
    assert [r["score"] for r in sorted(out, key=lambda r: r["name"])] == [
        r["score"] for r in sorted(itens, key=lambda r: r["name"])]


def test_so_entram_4_dias_anteriores_e_nada_de_hoje(monkeypatch):
    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", "1")
    _foto(0, a=1)   # a foto de hoje já está na nota de agora
    for d in range(1, 7):
        _foto(d, a=d)
    assert sorted(top_estavel._notas_anteriores(_TS)[A]) == [1, 2, 3, 4]


def test_dia_de_reserva_e_nota_velha_ficam_fora(monkeypatch):
    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", "1")
    _foto(1, a=11)
    _foto(2, a=22)
    _foto(12, a=99)
    monkeypatch.setattr(reserva, "tempos", lambda: [_TS - _DIA])
    assert top_estavel._notas_anteriores(_TS)[A] == [22]


def test_coleta_de_reserva_e_sem_historico_seguem_a_nota_do_dia(monkeypatch):
    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", "1")
    assert top_estavel.ordenar(_itens(), _itens(), _TS) is None
    _foto(1)
    sem_fila = [_expansao(r["name"], r["score"]) for r in _itens()]
    assert top_estavel.ordenar(sem_fila, sem_fila, _TS) is None
    monkeypatch.setattr(top_estavel, "_notas_anteriores",
                        lambda ts: (_ for _ in ()).throw(RuntimeError()))
    assert top_estavel.ordenar(_itens(), _itens(), _TS) is None


def _lista():
    return server._candidatos_filtrados(
        scan_store.load_last_scan(), None, None, None, "", "nota", None,
        com_historico=False, com_icone=False, formatar=False, dedup_skin=True,
        completos_primeiro=True)


def test_home_api_e_metodo(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, [{**r, "icon": "abc123"} for r in _itens()])
    for d in range(1, 5):
        _foto(d, ts=scan_store.load_last_scan()["ts"])
    api = lambda: [i["name"] for i in c.get("/api/recommendations").get_json()["candidatos"]]
    antes = _lista()
    assert api()[:2] == [A, B]
    frase = "Ordem pela nota média dos últimos 5 dias."
    assert frase not in c.get("/").get_data(as_text=True)
    assert "A ordem dele é pela nota média" not in c.get("/metodo").get_data(as_text=True)

    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", "1")
    server._CACHE_SEM_CAT_PADRAO["chave"] = None
    depois = _lista()
    assert api()[0] == B
    assert {r["name"]: r["score"] for r in depois} == {r["name"]: r["score"] for r in antes}
    # Da 21ª em diante, a ordem da nota de sempre.
    resto = [r["score"] for r in depois[20:]]
    assert resto == sorted(resto, reverse=True) and len(resto) == 3
    home = c.get("/").get_data(as_text=True)
    assert frase in home
    # O destaque segue sendo a skin de maior nota HOJE, como diz o rótulo.
    destaque = re.search(r'class="home-abertura-skin[ "].*?</a>', home, re.S)
    assert "Slate" in destaque.group(0)
    assert "A ordem dele é pela nota média" in c.get("/metodo").get_data(as_text=True)
    server._CACHE_SEM_CAT_PADRAO["chave"] = None


def test_top_gravado_mantem_a_ordem_da_media(tmp_path):
    p = tmp_path / "rankings.json"
    itens = [_completo(B, 88), _completo(A, 95)]
    assert _nomes(ranking.save_snapshot(itens, path=p, manter_ordem=True)["items"]) == [B, A]
    assert _nomes(ranking.save_snapshot(itens, path=p)["items"]) == [A, B]


@pytest.mark.parametrize("ligado,primeiro", [("0", A), ("1", B)])
def test_worker_grava_o_top_na_mesma_regra(monkeypatch, tmp_path, ligado, primeiro):
    import time
    from lodout.public_site import worker
    monkeypatch.delenv("LODOUT_FONTE_PRECOS", raising=False)
    monkeypatch.setenv("LODOUT_TOP_ESTAVEL", ligado)
    for d in range(1, 5):
        _foto(d, ts=time.time())
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", lambda c, **k: _itens())
    monkeypatch.setattr(worker.expansao_skinstrack, "avaliar_expansao", lambda ja: [])
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo", lambda *a, **k: None)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    gravado = {}
    monkeypatch.setattr(ranking, "_RANKINGS_PATH", tmp_path / "rankings.json")
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot", lambda s: gravado.update(s))
    worker.run_once({"Rifles": [r["name"] for r in _itens()]})
    top = ranking.load_snapshots(tmp_path / "rankings.json")[-1]["items"]
    assert top[0]["name"] == primeiro and len(top) == 20
    # O histórico das notas segue pela nota do dia.
    assert gravado["items"][0]["name"] == A


def test_web_e_worker_com_o_mesmo_valor():
    compose = Path("docker-compose.oracle.yml").read_text(encoding="utf-8")
    valores = re.findall(r"^\s+- LODOUT_TOP_ESTAVEL=(\d)", compose, re.M)
    assert len(valores) == 2 and len(set(valores)) == 1
