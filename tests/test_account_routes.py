"""Testes das rotas de conta (login/logout/portfólio) -- Flask test client.

`db._DB_PATH` é monkeypatchado (não `path=` explícito): as rotas de
`account.py` não recebem `path` do chamador, então o isolamento por teste
depende do módulo reler `_DB_PATH` em tempo de chamada -- exatamente o
que `db.connect` foi desenhado pra fazer (ver gotcha #17 do AGENTS.md:
isto só funciona porque `db.connect` resolve o default DENTRO da função,
não como valor de parâmetro congelado na definição).
"""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import re
import time
import pytest

from lodout.public_site import db
from lodout.public_site.server import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "public_site.db")
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _login(client, monkeypatch, steamid="76561198000000000",
          nome="Fulano", avatar="http://x/a.jpg"):
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: steamid)
    monkeypatch.setattr(
        "lodout.public_site.account.fetch_public_profile",
        lambda sid: {"name": nome, "avatar_url": avatar})
    return client.get(
        "/login/callback", query_string=_callback_query(_start_login(client)))


def _start_login(client):
    login_resp = client.get("/login")
    openid_params = parse_qs(urlsplit(login_resp.headers["Location"]).query)
    return openid_params["openid.return_to"][0]


def _callback_query(return_to):
    query = {
        key: values[0]
        for key, values in parse_qs(urlsplit(return_to).query).items()
    }
    query.update({"openid.mode": "id_res", "openid.return_to": return_to})
    return query


# ── login/logout ─────────────────────────────────────────────

def test_login_redireciona_pra_steam(client):
    resp = client.get("/login")
    assert resp.status_code == 302
    assert "steamcommunity.com/openid/login" in resp.headers["Location"]


def test_login_callback_invalido_volta_pro_dashboard(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: None)
    resp = client.get(
        "/login/callback", query_string=_callback_query(_start_login(client)))
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_login_callback_sem_fluxo_iniciado_nao_autentica(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: chamadas.append(args) or "76561198000000000")

    resp = client.get("/login/callback?openid.mode=id_res")

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert chamadas == []
    with client.session_transaction() as sess:
        assert "steamid" not in sess


def test_login_callback_exige_return_to_da_sessao(client, monkeypatch):
    return_to = _start_login(client)
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: chamadas.append(args) or "76561198000000000")

    query = _callback_query(return_to)
    query["state"] = "estado-de-outra-sessao"
    resp = client.get("/login/callback", query_string=query)

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert chamadas == []


def test_login_callback_so_aceita_o_return_to_uma_vez(client, monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        "lodout.public_site.account.steam_openid.verify_callback",
        lambda args: chamadas.append(args) or "76561198000000000")
    return_to = _start_login(client)
    query = _callback_query(return_to)

    primeiro = client.get("/login/callback", query_string=query)
    replay = client.get("/login/callback", query_string=query)

    assert primeiro.headers["Location"].endswith("/conta")
    assert replay.headers["Location"].endswith("/")
    assert len(chamadas) == 1


def test_login_callback_sucesso_cria_sessao_e_redireciona_pra_conta(
        client, monkeypatch):
    resp = _login(client, monkeypatch)
    assert resp.status_code == 302
    assert "/conta" in resp.headers["Location"]


def test_login_callback_cria_usuario_no_banco(client, monkeypatch):
    _login(client, monkeypatch, steamid="123", nome="Fulano")
    from lodout.public_site import user_store
    assert user_store.get_user("123")["persona_name"] == "Fulano"


def test_logout_limpa_sessao(client, monkeypatch):
    _login(client, monkeypatch)
    client.get("/logout")
    resp = client.get("/conta")
    assert resp.status_code == 302
    assert "/entrar" in resp.headers["Location"]


# ── /conta exige login ───────────────────────────────────────

def test_conta_sem_login_redireciona(client):
    resp = client.get("/conta")
    assert resp.status_code == 302
    assert "/entrar" in resp.headers["Location"]


def test_conta_logado_mostra_pagina(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.get("/conta")
    assert resp.status_code == 200
    assert "Fulano".encode() in resp.data


def test_conta_busca_usuario_uma_vez_so(client, monkeypatch):
    """`conta()` passava `usuario=user_store.get_user(steamid)` pro
    template, mas o context processor `_inject_usuario` (server.py) já
    busca o MESMO usuário pra todo template com sessão ativa -- dobrava
    a leitura SQLite (duas conexões abertas/fechadas) sem mudar nenhum
    valor. Corrigido pra deixar só o context processor buscar."""
    from lodout.public_site import user_store
    _login(client, monkeypatch)
    chamadas = []
    original = user_store.get_user

    def _contada(steamid, path=None):
        chamadas.append(steamid)
        return original(steamid, path=path)

    monkeypatch.setattr(user_store, "get_user", _contada)
    resp = client.get("/conta")
    assert resp.status_code == 200
    assert "Fulano".encode() in resp.data
    assert len(chamadas) == 1


def test_conta_vazia_mostra_empty_state(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.get("/conta")
    assert "Nenhum item ainda".encode("utf-8") in resp.data


# ── CRUD de posicoes ─────────────────────────────────────────

def _csrf_token(client):
    html = client.get("/conta").data.decode("utf-8")
    import re
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1)


def test_adicionar_posicao(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "50.00",
        "quantity": "1", "csrf_token": token,
    })
    assert resp.status_code == 302
    pagina = client.get("/conta").data.decode("utf-8")
    assert "Testada em Campo" in pagina  # localize_name
    assert 'class="tabela-candidatos tabela-cards-mobile tabela-conta"' in pagina
    assert 'data-label="Você pagou"' in pagina
    assert 'data-label="Lucro hoje"' in pagina


def test_posicao_mostra_icone_raridade_e_nota_do_scan_atual(
        client, monkeypatch):
    """achado 2026-11-07: o portfólio não mostrava ícone nem nota nenhum,
    só o nome em texto puro -- mesmo gap já corrigido na watchlist/
    trades (ver raridade.py e account._scan_lookup)."""
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": 0.0, "category": "Facas", "results": [
                {"name": "AK-47 | Redline (Field-Tested)", "score": 77,
                 "icon": "hash-ak", "name_color": "EB4B4B"},
            ]})
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "50.00",
        "quantity": "1", "csrf_token": token,
    })
    pagina = client.get("/conta").data.decode("utf-8")
    assert "icone-item-quadro-compacto" in pagina
    assert "icone-item-quadro-com-imagem" in pagina
    assert "raridade-covert" in pagina
    assert 'aria-label="Nota 77 de 100"' in pagina


