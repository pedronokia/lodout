"""Gera os SVGs da marca "Etiqueta" (05/12, desenho do usuário).

Uso: python scripts/gerar_marca_svg.py   (depois: gerar_assets_marca.py
e gerar_og_image.py, que rasterizam estes SVGs).

A marca é uma etiqueta branca com os dois cantos opostos chanfrados a 45°
(cima à esquerda e baixo à direita) e "lodout" em Outfit 700 escuro,
embaixo à esquerda. As letras viram contorno aqui, com o fontTools, para o
desenho não depender da fonte carregada no navegador nem no rasterizador.

Saídas:
- `templates/partials/_logo_svg.html`: marca completa do topo e do rodapé.
- `static/favicon.svg`: ícone da aba e dos favoritos: quadrado branco
  cheio, de canto reto, com "lod" / "out" escuro (07/12, escolha do
  usuário: "quadrada igual a da Base", mantendo o branco; o amarelo
  #FFC72C ficou no ar por algumas horas e ele preferiu voltar).
- `static/logo-escura-app.svg`: a mesma etiqueta no quadrado inteiro
  escuro, com margem para a máscara do iOS/Android.
- `static/logo-L.svg`: símbolo de reserva do cartão de compartilhamento
  ("lod" / "out" na etiqueta).

Nenhum destes arquivos deve ser editado à mão: mude aqui e gere de novo.
"""
from __future__ import annotations

from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "lodout" / "public_site"
FONTE = SITE / "static" / "fonts" / "outfit-latin.woff2"
BRANCO = "#FFFFFF"
LETRA = "#07090D"      # --chrome-fundo: as letras parecem vazadas no topo
FUNDO = "#0B0E14"      # --bg
FUNDO_ABA = BRANCO     # fundo do ícone da aba (07/12, escolha do usuário)

_fonte = instantiateVariableFont(TTFont(FONTE), {"wght": 700})
_glifos = _fonte.getGlyphSet()
_mapa = _fonte.getBestCmap()
_ALT_X = _fonte["OS/2"].sxHeight


def _desenhar(txt: str, alt: float, track: float, pen, x=0.0, base=0.0):
    esc = alt / _ALT_X
    cur = 0.0
    for ch in txt:
        g = _mapa[ord(ch)]
        _glifos[g].draw(TransformPen(pen, (esc, 0, 0, -esc, x + cur, base)))
        cur += _glifos[g].width * esc + track


def _limites(txt: str, alt: float, track: float):
    pen = BoundsPen(_glifos)
    _desenhar(txt, alt, track, pen)
    return pen.bounds


def _texto(txt: str, alt: float, track: float, x: float, base: float) -> str:
    """Contorno de `txt` com altura-x `alt`, a borda esquerda da tinta em x."""
    x0 = _limites(txt, alt, track)[0]
    pen = SVGPathPen(_glifos, ntos=lambda n: f"{n:.2f}".rstrip("0").rstrip("."))
    _desenhar(txt, alt, track, pen, x - x0, base)
    return pen.getCommands()


def _etiqueta(w: float, h: float, c: float, r: float = 5, rc: float = 14) -> str:
    """Etiqueta w x h com chanfros de c a 45°; r nos cantos retos e rc
    (curva) onde o chanfro encontra as bordas."""
    k = rc * 0.4142
    d = 0.7071
    n = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")
    return (f"M{n(c + k)} 0H{n(w - r)}Q{n(w)} 0 {n(w)} {n(r)}V{n(h - c - k)}"
            f"Q{n(w)} {n(h - c)} {n(w - k * d)} {n(h - c + k * d)}"
            f"L{n(w - c + k * d)} {n(h - k * d)}Q{n(w - c)} {n(h)} {n(w - c - k)} {n(h)}"
            f"H{n(r)}Q0 {n(h)} 0 {n(h - r)}V{n(c + k)}Q0 {n(c)} {n(k * d)} {n(c - k * d)}"
            f"L{n(c - k * d)} {n(k * d)}Q{n(c)} 0 {n(c + k)} 0Z")


def marca() -> str:
    """Etiqueta 236 x 139 (proporção do desenho original), "lodout" de
    x 9,4 a ~175,6 com a base em 131,6."""
    w, h, c, track = 236, 139, 67, 0.6
    alt = 30.0
    for _ in range(30):
        x0, _y0, x1, _y1 = _limites("lodout", alt, track)
        alt *= 166.0 / (x1 - x0)
    letras = _texto("lodout", alt, track, 9.4, 131.6)
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
            f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Lodout">'
            f'<path fill="{BRANCO}" d="{_etiqueta(w, h, c)}"/>'
            f'<path fill="{LETRA}" d="{letras}"/></svg>')


