"""Ícone da aba, dos favoritos e do app: a caixa em 3D com o monograma "do".

Uso: python scripts/gerar_icone_caixa.py   (precisa de numpy e Pillow)

30/12/2026, pedido do usuário: o risco amarelo do "t" lembrou o amarelo da
caixa do jogo, e o ícone virou uma caixa. O desenho é nosso (nenhuma arte da
Valve): formas simples descritas por distância, com luz, sombra e reflexo
calculados por traçado de raios. Na aba (16, 24, 32 e 48 px) ela é
desenhada ponto a ponto (`aba`), de frente e com o símbolo grande.
No app, desde 31/12 (pedido do usuário: "meio magra e meio pro lado", "apagada", "uma
imagem virada de frente", "a qualidade melhor possível") a caixa é larga, de
frente e num amarelo mais vivo; o que a faz parecer caixa é a câmera um pouco
acima, que mostra o tampo, a fresta escura, os fechos e as nervuras. Ocupa o
quadrado inteiro, sem fundo (só o iPhone tem). Gera `favicon-16/24/32/48.png`,
`favicon.ico`, `icon-180/192/512.png` e `apple-touch-icon.png`.
"""
from __future__ import annotations

import importlib.util
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
_spec = importlib.util.spec_from_file_location(
    "gerar_icone_relevo", Path(__file__).with_name("gerar_icone_relevo.py"))
relevo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(relevo)
marca, _linear = relevo.marca, relevo._linear

# Meia largura, meia altura, altura e meia largura da fresta, profundidade,
# sobra da tampa e inclinação da câmera.
INCL = .40
APP = dict(larg=1.18, alt=.86, corte=.52, vao=.024, d=.92, beira=.05, giro=0.,
           tam=1.35, gordo=.020)
# Mais baixa e com o símbolo maior: a da caixa do dia (gerar_caixa_aberta.py).
TOPO = dict(APP, larg=1.2, alt=.80, corte=.48, giro=-.36, tam=1.42, gordo=.026)


VERSOES = {"app": APP}
AMARELO, VAO, ACO, PRETO = "#F9AC0D", "#15120A", "#54575E", "#0B0C0F"

