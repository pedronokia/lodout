"""Testes da estrutura de afiliados (lojas parceiras, `/ir/<slug>` e `/admin`)."""
from __future__ import annotations

import json
import time
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from lodout import scan_store
from lodout.public_site import afiliados, catalogo, server


CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
          "Version/18.0 Mobile/15E148 Safari/604.1")
CLIQUE = {"User-Agent": CHROME, "Sec-Fetch-Site": "same-origin",
          "Sec-Fetch-Mode": "navigate", "Sec-Fetch-User": "?1"}


@pytest.fixture
def _sem_env_afiliados(monkeypatch):
    for spec in afiliados.PARCEIROS:
        monkeypatch.delenv("LODOUT_" + spec["env"], raising=False)
        if spec.get("env_cupom"):
            monkeypatch.delenv("LODOUT_" + spec["env_cupom"], raising=False)


@pytest.fixture
def client(_sem_env_afiliados, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "")
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _salvar_scan_minimo(tmp_path, monkeypatch, nome="AK-47 | Redline (Field-Tested)"):
    original_load = scan_store.load_last_scan
    p = tmp_path / "scanner_last.json"
    resultados = [
        {
            "name": nome,
            "score": 82,
            "price": 120.5,
            "case_label": "Operation Phoenix Weapon Case",
            "pump_risk": {"level": "low"},
            "breakdown": [{"factor": "book", "delta": 20, "label": "Mais gente querendo comprar"}],
        }
    ]
    scan_store.save_last_scan("Rifles", resultados, path=p)
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original_load(path=p))


def test_padrao_sem_env_nao_ativa_parceiros(_sem_env_afiliados):
    assert afiliados.ativos() == []
    assert afiliados.links_do_item("AK-47 | Redline (Field-Tested)") == []
    assert afiliados.destino_parceiro("tradeit", "AK-47 | Redline (Field-Tested)") is None
    assert afiliados.destino_parceiro("csfloat", "AK-47 | Redline (Field-Tested)") is None


def test_links_do_item_ignora_nome_vazio(monkeypatch, _sem_env_afiliados):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    assert afiliados.links_do_item("   ") == []


def test_destino_parceiro_gera_deep_links_seguros(monkeypatch, _sem_env_afiliados):
    monkeypatch.setenv("LODOUT_AFILIADO_CSFLOAT", "lodout_cf")
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "lodout_sp")
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout_tr")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout_dm")
    monkeypatch.setenv("LODOUT_AFILIADO_DASHSKINS", "lodout_ds")
    monkeypatch.setenv("LODOUT_AFILIADO_NESHASTORE", "lodout_ns")

    item = "★ Karambit | Doppler & Fade (Factory New)"

    u_cf = urlparse(afiliados.destino_parceiro("csfloat", item))
    assert u_cf.scheme == "https" and u_cf.netloc == "csfloat.com"
    q_cf = parse_qs(u_cf.query)
    assert q_cf["market_hash_name"] == [item]
    assert q_cf["ref"] == ["lodout_cf"]
    assert q_cf["sort_by"] == ["lowest_price"]

    u_sp = urlparse(afiliados.destino_parceiro("skinport", item))
    assert u_sp.netloc == "skinport.com"
    assert parse_qs(u_sp.query) == {"search": [item], "r": ["lodout_sp"]}

    u_tr = urlparse(afiliados.destino_parceiro("tradeit", item))
    assert u_tr.netloc == "tradeit.gg"
    assert parse_qs(u_tr.query) == {"search": [item], "aff": ["lodout_tr"]}

    u_dm = urlparse(afiliados.destino_parceiro("dmarket", item))
    assert u_dm.netloc == "dmarket.com"
    assert parse_qs(u_dm.query) == {"title": [item], "ref": ["lodout_dm"]}

    u_ds = urlparse(afiliados.destino_parceiro("dashskins", item))
    assert u_ds.netloc == "dashskins.com.br"
    assert parse_qs(u_ds.query) == {"search": [item], "ref": ["lodout_ds"]}

    u_ns = urlparse(afiliados.destino_parceiro("neshastore", item))
    assert u_ns.netloc == "neshastore.com"
    assert parse_qs(u_ns.query) == {"search": [item], "ref": ["lodout_ns"]}


