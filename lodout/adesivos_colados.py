"""Adesivos colados nas skins do inventário: leitura e quanto somam na venda.

Pedido do usuário (02/01/2027): a venda sugerida da conta olhava só o nome da
skin e ignorava os adesivos colados nela.

LEITURA. O inventário público traz os nomes no bloco "sticker_info" e o nível de
raspagem em `asset_properties` -> `asset_accessories` (propriedade 4: 0 intacto,
até 1 quase apagado). A Valve não documenta; conferido em 02/01/2027 nos
arquivos da própria Steam (SteamDatabase/SteamTracking, econbbcode.js e
steammessages_econ) e no código aberto da extensão do CSFloat.

QUANTO SOMA. O adesivo colado não sai inteiro: o preço dele solto não volta. Não
há número oficial. Dois estudos com vendas reais da loja CSFloat, lidos em
02/01/2027, medem a parte que volta:
- cs2.sh/guides/cs2-applied-sticker-value (18/12/2026): 9.983 vendas de dez skins
  populares. Conjunto qualquer: 5,1% (US$ 1 a 10 em adesivos), 9,1% (10 a 100),
  16,6% (100 a 1.000), 7,9% (acima). 4 ou 5 iguais: 10,9%, 20,2% e 31,3%.
- fragprice.com/en/guides/cs2-sticker-value (25/10/2026): 7.674 vendas com 5 euros
  ou mais em adesivos. Diferentes: 8%; 4 ou 5 iguais: 22%; por valor: 3%, 8%, 12%,
  19% e 6%. Por tipo: Glitter e Holo 13%, Foil 11%, Lenticular 10%, Gold e comum 9%.
Os números abaixo são a média arredondada dos dois. Abaixo de US$ 1 não há efeito
medido (mediana de US$ 0,03). A metade do meio das vendas vai de 1% a 28%: é
estimativa, e a tela diz isso. Posição na arma: o estudo não achou efeito claro.

RASPADO. Medido: conjuntos com algum raspado guardam 64% do que os intactos somam
(7% contra 11%), e todos raspados, 46% na faixa de US$ 10 a 100. Por nível só há
guias da comunidade (SteamAnalyst e SkinsInspector, lidos em 02/01/2027): leve 50
a 75% e 60%; médio 25 a 50% e 30%; forte 10 a 25% e 10%.

Nada disto entra na nota.
"""
from __future__ import annotations

import html
import re

_PARTE = ((1, None, None), (10, 0.05, 0.11), (100, 0.08, 0.21),
          (1000, 0.15, 0.25), (float("inf"), 0.07, 0.07))
_TIPO = (("(Holo", 1.3), ("(Glitter", 1.3), ("(Foil", 1.1), ("(Lenticular", 1.0))
_TIPO_COMUM = 0.9
_IGUAIS_MIN = 4
_SEM_LEITURA = ("Souvenir ", "Sticker ", "Charm ", "Patch ", "Sealed Graffiti ")
_PROP_RASPAGEM = 4


def _nomes(desc: dict) -> "list[str]":
    """Nomes como estão na Steam, sem "Sticker | ". Um título por imagem; sem
    imagens, a linha "Sticker: a, b" cortada nas vírgulas (`resolver` junta de
    volta o nome que tem vírgula)."""
    for d in desc.get("descriptions") or []:
        if not isinstance(d, dict) or d.get("name") not in (None, "sticker_info"):
            continue
        valor = str(d.get("value") or "")
        if "Sticker" not in valor or (d.get("name") is None and "sticker_info" not in valor):
            continue
        titulos = re.findall(r'<img[^>]*?\btitle="Sticker:\s*([^"]+)"', valor)
        if titulos:
            return [html.unescape(t).strip() for t in titulos][:5]
        texto = re.search(r"Stickers?:\s*([^<]+)", valor)
        if texto:
            return [p for p in (x.strip() for x in html.unescape(texto.group(1)).split(",")) if p][:12]
    return []


def _raspagens(propriedades: "dict | None") -> "list[float | None]":
    saida = []
    for a in (propriedades or {}).get("asset_accessories") or []:
        nivel = None
        for p in a.get("parent_relationship_properties") or []:
            if str(p.get("propertyid")) == str(_PROP_RASPAGEM):
                try:
                    nivel = min(1.0, max(0.0, float(p.get("float_value") or 0)))
                except (TypeError, ValueError):
                    nivel = None
        saida.append(nivel)
    return saida


def ler_unidade(nome: str, desc: dict, propriedades: "dict | None") -> "dict | None":
    """{"n": nomes, "r": raspagem de cada um} de uma unidade, ou None. Skin
    Souvenir fica de fora: o preço dela já é o de uma skin com adesivos."""
    if not nome or nome.startswith(_SEM_LEITURA):
        return None
    nomes = _nomes(desc)
    return {"n": nomes, "r": _raspagens(propriedades)} if nomes else None


def candidatos(unidade: dict) -> "list[str]":
    """Os nomes de mercado que esta unidade pode ter (com as vírgulas juntadas)."""
    n = unidade.get("n") or []
    return ["Sticker | " + ", ".join(n[i:j])
            for i in range(len(n)) for j in range(i + 1, min(i + 3, len(n)) + 1)]


def resolver(unidade: dict, conhecidos) -> "list[tuple[str, float | None]]":
    """[(nome de mercado, raspagem)]. A raspagem só vale se a Steam mandou uma
    por adesivo (um chaveiro vem no fim da mesma lista)."""
    n = list(unidade.get("n") or [])
    nomes, i = [], 0
    while i < len(n):
        for j in range(min(i + 3, len(n)), i, -1):
            nome = "Sticker | " + ", ".join(n[i:j])
            if nome in conhecidos or j == i + 1:
                nomes.append(nome)
                i = j
                break
    r = list(unidade.get("r") or [])
    if len(r) not in (len(nomes), len(nomes) + 1):
        r = []
    return [(nome, r[k] if k < len(r) else None) for k, nome in enumerate(nomes)]


def _tipo(nome: str) -> float:
    return next((f for marca, f in _TIPO if marca in nome), _TIPO_COMUM)


def _guarda(raspagem: "float | None") -> float:
    """Quanto do efeito sobra. Sem o nível, conta como intacto."""
    if raspagem is None or raspagem < 0.005:
        return 1.0
    return 0.6 if raspagem <= 0.33 else 0.35 if raspagem <= 0.66 else 0.15


def acrescimo(adesivos: "list[tuple[str, float | None]]", precos: "dict[str, float]",
              dolar: "float | None") -> float:
    """Em reais, quanto os adesivos costumam somar ao preço da skin."""
    com_preco = [(n, r, precos[n]) for n, r in adesivos if precos.get(n)]
    total = sum(p for _n, _r, p in com_preco)
    if not com_preco or not dolar:
        return 0.0
    iguais = max(sum(1 for n, _r in adesivos if n == m) for m, _r in adesivos) >= _IGUAIS_MIN
    parte = next(((c if iguais else q) for teto, q, c in _PARTE if total / dolar < teto), None)
    if not parte:
        return 0.0
    return round(parte * sum(p * _tipo(n) * _guarda(r) for n, r, p in com_preco), 2)