# Distância até o traço do monograma, numa grade, para ler rápido.
_N = 640
_U = np.linspace(-20, 120 + marca.D, _N)
_V = np.linspace(marca.ASC - 20, 120, _N)
_u, _v = np.meshgrid(_U, _V)
_p, _, _vis = relevo._partes(_u, _v)
# Aqui a haste do "d" desce até a diagonal: em 3D, a ponta reta dela virava um degrau.
_p[1] = np.minimum(np.minimum(_u - (100 - marca.S), 100 - _u), np.minimum(
    _v - marca.ASC, marca.CY + (50 + marca.D / 2 - _u) * np.tan(np.radians(90 - marca.PHI)) - _v))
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
    m = VERSOES[versao]
    larg, alt, corte, vao, d, beira = (m[k] for k in ("larg", "alt", "corte", "vao", "d", "beira"))
    pintura = np.minimum(
        _bloco(x, y, z, (0, (corte - vao - alt) / 2, 0), (larg, (alt + corte - vao) / 2, d), .05),
        _bloco(x, y, z, (0, (corte + vao + alt) / 2, 0),
               (larg + beira, (alt - corte - vao) / 2, d + beira), .07))
    fresta = _bloco(x, y, z, (0, corte, 0), (larg - .05, .16, d - .05), .02)
    meio, pe = (corte - alt) / 2, (alt + corte) / 2 - .05
    for c, e in ((.90 * larg, .085), (.655 * larg, .07)):
        pintura = np.minimum(pintura, _bloco(ax, y, z, (c, meio, d), (e, pe, .055), .03))
    pintura = np.minimum(pintura, _bloco(ax, y, np.abs(z), (larg, meio, d - .12),
                                         (.055, pe, .075), .03))
    for c in np.linspace(-.68, .68, 5) * d:
        pintura = np.minimum(pintura, _bloco(x, y, z, (0, alt, c),
                                             (larg - .06, .035, d * .115), .03))
    aco = np.minimum(_bloco(ax, y, z, (.655 * larg, corte + .10, d + .06), (.105, .075, .05), .02),
                     _bloco(ax, y, z, (.655 * larg, corte - .05, d + .075), (.075, .115, .045), .02))
    # Uma alça de cada lado, no lugar e no formato da caixa do jogo (02/01/2027,
    # pedido do usuário): placa escura encaixada no alto da lateral, com a barra no
    # meio. Antes havia só a da direita, menor.
    ya = meio + .20
    alca = np.maximum(_bloco(ax, y, z, (larg, ya, 0), (.055, .24, .34), .03),
                      -_bloco(ax, y, z, (larg + .07, ya, 0), (.06, .165, .26), .02))
    barra = _bloco(ax, y, z, (larg + .05, ya + .03, 0), (.035, .045, .27), .03)
    aco = np.minimum(aco, np.minimum(alca, barra))
    tam, cx, cy, rel, gordo = m["tam"], 0, meio, .055, m["gordo"]
    s, r = _simbolo(x - cx, y - cy, tam) - gordo + .045, .03
    w = np.abs(z - d) - rel + r
    simbolo = (np.sqrt(np.maximum(s, 0) ** 2 + np.maximum(w, 0) ** 2)
               + np.minimum(np.maximum(s, w), 0) - r)
    simbolo = np.where(z > d - .2, simbolo, 9) * .8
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
    m = VERSOES[versao]                  # o nome em 3D traz a cena e a câmera dele
    cena, giro = m.get("cena", _cena), m.get("giro", 0.)
    incl, dist = m.get("incl", INCL), m.get("dist", 9.)
    j, i = np.mgrid[de:ate, 0:n].astype(np.float32)
    px = (((i + .5) / n - .5) * zoom + ox).ravel()
    py = ((.5 - (j + .5) / n) * zoom + oy).ravel()
    frente = -np.array([np.sin(giro) * np.cos(incl), np.sin(incl),      # um pouco de cima
                        np.cos(giro) * np.cos(incl)])
    direita = np.array([np.cos(giro), 0, -np.sin(giro)])
    cima = np.cross(direita, frente)
    plano = direita[:, None] * px + cima[:, None] * py
    olho = np.repeat(-frente[:, None] * dist, px.size, 1)
    raio = frente[:, None] * dist + plano
    raio /= np.linalg.norm(raio, axis=0)
    t, acertou, vivo = np.full(px.size, dist - 2), np.zeros(px.size, bool), np.arange(px.size)
    for _ in range(110):
        d = cena(olho[:, vivo] + raio[:, vivo] * t[vivo], versao).min(0)
        t[vivo] += d * .92
        perto = d < .0012
        acertou[vivo[perto]] = True
        vivo = vivo[~perto & (t[vivo] < dist + 3)]
        if not vivo.size:
            break
    cor = np.zeros((px.size, 3))
    h = np.where(acertou)[0]
    if h.size:
        p = olho[:, h] + raio[:, h] * t[h]
        qual = cena(p, versao).argmin(0)
        passo = np.eye(3)[:, :, None] * .004
        nor = np.stack([cena(p + e, versao).min(0) - cena(p - e, versao).min(0) for e in passo])
        nor /= np.linalg.norm(nor, axis=0) + 1e-9
        luz = np.array([[-.42], [.78], [.62]])
        luz /= np.linalg.norm(luz)
        sombra, s = np.ones(h.size), np.full(h.size, .03)
        for _ in range(26):
            d = cena(p + nor * .01 + luz * s, versao).min(0)
            sombra = np.minimum(sombra, np.clip(9 * d / s, 0, 1))
            s += np.clip(d, .015, .12)
        canto = sum((r - cena(p + nor * r, versao).min(0)) / r * peso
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
        cor[h] = c
    return np.dstack([cor.reshape(ate - de, n, 3), acertou.reshape(ate - de, n)])


def _render(fila, n, versao, zoom, ox=0., oy=0.):
    p = (n + 15) // 16
    a = np.vstack(list(fila.map(_faixa, [(j, min(j + p, n), n, versao, zoom, ox, oy)
                                         for j in range(0, n, p)])))
    c = np.where(a[..., :3] > .7, .7 + (1 - np.exp(-(a[..., :3] - .7) * 1.6)) * .3, a[..., :3])
    return np.dstack([c * a[..., 3:], a[..., 3]])


def caixa(fila, lado: int, versao="app", folga: float = 0.) -> Image.Image:
    """A caixa recortada, no maior tamanho que cabe em `lado` x `lado`."""
    alcance = 4.2 if VERSOES[versao]["giro"] else 3.0
    y, x = np.where(_render(fila, 384, versao, alcance)[..., 3] > 0)
    em = lambda q: ((q + .5) / 384 - .5) * alcance
    x0, x1, y0, y1 = em(x.min() - .5), em(x.max() + .5), em(y.min() - .5), em(y.max() + .5)
    zoom, ox, oy = max(x1 - x0, y1 - y0) / (1 - 2 * folga), (x0 + x1) / 2, -(y0 + y1) / 2
    vezes = max(3, 1024 // lado)
    a = _render(fila, lado * vezes, versao, zoom, ox, oy)
    b = a.reshape(lado, vezes, lado, vezes, 4).mean((1, 3))
    c = np.clip(b[..., :3] / np.maximum(b[..., 3:], 1e-4), 0, 1) ** (1 / 2.2)
    return Image.fromarray((np.dstack([c, b[..., 3:]]) * 255).round().astype(np.uint8), "RGBA")


def _simbolo_da_aba(k: int = 6) -> Image.Image:
    """Máscara do "do" ligado, mais grosso que na logo: em 16 px o traço normal some."""
    grosso, alto = 32.0, 20.0                       # alto: quanto a haste passa do anel
    with marca._medidas_da_palavra():
        marca.S, marca.R = grosso, (100 - grosso) / 2
        marca.PHI = float(np.degrees(np.arccos(marca.R / (marca.D / 2))))
        phi, c0, c1 = marca.PHI, 50.0, 50.0 + marca.D
        a, b = marca._pt(c0, phi), marca._pt(c1, 180 + phi)
        fim = marca._corte(c1, 90, a, b) + 360
    img = Image.new("L", (round((c1 + 50) * k), round((100 + alto) * k)))
    t = ImageDraw.Draw(img)
    anel = lambda c: [(c - 50) * k, alto * k, (c + 50) * k, (100 + alto) * k]
    t.arc(anel(c0), 0, 360, 255, round(grosso * k))
    t.arc(anel(c1), 180 + phi, fim, 255, round(grosso * k))
    t.line([(x * k, (y + alto) * k) for x, y in (a, b)], 255, round(grosso * k))
    t.rectangle([(100 - grosso) * k, 0, 100 * k - 1, (50 + alto) * k], 255)
    return img


def aba(lado: int) -> Image.Image:
    """O ícone da aba: a caixa de frente com o símbolo bem grande (02/01/2027, pedido
    do usuário: a caixa sem ele "não dá referência nenhuma ao site"). Nesse tamanho o
    que faz parecer caixa é a tampa clara com a fresta, os dois fechos e uma alça de
    cada lado (pedido dele no mesmo dia). As medidas são numa grade de 16 e caem
    sempre num pixel inteiro."""
    em = lambda p: (p * lado + 7) // 16
    img = Image.new("RGBA", (lado, lado))
    tinta = ImageDraw.Draw(img)
    lateral, escuro = "#C98A10", "#1A150A"
    for cor, x, y, w, h in (
            ("#FFE48A", 1, 0, 14, 1), ("#FFE48A", 0, 1, 16, 1), ("#FFC733", 0, 2, 16, 2),  # tampa
            ("#1A150A", 1, 4, 14, 1), ("#F8B91B", 1, 5, 14, 11),                           # fresta, corpo
            (lateral, 0, 5, 1, 11), (lateral, 15, 5, 1, 11), (escuro, 0, 4, 16, 1),
            (escuro, 0, 7, 1, 4), (escuro, 15, 7, 1, 4),                                   # alças
            (escuro, 3, 3, 2, 3), (escuro, 11, 3, 2, 3)):                                  # fechos
        tinta.rectangle((em(x), em(y), em(x + w) - 1, em(y + h) - 1), fill=cor)
    x0, y0, x1, y1 = em(2), em(7), em(14), em(15)
    simbolo = _simbolo_da_aba().resize((x1 - x0, y1 - y0), Image.Resampling.BOX)
    img.paste("#111317", (x0, y0), simbolo)
    return img


def main() -> None:
    abas = {n: aba(n) for n in (16, 24, 32, 48)}
    with ProcessPoolExecutor() as fila:
        app = {n: caixa(fila, n) for n in (180, 192, 512)}
        iphone = caixa(fila, 720, folga=.02)
    for lado, img in abas.items():
        img.save(STATIC / f"favicon-{lado}.png", optimize=True)
    abas[48].save(STATIC / "favicon.ico", format="ICO",
                  sizes=[(n, n) for n in abas], append_images=[abas[16], abas[24], abas[32]])
    for lado, img in app.items():     # Android e computador: sem fundo
        img.save(STATIC / f"icon-{lado}.png", optimize=True)
    # O iPhone não aceita transparência (pinta de preto): fundo nosso, inteiro,
    # porque ele mesmo arredonda o canto.
    fundo = Image.new("RGBA", iphone.size, marca.FUNDO)
    fundo.alpha_composite(iphone)
    fundo.convert("RGB").resize((180, 180), Image.Resampling.LANCZOS).save(
        STATIC / "apple-touch-icon.png", optimize=True)
    print("ícones da caixa gerados em", STATIC)


if __name__ == "__main__":
    main()