def test_cupom_sozinho_ativa_loja_br_sem_ref_vazio(monkeypatch, _sem_env_afiliados):
    monkeypatch.setenv("LODOUT_AFILIADO_DASHSKINS_CUPOM", "LODOUT")
    ativos = afiliados.ativos()
    assert len(ativos) == 1
    assert ativos[0]["slug"] == "dashskins"
    assert ativos[0]["cupom"] == "LODOUT"

    url = afiliados.destino_parceiro("dashskins", "AK-47 | Redline (Field-Tested)")
    parsed = urlparse(url)
    assert parsed.netloc == "dashskins.com.br"
    qs = parse_qs(parsed.query)
    assert qs == {"search": ["AK-47 | Redline (Field-Tested)"]}
    assert "ref" not in qs
    # Sem item e sem ref cai na base_url limpa.
    assert afiliados.destino_parceiro("dashskins", "") == "https://dashskins.com.br/"


def test_aceita_url_inteira_de_afiliado_e_extrai_codigo(monkeypatch, _sem_env_afiliados):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "https://tradeit.gg/?aff=nokia")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "https://dmarket.com?ref=JGW9HIWxn9")
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "https://skinport.com/r/lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_CSFLOAT", "https://csfloat.com/")

    u_tr = urlparse(afiliados.destino_parceiro("tradeit", "AK-47 | Redline (Field-Tested)"))
    assert parse_qs(u_tr.query)["aff"] == ["nokia"]

    u_dm = urlparse(afiliados.destino_parceiro("dmarket", "AK-47 | Redline (Field-Tested)"))
    assert parse_qs(u_dm.query)["ref"] == ["JGW9HIWxn9"]

    u_sp = urlparse(afiliados.destino_parceiro("skinport", "AK-47 | Redline (Field-Tested)"))
    assert parse_qs(u_sp.query)["r"] == ["lodout"]

    # URL sem código nenhum não ativa o parceiro
    assert afiliados.destino_parceiro("csfloat", "AK-47 | Redline (Field-Tested)") is None


def test_destino_parceiro_bloqueia_slug_desconhecido_e_controle(monkeypatch, _sem_env_afiliados):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout\r\nX-Injected: 1")
    assert afiliados.destino_parceiro("evil.com", "AK-47") is None
    assert afiliados.destino_parceiro("", "AK-47") is None

    url = afiliados.destino_parceiro("tradeit", "AK-47\r\nSet-Cookie: x=1")
    assert "\r" not in url and "\n" not in url
    qs = parse_qs(urlparse(url).query)
    assert qs["aff"] == ["lodoutX-Injected: 1"]


def test_contador_cliques_agregado_e_limites(tmp_path):
    p = tmp_path / "afiliados_cliques.json"
    hoje = date(2026, 12, 5)

    # Slug desconhecido é ignorado.
    afiliados.registrar_clique("nao_existe", "Item X", path=p, hoje=hoje)
    assert not p.exists()

    afiliados.registrar_clique("tradeit", "AK-47 | Redline (Field-Tested)", path=p, hoje=hoje)
    afiliados.registrar_clique("tradeit", "AK-47 | Redline (Field-Tested)", path=p, hoje=hoje - timedelta(days=3))
    afiliados.registrar_clique("csfloat", "AWP | Asiimov (Field-Tested)", path=p, hoje=hoje - timedelta(days=15))
    afiliados.registrar_clique("csfloat", "AWP | Asiimov (Field-Tested)", path=p, hoje=hoje - timedelta(days=45))

    res = afiliados.resumo_admin(path=p, hoje=hoje)
    assert res["total"] == 4
    assert res["ultimos_7d"] == 2
    assert res["ultimos_30d"] == 3
    assert dict(res["por_parceiro"]) == {"Tradeit": 2, "CSFloat": 2}
    assert res["por_item"][0] == ("AK-47 | Redline (Field-Tested)", 2)


def test_contador_respeita_teto_de_dias_e_itens(tmp_path):
    p = tmp_path / "afiliados_cliques.json"
    base = date(2026, 1, 1)
    for i in range(95):
        afiliados.registrar_clique("tradeit", f"Item {i}", path=p, hoje=base + timedelta(days=i))
    for i in range(95, 210):
        afiliados.registrar_clique("tradeit", f"Item {i}", path=p, hoje=base + timedelta(days=94))

    bruto = json.loads(p.read_text(encoding="utf-8"))
    assert len(bruto["por_dia"]) == afiliados._CAP_DIAS
    assert len(bruto["por_item"]) == afiliados._CAP_ITENS


