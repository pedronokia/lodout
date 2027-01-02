"""Coleta mais resistente (24/12, pedido do usuário): volta antecipada da
fonte principal, recuperação dos itens que faltaram, /status honesto, aviso
de coleta parcial e a reserva por item (desligada por padrão)."""
from __future__ import annotations

import json
import time

import pytest

from lodout import _paths, fonte_csmarket as fc, fonte_skinstrack as fs, scan_engine, scan_store
from lodout.public_site import backtest_diario, reserva, server, worker

DIA = 86400


@pytest.fixture
def dados(tmp_path, monkeypatch):
    monkeypatch.setattr(_paths, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scan_store, "_DEFAULT_PATH", tmp_path / "scanner_last.json")
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "ciclos.json")
    monkeypatch.setenv("LODOUT_CSMARKET_KEY", "x")
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    monkeypatch.setattr(fc.time, "sleep", lambda s: None)
    monkeypatch.setattr(fs, "cotacao_ptax", lambda agora=None: 5.0)
    fc._CONTEXTO.clear()
    reserva.limpar_cache()
    yield tmp_path
    fc._CONTEXTO.clear()
    reserva.limpar_cache()


def _lst(agora, ts=None, disponivel=True, **kw):
    return {"disponivel": disponivel, "ask": 2.0, "bid": 1.5, "anuncios": 50,
            "encomendas": 600, "vendas_24h": 30, "mediana": 2.0,
            "ts": agora if ts is None else ts, "busca_ts": agora, **kw}


# ── Volta antecipada ─────────────────────────────────────────────────

def _parada(agora, n=30):
    fc.gravar_livro_do_dia({f"I{i}": _lst(agora - 5 * DIA, anuncios=100 + i)
                            for i in range(n)}, agora - 5 * DIA)
    fc._gravar_json(fc._arq_estado(), {"fonte_parada": {"desde": 1.0, "detectado_em": 2.0}})


@pytest.mark.parametrize("frescas,voltou", [(5, True), (3, True), (2, False), (0, False)])
def test_sondar_volta_pede_a_maioria_fresca(dados, monkeypatch, frescas, voltou):
    agora = time.time()
    _parada(agora)
    pedidos = []

    def busca(nome):
        pedidos.append(nome)
        return 200, _lst(agora, disponivel=len(pedidos) <= frescas)
    monkeypatch.setattr(fc, "buscar_listagem", busca)
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    assert fc.sondar_volta(agora) is voltou
    assert len(pedidos) == 5 == len(set(pedidos))
    assert (fc.fonte_parada() is None) is voltou
    # Aproveita só o que veio fresco, e só quando a fonte voltou.
    assert len(fc._carregar_listagens()) == (frescas if voltou else 0)
    if not voltou:
        assert fc.fonte_parada()["ultima_sonda"] == agora


def test_sondar_volta_nao_gasta_a_toa(dados, monkeypatch):
    monkeypatch.setattr(fc, "buscar_listagem",
                        lambda n: (_ for _ in ()).throw(AssertionError("consultou")))
    agora = time.time()
    assert fc.sondar_volta(agora) is False  # fonte não está parada
    _parada(agora)
    monkeypatch.setattr(fc, "creditos_restantes", lambda: fc._RESERVA + 10)
    assert fc.sondar_volta(agora) is False  # sem crédito para o ciclo


def _relogio(monkeypatch):
    t = {"t": 0.0}
    monkeypatch.setattr(worker.time, "time", lambda: t["t"])
    monkeypatch.setattr(worker, "_esperar",
                        lambda s, permitido=True: t.update(t=t["t"] + s))
    monkeypatch.setattr(worker, "rodada_faltantes", lambda: [])
    return t


def test_worker_coleta_assim_que_a_fonte_volta(dados, monkeypatch):
    """Antes a reserva valia 24 h mesmo com a fonte de volta em 6 h."""
    t = _relogio(monkeypatch)
    respostas = iter([False, True])
    rodadas = []
    monkeypatch.setattr(worker, "_fonte_voltou", lambda: next(respostas))
    monkeypatch.setattr(worker, "rodada_top", lambda: rodadas.append(t["t"]))
    worker._dormir_com_rodadas_top(24 * 3600)
    assert t["t"] == 12 * 3600 and rodadas == [6 * 3600]


def test_worker_segue_o_horario_normal_com_a_fonte_ok(dados, monkeypatch):
    t = _relogio(monkeypatch)
    monkeypatch.setattr(worker, "rodada_top", lambda: [])
    monkeypatch.setattr(fc, "sondar_volta",
                        lambda: (_ for _ in ()).throw(AssertionError("sondou")))
    worker._dormir_com_rodadas_top(24 * 3600)
    assert t["t"] == 24 * 3600


def test_falha_na_sondagem_nao_derruba_o_worker(dados, monkeypatch):
    fc._gravar_json(fc._arq_estado(), {"fonte_parada": {"desde": 1.0}})
    monkeypatch.setattr(fc, "sondar_volta", lambda: 1 / 0)
    assert worker._fonte_voltou() is False


# ── Coleta que não fechou completa (01/01/2027) ──────────────────────

def _parcial(agora, *, do_dia=13, antes=()):
    for h in (*antes, 6):
        scan_store.registrar_ciclo(40, 5.0, alvos=40, now=agora - h * 3600, extras={
            "do_dia": do_dia, "reserva": False})
    fc._gravar_json(fc._arq_listagens(), {
        f"I{i}": _lst(agora - 6 * 3600, ts=agora - 30 * 3600) for i in range(40)})
    scan_store.save_last_scan("Todas", _scan(
        agora, **{f"I{i}": (50, {}) for i in range(40)}), now=agora - 6 * 3600)


