"""Gera os SVGs da marca "lodout" — Opção 2 (15/12, aprovada pelo usuário).

Uso: python scripts/gerar_marca_svg.py   (depois: gerar_assets_marca.py
e gerar_og_image.py, que rasterizam estes SVGs).

A marca é a palavra "lodout" em minúsculas, geométrica e limpa, branca
sobre o fundo grafite, com o bojo do "d" e o "o" seguinte ligados por um
traço contínuo (ligadura geométrica estilo infinito) e corte diagonal
dourado (#F0B90B) na travessa direita do "t". O desenho é geometria pura
(anéis, hastes e tangente interna), sem fonte externa.

Saídas:
- `templates/partials/_logo_svg.html`: a palavra, no topo e no rodapé.
- `static/favicon.svg`: monograma "do" ligado, branco sobre o quadrado
  quase-preto de canto arredondado (aba e favoritos).
- `static/logo-escura-app.svg`: o mesmo "do" no quadrado inteiro escuro,
  com margem para a máscara do iOS/Android.
- `static/logo-L.svg`: "do" branco sem fundo, símbolo de reserva do
  cartão de compartilhamento.
- `static/medalha-1.svg`, `-2` e `-3`: moedas de ouro, prata e bronze do
  Ranking (30/12), com o monograma entre louros.

Nenhum destes arquivos deve ser editado à mão: mude aqui e gere de novo.
"""
from __future__ import annotations

import math
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "lodout" / "public_site"
BRANCO = "#FFFFFF"
OURO = "#F0B90B"       # --ouro (destaque pontual na travessa do "t")
FUNDO = "#0A0A0C"      # --bg (quase-preto)

# Unidades do desenho: altura-x de 100 (do alto do "o" à linha de base).
S = 22.0               # espessura do traço (geométrica, limpa e equilibrada)
R = (100 - S) / 2      # raio da linha central de cada anel (39.0)
CY = 50.0              # centro dos anéis
ASC = -44.0            # topo das hastes do "l" e do "d"
TOPO_T = -32.0         # topo do "t"
ESPACO = 16.0          # espaço entre letras
D = 98.0               # distância entre os centros dos anéis ligados
FOLGA = 6.0            # vão onde o anel passa por baixo da diagonal
# Ângulo (a partir da linha dos centros) dos pontos da tangente interna.
PHI = math.degrees(math.acos(R / (D / 2)))