def test_item_page_sem_parceiros_nao_renderiza_bloco(client, tmp_path, monkeypatch):
    _salvar_scan_minimo(tmp_path, monkeypatch)
    resp = client.get("/item/AK-47%20%7C%20Redline%20%28Field-Tested%29")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    # 01/01/2027: o rodapé leva a /onde-comprar-skins; aqui vale o bloco da página.
    assert "onde-comprar" not in body.split("<main", 1)[1].split("</main>", 1)[0]
    assert "Outras lojas para pesquisar este item" not in body


def test_item_page_com_parceiros_renderiza_links_sponsored_e_aviso(
    client, tmp_path, monkeypatch
):
    _salvar_scan_minimo(tmp_path, monkeypatch)
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_DASHSKINS_CUPOM", "LODOUT")

    resp = client.get("/item/AK-47%20%7C%20Redline%20%28Field-Tested%29")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Outras lojas para pesquisar este item" in body
    assert 'rel="sponsored noopener noreferrer"' in body
    assert "/ir/tradeit?item=" in body
    assert "/ir/dashskins?item=" in body
    assert 'Cupom <code translate="no">LODOUT</code>' in body
    assert "o Lodout recebe comissão, sem custo para você e sem mudar a nota" in body
    assert "CS2" not in body.split("</head>")[1]  # 01/01/2027: a sigla vale no <head>


def test_item_catalogo_com_parceiros_renderiza_bloco(client, tmp_path, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    conn = catalogo.conectar()
    catalogo.gravar(conn, "SMGs", [
        {
            "hash_name": "MP9 | Starlight Protector (Field-Tested)",
            "price": 15.0,
            "listings": 42,
        }
    ])
    conn.close()
    monkeypatch.setenv("LODOUT_AFILIADO_CSFLOAT", "lodout")
    resp = client.get("/item/MP9%20%7C%20Starlight%20Protector%20%28Field-Tested%29")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Outras lojas para pesquisar este item" in body
    assert "/ir/csfloat?item=" in body
    assert 'rel="sponsored noopener noreferrer"' in body


def test_rota_ir_parceiro_redireciona_conta_clique_e_nega_inativo(
    client, monkeypatch
):
    # Inativo -> 404
    r_inativo = client.get("/ir/tradeit?item=AK-47")
    assert r_inativo.status_code == 404

    # Desconhecido -> 404 (sem open redirect)
    r_desc = client.get("/ir/https://evil.example?item=AK-47")
    assert r_desc.status_code == 404

    # Ativo -> 302 com cabeçalhos de privacidade/SEO e +1 clique
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout_tr")
    r_ok = client.get("/ir/tradeit?item=AK-47%20%7C%20Redline%20%28Field-Tested%29", headers=CLIQUE)
    assert r_ok.status_code == 302
    assert r_ok.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert r_ok.headers["Cache-Control"] == "no-store"
    assert r_ok.headers["Referrer-Policy"] == "no-referrer"
    loc = urlparse(r_ok.headers["Location"])
    assert loc.netloc == "tradeit.gg"
    assert parse_qs(loc.query)["aff"] == ["lodout_tr"]

    # HEAD não soma clique duplicado
    r_head = client.head("/ir/tradeit?item=AK-47%20%7C%20Redline%20%28Field-Tested%29")
    assert r_head.status_code == 200 and "Location" not in r_head.headers

    res = afiliados.resumo_admin()
    assert res["total"] == 1
    assert res["por_parceiro"] == [("Tradeit", 1)]


def test_robots_txt_bloqueia_rota_ir(client):
    corpo = client.get("/robots.txt").data.decode("utf-8")
    assert "Disallow: /ir\n" in corpo


def test_admin_exibe_secao_de_parceiros_e_cliques(monkeypatch, _sem_env_afiliados):
    from werkzeug.security import generate_password_hash

    monkeypatch.setattr(
        server, "_ADMIN_PASSWORD_HASH", generate_password_hash("segredo-teste")
    )
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    # Dispara 1 clique antes de abrir o admin
    assert c.get("/ir/tradeit?item=AWP%20%7C%20Redline%20%28Field-Tested%29", headers=CLIQUE).status_code == 302

    r_login = c.post("/admin/login", data={"senha": "segredo-teste"})
    assert r_login.status_code == 302

    body = c.get("/admin").data.decode("utf-8")
    assert "Cliques em lojas parceiras" in body
    assert "Tradeit" in body
    assert "AWP | Redline (Field-Tested)" in body


def test_comparar_exibe_parceiros_so_quando_ativos(client, tmp_path, monkeypatch):
    _salvar_scan_minimo(tmp_path, monkeypatch)
    url = "/comparar?nomes=AK-47%20%7C%20Redline%20%28Field-Tested%29"

    sem = client.get(url).data.decode("utf-8")
    assert "linha-comparar-parceiros" not in sem

    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "nokia")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "JGW9HIWxn9")
    com = client.get(url).data.decode("utf-8")
    assert "linha-comparar-parceiros" in com
    assert "Outras lojas" in com
    assert "/ir/tradeit?item=" in com
    assert "/ir/dmarket?item=" in com
    assert 'rel="sponsored noopener noreferrer"' in com


