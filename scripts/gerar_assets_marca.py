"""Regera os PNGs da marca a partir dos SVGs em static/.

Uso: python scripts/gerar_assets_marca.py

Fontes:
- `logo-L.svg`: o "odo" ligado, branco e sem fundo, usado quando um item
  do cartão não tem ícone em cache.

Os SVGs saem de `scripts/gerar_marca_svg.py` (rode-o antes). Os ícones da
aba e do app (PNG e ICO) saem de `scripts/gerar_icone_caixa.py` desde 30/12, e
o nome do cartão (`logo-escura-og.png`), de `scripts/gerar_nome_3d.py`.
- `logo-lodout.svg`: marca de 25/11, mantida só como histórico; não
  é mais usada no cartão de compartilhamento.

Nenhum PNG da marca deve ser editado à mão. O Outfit é embutido
no HTML de renderização para que o texto dos SVGs não caia no fallback.
"""
from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
FONTE_OUTFIT = STATIC / "fonts" / "outfit-latin.woff2"
LANCZOS = getattr(Image, "Resampling", Image).LANCZOS


def _html(svg: str, fundo: str | None) -> str:
    css_fundo = fundo or "transparent"
    fonte = base64.b64encode(FONTE_OUTFIT.read_bytes()).decode("ascii")
    return (
        '<!doctype html><html><head><meta charset="utf-8"><style>'
        "@font-face{font-family:Outfit;src:url(data:font/woff2;base64,"
        + fonte
        + ") format('woff2');font-weight:600 800;font-display:block;}"
        "html,body{margin:0;padding:0;overflow:hidden;background:"
        + css_fundo
        + ";}"
        "svg{display:block;width:100vw;height:100vh;}"
        "svg text{font-family:Outfit,sans-serif;font-weight:700;}"
        "</style></head><body>" + svg + "</body></html>"
    )


def _render(pagina, svg: str, largura: int, altura: int,
            fundo: str | None = None, fator: int = 4) -> Image.Image:
    pagina.set_viewport_size({"width": largura * fator,
                              "height": altura * fator})
    pagina.set_content(_html(svg, fundo))
    pagina.evaluate("() => document.fonts.ready.then(() => true)")
    dados = pagina.screenshot(omit_background=fundo is None)
    img = Image.open(io.BytesIO(dados)).convert(
        "RGBA" if fundo is None else "RGB")
    if fator == 1:
        return img
    # Renderizar em 4x e reduzir com LANCZOS mantém o anel e o "L"
    # legíveis em 16px, onde um raster direto ficava com escada.
    return img.resize((largura, altura), LANCZOS)


def _salvar_png(img: Image.Image, nome: str, modo: str = "RGBA") -> None:
    if modo == "RGB":
        img = img.convert("RGB")
    img.save(STATIC / nome, "PNG", optimize=True)


def main() -> None:
    """Os SVGs abaixo são a fonte; nada de PNG editado à mão."""
    simbolo_og = (STATIC / "logo-L.svg").read_text(encoding="utf-8")

    with sync_playwright() as p:
        navegador = p.chromium.launch()
        pagina = navegador.new_page(device_scale_factor=1)

        # Símbolo de reserva dos cartões de item sem ícone em cache.
        _salvar_png(_render(pagina, simbolo_og, 440, 440, fator=1),
                    "logo-L.png")

        navegador.close()

    print("assets da marca regenerados em", STATIC)


if __name__ == "__main__":
    main()
