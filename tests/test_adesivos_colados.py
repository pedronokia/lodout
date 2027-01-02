"""Adesivos colados contam na venda sugerida (02/01/2027, pedido do usuário)."""
import html
import json
import re
import time

import pytest

from lodout import adesivos_colados as ac
from lodout import portfolio, steam_api
from lodout.public_site import inventario, user_portfolio, user_store
from tests.test_account_routes import _csrf_token, _login, client  # noqa: F401

MAC = "MAC-10 | Candy Apple (Factory New)"
SEIZED, MARKELOFF = "Sticker | seized | Atlanta 2017", "Sticker | markeloff | Atlanta 2017"
PRECOS = {SEIZED: 27.23, MARKELOFF: 68.10}


def _desc(valor, nome=MAC, inst="1"):
    return {"classid": "c", "instanceid": inst, "market_hash_name": nome, "marketable": 1,
            "descriptions": [{"type": "html", "value": " ", "name": "blank"},
                             {"type": "html", "value": valor, "name": "sticker_info"}]}


_IMAGENS = ('<br><div id="sticker_info"><center><img width=64 src="https://x/a.png" title="Sticker: seized | Atlanta 2017">'
            '<img width=64 src="https://x/b.png" title="Sticker: markeloff | Atlanta 2017">'
            '<br>Sticker: seized | Atlanta 2017, markeloff | Atlanta 2017</center></div>')


def _acc(*niveis):
    return [{"classid": "9", "parent_relationship_properties": [{"propertyid": 4, "float_value": n}]} for n in niveis]


def test_le_nomes_e_raspagem_de_cada_unidade():
    itens = steam_api._parse_items({
        "assets": [{"assetid": "1", "classid": "c", "instanceid": "1", "amount": "1"},
                   {"assetid": "2", "classid": "c", "instanceid": "0", "amount": "1"}],
        "descriptions": [_desc(_IMAGENS), {"classid": "c", "instanceid": "0", "market_hash_name": MAC, "marketable": 1}],
        "asset_properties": [{"assetid": "1", "asset_accessories": _acc("0", "0.68")}]})
    assert len(itens) == 1 and itens[0]["quantity"] == 2
    assert itens[0]["coladas"] == [{"n": ["seized | Atlanta 2017", "markeloff | Atlanta 2017"], "r": [0.0, 0.68]}]


def test_sem_imagens_le_a_linha_e_junta_nome_com_virgula():
    u = ac.ler_unidade(MAC, _desc("Sticker: Hi, My Game Is, seized | Atlanta 2017"), None)
    conhecidos = {"Sticker | Hi, My Game Is", SEIZED}
    assert conhecidos <= set(ac.candidatos(u))
    assert ac.resolver(u, conhecidos) == [("Sticker | Hi, My Game Is", None), (SEIZED, None)]


def test_souvenir_adesivo_solto_e_item_sem_adesivo_ficam_de_fora():
    for nome in ("Souvenir AWP | Dragon Lore (Field-Tested)", SEIZED, "Charm | Sticker Slab"):
        assert ac.ler_unidade(nome, _desc(_IMAGENS), None) is None
    assert ac.ler_unidade(MAC, {"descriptions": [{"name": "description", "value": "Sticker: não é"}]}, None) is None
    assert ac.ler_unidade(MAC, {}, None) is None


def test_soma_uma_parte_e_raspado_menos():
    def soma(*r):
        return ac.acrescimo([(SEIZED, r[0]), (MARKELOFF, r[1])], PRECOS, 5.5)
    assert soma(0.0, 0.0) == soma(None, None) == pytest.approx(95.33 * 0.08 * 0.9, abs=0.01)
    valores = [soma(r, r) for r in (0.0, 0.2, 0.5, 0.9)]
    assert valores == sorted(valores, reverse=True) and valores[-1] > 0


def test_iguais_e_holo_somam_mais_e_baratos_nao_somam():
    holo = "Sticker | X (Holo) | Y 2023"
    p = {SEIZED: 25.0, holo: 25.0, "Sticker | a": 0.5}
    quatro = ac.acrescimo([(SEIZED, 0)] * 4, p, 5.5)
    assert quatro > 2 * ac.acrescimo([(SEIZED, 0)] * 3, p, 5.5)
    assert ac.acrescimo([(holo, 0)] * 4, p, 5.5) > quatro
    assert ac.acrescimo([("Sticker | a", 0)] * 4, p, 5.5) == 0
    assert ac.acrescimo([("Sticker | z", 0)], p, 5.5) == 0
    assert ac.acrescimo([(SEIZED, 0)], p, None) == 0


@pytest.mark.parametrize("total", [1, 9, 11, 99, 101, 999, 1001, 50000])
def test_nunca_soma_o_preco_cheio(total):
    assert 0 < ac.acrescimo([("Sticker | H (Holo)", 0)] * 5, {"Sticker | H (Holo)": total}, 1.0) < total * 5 * 0.35


