"""Wave 18 (05/12): painel da idade dos preços do catálogo no /api/health."""
from __future__ import annotations

from lodout.public_site import catalogo

DIA = 86400.0


def _inserir(linhas):
    conn = catalogo.conectar()
    with conn:
        conn.executemany(
            "INSERT INTO itens (nome, nome_pt, busca, preco, a_venda, categoria, versao, atualizado_em)"
            " VALUES (?, ?, ?, ?, ?, ?, 'Normal', ?)", linhas)
    conn.close()


def test_cobertura_conta_idade_categoria_e_quando_sai_da_busca(monkeypatch):
    agora = 1_796_500_000.0
    monkeypatch.setattr(catalogo, "cambio", lambda: 5.0)
    _inserir([
        ("A", "A", "a", 2.0, 150, "Rifles", agora - 3600),          # fresco
        ("B", "B", "b", 0.1, 0, "Adesivos", agora - 10 * DIA),      # parado, R$ 0,50
        ("C", "C", "c", 30.0, 5, "Adesivos", agora - 12 * DIA),     # parado, R$ 150
        ("D", "D", "d", None, 20, "Facas", agora - 40 * DIA),       # já fora da busca
    ])
    r = catalogo.cobertura_precos(agora=agora)
    assert r["total"] == 4 and r["validade_dias"] == 30
    assert r["por_idade"] == {"ate_36h": 1, "ate_7d": 0, "ate_30d": 2, "mais_30d": 1}
    assert r["por_categoria"]["Adesivos"] == {
        "total": 2, "frescos": 0, "parados": 2, "anuncios_frescos": 0, "anuncios_parados": 5}
    assert r["por_categoria"]["Rifles"]["anuncios_frescos"] == 150
    assert r["parados_por_anuncios"] == {"0": 1, "1-9": 1, "10-99": 1, "100+": 0}
    assert r["parados_por_preco_brl"]["ate_1"] == 1
    assert r["parados_por_preco_brl"]["100+"] == 1
    assert r["parados_por_preco_brl"]["sem_preco"] == 1
    # B sai em 20 dias, C em 18; D já saiu e não entra na agenda.
    assert sum(r["saem_da_busca"].values()) == 2
    assert list(r["saem_da_busca"]) == sorted(r["saem_da_busca"])


def test_sem_banco_nao_quebra_o_resumo():
    assert catalogo.cobertura_precos(agora=1.0) is None
    assert "cobertura_precos" not in catalogo.resumo()