def _preparar_refazer(monkeypatch, agora, frescas):
    pedidos = []

    def busca(nome):
        pedidos.append(nome)
        return 200, _lst(agora, ts=agora - (3600 if len(pedidos) <= frescas else 30 * 3600))
    monkeypatch.setattr(fc, "buscar_listagem", busca)
    monkeypatch.setattr(worker.precos_lojas, "sobra_do_mes", lambda: 5000)
    return pedidos


@pytest.mark.parametrize("frescas,refaz", [(5, True), (3, True), (2, False), (0, False)])
def test_coleta_parcial_e_refeita_quando_a_fonte_solta_dado(dados, monkeypatch, frescas, refaz):
    """28/12: 13 itens do dia às 12h25, 240 saíram à tarde e ninguém olhou."""
    agora = time.time()
    _parcial(agora)
    pedidos = _preparar_refazer(monkeypatch, agora, frescas)
    assert worker._vale_refazer() is refaz
    assert len(pedidos) == 5 == len(set(pedidos))


def test_refazer_para_a_espera_do_worker(dados, monkeypatch):
    t = _relogio(monkeypatch)
    monkeypatch.setattr(worker, "rodada_top", lambda: [])
    respostas = iter([False, True])
    monkeypatch.setattr(worker, "_vale_refazer", lambda: next(respostas))
    worker._dormir_com_rodadas_top(24 * 3600)
    assert t["t"] == 12 * 3600


def _sobe_de_novo(monkeypatch, *, coleta_ha_h, espera_h, passo_ha_h=None):
    """Horas, contadas da subida, em que o worker fez cada passo."""
    agora = 1_798_848_000.0
    t = _relogio(monkeypatch)
    t["t"] = agora
    scan_store.registrar_ciclo(40, 5.0, alvos=40, now=agora - coleta_ha_h * 3600)
    if passo_ha_h is not None:
        fc._gravar_json(worker._arq_passo(), {"ts": agora - passo_ha_h * 3600})
    passos = []
    monkeypatch.setattr(worker, "_vale_refazer", lambda: False)
    monkeypatch.setattr(worker, "rodada_top",
                        lambda: passos.append(round((t["t"] - agora) / 3600, 2)))
    worker._dormir_com_rodadas_top(espera_h * 3600)
    assert t["t"] == agora + espera_h * 3600, "a próxima coleta não pode mudar de hora"
    return passos


def test_reiniciar_nao_zera_a_contagem_do_teste(dados, monkeypatch):
    """01/01/2027: 4 subidas depois da coleta parcial e nenhum teste no dia."""
    assert _sobe_de_novo(monkeypatch, coleta_ha_h=4, espera_h=20) == [2, 8, 14]


def test_passo_atrasado_sai_logo_mas_nao_na_hora_da_subida(dados, monkeypatch):
    assert _sobe_de_novo(monkeypatch, coleta_ha_h=8, espera_h=16)[0] == 0.08


def test_passo_que_acabou_de_rodar_nao_se_repete(dados, monkeypatch):
    """Se o passo derrubar o worker, a subida seguinte não repete em seguida."""
    assert _sobe_de_novo(monkeypatch, coleta_ha_h=8, espera_h=16, passo_ha_h=0.1)[0] == 5.9


@pytest.mark.parametrize("ruim", ["{", "[]", '{"ts": "x"}', '{"ts": 9e12}'])
def test_hora_do_passo_ilegivel_volta_ao_de_antes(dados, monkeypatch, ruim):
    worker._arq_passo().write_text(ruim)
    assert worker._ate_o_primeiro_passo(6 * 3600) == 6 * 3600


@pytest.mark.parametrize("caso", ["completa", "ja_refeita", "sem_sobra", "parada"])
def test_refazer_nao_gasta_a_toa(dados, monkeypatch, caso):
    agora = time.time()
    _parcial(agora, do_dia=40 if caso == "completa" else 13,
             antes=(13,) if caso == "ja_refeita" else ())
    pedidos = _preparar_refazer(monkeypatch, agora, 5)
    if caso == "sem_sobra":
        monkeypatch.setattr(worker.precos_lojas, "sobra_do_mes", lambda: 10)
    if caso == "parada":
        fc._gravar_json(fc._arq_estado(), {"fonte_parada": {"desde": 1.0}})
    assert worker._vale_refazer() is False and not pedidos


def test_falha_ao_ver_se_refaz_nao_derruba_o_worker(dados, monkeypatch):
    agora = time.time()
    _parcial(agora)
    monkeypatch.setattr(worker.precos_lojas, "sobra_do_mes", lambda: 1 / 0)
    assert worker._vale_refazer() is False


@pytest.mark.parametrize("horas,ok,vale", [(7, False, True), (2, False, False), (7, True, False)])
def test_segunda_fonte_que_falhou_e_tentada_de_novo(dados, monkeypatch, horas, ok, vale):
    from lodout import fonte_steamdata as sd
    monkeypatch.setenv("LODOUT_RESERVA_STEAMDATA", "1")
    monkeypatch.setenv("LODOUT_STEAMDATA_KEY", "x")
    agora = 1_800_000_000.0  # 15/01/2027: dentro da cota repartida do mês
    t = agora - horas * 3600
    sd._gravar(sd._arq_estado(), {"mes": "2027-01", "chamadas": 3, "ultima_tentativa": t,
                                  "ultimo_ok": t if ok else t - DIA})
    assert sd.vale_tentar_de_novo(agora) is vale
    sd._gravar(sd._arq_estado(), {"mes": "2027-01", "chamadas": sd.LIMITE_MES, "ultima_tentativa": t})
    assert sd.vale_tentar_de_novo(agora) is False  # sem cota