def test_adicionar_posicao_sem_csrf_falha(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.post("/conta/posicoes", data={
        "name": "X", "cost": "1", "quantity": "1",
    })
    assert resp.status_code == 403


def test_adicionar_posicao_sem_login_redireciona(client):
    resp = client.post("/conta/posicoes", data={"name": "X"})
    assert resp.status_code == 302
    assert "/entrar" in resp.headers["Location"]


def test_adicionar_posicao_rejeita_custo_nao_numerico(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/posicoes", data={
        "name": "X", "cost": "abc", "quantity": "1",
        "csrf_token": token,
    })
    assert resp.status_code == 302
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "O custo precisa ser um número válido e igual ou maior que zero" in pagina
    assert "Nenhum item ainda" in pagina


def test_adicionar_posicao_rejeita_quantidade_zero(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/posicoes", data={
        "name": "X", "cost": "10", "quantity": "0",
        "csrf_token": token,
    })
    assert resp.status_code == 302
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "A quantidade precisa ser um número inteiro maior que zero" in pagina
    assert "Nenhum item ainda" in pagina


def test_editar_custo(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "X", "cost": "10", "quantity": "1", "csrf_token": token,
    })
    client.post("/conta/posicoes/X/custo", data={
        "cost": "99.90", "csrf_token": token,
    })
    pagina = client.get("/conta").data.decode("utf-8")
    assert "99,90" in pagina


def test_editar_custo_invalido_preserva_custo_atual(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "X", "cost": "10", "quantity": "1", "csrf_token": token,
    })
    resp = client.post("/conta/posicoes/X/custo", data={
        "cost": "-1", "csrf_token": token,
    })
    assert resp.status_code == 302
    pagina = client.get(resp.headers["Location"]).data.decode("utf-8")
    assert "O valor pago precisa ser um número igual ou maior que zero" in pagina
    assert "10,00" in pagina


def test_remover_posicao(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "X", "cost": "10", "quantity": "1", "csrf_token": token,
    })
    client.post("/conta/posicoes/X/remover", data={"csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    assert "Nenhum item ainda".encode("utf-8") in pagina.encode("utf-8")


def test_posicoes_isoladas_entre_contas(client, monkeypatch):
    _login(client, monkeypatch, steamid="111")
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "ItemDoUm", "cost": "1", "quantity": "1",
        "csrf_token": token,
    })
    client.get("/logout")
    _login(client, monkeypatch, steamid="222")
    pagina = client.get("/conta").data.decode("utf-8")
    assert "ItemDoUm" not in pagina


# ── excluir conta ────────────────────────────────────────────

def test_excluir_confirmar_sem_login_redireciona(client):
    resp = client.get("/conta/excluir")
    assert resp.status_code == 302
    assert "/entrar" in resp.headers["Location"]


def test_excluir_confirmar_mostra_pagina(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.get("/conta/excluir")
    assert resp.status_code == 200
    assert "irreversível".encode("utf-8") in resp.data.lower()


def test_excluir_sem_csrf_falha(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.post("/conta/excluir", data={})
    assert resp.status_code == 403


def test_excluir_apaga_conta_e_desloga(client, monkeypatch):
    _login(client, monkeypatch, steamid="76561198000000000")
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "X", "cost": "1", "quantity": "1", "csrf_token": token,
    })
    resp = client.post("/conta/excluir", data={"csrf_token": token})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    # sessao foi limpa -- /conta volta a exigir login
    assert client.get("/conta").status_code == 302

    from lodout.public_site import user_store
    assert user_store.get_user("76561198000000000") is None


def test_excluir_nao_afeta_outra_conta(client, monkeypatch):
    _login(client, monkeypatch, steamid="111")
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "ItemDoUm", "cost": "1", "quantity": "1",
        "csrf_token": token,
    })
    client.get("/logout")

    _login(client, monkeypatch, steamid="222")
    token2 = _csrf_token(client)
    client.post("/conta/excluir", data={"csrf_token": token2})

    from lodout.public_site import user_portfolio
    assert [p["name"] for p in user_portfolio.load_positions("111")] == (
        ["ItemDoUm"])


# ── pagina de privacidade ────────────────────────────────────

def test_privacidade_acessivel_sem_login(client):
    resp = client.get("/privacidade")
    assert resp.status_code == 200
    assert "SteamID64".encode("utf-8") in resp.data


def test_privacidade_linkada_no_rodape(client):
    pagina = client.get("/").data.decode("utf-8")
    assert "/privacidade" in pagina


# ── Lote 10: exportar dados (LGPD) + limpeza de avatar na exclusão ──

def test_exportar_dados_sem_login_redireciona(client):
    resp = client.get("/conta/exportar")
    assert resp.status_code == 302


def test_exportar_dados_com_login_devolve_json(client, monkeypatch):
    _login(client, monkeypatch, steamid="76561198000000001")
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline", "cost": "100", "quantity": "2",
        "csrf_token": token,
    })
    resp = client.get("/conta/exportar")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["usuario"]["steamid"] == "76561198000000001"
    assert len(data["portfolio"]) == 1
    assert data["portfolio"][0]["name"] == "AK-47 | Redline"
    assert "attachment" in resp.headers.get("Content-Disposition", "")


def test_excluir_apaga_avatar_em_cache(client, monkeypatch, tmp_path):
    from lodout.public_site import profile_fetcher
    monkeypatch.setattr(profile_fetcher, "_PROFILES_PATH", tmp_path / "perfis.json")
    monkeypatch.setattr(profile_fetcher, "_AVATARS_DIR", tmp_path / "avatars")
    steamid = "76561198000000002"
    profile_fetcher._AVATARS_DIR.mkdir(parents=True, exist_ok=True)
    avatar_path = profile_fetcher._AVATARS_DIR / f"{steamid}.jpg"
    avatar_path.write_bytes(b"fake-jpeg")
    profile_fetcher._save_cache({steamid: {"name": "Fulano"}})

    _login(client, monkeypatch, steamid=steamid)
    token = _csrf_token(client)
    client.post("/conta/excluir", data={"csrf_token": token})

    assert not avatar_path.exists()
    assert steamid not in profile_fetcher._load_cache()


def test_conta_mostra_preco_para_empatar_e_para_a_meta(client, monkeypatch):
    # 2026-11-15: pagou R$ 100 -> vender por R$ 115,00 empata (taxa de
    # 15% da Steam) e por R$ 138,00 lucra 20% (meta padrão).
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "100",
        "quantity": "1", "csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    # Preços clicáveis: copiam o número para colar na Steam (2026-11-15).
    assert '<span data-campo="empate">R$ 115,00</span>' in pagina
    assert '<span data-campo="alvo">R$ 138,00</span>' in pagina
    assert 'aria-label="Copiar R$ 138,00, preço para lucrar 20% em AK-47 | Redline (Testada em Campo)"' in pagina
    assert "Lucrar 20%" in pagina

    # 30/12 (pedido do usuário): a porcentagem é de cada item, dentro dele.
    client.post("/conta/posicoes", data={
        "name": "Caixa X", "cost": "100", "quantity": "1", "csrf_token": token})
    resp = client.post("/conta/posicoes/AK-47 | Redline (Field-Tested)/meta",
                       data={"meta": "50", "csrf_token": token})
    assert resp.get_json() == {"ok": True, "meta": 50}
    pagina = client.get("/conta").data.decode("utf-8")
    assert '<span data-campo="alvo">R$ 172,50</span>' in pagina
    assert '<span data-campo="alvo">R$ 138,00</span>' in pagina   # o outro item não muda
    assert "data-insp-meta" in pagina and "form-meta-lucro" not in pagina
    csv = client.get("/conta/tabela.csv").data.decode("utf-8-sig")
    assert ";50;172,50;" in csv and ";20;138,00;" in csv


