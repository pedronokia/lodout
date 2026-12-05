"""Saúde completa da coleta, impressa em JSON (05/12).

Uso (dentro do container, pelo workflow manutencao-vm -> saude):
    python -m lodout.public_site.saude

É o mesmo conteúdo de /admin/saude, que o /api/health público mostrava
até 05/12 (fonte, créditos, catálogo, rodadas do Top 20, backups). Só
leitura: não consulta a Steam nem nenhuma fonte de preços.
"""
from __future__ import annotations

import json


def main() -> int:
    from lodout.public_site.server import saude_completa

    print(json.dumps(saude_completa(), ensure_ascii=False, indent=2,
                     default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
