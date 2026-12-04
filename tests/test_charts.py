"""Testes de charts.py (SVG de linha gerado no servidor)."""
from __future__ import annotations

from lodout.public_site import charts


def test_menos_de_2_pontos_devolve_vazio():
    assert charts.line_chart_svg([]) == ""
    assert charts.line_chart_svg([{"ts": 1, "total": 10.0}]) == ""


def test_dois_pontos_gera_svg():
    svg = charts.line_chart_svg([
        {"ts": 1, "total": 10.0}, {"ts": 2, "total": 20.0},
    ])
    assert svg.startswith("<svg")
    assert "<polyline" in svg
    assert svg.count(",") == 2  # 2 pontos "x,y"


def test_numero_de_pontos_na_polyline(tmp_path=None):
    serie = [{"ts": i, "total": float(i)} for i in range(5)]
    svg = charts.line_chart_svg(serie)
    # extrai o atributo points="..."
    inicio = svg.index('points="') + len('points="')
    fim = svg.index('"', inicio)
    pontos = svg[inicio:fim].split(" ")
    assert len(pontos) == 5


def test_valor_minimo_fica_no_fundo_maximo_no_topo():
    serie = [{"ts": 1, "total": 0.0}, {"ts": 2, "total": 100.0}]
    svg = charts.line_chart_svg(serie, width=100, height=100, padding=10)
    inicio = svg.index('points="') + len('points="')
    fim = svg.index('"', inicio)
    p1, p2 = svg[inicio:fim].split(" ")
    y1 = float(p1.split(",")[1])
    y2 = float(p2.split(",")[1])
    # valor 0 (minimo) -> y perto do fundo (maior); valor 100 (maximo) ->
    # y perto do topo (menor). SVG: y cresce pra baixo.
    assert y1 > y2


def test_serie_constante_nao_quebra():
    """Todos os valores iguais -- span viraria 0, nao pode dividir por 0."""
    serie = [{"ts": i, "total": 50.0} for i in range(3)]
    svg = charts.line_chart_svg(serie)
    assert svg.startswith("<svg")


def test_sem_area_fill_nao_tem_polygon_nem_gradiente():
    svg = charts.line_chart_svg([{"total": 1}, {"total": 2}])
    assert "<polygon" not in svg
    assert "<defs" not in svg


def test_area_fill_acrescenta_polygon_com_gradiente(tmp_path=None):
    svg = charts.line_chart_svg(
        [{"total": 1}, {"total": 2}], area_fill=True)
    assert "<polygon" in svg
    assert "<linearGradient" in svg
    assert 'stop-color="currentColor"' in svg
    # a linha (polyline) continua por cima do preenchimento, não some.
    assert "<polyline" in svg


def test_area_fill_com_menos_de_2_pontos_continua_vazio():
    assert charts.line_chart_svg([], area_fill=True) == ""
    assert charts.line_chart_svg(
        [{"ts": 1, "total": 10.0}], area_fill=True) == ""


def test_sem_rotulos_nao_tem_circulo_nenhum():
    svg = charts.line_chart_svg([{"total": 1}, {"total": 2}])
    assert "<circle" not in svg
    assert "<title>" not in svg


def test_rotulos_geram_um_circulo_com_title_por_ponto():
    svg = charts.line_chart_svg(
        [{"total": 1}, {"total": 2}, {"total": 3}],
        rotulos=["01/01/2026 10:00 — R$ 1,00",
                 "02/01/2026 10:00 — R$ 2,00",
                 "03/01/2026 10:00 — R$ 3,00"])
    assert svg.count("<circle") == 3
    assert svg.count("<title>") == 3
    assert "01/01/2026 10:00 — R$ 1,00</title>" in svg
    assert "03/01/2026 10:00 — R$ 3,00</title>" in svg
    # fill="transparent", NUNCA "none" -- "none" não captura hover/toque.
    assert 'fill="transparent"' in svg
    assert 'fill="none"' not in svg.split("<circle", 1)[1]


def test_rotulos_com_tamanho_errado_e_ignorado():
    """Guarda defensiva: rotulos.length != series.length não deveria
    acontecer (bug de quem chama), mas aqui cai pro SVG sem círculos em
    vez de IndexError/zip truncado silencioso com dado errado."""
    svg = charts.line_chart_svg(
        [{"total": 1}, {"total": 2}], rotulos=["só um rótulo"])
    assert "<circle" not in svg


def test_rotulo_escapa_caracteres_especiais_de_xml():
    svg = charts.line_chart_svg(
        [{"total": 1}, {"total": 2}],
        rotulos=["R$ 1,00 & cia <teste>", "R$ 2,00"])
    assert "R$ 1,00 &amp; cia &lt;teste&gt;</title>" in svg
    assert "<teste>" not in svg


def test_barras_menos_de_2_valores_devolve_vazio():
    assert charts.bar_chart_svg([], []) == ""
    assert charts.bar_chart_svg([5], ["01/11"]) == ""
    assert charts.bar_chart_svg([5, 6], ["01/11"]) == ""


def test_barras_tem_uma_barra_por_dia_com_rotulos():
    svg = charts.bar_chart_svg([3, 0, 7], ["01/11", "02/11", "03/11"],
                               ["1 — 3 visitas", "2 — 0", "3 — <7>"])
    assert svg.startswith("<svg") and "preserveAspectRatio" not in svg
    assert svg.count('class="barra"') == 3
    assert ">01/11<" in svg and ">03/11<" in svg
    assert ">7<" in svg
    assert "&lt;7&gt;" in svg  # título escapado


def test_barras_muitos_dias_rotula_so_parte():
    dias = [f"{d:02d}/11" for d in range(1, 31)]
    svg = charts.bar_chart_svg(list(range(30)), dias)
    assert svg.count('class="barra"') == 30
    assert 2 <= svg.count('class="barra-dia"') <= 9


def test_barras_ultimo_dia_nao_encavala_com_o_anterior():
    """27/11: com 30 dias, "26/11" (rótulo regular) e "27/11" (último)
    ficavam colados no fim do gráfico. O regular perto do fim sai."""
    dias = [f"{d:02d}/11" for d in range(1, 31)]
    svg = charts.bar_chart_svg(list(range(30)), dias)
    assert ">30/11<" in svg        # o último dia sempre aparece
    assert ">29/11<" not in svg    # o rótulo regular colado nele sai
    assert ">25/11<" in svg


def test_line_chart_aria_label_escapado_e_sparkline_oculto():
    spark = charts.line_chart_svg([{"total": 1.0}, {"total": 2.0}])
    assert 'aria-hidden="true"' in spark
    assert 'focusable="false"' in spark

    rotulado = charts.line_chart_svg(
        [{"total": 1.0}, {"total": 2.0}],
        aria_label='Preço de "A & B"',
    )
    assert 'role="img"' in rotulado
    assert 'aria-label="Preço de &quot;A &amp; B&quot;"' in rotulado
    assert 'aria-hidden="true"' not in rotulado


def test_bar_chart_aceita_aria_label_personalizado():
    svg = charts.bar_chart_svg([3, 5], ["01/12", "02/12"], aria_label="Visitas por dia")
    assert 'aria-label="Visitas por dia"' in svg
    assert 'focusable="false"' in svg