def test_meta_de_lucro_invalida_e_recusada(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "100",
        "quantity": "1", "csrf_token": token})
    for valor in ("0", "-5", "abc", "9999"):
        r = client.post("/conta/posicoes/AK-47 | Redline (Field-Tested)/meta",
                        data={"meta": valor, "csrf_token": token})
        assert r.status_code == 400
    pagina = client.get("/conta").data.decode("utf-8")
    assert "Lucrar 20%" in pagina


def test_meta_de_lucro_exige_csrf(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.post("/conta/posicoes/Caixa X/meta", data={"meta": "50"})
    assert resp.status_code in (400, 403)



def test_salvar_quanto_paguei_sem_recarregar_devolve_a_linha(client, monkeypatch):
    # conta-inventario.md, fase 3: o script da conta pede JSON e atualiza
    # só a linha; vírgula decimal (teclado brasileiro) também vale.
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Caixa X", "cost": "", "quantity": "1", "csrf_token": token})
    resp = client.post("/conta/posicoes/Caixa X/custo",
                       data={"cost": "100,00", "csrf_token": token},
                       headers={"Accept": "application/json"})
    assert resp.status_code == 200
    dados = resp.get_json()
    assert dados["ok"] is True
    assert dados["empate_fmt"] == "R$ 115,00"
    assert dados["alvo_fmt"] == "R$ 138,00"
    # Os cartões do topo atualizam juntos (polimento, 2026-11-15).
    assert dados["totais"]["pago"] == "R$ 100,00"
    assert dados["totais"]["pago_sub"] == "em 1 de 1 item"
    assert dados["totais"]["aviso_sem_custo"] == ""

    resp = client.post("/conta/posicoes/Caixa X/custo",
                       data={"cost": "-1", "csrf_token": token},
                       headers={"Accept": "application/json"})
    assert resp.status_code == 400 and resp.get_json()["ok"] is False


def test_salvar_quanto_paguei_sem_csrf_e_recusado(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.post("/conta/posicoes/Caixa X/custo", data={"cost": "1"},
                       headers={"Accept": "application/json"})
    assert resp.status_code in (400, 403, 409)
    assert resp.get_json()["ok"] is False


def test_aba_velha_depois_de_entrar_de_novo_explica_e_nao_salva(client, monkeypatch):
    """Revisão 16/11 (duas abas): sair e entrar de novo troca o token;
    a aba antiga dizia "Seu login expirou" (falso) ou "Forbidden"."""
    from lodout.public_site import user_portfolio
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Caixa X", "cost": "", "quantity": "1", "csrf_token": token})
    client.get("/logout")
    _login(client, monkeypatch)
    _csrf_token(client)  # a aba nova gera outro token
    resp = client.post("/conta/posicoes/Caixa X/custo",
                       data={"cost": "50", "csrf_token": token},
                       headers={"Accept": "application/json"})
    assert resp.status_code == 409
    dados = resp.get_json()
    assert dados["ok"] is False and dados["recarregar"] is True
    assert "desatualizada" in dados["erro"] and "login" not in dados["erro"]
    assert user_portfolio.load_positions("76561198000000000")[0].get("cost") is None
    # Sem script: página em português, que leva de volta à página de origem.
    resp = client.post("/conta/posicoes/Caixa X/remover",
                       data={"csrf_token": token},
                       headers={"Referer": "http://localhost/conta/watchlist"})
    assert resp.status_code == 403
    pagina = resp.data.decode("utf-8")
    assert "Esta página ficou desatualizada" in pagina
    assert 'href="/conta/watchlist"' in pagina and "Forbidden" not in pagina
    assert len(user_portfolio.load_positions("76561198000000000")) == 1
    # Referer de outro site não vira link.
    resp = client.post("/conta/posicoes/Caixa X/remover", data={"csrf_token": token},
                       headers={"Referer": "https://outro.example/x"})
    assert 'href="/conta"' in resp.data.decode("utf-8")


def test_salvar_item_que_saiu_em_outra_aba_explica(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    resp = client.post("/conta/posicoes/Caixa Sumida/custo",
                       data={"cost": "50", "csrf_token": token},
                       headers={"Accept": "application/json"})
    assert resp.status_code == 404
    dados = resp.get_json()
    assert dados["erro"].startswith("Este item não está mais na sua lista")
    assert dados["recarregar"] is True


def test_paginas_com_login_nao_ficam_guardadas_no_navegador(client, monkeypatch):
    """Revisão 16/11: depois de "Sair", o Voltar do navegador podia mostrar
    a conta guardada (computador compartilhado)."""
    resp = client.get("/privacidade")
    assert "no-store" not in (resp.headers.get("Cache-Control") or "")
    _login(client, monkeypatch)
    for rota in ("/conta", "/conta/watchlist", "/privacidade"):
        resp = client.get(rota)
        assert resp.status_code == 200, rota
        assert resp.headers["Cache-Control"] == "private, no-store", rota


def test_conta_carrega_o_script_de_salvar_rapido(client, monkeypatch):
    _login(client, monkeypatch)
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'src="/static/conta.js' in pagina


def test_conta_separa_o_desgaste_do_nome(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "",
        "quantity": "1", "csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    assert ">AK-47 | Redline</a>" in pagina
    assert '<span class="item-exterior">Testada em Campo</span>' in pagina
    # Cartão "Sem valor pago" (no lugar da faixa amarela, crítica de 15/11).
    assert 'data-total="falta_texto">1 item<' in pagina
    # 30/12 (pedido do usuário): sem o lucro de hoje no topo, no cartão e no painel.
    assert 'data-total="lucro"' not in pagina and "data-insp-lucro\"" not in pagina
    assert "data-tile-pnl" not in pagina and "próximo login" not in pagina
    # Revisão de 16/11: cartão de lucro sem o destaque laranja, campo
    # vazio pergunta "quanto?" em vez de "0,00" (parecia um valor pago).
    assert 'class="card card-nota-destaque"' not in pagina
    assert 'placeholder="quanto?"' in pagina
    assert 'placeholder="0,00"' not in pagina
    # Revisão de 16/11 (32/40): com itens, o celular esconde a frase do
    # topo (classe no cabeçalho); "cada" fica junto do preço.
    assert 'cabecalho-pagina cabecalho-conta-com-itens' in pagina
    # Adicionar à mão com rótulos visíveis (revisão de 16/11).
    assert "<span>Quantidade</span>" in pagina
    assert "<span>Item (comece a digitar o nome)</span>" in pagina
    # Falha ao salvar com login expirado: conta.js mostra "Entrar de novo".
    assert 'data-login-url="/login"' in pagina
    # 02/01/2027 (pedido do usuário): "Conta", sem a frase e sem ícone nas abas.
    assert 'id="conta-titulo">Conta</h1>' in pagina and "seus itens, quanto valem" not in pagina
    assert "<svg" not in pagina.split('class="subnav-conta"', 1)[1].split("</nav>", 1)[0]


def test_liquido_diz_que_e_depois_da_taxa():
    from lodout.public_site import account
    tx = account._textos_totais({"positions": 2, "known_cost": 0, "unknown_cost": 2,
                                 "net_if_sold": 86.96, "market_value": 100.0})
    # "sem a taxa" dava para ler como "sem contar a taxa" (o bruto).
    assert tx["liquido_sub"] == "recebe R$\u00a086,96 depois da taxa"


def test_adicionar_a_mao_aceita_virgula(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Caixa Y", "cost": "35,10", "quantity": "1", "csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'value="35,10"' in pagina


def test_conta_mostra_lucro_em_porcentagem(client, monkeypatch):
    from lodout.public_site import account
    assert account._pct_curto(-88.4) == "\u221288%"
    assert account._pct_curto(12.5) == "+12%"
    assert account._pct_curto(0.2) == "0%"



def test_conta_item_a_mao_pega_imagem_do_catalogo_e_conta_vazia(client, monkeypatch):
    _login(client, monkeypatch)
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'class="conta-vazia"' in pagina and "Privacidade" in pagina
    from lodout.public_site import catalogo
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "Caixa M", "price": 1.0, "listings": 5,
                                      "name_color": "4b69ff", "icon": "hash-m"}])
    conn.close()
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "Caixa M", "cost": "", "quantity": "1",
                                         "csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    assert "hash-m" in pagina
    assert 'enterkeyhint="next"' in pagina


def test_apagar_valor_pago_e_baixar_planilha(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "=Caixa X", "cost": "10", "quantity": "2", "csrf_token": token})
    # Apagar: limpar=1 com o campo vazio tira o valor pago.
    r = client.post("/conta/posicoes/=Caixa X/custo",
                    data={"cost": "", "limpar": "1", "csrf_token": token},
                    headers={"Accept": "application/json"})
    assert r.get_json()["ok"] is True and r.get_json()["empate_fmt"] is None
    # Campo vazio sem limpar=1 não mexe em nada (comportamento de antes).
    client.post("/conta/posicoes/=Caixa X/custo",
                data={"cost": "12,50", "csrf_token": token})
    client.post("/conta/posicoes/=Caixa X/custo",
                data={"cost": "", "csrf_token": token})
    r = client.get("/conta/tabela.csv")
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/csv")
    assert "attachment" in r.headers["Content-Disposition"]
    texto = r.data.decode("utf-8")
    assert texto.startswith("﻿Item;Nome na Steam;Quantidade")
    linha = texto.splitlines()[1].split(";")
    # Nome que começa com "=" não vira fórmula na planilha.
    assert linha[0] == "'=Caixa X"
    assert linha[2] == "2" and linha[4] == "12,50"
    # Venda sem prejuízo: 12,50 × 1,15 = 14,38 (aprox.)
    assert linha[9].startswith("14,3")


def test_planilha_exige_login(client):
    assert client.get("/conta/tabela.csv").status_code in (302, 401)


def test_ler_reais_aceita_formatos_brasileiros():
    from lodout.public_site import fmt
    assert fmt.ler_reais("35,10") == 35.10
    assert fmt.ler_reais("35.10") == 35.10
    assert fmt.ler_reais("R$ 1.234,56") == 1234.56
    assert fmt.ler_reais("R$ 12,00") == 12.0
    import pytest as _pt
    with _pt.raises(ValueError):
        fmt.ler_reais("abc")


def test_confira_valor_fora_do_comum():
    from lodout.public_site import account
    assert account._confira(3.0, 33.0) == "confira: bem abaixo do preço"
    assert account._confira(500.0, 33.0) == "confira: bem acima do preço"
    assert account._confira(30.0, 33.0) == ""
    assert account._confira(None, 33.0) == ""


def test_meta_do_item_segue_separar_a_leitura_e_a_meta_antiga(client, monkeypatch):
    """30/12: a meta mora na posição; quem não escolheu usa a que valia para a
    conta toda. Item que não está na conta: 404."""
    from lodout.public_site import inventario, user_portfolio, user_store
    _login(client, monkeypatch)
    sid = "76561198000000000"
    user_store.save_user_json(sid, "preferencias", {"meta_lucro_pct": 35})
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Caixa X", "cost": "100", "quantity": "3", "csrf_token": token})
    assert 'data-meta="35"' in client.get("/conta").data.decode("utf-8")
    assert client.post("/conta/posicoes/Outra/meta", data={
        "meta": "30", "csrf_token": token}).status_code == 404
    assert client.post("/conta/posicoes/Caixa X/meta", data={
        "meta": "30", "csrf_token": token}).get_json()["ok"]
    lote = user_portfolio.separar(sid, "Caixa X", 1)
    assert client.post("/conta/posicoes/Caixa X/meta", data={
        "meta": "80", "lote": lote, "csrf_token": token}).get_json()["ok"]
    pos = [{**p, "source": inventario.SOURCE_STEAM} for p in user_portfolio.load_positions(sid)]
    assert [p["meta_pct"] for p in pos] == [30, 80]
    depois = inventario._acertar_lotes(pos, {"quantity": 2}, 1.0)
    assert {p["meta_pct"] for p in depois} <= {30, 80}


def test_atualizar_inventario_a_pedido_com_intervalo(client, monkeypatch):
    from lodout.public_site import inventario, user_store
    from lodout import steam_api
    disparos = []
    monkeypatch.setattr(inventario, "sincronizar_em_segundo_plano",
                        lambda sid: disparos.append(sid))
    _login(client, monkeypatch)
    token = _csrf_token(client)
    sid = "76561198000000000"
    disparos.clear()  # o próprio login já sincroniza
    # Atualizado há pouco: não busca de novo.
    user_store.save_user_json(sid, "inventario_sync", {"status": "ok", "ts": time.time()})
    client.post("/conta/inventario/atualizar", data={"csrf_token": token})
    assert disparos == []
    # Há mais de 5 min e sem pausa da Steam: busca.
    user_store.save_user_json(sid, "inventario_sync", {"status": "ok", "ts": time.time() - 600})
    client.post("/conta/inventario/atualizar", data={"csrf_token": token})
    assert disparos == [sid]
    # Steam pediu pausa: não busca.
    monkeypatch.setattr(steam_api, "em_cooldown", lambda familia: True)
    client.post("/conta/inventario/atualizar", data={"csrf_token": token})
    assert disparos == [sid]
    # Sem CSRF: recusado.
    assert client.post("/conta/inventario/atualizar").status_code in (400, 403)


def test_item_mostra_na_sua_conta_so_para_quem_tem(client, monkeypatch):
    from lodout.public_site import catalogo
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [{"hash_name": "Caixa N", "price": 10.0, "listings": 5,
                                      "name_color": "4b69ff", "icon": "hash-n"}])
    conn.close()
    # Sem login: sem o bloco.
    pagina = client.get("/item/Caixa N")
    assert pagina.status_code == 200 and "Na sua conta" not in pagina.data.decode("utf-8")
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "Caixa N", "cost": "8", "quantity": "3",
                                         "csrf_token": token})
    r = client.get("/item/Caixa N")
    corpo = r.data.decode("utf-8")
    assert "Na sua conta" in corpo and "Você tem <strong>3</strong> unidades" in corpo
    assert "R$ 9,20" in corpo  # 8 × 1,15
    assert r.headers["Cache-Control"] == "private, no-store"
    # Revisão de 16/11: como está hoje (3 × 8,70 − 24 = R$ 2,10).
    assert "lucro de R$ 2,10</strong> (+9%)" in corpo
    # Uma unidade sem valor pago: atalho para informar, já filtrado.
    client.post("/conta/posicoes", data={"name": "Caixa N", "cost": "", "quantity": "1",
                                         "csrf_token": token})
    corpo = client.get("/item/Caixa N").data.decode("utf-8")
    assert "só das unidades com valor pago" in corpo
    assert '/conta?busca=Caixa+N">Informar quanto pagou' in corpo


