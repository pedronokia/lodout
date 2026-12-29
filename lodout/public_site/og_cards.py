"""Imagens de prévia (Open Graph, 1200x630) pra quando um link do Lodout
é colado no Discord, WhatsApp, X etc.

- `cartao_padrao()`: marca oficial "Escura Alto Contraste" (sem TM),
  fundo do tema e texto curto em Outfit / Geist. Gera o
  `static/og-image.png` (via scripts/gerar_og_image.py) usado pelas
  páginas sem imagem própria.
- `cartao_item(...)`: um por item, com ícone, nome, nota, preço e a cor
  da raridade. Feito só com dado já guardado (scan + ícone já em cache
  local): gerar a prévia nunca consulta a Steam nem o CDN dela.

Pillow já é dependência do site (icon_cache.py); as fontes são as mesmas
que o site serve (static/fonts): Outfit no título e Geist no texto e
nos números (desde 27/11, como no site: sem a Geist Mono).
"""
from __future__ import annotations

import functools
import hashlib
import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from lodout import _paths
from lodout._paths import atomic_write_bytes

LARGURA, ALTURA = 1200, 630
_FONTES = {
    "outfit": Path(__file__).parent / "static" / "fonts" / "outfit-latin.woff2",
    "geist": Path(__file__).parent / "static" / "fonts" / "geist-latin.woff2",
}

# Mesmas cores do tema Cobalto & Grafite (style.css :root e .raridade-*, .nota-*).
_FUNDO = (11, 14, 20)           # --bg #0B0E14
_SUPERFICIE = (18, 23, 34)      # --surface #121722
_TEXTO = (255, 255, 255)
_TEXTO_FRACO = (154, 168, 191)  # --text-muted #9AA8BF
_ACENTO = (92, 164, 255)        # --accent-bright #5CA4FF
_LARANJA = _ACENTO              # compatibilidade com importadores internos
_CORES_NOTA = {"alta": (57, 194, 102), "media": (242, 187, 37),
               "baixa": (154, 168, 191)}
_CORES_RARIDADE = {
    "consumer": (176, 195, 217), "industrial": (94, 152, 217),
    "milspec": (75, 105, 255), "restricted": (136, 71, 255),
    "classified": (211, 44, 230), "covert": (235, 75, 75),
    "dourado": (228, 174, 57),
}
# Cache em disco: ~185 itens x poucas dezenas de KB. Teto pra não
# acumular versões antigas (nota/preço mudam a cada coleta).
_CACHE_MAX_ARQUIVOS = 800


@functools.lru_cache(maxsize=64)
def _fonte(tamanho: int, peso: int = 400,
           familia: str = "geist") -> ImageFont.FreeTypeFont:
    """Fonte do cartão. Cada número aparece sozinho (nota, preço), então
    não precisa de algarismos tabulares."""
    f = ImageFont.truetype(str(_FONTES[familia]), tamanho)
    try:
        f.set_variation_by_axes([peso])
    except (OSError, ValueError):
        pass
    return f


def _quebrar(texto: str, fonte, largura_max: int, linhas_max: int) -> "list[str]":
    """Quebra por palavra; corta com reticências se passar de linhas_max."""
    palavras, linhas, atual = texto.split(), [], ""
    for p in palavras:
        teste = f"{atual} {p}".strip()
        if fonte.getlength(teste) <= largura_max:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    if len(linhas) > linhas_max:
        linhas = linhas[:linhas_max]
        ultima = linhas[-1]
        while ultima and fonte.getlength(ultima + "…") > largura_max:
            ultima = ultima[:-1]
        linhas[-1] = ultima.rstrip() + "…"
    return linhas


_LOGO = Path(__file__).parent / "static" / "logo-escura-og.png"
_SIMBOLO = Path(__file__).parent / "static" / "logo-L.png"


@functools.lru_cache(maxsize=8)
def _carregar_logo(largura: int) -> Image.Image:
    with Image.open(_LOGO) as raw:
        logo = raw.convert("RGBA")
    out = logo.resize((largura, round(logo.height * largura / logo.width)), Image.LANCZOS)
    out.load()
    return out


