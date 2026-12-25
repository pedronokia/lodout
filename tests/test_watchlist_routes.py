"""Testes das rotas de watchlist pessoal -- Flask test client.

Mesmo padrão de `test_account_routes.py`: `db._DB_PATH` monkeypatchado.
Preço/volume/oferta/score mockados -- a avaliação de regras em si já é
testada em `tests/test_alerts.py`; aqui só confirmamos que a rota liga
tudo certo.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

import pytest

from lodout.public_site import db, watchlist_routes
from lodout.public_site.server import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "public_site.db")

    class _FakeCache:
        def get(self, name, now=None):
            return {"AK-47": 10.0, "M4A4": 100.0}.get(name)

    monkeypatch.setattr(watchlist_routes, "PriceCache", _FakeCache)
    monkeypatch.setattr(
        "lodout.signals.load_item_volume", lambda name: [])
    monkeypatch.setattr(
        "lodout.signals.load_item_supply", lambda name: [])
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: None)

    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _login(client, monkeypatch, steamid="76561198000000000"):
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: steamid)
    monkeypatch.setattr(
        "lodout.public_site.account.fetch_public_profile",
        lambda sid: {"name": "Fulano", "avatar_url": None})
    login_resp = client.get("/login")
    openid_params = parse_qs(urlsplit(login_resp.headers["Location"]).query)
    return_to = openid_params["openid.return_to"][0]
    query = {
        key: values[0]
        for key, values in parse_qs(urlsplit(return_to).query).items()
    }
    query.update({"openid.mode": "id_res", "openid.return_to": return_to})
    client.get("/login/callback", query_string=query)


def _csrf_token(client):
    html = client.get("/conta/watchlist").data.decode("utf-8")
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1)


def test_listar_sem_login_redireciona(client):
    resp = client.get("/conta/watchlist")
    assert resp.status_code == 302
    assert "/entrar" in resp.headers["Location"]


def test_listar_vazio_mostra_empty_state(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.get("/conta/watchlist")
    assert resp.status_code == 200
    assert "Nenhum item nos favoritos".encode("utf-8") in resp.data


def test_adicionar_item(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": token,
    })
    assert resp.status_code == 302
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "AK-47" in pagina
    assert 'class="tabela-candidatos tabela-cards-mobile tabela-conta-lista"' in pagina
    assert 'class="linha-watchlist"' in pagina
    assert 'data-label="Alertas"' in pagina


def test_item_mostra_icone_raridade_e_nota_do_scan_atual(
        client, monkeypatch):
    """achado 2026-11-07: a watchlist não mostrava ícone nem nota nenhum,
    só o nome em texto puro -- a conta não passava pelo enriquecimento
    de _candidatos_filtrados (home/ranking/comparar/item), então ficou
    "pra trás" nas melhorias visuais. Cruza pelo nome com o scan atual
    (mesmo padrão de ranking_page -- ver raridade.icone_raridade)."""
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 0.0, "category": "Facas", "results": [
                {"name": "AK-47", "score": 77, "icon": "hash-ak",
                 "name_color": "EB4B4B"},
            ]})
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": token,
    })
    body = client.get("/conta/watchlist").data.decode("utf-8")
    assert "icone-item-quadro-compacto" in body
    assert "icone-item-quadro-com-imagem" in body
    assert "raridade-covert" in body
    assert '<span class="nota-numero">77</span>' in body


def test_item_sem_scan_atual_nao_mostra_icone_nem_quebra(
        client, monkeypatch):
    """Item fora do scan atual (fixture já faz load_last_scan -> None por
    padrão) cai pro mesmo placeholder sem borda/nota que a home já
    trata -- não quebra a página."""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": token,
    })
    body = client.get("/conta/watchlist").data.decode("utf-8")
    assert "AK-47" in body
    assert "raridade-" not in body
    assert "nota-numero" not in body


def test_adicionar_sem_csrf_falha(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.post("/conta/watchlist", data={"name": "AK-47"})
    assert resp.status_code == 403


def test_item_sem_regra_mostra_sem_gatilho(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "0", "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "nenhum alerta disparado" in pagina
    assert 'class="badge-disparado"' not in pagina


def test_price_below_dispara(client, monkeypatch):
    """AK-47 custa 10.0 no cache fake; alvo 15 deve disparar."""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert 'class="badge-disparado"' in pagina


def test_price_below_nao_dispara_quando_preco_acima(client, monkeypatch):
    """M4A4 custa 100.0 no cache fake; alvo 5 nao deve disparar."""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "M4A4", "target": "5.00", "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "nenhum alerta disparado" in pagina


def test_alvo_invalido_nao_cria_item_e_mostra_erro(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "abc", "csrf_token": token,
    })
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "O preço-alvo precisa ser um número válido e igual ou maior que zero" in pagina
    assert "Nenhum item nos favoritos ainda" in pagina


def test_editar_regras(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "csrf_token": token,
    })
    client.post("/conta/watchlist/AK-47/regras", data={
        "price_drop_pct": "10", "baseline_price": "20", "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "queda de 10%" in pagina


def test_regra_invalida_preserva_regras_existentes(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "csrf_token": token,
    })
    client.post("/conta/watchlist/AK-47/regras", data={
        "price_drop_pct": "10", "baseline_price": "20",
        "csrf_token": token,
    })
    resp = client.post("/conta/watchlist/AK-47/regras", data={
        "price_drop_pct": "abc", "baseline_price": "30",
        "csrf_token": token,
    })
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "Alertas não salvos" in pagina
    assert "queda de 10%" in pagina


def test_remover_item(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "csrf_token": token,
    })
    client.post("/conta/watchlist/AK-47/remover", data={"csrf_token": token})
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "Nenhum item nos favoritos".encode("utf-8") in pagina.encode("utf-8")


def test_itens_isolados_entre_contas(client, monkeypatch):
    _login(client, monkeypatch, steamid="111")
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "ItemDoUmNaWatchlist", "csrf_token": token,
    })
    client.get("/logout")
    _login(client, monkeypatch, steamid="222")
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    # Nome único: o exemplo do campo ("ex.: AK-47 | Redline…") não
    # pode ser confundido com um item de outra conta.
    assert "ItemDoUmNaWatchlist" not in pagina


# ── webhook Discord ──────────────────────────────────────────

_WEBHOOK_OK = "https://discord.com/api/webhooks/111/abcDEF"


def test_salvar_webhook(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist/webhook", data={
        "webhook_url": _WEBHOOK_OK, "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert _WEBHOOK_OK in pagina


def test_salvar_webhook_url_invalida_nao_salva(client, monkeypatch):
    # Caso que motivou a correção (SSRF): uma URL que não é um webhook
    # de verdade da Discord não pode ser persistida.
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/watchlist/webhook", data={
        "webhook_url": "http://169.254.169.254/latest/meta-data/",
        "csrf_token": token,
    })
    assert resp.status_code == 302
    assert "erro_webhook" in resp.headers["Location"]
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "169.254.169.254" not in pagina
    assert "não parece um webhook" in pagina


def test_webhook_isolado_entre_contas(client, monkeypatch):
    _login(client, monkeypatch, steamid="111")
    token = _csrf_token(client)
    client.post("/conta/watchlist/webhook", data={
        "webhook_url": "https://discord.com/api/webhooks/111/hook-111",
        "csrf_token": token,
    })
    client.get("/logout")
    _login(client, monkeypatch, steamid="222")
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "hook-111" not in pagina


def test_item_disparado_envia_webhook(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.watchlist_routes.discord_notify.enviar",
        lambda url, texto: chamadas.append((url, texto)) or True)
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist/webhook", data={
        "webhook_url": _WEBHOOK_OK, "csrf_token": token,
    })
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "50", "csrf_token": token,
    })
    client.get("/conta/watchlist")
    assert len(chamadas) == 1
    assert chamadas[0][0] == _WEBHOOK_OK


def test_item_nao_disparado_nao_envia_webhook(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.watchlist_routes.discord_notify.enviar",
        lambda url, texto: chamadas.append((url, texto)) or True)
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist/webhook", data={
        "webhook_url": _WEBHOOK_OK, "csrf_token": token,
    })
    # AK-47 preco = 10.0, target bem abaixo -- nao dispara
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "1", "csrf_token": token,
    })
    client.get("/conta/watchlist")
    assert chamadas == []


def test_sem_webhook_configurado_nao_tenta_enviar(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.watchlist_routes.discord_notify.enviar",
        lambda url, texto: chamadas.append((url, texto)) or True)
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "50", "csrf_token": token,
    })
    client.get("/conta/watchlist")
    assert chamadas == []


def test_listar_busca_webhook_url_uma_vez_so(client, monkeypatch):
    """get_webhook_url abre uma conexão SQLite por chamada (db.connect
    via user_store.load_user_json) -- listar() buscava duas vezes na
    mesma requisição (uma pra _notificar_discord, outra pro template).
    Corrigido pra buscar uma vez e reaproveitar."""
    chamadas = []
    original = watchlist_routes.user_webhook.get_webhook_url

    def _contada(steamid, path=None):
        chamadas.append(steamid)
        return original(steamid, path=path)

    monkeypatch.setattr(
        watchlist_routes.user_webhook, "get_webhook_url", _contada)
    _login(client, monkeypatch)
    _csrf_token(client)  # já conta 1 GET -- reseta antes da medição
    chamadas.clear()
    client.get("/conta/watchlist")
    assert len(chamadas) == 1


def test_watchlist_usa_preco_e_imagem_do_catalogo(client, monkeypatch):
    # 2026-11-15: item fora da coleta aparecia com preço "—" e sem foto.
    from lodout.public_site import catalogo
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "Caixa W", "price": 42.2,
                                      "listings": 5, "name_color": "4b69ff",
                                      "icon": "hash-w"}])
    conn.close()
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "Caixa W", "target": "40,00", "csrf_token": token})
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "R$ 42,20" in pagina
    assert "hash-w" in pagina
    assert 'class="form-inline form-remover" data-nome="Caixa W"' in pagina


def test_alvo_ao_adicionar_aparece_como_alerta(client, monkeypatch):
    """O "alvo" do formulário de adicionar já é um alerta de preço; antes a
    tabela dizia "sem regra" e o formulário de editar vinha vazio (16/11)."""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={"name": "Caixa Alvo", "target": "35,10", "csrf_token": token})
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "preço abaixo de R$ 35,10" in pagina
    assert 'name="price_below" step="0.01" min="0.01" value="35.10"' in pagina


def test_watchlist_sugere_encomenda_copiavel(client, monkeypatch):
    """17/11: a mesma encomenda sugerida do Ranking (um centavo acima da
    maior encomenda da Steam), copiável, no lugar do "encomenda até"."""
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 0.0, "category": "", "results": [
                {"name": "AK-47", "score": 77, "encomenda": {"maior": 8.2, "pedidos": 40}},
            ]})
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": token,
    })
    body = client.get("/conta/watchlist").data.decode("utf-8")
    assert 'data-copiar-preco="8,21"' in body and "<strong>R$ 8,21</strong>" in body
    assert "encomendar por" in body and "encomenda até" not in body
    assert "copiar_preco.js" in body and "data-copiado" in body


def test_watchlist_encomenda_que_nao_paga_a_taxa(client, monkeypatch):
    """24/12: frente da fila a R$ 9,21 num item de R$ 10,00 dá prejuízo na
    revenda (sobram R$ 8,69): diz até quanto compensa, sem botão de copiar."""
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 0.0, "category": "", "results": [
                {"name": "AK-47", "score": 77, "encomenda": {"maior": 9.2, "pedidos": 40}},
            ]})
    _login(client, monkeypatch)
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15.00", "csrf_token": _csrf_token(client),
    })
    body = client.get("/conta/watchlist").data.decode("utf-8")
    assert "encomenda compensa até R$ 8,69" in body
    assert "encomendar por" not in body and 'data-copiar-preco="9,21"' not in body


def test_editar_e_limpar_alvo_inicial_realmente_muda_alerta(client, monkeypatch):
    """Editar ou apagar o preço-alvo criado ao favoritar precisa atualizar e
    desarmar o alerta (antes `target` legado continuava disparando)."""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    # AK-47 vale 10.0 no cache fake; alvo 15 dispara.
    client.post("/conta/watchlist", data={
        "name": "AK-47", "target": "15,00", "csrf_token": token,
    })
    assert 'class="badge-disparado"' in client.get("/conta/watchlist").data.decode("utf-8")

    # Baixar alvo para 8,50 (aceita vírgula decimal): deixa de disparar.
    client.post("/conta/watchlist/AK-47/regras", data={
        "price_below": "8,50", "csrf_token": token,
    })
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "preço abaixo de R$ 8,50" in pagina
    assert 'class="badge-disparado"' not in pagina

    # Apagar todas as regras: alvo some e volta para "Nenhum alerta ainda".
    client.post("/conta/watchlist/AK-47/regras", data={"csrf_token": token})
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "Nenhum alerta ainda" in pagina
    assert 'class="badge-disparado"' not in pagina


def test_watchlist_usa_preco_fresco_da_coleta_e_baseline_do_scan_e_catalogo(
        client, monkeypatch):
    """Em produção `PriceCache` fica vazio: preços da watchlist e baseline
    automático de `price_drop_pct` vêm da coleta (scan_store) e do catálogo."""
    from lodout.public_site import catalogo, user_watchlist
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 1_700_000_000.0, "category": "Rifles", "results": [
                {"name": "Skin Fresca", "score": 82, "price": 123.45},
            ]})
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Caixas", [{"hash_name": "Caixa Cat", "price": 18.5,
                                      "listings": 10, "name_color": "4b69ff",
                                      "icon": "h1"}])
    conn.close()

    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={"name": "Skin Fresca", "csrf_token": token})
    client.post("/conta/watchlist", data={"name": "Caixa Cat", "csrf_token": token})

    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    assert "R$ 123,45" in pagina
    assert "R$ 18,50" in pagina

    # price_drop_pct sem baseline manual herda preço da coleta ou do catálogo.
    client.post("/conta/watchlist/Skin Fresca/regras", data={
        "price_drop_pct": "12,5", "csrf_token": token,
    })
    client.post("/conta/watchlist/Caixa Cat/regras", data={
        "price_drop_pct": "10", "csrf_token": token,
    })
    salvos = {it["name"]: it for it in user_watchlist.load_items("76561198000000000")}
    assert salvos["Skin Fresca"]["baseline_price"] == 123.45
    assert salvos["Skin Fresca"]["rules"]["price_drop_pct"] == 12.5
    assert salvos["Caixa Cat"]["baseline_price"] == 18.5


def test_watchlist_exportar_csv_requer_login(client):
    resp = client.get("/conta/favoritos/tabela.csv")
    assert resp.status_code == 302


def test_watchlist_exportar_csv_formato_e_formula_guard(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/watchlist", data={
        "name": "=HYPERLINK(\"http://evil\")",
        "target": "42,50",
        "csrf_token": token,
    })
    resp = client.get("/conta/favoritos/tabela.csv")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"].startswith("text/csv")
    assert resp.headers["Cache-Control"] == "no-store"
    assert "lodout-favoritos-" in resp.headers["Content-Disposition"]
    corpo = resp.data.decode("utf-8-sig")
    assert "Item;Nome na Steam;Preço hoje;Nota;Avisar abaixo de;Alerta ativo" in corpo
    assert "'=HYPERLINK(" in corpo
    assert "42,50" in corpo

    pagina = client.get("/conta/favoritos").data.decode("utf-8")
    assert "/conta/favoritos/tabela.csv" in pagina
    assert "Exportar CSV" in pagina


def test_favorito_mostra_loja_parceira_mais_barata(client, monkeypatch):
    """07/12: a loja parceira mais barata que a Steam aparece embaixo do
    preço de hoje, como link de parceiro (sponsored)."""
    import time
    from lodout import precos_lojas
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.0)
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    precos_lojas.gravar("dmarket", {"AK-47": (1.5, 10), "M4A4": (30.0, 3)}, time.time())
    _login(client, monkeypatch)
    token = _csrf_token(client)
    for nome in ("AK-47", "M4A4"):
        client.post("/conta/watchlist", data={"name": nome, "target": "15.00", "csrf_token": token})
    pagina = client.get("/conta/watchlist").data.decode("utf-8")
    # AK-47: R$ 7,50 na DMarket < R$ 10 na Steam -> aparece.
    assert 'class="valor-total loja-barata-linha" href="/ir/dmarket?item=AK-47"' in pagina
    assert '<span class="sem-quebra">R$ 7,50</span> <span class="sem-quebra">(US$ 1,50)</span> <span class="sem-quebra">na DMarket</span>' in pagina
    assert 'rel="sponsored noopener noreferrer"' in pagina
    # M4A4: R$ 150 > R$ 100 -> não aparece.
    assert "R$ 150,00" not in pagina


def test_favoritar_de_novo_nao_repete_a_linha(client, monkeypatch):
    """25/12: o 2º "Favoritar" criava outra linha do mesmo item."""
    from lodout.public_site import user_watchlist
    _login(client, monkeypatch)
    sid = "76561198000000000"

    def favoritar(alvo):
        client.post("/conta/watchlist", data={
            "name": "AK-47", "target": alvo, "csrf_token": _csrf_token(client)})
        return user_watchlist.load_items(sid)

    favoritar("15,00")
    itens = favoritar("")
    assert len(itens) == 1 and itens[0]["target"] == 15.0
    itens = favoritar("12,00")
    assert len(itens) == 1 and itens[0]["target"] == 12.0
    assert itens[0]["rules"]["price_below"] == 12.0
    assert "já estava nos favoritos" in client.get("/conta/watchlist").data.decode("utf-8")
