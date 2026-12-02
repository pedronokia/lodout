"""Replay da nota com o livro de ofertas gravado por dia.

Serve ao experimento `plans/experimento-liquidez-fila.md`: recalcular a nota
de um dia passado com cada variante de regra de liquidez (spread + book) e
comparar com o preço 30 dias depois, em vez de esperar 30 dias por variante.

`notas_do_dia` usa o MESMO caminho do scan ao vivo (`scan_engine.scan_item`
com `fonte="csmarket"`), só que alimentado pelo contexto do dia gravado em
`fonte_csmarket` (`livro_diario.sqlite3`). Não faz rede e não toca no scan
publicado: o contexto é trocado só dentro do processo do replay.
"""
from __future__ import annotations

from lodout import fonte_csmarket, scan_engine


def notas_do_dia(dia: str, nomes: "list[str]",
                 categoria_por_nome: "dict[str, str] | None" = None) -> dict:
    """{nome: resultado do scan} para um dia 'AAAA-MM-DD', sem rede.

    `categoria_por_nome` alimenta `pump_risk` por evento da Valve (mesma
    `category` que o worker passa). Itens sem dado naquele dia ficam de fora,
    como acontece ao vivo."""
    ctx = fonte_csmarket.contexto_do_dia(dia)
    if not ctx:
        return {}
    fonte_csmarket._CONTEXTO.clear()
    fonte_csmarket._CONTEXTO.update(ctx)
    out = {}
    for nome in nomes:
        try:
            r = scan_engine.scan_item(
                nome, category=(categoria_por_nome or {}).get(nome),
                fonte="csmarket")
        except Exception:
            continue
        if r:
            out[nome] = r
    return out
