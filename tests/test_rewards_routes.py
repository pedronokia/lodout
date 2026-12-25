"""Testes do sistema de bordas do avatar e recompensas (`/conta/recompensas`)."""
from __future__ import annotations

import pytest

from lodout.public_site import (
    user_portfolio,
    user_rewards,
    user_store,
    user_vendidos,
    user_watchlist,
)
from lodout.public_site.server import create_app


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("LODOUT_DB_PATH", str(tmp_path / "lodout.db"))
    monkeypatch.setenv("LODOUT_DATA_DIR", str(tmp_path))
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _logar(cliente, steamid="76561198000000123", nome="tester"):
    user_store.upsert_user(steamid, persona_name=nome)
    with cliente.session_transaction() as s:
        s["steamid"] = steamid
        s["csrf_token"] = "tok-recompensas"
    return steamid


def test_recompensas_exige_login(cliente):
    r = cliente.get("/conta/recompensas")
    assert r.status_code == 302
    assert "/entrar" in r.headers["Location"]


def test_recompensas_desbloqueia_cobalto_e_equipa_com_csrf(cliente):
    sid = _logar(cliente)
    r = cliente.get("/conta/recompensas")
    assert r.status_code == 200
    assert "private, no-store" in r.headers.get("Cache-Control", "")
    html = r.get_data(as_text=True)
    assert "Cobalto Lodout" in html
    assert "Ouro Contrabando" in html

    # Equipar borda desbloqueada (cobalto) funciona.
    r2 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": "cobalto"},
        follow_redirects=True,
    )
    assert r2.status_code == 200
    assert user_rewards.load_equipped(sid) == "cobalto"
    assert user_rewards.classe_borda_ativa(sid) == "avatar-borda-cobalto"
    assert "Cobalto Lodout" in r2.get_data(as_text=True)

    # Tentar equipar borda bloqueada (dourada) é recusado e mantém cobalto.
    r3 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": "dourada"},
        follow_redirects=True,
    )
    assert r3.status_code == 200
    assert user_rewards.load_equipped(sid) == "cobalto"

    # Remover borda limpa o estado.
    r4 = cliente.post(
        "/conta/recompensas/equipar",
        data={"csrf_token": "tok-recompensas", "borda": ""},
        follow_redirects=True,
    )
    assert r4.status_code == 200
    assert user_rewards.load_equipped(sid) is None
    assert user_rewards.classe_borda_ativa(sid) == ""


def test_recompensas_progressao_completa_desbloqueia_todas_as_bordas(cliente):
    sid = _logar(cliente, steamid="76561198000000999")
    # 5 itens com custo -> libera industrial + militar + oculto
    for nome_it in (
        "AK-47 | Redline (Field-Tested)",
        "AWP | Redline (Field-Tested)",
        "Glove Case",
        "AK-47 | Slate (Field-Tested)",
        "USP-S | Ticket to Hell (Minimal Wear)",
    ):
        user_portfolio.add_position(sid, nome_it, 50.0, 1)
    # 1 favorito com preço-alvo -> libera restrito + esmeralda
    user_watchlist.add_item(sid, "AK-47 | Slate (Field-Tested)", target=20.0)
    # 5 vendas -> libera secreto + safira (+ dourada + fade = 10/10!)
    for i in range(5):
        user_vendidos.adicionar(sid, f"M4A4 | Evil Daimyo (Minimal Wear)", 20.0, 35.0, 1)

    estado = user_rewards.avaliar_recompensas(sid)
    assert estado["desbloqueadas_n"] == 10
    assert estado["total_n"] == 10
    assert estado["patente"] == "Elite Lodout"

    ok, _ = user_rewards.set_equipped(sid, "fade")
    assert ok is True
    assert user_rewards.classe_borda_ativa(sid) == "avatar-borda-fade"

    # Excluir conta apaga também a preferência de recompensa.
    user_store.delete_user(sid)
    assert user_rewards.load_equipped(sid) is None