def test_mudanca_desde_ontem():
    """Revisão de 16/11: comparar com ~24 h atrás, não com o ponto anterior
    (reabrir a conta minutos depois repetia o mesmo número)."""
    from lodout.public_site import account
    h, agora = 3600, 1_000_000.0
    assert account._mudanca_recente([{"ts": agora, "total": 100.0}], agora) is None
    # Ponto anterior recente demais (1 h): sem base, sem frase.
    assert account._mudanca_recente([{"ts": agora - h, "total": 100.0}, {"ts": agora, "total": 103.2}], agora) is None
    m = account._mudanca_recente([{"ts": agora - 30 * h, "total": 100.0}, {"ts": agora - h, "total": 101.0},
                                  {"ts": agora, "total": 103.2}], agora)
    assert m["texto"] == "+R$ 3,20" and m["periodo"] == "desde ontem" and m["classe"] == "valor-positivo"
    m = account._mudanca_recente([{"ts": agora - 80 * h, "total": 100.0}, {"ts": agora, "total": 90.0}], agora)
    assert m["texto"] == "\u2212R$ 10,00" and m["periodo"] == "nos últimos 3 dias"
    # Conta vazia (R$ 0) não serve de base: era o "+ o valor inteiro" de 15/11.
    assert account._mudanca_recente([{"ts": agora - 30 * h, "total": 0.0}, {"ts": agora, "total": 197.43}], agora) is None


