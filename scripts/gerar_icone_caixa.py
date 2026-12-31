"""Ícone da aba, dos favoritos e do app: a caixa em 3D com o monograma "do".

Uso: python scripts/gerar_icone_caixa.py   (precisa de numpy e Pillow)

30/12/2026, pedido do usuário: o risco amarelo do "t" lembrou o amarelo da
caixa do jogo, e o ícone virou uma caixa. O desenho é nosso (nenhuma arte da
Valve): formas simples descritas por distância, com luz, sombra e reflexo
calculados por traçado de raios. Três versões, porque detalhe pequeno vira
borrão: "app" (nervuras, fechos e alça), "aba" (32 e 48 px) e "mini" (16 px),
com o símbolo bem grosso. Desde 31/12 (pedido do usuário: "meio magra e meio pro
lado", "apagada", "uma imagem virada de frente") ela é larga, de frente e num
amarelo mais vivo; o que a faz parecer caixa é a câmera um pouco acima, que mostra
o tampo, a fresta escura, os fechos e as nervuras dos lados. Ocupa o quadrado, sem fundo (só o iPhone tem). Gera `favicon-16/32/48.png`,
`favicon.ico`, `icon-180/192/512.png` e `apple-touch-icon.png`.
"""
from __future__ import annotations

import importlib.util
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
_spec = importlib.util.spec_from_file_location(
    "gerar_icone_relevo", Path(__file__).with_name("gerar_icone_relevo.py"))
relevo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(relevo)
marca, _linear = relevo.marca, relevo._linear

# meia largura, meia altura, altura da tampa, fresta, giro e inclinação
VERSOES = {"app": (1.18, .86, .52, .024, 0., .40),
           "aba": (1.18, 1.08, .70, .060, 0., .40),
           "mini": (1.18, 1.10, .70, .115, 0., .38)}
D = .92
AMARELO, VAO, ACO, PRETO = "#F9AC0D", "#15120A", "#54575E", "#0B0C0F"

# Distância até o traço do monograma, numa grade, para ler rápido.
_N = 640
_U = np.linspace(-20, 120 + marca.D, _N)
_V = np.linspace(marca.ASC - 20, 120, _N)
_p, _, _vis = relevo._partes(*np.meshgrid(_U, _V))
_CAMPO = np.maximum(np.maximum(np.maximum(_p[0], _p[1]), np.where(_vis, _p[2], -99)), -25)


def _simbolo(x, y, largura):
    """Distância até o monograma na frente da caixa (positiva fora)."""
    e = (100 + marca.D) / largura
    u, v = (x / largura + .5) * (100 + marca.D), 100 - (y * e + (100 - marca.ASC) / 2)
    i = np.clip((u - _U[0]) / (_U[-1] - _U[0]) * (_N - 1), 0, _N - 1.001)
    j = np.clip((v - _V[0]) / (_V[-1] - _V[0]) * (_N - 1), 0, _N - 1.001)
    a, b = i.astype(int), j.astype(int)
    f, g = i - a, j - b
    return -((_CAMPO[b, a] * (1 - f) + _CAMPO[b, a + 1] * f) * (1 - g)
             + (_CAMPO[b + 1, a] * (1 - f) + _CAMPO[b + 1, a + 1] * f) * g) / e


def _bloco(x, y, z, centro, meia, raio):
    """Distância até um bloco de cantos arredondados."""
    a, b, c = (np.abs(p - q) - m + raio for p, q, m in zip((x, y, z), centro, meia))
    fora = np.sqrt(np.maximum(a, 0) ** 2 + np.maximum(b, 0) ** 2 + np.maximum(c, 0) ** 2)
    return fora + np.minimum(np.maximum(np.maximum(a, b), c), 0) - raio


