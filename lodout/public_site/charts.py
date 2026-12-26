"""Gráfico de linha em SVG, gerado no servidor sem dependência de charting."""
from __future__ import annotations
import datetime

from xml.sax.saxutils import escape as _xml_escape


def line_chart_svg(series: "list[dict]", width: int = 640, height: int = 160,
                   padding: int = 12, css_class: str = "grafico-historico",
                   area_fill: bool = False,
                   rotulos: "list[str] | None" = None,
                   aria_label: str = "") -> str:
    """SVG de linha a partir de uma série [{ts, total}].

    "" se a série tiver menos de 2 pontos -- nada pra traçar uma linha.
    Os números são sempre formatados por este módulo (nunca interpolados
    de texto externo), então o SVG resultante é seguro pra embutir direto
    no template com `|safe`. `css_class` troca o estilo (ex. sparkline
    pequeno inline numa linha de tabela vs. gráfico grande de página).

    `area_fill=True` acrescenta um preenchimento em gradiente (cor atual,
    opaco no topo até transparente embaixo) sob a linha -- achado
    2026-11-03 (revisão de direção visual): uma linha nua sem contexto
    "parece wireframe". Só pro gráfico grande da página do item; os
    sparklines pequenos da tabela continuam sem fill de propósito (ruído
    visual nesse tamanho).

    `rotulos` (mesmo tamanho de `series`, opcional): um círculo
    transparente por ponto, com `<title>` nativo do SVG -- tooltip ao
    passar o mouse, sem JS nenhum (o CSP do site, `style-src 'self'`
    sem inline, bloqueia até `elemento.style.x = ...` via JS, não só o
    atributo `style=""`; posicionar um tooltip flutuante exigiria
    estilo inline de um jeito ou de outro). `fill="transparent"` (não
    `"none"`) de propósito -- `none` não captura clique/hover nenhum.

    `aria_label` (opcional): label acessível para o SVG (role=img).
    """
    valores = [p["total"] for p in series]
    if len(valores) < 2:
        return ""
    minimo = min(valores)
    maximo = max(valores)
    span = maximo - minimo or 1.0
    n = len(valores)

    def _x(i: int) -> float:
        return padding + (i / (n - 1)) * (width - 2 * padding)

    def _y(v: float) -> float:
        # SVG: y cresce pra baixo -- inverte pro maior valor ficar em cima.
        return padding + (1 - (v - minimo) / span) * (height - 2 * padding)

    pontos = " ".join(
        f"{_x(i):.1f},{_y(v):.1f}" for i, v in enumerate(valores))

    defs_svg = ""
    area_svg = ""
    if area_fill:
        base = height - padding
        area_pontos = f"{_x(0):.1f},{base:.1f} {pontos} {_x(n - 1):.1f},{base:.1f}"
        grad_id = f"preenchimento-{css_class}"
        defs_svg = (
            f'<defs><linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="currentColor" stop-opacity="0.25"/>'
            f'<stop offset="100%" stop-color="currentColor" stop-opacity="0"/>'
            f'</linearGradient></defs>'
        )
        area_svg = f'<polygon points="{area_pontos}" fill="url(#{grad_id})"/>'

    pontos_svg = ""
    if rotulos and len(rotulos) == n:
        pontos_svg = "".join(
            f'<circle cx="{_x(i):.1f}" cy="{_y(v):.1f}" r="7" '
            f'fill="transparent" class="grafico-ponto-interativo" '
            f'data-info="{_xml_escape(rotulo, {'"': '&quot;'})}" data-cx="{_x(i):.1f}" data-cy="{_y(v):.1f}" '
            f'data-val="{v:.2f}" data-idx="{i}">'
            f'<title>{_xml_escape(rotulo)}</title></circle>'
            for i, (v, rotulo) in enumerate(zip(valores, rotulos)))

    # Build SVG with accessibility attributes
    svg_attrs = f'viewBox="0 0 {width} {height}" class="{css_class}" '
    if aria_label:
        label_esc = _xml_escape(aria_label, {'"': '&quot;'})
        svg_attrs += f'role="img" aria-label="{label_esc}" '
    else:
        svg_attrs += 'aria-hidden="true" '
    svg_attrs += 'focusable="false" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg"'

    return (
        f'<svg {svg_attrs}>'
        f'{defs_svg}{area_svg}'
        f'<polyline points="{pontos}" fill="none" stroke="currentColor" '
        f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f'{pontos_svg}'
        f'</svg>'
    )


