"""O nome "lodout" em 3D, com o "do" ligado na frente de uma caixa.

Uso: python scripts/gerar_nome_3d.py   (precisa de numpy, scipy, Pillow e Playwright)

02/01/2027, ideia do usuário: as letras no amarelo e no material da caixa do
topo e, no meio, o infinito em preto numa caixa, só com a tampa, os fechos e a
fresta. Usa as letras de `gerar_marca_svg.py` e a luz de `gerar_icone_caixa.py`.
Gera `nome-3d-36/72/108.webp` (rodapé) e `logo-escura-og.png` (imagem de
compartilhar; depois dele, rode `gerar_og_image.py`).
"""
from __future__ import annotations

import importlib.util
import io
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
from PIL import Image

_spec = importlib.util.spec_from_file_location(
    "gerar_icone_caixa", Path(__file__).with_name("gerar_icone_caixa.py"))
caixa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(caixa)
marca, _bloco, STATIC = caixa.marca, caixa._bloco, caixa.STATIC

PONTOS = 8             # pontos do contorno por unidade do desenho
SOBRA = 40             # unidades de folga em volta do contorno
ESCALA = .80           # o "do" dentro da caixa
HASTE = -22            # onde a haste do "d" acaba ali, para caber embaixo da tampa
VAO = 13               # entre a caixa e as letras
# A caixa vai do alto do "l" ao pé das letras (02/01/2027, pedido do usuário).
ALTO, FRESTA, BASE = -38, -15, 98
FUNDO_CAIXA, FUNDO_LETRA = .28, .20     # meia profundidade
_campos: dict = {}


def _contornos() -> dict:
    """Distância até o contorno das letras e do "do", em unidades do desenho."""
    from playwright.sync_api import sync_playwright
    from scipy.ndimage import distance_transform_edt, gaussian_filter

    with marca._medidas_da_palavra():
        cheios, tracos, haste, aneis, larg = marca._palavra()
        letras, simbolo = marca._desenho(cheios, tracos), marca._desenho(haste, aneis)
        ini = marca.S + 2 * marca.ESPACO + 100
        fim, vao = ini + 100 + marca.D + marca.ESPACO, marca.ESPACO
    larg_caixa = (100 + marca.D) * ESCALA + 28
    x_caixa = ini - vao + VAO
    anda = x_caixa + larg_caixa + VAO - fim
    total = larg + anda

    def parte(de, ate, dx):
        return (f'<g transform="translate({dx} 0)"><svg x="{de}" y="-90" width="{ate - de}" '
                f'height="230" viewBox="{de} -90 {ate - de} 230">{letras}</svg></g>')

    desenhos = {
        "letras": parte(-1, ini - 8, 0) + parte(fim - 12, larg + 4, anda),
        "simbolo": f'<g transform="translate({x_caixa + 15 - ini * ESCALA} '
                   f'{90 - 100 * ESCALA}) scale({ESCALA})"><svg x="0" y="{HASTE}" width="900" '
                   f'height="{130 - HASTE}" viewBox="0 {HASTE} 900 {130 - HASTE}">{simbolo}</svg></g>'}
    w, h = int(total + 2 * SOBRA), 250
    saida = {"total": total, "x_caixa": x_caixa, "larg_caixa": larg_caixa}
    with sync_playwright() as p:
        navegador = p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        for nome, desenho in desenhos.items():
            pagina = navegador.new_page(viewport={"width": w, "height": h},
                                        device_scale_factor=PONTOS)
            pagina.set_content('<body style="margin:0;background:#000"><svg style="display:block" '
                               f'width="{w}" height="{h}" viewBox="{-SOBRA} -100 {w} {h}">{desenho}</svg>')
            dentro = np.asarray(Image.open(io.BytesIO(pagina.screenshot())).convert("L")) > 127
            d = distance_transform_edt(~dentro) - distance_transform_edt(dentro)
            saida[nome] = (gaussian_filter(d, 2.5) / PONTOS).astype(np.float32)
        navegador.close()
    return saida


def _le(nome, u, v):
    campo = _campos[nome]
    a, b = (u + SOBRA) * PONTOS, (v + 100) * PONTOS
    alt, larg = campo.shape
    i, j = np.clip(a, 0, larg - 1.01), np.clip(b, 0, alt - 1.01)
    i0, j0 = i.astype(int), j.astype(int)
    p, q = i - i0, j - j0
    d = ((campo[j0, i0] * (1 - p) + campo[j0, i0 + 1] * p) * (1 - q)
         + (campo[j0 + 1, i0] * (1 - p) + campo[j0 + 1, i0 + 1] * p) * q)
    return d + np.hypot(a - i, b - j) / PONTOS


def _chapa(d, z, meia, raio):
    """O contorno `d` com espessura e borda arredondada."""
    a, b = d + raio, np.abs(z) - meia + raio
    return (np.sqrt(np.maximum(a, 0) ** 2 + np.maximum(b, 0) ** 2)
            + np.minimum(np.maximum(a, b), 0) - raio)


