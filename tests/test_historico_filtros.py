"""Wave 32: busca, ordenacao e filtro no Historico + Comparar favoritos."""
from __future__ import annotations

import time
import pytest

from lodout import scan_store
from lodout.public_site import user_store, user_vendidos, user_watchlist
from lodout.public_site.server import create_app


@pytest.fixture
def cliente_logado(monkeypatch):
    sid = "76561198000000320"
    monkeypatch.setattr(
        user_store, "get_user",
        lambda steamid, path=None: {"steamid": steamid, "persona_name": "Tester"},
    )
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    with c.session_transaction() as sess:
        sess["steamid"] = sid
    return c, sid


def _main(html):
    return html.split("<main", 1)[1].split("</main>", 1)[0]


def test_historico_busca_ordenacao_e_resultado(cliente_logado):
    c, sid = cliente_logado
    user_vendidos.adicionar(sid, "SSG 08 | Calligrafaux (Minimal Wear)", 10.0, 20.0, 1)
    user_vendidos.adicionar(sid, "Glock-18 | Candy Apple (Factory New)", 50.0, 40.0, 1)
    user_vendidos.adicionar(sid, "AK-47 | Redline (Field-Tested)", 100.0, 200.0, 1)

    r_lucro = c.get("/conta/historico?ordem=maior_lucro")
    # Só o conteúdo da página (<main>): desde 12/12 a busca rápida do topo
    # traz "AK-47 | Redline" como exemplo em toda página (<template>).
    html_lucro = _main(r_lucro.get_data(as_text=True))
    assert r_lucro.status_code == 200
    assert html_lucro.index("AK-47 | Redline") < html_lucro.index("SSG 08 | Calligrafaux")
    assert html_lucro.index("SSG 08 | Calligrafaux") < html_lucro.index("Glock-18 | Candy Apple")

    r_prej = c.get("/conta/historico?resultado=prejuizo")
    html_prej = _main(r_prej.get_data(as_text=True))
    assert "Glock-18 | Candy Apple" in html_prej
    assert "AK-47 | Redline" not in html_prej

    r_q = c.get("/conta/historico?q=Glock")
    html_q = _main(r_q.get_data(as_text=True))
    assert "Glock-18 | Candy Apple" in html_q
    assert "AK-47 | Redline" not in html_q
    # KPIs continuam mostrando o resumo completo da conta.
    assert "3 vendas registradas" in html_q


def test_favoritos_mostra_atalho_comparar_quando_ha_dois_com_nota(cliente_logado, monkeypatch):
    c, sid = cliente_logado
    scan_fake = {
        "category": "all",
        "ts": time.time(),
        "results": [
            {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 150.0},
            {"name": "AWP | Redline (Field-Tested)", "score": 80, "price": 210.0},
        ],
    }
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **kw: scan_fake)
    user_watchlist.add_item(sid, "AK-47 | Redline (Field-Tested)", None)
    r1 = c.get("/conta/favoritos")
    assert "Comparar favoritos" not in r1.get_data(as_text=True)

    user_watchlist.add_item(sid, "AWP | Redline (Field-Tested)", None)
    r2 = c.get("/conta/favoritos")
    html2 = r2.get_data(as_text=True)
    assert "Comparar favoritos" in html2
    assert "/comparar?nomes=" in html2