# ── Itens que faltaram ───────────────────────────────────────────────

def _scan(agora, **por_item):
    return [{"name": n, "score": s, "category": "Rifles", "price": 1.0,
             "coletado_em": agora - DIA, "fonte": "csmarket", **extra}
            for n, (s, extra) in por_item.items()]


def test_rodada_faltantes_busca_so_quem_faltou(dados, monkeypatch):
    agora = time.time()
    velho = {"mantido_do_ciclo_anterior": True}
    scan_store.save_last_scan("Todas", _scan(
        agora, Novo=(90, {}), Volta=(50, velho), Segue=(60, velho),
        Fora=(70, {**velho, "fora_da_fonte": True})), now=agora - 3600)
    pedidos = []

    def busca(nome):
        pedidos.append(nome)
        return 200, _lst(agora, disponivel=nome == "Volta")
    monkeypatch.setattr(fc, "buscar_listagem", busca)
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    monkeypatch.setattr(worker.precos_lojas, "_conta", lambda: (1000, 5))
    assert worker.rodada_faltantes() == [] and pedidos == []  # sem sobra no mês
    monkeypatch.setattr(worker.precos_lojas, "_conta", lambda: (5000, 5))
    vistos = {}

    def varre(cats, **kw):
        vistos.update(cats=cats, fonte=kw["fonte"])
        return [{"name": "Volta", "score": 55, "price": 2.0, "fonte": "csmarket"}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", varre)
    assert [r["name"] for r in worker.rodada_faltantes()] == ["Volta"]
    assert pedidos == ["Segue", "Volta"]  # maiores notas primeiro
    assert vistos == {"cats": {"Rifles": ["Volta"]}, "fonte": "csmarket"}
    scan = scan_store.load_last_scan()
    por = {r["name"]: r for r in scan["results"]}
    assert list(por) == ["Novo", "Volta", "Segue", "Fora"]  # ordem guardada
    assert por["Volta"]["score"] == 55 and "mantido_do_ciclo_anterior" not in por["Volta"]
    assert por["Segue"]["mantido_do_ciclo_anterior"] and por["Novo"]["score"] == 90
    assert abs(scan["ts"] - (agora - 3600)) < 1  # hora da coleta não muda
    # Itens que faltam não provam que a fonte parou.
    assert fc.fonte_parada() is None


def test_rodada_faltantes_nao_roda_na_reserva_nem_sem_faltantes(dados, monkeypatch):
    agora = time.time()
    monkeypatch.setattr(fc, "preparar", lambda *a, **k: 1 / 0)
    scan_store.save_last_scan("Todas", _scan(agora, A=(90, {})))
    assert worker.rodada_faltantes() == []
    scan_store.save_last_scan("Todas", _scan(agora, A=(90, {"mantido_do_ciclo_anterior": True})))
    scan_store.registrar_ciclo(1, 1.0, alvos=2, extras={"reserva": True})
    assert worker.rodada_faltantes() == []


# ── /status e aviso ──────────────────────────────────────────────────

def test_resultado_do_ciclo():
    r = scan_store.resultado_do_ciclo
    assert r({"sucesso": True, "itens": 280, "alvos": 288}) == "ok"
    assert r({"sucesso": True, "itens": 205, "alvos": 288}) == "parcial"
    assert r({"sucesso": True, "itens": 288, "alvos": 288, "reserva": True}) == "reserva"
    assert r({"sucesso": False, "itens": 0, "alvos": 288}) == "falha"
    assert r({"sucesso": True, "itens": 100}) == "ok"  # ciclo antigo, sem alvos
    assert r(None) == "falha"
    # 16/12: 265 itens "novos", todos com o dado da fonte de ontem.
    assert r({"sucesso": True, "itens": 280, "alvos": 288, "do_dia": 0}) == "parcial"
    assert r({"sucesso": True, "itens": 280, "alvos": 288, "do_dia": 275}) == "ok"
    assert r({"sucesso": True, "itens": 280, "alvos": 288, "do_dia": None}) == "ok"


def test_do_dia_olha_a_hora_da_fonte(dados):
    agora = time.time()
    ctx = {"listagens": {"A": _lst(agora), "Ontem": _lst(agora, ts=agora - 22.4 * 3600),
                         "Sem": _lst(agora, disponivel=False)}}
    assert fc.do_dia(ctx, ["A", "Ontem", "Sem", "Fora"], agora) == 1
    assert fc.do_dia(None, ["A"], agora) == 0


def test_status_separa_reserva_e_parcial_de_sucesso(dados):
    for itens, extras in ((288, {}), (288, {"reserva": True}), (205, {}), (0, {})):
        scan_store.registrar_ciclo(itens, 1.0, alvos=288, extras=extras)
    cli = server.create_app().test_client()
    body = cli.get("/status").data.decode()
    faixa = body.split('class="saude-ciclos"', 1)[1].split("</div>", 1)[0]
    assert faixa.count("saude-ciclo-ok") == 1
    assert faixa.count("saude-ciclo-parcial") == 2
    assert faixa.count("saude-ciclo-falha") == 1
    assert "1 de 4 coletas completas" in body
    assert "Sem a fila de encomendas</span>" in body and "Parcial</span>" in body
    cli.set_cookie("pref_idioma", "en")
    en = cli.get("/status").data.decode()
    assert "No buy order queue</span>" in en and "Partial</span>" in en


def test_aviso_de_coleta_parcial_diz_quantos_itens_voltaram(dados):
    """24/12: o aviso sumia quando a nova busca recuperava os itens. 31/12
    (pedido do usuário): o estado é um só em todas as páginas, a coleta segue
    parcial como na tabela do /status, e o aviso conta os que voltaram."""
    agora = time.time()
    velho = {"mantido_do_ciclo_anterior": True}
    itens = {f"I{i}": (50, velho if i < 5 else {}) for i in range(20)}
    scan_store.save_last_scan("Todas", _scan(agora, **itens))
    scan_store.registrar_ciclo(15, 1.0, alvos=20, mantidos=5, extras={"reserva": False})
    assert reserva.estado()["resultado"] == "parcial"
    cli = server.create_app().test_client()
    corpo = cli.get("/").data.decode()
    # 31/12, depois (pedido dele): uma linha com o selo; a conta abre no toque.
    assert "Coleta parcial hoje</span>" in corpo and "15 de 20 com dado novo" in corpo
    assert "ganharam preço novo" not in corpo

    itens["I0"] = itens["I1"] = itens["I2"] = (50, {})
    scan_store.save_last_scan("Todas", _scan(agora, **itens))
    reserva.limpar_cache()
    assert reserva.estado()["recuperados"] == 3
    corpo = cli.get("/").data.decode()
    assert "Coleta parcial hoje</span>" in corpo
    assert "Depois da coleta, 3 itens ganharam preço novo." in corpo


def _cena(**ciclo):
    agora = time.time()
    scan_store.save_last_scan("Todas", _scan(agora, **{f"I{i}": (50, {}) for i in range(20)}))
    base = dict(itens=288, alvos=288, mantidos=0)
    base.update(ciclo)
    scan_store.registrar_ciclo(base["itens"], 1.0, alvos=base["alvos"], mantidos=base["mantidos"],
                               extras=base.get("extras"))
    reserva.limpar_cache()
    cli = server.create_app().test_client()
    return {u: cli.get(u).data.decode() for u in ("/", "/ranking", "/status")}, cli


def _topo(html):
    return html.split('class="status-hero-estado">', 1)[1].split("</h2>", 1)[0]


def test_estado_unico_na_coleta_completada_pela_reserva(dados):
    """31/12: a coleta de 30/12 (0 de 288 da fonte principal, 273 completados)
    aparecia como "Tudo funcionando", "Coleta completa" e "Parcial" juntas."""
    pag, cli = _cena(itens=273, mantidos=1, extras={"do_dia": 0, "completados_por_item": 273})
    st = pag["/status"]
    assert _topo(st) == "Coleta parcial" and "Tudo funcionando" not in st
    assert "Última coleta agora há pouco · parcial" in st and "Parcial</span>" in st
    assert "0 de 1 coletas completas" in st
    conta = "0 de 288 com dado novo · 273 completados pela reserva · 1 com o preço de antes · 14 sem preço"
    # 01/01/2027: preço do dia e a nota com todos os dados, venha da fonte que vier.
    regra = "A coleta é completa quando 90% dos itens ou mais têm o preço do dia e todos os dados da nota."
    for url, html in pag.items():
        assert " · completa" not in html, url
        assert conta in html and regra in html, url
        assert "Esses 273 itens completados não vieram da fonte principal." in html, url
    for url in ("/", "/ranking"):
        aviso = pag[url].split('<div class="aviso-reserva', 1)[1].split("</div>", 1)[0]
        a_vista, no_toque = aviso.split("</summary>", 1)
        assert "Coleta parcial hoje" in a_vista and "288" not in a_vista, url
        assert conta in no_toque, url
        assert "rodape-frescor-parcial" in pag[url], url
    cli.set_cookie("pref_idioma", "en")
    en = cli.get("/status").data.decode()
    assert _topo(en) == "Partial collection" and "· partial" in en
    assert "Those 273 filled-in items did not come from the main source." in en
    assert "Partial collection today" in cli.get("/ranking").data.decode()


def test_estado_unico_nas_outras_situacoes(dados):
    pag, _ = _cena(extras={"do_dia": 288})
    assert _topo(pag["/status"]) == "Tudo funcionando"
    assert " · completa" in pag["/status"] and "1 de 1 coletas completas" in pag["/status"]
    assert all("aviso-reserva" not in pag[u] for u in ("/", "/ranking"))
    assert all("rodape-frescor-parcial" not in h for h in pag.values())
    # Tentativa sem preço novo: os dados do site seguem os da coleta completa.
    scan_store.registrar_ciclo(0, 1.0, alvos=288)
    reserva.limpar_cache()
    st = server.create_app().test_client().get("/status").data.decode()
    assert _topo(st) == "Última tentativa sem preços novos"
    assert " · completa" in st and "não trouxe preços novos." in st
    assert not reserva.ativa()
    pag, _ = _cena(itens=275, mantidos=7, extras={"reserva": True})
    assert _topo(pag["/status"]) == "Coleta sem a fila de encomendas"
    for html in pag.values():
        assert "275 de 288 com preço da reserva · 7 com o preço de antes · 6 sem preço" in html
        assert "Os preços vieram da reserva, e não da fonte principal." in html


def test_sem_historico_nao_afirma_coleta_completa(dados):
    scan_store.save_last_scan("Todas", _scan(time.time(), A=(50, {})))
    reserva.limpar_cache()
    assert reserva.estado() is None
    st = server.create_app().test_client().get("/status").data.decode()
    assert " · completa" not in st and "Última coleta agora há pouco" in st
    assert _topo(st) == "Sem histórico de coletas"


# ── Reserva por item (desligada) ─────────────────────────────────────

def _sk(agora, *nomes, cambio=6.0):
    return {"ts": agora, "cambio": cambio, "fator_encomenda": 1.1, "itens": {
        n: {"usd": 3.0, "encomenda_usd": 2.0, "anuncios": 77, "atualizado": agora} for n in nomes}}


def test_reserva_por_item_desligada_por_padrao(monkeypatch):
    monkeypatch.delenv("LODOUT_RESERVA_POR_ITEM", raising=False)
    assert fc.reserva_por_item_ligada() is False


def test_fila_guardada_vale_ate_21_dias(dados):
    """Era 3 dias até 01/01/2027; medido: com 21, o ponto da nota muda em 2,2%."""
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - 22 * DIA, encomendas=1), "Velho": _lst(agora - 22 * DIA)},
                           agora - 22 * DIA)
    fc.gravar_livro_do_dia({"A": _lst(agora - 2 * DIA, encomendas=222),
                            "Sem": _lst(agora - 2 * DIA, disponivel=False)}, agora - 2 * DIA)
    # Buscado ontem, mas o dado da fonte tem 22 dias: não vale.
    fc.gravar_livro_do_dia({"Parado": _lst(agora - DIA, ts=agora - 22 * DIA)}, agora - DIA)
    filas = fc.filas_guardadas(agora)
    assert set(filas) == {"A"} and filas["A"][1] == 222


