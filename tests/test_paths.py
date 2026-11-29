"""Caminhos de dados do site público."""
from __future__ import annotations

import importlib
from pathlib import Path


def _reload_paths():
    import lodout._paths
    importlib.reload(lodout._paths)
    return lodout._paths


def test_data_dir_padrao(monkeypatch):
    monkeypatch.delenv("LODOUT_DATA_DIR", raising=False)
    paths = _reload_paths()

    assert paths.DATA_DIR == paths.BASE_DIR / "data"


def test_env_var_override(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_DATA_DIR", str(tmp_path))
    paths = _reload_paths()

    assert paths.DATA_DIR == tmp_path


def test_ensure_data_dir_cria_e_limpa_temporarios(monkeypatch, tmp_path):
    paths = _reload_paths()
    data_dir = tmp_path / "data"
    monkeypatch.setattr(paths, "DATA_DIR", data_dir)

    assert paths.ensure_data_dir() == data_dir
    abandoned = data_dir / "registro.json.tmp"
    abandoned.write_text("parcial", encoding="utf-8")

    assert paths.ensure_data_dir() == data_dir
    assert not abandoned.exists()


def test_nome_antigo_da_variavel_continua_valendo(monkeypatch, tmp_path):
    # Configuração da VM fica fora do repositório: SKINVAULT_* segue aceito.
    from lodout._ambiente import ambiente
    monkeypatch.delenv("LODOUT_WORKER_INTERVAL_HORAS", raising=False)
    monkeypatch.setenv("SKINVAULT_WORKER_INTERVAL_HORAS", "3")
    assert ambiente("WORKER_INTERVAL_HORAS") == "3"
    monkeypatch.setenv("LODOUT_WORKER_INTERVAL_HORAS", "4")
    assert ambiente("WORKER_INTERVAL_HORAS") == "4"
    monkeypatch.delenv("LODOUT_WORKER_INTERVAL_HORAS")
    monkeypatch.delenv("SKINVAULT_WORKER_INTERVAL_HORAS")
    assert ambiente("WORKER_INTERVAL_HORAS", "6") == "6"


def test_nenhum_caminho_padrao_congelado_na_definicao():
    """AGENTS.md: "Evite defaults de caminho capturados na definição de
    funções; resolva o caminho atual dentro da função". Auditoria técnica
    29/11 achou 22 parâmetros assim (scan_store, ranking, portfolio...)."""
    import ast
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1] / "lodout"
    achados = []
    for f in raiz.rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            padroes = list(n.args.defaults) + [d for d in n.args.kw_defaults if d is not None]
            for d in padroes:
                if isinstance(d, ast.Name) and ("PATH" in d.id or "DIR" in d.id):
                    achados.append(f"{f.relative_to(raiz)}:{n.lineno} {n.name}={d.id}")
    assert not achados, achados
