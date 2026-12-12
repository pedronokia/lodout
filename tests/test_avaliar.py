"""Regressões do avaliador público de inventário."""
from __future__ import annotations

from pathlib import Path

from lodout import steam_api
from lodout.public_site import server


def test_avaliar_inventario_timeout_tem_mensagem_amigavel(monkeypatch):
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: False)
    monkeypatch.setattr(
        steam_api, "fetch_inventory",
        lambda steamid, timeout_s=None: (steam_api.INV_TIMEOUT, []),
    )

    resultado = server._avaliar_inventario("76561198000000000")

    assert resultado["erro"] == "steam_timeout"
    assert "não respondeu a tempo" in resultado["mensagem"]


def test_avaliar_mostra_progresso_e_carrega_js():
    app = server.create_app()
    app.config["TESTING"] = True
    html = app.test_client().get("/avaliar").data.decode("utf-8")

    assert 'data-avaliar-progresso' in html
    assert 'data-avaliar-aguarde=' in html
    assert 'static/avaliar.js' in html

    js = (Path(server.__file__).parent / "static" / "avaliar.js").read_text(
        encoding="utf-8")
    assert 'form.setAttribute("aria-busy", "true")' in js
    assert 'progresso.textContent' in js
    assert "botao.disabled = true" not in js
    assert 'form.dataset.avaliando' in js


def test_avaliar_entrada_invalida_mostra_erro_no_frontend():
    # Desde 11/12 o /id/ é aceito (tests/test_perfil_steam.py); um
    # endereço que não é de perfil continua recebendo a explicação.
    app = server.create_app()
    app.config["TESTING"] = True
    r = app.test_client().post(
        "/avaliar",
        data={"steam_input": "https://steamcommunity.com/groups/lodout"},
    )

    assert r.status_code == 200
    html = r.data.decode("utf-8")
    assert "Cole o link do inventário público da Steam" in html
    assert "data-avaliar-progresso" in html


def test_avaliar_mostra_imagem_real_de_cada_item_e_quadro_vazio_sem_imagem(
        monkeypatch):
    """12/12: o template montava /static/icone/<hash>.webp, que não existe
    (404, miniaturas quebradas). A imagem vem da rota /icone/<hash>.webp:
    da coleta, senão do catálogo, senão do hash do próprio inventário.
    Sem hash nenhum, só o quadro vazio, sem <img>."""
    from lodout import scan_store
    from lodout.public_site import catalogo, leituras_inventario

    itens = [
        {"name": "AK-47 | Redline (Field-Tested)", "quantity": 1,
         "icon": "hashDoInventarioAK"},
        {"name": "Item Na Coleta", "quantity": 1, "icon": "hashInvColeta"},
        {"name": "Item Do Catalogo", "quantity": 1, "icon": None},
        {"name": "Item Sem Imagem", "quantity": 2, "icon": None},
    ]
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: False)
    monkeypatch.setattr(leituras_inventario, "ler",
                        lambda steamid, origem: (steam_api.INV_OK, itens))
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: {
        "ts": None,
        "results": [{"name": "Item Na Coleta", "price": 10.0,
                     "icon": "hashDaColeta", "name_color": "eb4b4b"}],
    })
    monkeypatch.setattr(catalogo, "precos", lambda nomes: {})
    monkeypatch.setattr(catalogo, "metadados", lambda nomes: {
        "Item Do Catalogo": {"icon": "hashDoCatalogo", "raridade": "milspec"}})
    server._AVALIAR_CACHE.clear()

    app = server.create_app()
    app.config["TESTING"] = True
    r = app.test_client().post(
        "/avaliar", data={"steam_input": "76561198000000123"})
    server._AVALIAR_CACHE.clear()
    html = r.data.decode("utf-8")

    assert r.status_code == 200
    assert "/static/icone/" not in html
    assert "/icone/hashDoInventarioAK.webp" in html
    assert "/icone/hashDaColeta.webp" in html
    assert "/icone/hashInvColeta.webp" not in html
    assert "/icone/hashDoCatalogo.webp" in html
    assert "raridade-covert" in html
    # 3 itens com imagem, 4 quadros (o sem imagem fica com o placeholder).
    tabela = html[html.index("avaliar-tabela"):]
    assert tabela.count('class="icone-item"') == 3
    assert tabela.count("icone-item-placeholder") == 4
