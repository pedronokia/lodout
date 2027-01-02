"""Gera os SVGs do símbolo "do" e guarda o desenho da palavra "lodout".

Uso: python scripts/gerar_marca_svg.py   (depois: gerar_assets_marca.py)

A palavra é em minúsculas, geométrica, com o bojo do "d" e o "o" seguinte
ligados por um traço contínuo (infinito). É geometria pura (anéis, hastes e
tangente interna), sem fonte externa. Lisa no rodapé; em 3D (`gerar_nome_3d.py`,
que usa as letras de `_palavra()`) na imagem de compartilhar.

Saídas:
- `static/favicon.svg`: monograma "do" ligado, branco sobre o quadrado
  quase-preto de canto arredondado (aba e favoritos).
- `static/logo-escura-app.svg`: o mesmo "do" no quadrado inteiro escuro,
  com margem para a máscara do iOS/Android.
- `static/logo-caixa.svg`: a caixa, marca do topo do site.
- `static/nome-rodape.svg`: o nome no fim da página, com o "do" vazado numa placa.
- `static/logo-L.svg`: "do" branco sem fundo, símbolo de reserva do
  cartão de compartilhamento.
- `static/medalha-1.svg`, `-2` e `-3`: moedas de ouro, prata e bronze do
  Ranking (30/12), com o monograma entre louros.

Nenhum destes arquivos deve ser editado à mão: mude aqui e gere de novo.
"""
from __future__ import annotations

import math
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "lodout" / "public_site"
BRANCO = "#FFFFFF"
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
ENCOSTADA = False      # True só na palavra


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
    # Na palavra, o anel acaba escondido embaixo da haste; no símbolo, antes dela.
    c0 = 360 if ENCOSTADA else _corte(cxs[0], 270, *diag[0])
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


def _desenho(cheios: str, tracos: str, cor: str = BRANCO) -> str:
    return (f'<path fill="{cor}" d="{cheios}"/>'
            f'<path fill="none" stroke="{cor}" stroke-width="{_n(S)}" d="{tracos}"/>')


def _palavra() -> tuple[str, str, str, str, float]:
    """As letras (cheios e traços), o "do" ligado (haste e anéis) e a largura."""
    cheios, tracos, x = [], [], 0.0
    cheios.append(_ret(x, ASC, S, 100 - ASC))                  # l
    x += S + ESPACO
    tracos.append(_anel(x + 50))                                # o
    x += 100 + ESPACO
    cd, co = x + 50, x + 50 + D                                 # d∞o
    aneis, haste = _corrente([cd, co]), _haste(cd + 50 - S)
    x = co + 50 + ESPACO
    cu = x + 50                                                 # u
    tracos.append(f"M{_n(cu - R)} 0V{_n(CY)}"
                  f"A{_n(R)} {_n(R)} 0 0 0 {_n(cu + R)} {_n(CY)}")
    cheios.append(_ret(cu + 50 - S, 0, S, 100))
    x += 100 + ESPACO + 9
    eixo, pe = x + S / 2, 28.0                                  # t: haste, pé curvo e travessa
    fim = eixo + pe + 10
    tracos.append(f"M{_n(eixo)} {_n(TOPO_T)}V{_n(100 - S / 2 - pe)}"
                  f"A{_n(pe)} {_n(pe)} 0 0 0 {_n(eixo + pe)} {_n(100 - S / 2)}H{_n(fim)}")
    cheios.append(_ret(x - 11, 0, fim - x + 11, S * .86))
    return "".join(cheios), "".join(tracos), haste, aneis, fim


@contextmanager
def _medidas_da_palavra():
    """Só a palavra (02/01/2027, pedido do usuário: "a mais grossa"): traço mais
    cheio, letras mais juntas e a haste do "d" encostada na diagonal. O símbolo
    "do" da aba, da caixa e das medalhas segue nas medidas de sempre."""
    g = globals()
    antes = {k: g[k] for k in ("S", "R", "ESPACO", "D", "FOLGA", "PHI", "ENCOSTADA")}
    g.update(S=25.5, R=(100 - 25.5) / 2, ESPACO=14.0, D=96.0, FOLGA=6.5, ENCOSTADA=True)
    g["PHI"] = math.degrees(math.acos(g["R"] / (g["D"] / 2)))
    try:
        yield
    finally:
        g.update(antes)


def _haste(x: float) -> str:
    """Haste do "d" cortada na inclinação da diagonal, sem degrau na emenda."""
    k = math.tan(math.radians(90 - PHI))
    return (f"M{_n(x)} {_n(ASC)}h{_n(S)}V{_n(CY + (D / 2 - 50) * k)}"
            f"L{_n(x)} {_n(CY + (D / 2 - 50 + S) * k)}Z")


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


def nome_do_rodape(cor: str = "#A3A8B5") -> str:
    """Só a escrita, toda de uma cor, com o "do" vazado numa placa (02/01/2027,
    escolha do usuário: "uma tarja atrás do símbolo do infinito, e a fonte tudo da
    mesma cor, com cinza"). A transparência está no CSS."""
    with _medidas_da_palavra():
        cheios, tracos, haste, aneis, larg = _palavra()
        m, de, ate = 15, S + ESPACO + 100 + ESPACO, S + ESPACO + 200 + ESPACO + D
        letras = _desenho(cheios, tracos, cor)

        def lado(x: float, w: float, anda: float) -> str:
            return (f'<svg x="{_n(x + anda)}" y="-60" width="{_n(w)}" height="200" '
                    f'viewBox="{_n(x)} -60 {_n(w)} 200">{letras}</svg>')

        placa = (f'x="{_n(de - m)}" y="{_n(ASC - m)}" width="{_n(ate - de + 2 * m)}" '
                 f'height="{_n(100 - ASC + 2 * m)}"')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-m} {_n(ASC - m)} '
                f'{_n(larg + 2 * m)} {_n(100 - ASC + 2 * m)}">'
                f'<mask id="m" maskUnits="userSpaceOnUse" {placa}>'
                f'<rect {placa} rx="12" fill="#fff"/>{_desenho(haste, aneis, "#000")}</mask>'
                f'{lado(-1, de - 1, -m)}{lado(ate, larg - ate + 2, m)}'
                f'<rect {placa} rx="12" fill="{cor}" mask="url(#m)"/></svg>')


