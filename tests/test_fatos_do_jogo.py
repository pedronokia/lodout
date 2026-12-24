"""Fatos do jogo conferidos em 24/12 (regra: pesquisar antes de decidir)."""
from datetime import datetime, timezone

from lodout import cases, localization, retirements


def test_nomes_das_caixas_e_colecoes_sao_os_do_jogo():
    nome = localization.localize_name
    assert nome("Recoil Case") == "Caixa do Coice"
    assert nome("Falchion Case") == "Caixa Falchion"
    assert nome("Sealed Genesis Terminal") == "Terminal Gênese Lacrado"
    assert localization.nome_colecao("The Recoil Collection") == "Coleção do Coice"
    # Sem nome oficial, nada de tradução inventada.
    assert localization.nome_colecao("The Zzz Collection") == "Coleção Zzz"


def test_toda_caixa_registrada_tem_nome_oficial():
    faltam = [c for c in cases._CASES
              if c.endswith(" Case") and c not in localization._CASE_NAMES]
    assert faltam == []


def test_recoil_saiu_do_drop_semanal_em_marco_de_2026():
    st = cases.case_status("Recoil Case")
    assert st["is_discontinued"] and st["retired_at"] == "2026-03-11"
    antes = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    assert not cases.case_status("Recoil Case", as_of=antes)["is_discontinued"]


def test_por_onde_cada_caixa_ainda_entra_no_jogo():
    por = cases.entrada_no_jogo
    assert por("Fever Case") == "arsenal"
    assert por("Sealed Dead Hand Terminal") == por("Kilowatt Case") == "drop"
    assert por("Recoil Case") is None and por("Prisma Case") is None