def test_vendas_media_conta_dia_sem_venda(dados):
    agora = time.time()
    dia = lambda n: time.strftime("%Y-%m-%d", time.gmtime(agora - n * DIA))
    fc.gravar_vendas("A", [(dia(6), 2.0, 70), (dia(1), 2.0, 7), (dia(20), 2.0, 9999)], agora)
    assert fc.vendas_media("A", agora) == 11.0
    fc.gravar_vendas("Velho", [(dia(30), 2.0, 5)], agora)
    assert fc.vendas_media("Velho", agora) is None and fc.vendas_media("Nada", agora) is None


def test_completar_so_o_item_sem_listagem_fresca(dados):
    agora = time.time()
    fc.gravar_livro_do_dia({n: _lst(agora - DIA, encomendas=400) for n in ("Fresco", "Falta", "Antigo")},
                           agora - DIA)
    fresca = _lst(agora)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={
        "Fresco": fresca, "Falta": _lst(agora, disponivel=False),
        "Antigo": _lst(agora, ts=agora - 50 * 3600)})
    n = fc.completar_com_reserva(_sk(agora, "Fresco", "Falta", "Antigo", "SemFila"),
                                 ["Fresco", "Falta", "Antigo", "SemFila"], agora)
    lst = fc._CONTEXTO["listagens"]
    assert n == 2 and lst["Fresco"] == fresca and "SemFila" not in lst
    falta = lst["Falta"]
    assert falta["encomendas"] == 400 and falta["anuncios"] == 77
    # Mesmo valor em reais da outra fonte: 3 x 6,0 = 18; encomenda 2 x 6 x 1,1.
    page, over = fc.pagina_e_overview("Falta")
    assert over["lowest"] == 18.0 and page["order_book"]["best_bid"] == 13.2
    assert abs(page["fila_guardada_ts"] - (agora - DIA)) < 1
    # Não suja os arquivos: amanhã a fila guardada continua com a data dela.
    assert fc._carregar_listagens() == {}
    assert set(fc.filas_guardadas(agora)) == {"Fresco", "Falta", "Antigo"}
    assert "fila_guardada_ts" not in (fc.pagina_e_overview("Fresco")[0])