def simbolo() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
            f'role="img" aria-label="Lodout">{_do_monograma(100, 84)}</svg>')


def caixa_do_topo() -> str:
    """A marca do topo (02/01/2027, pedido do usuário: a imagem em 3D ficava
    "meio borrada" em 42 px): a mesma caixa da página e do nome, de frente e em
    vetor. Peças, lugares e cores são os da caixa em 3D (gerar_icone_caixa.py), a
    pedido dele: "as caixas não são iguais". Aparece em 48 x 36, com as bordas em
    ponto inteiro."""
    with _medidas_da_palavra():
        _, _, haste, aneis, _ = _palavra()
        ini, larg, e = S + 2 * ESPACO + 100, 100 + D, .143
        do = (f'<svg x="{_n(21 - larg * e / 2)}" y="{_n(34 - 122 * e)}" width="{_n(larg * e)}" '
              f'height="{_n(122 * e)}" viewBox="{_n(ini)} -22 {_n(larg)} 122">'
              f'{_desenho(haste, aneis, "#212122")}</svg>')
    tampa, corpo, claro, sombra, aco = "#F7D037", "#F0C52C", "#FBE27C", "#DDA62B", "#4E5158"
    formas = "".join(f'<path fill="{cor}" d="{d}"/>' for cor, d in (
        (aco, "M-1.5 18H1v9h-2.5A1.5 1.5 0 0 1-3 25.5v-6A1.5 1.5 0 0 1-1.5 18z"      # alças
              "M41 18h2.5a1.5 1.5 0 0 1 1.5 1.5v6a1.5 1.5 0 0 1-1.5 1.5H41z"),
        ("#6A6E77", "M-2 20h1v5h-1zM43 20h1v5h-1z"),
        ("#E9B427", "M3 0h36l4 6H-1z"),                                      # tampo
        (claro, "M3 0h36l.7 1H2.3zM1.7 2h38.6l.7 1H1zM.3 4h41.4l.7 1H-.4z"),   # nervuras
        (tampa, "M-1 6h44v5.5a1.5 1.5 0 0 1-1.5 1.5h-41A1.5 1.5 0 0 1-1 11.5z"),
        (claro, "M-1 6h44v1H-1z"),
        ("#15120A", "M1 13h40v1H1z"),                                        # fresta
        (corpo, "M0 14h42v22H0z"),
        (claro, "M1 15h1v20H1zM5 17h1v18H5zM33 17h1v18h-1zM37 15h1v20h-1z"),  # colunas
        (sombra, "M4 15h1v20H4zM8 17h1v18H8zM36 17h1v18h-1zM40 15h1v20h-1zM0 35h42v1H0z"),
        (aco, "M4 10h5v3H4zM5 13h3v4H5zM33 10h5v3h-5zM34 13h3v4h-3z"),       # fechos
        ("#6A6E77", "M4 10h5v1H4zM33 10h5v1h-5z")))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 0 48 36" width="48" height="36">'
            f'{formas}{do}</svg>')


# Cor da pílula de cada lugar; 4 vale para todos os outros. As três primeiras são
# as de faceit.com/en/cs2/rank, lidas em 01/01/2027. Lá o resto é vermelho; aqui é
# um cinza claro simples (pedido do usuário: a cor é só do pódio).
CORES_LUGAR = {1: "#FFD336", 2: "#DEF5FF", 3: "#FF7236", 4: "#B4B6C0"}


def medalha(lugar: int) -> str:
    """Disco escuro da pílula do Ranking: louros e o NOSSO monograma na cor do
    lugar (o desenho de dentro deles é marca deles e não entra)."""
    cor = CORES_LUGAR[lugar]
    louros = ""
    for lado in (-1, 1):
        for k in range(5):
            ang = 90 - lado * (20 + k * 25)
            x = 32 + 24 * math.cos(math.radians(ang))
            y = 32 + 24 * math.sin(math.radians(ang))
            giro = ang - 90 - lado * 30 + (0 if lado > 0 else 180)
            louros += (f'<ellipse rx="4.4" ry="2.3" transform="translate({_n(x)} '
                       f'{_n(y)}) rotate({_n(giro)})"/>')
    mono = _do_monograma(64, 36).replace(BRANCO, cor)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
            f'<circle cx="32" cy="32" r="32" fill="#121212"/><g fill="{cor}">{louros}</g>{mono}</svg>')


def main() -> None:
    for nome, svg in (("favicon.svg", favicon()),
                      ("logo-escura-app.svg", aplicativo()),
                      ("logo-L.svg", simbolo()),
                      ("logo-caixa.svg", caixa_do_topo()),
                      ("nome-rodape.svg", nome_do_rodape()),
                      *((f"medalha-{n}.svg", medalha(n)) for n in CORES_LUGAR)):
        (SITE / "static" / nome).write_text(svg + "\n", encoding="utf-8")
    print("SVGs da marca gerados")


if __name__ == "__main__":
    main()