def test_desde_ontem_avisa_quando_itens_entraram_ou_sairam():
    """Revisão 16/11: "+R$ 237,75 desde ontem" era a caixa recém-adicionada,
    não o mercado; o aviso só existia no title (celular não mostra)."""
    from lodout.public_site import account, user_history
    h, agora = 3600, 1_000_000.0
    ontem = {"ts": agora - 30 * h, "total": 100.0, **user_history.composicao({"A": 1})}
    def hoje(itens, total):
        return {"ts": agora, "total": total, **user_history.composicao(itens)}
    assert account._mudanca_recente([ontem, hoje({"A": 1}, 103.0)], agora)["nota"] == ""
    assert account._mudanca_recente([ontem, hoje({"A": 1, "B": 1}, 130.0)], agora)["nota"] == \
        "contando itens que entraram"
    assert account._mudanca_recente([ontem, hoje({"A": 2}, 190.0)], agora)["nota"] == \
        "contando itens que entraram"
    assert account._mudanca_recente([ontem, hoje({"C": 1}, 90.0)], agora)["nota"] == \
        "contando itens que entraram e saíram"
    # Ponto antigo, sem composição: sem nota (não dá para saber).
    assert account._mudanca_recente([{"ts": agora - 30 * h, "total": 100.0},
                                     hoje({"A": 1, "B": 1}, 130.0)], agora)["nota"] == ""
    # Mesma soma com outros itens também vira ponto novo.
    sid = "76561198000000077"
    user_history.record_if_changed(sid, 50.0, now=1.0, itens={"A": 1})
    serie = user_history.record_if_changed(sid, 50.0, now=2.0, itens={"B": 1})
    assert len(serie) == 2
    assert len(user_history.record_if_changed(sid, 50.0, now=3.0, itens={"B": 1})) == 2


def test_separar_em_lotes_nao_muda_quantos_itens(client, monkeypatch):
    """Revisão 16/11: separar em lotes fazia "500 itens" virar "501 itens"."""
    from lodout import portfolio
    from lodout.public_site import account
    pos = [{"name": "Caixa L", "cost": 10.0, "quantity": 3, "lote": "a"},
           {"name": "Caixa L", "cost": None, "quantity": 2, "lote": "b"},
           {"name": "Caixa M", "cost": 5.0, "quantity": 1}]
    t = portfolio.evaluate_portfolio(pos, lambda n: 12.0)["totals"]
    assert (t["positions"], t["itens"], t["itens_com_custo"], t["itens_sem_custo"],
            t["itens_no_lucro"]) == (3, 2, 1, 1, 2)
    textos = account._textos_totais(t)
    assert textos["valor_sub"] == "2 itens"
    assert textos["pago_sub"] == "em 1 de 2 itens"
    assert textos["falta_texto"] == "1 item"


def test_cartao_sem_valor_pago_diz_quantos_itens():
    # Crítica de 15/11 (P1): "−50%" era só de parte da carteira.
    from lodout.public_site import account
    t = {"positions": 17, "known_cost": 9, "unknown_cost": 8, "pnl": -55.46,
         "pnl_pct": -50.3, "market": 1118.11, "net_if_sold": 972.27,
         "cost_known": 130.49, "market_sem_custo": 1050.0}
    tx = account._textos_totais(t)
    assert "lucro" not in tx                  # 30/12: a conta não mostra mais o lucro de hoje
    assert tx["falta_texto"] == "8 itens" and "falta_sub" not in tx  # 02/01/2027 (pedido do usuário)
    t.update(unknown_cost=0, known_cost=17, market_sem_custo=0)
    assert account._textos_totais(t)["falta_texto"] == ""


