"""Contorno exato do monograma "do", para quem desenha com relevo.

Não gera arquivo: `gerar_icone_caixa.py` usa daqui a distância até o traço. A
palavra em metal do topo (30/12) saiu em 02/01/2027, quando a caixa tomou o lugar.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
_spec = importlib.util.spec_from_file_location(
    "gerar_marca_svg", Path(__file__).with_name("gerar_marca_svg.py"))
marca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(marca)

MEIO = marca.S / 2


def _linear(cor: str) -> np.ndarray:
    return (np.array([int(cor[i:i + 2], 16) for i in (1, 3, 5)]) / 255) ** 2.2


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