def test_sincronizar_guarda_e_mantem_os_do_item_anunciado(monkeypatch):
    sid = "76561198000000077"
    u = {"n": ["seized | Atlanta 2017"], "r": [0.0]}
    inv = [{"name": MAC, "quantity": 1, "icon": None, "coladas": [u]}, {"name": "B", "quantity": 1, "icon": None}]
    monkeypatch.setattr(inventario.leituras_inventario, "ler", lambda *a: (steam_api.INV_OK, inv))
    inventario.sincronizar(sid)
    assert inventario.colados(sid) == {MAC: [u]}
    assert all("coladas" not in p for p in user_portfolio.load_positions(sid))
    user_portfolio.update_position_cost(sid, MAC, 1.0)
    inv.pop(0)
    inventario.sincronizar(sid)          # anunciada: saiu do inventário
    assert inventario.colados(sid) == {MAC: [u]}
    user_portfolio.remove_position(sid, MAC)
    inventario.sincronizar(sid)
    assert inventario.colados(sid) == {}


class _Preco:
    def __call__(self, nome):
        return 2.21

    def data(self, nome):
        return None


def _abrir(client, monkeypatch, quantidade, unidades):  # noqa: F811
    from lodout.public_site import account
    monkeypatch.setattr(account, "_preco_do_dia", lambda pos: _Preco())
    monkeypatch.setattr(account, "_precos_da_venda", lambda nome: [2.0] * 20)
    monkeypatch.setattr(account.catalogo, "precos", lambda nomes: {n: PRECOS[n] for n in nomes if n in PRECOS})
    monkeypatch.setattr(account.catalogo, "itens", lambda nomes: {n: {} for n in nomes if n in PRECOS})
    monkeypatch.setattr(account.cotacoes, "ler", lambda *a: {"USD": {"brl": 5.5}})
    _login(client, monkeypatch)
    token = _csrf_token(client)
    with client.session_transaction() as s:
        sid = s["steamid"]
    client.post("/conta/posicoes", data={"name": MAC, "cost": "", "quantity": str(quantidade), "csrf_token": token})
    user_store.save_user_json(sid, "adesivos_colados", {MAC: unidades})
    user_store.save_user_json(sid, "inventario_sync", {"status": "ok", "ts": time.time()})
    return client.get("/conta").get_data(as_text=True), token


def _grupos(pagina):
    return json.loads(html.unescape(re.search(r'data-adesivos="([^"]+)"', pagina).group(1)))


_U = {"n": ["seized | Atlanta 2017", "markeloff | Atlanta 2017"], "r": [0.0, 0.4]}


def test_conta_soma_os_adesivos_na_venda_sugerida(client, monkeypatch):  # noqa: F811
    pagina, token = _abrir(client, monkeypatch, 1, [_U])
    soma = ac.acrescimo([(SEIZED, 0.0), (MARKELOFF, 0.4)], PRECOS, 5.5)
    valor = f"{2.21 + soma:.2f}".replace(".", ",")
    assert f'data-venda-copiar="{valor}"' in pagina and "data-esperar=" not in pagina
    assert "Estimativa:" in pagina and "Não é previsão." in pagina
    g = _grupos(pagina)[0]
    assert g["titulo"] == "Adesivos colados" and "valor_fmt" not in g
    assert g["itens"] == [{"nome": "markeloff | Atlanta 2017", "estado": "raspado 40%", "preco": "R$ 68,10"},
                          {"nome": "seized | Atlanta 2017", "estado": "intacto", "preco": "R$ 27,23"}]
    d = client.post(f"/conta/posicoes/{MAC}/custo", data={"cost": "50", "csrf_token": token},
                    headers={"Accept": "application/json"}).get_json()
    assert d["venda"]["copiar"] == valor and "Perde" in d["venda"]["texto"] and d["adesivos"]


def test_so_uma_das_duas_tem_adesivo(client, monkeypatch):  # noqa: F811
    pagina, _ = _abrir(client, monkeypatch, 2, [_U])
    assert 'data-venda-copiar="2,21"' in pagina
    g = _grupos(pagina)[0]
    assert g["titulo"] == "1 unidade com adesivos" and portfolio.recebe(float(g["copiar"].replace(",", "."))) > 2


def test_adesivo_barato_nao_muda_a_sugestao(client, monkeypatch):  # noqa: F811
    monkeypatch.setitem(PRECOS, SEIZED, 0.20)
    pagina, _ = _abrir(client, monkeypatch, 1, [{"n": ["seized | Atlanta 2017"], "r": []}])
    assert 'data-venda-copiar="2,21"' in pagina
    assert _grupos(pagina)[0]["sem_efeito"] is True


def test_painel_em_ingles_e_nome_estranho_escapado(client, monkeypatch):  # noqa: F811
    client.set_cookie("pref_idioma", "en")
    pagina, _ = _abrir(client, monkeypatch, 1, [_U, {"n": ['"><script>x'], "r": []}])
    assert "<script>x" not in pagina and "units with stickers" not in pagina
    assert any(i["estado"] == "40% scraped" for g in _grupos(pagina) for i in g["itens"])
