"""Comprar por encomenda (pedido do usuário, 16/11)."""
from __future__ import annotations

from lodout import scan_engine
from lodout.public_site import encomenda


def test_conta_da_encomenda():
    # R$ 100 hoje: recebe 86,96 vendendo; para lucrar 20%, paga até 72,46.
    i = encomenda.info(100.0, {"maior": 70.0, "pedidos": 1234}, 20)
    assert i["ate_fmt"] == "R$ 72,46" and i["meta"] == 20
    assert i["maior_fmt"] == "R$ 70,00" and i["pedidos"] == 1234
    assert i["situacao"] == "acima"
    assert encomenda.info(100.0, {"maior": 80.0}, 20)["situacao"] == "abaixo"
    assert encomenda.info(100.0, None, 50)["ate_fmt"] == "R$ 57,97"
    assert encomenda.info(100.0, None, 50)["copiar"] == "57,97"
    assert encomenda.info(None, None, 20) is None


def test_maior_encomenda_da_pagina_em_reais():
    ob = {"best_bid": 7012, "best_ask": 7499, "buy_count": 10268}
    # Com o fator do ciclo (centavos).
    assert scan_engine._encomenda(ob, False, 74.99, 0.01) == {"maior": 70.12, "pedidos": 10268}
    # Sem fator: deduz a potência de 10 pelo menor anúncio.
    assert scan_engine._encomenda(ob, False, 74.90, None) == {"maior": 70.12, "pedidos": 10268}
    # Book de outro desgaste, sem lance ou incoerente: nada.
    assert scan_engine._encomenda(ob, True, 74.99, 0.01) is None
    assert scan_engine._encomenda({"best_ask": 7499}, False, 74.99, 0.01) is None
    assert scan_engine._encomenda({"best_bid": 9000, "best_ask": 7499}, False, 74.99, 0.01) is None


def test_info_situacao_igual_e_preco_invalido():
    # Para R$ 100 e meta 20%, ate = 72.46
    i = encomenda.info(100.0, {"maior": 72.46, "pedidos": "invalido"}, 20)
    assert i["situacao"] == "igual"
    assert i["pedidos"] is None
    assert encomenda.info(0, {"maior": 10.0}, 20) is None
    assert encomenda.info(-5.0, {"maior": 10.0}, 20) is None


def test_sugestao_vem_do_historico_e_sempre_deixa_sobra():
    """28/12 (pedido do usuário: "análise de um preço médio do item, de
    acordo com o histórico, e indicar um valor que compensa"). Continua
    valendo o de 24/12: "precisa ser vantajoso", com a taxa da Steam."""
    precos = [80.0] * 14 + [90.0] * 2 + [120.0] * 14
    # Mediana 90; líquido 78,26; deixando 5%: 74,53.
    s = encomenda.sugestao(120.0, {"maior": 118.0, "pedidos": 1234}, precos)
    assert (s["valor"], s["copiar"], s["valor_fmt"]) == (74.53, "74,53", "R$ 74,53")
    assert s["tipico_fmt"] == "R$ 90,00" and s["sobra_fmt"] == "R$ 3,73"
    assert s["abaixo_pct"] == 38 and s["dias"] == 30 and s["dias_no_valor"] == 0
    assert not s["acima_da_fila"] and not s["tipico_e_hoje"]

    # A fila não muda o valor, e sem fila ele também aparece.
    for fila in (None, {}, {"maior": 0}, {"maior": 10.0}, {"maior": 500.0}):
        assert encomenda.sugestao(120.0, fila, precos)["valor"] == 74.53
    assert encomenda.sugestao(120.0, {"maior": 10.0}, precos)["acima_da_fila"]

    # Preço caindo: usa o de hoje, nunca um típico que já não existe.
    s = encomenda.sugestao(70.0, None, precos)
    assert s["tipico_e_hoje"] and s["valor"] == 57.96
    assert s["valor"] < encomenda.liquido(70.0)

    # Sem preço ou com histórico curto não se sugere nada.
    assert encomenda.sugestao(None, None, precos) is None
    assert encomenda.sugestao(0, None, precos) is None
    assert encomenda.sugestao(120.0, None, precos[:9]) is None
    # De centavos a milhares, sempre sobra depois da taxa.
    for preco in (0.04, 0.05, 0.1, 0.57, 1.0, 9.99, 1500.0, 25000.0):
        s = encomenda.sugestao(preco, None, [preco] * 30)
        assert s is None or (s["sobra"] > 0 and round(s["valor"] + s["sobra"], 2) == encomenda.liquido(preco))


