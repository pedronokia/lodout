"""Preço das lojas parceiras no "Onde comprar" (07/12)."""
from __future__ import annotations

import time

import httpx
import pytest

from lodout import fonte_csmarket, precos_lojas, scan_store
from lodout.public_site import afiliados, catalogo, server

AGORA = 1_765_000_000.0
NOME = "AK-47 | Redline (Field-Tested)"


@pytest.fixture
def ligado(monkeypatch):
    monkeypatch.setenv("LODOUT_PRECOS_LOJAS", "1")
    monkeypatch.setenv("LODOUT_CSMARKET_KEY", "chave-falsa")
    monkeypatch.setattr(time, "sleep", lambda s: None)


def test_desligado_nao_faz_nada(monkeypatch):
    monkeypatch.delenv("LODOUT_PRECOS_LOJAS", raising=False)
    assert precos_lojas.atualizar_pela_api([NOME]) is None
    assert precos_lojas.atualizar_pelos_arquivos() is None
    assert precos_lojas.precos_do_item(NOME) == {}


def test_ler_arquivo_entende_os_dois_formatos_e_descarta_lixo():
    skinport = {NOME: {"starting_at": 20.89}, "Ruim": {"starting_at": None},
                "Bool": {"starting_at": True}, "Lista": [1]}
    csfloat = {NOME: {"price": 20.19, "starting_at": {"price": 20.19}},
               "Zero": {"starting_at": {"price": 0}}}
    assert precos_lojas.ler_arquivo("skinport", skinport) == {NOME: (20.89, None)}
    assert precos_lojas.ler_arquivo("csfloat", csfloat) == {NOME: (20.19, None)}
    with pytest.raises(ValueError):
        precos_lojas.ler_arquivo("skinport", [])


def test_preco_velho_nao_aparece():
    precos_lojas.gravar("dmarket", {NOME: (20.41, 1089)}, AGORA)
    assert precos_lojas.precos_do_item(NOME, agora=AGORA + 3600)["dmarket"]["usd"] == 20.41
    assert precos_lojas.precos_do_item(NOME, ["skinport"], agora=AGORA) == {}
    assert precos_lojas.precos_do_item(NOME, agora=AGORA + 37 * 3600) == {}


def test_orcamento_guarda_creditos_para_a_coleta_da_nota():
    # 17.594 restando, 22 dias: guarda 1.000 + 400 x 22 = 9.800.
    assert precos_lojas.orcamento(17_594, 22) == 7_794
    assert precos_lojas.orcamento(9_000, 22) == 0
    assert precos_lojas.orcamento(None, 22) == 0
    assert precos_lojas.orcamento(20_000, None) == 20_000 - 1_000 - 400 * 30


def _api_falsa(restam, respostas, chamadas):
    def _get(caminho, params):
        if caminho == "/v2/account":
            return 200, {"usage": {"remaining": restam, "resets_in_days": 10}}
        chamadas.append((params["market_hash_name"], params["markets"]))
        return respostas.get(params["market_hash_name"], (404, {"detail": "No listings found"}))
    return _get


def test_api_busca_dmarket_dentro_da_verba_e_nao_repete_no_mesmo_dia(monkeypatch, ligado):
    chamadas = []
    respostas = {
        NOME: (200, {"listings": [{"market": "DMARKET", "ask_price": 20.41,
                                   "listings": 1089, "available": True}]}),
        "Glove Case": (200, {"listings": [{"market": "DMARKET", "ask_price": 6.6,
                                           "available": False}]}),
    }
    # 5.182 restando e 10 dias: 5.182 - 1.000 - 4.000 - 180 (os itens que
    # faltaram na coleta, 27/12) = verba de 2.
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(5_182, respostas, chamadas))
    res = precos_lojas.atualizar_pela_api([NOME, "Glove Case", "Prisma Case"], agora=AGORA)
    assert chamadas == [(NOME, "DMARKET"), ("Glove Case", "DMARKET")]
    assert res["consultas"] == 2 and res["com_preco"] == 1
    assert precos_lojas.precos_do_item(NOME, agora=AGORA)["dmarket"] == {
        "usd": 20.41, "anuncios": 1089, "ts": AGORA}
    # Sem anúncio ativo (available: false) não vira preço.
    assert precos_lojas.precos_do_item("Glove Case", agora=AGORA) == {}

    chamadas.clear()
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(20_000, respostas, chamadas))
    precos_lojas.atualizar_pela_api([NOME, "Glove Case", "Prisma Case"], agora=AGORA + 3600)
    assert chamadas == [("Prisma Case", "DMARKET")]


