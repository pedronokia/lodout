"""Testes de regressão do Pacote E (segurança, atomicidade, ícones e conta)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import logging
from pathlib import Path
import threading
import time
from urllib.parse import parse_qs, urlsplit

from PIL import Image
import pytest

from lodout.public_site import (
    db,
    discord_notify,
    icon_cache,
    recuperar_posicoes,
    user_history,
    user_portfolio,
    user_store,
    user_trocas,
    user_vendidos,
    user_watchlist,
    user_webhook,
)
from lodout.public_site.server import create_app


def _png_minimo() -> bytes:
    buf = BytesIO()
    Image.new("RGBA", (32, 32), (200, 60, 40, 255)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "public_site.db")
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path / "icon_cache")
    icon_cache.limpar_cache_negativo()
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _login(client, monkeypatch, steamid="76561198000000099"):
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: steamid)
    monkeypatch.setattr(
        "lodout.public_site.account.fetch_public_profile",
        lambda sid: {"name": "Teste", "avatar_url": None})
    login_resp = client.get("/login")
    openid_params = parse_qs(urlsplit(login_resp.headers["Location"]).query)
    return_to = openid_params["openid.return_to"][0]
    query = {k: v[0] for k, v in parse_qs(urlsplit(return_to).query).items()}
    query.update({"openid.mode": "id_res", "openid.return_to": return_to})
    client.get("/login/callback", query_string=query)


def _csrf(client, rota="/conta/watchlist") -> str:
    import re
    html = client.get(rota).data.decode("utf-8")
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert m
    return m.group(1)


# ── icon_cache: ENAMETOOLONG, validação, cache negativo e trava in-flight ──

def test_icon_cache_hash_longo_nao_da_enametoolong(client, monkeypatch, tmp_path):
    hash_longo = "A" * 350
    chamadas = []

    class _Resp404:
        status_code = 404
        content = b""
        headers = {"content-type": "text/html"}

    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, **kw: chamadas.append(url) or _Resp404())

    # Rota não pode retornar 500 por ENAMETOOLONG; cai no fallback 302
    resp = client.get(f"/icone/{hash_longo}.webp")
    assert resp.status_code == 302
    assert len(chamadas) == 1

    # Cache negativo impede novo hit no CDN em seguida
    resp2 = client.get(f"/icone/{hash_longo}.webp")
    assert resp2.status_code == 302
    assert len(chamadas) == 1

    # Com imagem válida e cache negativo limpo, grava sob nome curto seguro
    icon_cache.limpar_cache_negativo()
    png = _png_minimo()

    class _RespOk:
        status_code = 200
        content = png
        headers = {"content-type": "image/png"}

    monkeypatch.setattr(httpx, "get", lambda url, **kw: _RespOk())
    dados = icon_cache.obter(hash_longo, 192)
    assert dados is not None and dados[:4] == b"RIFF"
    caminho = icon_cache._caminho(hash_longo, 192)
    assert len(caminho.name) < 64
    assert caminho.exists()


def test_icon_cache_rejeita_content_type_e_tamanho(monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    icon_cache.limpar_cache_negativo()
    import httpx

    class _RespHtml:
        status_code = 200
        content = _png_minimo()
        headers = {"content-type": "text/html; charset=utf-8"}

    monkeypatch.setattr(httpx, "get", lambda url, **kw: _RespHtml())
    assert icon_cache.obter("htmlfake") is None

    class _RespGrande:
        status_code = 200
        content = b"x" * (icon_cache._MAX_DOWNLOAD_BYTES + 1)
        headers = {"content-type": "image/png"}

    monkeypatch.setattr(httpx, "get", lambda url, **kw: _RespGrande())
    assert icon_cache.obter("grandefake") is None


def test_icon_cache_trava_inflight_faz_um_unico_download(monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    icon_cache.limpar_cache_negativo()
    png = _png_minimo()
    chamadas = []
    entrou = threading.Event()
    liberar = threading.Event()

    class _RespOk:
        status_code = 200
        content = png
        headers = {"content-type": "image/png"}

    def _get(url, **kw):
        chamadas.append(url)
        entrou.set()
        liberar.wait(timeout=2.0)
        return _RespOk()

    import httpx
    monkeypatch.setattr(httpx, "get", _get)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(icon_cache.obter, "concorrente123", 192) for _ in range(4)]
        assert entrou.wait(timeout=2.0)
        time.sleep(0.05)
        liberar.set()
        res = [f.result() for f in futs]

    assert all(r is not None and r[:4] == b"RIFF" for r in res)
    assert len(chamadas) == 1
    assert icon_cache._INFLIGHT == {}


# ── discord_notify + user_webhook + watchlist_routes ─────────────────────

def test_discord_url_valida_rejeita_traversal_newline_e_unicode():
    assert discord_notify.url_valida("https://discord.com/api/webhooks/123/abc_DEF-9") is True
    assert discord_notify.url_valida("https://discord.com/api/webhooks/123/abc\n") is False
    assert discord_notify.url_valida("https://discord.com/api/webhooks/123/..token") is False
    assert discord_notify.url_valida("https://discord.com/api/webhooks/123/tôken") is False


def test_discord_notify_sem_redirect_e_log_sem_vazar_url(monkeypatch, caplog):
    kwargs_usados = {}
    segredo = "https://discord.com/api/webhooks/999/SEGREDO_TOKEN_XYZ"

    class _FakeResp:
        status_code = 429

    class _FakeClient:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def post(self, url, json=None):
            return _FakeResp()

    def _client(**kw):
        kwargs_usados.update(kw)
        return _FakeClient()

    monkeypatch.setattr("httpx.Client", _client)
    with caplog.at_level(logging.WARNING, logger="lodout.public_site.discord_notify"):
        assert discord_notify.enviar(segredo, "msg") is False
    assert kwargs_usados.get("follow_redirects") is False
    assert any("429" in r.message for r in caplog.records)
    assert all("SEGREDO_TOKEN_XYZ" not in r.message for r in caplog.records)


def test_watchlist_agrupa_alertas_em_um_envio_e_faz_backoff_em_falha(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 1_700_000_000.0, "category": "Rifles", "results": [
                {"name": "Item A", "score": 80, "price": 10.0},
                {"name": "Item B", "score": 80, "price": 10.0},
                {"name": "Item C", "score": 80, "price": 10.0},
            ]})
    _login(client, monkeypatch)
    token = _csrf(client)
    hook = "https://discord.com/api/webhooks/123/tokenABC"
    client.post("/conta/watchlist/webhook", data={"webhook_url": hook, "csrf_token": token})
    for nome in ("Item A", "Item B", "Item C"):
        client.post("/conta/watchlist", data={"name": nome, "target": "50", "csrf_token": token})

    # Primeiro envio falha -> registra backoff e não reenvia no próximo reload
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.watchlist_routes.discord_notify.enviar",
        lambda url, texto: chamadas.append((url, texto)) or False)
    client.get("/conta/watchlist")
    assert len(chamadas) == 1
    assert "3 alertas disparados" in chamadas[0][1]

    # Reload imediato respeita backoff: 0 chamadas
    client.get("/conta/watchlist")
    assert len(chamadas) == 1


def test_watchlist_limite_max_items(client, monkeypatch):
    _login(client, monkeypatch)
    sid = "76561198000000099"
    # Preenche exatamente o limite
    user_store.save_user_json(
        sid, "watchlist",
        [{"name": f"Item {i}", "target": 0.0, "triggered": False,
          "added_ts": 1.0, "rules": {}, "triggered_rules": []}
         for i in range(user_watchlist.MAX_ITEMS)],
    )
    # add_item direto não ultrapassa o limite
    res = user_watchlist.add_item(sid, "Extra Direto")
    assert len(res) == user_watchlist.MAX_ITEMS

    # Rota POST informa erro amigável
    token = _csrf(client)
    resp = client.post(
        "/conta/watchlist",
        data={"name": "Extra Rota", "csrf_token": token},
        follow_redirects=True,
    )
    assert f"Limite de {user_watchlist.MAX_ITEMS}".encode("utf-8") in resp.data
    assert len(user_watchlist.load_items(sid)) == user_watchlist.MAX_ITEMS


# ── user_vendidos / history_routes / user_trocas / recuperar / history ───

def test_desfazer_venda_duplo_clique_nao_duplica_lote(client, monkeypatch):
    _login(client, monkeypatch)
    sid = "76561198000000099"
    v1 = user_vendidos.adicionar(sid, "AK-47 | Redline (Field-Tested)", 50.0, 80.0, 1)
    v2 = user_vendidos.adicionar(sid, "AWP | Asiimov (Field-Tested)", 100.0, 150.0, 1)
    assert v1.get("id") and v2.get("id") and v1["id"] != v2["id"]

    token = _csrf(client, rota="/conta/historico")
    # Desfaz v1 duas vezes (como duplo clique): só devolve 1 lote e v2 permanece intacta!
    payload = {
        "csrf_token": token,
        "venda_id": v1["id"],
        "venda_name": v1["name"],
        "venda_ts": str(v1["sell_ts"]),
    }
    r1 = client.post("/conta/historico/vendidos/0/desfazer", data=payload)
    r2 = client.post("/conta/historico/vendidos/0/desfazer", data=payload)
    assert r1.status_code == 302
    assert r2.status_code == 302

    restantes = user_vendidos.load(sid)
    assert len(restantes) == 1
    assert restantes[0]["id"] == v2["id"]
    posicoes = user_portfolio.load_positions(sid)
    assert len(posicoes) == 1
    assert posicoes[0]["name"] == "AK-47 | Redline (Field-Tested)"


def test_migrar_trades_antigos_sem_dados_nao_abre_begin_immediate(tmp_path, monkeypatch):
    p = tmp_path / "t.db"
    executados = []
    real_connect = db.connect

    class _SpyConn:
        def __init__(self, conn):
            self._conn = conn
        def __getattr__(self, name):
            return getattr(self._conn, name)
        @property
        def isolation_level(self):
            return self._conn.isolation_level
        @isolation_level.setter
        def isolation_level(self, val):
            self._conn.isolation_level = val
        def execute(self, sql, *args):
            executados.append(sql)
            return self._conn.execute(sql, *args)

    monkeypatch.setattr(db, "connect", lambda path=None: _SpyConn(real_connect(path)))
    assert user_trocas.migrar_trades_antigos("sid-vazio", path=p) == 0
    assert not any("BEGIN IMMEDIATE" in s for s in executados)


def test_recuperar_ignorados_e_user_history_atomicos(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "h.db")
    sid = "76561198000000077"
    recuperar_posicoes.ignorar(sid, ["Item 1", "Item 2"])
    assert recuperar_posicoes.ignorados(sid) == {"Item 1", "Item 2"}
    recuperar_posicoes.deixar_de_ignorar(sid, "Item 1")
    assert recuperar_posicoes.ignorados(sid) == {"Item 2"}

    s1 = user_history.record_if_changed(sid, 100.0, now=10.0)
    s2 = user_history.record_if_changed(sid, 100.0, now=20.0)
    s3 = user_history.record_if_changed(sid, 120.0, now=30.0)
    assert len(s1) == 1 and len(s2) == 1 and len(s3) == 2


# ── conta.js / busca_topo.js / Dockerfile ────────────────────────────────

def test_conta_js_usa_ler_reais_e_busca_topo_respeita_atalho():
    raiz = Path(__file__).resolve().parent.parent
    conta_js = (raiz / "lodout/public_site/static/conta.js").read_text(encoding="utf-8")
    assert "function lerReais(" in conta_js
    assert 'valor.replace(/R\\$|\\s/g, "").replace(/\\./g, "")' not in conta_js
    assert 'campoCusto.value.replace(/\\./g, "")' not in conta_js

    busca_js = (raiz / "lodout/public_site/static/busca_topo.js").read_text(encoding="utf-8")
    assert "[data-conta-busca]" in busca_js

    dockerfile = (raiz / "Dockerfile.public-site").read_text(encoding="utf-8")
    assert "CMD exec gunicorn" in dockerfile
