"""Folha aberta (26/12): a camada visual sem caixas."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
CAMADA = CSS[CSS.index("40. Folha aberta"):]


def test_camada_e_a_ultima_e_fecha_as_chaves():
    assert CSS.count("40. Folha aberta") == 1
    assert CAMADA.count("{") == CAMADA.count("}")


def test_dourado_nao_entra_na_camada():
    # Dourado é só da marca e da ação principal, que já têm as regras delas.
    assert not re.search(r"var\(--(ouro|accent)\)", CAMADA)


def test_camada_sobrevive_a_minificacao():
    from lodout.public_site.estaticos_minificados import minificar_css
    mini = minificar_css(CSS)
    assert "& .conta-kpis" in mini and "& :is(" in mini
    assert mini.count("{") == mini.count("}")


def test_alerta_do_item_usa_o_sino():
    item = (RAIZ / "templates" / "item.html").read_text(encoding="utf-8")
    icones = (RAIZ / "templates" / "partials" / "_icons.html").read_text(encoding="utf-8")
    assert 'icone("sino")' in item and 'nome == "sino"' in icones
