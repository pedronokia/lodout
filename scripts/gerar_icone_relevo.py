"""Ícone da aba, dos favoritos e do app em alto-relevo, acabamento "Fade".

Uso: python scripts/gerar_icone_relevo.py   (precisa de numpy e Pillow)

30/12/2026, pedido do usuário: manter o DESENHO do ícone (o monograma "do"
de `gerar_marca_svg.py`) e caprichar no acabamento, em alto-relevo. A forma
vem das mesmas medidas (`S`, `D`, `ASC`, `CY`, raio 39); a altura sai da
distância exata até o traço, sem filtro de imagem, e por isso o reflexo não
tem degraus. Gera `favicon-16/32/48.png`, `favicon.ico`,
`apple-touch-icon.png`, `icon-192.png` e `icon-512.png`. A palavra "lodout"
do topo e as medalhas não mudam.
"""
from __future__ import annotations

import importlib.util
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
_spec = importlib.util.spec_from_file_location(
    "gerar_marca_svg", Path(__file__).with_name("gerar_marca_svg.py"))
marca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(marca)

# Amarelo, laranja, rosa, roxo e azul das skins Fade.
FADE = ((0, "#FFD640"), (.27, "#FF7A2A"), (.54, "#FF2E84"),
        (.80, "#B03CFF"), (1, "#6350FF"))
MEIO = marca.S / 2


def _linear(cor: str) -> np.ndarray:
    return (np.array([int(cor[i:i + 2], 16) for i in (1, 3, 5)]) / 255) ** 2.2