def test_api_sem_verba_nao_consulta(monkeypatch, ligado):
    chamadas = []
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(3_000, {}, chamadas))
    res = precos_lojas.atualizar_pela_api([NOME], agora=AGORA)
    assert chamadas == [] and res["verba"] == 0


def test_api_para_no_429(monkeypatch, ligado):
    chamadas = []
    respostas = {NOME: (429, {"detail": "Rate limit reached"})}
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(20_000, respostas, chamadas))
    precos_lojas.atualizar_pela_api([NOME, "Glove Case"], agora=AGORA)
    assert chamadas == [(NOME, "DMARKET")]


def test_arquivos_uma_loja_falha_a_outra_entra(monkeypatch, ligado):
    def _falso(url, **kw):
        req = httpx.Request("GET", url)
        if "skinport" in url:
            return httpx.Response(200, json={NOME: {"starting_at": 20.89}}, request=req)
        return httpx.Response(503, request=req)
    monkeypatch.setattr(precos_lojas, "_http_get", _falso)
    res = precos_lojas.atualizar_pelos_arquivos(agora=AGORA)
    assert res["skinport"] == 1 and res["csfloat"].startswith("erro")
    assert precos_lojas.precos_do_item(NOME, agora=AGORA) == {
        "skinport": {"usd": 20.89, "anuncios": None, "ts": AGORA}}
    # Antes de 20 h não baixa de novo.
    assert precos_lojas.atualizar_pelos_arquivos(agora=AGORA + 3600) is None
    assert "itens_por_loja" in precos_lojas.resumo()


# --------------------------------------------------------------- na página

@pytest.fixture
def client(monkeypatch, tmp_path):
    for spec in afiliados.PARCEIROS:
        monkeypatch.delenv("LODOUT_" + spec["env"], raising=False)
        if spec.get("env_cupom"):
            monkeypatch.delenv("LODOUT_" + spec["env_cupom"], raising=False)
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 5.5)
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Rifles", [{
        "name": NOME, "score": 82, "price": 120.5,
        "pump_risk": {"level": "low"}, "breakdown": [],
    }], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    app = server.create_app()
    app.config["TESTING"] = True
    return app.test_client()


_URL = "/item/AK-47%20%7C%20Redline%20%28Field-Tested%29"


def test_pagina_mostra_preco_da_loja_parceira_mais_barata_primeiro(client, monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "lodout")
    agora = time.time()
    precos_lojas.gravar("dmarket", {NOME: (20.0, 1089)}, agora - 3 * 3600)
    precos_lojas.gravar("skinport", {NOME: (19.0, None)}, agora - 3600)
    # Tradeit: preço gravado NÃO aparece (decisão do usuário, só o link).
    precos_lojas.gravar("tradeit", {NOME: (38.0, 40)}, agora)
    body = client.get(_URL).data.decode("utf-8")
    assert "Preços fora da Steam" in body
    assert "R$ 104,50" in body and "R$ 110,00" in body    # 19 e 20 dólares x 5,5
    assert "R$ 209,00" not in body
    assert body.index("/ir/skinport") < body.index("/ir/dmarket") < body.index("/ir/tradeit")
    assert "visto há 3 h" in body
    # O preço original, em dólar, aparece junto do convertido.
    assert "US$ 19,00" in body and "US$ 20,00" in body
    assert "US$ 38,00" not in body   # Tradeit continua sem preço
    assert "convertidos do dólar" in body
    # O fornecedor do dado não aparece.
    for nome in ("csgotrader", "CSGOTrader", "CSMarket", "csmarket"):
        assert nome not in body