def test_favoritos_e_recompensas_exibem_parceiros_so_quando_ativos(
    client, tmp_path, monkeypatch
):
    from lodout.public_site import user_store, user_watchlist

    _salvar_scan_minimo(tmp_path, monkeypatch)
    steamid = "76561198000000123"
    user_store.upsert_user(steamid, "Tester", "")
    user_watchlist.add_item(steamid, "AK-47 | Redline (Field-Tested)")
    with client.session_transaction() as sess:
        sess["steamid"] = steamid

    # Sem env: nada aparece
    fav_sem = client.get("/conta/favoritos").data.decode("utf-8")
    assert "parceiros-chips-watchlist" not in fav_sem
    rec_sem = client.get("/conta/recompensas").data.decode("utf-8")
    assert "recompensas-parceiros" not in rec_sem

    # Com env: chips nos favoritos + bloco informativo (sem travar borda) em recompensas
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "nokia")
    fav_com = client.get("/conta/favoritos").data.decode("utf-8")
    assert "parceiros-chips-watchlist" in fav_com
    assert "/ir/tradeit?item=" in fav_com
    assert 'rel="sponsored noopener noreferrer"' in fav_com

    rec_com = client.get("/conta/recompensas").data.decode("utf-8")
    assert "recompensas-parceiros" in rec_com
    assert 'href="/ir/tradeit"' in rec_com
    assert "não desbloqueiam bordas" in rec_com
    assert 'rel="sponsored noopener noreferrer"' in rec_com


def test_site_de_abertura_de_caixas_nao_e_parceiro(client, tmp_path, monkeypatch):
    """28/12, com o ok do usuário: a Key-Drop saiu. Mesmo com o código ainda
    guardado no servidor, ela não aparece e o link antigo não leva a lugar nenhum."""
    _salvar_scan_minimo(tmp_path, monkeypatch)
    monkeypatch.setenv("LODOUT_AFILIADO_KEYDROP", "SO_CODIGO")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    url = "/item/AK-47%20%7C%20Redline%20%28Field-Tested%29"
    for pagina in (url, "/transparencia", "/comparar"):
        assert "key-drop" not in client.get(pagina).data.decode("utf-8").lower()
    assert "/ir/dmarket" in client.get(url).data.decode("utf-8")
    assert client.get("/ir/keydrop", headers=CLIQUE).status_code == 404


def test_so_clique_de_pessoa_vai_direto():
    """28/12: 116.972 cliques eram quase todos de robô."""
    sem = lambda d, *k: {a: b for a, b in d.items() if a not in k}
    assert afiliados.clique_de_pessoa(CLIQUE)
    # Safari não manda Sec-Fetch-User (MDN, lido em 28/12).
    assert afiliados.clique_de_pessoa({**sem(CLIQUE, "Sec-Fetch-User"), "User-Agent": IPHONE})
    assert not afiliados.clique_de_pessoa(sem(CLIQUE, "Sec-Fetch-User"))
    # Quem já visitou: o service worker refaz o pedido e apaga o User.
    assert afiliados.clique_de_pessoa({**sem(CLIQUE, "Sec-Fetch-User"), "Sec-Fetch-Dest": "empty"})
    assert not afiliados.clique_de_pessoa({**sem(CLIQUE, "Sec-Fetch-User"), "Sec-Fetch-Dest": "document"})
    assert not afiliados.clique_de_pessoa({"User-Agent": CHROME})
    assert not afiliados.clique_de_pessoa({**CLIQUE, "Sec-Fetch-Site": "none"})
    assert not afiliados.clique_de_pessoa({**CLIQUE, "User-Agent": "Mozilla/5.0 (compatible; bingbot/2.0)"})


