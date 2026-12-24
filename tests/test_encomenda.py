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


def test_sugestao_so_quando_sobra_depois_da_taxa():
    """24/12 (pedido do usuário: "precisa ser vantajoso essa revenda,
    levando em consideração as taxas da Steam sempre"). Antes a sugestão era
    a frente da fila, mesmo dando prejuízo na revenda pelo preço de hoje."""
    # 100 / 1,15 = 86,95 líquidos; a frente da fila (75,51) deixa 11,44.
    s = encomenda.sugestao(100.0, {"maior": 75.50, "pedidos": 1234})
    assert s["valor"] == 75.51
    assert s["valor_fmt"] == "R$ 75,51" and s["copiar"] == "75,51"
    assert s["abaixo_pct"] == 24
    assert s["maior_fmt"] == "R$ 75,50" and s["pedidos"] == 1234
    assert s["sobra"] == 11.44 and s["sobra_fmt"] == "R$ 11,44"
    assert s["sobra_pct"] == 15.2

    # Sem número de pedidos continua valendo.
    assert encomenda.sugestao(100.0, {"maior": 75.5, "pedidos": None})["pedidos"] is None

    # 13% abaixo do preço de hoje e ainda assim sem sobra: não é sugestão.
    assert encomenda.sugestao(100.0, {"maior": 86.94}) is None  # empata
    assert encomenda.sugestao(100.0, {"maior": 99.80}) is None
    assert encomenda.sugestao(100.0, {"maior": 86.93})["sobra"] == 0.01

    # Sem preço, sem fila ou fila inválida -> None.
    assert encomenda.sugestao(None, {"maior": 10.0}) is None
    assert encomenda.sugestao(0, {"maior": 10.0}) is None
    assert encomenda.sugestao(100.0, None) is None
    assert encomenda.sugestao(100.0, {"maior": 0}) is None
    assert encomenda.sugestao(100.0, {"maior": 120.0}) is None


def test_sem_vantagem_diz_ate_quanto_compensaria():
    n = encomenda.sem_vantagem(100.0, {"maior": 95.0})
    assert n == {"limite": 86.95, "limite_fmt": "R$ 86,95", "maior_fmt": "R$ 95,00"}
    # Exatamente um dos dois: ou há sugestão, ou há o limite.
    for maior in (10.0, 86.93, 86.94, 99.99, 150.0):
        d = {"maior": maior}
        assert (encomenda.sugestao(100.0, d) is None) == (encomenda.sem_vantagem(100.0, d) is not None)
    # Sem fila conhecida não se afirma nada.
    assert encomenda.sem_vantagem(100.0, None) is None
    assert encomenda.sem_vantagem(None, {"maior": 1.0}) is None


def test_taxa_minima_de_dois_centavos_nos_itens_baratos():
    """A Steam cobra no mínimo R$ 0,01 em cada uma das duas taxas: em R$ 0,05
    quem vende recebe R$ 0,03, não os R$ 0,04 da conta de 15%."""
    assert encomenda.liquido(0.05) == 0.03
    assert encomenda.liquido(100.0) == 86.95
    assert encomenda.liquido(1.15) == 1.0  # sem perder centavo no float
    assert encomenda.liquido(0.02) == 0.0
    assert encomenda.sem_vantagem(0.02, {"maior": 0.01}) is None


def _simulador(**ctx):
    from lodout.public_site.server import create_app
    app = create_app()
    with app.test_request_context("/"):
        return app.jinja_env.get_template("partials/_simulador.html").render(
            item={"price": 100.0, "name": "X"}, preco_empate="R$ 115,00",
            taxa_steam_pct=15, idioma="pt", **ctx)


def test_simulador_abre_no_limite_quando_a_fila_nao_compensa():
    fila = {"maior": 95.0}
    html = _simulador(fila_encomenda=fila, encomenda_sugestao=None,
                      encomenda_sem_vantagem=encomenda.sem_vantagem(100.0, fila))
    assert "Hoje a encomenda não compensa para revender" in html
    assert 'value="86,95"' in html and 'data-maior-encomenda="95.0"' in html
    assert "não trouxe a fila" not in html

    fila = {"maior": 70.0}
    html = _simulador(fila_encomenda=fila, encomenda_sem_vantagem=None,
                      encomenda_sugestao=encomenda.sugestao(100.0, fila))
    assert 'value="70,01"' in html and "não compensa" not in html

    html = _simulador(fila_encomenda=None, encomenda_sem_vantagem=None,
                      encomenda_sugestao=None)
    assert "não trouxe a fila" in html and "disabled" in html


def test_encomenda_fica_aberta_e_diz_quando_rever():
    """24/12 (usuário: "a encomenda ela não é diária"): ela segue aberta
    enquanto o preço muda, então a sugestão diz o preço em que deixa de valer."""
    s = encomenda.sugestao(100.0, {"maior": 75.50})
    assert s["rever_abaixo_fmt"] == "R$ 86,84"
    for centavos in list(range(1, 400)) + [7551, 120001]:
        valor = centavos / 100
        minimo = encomenda.venda_minima(valor)
        assert encomenda.liquido(minimo) >= valor
        assert encomenda.liquido(round(minimo - 0.01, 2)) < valor
    # O preço de rever nunca passa do preço de hoje quando há sugestão.
    for maior in (10.0, 75.5, 86.93):
        assert encomenda.sugestao(100.0, {"maior": maior})["rever_abaixo"] <= 100.0

    for fila in ({"maior": 70.0}, {"maior": 95.0}, None):
        html = _simulador(fila_encomenda=fila,
                          encomenda_sugestao=encomenda.sugestao(100.0, fila),
                          encomenda_sem_vantagem=encomenda.sem_vantagem(100.0, fila))
        assert "não vence no fim do dia" in html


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
