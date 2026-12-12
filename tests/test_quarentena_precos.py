"""Quarentena dos pontos de preço podres (12/12): só o critério estrito sai,
com backup antes, e a renovação das vendas diárias não traz o ponto de
volta."""
from __future__ import annotations

import gzip
import json
import shutil
import sqlite3

from lodout import _paths, fonte_csmarket, quarentena_precos as q, scan_engine


def _limpar():
    shutil.rmtree(_paths.DATA_DIR / "rodizio_paginas", ignore_errors=True)
    shutil.rmtree(_paths.DATA_DIR / "backups", ignore_errors=True)
    fonte_csmarket._arq_historico().unlink(missing_ok=True)
    (_paths.DATA_DIR / "quarentena_precos.json").unlink(missing_ok=True)


def _dias(n, inicio="2024-03-"):
    return [f"{inicio}{d:02d}" for d in range(1, n + 1)]


def test_criterio_estrito():
    base = [(d, 600.0 + i, 3) for i, d in enumerate(_dias(9))]
    podre = list(base)
    podre[4] = (podre[4][0], 0.5, 1)
    assert [i for i, *_ in q.isolados_estritos(podre)] == [4]
    # 2 vendas no dia: fica
    dois = list(base)
    dois[4] = (dois[4][0], 0.5, 2)
    assert q.isolados_estritos(dois) == []
    # só 50x abaixo: fica
    meio = list(base)
    meio[4] = (meio[4][0], 12.0, 1)
    assert q.isolados_estritos(meio) == []
    # salto para CIMA: fica
    alto = list(base)
    alto[4] = (alto[4][0], 600000.0, 1)
    assert q.isolados_estritos(alto) == []
    # vizinhos incoerentes (um deles 4x os outros): fica
    bag = list(podre)
    bag[3] = (bag[3][0], 2400.0, 3)
    assert q.isolados_estritos(bag) == []
    # dois pontos podres seguidos: nenhum é isolado com vizinhos coerentes
    # que bastem? o vizinho podre quebra a coerência dos dois: ficam
    par = list(podre)
    par[5] = (par[5][0], 0.4, 1)
    assert q.isolados_estritos(par) == []


def _vendas(nome, linhas):
    fonte_csmarket.gravar_vendas(nome, linhas, 1.0)


def _copia(nome, pontos):
    scan_engine._guardar_pagina(nome, {"price_history": pontos}, 1.0)


def _ts(dia):
    import calendar
    import time
    return calendar.timegm(time.strptime(dia, "%Y-%m-%d")) + 3600


def test_limpeza_tira_so_o_estrito_com_backup_e_quarentena():
    _limpar()
    faca = "★ Karambit | Fade (Factory New)"
    outra = "AK-47 | Redline (Field-Tested)"
    dias = _dias(9)
    vendas_faca = [(d, 400.0 + i, 5) for i, d in enumerate(dias)]
    vendas_faca[4] = (dias[4], 0.06, 1)
    _vendas(faca, vendas_faca)
    vendas_outra = [(d, 10.0 + i * 0.1, 50) for i, d in enumerate(dias)]
    vendas_outra[4] = (dias[4], 0.5, 1)  # só 20x abaixo: fica
    _vendas(outra, vendas_outra)
    hist = [{"time": _ts(d), "price_median": 2300.0 + i, "purchases": 4}
            for i, d in enumerate(dias)]
    hist[4] = {"time": _ts(dias[4]), "price_median": 0.33, "purchases": 1}
    _copia(faca, hist)
    _copia(outra, [{"time": _ts(d), "price_median": 50.0, "purchases": 9} for d in dias])

    achados = q.achar_vendas() + q.achar_copias()
    assert [(a["fonte"], a["item"], a["dia"]) for a in achados] == [
        ("vendas", faca, dias[4]), ("copia_steam", faca, dias[4])]
    assert q.main(["--aplicar", "--esperado-vendas", "2"]) == 2  # contagem errada: nada
    assert len(fonte_csmarket.vendas(faca)) == 9

    resumo = q.aplicar(achados)
    assert resumo["vendas_linhas_removidas"] == 1
    assert resumo["copias_pontos_brutos_removidos"] == 1
    # backup com o banco e a cópia, ANTES da remoção
    pasta = _paths.DATA_DIR / resumo["backup"]
    conn = sqlite3.connect(str(pasta / "historico.sqlite3"))
    assert conn.execute("SELECT COUNT(*) FROM vendas").fetchone()[0] == 18
    conn.close()
    copia_bak = [f for f in pasta.glob("*.json.gz")]
    assert len(copia_bak) == 1
    ph_bak = json.loads(gzip.decompress(copia_bak[0].read_bytes()))["page"]["price_history"]
    assert len(ph_bak) == 9
    # depois: só o ponto podre saiu; o resto é o mesmo
    v = fonte_csmarket.vendas(faca)
    assert [d for d, *_ in v] == dias[:4] + dias[5:]
    assert fonte_csmarket.vendas(outra) == [tuple(x) for x in vendas_outra]
    ph = scan_engine._ler_pagina_guardada(faca)[1]["price_history"]
    assert ph == hist[:4] + hist[5:]
    assert len(scan_engine._ler_pagina_guardada(outra)[1]["price_history"]) == 9
    # quarentena registrada com o motivo
    pontos = q.ler()
    assert {(p["fonte"], p["item"], p["dia"]) for p in pontos} == {
        ("vendas", faca, dias[4]), ("copia_steam", faca, dias[4])}
    assert all(p["motivo"] == q.MOTIVO and p["mediana_vizinhos"] > 0 for p in pontos)
    # a renovação semanal grava o mesmo dia de novo: ele não volta
    _vendas(faca, vendas_faca)
    assert dias[4] not in [d for d, *_ in fonte_csmarket.vendas(faca)]
    assert len(fonte_csmarket.vendas(faca)) == 8
    # rodar de novo não acha mais nada
    assert q.achar_vendas() + q.achar_copias() == []


def test_sem_quarentena_a_gravacao_nao_muda():
    _limpar()
    assert q.dias_vendas() == {}
    _vendas("Item", [("2024-01-01", 1.0, 1)])
    assert fonte_csmarket.vendas("Item") == [("2024-01-01", 1.0, 1)]
