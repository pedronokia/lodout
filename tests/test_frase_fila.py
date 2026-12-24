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


def test_altura_reservada_nao_vale_para_a_largura():
    """24/12: `contain-intrinsic-size: auto 514px` (um valor só) reservava
    514 px também de largura, e a lista da home saía da tela no celular."""
    import re
    from pathlib import Path

    from lodout import public_site
    css = (Path(public_site.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    assert re.findall(r"contain-intrinsic-size:\s*(?:auto\s+)?\d+px\s*;", css) == []


def test_conta_botao_da_busca_e_painel_sem_valor():
    """24/12 (vídeo do usuário): a pílula da busca virava uma faixa por cima
    dos itens, e o painel oferecia copiar "R$ —"."""
    from pathlib import Path

    from lodout import public_site
    raiz = Path(public_site.__file__).parent
    css = (raiz / "static" / "style.css").read_text(encoding="utf-8")
    assert ".botao-ir-busca { width: 100%" not in css
    js = (raiz / "static" / "conta.js").read_text(encoding="utf-8")
    assert "botao.hidden = !tem" in js
    html = (raiz / "templates" / "conta.html").read_text(encoding="utf-8")
    assert html.count("data-sem-valor=") == 2