def test_loja_mais_barata_e_a_acao_principal(client, monkeypatch):
    """23/12: a loja mais barata com preço é a única com o botão principal
    ("Ver oferta" claro); as outras seguem com preço e sem destaque."""
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_SKINPORT", "lodout")
    agora = time.time()
    precos_lojas.gravar("dmarket", {NOME: (20.0, 1089)}, agora - 3 * 3600)
    precos_lojas.gravar("skinport", {NOME: (19.0, None)}, agora - 3600)
    body = client.get(_URL).data.decode("utf-8")
    assert body.count("parceiro-compra-principal") == 1
    assert body.count('class="parceiro-compra-cta ') == 1
    principal = body.split("parceiro-compra-principal", 1)[1].split("</li>", 1)[0]
    assert "/ir/skinport" in principal and "R$ 104,50" in principal
    assert "R$ 110,00" in body and "convertidos do dólar" in body


def test_bloco_diz_a_base_a_idade_e_o_afiliado_a_vista(client, monkeypatch):
    """28/12: "−21%" sozinho não dizia contra o quê, e a idade do preço só
    aparecia com o mouse em cima."""
    import re
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    precos_lojas.gravar("dmarket", {NOME: (20.0, 1)}, time.time() - 3 * 3600)
    bloco = client.get(_URL).data.decode("utf-8").split("onde-comprar-topo", 1)[1].split("</section>", 1)[0]
    texto = re.sub(r"<[^>]+>", " ", bloco)     # sem atributos: só o que se vê
    assert "9% abaixo da Steam" in texto       # R$ 110 contra R$ 120,50
    assert "visto há 3 h" in texto
    assert "link de afiliado" not in texto  # 02/01/2027: sem a etiqueta, a pedido do usuário
    client.set_cookie("pref_idioma", "en")
    texto = re.sub(r"<[^>]+>", " ", client.get(_URL).data.decode("utf-8"))
    assert "9% below Steam" in texto and texto.count("affiliate link") == 2


