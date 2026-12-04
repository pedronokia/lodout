"""Wave 16 (04/12): busca em português (parte 2), buscas sem resultado no
/admin, foco no celular, linha de vendas ligada ao Glossário -- e o id do
título do destaque, que vazava HTML na home."""
from __future__ import annotations

import re
import time

import pytest
from werkzeug.security import generate_password_hash

from lodout import scan_store
from lodout.public_site import buscas, server
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _scan(monkeypatch, itens):
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
            "reasons": ["Preço baixo (+10)"]}
    resultados = [{**base, **i} for i in itens]
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": time.time(), "category": "", "results": [dict(r) for r in resultados]})


# ── Bug de 04/12: id do título montado com o HTML dos spans ──────────

def test_id_html_tira_tags_acentos_e_simbolos():
    titulo = server._titulo_com_desgaste("P90 | Death by Kitty (Pouco Usada)")
    assert server._id_html(titulo) == "p90-death-by-kitty-pouco-usada"
    assert server._id_html("Ação | Faca ★") == "acao-faca"
    assert server._id_html("") == "titulo"


def test_destaque_da_home_nao_vaza_html_no_id(client, monkeypatch):
    _scan(monkeypatch, [{"name": "P90 | Death by Kitty (Minimal Wear)", "score": 92,
                         "price": 480.59, "icon_url": "https://example.com/p90.png"}])
    html = client.get("/").get_data(as_text=True)
    m = re.search(r'<h2 class="hero-title" id="([^"]*)"', html)
    assert m, "título do destaque não encontrado"
    assert m.group(1) == "p90-death-by-kitty-pouco-usada-titulo"
    assert "<span-class" not in html


# ── Bloco 91: buscas sem resultado, anônimas, no /admin ──────────────

def test_buscas_sem_resultado_somam_e_ordenam(tmp_path):
    arq = tmp_path / "sem.json"
    for termo in ("Faca de caça", "faca de caça ", "xyz", ""):
        buscas.registrar_sem_resultado(termo, path=arq)
    assert buscas.sem_resultado(path=arq) == [("faca de caça", 2), ("xyz", 1)]
    # Arquivo separado do contador geral.
    assert buscas.mais_buscados(path=tmp_path / "outro.json") == []


def test_home_registra_so_a_busca_que_nao_achou_nada(client, monkeypatch, tmp_path):
    monkeypatch.setattr(buscas, "_caminho_sem_resultado", lambda: tmp_path / "sem.json")
    _scan(monkeypatch, [{"name": "AK-47 | Redline (Field-Tested)", "score": 60, "price": 20.0}])
    client.get("/?q=redline")
    client.get("/?q=zzzqqq")
    client.get("/?q=zzzqqq")
    assert buscas.sem_resultado() == [("zzzqqq", 2)]


def test_admin_mostra_buscas_sem_resultado_escapadas(monkeypatch, tmp_path):
    monkeypatch.setattr(buscas, "_caminho_sem_resultado", lambda: tmp_path / "sem.json")
    monkeypatch.setattr("lodout.public_site.server._ADMIN_PASSWORD_HASH",
                        generate_password_hash("senha-admin-segura"))
    buscas.registrar_sem_resultado("<b>luva</b>")
    app = create_app()
    c = app.test_client()
    assert c.post("/admin/login", data={"senha": "senha-admin-segura"}).status_code == 302
    body = c.get("/admin").get_data(as_text=True)
    assert "Buscas sem resultado" in body
    assert "&lt;b&gt;luva&lt;/b&gt; — 1x" in body


# ── Bloco 93: linha de vendas ligada ao Glossário ────────────────────

def test_negociacao_partes_ligam_encomendas_ao_glossario():
    neg = server._negociacao_do_dia({"volume": 1, "supply": 39}, {"pedidos": 1390})
    assert neg["texto"] == ("Nas últimas 24 h: 1 venda. "
                            "Agora: 1.390 encomendas esperando e 39 à venda.")
    assert ("encomendas", "termo-encomenda") in neg["partes"]
    assert [t for t, termo in neg["partes"] if termo] == ["encomendas"]
    so_vendas = server._negociacao_do_dia({"volume": 3}, None)
    assert so_vendas["partes"] == [("Nas últimas 24 h: 3 vendas.", None)]


def test_item_liga_encomendas_e_alerta_ao_glossario(client, monkeypatch):
    _scan(monkeypatch, [{"name": "Desert Eagle | Blaze (Factory New)", "score": 90, "price": 3332.0,
                         "volume": 1, "supply": 39,
                         "encomenda": {"maior": 3329.0, "pedidos": 1399}}])
    html = client.get("/item/Desert%20Eagle%20%7C%20Blaze%20(Factory%20New)").get_data(as_text=True)
    assert '<a class="negociacao-contraste" href="/glossario#termo-fila-grande">Fila grande e pouca venda.</a>' in html
    assert '<a class="negociacao-termo" href="/glossario#termo-encomenda">encomendas</a> esperando' in html


def test_glossario_explica_fila_grande_sem_prometer():
    from pathlib import Path
    g = (Path(server.__file__).parent / "templates" / "glossario.html").read_text(encoding="utf-8")
    assert 'id="termo-fila-grande"' in g and 'href="#termo-fila-grande"' in g
    trecho = g[g.index('id="termo-fila-grande"'):]
    trecho = trecho[:trecho.index("</dd>")]
    assert "não uma previsão" in trecho
    for proibido in ("lucro", "vai subir", "garant"):
        assert proibido not in trecho.lower()
