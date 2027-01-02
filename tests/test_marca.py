"""O nome da marca em 3D (02/01/2027, ideias do usuário)."""
from pathlib import Path

from PIL import Image

STATIC = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")


def test_nome_amarelo_com_o_infinito_preto_na_caixa_do_meio():
    for altura in (36, 72, 108):
        img = Image.open(STATIC / f"nome-3d-{altura}.webp").convert("RGBA")
        assert img.height == altura and abs(img.width / altura - 129 / 36) < .03
        larg = img.width
        escuros = [x for x in range(larg) for y in range(altura // 3, altura)
                   if img.getpixel((x, y))[3] > 200 and max(img.getpixel((x, y))[:3]) < 60]
        assert larg * .28 < min(escuros) < larg * .34 and larg * .60 < max(escuros) < larg * .66
        # Pedido do usuário: a caixa na mesma altura das letras, em cima e embaixo.
        alto = lambda a, b: [y for y in range(altura) if any(
            img.getpixel((x, y))[3] > 128 for x in range(int(larg * a), int(larg * b)))]
        letra, caixa = alto(0, .07), alto(.30, .64)
        assert abs(letra[0] - caixa[0]) <= altura // 24 and abs(letra[-1] - caixa[-1]) <= altura // 24


def test_letras_do_nome_em_pe():
    """"As letras têm que ficar em pé" (02/01/2027): os lados do "l" são retos."""
    img = Image.open(STATIC / "logo-escura-og.png").convert("RGBA")
    meio = img.width // 15
    lados = [[x for x in range(meio) if img.getpixel((x, y))[3] > 128]
             for y in range(img.height // 8, img.height * 7 // 8, 20)]
    for ponta in (0, -1):
        xs = [l[ponta] for l in lados]
        assert max(xs) - min(xs) <= img.width // 200


def test_nome_do_rodape_e_nokia_no_amarelo_da_caixa():
    assert "& footer.rodape .rodape-nome { display: block; width: 129px; height: 36px;" in CSS
    assert "a.rodape-autor-nome { color: var(--caixa); }" in CSS
