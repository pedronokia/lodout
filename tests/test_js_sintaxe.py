"""Todo JavaScript do site precisa ser válido (11/12): um erro de sintaxe
em app.js (aspas duplas dentro de aspas duplas, vindo da ajuda de atalhos)
derrubava o arquivo inteiro no ar, e com ele favoritos, comparar, filtros
e o resto do que ele faz. Confere o fonte e a versão minificada que o site
entrega."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from lodout.public_site import estaticos_minificados

_STATIC = Path(__file__).resolve().parent.parent / "lodout" / "public_site" / "static"
_NODE = shutil.which("node")


@pytest.mark.skipif(_NODE is None, reason="node não instalado")
@pytest.mark.parametrize("arquivo", sorted(p.name for p in _STATIC.glob("*.js")))
def test_js_e_valido_no_fonte_e_minificado(arquivo, tmp_path):
    fonte = (_STATIC / arquivo).read_text(encoding="utf-8")
    for nome, texto in (("fonte", fonte), ("min", estaticos_minificados.minificar_js(fonte))):
        alvo = tmp_path / f"{nome}-{arquivo}"
        alvo.write_text(texto, encoding="utf-8")
        r = subprocess.run([_NODE, "--check", str(alvo)], capture_output=True, text=True)
        assert r.returncode == 0, f"{arquivo} ({nome}): {r.stderr[:400]}"