def test_lista_longa_tem_ferramentas_e_botao_de_voltar_a_busca(client, monkeypatch):
    """Com 8+ itens a conta ganha busca/filtros e, no celular, o botão
    "Buscar" que volta até eles depois de rolar (revisão de 16/11)."""
    from lodout.public_site import user_portfolio
    _login(client, monkeypatch)
    pagina = client.get("/conta").data.decode("utf-8")
    assert "data-ir-busca" not in pagina
    for i in range(8):
        user_portfolio.add_position("76561198000000000", f"Caixa {i}", 1.0)
    pagina = client.get("/conta").data.decode("utf-8")
    assert "data-conta-ferramentas" in pagina
    assert 'data-ir-busca hidden' in pagina


def test_sair_limpa_mensagens_e_token(client, monkeypatch):
    """Mensagem pendente de uma conta não aparece para a próxima pessoa
    no mesmo navegador (achado na revisão de 16/11)."""
    _login(client, monkeypatch, steamid="111")
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "ItemDoUm", "cost": "1", "quantity": "1", "csrf_token": token})
    client.get("/logout")
    with client.session_transaction() as s:
        assert "_flashes" not in s and "csrf_token" not in s


def test_remover_e_adicionar_confirmam(client, monkeypatch):
    _login(client, monkeypatch)
    token = _csrf_token(client)
    pagina = client.post("/conta/posicoes", data={"name": "Caixa Z", "cost": "1", "quantity": "1", "csrf_token": token}, follow_redirects=True).data.decode("utf-8")
    assert "Caixa Z entrou na sua lista" in pagina
    pagina = client.post("/conta/posicoes/Caixa Z/remover", data={"csrf_token": token}, follow_redirects=True).data.decode("utf-8")
    assert "Caixa Z saiu da sua lista" in pagina


def test_lucro_conta_so_os_itens_que_entraram_na_conta():
    """Item com valor pago mas sem preço hoje não entra no lucro: o texto
    diz de quantos itens a conta é de verdade (revisão de 16/11)."""
    from lodout import portfolio
    from lodout.public_site import account
    pos = [{"name": "A", "cost": 10.0, "quantity": 1},
           {"name": "B", "cost": 5.0, "quantity": 1},
           {"name": "C", "cost": None, "quantity": 1}]
    precos = {"A": 11.5, "C": 3.0}
    t = portfolio.evaluate_portfolio(pos, precos.get)["totals"]
    assert t["known_cost"] == 2 and t["pnl_positions"] == 1
    assert "lucro" not in account._textos_totais(t)   # 30/12: fora da conta


def test_preencher_rapido_nao_esbarra_no_limite(client, monkeypatch):
    """Quem preenche um inventário grande com Enter passa de 30 valores
    por minuto; o salvar do valor pago tem limite próprio (revisão 16/11)."""
    from lodout.public_site import user_portfolio
    from lodout.public_site.rate_limit import CUSTO_MAX_HITS
    _login(client, monkeypatch)
    for i in range(40):
        user_portfolio.add_position("76561198000000000", f"Caixa {i}", None, 1)
    token = _csrf_token(client)
    codigos = [client.post(f"/conta/posicoes/Caixa {i}/custo", data={"cost": "1,00", "csrf_token": token},
                           headers={"Accept": "application/json"}).status_code for i in range(40)]
    assert codigos == [200] * 40
    assert CUSTO_MAX_HITS < 1000  # continua havendo limite


def test_login_dura_30_dias(client, monkeypatch):
    """Revisão de 16/11: o login acabava ao fechar o navegador (cookie sem
    validade). Agora o cookie tem validade de 30 dias."""
    resp = _login(client, monkeypatch)
    cookie = [h for h in resp.headers.getlist("Set-Cookie") if h.startswith("session=")]
    assert cookie and "Expires=" in cookie[-1]


def test_admin_tem_prazo_proprio(monkeypatch):
    import time as _t
    from flask import Flask, session
    from lodout.public_site import server
    app = Flask(__name__); app.secret_key = "x"
    with app.test_request_context():
        session["admin"] = True  # valor antigo, sem hora
        assert not server._admin_ativo()
        session["admin"] = _t.time()
        assert server._admin_ativo()
        session["admin"] = _t.time() - 13 * 3600
        assert not server._admin_ativo()


def test_excluir_conta_confirma_e_explica_sem_jargao(client, monkeypatch):
    _login(client, monkeypatch)
    pagina = client.get("/conta/excluir").data.decode("utf-8")
    assert "Sua conta e seus itens na Steam <strong>não</strong> mudam" in pagina
    assert "portfólio" not in pagina and "dashboard" not in pagina
    token = _csrf_token(client)
    inicio = client.post("/conta/excluir", data={"csrf_token": token}, follow_redirects=True).data.decode("utf-8")
    assert "Sua conta no Lodout foi excluída" in inicio


def test_conta_js_envia_um_valor_por_vez_e_sem_travar():
    """Revisão 16/11 (internet lenta): o 2º valor podia chegar antes do
    1º (tela "20,00 salvo ✓", guardado 10,00), igual na meta; e trocar a
    meta com 500 itens travava ~3 s (um recálculo de layout por célula)."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1]
          / "lodout/public_site/static/conta.js").read_text(encoding="utf-8")
    assert 'form.getAttribute("data-enviando")' in js
    assert "metaEnviando" in js
    realce = js[js.index("function realcar"):]
    realce = realce[:realce.index("\n  }\n")]
    assert "el.offsetWidth" not in realce and "requestAnimationFrame" in realce


def test_busca_da_conta_acha_o_tipo_em_portugues(client, monkeypatch):
    """Revisão 16/11: "cápsula" não achava "Sticker Capsule" nem "luva"
    achava "Sport Gloves" (nomes que a Steam só tem em inglês)."""
    from lodout.public_site.account import _palavras_busca as f
    assert "cápsula" in f("Paris 2023 Legends Sticker Capsule")
    assert f("EMS Katowice 2014 Legends") == "cápsula"
    assert f("Kilowatt Case") == "caixa"
    assert f("★ Karambit | Fade (Factory New)") == "faca"
    assert "luva" in f("★ Sport Gloves | Vice (Field-Tested)")
    assert f("AK-47 | Redline (Field-Tested)") == ""
    assert f("Sticker | Team Spirit | Paris 2023") == ""
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Paris 2023 Legends Sticker Capsule", "cost": "", "quantity": "1",
        "csrf_token": token})
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'data-item="Paris 2023 Legends Sticker Capsule"' in pagina
    assert "sticker capsule cápsula" in pagina


def test_conta_js_lotes_juntos_e_ordem_natural():
    """Revisão 16/11: ordenar separava os lotes do mesmo item; "Teste 10"
    vinha antes de "Teste 2"; "Mostrando N de M" contava linhas."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1]
          / "lodout/public_site/static/conta.js").read_text(encoding="utf-8")
    assert "grupos[itemDe(tr)]" in js
    assert '{ numeric: true }' in js
    assert "nVisiveis" in js


