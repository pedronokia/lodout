"""Gera `lodout/nomes_ptbr.json`: nomes oficiais em português (os do próprio
jogo) das caixas, dos terminais e das coleções.

Por que existe (24/12): `localization._CASE_NAMES` dizia "tradução oficial
Steam BR", mas era escrita à mão e quase tudo estava errado ("Caixa Recuo" em
vez de "Caixa do Coice"). Nome em português só entra daqui.

Fora da VM, quando sair caixa nova, depois de `gerar_base_tradeup.py`:
    python scripts/gerar_nomes_ptbr.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
_URL = ("https://raw.githubusercontent.com/ByMykel/counter-strike-file-tracker/"
        "main/static/csgo_{}.json")


def _tokens(obj: dict) -> dict:
    while isinstance(obj, dict) and len(obj) < 5:
        obj = next(v for v in obj.values() if isinstance(v, dict))
    return {k.lower(): v for k, v in obj.items() if isinstance(v, str)}


def gerar(ingles: dict, portugues: dict, colecoes: "list[str]") -> dict:
    en, pt = _tokens(ingles), _tokens(portugues)
    oficial: dict[str, set] = {}
    for chave, nome in en.items():
        if chave in pt:
            oficial.setdefault(nome, set()).add(pt[chave])

    def unico(nome: str) -> "str | None":
        achados = oficial.get(nome) or set()
        return next(iter(achados)) if len(achados) == 1 else None

    caixas = {n: unico(n) for n in sorted(oficial)
              if re.search(r"( Case( [23])?|^Sealed .* Terminal)$", n)
              and (unico(n) or "").split(" ")[0] in ("Caixa", "2ª", "3ª", "Terminal")}
    return {"caixas": caixas,
            "colecoes": {n: re.sub(r"^A ", "", unico(n)) for n in sorted(colecoes)
                         if unico(n) and "Coleção" in unico(n)}}


if __name__ == "__main__":
    import httpx
    en, pt = (httpx.get(_URL.format(i), timeout=60).raise_for_status().json()
              for i in ("english", "brazilian"))
    base = json.loads((RAIZ / "lodout/tradeup_base.json").read_text(encoding="utf-8"))
    saida = gerar(en, pt, [c["nome"] for c in base["colecoes"].values()])
    (RAIZ / "lodout/nomes_ptbr.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(saida["caixas"]), "caixas,", len(saida["colecoes"]), "coleções")