@pytest.mark.parametrize("horas", [2, 23, 25, 35, 37, 60])
def test_todo_item_ou_e_util_ou_e_completado(dados, horas):
    """26/12: com dado de 25 h, a listagem não servia ao ciclo nem era
    completada, e a coleta caiu na reserva sem a fila de encomendas."""
    agora = time.time()
    lst = _lst(agora - DIA, ts=agora - horas * 3600, encomendas=400)
    fc.gravar_livro_do_dia({"A": lst}, agora - DIA)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={"A": lst})
    n = fc.completar_com_reserva(_sk(agora, "A"), ["A"], agora)
    assert n == (1 if horas >= 24 else 0)
    assert fc.uteis_no_ciclo(fc._CONTEXTO, ["A"], agora) == 1


def test_fonte_toda_parada_ainda_monta_o_contexto(dados):
    agora = time.time()
    fc.gravar_livro_do_dia({"A": _lst(agora - DIA)}, agora - DIA)
    assert fc.completar_com_reserva(_sk(agora, "A"), ["A"], agora) == 1
    assert fc._CONTEXTO["cambio"] == 6.0 and fc.disponiveis(fc._CONTEXTO, ["A"]) == 1
    r = scan_engine.scan_item("A", category="Rifles", fonte="csmarket")
    assert r and r["fila_guardada_ts"] and r["price"] == 18.0