def test_conta_filtro_meta_e_atingiu_meta(client, monkeypatch):
    """Filtros da lista e atributo data-meta-atingida na lista da conta."""
    from lodout.public_site import user_portfolio
    _login(client, monkeypatch)
    for i in range(8):
        user_portfolio.add_position("76561198000000000", f"Caixa {i}", 1.0)
    pagina = client.get("/conta").data.decode("utf-8")
    # 02/01/2027 (pedido do usuário): ficam Todos, No lucro, No prejuízo e Anunciados.
    assert re.findall(r'data-conta-filtro="([^"]+)"', pagina) == ["todos", "lucro", "prejuizo"]
    assert 'data-meta-atingida=' in pagina


def test_conta_link_do_item_tem_o_nome_completo_no_title(client, monkeypatch):
    """Ajuste 26/11: o nome na tabela do inventário fica em uma linha só,
    cortada com reticências; o nome completo continua no title do link.
    As regras de corte vivem no CSS (test_design_contract.py)."""
    from lodout.public_site import user_portfolio
    _login(client, monkeypatch)
    user_portfolio.add_position("76561198000000000", "Faca Cara", 1.0)
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'data-item="Faca Cara"' in pagina
    assert 'class="celula-item-conta"' in pagina
    assert 'class="celula-item-conta-texto"' in pagina
    assert 'class="link-item"' in pagina
    assert 'title="Faca Cara"' in pagina


def test_conta_tabela_cabeca_e_coluna_pago_alinhada(client, monkeypatch):
    """Polimento 26/11: cabeçalho 'Você pagou' alinhado à direita como os
    campos, título e nota agrupados em .celula-item-conta-cabeca, e ações
    de lotes separados em .celula-item-conta-acoes."""
    from lodout.public_site import user_store
    _login(client, monkeypatch)
    user_store.save_user_json("76561198000000000", "portfolio", [
        {"name": "AK-47 | Redline (Field-Tested)", "cost": 38.90, "quantity": 2,
         "source": "steam", "lote": "a"},
        {"name": "AK-47 | Redline (Field-Tested)", "cost": 31.50, "quantity": 1,
         "source": "steam", "lote": "b"},
    ])
    pagina = client.get("/conta").data.decode("utf-8")
    assert '<th role="columnheader" scope="col" class="col-num" title="Digite quanto pagou' in pagina
    assert 'class="celula-item-conta-cabeca"' in pagina
    assert 'class="celula-item-conta-acoes"' in pagina
    assert "valores diferentes?" in pagina
    assert "juntar lotes" in pagina


def test_atualizar_custo_json_avalia_carteira_em_uma_passada_e_usa_meta_da_conta(
        client, monkeypatch):
    from lodout.public_site import account, user_portfolio, user_store

    _login(client, monkeypatch)
    steamid = "76561198000000000"
    user_portfolio.add_position(steamid, "Skin A", 10.0, 1)
    user_portfolio.add_position(steamid, "Skin B", 10.0, 1)
    user_store.save_user_json(steamid, "preferencias", {"meta_lucro": 20})
    token = _csrf_token(client)

    leituras_posicoes = 0
    chamadas_preco = 0
    real_load = user_portfolio.load_positions

    def espia_load(*args, **kwargs):
        nonlocal leituras_posicoes
        leituras_posicoes += 1
        return real_load(*args, **kwargs)

    def fake_preco_do_dia(posicoes):
        nonlocal chamadas_preco
        chamadas_preco += 1
        fn = lambda _nome: 100.0
        fn.data = lambda _nome: None
        return fn

    monkeypatch.setattr(user_portfolio, "load_positions", espia_load)
    monkeypatch.setattr(account, "_preco_do_dia", fake_preco_do_dia)

    resp = client.post(
        "/conta/posicoes/Skin A/custo",
        data={"cost": "20,00", "csrf_token": token},
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 200
    dados = resp.get_json()
    assert dados["ok"] is True
    assert dados["atingiu_meta"] is True
    assert dados["totais"]["com_valor"] == 2
    assert dados["totais"]["pago"] == "R$ 30,00"
    # update_position_cost usa transação atômica em user_store.update_user_json;
    # load_positions é chamado uma única vez para montar a resposta.
    assert leituras_posicoes == 1
    assert chamadas_preco == 1


def test_login_rotaciona_csrf_token(client, monkeypatch):
    with client.session_transaction() as sess:
        sess["csrf_token"] = "token-pre-login"
    _login(client, monkeypatch)
    with client.session_transaction() as sess:
        assert sess.get("csrf_token") != "token-pre-login"
    # Abrir /conta gera um token novo, diferente do anterior ao login.
    client.get("/conta")
    with client.session_transaction() as sess:
        assert sess.get("csrf_token")
        assert sess["csrf_token"] != "token-pre-login"


def test_conta_usa_preco_fresco_da_coleta_antes_do_catalogo(client, monkeypatch):
    from lodout.public_site import catalogo
    agora = time.time() - 600
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": agora, "category": "Rifles", "results": [
                {"name": "AK-47 | Redline (Field-Tested)", "score": 81, "price": 99.90},
            ]})
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Rifles", [
        {"hash_name": "AK-47 | Redline (Field-Tested)", "price": 50.0,
         "listings": 20, "name_color": "d32ce6", "icon": "h-ak"},
    ])
    conn.close()

    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "AK-47 | Redline (Field-Tested)", "cost": "40,00",
        "quantity": "3", "csrf_token": token,
    })
    pagina = client.get("/conta").data.decode("utf-8")
    assert "R$ 99,90" in pagina
    assert 'data-qtd="3"' in pagina