def _cena(ponto, versao):
    """Distâncias até a pintura, a fresta, as ferragens e o símbolo."""
    x, y, z = ponto
    ax = np.abs(x)
    larg, alt, corte, vao, _, _ = VERSOES[versao]
    pintura = np.minimum(
        _bloco(x, y, z, (0, (corte - vao - alt) / 2, 0), (larg, (alt + corte - vao) / 2, D), .05),
        _bloco(x, y, z, (0, (corte + vao + alt) / 2, 0),
               (larg + .05, (alt - corte - vao) / 2, D + .05), .07))
    fresta = _bloco(x, y, z, (0, corte, 0), (larg - .05, .16, D - .05), .02)
    meio, pe = (corte - alt) / 2, (alt + corte) / 2 - .05
    if versao == "app":
        for c, m in ((.90 * larg, .085), (.655 * larg, .07)):
            pintura = np.minimum(pintura, _bloco(ax, y, z, (c, meio, D), (m, pe, .055), .03))
        pintura = np.minimum(pintura, _bloco(x, y, np.abs(z), (larg, meio, D - .12),
                                             (.055, pe, .075), .03))
        for c in np.linspace(-.68, .68, 5) * D:
            pintura = np.minimum(pintura, _bloco(x, y, z, (0, alt, c),
                                                 (larg - .06, .035, D * .115), .03))
        aco = np.minimum(_bloco(ax, y, z, (.655 * larg, corte + .10, D + .06), (.105, .075, .05), .02),
                         _bloco(ax, y, z, (.655 * larg, corte - .05, D + .075), (.075, .115, .045), .02))
        alca = np.maximum(_bloco(x, y, z, (larg, -.06, 0), (.045, .17, .24), .03),
                          -_bloco(x, y, z, (larg + .06, -.06, 0), (.05, .11, .18), .02))
        barra = _bloco(x, y, z, (larg + .045, -.01, 0), (.03, .035, .19), .025)
        aco = np.minimum(aco, np.minimum(alca, barra))
        tam, cy, rel, gordo = 1.35, meio, .055, .020
    else:
        aco = (_bloco(ax, y, z, (.80 * larg, corte, D + .07), (.13, .17, .06), .02)
               if versao == "mini" else
               _bloco(ax, y, z, (.74 * larg, corte, D + .07), (.10, .17, .06), .02))
        tam, cy, rel, gordo = 1.72, meio, .05, .055
    s, r = _simbolo(x, y - cy, tam) - gordo + .045, .03
    w = np.abs(z - D) - rel + r
    simbolo = (np.sqrt(np.maximum(s, 0) ** 2 + np.maximum(w, 0) ** 2)
               + np.minimum(np.maximum(s, w), 0) - r)
    simbolo = np.where(z > D - .2, simbolo, 9) * .8
    return np.stack([pintura, fresta, aco, simbolo])


def _estudio(x, y):
    """O que o metal reflete: céu claro e três painéis de luz."""
    caixa = lambda v, c, m, s: 1 / (1 + np.exp(np.clip((np.abs(v - c) - m) / s, -40, 40)))
    e = .30 + .55 * np.clip(y, 0, 1) + .10 * np.clip(-y, 0, 1)
    e += 1.5 * caixa(y, .62, .20, .05) * caixa(x, -.25, .55, .08)
    e += .9 * caixa(x, -.80, .12, .05) * caixa(y, .1, .5, .1)
    return e + .55 * caixa(x, .86, .08, .04) * caixa(y, .1, .5, .1)


def _faixa(args):
    """Um pedaço da imagem: cor linear e se o raio acertou a caixa."""
    de, ate, n, versao, zoom, ox, oy = args
    giro, incl = VERSOES[versao][4:]
    j, i = np.mgrid[de:ate, 0:n].astype(np.float32)
    px = (((i + .5) / n - .5) * zoom + ox).ravel()
    py = ((.5 - (j + .5) / n) * zoom + oy).ravel()
    cg, sg, ci, si = np.cos(giro), np.sin(giro), np.cos(incl), np.sin(incl)
    frente = -np.array([sg * ci, si, cg * ci])
    direita = np.array([cg, 0, -sg])
    cima = np.cross(direita, frente)
    olho = -frente * 9
    raio = frente[:, None] * 9 + direita[:, None] * px + cima[:, None] * py
    raio /= np.linalg.norm(raio, axis=0)
    t, acertou, vivo = np.full(px.size, 7.), np.zeros(px.size, bool), np.arange(px.size)
    for _ in range(110):
        d = _cena(olho[:, None] + raio[:, vivo] * t[vivo], versao).min(0)
        t[vivo] += d * .92
        perto = d < .0012
        acertou[vivo[perto]] = True
        vivo = vivo[~perto & (t[vivo] < 12)]
        if not vivo.size:
            break
    cor = np.zeros((px.size, 3))
    h = np.where(acertou)[0]
    if h.size:
        p = olho[:, None] + raio[:, h] * t[h]
        qual = _cena(p, versao).argmin(0)
        passo = np.eye(3)[:, :, None] * .004
        nor = np.stack([_cena(p + e, versao).min(0) - _cena(p - e, versao).min(0) for e in passo])
        nor /= np.linalg.norm(nor, axis=0) + 1e-9
        luz = np.array([[-.42], [.78], [.62]])
        luz /= np.linalg.norm(luz)
        sombra, s = np.ones(h.size), np.full(h.size, .03)
        for _ in range(26):
            d = _cena(p + nor * .01 + luz * s, versao).min(0)
            sombra = np.minimum(sombra, np.clip(9 * d / s, 0, 1))
            s += np.clip(d, .015, .12)
        canto = sum((r - _cena(p + nor * r, versao).min(0)) / r * peso
                    for r, peso in ((.03, .38), (.08, .28), (.16, .20), (.28, .14)))
        canto = np.clip(1 - canto * 1.05, .08, 1)
        v = raio[:, h]
        r = v - 2 * (v * nor).sum(0) * nor
        reflexo = _estudio((r * direita[:, None]).sum(0), (r * cima[:, None]).sum(0))
        reflexo = (reflexo * (.35 + .65 * canto) * (.5 + .5 * sombra))[:, None]
        fresnel = ((1 - np.clip(-(v * nor).sum(0), 0, 1)) ** 4 * .22 * (qual == 0))[:, None]
        difusa = ((.42 + .30 * nor[1] + .16 * nor[2]) * .92 * canto
                  + 1.25 * np.clip((nor * luz).sum(0), 0, 1) * sombra)[:, None]
        tinta = np.array([_linear(c) for c in (AMARELO, VAO, ACO, PRETO)])[qual]
        kd, ks, km = (np.array(k)[qual][:, None] for k in (
            (1, .8, .35, .7), (.05, .01, 0, .032), (.16, 0, .95, 0)))
        c = tinta * (difusa * kd + reflexo * km) + reflexo * (ks + fresnel)
        if versao != "app":          # ferragens e símbolo quase lisos: leem melhor
            c = np.where((qual >= 2)[:, None], _linear("#0C0D10") + reflexo * .012, c)
        cor[h] = c
    return np.dstack([cor.reshape(ate - de, n, 3), acertou.reshape(ate - de, n)])