@pytest.mark.parametrize("ligada", [True, False])
def test_worker_so_usa_a_reserva_por_item_ligada(dados, monkeypatch, ligada):
    agora = time.time()
    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "x")
    monkeypatch.setenv("LODOUT_RESERVA_POR_ITEM", "1" if ligada else "0")
    fc.gravar_livro_do_dia({n: _lst(agora - DIA) for n in "AB"}, agora - DIA)
    monkeypatch.setattr(worker.fonte_skinstrack, "preparar", lambda: _sk(agora, "A", "B"))
    monkeypatch.setattr(worker.fonte_skinstrack, "atualizar_catalogo", lambda i, t: None)
    monkeypatch.setattr(fc, "preparar", lambda nomes: fc._CONTEXTO.clear())
    monkeypatch.setattr(worker, "_precos_lojas", lambda ordem: None)
    monkeypatch.setattr(worker, "_verificar_arquivos_do_jogo", lambda: None)
    monkeypatch.setattr(worker, "_com_containers_novos", lambda c: c)
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: dados / "s.json")
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot", lambda snap: None)
    monkeypatch.setattr(worker.expansao_skinstrack, "avaliar_expansao", lambda ja: [])
    usada = {}
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", lambda cats, **kw: usada.update(
        fonte=kw["fonte"]) or [{"name": "A", "score": 70, "fonte": kw["fonte"]},
                               {"name": "B", "score": 60, "fonte": kw["fonte"]}])
    worker.run_once({"Rifles": ["A", "B"]})
    ciclo = scan_store.load_historico_ciclos()[-1]
    assert usada["fonte"] == ("csmarket" if ligada else "skinstrack")
    assert ciclo["reserva"] is (not ligada)
    assert ciclo["completados_por_item"] == (2 if ligada else 0)
    # Régua própria no teste "para a frente", sem se misturar com a normal.
    assert len(fc.tempos_de_reserva(por_item=True)) == (1 if ligada else 0)
    assert len(fc.tempos_de_reserva()) == (0 if ligada else 1)


def test_regua_por_item_no_para_frente(dados):
    fc.registrar_reserva(1000.0)
    fc.registrar_reserva(90000.0, por_item=True)
    assert fc.tempos_de_reserva() == [1000.0]
    assert fc.tempos_de_reserva(por_item=True) == [90000.0]
    regua = lambda ts: backtest_diario._regua_da_foto(ts, "2026-12-20", [1000.0], [90000.0])
    assert regua(90010.0) == "reserva_por_item"
    assert regua(1010.0) == "reserva_sem_livro"
    assert regua(500000.0) == backtest_diario._regua("2026-12-20")
    assert server._sem_nome_de_fonte({"reserva_por_item": 1}) == {"dias_fila_guardada": 1}


def test_item_com_fila_guardada_nao_diz_nas_ultimas_24h():
    item = {"volume": 30, "supply": 50}
    fila = {"pedidos": 400}
    assert "Na última leitura:" in server._negociacao_do_dia(item, fila)["texto"]
    assert server._negociacao_do_dia({**item, "fila_guardada_ts": 1.0}, fila) is None
    assert "fila_guardada_ts" not in server._item_para_api({"fila_guardada_ts": 1.0, "name": "A"})


# ── Dia parcial seguido de fonte parada (24/12) ──────────────────────

def test_listagem_de_ontem_nao_segura_a_reserva(dados, monkeypatch):
    """24/12: 205 de 288 listagens de ontem contavam como utilizáveis e a
    reserva não entrava, com a fonte parada."""
    agora = time.time()
    ontem = {n: _lst(agora - 27.8 * 3600) for n in ("A", "B", "C")}
    ctx = {"ts": agora, "cambio": 5.0, "listagens": ontem}
    assert fc.disponiveis(ctx, list(ontem)) == 3
    assert fc.uteis_no_ciclo(ctx, list(ontem), agora) == 0
    hoje = {"listagens": {n: _lst(agora - 21 * 3600) for n in ("A", "B")}}
    assert fc.uteis_no_ciclo(hoje, ["A", "B", "C"], agora) == 2

    monkeypatch.setenv("LODOUT_SKINSTRACK_KEY", "x")
    monkeypatch.setattr(fs, "preparar", lambda: {"itens": {"A": {}}, "ts": agora})
    monkeypatch.setattr(fs, "atualizar_catalogo", lambda i, t: None)
    monkeypatch.setattr(fc, "preparar", lambda nomes: ctx)
    for nome in ("_precos_lojas", "_catalogo_csgotrader", "_cotacoes"):
        monkeypatch.setattr(worker, nome, lambda *a: None)
    monkeypatch.setattr(worker.fonte_csgotrader, "precos_recentes", lambda: {})
    fontes = []
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda c, **k: fontes.append(k["fonte"]) or [])
    worker.run_once({"Rifles": ["A", "B", "C"]})
    assert fontes == ["skinstrack"]


@pytest.mark.parametrize("fonte,modulo", [("csmarket", fc), ("skinstrack", fs)])
def test_faltantes_no_comeco_da_fila_nao_encerram_a_coleta(monkeypatch, fonte, modulo):
    n = scan_engine._ABORTA_SEM_NADA + 3
    nomes = [f"Falta {i}" for i in range(n)] + ["Tem"]
    monkeypatch.setattr(modulo, "pagina_e_overview",
                        lambda nome: ({"x": 1}, {}) if nome == "Tem" else (None, None))
    monkeypatch.setattr(scan_engine, "scan_item",
                        lambda name, **k: {"name": name, "score": 1} if name == "Tem" else None)
    rel = {}
    res = scan_engine.run_full_scan({"Rifles": nomes}, relatorio=rel, falhas=[], fonte=fonte)
    assert [r["name"] for r in res] == ["Tem"] and rel["abortado"] is False