def _n(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _pt(cx: float, ang: float) -> tuple[float, float]:
    """Ponto do anel de centro (cx, CY); ângulo em graus, sentido horário
    na tela (y para baixo)."""
    a = math.radians(ang)
    return (cx + R * math.cos(a), CY + R * math.sin(a))


def _p(p: tuple[float, float]) -> str:
    return f"{_n(p[0])} {_n(p[1])}"


def _arco(cx: float, a0: float, a1: float) -> str:
    varre = 1 if a1 > a0 else 0
    grande = 1 if abs(a1 - a0) > 180 else 0
    return f"A{_n(R)} {_n(R)} 0 {grande} {varre} {_p(_pt(cx, a1))}"


def _distancia(p, a, b) -> float:
    (x1, y1), (x2, y2) = a, b
    return (abs((x2 - x1) * (y1 - p[1]) - (x1 - p[0]) * (y2 - y1))
            / math.hypot(x2 - x1, y2 - y1))


def _corte(cx: float, inicio: float, a, b) -> float:
    """Anda pelo anel (sentido horário) a partir de `inicio` até a ponta
    do traço chegar a FOLGA da diagonal a-b; devolve o último ângulo livre."""
    ang = inicio
    while True:
        prox = math.radians(ang + 0.5)
        perto = min(
            _distancia((cx + rho * math.cos(prox), CY + rho * math.sin(prox)), a, b)
            for rho in (R - S / 2 + i * S / 20 for i in range(21)))
        if perto < S / 2 + FOLGA:
            return ang
        ang += 0.5


def _corrente(cxs: list[float]) -> str:
    """Anéis ligados em sequência por diagonais (tangente interna, de
    baixo à esquerda para cima à direita), num traço contínuo; o resto de
    cada anel passa por baixo da diagonal, com um vão de FOLGA."""
    diag = [(_pt(cxs[i], PHI), _pt(cxs[i + 1], 180 + PHI))
            for i in range(len(cxs) - 1)]
    c0 = _corte(cxs[0], 270, *diag[0])
    d = f"M{_p(_pt(cxs[0], c0))}" + _arco(cxs[0], c0, PHI)
    pecas = []
    for i, (_a, b) in enumerate(diag):
        d += f"L{_p(b)}"
        if i + 1 < len(diag):
            meio = cxs[i + 1]
            d += _arco(meio, 180 + PHI, 360 + PHI)
            fim = _corte(meio, PHI, *diag[i])
            pecas.append(f"M{_p(_pt(meio, PHI))}" + _arco(meio, PHI, fim))
    fim = _corte(cxs[-1], 90, *diag[-1])
    d += _arco(cxs[-1], 180 + PHI, fim + 360)
    return d + "".join(pecas)


def _anel(cx: float) -> str:
    return (f"M{_n(cx - R)} {_n(CY)}a{_n(R)} {_n(R)} 0 1 0 {_n(2 * R)} 0"
            f"a{_n(R)} {_n(R)} 0 1 0 {_n(-2 * R)} 0Z")


def _ret(x: float, y: float, w: float, h: float) -> str:
    return f"M{_n(x)} {_n(y)}h{_n(w)}v{_n(h)}h{_n(-w)}Z"


def _desenho(cheios: str, tracos: str, cor: str = BRANCO,
             ouro: str = "") -> str:
    partes = [
        f'<path fill="{cor}" d="{cheios}"/>',
        f'<path fill="none" stroke="{cor}" stroke-width="{_n(S)}" d="{tracos}"/>',
    ]
    if ouro:
        partes.append(f'<path fill="{OURO}" d="{ouro}"/>')
    return "".join(partes)


def _palavra() -> tuple[str, str, str, float]:
    cheios, tracos, x = [], [], 0.0
    cheios.append(_ret(x, ASC, S, 100 - ASC))                  # l
    x += S + ESPACO
    tracos.append(_anel(x + 50))                                # o
    x += 100 + ESPACO
    cd, co = x + 50, x + 50 + D                                 # d∞o
    tracos.append(_corrente([cd, co]))
    cheios.append(_ret(cd + 50 - S, ASC, S, CY - ASC))          # haste do d
    x = co + 50 + ESPACO
    cu = x + 50                                                 # u
    tracos.append(f"M{_n(cu - R)} 0V{_n(CY)}"
                  f"A{_n(R)} {_n(R)} 0 0 0 {_n(cu + R)} {_n(CY)}")
    cheios.append(_ret(cu + 50 - S, 0, S, 100))
    x += 100 + ESPACO
    # t geométrico com pé curvado à direita e corte diagonal dourado na travessa
    tx_c = x + S / 2                                            # centro da haste do t
    rt = 28.0                                                   # raio da curva da base do t
    tracos.append(
        f"M{_n(tx_c)} {_n(TOPO_T)}V{_n(100 - S / 2 - rt)}"
        f"A{_n(rt)} {_n(rt)} 0 0 0 {_n(tx_c + rt)} {_n(100 - S / 2)}"
        f"H{_n(tx_c + rt + 12)}"
    )
    # Corte diagonal dourado (#F0B90B) na travessa direita do "t" (Opção 2)
    # Começa imediatamente à direita da haste, com chanfro diagonal de 45°
    gx0 = x + S + 4.0
    gx1 = tx_c + rt + 12.0
    gy0 = 0.0
    gy1 = S * 0.92
    chanfro = 12.0
    ouro = (f"M{_n(gx0 + chanfro)} {_n(gy0)}"
            f"H{_n(gx1)}V{_n(gy1)}H{_n(gx0)}Z")
    return "".join(cheios), "".join(tracos), ouro, gx1


def marca() -> str:
    """A palavra "lodout" (Opção 2), branca com destaque dourado no "t"."""
    cheios, tracos, ouro, largura = _palavra()
    caixa = f"-1 {_n(ASC - 1)} {_n(largura + 2)} {_n(100 - ASC + 2)}"
    return (f'<svg viewBox="{caixa}" width="100%" height="100%" '
            f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Lodout">'
            f'{_desenho(cheios, tracos, BRANCO, ouro)}</svg>')


def _do_monograma(lado: float, largura: float) -> str:
    """Monograma "do" ligado, centrado num quadrado de `lado`, com `largura`."""
    c = [50.0, 50.0 + D]
    w, h = 100.0 + D, 100.0 - ASC
    esc = largura / w
    ox = (lado - w * esc) / 2
    oy = (lado - h * esc) / 2 - ASC * esc
    return (f'<g transform="translate({_n(ox)} {_n(oy)}) scale({esc:.5f})">'
            f'{_desenho(_ret(c[0] + 50 - S, ASC, S, CY - ASC), _corrente(c))}</g>')


def favicon() -> str:
    """Aba e favoritos: monograma "do" branco no quadrado quase-preto
    arredondado, nítido até em 16 px."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
            'role="img" aria-label="Lodout">'
            f'<rect width="100" height="100" rx="22" fill="{FUNDO}"/>'
            f'{_do_monograma(100, 82)}</svg>')


def aplicativo() -> str:
    # Quadrado inteiro escuro (iOS/Android aplicam a própria máscara);
    # o monograma "do" ocupa 64% no centro, dentro da zona segura de 80%.
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" '
            'role="img" aria-label="Lodout">'
            f'<rect width="512" height="512" fill="{FUNDO}"/>'
            f'{_do_monograma(512, 328)}</svg>')


def simbolo() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
            f'role="img" aria-label="Lodout">{_do_monograma(100, 84)}</svg>')


# Claro, meio, sombra e reflexo de cada metal.
_METAIS = {1: ("#FFF3B8", "#FFCF33", "#B97A06", "#FFE27A"),
           2: ("#FFFFFF", "#C9D6E2", "#74869A", "#EEF5FB"),
           3: ("#FFE0C4", "#E58A4B", "#8A4318", "#F6B17F")}


def medalha(lugar: int) -> str:
    """Moeda do 1º, 2º e 3º lugar: aro de metal, louros e o monograma."""
    a, b, c, d = _METAIS[lugar]
    paradas = "".join(f'<stop offset="{o}" stop-color="{cor}"/>' for o, cor in
                      ((0, a), (.35, b), (.62, c), (.85, d), (1, b)))
    louros = ""
    for lado in (-1, 1):
        for k in range(6):
            ang = 90 - lado * (22 + k * 21)
            x = 32 + 22.5 * math.cos(math.radians(ang))
            y = 32 + 22.5 * math.sin(math.radians(ang))
            giro = ang - 90 - lado * 30 + (0 if lado > 0 else 180)
            louros += (f'<ellipse rx="3.6" ry="1.7" transform="translate({_n(x)} '
                       f'{_n(y)}) rotate({_n(giro)})"/>')
    mono = _do_monograma(64, 36.6).replace(BRANCO, "url(#m)")
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs>'
            f'<linearGradient id="r" x2="1" y2="1">{paradas}</linearGradient>'
            f'<linearGradient id="m" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="-44" y2="100">'
            f'<stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>'
            '<radialGradient id="f" cx=".5" cy=".3" r=".8"><stop stop-color="#2B2C33"/>'
            f'<stop offset="1" stop-color="{FUNDO}"/></radialGradient></defs>'
            '<circle cx="32" cy="32" r="31" fill="url(#r)"/>'
            '<circle cx="32" cy="32" r="27.5" fill="url(#f)"/>'
            f'<g fill="{b}">{louros}</g>{mono}</svg>')


_CABECALHO_PARTIAL = """{# Marca "lodout" — Opção 2 (15/12, aprovada pelo usuário): a
   palavra em minúsculas, branca, com o "d" e o "o" ligados por um traço
   contínuo e corte diagonal dourado (#F0B90B) na travessa do "t".
   GERADO por scripts/gerar_marca_svg.py: não edite à mão. Incluído no
   topo (_conta_link.html) e no rodapé (_rodape_links.html); o tamanho
   quem decide é o CSS (.logo-marca svg / .rodape-marca-logo svg). #}
"""


def main() -> None:
    (SITE / "templates" / "partials" / "_logo_svg.html").write_text(
        _CABECALHO_PARTIAL + marca() + "\n", encoding="utf-8")
    for nome, svg in (("favicon.svg", favicon()),
                      ("logo-escura-app.svg", aplicativo()),
                      ("logo-L.svg", simbolo()),
                      *((f"medalha-{n}.svg", medalha(n)) for n in _METAIS)):
        (SITE / "static" / nome).write_text(svg + "\n", encoding="utf-8")
    print("SVGs da marca gerados")


if __name__ == "__main__":
    main()