def test_conta_custo_zero_aparece_no_campo_json_e_resumo_item(client, monkeypatch):
    from lodout.public_site import account
    monkeypatch.setattr(
        "lodout.scan_store.load_last_scan", lambda: {
            "ts": time.time(), "category": "Caixas", "results": [
                {"name": "Kilowatt Case", "score": 70, "price": 10.0},
            ]})
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={
        "name": "Kilowatt Case", "cost": "0", "quantity": "2", "csrf_token": token,
    })
    pagina = client.get("/conta").data.decode("utf-8")
    assert 'value="0,00"' in pagina
    assert "linha-sem-custo" not in pagina.split("Kilowatt Case", 1)[0].rsplit("<tr", 1)[-1]

    resp = client.post(
        "/conta/posicoes/Kilowatt Case/custo",
        data={"cost": "0", "csrf_token": token},
        headers={"Accept": "application/json"},
    )
    assert resp.status_code == 200
    dados = resp.get_json()
    assert dados["ok"] is True
    assert dados["has_cost"] is True
    assert dados["empate_fmt"] is None

    resumo = account.resumo_na_conta("76561198000000000", "Kilowatt Case")
    assert resumo is not None
    assert resumo["sem_valor"] == 0
    assert resumo["lotes"][0]["pago_fmt"] == "R$ 0,00"
    assert resumo["lotes"][0]["empate_fmt"] is None
    assert resumo["lucro"] is not None
    assert resumo["lucro"]["tipo"] == "lucro"
    assert resumo["lucro"]["pct_fmt"] == ""

    pagina_item = client.get("/item/Kilowatt%20Case").data.decode("utf-8")
    assert "pagou <strong>R$ 0,00</strong> cada" in pagina_item
    assert "()" not in pagina_item


def test_conta_js_limpar_custo_e_meta_multiquantidade():
    from pathlib import Path
    from lodout.public_site import account
    js = (Path(account.__file__).parent / "static" / "conta.js").read_text(encoding="utf-8")
    assert "if (!limpar && valor)" in js
    assert 'tr.getAttribute("data-qtd")' in js
    assert "(pnl / custo) * 100 >= meta" in js






def test_nome_desconhecido_avisa_e_sugere(client, monkeypatch, tmp_path):
    """Auditoria 29/11: nome digitado errado entrava calado e ficava "sem
    preço". Agora avisa na hora e sugere o nome certo do catálogo."""
    from lodout.public_site import account, catalogo
    banco = tmp_path / "catalogo.db"
    banco.write_bytes(b"")
    monkeypatch.setattr(catalogo, "_caminho_banco", lambda: banco)
    monkeypatch.setattr(catalogo, "item", lambda nome: None)
    monkeypatch.setattr(catalogo, "_vocabulario",
                        lambda: frozenset({"awp", "asiimov", "dragon", "lore"}))
    monkeypatch.setattr(catalogo, "parecidos", lambda nome, limite=6: [
        {"nome": "AWP | Dragon Lore (Field-Tested)"},   # só "awp": não serve
        {"nome": "AWP | Asiimov (Battle-Scarred)"},
        {"nome": "AWP | Asiimov (Field-Tested)"}])
    _login(client, monkeypatch)
    token = _csrf_token(client)
    pagina = client.post("/conta/posicoes", data={
        "name": "AWP | Asimov (Field-Tested)", "cost": "1", "quantity": "1",
        "csrf_token": token}, follow_redirects=True).data.decode("utf-8")
    assert "não está no Mercado da Steam" in pagina
    # Palavra corrigida e mesmo desgaste.
    assert "Você quis dizer “AWP | Asiimov (Testada em Campo)”?" in pagina
    assert 'class="status status-info"' in pagina
    # Nome que existe no catálogo: confirmação normal, sem aviso.
    monkeypatch.setattr(catalogo, "item", lambda nome: {"nome": nome})
    pagina = client.post("/conta/posicoes", data={
        "name": "Caixa Z", "cost": "1", "quantity": "1", "csrf_token": token},
        follow_redirects=True).data.decode("utf-8")
    assert "Caixa Z entrou na sua lista." in pagina
    assert "não está no Mercado" not in pagina


def test_exportar_traz_todo_dado_guardado(client, monkeypatch):
    """Auditoria 29/11: a Privacidade promete "tudo o que guardamos", mas
    o webhook do Discord, os alertas enviados e o estado do inventário
    ficavam fora do .json."""
    from lodout.public_site import user_store, user_webhook
    _login(client, monkeypatch)
    steamid = "76561198000000000"
    user_webhook.set_webhook_url(steamid, "https://discord.com/api/webhooks/1/abc")
    user_store.save_user_json(steamid, "inventario_sync", {"ultima": 123})
    dados = client.get("/conta/exportar").get_json()
    outros = dados["outros_dados"]
    assert outros["webhook"] == {"url": "https://discord.com/api/webhooks/1/abc"}
    assert outros["inventario_sync"] == {"ultima": 123}
    assert "portfolio" not in outros   # já sai com nome próprio


def test_webhook_com_quebra_de_linha_no_fim_nao_passa():
    from lodout.public_site.discord_notify import url_valida
    assert url_valida("https://discord.com/api/webhooks/1/abc")
    assert not url_valida("https://discord.com/api/webhooks/1/abc\n")


def test_conta_e_favoritos_sem_a_idade_dos_precos(client, monkeypatch, tmp_path):
    """30/12 (pedido do usuário: "retira isso para mim"): substitui a auditoria
    de 29/11. Preço de outro dia segue dito no painel ("Último preço")."""
    import time as _t
    from lodout import scan_store
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Facas", [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 10.0}],
        path=p, now=_t.time() - 30 * 3600)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    _login(client, monkeypatch)
    token = _csrf_token(client)
    client.post("/conta/posicoes", data={"name": "AK-47 | Redline (Field-Tested)",
                "cost": "5", "quantity": "1", "csrf_token": token})
    conta = client.get("/conta").data.decode("utf-8")
    assert "Vale hoje" in conta and "Preços coletados" not in conta
    assert "próximo login" not in conta and "Buscar inventário agora" in conta
    fav = client.get("/conta/favoritos").data.decode("utf-8")
    assert "Preços coletados" not in fav


# ── tela de entrada (13/12, pedido do usuário) ───────────────

def test_entrar_mostra_o_que_a_conta_libera_e_a_seguranca(client):
    """Antes, /conta e o "Entrar com Steam" iam direto para a Steam. A tela
    de entrada diz o que a conta libera e a frase de segurança, e o botão
    leva ao /login de sempre."""
    resp = client.get("/entrar")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    for trecho in ("Inventário acompanhado", "Favoritos e alertas", "Histórico",
                   "nunca digita sua senha aqui", "SteamID64"):
        assert trecho in html
    assert 'class="botao-primario entrar-botao" href="/login"' in html
    assert "CS2" not in html
    # O botão do topo aponta para a tela, não direto para a Steam.
    assert 'class="conta-link-entrar" href="/entrar" aria-current="page"' in html


def test_entrar_logado_vai_direto_para_a_conta(client, monkeypatch):
    _login(client, monkeypatch)
    resp = client.get("/entrar")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/conta")


def test_entrar_em_ingles(client):
    client.set_cookie("pref_idioma", "en")
    html = client.get("/entrar").data.decode("utf-8")
    assert 'lang="en"' in html
    assert "you never type your password here" in html


def test_minha_conta_vira_link_no_faq_e_na_privacidade(client):
    for url in ("/faq", "/privacidade"):
        html = client.get(url).data.decode("utf-8")
        assert '<a href="/conta">Minha conta</a>' in html, url