# ── `available: false` é idade, não falta de anúncio (24/12) ─────────

H = 3600


@pytest.mark.parametrize("horas,disponivel,anuncios,vale", [
    (1, True, 50, True),      # normal
    (1, False, 50, False),    # marcado com dado novo: sem anúncio de verdade
    (7, False, 50, True),     # só atrasado
    (23, False, 50, True),
    (25, False, 50, False),   # velho demais para o ciclo
    (7, False, 0, False),     # atrasado e sem anúncio nenhum
])
def test_vale_a_hora_do_dado_e_nao_a_marca_da_fonte(dados, horas, disponivel, anuncios, vale):
    agora = time.time()
    lst = _lst(agora, ts=agora - horas * H, disponivel=disponivel, anuncios=anuncios)
    fc._CONTEXTO.update(ts=agora, cambio=5.0, listagens={"A": lst})
    page, overview = fc.pagina_e_overview("A")
    assert (page is not None) is vale
    assert fc.uteis_no_ciclo(fc._CONTEXTO, ["A"], agora) == int(vale)
    if vale:
        # A página do item diz a hora do dado, não a da busca.
        assert page["coletado_em"] == agora - horas * H
        assert page["order_book"]["buy_count"] == 600 and overview["volume"] == 30


def test_ciclo_com_fonte_atrasada_consulta_todos(dados, monkeypatch):
    agora = time.time()
    nomes = [f"I{i}" for i in range(40)]
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    monkeypatch.setattr(fc, "buscar_vendas", lambda nome, inicio: (200, []))
    monkeypatch.setattr(fc, "buscar_listagem", lambda nome: (200, {
        k: v for k, v in _lst(agora, ts=agora - 15 * H, disponivel=False).items()
        if k != "busca_ts"}))
    ctx = fc.preparar(nomes, agora)
    assert fc.fonte_parada() is None
    assert fc.uteis_no_ciclo(ctx, nomes, agora) == 40


def test_itens_que_a_fonte_nao_traz_nao_fazem_ela_parecer_parada(dados, monkeypatch):
    # A fila do ciclo começa pelos que faltaram ontem.
    agora = time.time()
    raros = [f"Raro {i}" for i in range(8)]
    comuns = [f"I{i}" for i in range(52)]
    fc.gravar_livro_do_dia({n: _lst(agora - DIA, anuncios=100 + i)
                            for i, n in enumerate(comuns)}, agora - DIA)
    pedidos = []

    def busca(nome):
        pedidos.append(nome)
        velho = nome.startswith("Raro")
        return 200, _lst(agora, ts=agora - (9 * DIA if velho else H), disponivel=not velho)
    monkeypatch.setattr(fc, "buscar_listagem", busca)
    monkeypatch.setattr(fc, "buscar_vendas", lambda nome, inicio: (200, []))
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    ctx = fc.preparar(raros + comuns, agora)
    assert fc.fonte_parada() is None
    assert sorted(pedidos) == sorted(raros + comuns)
    assert fc.uteis_no_ciclo(ctx, raros + comuns, agora) == 52


# ── Faltantes depois de uma coleta de reserva (27/12) ────────────────

def test_faltante_depois_da_reserva_e_buscado_de_novo(dados):
    """26/12: 20 itens que a fonte traz ficaram como `fora_da_fonte` porque a
    coleta anterior tinha sido de reserva, e ninguém os buscou de novo."""
    agora = time.time()
    fc._gravar_json(fc._arq_listagens(), {
        "Atrasado": _lst(agora, ts=agora - 2 * DIA, disponivel=False),
        "Raro": _lst(agora, ts=agora - 30 * DIA, disponivel=False),
        "SemPreco": _lst(agora, ask=None)})
    anterior = {"ts": agora - DIA / 3, "results": [
        {"name": n, "score": 60, "category": "Rifles", "fonte": "skinstrack", **x}
        for n, x in (("Atrasado", {}), ("Raro", {"fonte_atrasada": True}),
                     ("SemPreco", {}), ("Desconhecido", {}))]}
    mantidos = worker._manter_do_ciclo_anterior(
        [], anterior, {"Atrasado", "Raro", "SemPreco", "Desconhecido"},
        agora=agora, fora_da_fonte="csmarket")
    por = {r["name"]: r for r in mantidos}
    # Continuam fora do Top 20 e do histórico: a nota é da outra régua.
    assert len(por) == 4 and all(r["fora_da_fonte"] for r in mantidos)
    assert [n for n, r in por.items() if r.get("fonte_atrasada")] == ["Atrasado"]
    assert [r["name"] for r in worker._faltantes({"results": mantidos})] == ["Atrasado"]


def test_aviso_do_item_atrasado_nao_fala_em_ultima_coleta_na_steam():
    raiz = worker.Path(worker.__file__).parent / "templates"
    assert "{% if item.fora_da_fonte and not item.fonte_atrasada %}" in (
        raiz / "item.html").read_text(encoding="utf-8")
    index = (raiz / "index.html").read_text(encoding="utf-8")
    assert index.count("{% if c.fora_da_fonte and not c.fonte_atrasada %}") == 3
    assert "{% if c.fora_da_fonte %}" not in index
    assert "fonte_atrasada" not in server._item_para_api({"fonte_atrasada": True})


