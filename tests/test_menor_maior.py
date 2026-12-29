"""Dia do menor e do maior preço na página do item (29/12)."""
import re
import time
from datetime import date, datetime, timedelta
from html import unescape

import pytest

from lodout import scan_store
from lodout.public_site import fmt, server, variacao

NOME = "AK-47 | Redline (Field-Tested)"
AGORA = datetime(2026, 12, 29, 15, tzinfo=fmt.FUSO_BR).timestamp()


def _pontos(*pares):
    return [{"day": d, "price": p} for d, p in pares]


def test_extremos_com_o_dia_de_cada_um():
    r = variacao.extremos(_pontos(("2026-11-29", 12.0), ("2026-12-03", 8.0), ("2026-12-10", None),
                                  ("2026-12-20", 15.0), ("2026-12-21", 15.0)), 30, AGORA)
    assert (r["min"], r["min_dia"]) == (8.0, date(2026, 12, 3))
    # Repetido em dias seguidos: o primeiro deles (a foto do dia repete o
    # último preço quando a coleta não traz um novo).
    assert (r["max"], r["max_dia"]) == (15.0, date(2026, 12, 20))
    assert r["n"] == 4 and r["desde"] is None
    # O mesmo valor em duas épocas: a mais recente.
    r = variacao.extremos(_pontos(("2026-12-03", 8.0), ("2026-12-10", 9.0), ("2026-12-21", 8.0)), 30, AGORA)
    assert r["min_dia"] == date(2026, 12, 21)


def test_preco_repetido_pela_coleta_fica_com_o_dia_em_que_foi_visto():
    """29/12: a Redline marcava o maior preço em 28/12, mas ele foi visto em 27/12."""
    visto = datetime(2026, 12, 27, 13, 27, tzinfo=fmt.FUSO_BR).timestamp()
    pts = _pontos(("2026-12-26", 160.0), ("2026-12-27", 165.0), ("2026-12-28", 175.0), ("2026-12-29", 175.0))
    r = variacao.extremos(pts, 30, AGORA, visto_em=visto)
    assert (r["max"], r["max_dia"], r["n"]) == (175.0, date(2026, 12, 27), 2)
    # Visto no próprio dia: nada muda.
    hoje = variacao.extremos(pts[:3], 30, AGORA, visto_em=datetime(2026, 12, 28, 12, tzinfo=fmt.FUSO_BR).timestamp())
    assert (hoje["max_dia"], hoje["n"]) == (date(2026, 12, 28), 3)


def test_historico_mais_curto_que_o_periodo_diz_desde_quando():
    pts = _pontos(("2026-11-13", 12.0), ("2026-12-28", 15.0))
    assert variacao.extremos(pts, 90, AGORA)["desde"] == date(2026, 11, 13)
    assert variacao.extremos(_pontos(("2026-10-02", 12.0)), 90, AGORA)["desde"] is None
    assert variacao.extremos([], 30, AGORA) is None
    assert variacao.extremos(_pontos(("2026-12-03", None)), 30, AGORA) is None


@pytest.fixture
def pagina(monkeypatch):
    agora = time.time()
    hist = [{"ts": agora - d * 86400, "price": 175.0 + (20 if d == 5 else -30 if d == 12 else 0)}
            for d in range(45, -1, -1)]
    monkeypatch.setattr(server, "_historico_do_item", lambda n: hist)
    client = server.create_app().test_client()

    def abrir(periodo, idioma="pt", **extra):
        item = {"name": NOME, "score": 88, "price": 175.0, "supply": 30, **extra}
        monkeypatch.setattr(scan_store, "load_last_scan",
                            lambda *a, **k: {"ts": agora, "label": "x", "results": [dict(item)]})
        client.set_cookie("pref_idioma", idioma)
        html = unescape(client.get(f"/item/AK-47%20%7C%20Redline%20(Field-Tested)?periodo={periodo}")
                        .get_data(as_text=True))
        m = re.search(r'<span class="item-faixa">.*?\n          </span>', html, re.S)
        return re.sub(r"\s+", " ", m.group(0)) if m else None
    return abrir


def _dia(dias):
    return datetime.now(fmt.FUSO_BR).date() - timedelta(days=dias)


def test_barra_do_item_mostra_as_datas(pagina):
    bloco = pagina(30)
    menor, maior = f"{_dia(12):%d/%m}", f"{_dia(5):%d/%m}"
    assert f"Menor: {fmt.brl(145)}, em {menor}." in bloco
    assert f"Maior: {fmt.brl(195)}, em {maior}." in bloco
    # As datas ficam na explicação, e o período aparece uma vez (29/12).
    assert "item-faixa-dia" not in bloco
    assert ">em 30 dias</button>" in bloco and "começa em" not in bloco
    assert "não é previsão" in bloco


def test_90_dias_sem_historico_para_tanto_diz_desde_quando(pagina):
    bloco = pagina(90)
    inicio = f"{_dia(45):%d/%m}"
    assert f">desde {inicio}</button>" in bloco and "90 dias" not in bloco
    assert f"Nosso histórico deste item começa em {inicio}." in bloco


def test_em_ingles_e_sem_anuncio(pagina):
    dia = _dia(12)
    bloco = pagina(30, "en")
    assert f"on {dia:%b} {dia.day}." in bloco and "Lowest and highest price" in bloco
    # Sem anúncio na Steam, o preço de hoje não existe: a barra some.
    assert pagina(30, supply=0) is None