def bar_chart_svg(valores: "list[float]", dias: "list[str]",
                  titulos: "list[str] | None" = None, width: int = 640,
                  height: int = 180, css_class: str = "grafico-barras",
                  aria_label: str = "Gráfico de barras") -> str:
    """Barras verticais com o dia embaixo e o valor em cima (contagens
    por dia, como as visitas do /status -- revisão 20/11).

    "" se não houver ao menos 2 valores. Com muitas barras, só parte dos
    dias e dos valores ganha rótulo (até ~8 de cada), para não encavalar.
    Sem `preserveAspectRatio="none"`: o texto não pode esticar. Os números
    são formatados aqui e os textos escapados, então é seguro com `|safe`.
    """
    n = len(valores)
    if n < 2 or len(dias) != n:
        return ""
    topo, base_txt, lado = 20, 22, 4
    area_h = height - topo - base_txt
    maximo = max(valores) or 1
    passo = (width - 2 * lado) / n
    largura = max(2.0, passo * 0.68)
    a_cada = max(1, -(-n // 8))
    titulos = titulos if titulos and len(titulos) == n else None
    partes = []
    for i, v in enumerate(valores):
        h = max(1.0, (v / maximo) * area_h) if v else 0.0
        x = lado + i * passo + (passo - largura) / 2
        y = topo + area_h - h
        cx = x + largura / 2
        # O último dia sempre ganha rótulo; o rótulo regular logo antes
        # dele sai se ficar perto demais (27/11: "26/11" e "27/11" se
        # sobrepunham no fim do gráfico de visitas).
        rotular = i == n - 1 or (i % a_cada == 0 and (n - 1 - i) * 2 >= a_cada)
        titulo = f"<title>{_xml_escape(titulos[i])}</title>" if titulos else ""
        valor_txt = (
            f'<text x="{cx:.1f}" y="{y - 5:.1f}" text-anchor="middle" '
            f'class="barra-valor">{int(round(v))}</text>'
            if rotular else "")
        dia_txt = (
            f'<text x="{cx:.1f}" y="{height - 6:.1f}" text-anchor="middle" '
            f'class="barra-dia">{_xml_escape(dias[i])}</text>'
            if rotular else "")
        partes.append(
            f'<g class="barra-grupo">{titulo}'
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{largura:.1f}" height="{h:.1f}" '
            f'rx="2" class="barra"/>{valor_txt}{dia_txt}</g>')
    linha_base = (f'<line x1="{lado}" y1="{topo + area_h + 0.5:.1f}" '
                  f'x2="{width - lado}" y2="{topo + area_h + 0.5:.1f}" class="barra-base"/>')
    label_esc = _xml_escape(aria_label or "Gráfico de barras", {'"': '&quot;'})
    return (
        f'<svg viewBox="0 0 {width} {height}" class="{css_class}" role="img" '
        f'aria-label="{label_esc}" focusable="false" xmlns="http://www.w3.org/2000/svg">'
        f'{linha_base}{"".join(partes)}</svg>')


def lacunas_de_coleta(pontos: "list[dict]") -> "list[tuple[int, list[str]]]":
    """Dias sem coleta entre dois pontos seguidos do gráfico duplo.

    Devolve [(i, ["29/11", ...])]: entre o ponto i-1 e o i faltaram esses
    dias. O gráfico só tem pontos de dias com dado, então sem isto a linha
    ligava 28/11 a 30/11 como se 29/11 existisse (pedido do usuário,
    11/12)."""
    saida = []
    anterior = None
    for i, pt in enumerate(pontos):
        try:
            dia = datetime.date.fromisoformat(str(pt.get("day") or ""))
        except ValueError:
            anterior = None
            continue
        if anterior is not None and (dia - anterior).days > 1:
            faltam = [(anterior + datetime.timedelta(days=k)).strftime("%d/%m")
                      for k in range(1, (dia - anterior).days)]
            saida.append((i, faltam))
        anterior = dia
    return saida


def dual_history_chart_svg(
    pontos: "list[dict]",
    width: int = 640,
    height: int = 220,
    css_class: str = "grafico-duplo",
    aria_label: str = "",
    price_formatter=None,
    rotulo_preco: str = "Preço",
    rotulo_nota: str = "Nota",
    rotulo_sem_coleta: str = "Sem coleta",
    rotulo_reserva: str = "Nota sem a fila de encomendas",
    rotulos_x: int = 5,
    fonte_eixo: float = 10.0,
    id_grad: str = "grad-duplo-preco",
) -> str:
    """SVG com preço (eixo esquerdo) e nota (eixo direito) no mesmo eixo de datas.

    Usa apenas pontos reais em `pontos`:
    [{"day": "YYYY-MM-DD", "label": "DD/MM", "price": float|None, "score": int|None}]

    Retorna "" se houver menos de 2 pontos reais (não inventa dados).
    CSP-safe: zero atributo `style=""`; cores e fontes vêm de `style.css`.
    """
    n = len(pontos)
    if n < 2:
        return ""
    precos = [float(pt["price"]) for pt in pontos if pt.get("price") is not None]
    notas = [float(pt["score"]) for pt in pontos if pt.get("score") is not None]
    if len(precos) < 2 and len(notas) < 2:
        return ""

    if price_formatter is None:
        price_formatter = lambda v: f"R$ {v:.2f}".replace(".", ",")

    # Rótulos dos eixos Y FORA da área do desenho (13/12): preço numa
    # calha à esquerda e nota numa calha à direita, centrados na linha da
    # grade. Dentro da área, o "100" da nota caía em cima da linha
    # tracejada quando a nota chegava ao topo. A largura de cada calha sai
    # do maior rótulo (fonte mono, ~0,62 da altura por caractere) em
    # unidades do desenho; `fonte_eixo` é a altura que o CSS dá ao texto.
    pad_t, pad_b = 12, 26
    pad_l, pad_r = 10, 10
    plot_h = height - pad_t - pad_b

    # Escala do preço (eixo esquerdo)
    if precos:
        p_min, p_max = min(precos), max(precos)
        if p_max - p_min < 1e-6:
            margem = max(0.5, abs(p_min) * 0.05)
            p_lo, p_hi = max(0.0, p_min - margem), p_max + margem
        else:
            pad_p = (p_max - p_min) * 0.08
            p_lo, p_hi = max(0.0, p_min - pad_p), p_max + pad_p
        p_span = (p_hi - p_lo) or 1.0
    else:
        p_lo, p_hi, p_span = 0.0, 1.0, 1.0

    def _y_preco(v: float) -> float:
        return pad_t + (1.0 - (v - p_lo) / p_span) * plot_h

    # Escala da nota (eixo direito, contida em 0..100)
    if notas:
        s_min, s_max = min(notas), max(notas)
        s_lo = max(0.0, min(s_min - 4.0, s_max - 10.0))
        s_hi = min(100.0, max(s_max + 4.0, s_lo + 10.0))
        s_span = (s_hi - s_lo) or 1.0
    else:
        s_lo, s_hi, s_span = 0.0, 100.0, 100.0

    def _y_nota(v: float) -> float:
        return pad_t + (1.0 - (v - s_lo) / s_span) * plot_h

    def _larg(txt: str) -> float:
        return len(txt) * fonte_eixo * 0.62

    rot_preco = [str(price_formatter(p_hi - f * (p_hi - p_lo))) for f in (0.0, 0.5, 1.0)] if precos else []
    rot_nota = [str(int(round(s_hi - f * (s_hi - s_lo)))) for f in (0.0, 0.5, 1.0)] if notas else []
    if rot_preco:
        pad_l = int(max(_larg(r) for r in rot_preco) + 10)
    if rot_nota:
        pad_r = int(max(_larg(r) for r in rot_nota) + 10)
    plot_w = width - pad_l - pad_r

    def _x(i: int) -> float:
        return pad_l + (i / (n - 1)) * plot_w

    # Preço de hoje marcado no eixo (26/12, como nos sites de cotação): linha
    # pontilhada até a calha do preço, com o valor numa etiqueta. O rótulo do
    # eixo que ficaria embaixo dela sai.
    ultimo = next(((i, float(pt["price"])) for i, pt in reversed(list(enumerate(pontos)))
                   if pt.get("price") is not None), None) if precos else None
    y_ultimo = _y_preco(ultimo[1]) if ultimo else None
    alt_etiqueta = fonte_eixo * 1.6

    # Grade horizontal (3 linhas) + rótulos dos eixos Y
    grade_partes = []
    eixos_partes = []
    for frac in (0.0, 0.5, 1.0):
        y = pad_t + frac * plot_h
        grade_partes.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'class="grafico-duplo-grade"/>'
        )
        k = (0.0, 0.5, 1.0).index(frac)
        if rot_preco and (y_ultimo is None or abs(y - y_ultimo) >= alt_etiqueta):
            eixos_partes.append(
                f'<text x="{pad_l - 6}" y="{y:.1f}" dy="0.35em" text-anchor="end" '
                f'class="grafico-duplo-eixo grafico-duplo-eixo-preco">'
                f'{_xml_escape(rot_preco[k])}</text>'
            )
        if rot_nota:
            eixos_partes.append(
                f'<text x="{width - pad_r + 6}" y="{y:.1f}" dy="0.35em" text-anchor="start" '
                f'class="grafico-duplo-eixo grafico-duplo-eixo-nota">{rot_nota[k]}</text>'
            )

    # Eixo X (datas) — até 5 rótulos bem espaçados, sempre mostrando início e fim
    passo_x = max(1, -(-n // max(2, rotulos_x)))
    for i, pt in enumerate(pontos):
        mostrar_x = i == 0 or i == n - 1 or (i % passo_x == 0 and (n - 1 - i) * 2 >= passo_x)
        if not mostrar_x:
            continue
        ancora = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        rot = _xml_escape(str(pt.get("label") or pt.get("day") or ""))
        eixos_partes.append(
            f'<text x="{_x(i):.1f}" y="{height - 6}" text-anchor="{ancora}" '
            f'class="grafico-duplo-eixo grafico-duplo-eixo-data">{rot}</text>'
        )

    lacunas = lacunas_de_coleta(pontos)
    inicio_depois_de_lacuna = {i for i, _ in lacunas}

    def _segmentos(chave: str, fn_y):
        segs = []
        atual = []
        for i, pt in enumerate(pontos):
            val = pt.get(chave)
            if i in inicio_depois_de_lacuna and atual:
                # Dia sem coleta no meio: a linha para e recomeça depois.
                segs.append(atual)
                atual = []
            if val is None:
                if atual:
                    segs.append(atual)
                    atual = []
            else:
                atual.append((_x(i), fn_y(float(val))))
        if atual:
            segs.append(atual)
        return segs

    base_y = pad_t + plot_h
    defs_svg = (
        f'<defs><linearGradient id="{id_grad}" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" class="grafico-duplo-grad-ini"/>'
        '<stop offset="100%" class="grafico-duplo-grad-fim"/>'
        '</linearGradient></defs>'
    )

    series_partes = []
    # Série 1: Preço (área suave + linha principal)
    for seg in _segmentos("price", _y_preco):
        if len(seg) >= 2:
            pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            area_str = f"{seg[0][0]:.1f},{base_y:.1f} {pts_str} {seg[-1][0]:.1f},{base_y:.1f}"
            series_partes.append(
                f'<polygon points="{area_str}" fill="url(#{id_grad})"/>'
            )
            series_partes.append(
                f'<polyline points="{pts_str}" fill="none" stroke-width="2.2" '
                f'stroke-linejoin="round" stroke-linecap="round" '
                f'class="grafico-duplo-linha-preco"/>'
            )
        elif len(seg) == 1:
            series_partes.append(
                f'<circle cx="{seg[0][0]:.1f}" cy="{seg[0][1]:.1f}" r="3" '
                f'class="grafico-duplo-ponto-preco"/>'
            )

    atual_partes = []
    if ultimo is not None:
        x_u = _x(ultimo[0])
        rot_u = str(price_formatter(ultimo[1]))
        larg_u = min(pad_l - 2.0, _larg(rot_u) + 8.0)
        x_e = pad_l - 2.0 - larg_u
        atual_partes.append(
            f'<line x1="{pad_l}" y1="{y_ultimo:.1f}" x2="{x_u:.1f}" y2="{y_ultimo:.1f}" '
            f'class="grafico-duplo-atual-linha"/>'
            f'<circle cx="{x_u:.1f}" cy="{y_ultimo:.1f}" r="3.2" class="grafico-duplo-atual-ponto"/>'
            f'<rect x="{x_e:.1f}" y="{y_ultimo - alt_etiqueta / 2:.1f}" width="{larg_u:.1f}" '
            f'height="{alt_etiqueta:.1f}" rx="3" class="grafico-duplo-atual-fundo"/>'
            f'<text x="{x_e + larg_u / 2:.1f}" y="{y_ultimo:.1f}" dy="0.35em" text-anchor="middle" '
            f'class="grafico-duplo-eixo grafico-duplo-atual-texto">{_xml_escape(rot_u)}</text>'
        )

    # Série 2: Nota (linha tracejada limpa)
    for seg in _segmentos("score", _y_nota):
        if len(seg) >= 2:
            pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            series_partes.append(
                f'<polyline points="{pts_str}" fill="none" stroke-width="2" '
                f'stroke-dasharray="5 3" stroke-linejoin="round" stroke-linecap="round" '
                f'class="grafico-duplo-linha-nota"/>'
            )
        elif len(seg) == 1:
            series_partes.append(
                f'<circle cx="{seg[0][0]:.1f}" cy="{seg[0][1]:.1f}" r="3" '
                f'class="grafico-duplo-ponto-nota"/>'
            )

    # Faixas interativas de tooltip (nativo <title>, 100% sem inline style)
    largura_faixa = max(8.0, plot_w / max(1, n - 1))
    alvos_partes = []
    reserva_partes = []
    for i, pt in enumerate(pontos):
        cx = _x(i)
        partes_tip = [str(pt.get("label") or pt.get("day") or "")]
        if pt.get("price") is not None:
            partes_tip.append(f"{rotulo_preco}: {price_formatter(float(pt['price']))}")
        if pt.get("score") is not None:
            partes_tip.append(f"{rotulo_nota}: {int(pt['score'])}")
            if pt.get("reserva"):
                partes_tip.append(rotulo_reserva)
        tip = _xml_escape(" · ".join(partes_tip))
        rx = max(pad_l, cx - largura_faixa / 2.0)
        rw = min(width - pad_r, cx + largura_faixa / 2.0) - rx
        pontos_g = []
        if pt.get("price") is not None:
            pontos_g.append(
                f'<circle cx="{cx:.1f}" cy="{_y_preco(float(pt["price"])):.1f}" r="3.2" '
                f'class="grafico-duplo-marcador grafico-duplo-ponto-preco"/>'
            )
        if pt.get("score") is not None:
            pontos_g.append(
                f'<circle cx="{cx:.1f}" cy="{_y_nota(float(pt["score"])):.1f}" r="3" '
                f'class="grafico-duplo-marcador grafico-duplo-ponto-nota"/>'
            )
        if pt.get("score") is not None and pt.get("reserva"):
            # Dia tirado pela reserva (20/12): anel vazado em volta do ponto
            # da nota, sempre visível; a legenda do gráfico explica.
            reserva_partes.append(
                f'<circle cx="{cx:.1f}" cy="{_y_nota(float(pt["score"])):.1f}" r="5.5" '
                f'class="grafico-duplo-reserva"/>'
            )
        alvos_partes.append(
            f'<g class="grafico-duplo-alvo"><title>{tip}</title>'
            f'<rect x="{rx:.1f}" y="{pad_t}" width="{max(4.0, rw):.1f}" '
            f'height="{plot_h}" fill="transparent"/>{"".join(pontos_g)}</g>'
        )

    # Dias sem coleta: faixa estreita entre os dois pontos vizinhos, com o
    # nome dos dias no <title>. Vai depois das faixas de dica para ganhar
    # o hover dela.
    lacunas_partes = []
    for i, faltam in lacunas:
        x_meio = (_x(i - 1) + _x(i)) / 2.0
        larg = max(4.0, min(12.0, (_x(i) - _x(i - 1)) * 0.5))
        dias_txt = faltam[0] if len(faltam) == 1 else f"{faltam[0]}–{faltam[-1]}"
        lacunas_partes.append(
            f'<g class="grafico-duplo-lacuna"><title>'
            f'{_xml_escape(f"{rotulo_sem_coleta}: {dias_txt}")}</title>'
            f'<rect x="{x_meio - larg / 2:.1f}" y="{pad_t}" width="{larg:.1f}" '
            f'height="{plot_h}"/>'
            f'<line x1="{x_meio:.1f}" y1="{pad_t}" x2="{x_meio:.1f}" '
            f'y2="{pad_t + plot_h}"/></g>'
        )

    label_esc = _xml_escape(aria_label or f"{rotulo_preco} / {rotulo_nota}", {'"': '&quot;'})
    return (
        f'<svg viewBox="0 0 {width} {height}" class="{css_class}" role="img" '
        f'aria-label="{label_esc}" focusable="false" xmlns="http://www.w3.org/2000/svg">'
        f'{defs_svg}{"".join(grade_partes)}{"".join(series_partes)}'
        f'{"".join(eixos_partes)}{"".join(atual_partes)}{"".join(reserva_partes)}{"".join(alvos_partes)}'
        f'{"".join(lacunas_partes)}</svg>'
    )
