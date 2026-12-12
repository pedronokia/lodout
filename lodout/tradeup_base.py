"""Leitor da base de trade-up (12/12; ainda sem calculadora nem tela).

Lê `lodout/tradeup_base.json`, gerado fora da produção por
`scripts/gerar_base_tradeup.py` a partir dos arquivos do jogo (ver
`tradeup_extrair.py`). Nenhuma consulta de rede, nenhum dado preenchido por
chute: skin sem raridade conhecida devolve `raridade=None`.

Formato do arquivo (compacto):
- `colecoes`: id -> {nome, containers: [{nome, tipo}]}; tipo "caixa",
  "souvenir" ou "outro".
- `skins`: "Arma | Skin" -> {col: {id_colecao: indice_raridade|None},
  f: [float_min, float_max], fp: "ambos"/"min"/"max" quando o limite
  vem do padrão do jogo (paint kit "0"), porque o paint kit não o traz}.
- `raridades`: nomes em inglês por índice (0 Consumer ... 6 Contraband).

Regras do trade-up refletidas aqui (só as que a base precisa):
- Souvenir entra como item normal (desde maio de 2026; a saída é
  normal) e não mistura com StatTrak.
- StatTrak só troca com StatTrak; a saída é a versão StatTrak.
- Facas e luvas não fazem parte da base.
- Covert (5) e Contraband (6) não têm degrau acima nesta base.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Optional

_ARQUIVO = Path(__file__).with_name("tradeup_base.json")
_LOCK = threading.Lock()
_CACHE: "dict | None" = None

_DESGASTE_RE = re.compile(r"\s*\((Factory New|Minimal Wear|Field-Tested|"
                          r"Well-Worn|Battle-Scarred)\)\s*$")
_ST = "StatTrak™ "
_SOUVENIR = "Souvenir "
# Degrau mais alto que ainda tem saída nesta base (Classified -> Covert).
_RARIDADE_MAX_ENTRADA = 4


def carregar(caminho: "Path | str | None" = None) -> dict:
    """Base inteira, carregada 1x por processo (sob demanda)."""
    global _CACHE
    if caminho is not None:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    with _LOCK:
        if _CACHE is None:
            try:
                _CACHE = json.loads(_ARQUIVO.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _CACHE = {"colecoes": {}, "skins": {}, "raridades": []}
        return _CACHE


def versao(nome_mercado: str) -> str:
    """"normal", "stattrak" ou "souvenir", pelo prefixo do nome."""
    n = (nome_mercado or "").strip()
    if n.startswith(_ST):
        return "stattrak"
    if n.startswith(_SOUVENIR):
        return "souvenir"
    return "normal"


def nome_base(nome_mercado: str) -> str:
    """"StatTrak™ AK-47 | Redline (Field-Tested)" -> "AK-47 | Redline"."""
    n = (nome_mercado or "").strip()
    for p in (_ST, _SOUVENIR):
        if n.startswith(p):
            n = n[len(p):]
    return _DESGASTE_RE.sub("", n).strip()


def skin(nome_mercado: str, base: "dict | None" = None) -> Optional[dict]:
    """Dados de trade-up de um item, ou None quando a skin não está em
    nenhuma coleção da base (faca, luva, adesivo, item sem coleção).

    `raridade` é o índice quando TODAS as coleções concordam; se a skin
    estiver em mais de uma coleção com raridades diferentes, ou sem
    raridade, fica None (e `por_colecao` mostra cada uma)."""
    b = base if base is not None else carregar()
    reg = (b.get("skins") or {}).get(nome_base(nome_mercado))
    if reg is None:
        return None
    por_colecao = dict(reg.get("col") or {})
    valores = {v for v in por_colecao.values()}
    raridade = next(iter(valores)) if len(valores) == 1 else None
    faixa = reg.get("f")
    v = versao(nome_mercado)
    return {
        "nome_base": nome_base(nome_mercado),
        "versao": v,
        "colecoes": sorted(por_colecao),
        "por_colecao": por_colecao,
        "raridade": raridade,
        "raridade_nome": (b.get("raridades") or [None] * 8)[raridade]
        if raridade is not None and raridade < len(b.get("raridades") or [])
        else None,
        "float_min": faixa[0] if faixa else None,
        "float_max": faixa[1] if faixa else None,
        "faixa_padrao": reg.get("fp"),
        "elegivel": (raridade is not None
                     and raridade <= _RARIDADE_MAX_ENTRADA),
    }


def saidas(colecao: str, raridade: int, base: "dict | None" = None
           ) -> "list[dict]":
    """Skins do degrau acima (`raridade + 1`) na mesma coleção, com a
    faixa de float de cada uma. Lista vazia quando não há degrau acima."""
    b = base if base is not None else carregar()
    if raridade is None or raridade >= _RARIDADE_MAX_ENTRADA + 1:
        return []
    out = []
    for nome, reg in (b.get("skins") or {}).items():
        if (reg.get("col") or {}).get(colecao) == raridade + 1:
            f = reg.get("f") or [None, None]
            out.append({"nome": nome, "float_min": f[0], "float_max": f[1],
                        "faixa_padrao": reg.get("fp")})
    return sorted(out, key=lambda s: s["nome"])


def colecao(colecao_id: str, base: "dict | None" = None) -> Optional[dict]:
    b = base if base is not None else carregar()
    return (b.get("colecoes") or {}).get(colecao_id)