@functools.lru_cache(maxsize=8)
def _carregar_simbolo(altura: int, opacidade: float = 1.0) -> Image.Image:
    with Image.open(_SIMBOLO) as raw:
        simbolo = raw.convert("RGBA")
    largura = round(simbolo.width * altura / simbolo.height)
    out = simbolo.resize((largura, altura), Image.LANCZOS)
    if opacidade < 1:
        out.putalpha(out.getchannel("A").point(lambda a: round(a * opacidade)))
    out.load()
    return out


def _simbolo(img: Image.Image, x: int, y: int, altura: int,
             opacidade: float = 1.0) -> None:
    """Símbolo de reserva: o ícone "lod/out" da marca (static/logo-L.svg
    em PNG transparente), usada só quando o item não tem ícone em cache.
    (x, y) é o canto de cima à esquerda e `altura` a altura em pixels."""
    simbolo = _carregar_simbolo(altura, opacidade)
    img.paste(simbolo, (x, y), simbolo)


def _estrela(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float,
             cor) -> None:
    """★ desenhada (as fontes servidas pelo site não têm o glifo)."""
    import math
    pontos = []
    for i in range(10):
        raio = r if i % 2 == 0 else r * 0.45
        ang = -math.pi / 2 + i * math.pi / 5
        pontos.append((cx + raio * math.cos(ang), cy + raio * math.sin(ang)))
    d.polygon(pontos, fill=cor)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def cartao_padrao() -> bytes:
    """Cartão padrão: fundo #0B0E14 (Cobalto & Grafite), marca oficial sem TM,
    título curto em Outfit e uma linha de dados em Geist. Sem faixas ou
    brilhos: o texto e a marca são os únicos elementos."""
    img = Image.new("RGB", (LARGURA, ALTURA), _FUNDO)
    d = ImageDraw.Draw(img)
    # Palavra "lodout" (14/12, ~3,7:1): 360 px de largura dão ~98 de altura
    # (y 200 a 298), acima do título.
    logo = _carregar_logo(360)
    img.paste(logo, (100, 200), logo)
    d.text((100, 350), "Entenda o mercado de skins",
           font=_fonte(64, 800, "outfit"), fill=_TEXTO)
    d.text((100, 445), "Notas, preços e histórico com dados públicos da Steam.",
           font=_fonte(30, 400), fill=_TEXTO_FRACO)
    d.text((100, 500), "Top 20  ·  7d / 30d / 90d  ·  histórico",
           font=_fonte(26, 500), fill=_TEXTO)
    d.text((100, ALTURA - 70), "lodout.com", font=_fonte(28, 600),
           fill=_LARANJA)
    return _png(img)


def _nota_classe(nota: "int | float | None") -> str:
    nota = nota or 0
    return "alta" if nota >= 70 else ("media" if nota >= 45 else "baixa")


_PONTOS_RE = re.compile(r"\s*\(([+-]\d+(?:\.\d+)?)\)\s*$")
_DESGASTE_RE = re.compile(r"^(.*\S)\s+(\([^()]+\))$")
_CHIP_POS = ((24, 52, 40), _CORES_NOTA["alta"])
_CHIP_NEG = ((58, 30, 36), (255, 110, 112))
_CHIP_NEUTRO = ((7, 9, 13), _TEXTO_FRACO)


def _motivo_partes(motivo: str) -> "tuple[str, str]":
    """"Preço 22% abaixo do típico (+26)" -> ("Preço 22% abaixo do
    típico", "+26"), como a etiqueta do "Por quê" no site."""
    m = _PONTOS_RE.search(motivo or "")
    if not m:
        return (motivo or "").strip(), ""
    try:
        n = round(float(m.group(1)))
    except ValueError:
        n = 0
    pts = f"+{n}" if n > 0 else (f"\u2212{-n}" if n < 0 else "0")
    return _PONTOS_RE.sub("", motivo).strip(), pts