def test_lojas_deixam_consultas_para_os_faltantes(dados, monkeypatch):
    pl = worker.precos_lojas
    monkeypatch.setattr(pl, "ligado", lambda: True)
    monkeypatch.setattr(pl, "_conta", lambda: (3906, 3))  # o saldo de 26/12
    gastos = []
    monkeypatch.setattr(pl, "_buscar_api", lambda n, c, a=None: (
        gastos.append(n), (200, (1.0, 5, a)))[1])
    res = pl.atualizar_pela_api([f"I{i}" for i in range(2000)])
    assert len(gastos) == res["consultas"] == 1706 - 180
    assert pl.orcamento(3906 - len(gastos), 3) == 180 == 3 * worker._FALTANTES_MAX


# ── Volta da fonte menos de 20 h depois da coleta (28/12) ────────────

@pytest.mark.parametrize("consulta_h,dado_h,busca", [
    (19, 35, True),    # 28/12: dado parado, guardado 19 h antes
    (19, 20, False),   # dado ainda útil: não paga de novo
    (2, 35, False),    # acabou de ser consultado (restart no meio)
    (21, 22, True),    # a regra de sempre
])
def test_ciclo_busca_de_novo_o_dado_parado(dados, monkeypatch, consulta_h, dado_h, busca):
    agora = time.time()
    nomes = [f"I{i}" for i in range(40)]
    velho = _lst(agora - consulta_h * 3600, ts=agora - dado_h * 3600)
    fc._gravar_json(fc._arq_listagens(), {n: velho for n in nomes})
    pedidos = []
    monkeypatch.setattr(fc, "buscar_listagem",
                        lambda n: (pedidos.append(n), (200, _lst(agora)))[1])
    monkeypatch.setattr(fc, "buscar_vendas", lambda *a, **k: (200, None))
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    ctx = fc.preparar(nomes, agora)
    assert len(pedidos) == (40 if busca else 0)
    if busca:
        assert fc.do_dia(ctx, nomes) == 40


def test_rodada_rapida_mantem_a_propria_janela(dados, monkeypatch):
    agora = time.time()
    fc._gravar_json(fc._arq_listagens(),
                    {"A": _lst(agora - 4 * 3600, ts=agora - 40 * 3600)})
    pedidos = []
    monkeypatch.setattr(fc, "buscar_listagem",
                        lambda n: (pedidos.append(n), (200, _lst(agora)))[1])
    monkeypatch.setattr(fc, "creditos_restantes", lambda: 5000)
    fc.preparar(["A"], agora, renovar_h=5.0, com_historico=False)
    assert pedidos == []


# ── Quantos itens a reserva completou, por coleta (31/12) ────────────

@pytest.mark.parametrize("ciclo, esperado", [
    # Números reais de 28, 29 e 30/12 e de uma coleta inteira pela reserva.
    (dict(itens=158, mantidos=116, do_dia=13, completados_por_item=145),
     dict(novos=13, completados=145, vespera=0, da_reserva=0, mantidos=116, sem_preco=14)),
    (dict(itens=263, mantidos=4, do_dia=168, completados_por_item=19),
     dict(novos=168, completados=19, vespera=76, da_reserva=0, mantidos=4, sem_preco=21)),
    (dict(itens=273, mantidos=1, do_dia=0, completados_por_item=273),
     dict(novos=0, completados=273, vespera=0, da_reserva=0, mantidos=1, sem_preco=14)),
    (dict(itens=275, mantidos=7, reserva=True),
     dict(novos=0, completados=0, vespera=0, da_reserva=275, mantidos=7, sem_preco=6)),
    (dict(itens=205, mantidos=77),
     dict(novos=205, completados=0, vespera=0, da_reserva=0, mantidos=77, sem_preco=6)),
])
def test_contas_do_ciclo_somam_os_itens_buscados(ciclo, esperado):
    k = scan_store.contas_do_ciclo({"alvos": 288, "sucesso": True, **ciclo})
    assert k == {"alvos": 288, **esperado}
    assert sum(v for n, v in k.items() if n != "alvos") == 288


def test_contas_do_ciclo_sem_total_nao_inventa():
    assert scan_store.contas_do_ciclo({"itens": 10, "sucesso": True}) is None
    assert scan_store.contas_do_ciclo(None) is None


def test_completados_ficam_guardados_depois_das_20_ultimas(dados):
    reserva.limpar_cache()
    for i, n in enumerate([19, 0, 273]):
        scan_store.registrar_ciclo(280, 1.0, now=1000.0 + i, alvos=288,
                                   extras={"completados_por_item": n})
    scan_store.registrar_ciclo(280, 1.0, now=1010.0, alvos=288,
                               extras={"completados_por_item": 0, "reserva": True})
    fc.registrar_completados(scan_store.load_historico_ciclos())
    esperado = [(1000.0, 19, 288), (1002.0, 273, 288)]
    assert fc.completados_por_coleta() == esperado
    for i in range(20):
        scan_store.registrar_ciclo(288, 1.0, now=2000.0 + i, alvos=288)
    fc.registrar_completados(scan_store.load_historico_ciclos())
    assert fc.completados_por_coleta() == esperado
    assert reserva.completados() == esperado


def test_status_mostra_a_quantidade_por_coleta(dados):
    scan_store.registrar_ciclo(263, 1.0, alvos=288, mantidos=4,
                               extras={"do_dia": 168, "completados_por_item": 19})
    cli = server.create_app().test_client()
    body = cli.get("/status").data.decode()
    assert ("168 de 288 com dado novo · 19 completados pela reserva · 76 com dado do dia "
            "anterior · 4 com o preço de antes · 21 sem preço") in body
    cli.set_cookie("pref_idioma", "en")
    assert "168 of 288 with new data · 19 filled in by the backup" in cli.get("/status").data.decode()