def _cena(ponto, _versao):
    """Distâncias até a pintura, a fresta, os fechos e o "do"."""
    x, y, z = ponto
    meio = _campos["total"] / 2
    u, v = x * 100 + meio, 28 - y * 100
    em_y = lambda n: (28 - n) / 100
    cx = (_campos["x_caixa"] + _campos["larg_caixa"] / 2 - meio) / 100
    larg, fundo, ax = _campos["larg_caixa"] / 200, FUNDO_CAIXA, np.abs(x - cx)
    alto, fresta, base = em_y(ALTO), em_y(FRESTA), em_y(BASE)
    pintura = _chapa(_le("letras", u, v) / 100, z, FUNDO_LETRA, .045)
    pintura = np.minimum(pintura, _bloco(x, y, z, (cx, (fresta - .015 + base) / 2, 0),
                                         (larg - .02, (fresta - .015 - base) / 2, fundo), .045))
    pintura = np.minimum(pintura, _bloco(x, y, z, (cx, (alto + fresta + .015) / 2, 0),
                                         (larg + .025, (alto - fresta - .015) / 2, fundo + .04), .05))
    # As mesmas peças da caixa da página (02/01/2027, pedido do usuário: "as caixas
    # não são iguais"): cinco nervuras na tampa, colunas na frente e uma alça de
    # cada lado.
    for k in np.linspace(-.74, .74, 5):
        pintura = np.minimum(pintura, _bloco(x, y, z, (cx, alto, k * fundo),
                                             (larg - .06, .022, fundo * .125), .02))
    pe = (fresta - .07 - base) / 2
    for c, e in ((larg - .085, .05), (larg * .66, .05)):
        pintura = np.minimum(pintura, _bloco(ax, y, z, (c, base + pe, fundo), (e, pe, .03), .02))
    alca = _bloco(ax, y, z, (larg - .02, fresta - .36, 0), (.06, .17, .17), .025)
    escuro = _bloco(x, y, z, (cx, fresta, 0), (larg - .05, .08, fundo - .05), .02)
    fechos = np.minimum(
        _bloco(ax, y, z, (larg * .66, fresta + .055, fundo + .05), (.085, .05, .04), .02),
        _bloco(ax, y, z, (larg * .66, fresta - .04, fundo + .065), (.06, .08, .035), .02))
    fechos = np.minimum(fechos, alca)
    simbolo = _chapa(_le("simbolo", u, v) / 100, z - fundo, .055, .02)
    return np.stack([pintura, escuro, fechos, np.where(z > fundo - .2, simbolo, 9)])


def _pedaco(args):
    campos, faixa = args
    _campos.update(campos)
    # Bem longe e quase de frente: de perto e de cima, as letras pareciam tombar
    # (02/01/2027, pedido do usuário: "têm que ficar em pé").
    caixa.VERSOES["nome"] = dict(cena=_cena, incl=.20, dist=90.)
    return caixa._faixa(faixa)


def nome(altura: int = 414) -> Image.Image:
    """O nome recortado, com `altura` pontos."""
    campos, zoom = _contornos(), 7.0
    lado = round(altura * 3 / .26)                       # cada ponto é a média de ~3 x 3
    de, ate = int(lado * .34), int(lado * .66)
    passo = (ate - de) // 48 + 1
    with ProcessPoolExecutor() as fila:
        a = np.vstack(list(fila.map(_pedaco, [
            (campos, (j, min(j + passo, ate), lado, "nome", zoom, 0., 0.))
            for j in range(de, ate, passo)])))
    cor = np.where(a[..., :3] > .7, .7 + (1 - np.exp(-(a[..., :3] - .7) * 1.6)) * .3, a[..., :3])
    linhas, colunas = np.where(a[..., 3] > 0)
    corte = np.s_[linhas.min():linhas.max() + 1, colunas.min():colunas.max() + 1]
    alfa = a[..., 3][corte]
    canais = [Image.fromarray((cor[..., i][corte] * alfa).astype(np.float32)) for i in range(3)]
    canais.append(Image.fromarray(alfa.astype(np.float32)))
    tam = (round(alfa.shape[1] * altura / alfa.shape[0]), altura)
    r, g, b, t = (np.asarray(c.resize(tam, Image.Resampling.BOX)) for c in canais)
    rgb = np.clip(np.dstack([r, g, b]) / np.maximum(t, 1e-4)[..., None], 0, 1) ** (1 / 2.2)
    return Image.fromarray((np.dstack([rgb, t]) * 255).round().astype(np.uint8), "RGBA")


def main() -> None:
    grande = nome()
    for altura in (36, 72, 108):
        grande.resize((round(grande.width * altura / grande.height), altura),
                      Image.Resampling.LANCZOS).save(
            STATIC / f"nome-3d-{altura}.webp", quality=94, method=6)
    grande.save(STATIC / "logo-escura-og.png", optimize=True)
    print("nome em 3D gerado em", STATIC, grande.size)


if __name__ == "__main__":
    main()