def test_pagina_sem_preco_fica_como_antes(client, monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    precos_lojas.gravar("dmarket", {NOME: (20.0, 1)}, time.time() - 40 * 3600)
    body = client.get(_URL).data.decode("utf-8")
    assert "Outras lojas para pesquisar este item" in body
    assert "Preços fora da Steam" not in body
    assert "Ver oferta" in body


def test_loja_nao_parceira_nao_aparece_mesmo_com_preco(client, monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    precos_lojas.gravar("csfloat", {NOME: (15.0, None)}, time.time())
    body = client.get(_URL).data.decode("utf-8")
    assert "/ir/csfloat" not in body
    assert "R$ 82,50" not in body


def test_worker_ao_subir_usa_a_ultima_coleta_pela_nota(monkeypatch, ligado, tmp_path):
    from lodout.public_site import worker
    monkeypatch.setenv("LODOUT_FONTE_PRECOS", "csmarket")
    p = tmp_path / "scan.json"
    scan_store.save_last_scan("Rifles", [
        {"name": "Baixa", "score": 40, "price": 1.0},
        {"name": NOME, "score": 90, "price": 2.0},
    ], path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    vistos = []
    monkeypatch.setattr(precos_lojas, "atualizar_pelos_arquivos", lambda: None)
    monkeypatch.setattr(precos_lojas, "atualizar_pela_api", lambda nomes: vistos.append(nomes))
    worker._precos_lojas_ao_subir()
    assert vistos == [[NOME, "Baixa"]]

    def _quebra(nomes):
        raise RuntimeError("falha de rede")
    monkeypatch.setattr(precos_lojas, "atualizar_pela_api", _quebra)
    worker._precos_lojas_ao_subir()  # falha não derruba o worker

    monkeypatch.delenv("LODOUT_PRECOS_LOJAS")
    vistos.clear()
    worker._precos_lojas_ao_subir()
    assert vistos == []


def test_cartao_do_preco_mostra_loja_mais_barata_so_quando_e_mais_barata(client, monkeypatch):
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    precos_lojas.gravar("dmarket", {NOME: (20.0, 1)}, time.time())   # R$ 110 < R$ 120,50
    body = client.get(_URL).data.decode("utf-8")
    # 31/12: resumo do item num padrão só (`res-*`).
    assert 'class="card res-loja" href="/ir/dmarket?' in body and "R$ 110,00" in body and "DMarket" in body

    precos_lojas.gravar("dmarket", {NOME: (30.0, 1)}, time.time())   # R$ 165 > R$ 120,50
    body = client.get(_URL).data.decode("utf-8")
    assert 'class="card res-loja"' not in body
    assert "R$ 165,00" in body   # continua no bloco das lojas


def test_botoes_das_lojas_mostram_o_simbolo_oficial(client, monkeypatch):
    from pathlib import Path
    pasta = Path(server.__file__).parent / "static"
    for spec in afiliados.PARCEIROS:
        if spec.get("logo"):
            assert (pasta / spec["logo"]).is_file(), spec["slug"]
    monkeypatch.setenv("LODOUT_AFILIADO_DMARKET", "lodout")
    monkeypatch.setenv("LODOUT_AFILIADO_TRADEIT", "lodout")
    body = client.get(_URL).data.decode("utf-8")
    assert 'src="/static/lojas/dmarket.svg?v=' in body
    assert 'src="/static/lojas/tradeit.svg?v=' in body
    # Decorativo: o nome continua em texto para leitor de tela.
    # Com versão no endereço (static_v): o navegador guarda o arquivo por
    # 1 ano, e sem isso um ícone corrigido não chegava a quem já o viu.
    assert 'class="logo-loja logo-loja-grande" src="/static/lojas/dmarket.svg?v=' in body
    assert 'width="16" height="16" alt="" aria-hidden="true"' in body
    assert '<strong class="parceiro-compra-nome">DMarket</strong>' in body


def test_formato_do_dolar_no_padrao_brasileiro():
    from lodout.public_site import fmt
    assert fmt.usd(5.07) == "US$ 5,07"
    assert fmt.usd(1234.5) == "US$ 1.234,50"
    assert fmt.usd(None) == "—"
    assert fmt.usd(-2) == "−US$ 2,00"


def _dm(ts=None, preco=20.41, disponivel=True):
    linha = {"market": "DMARKET", "ask_price": preco, "listings": 10, "available": disponivel}
    if ts is not None:
        linha["timestamp"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))
    return 200, {"listings": [linha]}


def test_api_guarda_a_hora_do_dado_e_descarta_o_velho(monkeypatch, ligado):
    """08/12: "visto há N h" conta da hora do dado na fonte, não da busca;
    dado de mais de 36 h não vira preço."""
    chamadas = []
    respostas = {NOME: _dm(AGORA - 5 * 3600), "Velho": _dm(AGORA - 40 * 3600),
                 "Futuro": _dm(AGORA + 600)}
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(20_000, respostas, chamadas))
    res = precos_lojas.atualizar_pela_api([NOME, "Velho", "Futuro"], agora=AGORA)
    assert res["com_preco"] == 2 and res["sem_preco"] == 1
    assert precos_lojas.precos_do_item(NOME, agora=AGORA)["dmarket"]["ts"] == AGORA - 5 * 3600
    assert precos_lojas.precos_do_item("Velho", agora=AGORA) == {}
    assert precos_lojas.precos_do_item("Futuro", agora=AGORA)["dmarket"]["ts"] == AGORA


def test_api_para_a_loja_depois_de_5_respostas_velhas(monkeypatch, ligado):
    chamadas = []
    nomes = [f"Item {i}" for i in range(12)]
    respostas = {n: _dm(AGORA - 50 * 3600) for n in nomes}
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(20_000, respostas, chamadas))
    res = precos_lojas.atualizar_pela_api(nomes, agora=AGORA)
    assert len(chamadas) == precos_lojas._SONDA_N
    assert res["parada"] == ["dmarket"]


def test_api_nao_consulta_com_a_fonte_principal_parada(monkeypatch, ligado):
    chamadas = []
    monkeypatch.setattr(fonte_csmarket, "_get", _api_falsa(20_000, {}, chamadas))
    monkeypatch.setattr(fonte_csmarket, "fonte_parada", lambda: {"desde": AGORA - 86400})
    res = precos_lojas.atualizar_pela_api([NOME], agora=AGORA)
    assert chamadas == [] and res["verba"] == 0 and res["parada"] == ["dmarket"]
