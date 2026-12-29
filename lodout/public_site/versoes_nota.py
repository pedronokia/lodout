"""Versões da nota mostradas no Método (29/12, plano do usuário, 9.4).

Mudou a conta da nota (`signals.enhanced_score`)? Acrescente a versão nova no
INÍCIO de `VERSOES`, com a data em que entrou no ar e o que mudou em palavras
simples. Nunca apague nem reescreva uma versão antiga. `impressao` é a marca
da conta em uso: `tests/test_versoes_nota.py` falha se a conta muda sem uma
versão nova.

Sem os pontos de cada fator aqui: a página do item já mostra os do item.
"""
from __future__ import annotations

import ast
import hashlib
import inspect

VERSOES = (
    {
        "desde": "2026-12-15",
        "titulo": "15 de dezembro de 2026",
        # Registrado no changelog de 15/12 (pesos no ar nesse dia).
        "mudou": (
            "Pesam menos a facilidade de comprar e vender e a fila de encomendas.",
            "Nas skins, a tendência recente do preço também pesa menos. Em caixas e cápsulas, segue igual.",
            "Entrou o tempo que os anúncios levariam para acabar no ritmo atual de vendas.",
            "Entrou o desconto curto: skin muito negociada, bem abaixo do preço dos últimos 30 dias.",
        ),
        "impressao": "ebcf45b30ca9",
    },
)


def impressao_da_conta() -> str:
    """Marca da conta da nota: os números e fatores de `enhanced_score` e os
    pesos do módulo. Comentário, texto explicativo e rótulo não contam."""
    from lodout import signals
    arvore = ast.parse(inspect.getsource(signals.enhanced_score))
    partes = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)):
            partes.append(repr(no.value))
        elif (isinstance(no, ast.Call) and getattr(no.func, "id", "") == "_add"
              and isinstance(no.args[0], ast.Constant)):
            partes.append(str(no.args[0].value))
    pesos = ("_MEDIANA_PESO", "_MEDIANA_BONUS_CAIXAS", "_MOMENTUM_SIGN", "_MULTI_PERIOD_SIGN",
             "_MULTI_PERIOD_EM_SKINS", "_REVERSAL_IN_CONTAINERS", "_REL_ATH_PESO_CAIXAS",
             "_PRICE_LEVEL_ENABLED", "_PRICE_LEVEL_BANDS", "_DRAWDOWN_AT_HIGH_ENABLED",
             "_PUMP_PENALTY_ENABLED", "_PUMP_HIGH_PENALTY", "_PUMP_MEDIUM_PENALTY",
             "_VINTAGE_BONUS_ENABLED", "_VINTAGE_BONUS", "_VINTAGE_AGE_YEARS")
    partes += [f"{p}={getattr(signals, p)!r}" for p in pesos]
    return hashlib.sha256("|".join(partes).encode()).hexdigest()[:12]
