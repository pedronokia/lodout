"""Página /float (01/01/2027, pente-fino): o que é float e a faixa de cada skin.

- Faixa de cada skin: arquivos do jogo (`variacao.faixa_de_desgaste`, as mesmas
  bases da página do item).
- Limites de cada desgaste: `tradeup.DESGASTES`. A Valve não publica a tabela;
  conferida em 01/01/2027 em SkinsMonkey, BRSKINS, SteamAnalyst e Skintrain.
- "O float não muda com o uso": só fontes da comunidade (as mesmas quatro; não
  achamos texto da Valve).
"""
from __future__ import annotations

import re

from lodout import tradeup_base, tradeup_raros
from lodout.localization import localize_name
from lodout.public_site import catalogo, skins_paginas, tradeup

_MAX = 12
_EPS = 1e-9

PERGUNTAS: tuple[tuple[str, str], ...] = (
    ("O float piora com o uso?",
     "Não. Ele é definido quando a skin é criada e fica igual para sempre, mesmo jogando com ela."),
    ("Float menor sempre vale mais?",
     "Costuma valer, no mesmo desgaste. Mas há exceção: algumas skins, como a AWP Asiimov, também são procuradas bem gastas."),
    ("Por que uma skin não existe em Nova de Fábrica?",
     "Cada skin tem um float mínimo e um máximo definidos no jogo. Se o mínimo é 0,07 ou mais, ela nunca sai em Nova de Fábrica."),
    ("StatTrak™ muda o float?",
     "Não. A versão StatTrak™ segue a mesma faixa de float da skin normal."),
    ("O preço no Lodout considera o float?",
     "Não. O preço é por desgaste, e não por float."),
)


def _faixas() -> "dict[str, tuple[float, float]]":
    """Nome sem desgaste -> (mín, máx). Skin com fases de faixas diferentes sai."""
    out = {n: (float(r["f"][0]), float(r["f"][1]))
           for n, r in (tradeup_base.carregar().get("skins") or {}).items()
           if r.get("f") and None not in r["f"]}
    raros: "dict[str, set]" = {}
    for lista in (tradeup_raros.carregar().get("listas") or {}).values():
        for nome, _fase, lo, hi, _tipo in lista:
            if lo is not None and hi is not None:
                raros.setdefault(nome, set()).add((float(lo), float(hi)))
    out.update({n: next(iter(f)) for n, f in raros.items() if len(f) == 1})
    return out


def _linha(nome: str, faixa: "tuple[float, float]") -> dict:
    lo, hi = faixa
    end = skins_paginas.endereco(nome)
    return {"nome": nome, "min": lo, "max": hi,
            "endereco": end if end in skins_paginas.POR_ENDERECO else None,
            # O fim de cada desgaste é exclusivo, menos o do último.
            "existe": [max(lo, a) < min(hi, b) - _EPS for _n, a, b in tradeup.DESGASTES]}


def procuradas() -> "list[dict]":
    """As skins mais procuradas que não cobrem a faixa inteira (0 a 1)."""
    faixas = _faixas()
    return [_linha(n, faixas[n]) for n in skins_paginas.SKINS
            if n in faixas and not all(_linha(n, faixas[n])["existe"])]


def buscar(texto: str) -> "list[dict]":
    """Skins com todas as palavras digitadas, as de nome mais curto antes."""
    palavras = re.findall(r"[a-z0-9]+", catalogo.texto_busca(texto.lower()))
    if not palavras:
        return []
    achadas = [(n, f) for n, f in _faixas().items()
               if all(p in re.sub(r"[^a-z0-9]+", " ", catalogo.texto_busca(f"{n} {localize_name(n)}".lower())) for p in palavras)]
    return [_linha(n, f) for n, f in sorted(achadas, key=lambda x: (len(x[0]), x[0]))[:_MAX]]


def desgaste_do_numero(texto: str) -> "tuple[float, str] | None":
    """"0,18" -> (0.18, "Field-Tested"); None se não é um float de 0 a 1."""
    if not re.fullmatch(r"\s*(?:0(?:[.,]\d{1,20})?|[.,]\d{1,20}|1(?:[.,]0{1,20})?)\s*", texto):
        return None
    f = float(texto.strip().replace(",", "."))
    return f, tradeup.desgaste_do_float(f)