def test_explicacao_diz_se_o_preco_ja_chegou_la_e_quanto_ja_oferecem():
    precos = [60.0] * 3 + [90.0] * 27
    f = encomenda.explicacao(encomenda.sugestao(120.0, {"maior": 118.0}, precos))
    assert f[0].startswith("Preço típico de 30 dias: R$\u00a090,00.") and "R$\u00a03,73" in f[0]
    assert f[1] == "Em 30 dias com preço guardado, chegou a esse valor em 3."
    assert f[2] == "Já oferecem R$\u00a0118,00: a sua pode demorar ou não ser atendida. Não é previsão."
    f = encomenda.explicacao(encomenda.sugestao(70.0, None, [90.0] * 30))
    assert "abaixo do típico" in f[0] and "não chegou a esse valor" in f[1]
    assert f[2].endswith("Não é previsão.")


def test_precos_recentes_um_por_dia_e_troca_a_serie_parada(monkeypatch):
    agora = 1798400000.0
    dia = 86400.0
    hist = [{"ts": agora - d * dia - h, "price": 10.0 + h / 3600}
            for d in range(40) for h in (3600, 0)]
    monkeypatch.setattr(encomenda.signals, "load_item_history", lambda n: hist)
    precos = encomenda.precos_recentes("X", agora)
    assert len(precos) == 31 and set(precos[1:]) == {10.0}
    # Histórico parado há mais de 30 dias: usa a série diária guardada.
    velho = [{"ts": agora - (60 + d) * dia, "price": 99.0} for d in range(40)]
    monkeypatch.setattr(encomenda.signals, "load_item_history", lambda n: velho)
    monkeypatch.setattr(encomenda.fonte_skinstrack, "serie",
                        lambda n: [[agora - d * dia, 5.0, None, 1] for d in range(20)])
    assert encomenda.precos_recentes("X", agora) == [5.0] * 20


def test_taxa_minima_de_dois_centavos_nos_itens_baratos():
    """A Steam cobra no mínimo R$ 0,01 em cada uma das duas taxas: em R$ 0,05
    quem vende recebe R$ 0,03, não os R$ 0,04 da conta de 15%."""
    assert encomenda.liquido(0.05) == 0.03
    assert encomenda.liquido(100.0) == 86.95
    assert encomenda.liquido(1.15) == 1.0  # sem perder centavo no float
    assert encomenda.liquido(0.02) == 0.0
    assert encomenda.sugestao(0.02, None, [0.02] * 30) is None


def _simulador(**ctx):
    from lodout.public_site.server import create_app
    app = create_app()
    with app.test_request_context("/"):
        return app.jinja_env.get_template("partials/_simulador.html").render(
            item={"price": 100.0, "name": "X"}, preco_empate="R$ 115,00",
            taxa_steam_pct=15, idioma="pt", **ctx)


def test_simulador_abre_no_valor_do_historico():
    fila = {"maior": 95.0}
    html = _simulador(fila_encomenda=fila,
                      encomenda_sugestao=encomenda.sugestao(100.0, fila, [100.0] * 30))
    assert 'value="82,80"' in html and 'data-maior-encomenda="95.0"' in html
    assert "Encomenda sugerida" in html and "Não compensa" not in html
    assert "Já oferecem R$\u00a095,00" in html

    html = _simulador(fila_encomenda=fila, encomenda_sugestao=None)
    assert "Histórico curto demais" in html and "Sem encomendas deste item" not in html

    html = _simulador(fila_encomenda=None, encomenda_sugestao=None)
    assert "Sem encomendas deste item" in html and "disabled" in html


def test_encomenda_nao_e_diaria():
    """24/12 (usuário: "a encomenda ela não é diária")."""
    for sug in (encomenda.sugestao(100.0, None, [100.0] * 30), None):
        assert "não vence no fim do dia" in _simulador(fila_encomenda=None, encomenda_sugestao=sug)


def test_site_nao_diz_que_a_maior_encomenda_e_atendida_primeiro():
    """Regra oficial da Steam: entre as que servem, vale a mais antiga."""
    from pathlib import Path
    raiz = Path(encomenda.__file__).parent
    for arq in [*raiz.glob("templates/**/*.html"), raiz / "static/app.js",
                *raiz.glob("i18n_en*.py")]:
        texto = arq.read_text(encoding="utf-8")
        assert "maiores encomendas são atendidas primeiro" not in texto, arq
        assert "Na frente da fila" not in texto, arq
    assert "atende a mais antiga" in (raiz / "templates/glossario.html").read_text(encoding="utf-8")