def _render(fila, n, versao, zoom, ox=0., oy=0.):
    p = (n + 15) // 16
    a = np.vstack(list(fila.map(_faixa, [(j, min(j + p, n), n, versao, zoom, ox, oy)
                                         for j in range(0, n, p)])))
    c = np.where(a[..., :3] > .7, .7 + (1 - np.exp(-(a[..., :3] - .7) * 1.6)) * .3, a[..., :3])
    return np.dstack([c * a[..., 3:], a[..., 3]])


def caixa(fila, lado: int, versao: str, folga: float = 0.) -> Image.Image:
    """A caixa recortada, no maior tamanho que cabe em `lado` x `lado`."""
    y, x = np.where(_render(fila, 384, versao, 3.0)[..., 3] > 0)
    em = lambda q: ((q + .5) / 384 - .5) * 3.0
    x0, x1, y0, y1 = em(x.min() - .5), em(x.max() + .5), em(y.min() - .5), em(y.max() + .5)
    vezes = max(2, 384 // lado)
    a = _render(fila, lado * vezes, versao, max(x1 - x0, y1 - y0) / (1 - 2 * folga),
                (x0 + x1) / 2, -(y0 + y1) / 2)
    b = a.reshape(lado, vezes, lado, vezes, 4).mean((1, 3))
    c = np.clip(b[..., :3] / np.maximum(b[..., 3:], 1e-4), 0, 1) ** (1 / 2.2)
    return Image.fromarray((np.dstack([c, b[..., 3:]]) * 255).round().astype(np.uint8), "RGBA")


def main() -> None:
    with ProcessPoolExecutor() as fila:
        abas = {n: caixa(fila, n, "mini" if n == 16 else "aba") for n in (16, 32, 48)}
        app = {n: caixa(fila, n, "app") for n in (180, 192, 512)}
        iphone = caixa(fila, 720, "app", folga=.02)
    for lado, img in abas.items():
        img.save(STATIC / f"favicon-{lado}.png", optimize=True)
    abas[48].save(STATIC / "favicon.ico", format="ICO",
                  sizes=[(16, 16), (32, 32), (48, 48)], append_images=[abas[16], abas[32]])
    for lado, img in app.items():     # Android e computador: sem fundo
        img.save(STATIC / f"icon-{lado}.png", optimize=True)
    # O iPhone não aceita transparência (pinta de preto): fundo nosso, inteiro,
    # porque ele mesmo arredonda o canto.
    fundo = Image.new("RGBA", iphone.size, marca.FUNDO)
    fundo.alpha_composite(iphone)
    fundo.convert("RGB").resize((180, 180), Image.Resampling.LANCZOS).save(
        STATIC / "apple-touch-icon.png", optimize=True)
    # O contorno do monograma para a caixa viva do rodapé (static/caixa3d.js).
    passo = 3
    campo = np.clip((_CAMPO[::passo, ::passo] + 25) / 40, 0, 1) * 255
    Image.fromarray(campo.round().astype(np.uint8), "L").save(
        STATIC / "caixa3d-simbolo.png", optimize=True)
    print("medidas do monograma:", 100 + marca.D, 100 - marca.ASC)
    print("ícones da caixa gerados em", STATIC)


if __name__ == "__main__":
    main()
