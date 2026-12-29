"""Compartilhar o item no WhatsApp, com a data do preço (29/12)."""
import re
from datetime import datetime
from html import unescape
from urllib.parse import parse_qs, urlparse

import pytest

from lodout import scan_store
from lodout.public_site import fmt, og_cards, server

NOME = "AK-47 | Redline (Field-Tested)"
TS = datetime(2026, 12, 29, 14, 30, tzinfo=fmt.FUSO_BR).timestamp()


@pytest.fixture
def abrir(monkeypatch):
    def _abrir(lang="pt", **extra):
        item = {"name": NOME, "score": 88, "price": 175.23, "supply": 30, "coletado_em": TS, **extra}
        monkeypatch.setattr(scan_store, "load_last_scan",
                            lambda *a, **k: {"ts": TS, "label": "x", "results": [dict(item)]})
        c = server.create_app().test_client()
        c.set_cookie("pref_idioma", lang)
        html = c.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)").get_data(as_text=True)
        link = unescape(re.search(r'href="(https://wa\.me/[^"]+)"', html).group(1))
        return html, parse_qs(urlparse(link).query)["text"][0]
    return _abrir


def test_mensagem_tem_nome_nota_preco_com_data_e_link(abrir):
    html, texto = abrir()
    linhas = texto.split("\n")
    assert linhas[0] == "AK-47 | Redline (Testada em Campo)"
    assert re.fullmatch(r"Nota( parcial)?: 88 \(forte\)", linhas[1])
    assert linhas[2] == "Preço na Steam: R$ 175,23 (29/12, 14h30)"
    # Sem "|", "(" ou ")" soltos: o WhatsApp cortaria o link ali.
    assert linhas[3].endswith("/item/AK-47%20%7C%20Redline%20%28Field-Tested%29")
    assert server.create_app().test_client().get(urlparse(linhas[3]).path).status_code == 200
    assert "lucro" not in texto.lower() and "CS2" not in texto and "/100" not in texto
    # A mesma mensagem aparece antes de enviar.
    visto = re.search(r'id="compartilhar-texto">(.*?)</p>', html, re.S).group(1)
    assert unescape(visto) == texto
    assert 'popovertarget="compartilhar-item"' in html
    assert 'rel="noopener noreferrer">Enviar no WhatsApp' in html


def test_sem_anuncio_diz_ultimo_preco(abrir):
    assert "Último preço na Steam: R$ 175,23" in abrir(supply=0)[1]


def test_em_ingles(abrir):
    html, texto = abrir("en")
    assert "Send on WhatsApp" in html and "Copy text" in html
    assert "(strong)" in texto and "Preço" not in texto and "Dec 29, 14:30" in texto


def test_imagem_de_previa_muda_com_o_dia():
    a = og_cards.cartao_item("AK-47", 88, "R$ 10,00", dia="28/12/2026")
    b = og_cards.cartao_item("AK-47", 88, "R$ 10,00", dia="29/12/2026")
    assert a != b
    assert server._dia_do_preco(TS) == "29/12/2026" and server._dia_do_preco(None) == ""
