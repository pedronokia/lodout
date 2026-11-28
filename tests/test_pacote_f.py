"""Testes de regressão do Pacote F (visits SQLite, og_cards, uptime, minifier e CI)."""
from __future__ import annotations

import json
from pathlib import Path

from lodout import _paths
from lodout.public_site import (
    estaticos_minificados,
    og_cards,
    server,
    uptime,
    visits,
)


def test_visits_migra_json_legado_automaticamente(tmp_path):
    legado = tmp_path / "visitas.json"
    legado.write_text(
        json.dumps({"total": 500, "por_dia": {"2026-11-27": 12}}),
        encoding="utf-8",
    )
    visits.limpar_cache()
    # Antes de qualquer escrita, lê o legado sem perder nada
    assert visits.total(legado) == 500
    assert visits.serie_por_dia(legado) == [("2026-11-27", 12)]

    # Primeira escrita no mesmo dia (2026-11-27 BRT) migra para SQLite WAL e soma +1
    novo_total = visits.registrar(legado, now=1_795_800_000.0)
    assert novo_total == 501
    assert (tmp_path / "visitas.sqlite3").exists()
    assert visits.total(legado) == 501
    serie = dict(visits.serie_por_dia(legado))
    assert serie["2026-11-27"] == 13
    # Dia seguinte preserva o dia migrado e abre entrada nova
    assert visits.registrar(legado, now=1_795_800_000.0 + 86400) == 502
    assert len(visits.serie_por_dia(legado)) == 2


def test_head_home_nao_incrementa_visitas(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(visits, "_DEFAULT_PATH", None)
    visits.limpar_cache()

    app = server.create_app()
    client = app.test_client()
    r_head = client.head("/")
    assert r_head.status_code == 200
    assert visits.total() == 0

    r_get = client.get("/")
    assert r_get.status_code == 200
    assert visits.total() == 1


def test_og_cards_cacheia_fontes_assets_e_disco_info_inclui_og_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    og_cards._fonte.cache_clear()
    og_cards._carregar_logo.cache_clear()
    og_cards._carregar_simbolo.cache_clear()

    b1 = og_cards.cartao_item_em_cache("AK-47 | Redline", 80, "R$ 100,00", "classified", None)
    b2 = og_cards.cartao_item_em_cache("AWP | Asiimov", 72, "R$ 400,00", "covert", None)
    assert b1[:4] == b"\x89PNG" and b2[:4] == b"\x89PNG"
    assert og_cards._fonte.cache_info().hits > 0
    assert og_cards._carregar_logo.cache_info().hits > 0
    assert og_cards._carregar_simbolo.cache_info().hits > 0

    info = server._disco_info()
    assert "og_cache_fmt" in info
    assert info["og_cache_fmt"] != "0 B"


def test_uptime_segue_data_dir_dinamicamente_e_cacheia(tmp_path, monkeypatch):
    d1 = tmp_path / "inst1"
    monkeypatch.setattr(_paths, "DATA_DIR", d1)
    monkeypatch.setattr(uptime, "_DEFAULT_PATH", None)
    uptime.limpar_cache()

    t1 = uptime.no_ar_desde(now=12345.0)
    assert t1 == 12345.0
    assert (d1 / "no_ar_desde.json").exists()

    # Segunda chamada vem da memória mesmo sem tocar em load_json_record
    def _boom(*a, **kw):
        raise AssertionError("não deveria reler disco após cache")

    monkeypatch.setattr(uptime, "load_json_record", _boom)
    assert uptime.no_ar_desde(now=99999.0) == 12345.0


def test_minificador_preserva_comentarios_em_strings_regex_e_isola_pastas(tmp_path):
    css = '/* fora */ .a { content: "/* dentro */"; /* outro */ color: red; }'
    mini_css = estaticos_minificados.minificar_css(css)
    assert 'content: "/* dentro */"' in mini_css
    assert "fora" not in mini_css and "outro" not in mini_css

    js = (
        '// comentario topo\n'
        'var a = "/* manter */";\n'
        'var b = "https://lodout.com//ok"; /* bloco */\n'
        'var c = x.replace(/"/g, "&quot;").replace(/\'/g, "&#39;");\n'
        'var d = 10 / 2 / 5;\n'
    )
    mini_js = estaticos_minificados.minificar_js(js)
    assert '"/* manter */"' in mini_js
    assert '"https://lodout.com//ok"' in mini_js
    assert 'replace(/"/g, "&quot;")' in mini_js
    assert "replace(/'/g, \"&#39;\")" in mini_js
    assert "10 / 2 / 5" in mini_js
    assert "comentario topo" not in mini_js
    assert "bloco" not in mini_js

    # Duas pastas diferentes com o mesmo nome não colidem no cache
    p1 = tmp_path / "d1"
    p2 = tmp_path / "d2"
    p1.mkdir()
    p2.mkdir()
    (p1 / "app.js").write_text("var x = 1;\n", encoding="utf-8")
    (p2 / "app.js").write_text("var x = 2;\n", encoding="utf-8")
    d1_bytes, _ = estaticos_minificados.conteudo(p1, "app.js")
    d2_bytes, _ = estaticos_minificados.conteudo(p2, "app.js")
    assert d1_bytes != d2_bytes
    assert b"x = 1" in d1_bytes and b"x = 2" in d2_bytes


def test_head_pwa_app_js_e_workflows_seguros():
    raiz = Path(__file__).resolve().parent.parent

    head = (raiz / "lodout/public_site/templates/partials/_head_pwa.html").read_text(encoding="utf-8")
    assert "geist-mono-latin.woff2" not in head
    assert "outfit-latin.woff2" in head and "geist-latin.woff2" in head

    app_js = (raiz / "lodout/public_site/static/app.js").read_text(encoding="utf-8")
    assert "var combinado = {};" in app_js and "todas.length > 500" in app_js

    migrar = (raiz / ".github/workflows/migrar-vm.yml").read_text(encoding="utf-8")
    assert "LODOUT_ADMIN_PASSWORD='${ADMIN_PASSWORD}'" not in migrar
    assert 'IFS= read -r -d "" LODOUT_ADMIN_PASSWORD' in migrar

    deploy = (raiz / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
    assert "id: rollback" in deploy
    assert "if: ${{ failure() }}" in deploy
    assert "ROLLBACK_OUTCOME" in deploy