def _icone_corpo(c: float = 26, x: float = 8, base: float = 90,
                 margem: float = 3) -> str:
    """Etiqueta 100 x 100 com "lod" / "out" no maior tamanho que cabe com
    margem dos dois chanfros (escolha do usuário em 05/12). `c` é o
    chanfro; o ícone da aba usa um menor, mais quadrado."""
    track, passo = 0.6, 1.55
    alt = 70.0
    while alt > 5:
        partes, ok = [], True
        for i, t in enumerate(("lod", "out")):
            x0, y0, x1, _ = _limites(t, alt, track)
            b = base - (1 - i) * alt * passo
            topo = b + y0
            direita = 100 - max(0, c - (100 - b)) - margem
            if (x + topo < c + margem or x + (x1 - x0) > direita
                    or topo < max(margem, 4)):
                ok = False
                break
            partes.append(_texto(t, alt, track, x, b))
        if ok:
            return (f'<path fill="{BRANCO}" d="{_etiqueta(100, 100, c, 4, 8)}"/>'
                    f'<path fill="{LETRA}" d="{" ".join(partes)}"/>')
        alt -= 0.5
    raise RuntimeError("o texto do ícone não coube na etiqueta")


def _quadrado_corpo(margem: float = 6, x: float = 8, base: float = 90) -> str:
    """Quadrado 100 x 100 cheio em FUNDO_ABA (branco) com "lod" / "out" no maior
    tamanho que cabe com `margem` das bordas."""
    track, passo = 0.6, 1.55
    alt = 70.0
    while alt > 5:
        partes, ok = [], True
        for i, t in enumerate(("lod", "out")):
            x0, y0, x1, _ = _limites(t, alt, track)
            b = base - (1 - i) * alt * passo
            if b + y0 < margem or x + (x1 - x0) > 100 - margem:
                ok = False
                break
            partes.append(_texto(t, alt, track, x, b))
        if ok:
            return (f'<rect width="100" height="100" fill="{FUNDO_ABA}"/>'
                    f'<path fill="{LETRA}" d="{" ".join(partes)}"/>')
        alt -= 0.5
    raise RuntimeError("o texto do ícone não coube no quadrado")


def favicon() -> str:
    """Ícone da aba e dos favoritos. 07/12 (pedido do usuário): a etiqueta
    branca de 05/12 virou um quadrado cheio de canto reto, como o ícone da
    Base, com o mesmo "lod" / "out" escuro. Ele viu laranja e amarelo e
    preferiu o branco ("como está em branco, só muda o formato")."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
            f'role="img" aria-label="Lodout">{_quadrado_corpo()}</svg>')


def aplicativo() -> str:
    # Quadrado inteiro escuro (iOS/Android aplicam a própria máscara);
    # a etiqueta "lod/out" ocupa 64% no centro, dentro da zona segura de 80%.
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" '
            'role="img" aria-label="Lodout">'
            f'<rect width="512" height="512" fill="{FUNDO}"/>'
            f'<g transform="translate(92 92) scale(3.28)">{_icone_corpo()}</g></svg>')


def simbolo() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
            f'role="img" aria-label="Lodout">{_icone_corpo()}</svg>')


_CABECALHO_PARTIAL = """{# Marca oficial "Etiqueta" (05/12, desenho do usuário): etiqueta
   branca com os cantos de cima à esquerda e de baixo à direita chanfrados
   e "lodout" em Outfit 700 escuro. GERADO por scripts/gerar_marca_svg.py:
   não edite à mão. Incluído no topo (_logo.html) e no rodapé
   (_rodape_links.html); o tamanho quem decide é o CSS
   (.logo-marca svg / .rodape-marca-logo svg). #}
"""


def main() -> None:
    (SITE / "templates" / "partials" / "_logo_svg.html").write_text(
        _CABECALHO_PARTIAL + marca() + "\n", encoding="utf-8")
    for nome, svg in (("favicon.svg", favicon()),
                      ("logo-escura-app.svg", aplicativo()),
                      ("logo-L.svg", simbolo())):
        (SITE / "static" / nome).write_text(svg + "\n", encoding="utf-8")
    print("SVGs da marca gerados")


if __name__ == "__main__":
    main()
