"""A caixa do dia, fechada e aberta (02/01/2027, ideia do usuário).

Uso: python scripts/gerar_caixa_aberta.py   (precisa de numpy e Pillow)

É a caixa do app (`gerar_icone_caixa.py`), com a mesma luz. Aberta, a tampa
gira na dobradiça de trás e o miolo fica vazio. As duas saem no mesmo quadro,
para uma trocar pela outra sem pular. Gera `caixa-dia-fechada.webp` e
`caixa-dia-aberta.webp` (480 x 480, mostradas em até 240 px).
"""
from __future__ import annotations

import importlib.util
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

LADO, ANGULO = 480, 1.15
M = dict(caixa.TOPO, giro=-.30)


def _aberta(ponto, _versao):
    """Pintura, miolo, ferragens e símbolo, com a tampa levantada."""
    x, y, z = ponto
    corte, d, larg, alt = M["corte"], M["d"], M["larg"], M["alt"]
    corpo = caixa._cena(ponto, "base")
    corpo = np.maximum(corpo, y - corte + .01)                 # só o que fica abaixo da fresta
    vazio = caixa._bloco(x, y, z, (0, corte, 0), (larg - .10, 1.0, d - .10), .04)
    corpo[0], corpo[1] = np.maximum(corpo[0], -vazio), 9
    # O miolo é a parede de dentro, no preto da fresta.
    forro = np.maximum(caixa._bloco(x, y, z, (0, corte - .6, 0), (larg - .07, .58, d - .07), .03), -vazio)
    fundo = caixa._bloco(x, y, z, (0, corte - 1.02, 0), (larg - .08, .03, d - .08), .01)
    corpo[1] = np.minimum(forro, fundo)
    c, s = np.cos(ANGULO), np.sin(ANGULO)
    py, pz = y - corte, z + d                                  # a dobradiça, atrás
    ty, tz = c * py - s * pz + corte, s * py + c * pz - d
    tampa = np.maximum(caixa._cena((x, ty, tz), "base"), corte + .01 - ty)
    oco = caixa._bloco(x, ty, tz, (0, corte, 0), (larg - .08, alt - corte - .09, d - .08), .04)
    tampa[0], tampa[1] = np.maximum(tampa[0], -oco), 9
    tampa[3] = 9
    return np.minimum(corpo, tampa)


def _pedaco(args):
    caixa.VERSOES["base"] = M
    caixa.VERSOES["aberta"] = dict(M, cena=_aberta)
    return caixa._faixa(args)


def _render(fila, n, versao, zoom, ox, oy):
    p = (n + 31) // 32
    a = np.vstack(list(fila.map(_pedaco, [(j, min(j + p, n), n, versao, zoom, ox, oy)
                                          for j in range(0, n, p)])))
    c = np.where(a[..., :3] > .7, .7 + (1 - np.exp(-(a[..., :3] - .7) * 1.6)) * .3, a[..., :3])
    return np.dstack([c * a[..., 3:], a[..., 3]])


def main() -> None:
    with ProcessPoolExecutor() as fila:
        # O quadro é o da aberta, a maior das duas.
        y, x = np.where(_render(fila, 200, "aberta", 6., 0., .6)[..., 3] > 0)
        em = lambda q: ((q + .5) / 200 - .5) * 6.
        zoom = max(em(x.max()) - em(x.min()), em(y.max()) - em(y.min())) + .12
        ox, oy = (em(x.min()) + em(x.max())) / 2, .6 - (em(y.min()) + em(y.max())) / 2
        for nome, versao in (("fechada", "base"), ("aberta", "aberta")):
            a = _render(fila, LADO * 2, versao, zoom, ox, oy)
            b = a.reshape(LADO, 2, LADO, 2, 4).mean((1, 3))
            c = np.clip(b[..., :3] / np.maximum(b[..., 3:], 1e-4), 0, 1) ** (1 / 2.2)
            Image.fromarray((np.dstack([c, b[..., 3:]]) * 255).round().astype(np.uint8), "RGBA").save(
                caixa.STATIC / f"caixa-dia-{nome}.webp", quality=92, method=6)
    print("caixa do dia gerada em", caixa.STATIC)


if __name__ == "__main__":
    main()