def cartao_item(nome_fmt: str, nota: "int | None", preco_fmt: str,
                raridade: "str | None" = None,
                icone: "bytes | None" = None,
                motivos: "list[str] | None" = None, dia: str = "") -> bytes:
    """1200x630: ícone à esquerda (se houver), nome, nota e preço.

    Com `motivos` (08/12, atrativo do site: a nota com o porquê), os até 3
    motivos que mais somaram entram embaixo, com a etiqueta de pontos; o
    nome cai para 2 linhas e a nota fica menor para caber."""
    motivos = [m for m in (motivos or []) if m][:3]
    cor_rar = _CORES_RARIDADE.get(raridade or "", _LARANJA)
    img = Image.new("RGB", (LARGURA, ALTURA), _FUNDO)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, LARGURA, 10], fill=cor_rar)

    # Quadro do ícone, com o fio da cor de raridade (como no site).
    qx, qy, qt = 70, 105, 420
    d.rounded_rectangle([qx, qy, qx + qt, qy + qt], radius=28,
                        fill=_SUPERFICIE, outline=cor_rar, width=4)
    if icone:
        try:
            with Image.open(io.BytesIO(icone)) as raw_ic:
                ic = raw_ic.convert("RGBA")
            ic.thumbnail((qt - 60, qt - 60), Image.LANCZOS)
            img.paste(ic, (qx + (qt - ic.width) // 2,
                           qy + (qt - ic.height) // 2), ic)
        except Exception:
            icone = None
    if not icone:
        # Sem ícone do item: o símbolo da marca, apagado, no lugar.
        alt = 150
        simb = _carregar_simbolo(alt, 0.3)
        img.paste(simb, (qx + (qt - simb.width) // 2, qy + (qt - alt) // 2), simb)

    x = qx + qt + 60
    largura_txt = LARGURA - x - 70
    compacto = bool(motivos)
    y = 88 if compacto else 110
    f_nome = _fonte(46 if compacto else 54, 700, "outfit")
    passo_nome = 54 if compacto else 66
    estrela = nome_fmt.startswith("★")
    nome = nome_fmt.lstrip("★ ").strip() if estrela else nome_fmt
    recuo = 50 if estrela else 0
    desgaste = ""
    if compacto:
        # Com os motivos o nome tem só 2 linhas: o desgaste vai para uma
        # linha própria, menor (como no site), em vez de ser cortado
        # ("M4A1-S | Emphorosaur-S (Pouc…", 08/12).
        m = _DESGASTE_RE.match(nome)
        if m:
            nome, desgaste = m.group(1), m.group(2)
    for i, linha in enumerate(_quebrar(nome, f_nome, largura_txt - recuo,
                                       2 if compacto else 3)):
        if i == 0 and estrela:
            _estrela(d, x + 19, y + 29, 19, cor_rar)
            d.text((x + recuo, y), linha, font=f_nome, fill=_TEXTO)
        else:
            d.text((x, y), linha, font=f_nome, fill=_TEXTO)
        y += passo_nome
    if desgaste:
        linha = _quebrar(desgaste, _fonte(28, 500), largura_txt, 1)
        d.text((x, y + 2), linha[0] if linha else desgaste,
               font=_fonte(28, 500), fill=_TEXTO_FRACO)

    y = max(236, y + (46 if desgaste else 12)) if compacto else max(y + 24, 330)
    tam_nota = 92 if compacto else 120
    if nota is not None:
        f_nota = _fonte(tam_nota, 700)
        d.text((x, y), "Nota", font=_fonte(30, 500), fill=_TEXTO_FRACO)
        d.text((x, y + 34), f"{int(nota)}", font=f_nota,
               fill=_CORES_NOTA[_nota_classe(nota)])
    if preco_fmt:
        # Depois da nota de verdade: nota 100 tem 3 dígitos. Sem "/100"
        # desde 20/11 (pedido do usuário: a escala fica implícita).
        fim_nota = x
        if nota is not None:
            fim_nota = x + f_nota.getlength(f"{int(nota)}")
        px = max(x + (240 if compacto else 300), int(fim_nota) + 50)
        tam_max = 50 if compacto else 56
        tam = tam_max
        while tam > 34 and _fonte(tam, 700).getlength(preco_fmt) > LARGURA - 60 - px:
            tam -= 2
        d.text((px, y), "Preço", font=_fonte(30, 500), fill=_TEXTO_FRACO)
        y_preco = y + (52 if compacto else 62)
        d.text((px, y_preco + (tam_max - tam) // 2), preco_fmt,
               font=_fonte(tam, 700), fill=_TEXTO)

    if compacto:
        # "Por quê": etiqueta de pontos + motivo, uma linha cada.
        f_pts = _fonte(26, 700)
        f_mot = _fonte(28, 500)
        ym = y + 142
        for motivo in motivos:
            texto, pts = _motivo_partes(motivo)
            tx = x
            if pts:
                fundo, cor = (_CHIP_POS if pts.startswith("+") else
                              (_CHIP_NEG if pts.startswith("\u2212") else _CHIP_NEUTRO))
                larg_chip = max(72, int(f_pts.getlength(pts)) + 28)
                d.rounded_rectangle([x, ym, x + larg_chip, ym + 36], radius=18,
                                    fill=fundo)
                d.text((x + larg_chip / 2, ym + 18), pts, font=f_pts, fill=cor,
                       anchor="mm")
                tx = x + larg_chip + 16
            linha = _quebrar(texto, f_mot, LARGURA - 60 - tx, 1)
            if linha:
                d.text((tx, ym + 18), linha[0], font=f_mot, fill=_TEXTO,
                       anchor="lm")
            ym += 44

    # Rodapé com a mesma marca do cartão padrão, sem TM.
    larg_marca = 120
    marca = _carregar_logo(larg_marca)
    y_rod = ALTURA - 74       # palavra de ~33 px, base alinhada ao texto
    img.paste(marca, (x, y_rod), marca)
    tx = x + larg_marca + 16
    f_dominio = _fonte(26, 600)
    d.text((tx, ALTURA - 70), "lodout.com", font=f_dominio, fill=_LARANJA)
    d.text((tx + f_dominio.getlength("lodout.com") + 12, ALTURA - 70),
           # 29/12: a prévia fica guardada na conversa; o preço leva a data.
           f"· preço de {dia}" if dia and preco_fmt else "· dados públicos da Steam",
           font=_fonte(26, 400), fill=_TEXTO_FRACO)
    return _png(img)


def _dir_cache() -> Path:
    return Path(_paths.DATA_DIR) / "og_cache"


def cartao_item_em_cache(nome_fmt: str, nota, preco_fmt: str,
                         raridade: "str | None",
                         icone: "bytes | None",
                         motivos: "list[str] | None" = None, dia: str = "") -> bytes:
    """`cartao_item` com cache em disco pela combinação dos dados -- nota
    ou preço novos geram arquivo novo; os velhos saem pelo teto."""
    chave = hashlib.sha1("|".join([
        nome_fmt, str(nota), preco_fmt, raridade or "",
        hashlib.sha1(icone, usedforsecurity=False).hexdigest() if icone else "-",
        "\x1f".join((motivos or [])[:3]),
        dia, "v11"]).encode("utf-8"), usedforsecurity=False).hexdigest()  # v11: data do preço (29/12)
    pasta = _dir_cache()
    caminho = pasta / f"{chave}.png"
    try:
        return caminho.read_bytes()
    except OSError:
        pass
    dados = cartao_item(nome_fmt, nota, preco_fmt, raridade, icone, motivos, dia)
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(caminho, dados)
        arquivos = []
        for p in pasta.glob("*.png"):
            try:
                arquivos.append((p.stat().st_mtime, p))
            except OSError:
                continue
        if len(arquivos) > _CACHE_MAX_ARQUIVOS:
            arquivos.sort(key=lambda par: par[0])
            for _mtime, velho in arquivos[:-_CACHE_MAX_ARQUIVOS]:
                try:
                    velho.unlink(missing_ok=True)
                except OSError:
                    pass
    except OSError:
        pass
    return dados