def test_conta_mostra_patente_e_aba_recompensas_usa_icone_proprio(cliente):
    _logar(cliente, "76561198000000099")
    r_conta = cliente.get("/conta")
    assert r_conta.status_code == 200
    html_conta = r_conta.get_data(as_text=True)
    assert 'class="recompensa-patente conta-patente-link"' in html_conta
    assert 'href="/conta/recompensas"' in html_conta
    assert "Recruta" in html_conta
    # Aba Recompensas usa o mesmo ícone de presente do menu da conta.
    assert "M9.66 16.094" in html_conta


def test_proxima_patente_por_desbloqueadas():
    assert user_rewards.proxima_patente_por_desbloqueadas(0) == {"nome": "Operador", "faltam": 2, "alvo": 2}
    assert user_rewards.proxima_patente_por_desbloqueadas(1) == {"nome": "Operador", "faltam": 1, "alvo": 2}
    assert user_rewards.proxima_patente_por_desbloqueadas(5) == {"nome": "Colecionador", "faltam": 1, "alvo": 6}
    assert user_rewards.proxima_patente_por_desbloqueadas(8) == {"nome": "Elite Lodout", "faltam": 2, "alvo": 10}
    assert user_rewards.proxima_patente_por_desbloqueadas(10) is None


def test_recompensas_filtros_e_atalhos_em_cards_bloqueados(cliente):
    _logar(cliente, "76561198000000077")
    r_todas = cliente.get("/conta/recompensas")
    html_todas = r_todas.get_data(as_text=True)
    assert r_todas.status_code == 200
    assert "Próxima patente:" in html_todas
    assert "Operador" in html_todas
    assert "Ir para Favoritos" in html_todas
    assert "Configurar alerta" in html_todas

    r_desb = cliente.get("/conta/recompensas?filtro=desbloqueadas")
    html_desb = r_desb.get_data(as_text=True)
    assert r_desb.status_code == 200
    assert "Cobalto Lodout" in html_desb
    assert "Gradiente Fade" not in html_desb

    r_bloq = cliente.get("/conta/recompensas?filtro=bloqueadas")
    html_bloq = r_bloq.get_data(as_text=True)
    assert r_bloq.status_code == 200
    assert "Gradiente Fade" in html_bloq
    assert "Cobalto Lodout" not in html_bloq


def test_como_usar_menciona_recompensas_e_comparar_explica_fluxo_atual(cliente):
    r_cu = cliente.get("/como-usar")
    assert r_cu.status_code == 200
    assert "Recompensas" in r_cu.get_data(as_text=True)

    r_cmp = cliente.get("/comparar")
    assert r_cmp.status_code == 200
    html_cmp = r_cmp.get_data(as_text=True)
    assert "Nenhum item selecionado" in html_cmp
    assert "na página de um item" in html_cmp.lower()


def test_trilha_patentes_marca_estados_corretos():
    trilha = user_rewards.trilha_patentes(5)
    assert len(trilha) == 6
    estados = {e["nome"]: e["estado"] for e in trilha}
    assert estados["Recruta"] == "conquistada"
    assert estados["Operador"] == "conquistada"
    assert estados["Analista"] == "atual"
    assert estados["Colecionador"] == "futura"
    assert estados["Elite Lodout"] == "futura"


def test_recompensas_mostra_trilha_e_historico_mostra_kpis(cliente):
    sid = "76561198000000088"
    _logar(cliente, sid)
    r_rec = cliente.get("/conta/recompensas")
    html_rec = r_rec.get_data(as_text=True)
    assert r_rec.status_code == 200
    assert 'class="recompensas-trilha"' in html_rec
    assert "Elite Lodout" in html_rec

    user_vendidos.adicionar(sid, "AK-47 | Redline (Field-Tested)", 100.0, 150.0, 1)
    r_hist = cliente.get("/conta/historico")
    html_hist = r_hist.get_data(as_text=True)
    assert r_hist.status_code == 200
    assert 'class="historico-kpis"' in html_hist
    assert "Lucro líquido" in html_hist
    assert "Total recebido" in html_hist
    assert "Total pago" in html_hist
    assert "Vendas no lucro" in html_hist
