"""Troca dos 9 itens que a fonte nunca traz (01/01/2027)."""
import calendar

import pytest

from lodout import cases, fonte_csmarket, scan_targets
from lodout.public_site import worker

HOWL = "M4A4 | Howl (Field-Tested)"
NOVO = "M4A4 | Zubastick (Minimal Wear)"
DIA_2 = calendar.timegm((2027, 1, 2, 16, 0, 0))
DIA_15 = calendar.timegm((2027, 1, 15, 16, 0, 0))


@pytest.fixture
def fonte(monkeypatch):
    estado = {"ligado": True, "parada": None, "cobertos": set(), "listagens": {}}
    monkeypatch.setattr(fonte_csmarket, "ligado", lambda: estado["ligado"])
    monkeypatch.setattr(fonte_csmarket, "fonte_parada", lambda: estado["parada"])
    monkeypatch.setattr(fonte_csmarket, "itens_cobertos", lambda a=None: estado["cobertos"])
    monkeypatch.setattr(fonte_csmarket, "_carregar_listagens", lambda: estado["listagens"])
    return estado


def _alvos(agora):
    return [n for ns in worker._trocar_itens(worker.categorias_padrao(), agora).values()
            for n in ns]


def test_saem_os_nove_e_entram_so_skins_sem_repetir(fonte):
    antes = [n for ns in worker.categorias_padrao().values() for n in ns]
    entram = {n for ns in scan_targets.NO_LUGAR.values() for n in ns}
    alvos = _alvos(DIA_2)
    assert scan_targets.A_FONTE_NAO_TRAZ <= set(antes) and not entram & set(antes)
    assert len(scan_targets.A_FONTE_NAO_TRAZ) == 9 and len(entram) == 36
    assert not any(cases.is_container(n) for n in entram)  # sem caixas: pedido do usuário
    assert len({n.rsplit(" (", 1)[0] for n in entram}) == len(entram)
    assert set(antes) - set(alvos) == scan_targets.A_FONTE_NAO_TRAZ
    assert set(alvos) - set(antes) == entram
    assert len(alvos) == len(set(alvos))


def test_os_que_sairam_sao_tentados_uma_vez_por_mes_e_voltam_se_vierem(fonte):
    assert HOWL not in _alvos(DIA_2)
    assert HOWL in _alvos(DIA_15)
    fonte["cobertos"] = {HOWL}
    assert HOWL in _alvos(DIA_2)


def test_com_a_fonte_parada_o_novo_espera_ela_voltar(fonte):
    fonte["parada"] = {"desde": 1.0}
    assert NOVO not in _alvos(DIA_2) and HOWL not in _alvos(DIA_2)
    fonte["listagens"] = {NOVO: {"ask": 8.0}}  # ela já o trouxe antes de parar
    assert NOVO in _alvos(DIA_2)


def test_outra_fonte_segue_com_a_lista_de_sempre(fonte):
    fonte["ligado"] = False
    assert worker._trocar_itens(worker.categorias_padrao(), DIA_2) == worker.categorias_padrao()
