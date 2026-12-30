"""Venda sugerida na conta (28/12, pedido do usuário): por quanto anunciar,
pelo histórico de 30 dias, respeitando o valor pago e a taxa da Steam."""
import json

import pytest

from lodout.public_site import encomenda, i18n
from tests.test_account_routes import _csrf_token, _login, client  # noqa: F401


def _v(preco, precos, pago=None):
    return encomenda.sugestao_venda(preco, precos, pago)


def test_preco_abaixo_do_tipico_sugere_o_tipico():
    s = _v(8.0, [10.0] * 20)
    assert s["valor"] == 10.0 and s["motivo"] == "tipico" and s["acima_de_hoje"]
    assert s["recebe_fmt"] == "R$ 8,69" and s["copiar"] == "10,00"
    assert "pode demorar ou não vender. Não é previsão." in encomenda.explicacao_venda(s)


def test_preco_ja_no_tipico_sugere_o_de_hoje():
    s = _v(12.0, [10.0] * 20)
    assert s["valor"] == 12.0 and s["motivo"] == "hoje" and not s["acima_de_hoje"]


def test_sobe_ate_o_empate_se_o_item_chegou_la():
    s = _v(8.0, [10.0] * 19 + [12.0], pago=10.0)
    assert s["motivo"] == "empate" and s["valor"] == 11.5
    assert encomenda.liquido(s["valor"]) >= 10.0 and s["perda_fmt"] is None


def test_empate_fora_de_alcance_mostra_a_perda():
    """Pagou 100 num item de 10: não manda anunciar por 115 como se vendesse."""
    s = _v(8.0, [10.0] * 20, pago=100.0)
    assert s["valor"] == 10.0 and s["perda_fmt"] == "R$ 91,31" and s["empate_fmt"] == "R$ 115,00"
    assert "você perde" in encomenda.explicacao_venda(s)


@pytest.mark.parametrize("pago", [0.01, 0.03, 0.17, 1.95, 12.5, 333.33])
def test_empate_cobre_o_pago_ate_nos_centavos(pago):
    s = _v(pago, [pago] * 19 + [pago * 2 + 1], pago=pago)
    assert encomenda.liquido(s["valor"]) >= pago - 0.005


def test_sem_historico_ou_sem_preco_nao_inventa():
    assert _v(10.0, [10.0] * 9) is None
    assert _v(None, [10.0] * 20) is None and _v(0, [10.0] * 20) is None


def test_teto_do_anuncio_da_steam(monkeypatch):
    monkeypatch.setattr(encomenda.cotacoes, "ler", lambda *a: {"USD": {"brl": 5.0}})
    assert _v(9500.0, [9500.0] * 20)["acima_do_teto"]
    assert not _v(8900.0, [8900.0] * 20)["acima_do_teto"]


def test_textos_em_ingles():
    for s in (_v(8.0, [10.0] * 20), _v(12.0, [10.0] * 20), _v(8.0, [10.0] * 19 + [12.0], 10.0),
              _v(8.0, [10.0] * 20, 100.0)):
        token = i18n.usar_idioma("en")
        try:
            texto = encomenda.explicacao_venda(s)
        finally:
            i18n.voltar_idioma(token)
        assert "forecast" in texto and "você" not in texto.lower() and "preço" not in texto.lower()


def test_conta_mostra_e_atualiza_ao_salvar_o_valor_pago(client, monkeypatch):  # noqa: F811
    from lodout.public_site import account
    monkeypatch.setattr(account, "_preco_do_dia", lambda pos: _Preco())
    monkeypatch.setattr(account, "_precos_da_venda", lambda nome: [10.0] * 19 + [12.0])
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "Caixa X", "cost": "", "quantity": "1", "csrf_token": token})
    pagina = client.get("/conta").get_data(as_text=True)
    assert 'data-venda="R$ 10,00"' in pagina and 'data-venda-copiar="10,00"' in pagina
    assert "data-insp-venda-val" in pagina and 'data-insp-copiar="venda"' in pagina
    r = client.post("/conta/posicoes/Caixa X/custo", data={"cost": "10", "csrf_token": token},
                    headers={"Accept": "application/json"})
    assert json.loads(r.data)["venda"]["copiar"] == "11,50"
    csv = client.get("/conta/tabela.csv").data.decode("utf-8-sig").splitlines()
    assert csv[0].endswith(";Venda sugerida (cada);Situação") and ";11,50;" in csv[1]


class _Preco:
    def __call__(self, nome):
        return 8.0

    def data(self, nome):
        return None


def test_conta_mostra_a_loja_que_compra_so_com_codigo(client, monkeypatch):  # noqa: F811
    from lodout.public_site import account
    monkeypatch.delenv("LODOUT_AFILIADO_SKINSCOM", raising=False)
    monkeypatch.setattr(account, "_preco_do_dia", lambda pos: _Preco())
    _login(client, monkeypatch)
    client.post("/conta/posicoes", data={"name": "Caixa X", "cost": "", "quantity": "1",
                                         "csrf_token": _csrf_token(client)})
    assert "conta-insp-loja" not in client.get("/conta").get_data(as_text=True)
    monkeypatch.setenv("LODOUT_AFILIADO_SKINSCOM", "lodout")
    pagina = client.get("/conta").get_data(as_text=True)
    assert "/ir/skinscom" in pagina and "Costuma pagar menos" in pagina
    assert "link de afiliado" in pagina and "lojas/skinscom.svg" in pagina


