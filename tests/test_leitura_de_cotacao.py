"""Leitura de cotação (26/12): preço no eixo, coluna do item e destaque."""
import time
from pathlib import Path

from lodout.public_site import charts, variacao

RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"


def _pontos(precos):
    return [{"day": f"2026-12-{i + 1:02d}", "label": f"{i + 1:02d}/12", "price": p, "score": 50 + i}
            for i, p in enumerate(precos)]


def test_grafico_marca_o_preco_mais_recente():
    svg = charts.dual_history_chart_svg(_pontos([10.0, 14.0, 12.5]))
    assert svg.count("grafico-duplo-atual-texto") == 1
    assert ">R$ 12,50</text>" in svg.split("grafico-duplo-atual-texto")[1]


def test_etiqueta_tira_so_o_rotulo_que_ficaria_embaixo():
    longe = charts.dual_history_chart_svg(_pontos([10.0, 14.0, 13.0]))
    perto = charts.dual_history_chart_svg(_pontos([10.0, 11.0, 14.0]))
    assert longe.count("grafico-duplo-eixo-preco") == 3
    assert perto.count("grafico-duplo-eixo-preco") == 2


def test_etiqueta_usa_o_ultimo_preco_guardado():
    svg = charts.dual_history_chart_svg(_pontos([10.0, 14.0, None]))
    assert ">R$ 14,00</text>" in svg.split("grafico-duplo-atual-texto")[1]


def test_aviso_de_dado_fica_em_cima_e_contas_ao_lado_do_grafico():
    item = (RAIZ / "templates" / "item.html").read_text(encoding="utf-8")
    assert item.index('id="dado-da-nota"') < item.index('id="historico-item"')
    assert item.index('class="item-lateral"') < item.index('id="por-que"') < item.index('class="item-contas"')


def test_variacao_aceita_data_por_extenso_e_ignora_invalida():
    from datetime import datetime
    agora = time.time()
    hist = [{"ts": datetime.fromtimestamp(agora - 7 * 86400).isoformat(), "price": 10.0},
            {"ts": "sem data", "price": 99.0}, {"ts": agora, "price": 11.0}]
    assert variacao.variacao_pct(hist, 7, agora) == 10.0
