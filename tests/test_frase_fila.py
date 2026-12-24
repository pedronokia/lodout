"""24/12: o fator da fila compara encomendas em aberto com itens à venda."""
from lodout.public_site import i18n, server


def test_coleta_guardada_antes_mostra_a_frase_nova():
    assert server._motivo_sem_pontos("Mais gente querendo comprar (+10)") == "Bem mais encomendas do que itens à venda"
    assert i18n.traduzir("Mais gente querendo vender (-10)") == "Bem mais itens à venda do que encomendas (-10)"


def test_paginas_nao_dizem_mais_a_frase_antiga():
    app = server.create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    for idioma, nova in (("pt", "Bem mais encomendas do que itens à venda"),
                         ("en", "Far more buy orders than items for sale")):
        c.set_cookie("pref_idioma", idioma)
        html = c.get("/metodo").get_data(as_text=True)
        assert nova in html
        assert "Mais gente querendo comprar" not in html and "More people wanting" not in html