def _borra(a: np.ndarray, s: float) -> np.ndarray:
    """Desfoque gaussiano separável, com a borda repetida."""
    r = max(1, int(3 * s))
    k = np.exp(-.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    for eixo in (0, 1):
        m = np.moveaxis(a, eixo, -1)
        p = np.pad(m, [(0, 0)] * (m.ndim - 1) + [(r, r)], mode="edge")
        n = p.shape[-1] + len(k) - 1
        f = np.fft.irfft(np.fft.rfft(p, n) * np.fft.rfft(k, n), n)
        a = np.moveaxis(f[..., 2 * r:2 * r + m.shape[-1]], -1, eixo)
    return a


def _partes(u: np.ndarray, v: np.ndarray):
    """Distância até a borda (positiva dentro) do anel de trás, da haste e da
    fita da frente, nas unidades do desenho, e onde a fita fica na frente."""
    num = [float(x) for x in re.findall(r"-?\d+\.?\d*",
                                        marca._corrente([50., 50. + marca.D]))]
    # M ini A r r 0 1 0 t1 L t2 A r r 0 1 1 fim
    ini, t1, t2, fim = num[0:2], num[7:9], num[9:11], num[16:18]
    raio, cy, c1, c2 = num[2], marca.CY, 50., 50. + marca.D
    volta = 2 * np.pi

    def arco(cx, p, q, sentido, ponta):
        """Arco de `p` a `q`; `ponta` diz qual lado termina em corte reto."""
        ang = lambda a, b: np.arctan2(b - cy, a - cx)
        anda = (sentido * (ang(u, v) - ang(*p))) % volta
        total = (sentido * (ang(*q) - ang(*p))) % volta
        r = np.hypot(u - cx, v - cy)
        d = MEIO - np.abs(r - raio)
        resta = anda if ponta == "inicio" else total - anda
        d = np.where(np.abs(resta) < 1.2, np.minimum(d, r * np.sin(resta)), d)
        if ponta == "inicio":        # logo antes do corte: fora por pouco
            falta = volta - anda
            fora = np.where(falta < .5, -r * np.sin(falta), -99.)
        else:
            fora = np.where(anda - total < .5, -r * np.sin(anda - total), -99.)
        return np.where(anda <= total, d, np.minimum(fora, d)), anda

    atras, anda = arco(c1, ini, t1, -1, "inicio")
    direita, _ = arco(c2, t2, fim, 1, "fim")
    lx, ly = t2[0] - t1[0], t2[1] - t1[1]
    comp = np.hypot(lx, ly)
    t = ((u - t1[0]) * lx + (v - t1[1]) * ly) / comp
    reta = np.where((t >= 0) & (t <= comp), MEIO - np.abs(
        (u - t1[0]) * ly - (v - t1[1]) * lx) / comp, -99.)
    nova = np.maximum(reta, direita)
    # O relevo começa antes do ponto onde a fita passa a aparecer: sem emenda.
    frente = np.maximum(nova, np.where(anda > .8, atras, -99.))
    visivel = (anda > 1.2) | (nova > -1)
    x1 = c1 + 50
    haste = np.minimum(np.minimum(u - (x1 - marca.S), x1 - u),
                       np.minimum(v - marca.ASC, cy - v))
    return [atras, haste, frente], nova, visivel


def _caixa(v, centro, meia, s):
    return 1 / (1 + np.exp((np.abs(v - centro) - meia) / s))


def _reflexo(n: np.ndarray) -> np.ndarray:
    """Estúdio: painel de luz em cima, faixas dos lados e rebote embaixo."""
    x, y = 2 * n[..., 2] * n[..., 0], 2 * n[..., 2] * n[..., 1]
    e = .36 + .34 * np.clip(-y, 0, 1) - .20 * np.clip(y, 0, 1)
    e += 1.35 * _caixa(y, -.62, .19, .04) * _caixa(x, -.08, .74, .08)
    e += 1.15 * _caixa(x, -.60, .15, .045) * _caixa(y, 0, .34, .10)
    e += .45 * _caixa(x, .86, .06, .03) * _caixa(y, 0, .38, .10)
    e += .55 * _caixa(y, .80, .07, .03) * _caixa(x, .12, .62, .08)
    e -= .13 * _caixa(y, .30, .20, .08)
    return np.clip(e, .04, None)


def _relevo(d: np.ndarray, raio: float, base: np.ndarray, passo: float) -> np.ndarray:
    """Pinta um tubo de metal: `d` é a distância até a borda."""
    k = np.clip(d / raio, 0, 1)
    h = _borra(raio * np.sqrt(np.clip(1 - (1 - k) ** 2, 0, 1)), 1.4)
    gy, gx = np.gradient(h, passo)
    n = np.dstack([-gx, -gy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    e = _reflexo(n)[..., None]
    borda = (1 - n[..., 2:3]) ** 3
    return base * (e * 1.18 + .17 + borda * .12) + np.clip(e - .95, 0, None) * .95


def icone(lado: int, *, largura: float, aro: float, canto: float,
          pequeno: bool = False) -> Image.Image:
    """`largura` do monograma em % do lado; `aro` 0 = quadrado inteiro (app)."""
    n = 1024
    passo = 100 / n
    y, x = np.mgrid[0:n, 0:n] * passo + passo / 2
    esc = largura / (100 + marca.D)
    u = (x - (100 - largura) / 2) / esc
    v = (y - (100 - (100 - marca.ASC) * esc) / 2) / esc + marca.ASC
    dist, nova, visivel = _partes(u, v)
    dist = [d * esc for d in dist]
    mascara = [np.clip(d / passo + .5, 0, 1) for d in dist]
    mascara[2] = mascara[2] * visivel
    nova = np.clip(nova * esc / passo + .5, 0, 1)

    p = np.clip((x * .85 + y * .35 - 8) / 92, 0, 1)
    pontos = [q for q, _ in FADE]
    cores = np.array([_linear(c) for _, c in FADE])
    base = np.dstack([np.interp(p, pontos, cores[:, i]) for i in range(3)])
    if pequeno:                       # metal mais claro para 16 a 48 px
        base = base * 1.45 + .035

    # Fundo liso, sem brilho nem névoa (30/12, pedido do usuário).
    img = np.ones((n, n, 1)) * _linear(marca.FUNDO)

    def sombra(m, dx, dy, b):
        s = _borra(m, b / passo)
        return np.roll(s, (int(dy / passo), int(dx / passo)), (0, 1))[..., None]

    qx, qy = np.abs(x - 50) - (50 - canto), np.abs(y - 50) - (50 - canto)
    fora = canto - (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
                    + np.minimum(np.maximum(qx, qy), 0))
    for i, (d, m) in enumerate(zip(dist, mascara)):
        cor = _relevo(d, MEIO * esc * .97, base, passo)
        if i < 2:                     # sombra de quem passa por cima
            cima = nova if i else np.maximum(nova, mascara[1])
            cor *= 1 - .70 * np.clip(sombra(cima, .25, .35, .75) * 1.25, 0, 1)
        img = img * (1 - m[..., None]) + cor * m[..., None]
    if aro:
        cor = _relevo(np.minimum(fora, aro - fora), aro / 2, base * .72, passo)
        cor *= (1.2 - .5 * (x + y) / 200)[..., None]
        m = np.clip((aro - fora) / passo + .5, 0, 1)[..., None]
        img = img * (1 - m) + cor * m

    img = np.clip(img, 0, None)
    img = np.where(img > .75, .75 + (1 - np.exp(-(img - .75) * 2.2)) * .25, img)
    alfa = np.clip(fora / passo + .5, 0, 1) if canto else np.ones((n, n))
    rgba = np.dstack([np.clip(img, 0, 1) ** (1 / 2.2), alfa]) * 255
    return Image.fromarray(rgba.round().astype(np.uint8), "RGBA").resize(
        (lado, lado), Image.Resampling.LANCZOS)


def grande(lado: int) -> Image.Image:
    return icone(lado, largura=82, aro=3.4, canto=22)


def aba(lado: int) -> Image.Image:
    return icone(lado, largura=88, aro=2.2, canto=22, pequeno=True)


def aplicativo(lado: int) -> Image.Image:
    # Quadrado inteiro: o celular recorta o canto; o desenho fica em 70%.
    return icone(lado, largura=70, aro=0, canto=0).convert("RGB")


def main() -> None:
    with ProcessPoolExecutor(4) as fila:
        abas = dict(zip((16, 32, 48), fila.map(aba, (16, 32, 48))))
        apps = list(fila.map(aplicativo, (180, 192, 512)))
    for lado, img in abas.items():
        img.save(STATIC / f"favicon-{lado}.png", optimize=True)
    abas[48].save(STATIC / "favicon.ico", format="ICO",
                  sizes=[(16, 16), (32, 32), (48, 48)],
                  append_images=[abas[16], abas[32]])
    for nome, img in zip(("apple-touch-icon", "icon-192", "icon-512"), apps):
        img.save(STATIC / f"{nome}.png", optimize=True)
    print("ícones em relevo gerados em", STATIC)


if __name__ == "__main__":
    main()