# "Veio de graça" (30/12, pedido do usuário): item do drop semanal, custo zero.
def test_de_graca_sugere_o_preco_de_hoje():
    s = _v(8.0, [10.0] * 20, pago=0.0)
    assert (s["valor"], s["motivo"], s["perda_fmt"]) == (8.0, "gratis", None)
    texto = encomenda.explicacao_venda(s).replace("\u00a0", " ")
    assert "Veio de graça" in texto and s["esperar"]["valor_fmt"].endswith("10,00")
    assert texto.endswith("Não é previsão.") and "pode demorar" not in texto


def test_de_graca_com_historico_curto_ainda_sugere():
    s = _v(8.0, [], pago=0.0)
    assert s["valor"] == 8.0 and s["tipico_fmt"] is None
    assert "típico" not in encomenda.explicacao_venda(s)
    assert _v(None, [10.0] * 20, pago=0.0) is None


def test_de_graca_em_ingles():
    token = i18n.usar_idioma("en")
    try:
        texto = encomenda.explicacao_venda(_v(8.0, [10.0] * 20, 0.0))
    finally:
        i18n.voltar_idioma(token)
    assert "for free" in texto and "típico" not in texto and "graça" not in texto


def test_marcar_e_desmarcar_de_graca_na_conta(client, monkeypatch):  # noqa: F811
    """Item lido do inventário: 0 é "de graça"; apagar volta a "sem valor"."""
    from lodout.public_site import account, inventario, user_portfolio
    monkeypatch.setattr(account, "_preco_do_dia", lambda pos: _Preco())
    monkeypatch.setattr(account, "_precos_da_venda", lambda nome: [10.0] * 20)
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "Caixa X", "cost": "", "quantity": "1", "csrf_token": token})
    with client.session_transaction() as sessao:
        steamid = sessao["steamid"]
    posicoes = user_portfolio.load_positions(steamid)
    posicoes[0]["source"] = inventario.SOURCE_STEAM
    from lodout.public_site import user_store
    user_store.save_user_json(steamid, "portfolio", posicoes)

    def salvar(**dados):
        r = client.post("/conta/posicoes/Caixa X/custo", data={"csrf_token": token, **dados},
                        headers={"Accept": "application/json"})
        return json.loads(r.data)

    antes = client.get("/conta").get_data(as_text=True)
    assert "data-insp-gratis" in antes and 'data-gratis="0"' in antes and 'data-venda="R$ 10,00"' in antes
    d = salvar(cost="0")
    assert d["gratis"] and d["has_cost"] and d["venda"]["copiar"] == "8,00" and not d["empate_fmt"]
    assert d["totais"]["lucro_sub"] == "de itens que vieram de graça"
    assert d["venda"]["esperar"]["copiar"] == "10,00"
    pagina = client.get("/conta").get_data(as_text=True)
    assert 'data-gratis="1"' in pagina and 'data-venda="R$ 8,00"' in pagina
    assert 'data-esperar-copiar="10,00"' in pagina and "data-insp-esperar-val" in pagina
    d = salvar(cost="", limpar="1")
    assert not d["gratis"] and not d["has_cost"] and d["venda"]["copiar"] == "10,00"
    assert d["venda"]["esperar"] is None


def test_item_de_graca_nao_infla_a_porcentagem():
    from lodout import portfolio
    from lodout.public_site import account
    av = portfolio.evaluate_portfolio(
        [{"name": "A", "cost": 10.0, "quantity": 1}, {"name": "B", "cost": 0.0, "quantity": 1}],
        lambda n: 11.5)
    t = av["totals"]
    assert t["itens_gratis"] == 1 and t["pnl"] == pytest.approx(10.0, abs=0.02)
    assert t["pnl_pct_comprados"] == pytest.approx(0, abs=0.2)
    assert account._formatar_totais(av)["lucro_sub"].endswith("nos comprados, mais 1 de graça")


# 30/12 (ok do usuário): o que ainda cai no drop x o resto.
def test_de_graca_no_drop_mostra_so_o_preco_de_hoje():
    s = encomenda.sugestao_venda(8.0, [10.0] * 20, 0.0, cai_no_drop=True)
    assert s["valor"] == 8.0 and s["esperar"] is None
    assert "Ainda cai no drop semanal." in encomenda.explicacao_venda(s)


def test_de_graca_fora_do_drop_mostra_tambem_o_tipico():
    s = _v(8.0, [10.0] * 20, 0.0)
    assert s["valor"] == 8.0 and s["esperar"]["copiar"] == "10,00"
    texto = encomenda.explicacao_venda(s)
    assert "drop" not in texto and "típico" not in texto and texto.endswith("Não é previsão.")
    espera = encomenda.explicacao_esperar(s).replace("\u00a0", " ")
    assert "Você recebe R$ 8,69" in espera and "pode demorar ou não vender" in espera


def test_sem_segunda_opcao_quando_nao_ha_o_que_esperar():
    assert _v(12.0, [10.0] * 20, 0.0)["esperar"] is None      # já está acima do típico
    assert _v(8.0, [], 0.0)["esperar"] is None                # histórico curto
    assert _v(8.0, [10.0] * 20, 5.0)["esperar"] is None       # comprado
    assert _v(8.0, [10.0] * 20)["esperar"] is None            # sem valor pago
    assert "drop" not in encomenda.explicacao_venda(
        encomenda.sugestao_venda(8.0, [10.0] * 20, 5.0, cai_no_drop=True))
