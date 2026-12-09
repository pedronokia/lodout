"""08/12 (pedido do usuário, "o atrativo do site"): a nota com o porquê à
vista -- motivos no destaque da home e na imagem de compartilhamento."""
import io

from PIL import Image

from lodout.public_site import og_cards, server


def test_motivo_partes_separa_texto_e_pontos():
    assert og_cards._motivo_partes("Preço 22% abaixo do típico (+26)") == (
        "Preço 22% abaixo do típico", "+26")
    assert og_cards._motivo_partes("Subiu rápido (-5)") == ("Subiu rápido", "−5")
    assert og_cards._motivo_partes("Sem pontos") == ("Sem pontos", "")


def test_filtro_motivo_pontos_igual_a_etiqueta_do_item():
    assert server._motivo_pontos("Mais gente querendo comprar (+20)") == "+20"
    assert server._motivo_pontos("Subiu rápido (-5)") == "−5"
    assert server._motivo_pontos("Sem pontos") == ""
    assert server._motivo_pontos(None) == ""


def test_cartao_do_item_com_motivos_muda_a_imagem_e_o_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(og_cards, "_dir_cache", lambda: tmp_path)
    sem = og_cards.cartao_item_em_cache("AK-47 | Redline", 87, "R$ 43,50", "milspec", None)
    com = og_cards.cartao_item_em_cache(
        "AK-47 | Redline", 87, "R$ 43,50", "milspec", None,
        ["Preço 22% abaixo do típico (+26)", "Volume 2,3x a média (+7)",
         "Subiu rápido (-5)"])
    assert sem != com
    assert len(list(tmp_path.glob("*.png"))) == 2
    with Image.open(io.BytesIO(com)) as img:
        assert img.size == (og_cards.LARGURA, og_cards.ALTURA)
        # Etiqueta verde do "+26" na faixa dos motivos.
        verdes = sum(1 for x in range(550, 640, 2) for y in range(370, 420, 2)
                     if img.getpixel((x, y))[1] > 150 and img.getpixel((x, y))[0] < 120)
    assert verdes > 0


def test_desgaste_sai_do_nome_na_imagem_com_motivos():
    """08/12, no ar: "M4A1-S | Emphorosaur-S (Pouc…" -- com os motivos o
    nome tem só 2 linhas, então o desgaste vai para uma linha própria."""
    m = og_cards._DESGASTE_RE.match("M4A1-S | Emphorosaur-S (Pouco Usada)")
    assert m and m.groups() == ("M4A1-S | Emphorosaur-S", "(Pouco Usada)")
    assert og_cards._DESGASTE_RE.match("Caixa Kilowatt") is None