def test_service_worker_nao_mexe_nos_links_das_lojas(client):
    sw = client.get("/sw.js").get_data(as_text=True)
    assert 0 < sw.index('indexOf("/ir/") === 0') < sw.index('mode === "navigate"')


def test_robo_para_no_botao_e_pessoa_segue_por_ele(client, monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout_tr")
    url = "/ir/tradeit?item=AK-47%20%7C%20Redline%20%28Field-Tested%29"
    r = client.get(url, headers={"User-Agent": CHROME})
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and r.headers["X-Robots-Tag"] == "noindex, nofollow"
    assert "Continuar para a loja" in html and "<form method=\"post\">" in html
    # Nada do endereço da loja nem do código para o robô achar.
    assert "tradeit.gg" not in html and "lodout_tr" not in html
    assert afiliados.resumo_admin()["total"] == 0

    ok = client.post(url, headers={"User-Agent": CHROME})
    corpo = ok.get_data(as_text=True)
    assert ok.status_code == 200 and "http-equiv=\"refresh\"" in corpo
    assert "tradeit.gg" in corpo and "aff=lodout_tr" in corpo
    res = afiliados.resumo_admin()
    assert (res["total"], res["pelo_botao"], res["barrados"]) == (1, 1, 1)

    fora = client.post(url, headers={"User-Agent": CHROME, "Sec-Fetch-Site": "cross-site"})
    assert "tradeit.gg" not in fora.get_data(as_text=True)
    assert afiliados.resumo_admin()["total"] == 1


def test_pagina_do_botao_em_ingles_e_fora_da_contagem_de_acessos(client, monkeypatch):
    from lodout.public_site import visits
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "x")
    monkeypatch.setattr(visits, "registrar_unico", lambda *a, **k: pytest.fail("contou robô"))
    client.set_cookie("pref_idioma", "en")
    html = client.get("/ir/tradeit", headers={"User-Agent": CHROME}).get_data(as_text=True)
    assert "Continue to the store" in html and "only in Portuguese" not in html


# --- Skins.com (29/12): compra a skin na hora; o link abre a página inicial ---

def test_skinscom_usa_o_link_de_indicacao(_sem_env_afiliados, monkeypatch):
    for valor in ("lodout", "https://skins.com/r/lodout"):
        monkeypatch.setenv("LODOUT_AFILIADO_SKINSCOM", valor)
        assert afiliados.destino_parceiro("skinscom", "AK-47 | Redline (Field-Tested)") \
            == "https://skins.com/r/lodout"
    monkeypatch.setenv("LODOUT_AFILIADO_SKINSCOM", "a/../b?x")
    assert afiliados.destino_parceiro("skinscom") == "https://skins.com/r/a%2F..%2Fb%3Fx"


def test_skinscom_no_item_sem_prometer_a_skin(client, tmp_path, monkeypatch):
    nome = "AK-47 | Redline (Field-Tested)"
    _salvar_scan_minimo(tmp_path, monkeypatch, nome)
    monkeypatch.setenv("LODOUT_AFILIADO_SKINSCOM", "lodout")
    corpo = client.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)").get_data(as_text=True)
    # 31/12 (pedido do usuário: "verdade curta na superfície, prova atrás de um
    # toque"): o botão "Abrir a loja" já diz que não é a página da skin.
    assert "/ir/skinscom" in corpo and "Abre a página inicial da loja" not in corpo
    assert "Abrir a loja" in corpo and "link de afiliado" not in corpo  # 02/01/2027: sem a etiqueta, a pedido do usuário
    # "Ver a skin X em Skins.com" seria falso: fica fora desses atalhos.
    assert [p["slug"] for p in afiliados.com_busca_por_item()] == []


def test_transparencia_diz_de_onde_vem_a_comissao(client, monkeypatch):
    frase = "Na Skins.com, a comissão vem só de quem vende"
    assert frase not in client.get("/transparencia").get_data(as_text=True)
    monkeypatch.setenv("LODOUT_AFILIADO_SKINSCOM", "lodout")
    corpo = client.get("/transparencia").get_data(as_text=True)
    assert frase in corpo and "Skins.com</strong>" in corpo
    assert "regras públicas" not in corpo
