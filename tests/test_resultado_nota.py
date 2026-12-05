"""Seção "Como a nota se saiu" do Método (Wave 17, Lote 2): rascunho,
desligada até o usuário aprovar com o resultado de 17/12."""
from __future__ import annotations

import json

import pytest

from lodout import _paths
from lodout.public_site import resultado_nota
from lodout.public_site.server import create_app

_PRONTO = {"30": {
    "notas_desde": 1794947022.0, "primeiro_resultado_ts": 1797539022.0,
    "pares": 60, "itens": 3, "dias": 20, "spearman": 0.04,
    "faixas": {"85-100": {"n": 20, "mediana_pct": -1.8, "passou_taxa_pct": 6, "caiu_pct": 58},
               "0-49": {"n": 20, "mediana_pct": 0.4, "passou_taxa_pct": 9, "caiu_pct": 47}},
    "todos": {"pares": 60, "mediana_pct": -0.3},
    "top20": {"pares": 20, "mediana_pct": -2.1}, "por_regua": {}}}


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _gravar(pf):
    _paths.atomic_write_text(_paths.DATA_DIR / "backtest_resultado.json",
                             json.dumps({"para_frente": pf}))


def test_desligada_por_padrao(client, monkeypatch):
    monkeypatch.delenv("LODOUT_METODO_RESULTADO", raising=False)
    _gravar(_PRONTO)
    html = client.get("/metodo").data.decode("utf-8")
    assert "Como a nota se saiu" not in html


def test_antes_do_resultado_so_diz_quando(client, monkeypatch):
    monkeypatch.setenv("LODOUT_METODO_RESULTADO", "1")
    _gravar({"30": {"notas_desde": 1794947022.0, "primeiro_resultado_ts": 1797539022.0,
                    "pares": 0}})
    html = client.get("/metodo").data.decode("utf-8")
    assert "Como a nota se saiu" in html
    assert "O primeiro resultado sai em 17/12." in html
    assert "tabela-resultado" not in html


def test_com_resultado_mostra_tabela_sem_a_escala(client, monkeypatch):
    monkeypatch.setenv("LODOUT_METODO_RESULTADO", "1")
    _gravar(_PRONTO)
    html = client.get("/metodo").data.decode("utf-8")
    secao = html[html.index('id="como-se-saiu"'):html.index("</section>", html.index('id="como-se-saiu"'))]
    assert "quase não separou" in secao
    assert "85 ou mais" in secao and "Abaixo de 50" in secao
    assert "−1,8%" in secao and "+0,4%" in secao
    assert "Top 20 do dia: variação típica de −2,1%" in secao
    assert "primeiro resultado em 31/12" in secao  # régua nova ainda sem pares
    # Pedidos do usuário (20/11): sem a escala e sem "CS2".
    for proibido in ("100", "0 a 100", "CS2"):
        assert proibido not in secao.replace("1794947022", ""), proibido


def test_frase_segue_o_sentido_do_resultado():
    assert "quase não separou" in resultado_nota._frase(0.05)
    assert "subir mais" in resultado_nota._frase(0.2)
    assert "PIOR" in resultado_nota._frase(-0.2)
    assert resultado_nota.montar(None) is None
