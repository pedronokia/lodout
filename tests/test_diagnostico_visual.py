"""Diagnóstico visual de 31/12: o que não pode voltar."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8").split("/* 71. Diagnóstico visual", 1)[1]


def test_cabecalho_fixo_da_lista_tem_fundo():
    assert "table.tabela-itens thead.cabecalho-fixo th { background: var(--bg); }" in CSS


def test_uma_cor_por_estado_da_coleta():
    assert ".saude-ciclo-parcial { background: var(--warn); }" in CSS
    assert ".saude-ciclo-falha { background: var(--danger); }" in CSS


def test_numero_e_palavra_da_nota_no_mesmo_bloco_no_guia():
    html = (RAIZ / "templates" / "guia_detalhe.html").read_text(encoding="utf-8")
    bloco = html.split('class="guia-item-nota"', 1)[1].split("\n", 1)[0]
    assert "nota-numero" in bloco and "nota_rotulo_html" in bloco


def test_linha_do_historico_tem_a_cor_do_desenho(monkeypatch):
    from lodout.public_site import server
    # Subiu nas 3 coletas, com queda só na última: a linha é de alta.
    monkeypatch.setattr(server, "_historico_do_item", lambda n: [
        {"ts": 1.0, "price": 1.0}, {"ts": 2.0, "price": 3.0}, {"ts": 3.0, "price": 2.8}])
    item = {"name": "X"}
    server._enriquecer_com_historico([item])
    assert item["linha_direcao"] == "alta"
    assert item["tendencia"] == "baixa"
