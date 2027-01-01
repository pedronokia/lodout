"""Apresentação da home e coerência interna (auditoria de confiança, 11/12).

- Home: promessa, três números (itens com nota na lista, coleta de preços
  com a idade, nota com o motivo) e "Como funciona" em 3 passos.
- Números com a mesma redação na home e no /status.
- Um rótulo só para a idade da coleta, igual nas duas páginas, sem
  "Preços em dia" com coleta velha.
- /avaliar, /metodo e Privacidade dizendo o que o site faz hoje.
"""
import json
import re
import time

import pytest

from lodout import scan_store
from lodout.public_site import i18n
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.jinja_env.auto_reload = True
    app.jinja_env.cache = {}
    return app.test_client()


def _item(nome, score=80, reasons=None):
    return {"name": nome, "score": score, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": [],
            "reasons": reasons or []}


def _cenario(tmp_path, monkeypatch, idade_h=15.0, intervalo_h="24",
             alvos=288, resultados=None):
    """Scan com `idade_h` horas e um ciclo com `alvos` itens no histórico."""
    original = scan_store.load_last_scan
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan(
        "Facas", resultados or [_item("AK-47 | A (Field-Tested)", 80),
                                _item("AWP | B (Field-Tested)", 70)], path=p)
    ts = time.time() - idade_h * 3600

    def _carregar():
        scan = original(path=p)
        scan["ts"] = ts
        return scan

    monkeypatch.setattr(scan_store, "load_last_scan", _carregar)
    hist = tmp_path / "scan_historico.json"
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", hist)
    scan_store.registrar_ciclo(alvos - 13, 5.0, path=hist, now=ts,
                               alvos=alvos, mantidos=7)
    monkeypatch.setenv("LODOUT_WORKER_INTERVAL_HORAS", intervalo_h)


def _texto(html):
    sem_tags = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", sem_tags)


def test_home_tem_promessa_tres_numeros_e_como_funciona(client, monkeypatch, tmp_path):
    """14/12 (pedido do usuário): abertura enxuta da Home (sem Destaque do dia,
    sem cartões 1.116/288 e sem Como funciona / Como ler a nota), entrando
    direto na vitrine compacta com Fav + Mais informações."""
    _cenario(tmp_path, monkeypatch)
    body = client.get("/").data.decode("utf-8")
    # 25/12 (pedido do usuário, "textos muito extensos"): versão curta.
    assert "Nota explicada para cada skin: preço, histórico e o porquê, sem promessa de lucro." in body
    assert 'class="home-abertura home-abertura-enxuta"' in body
    assert "hero-destaque" not in body
    assert 'class="home-numeros"' not in body
    assert 'class="home-passos"' not in body
    assert "detalhe-motivo-cartao" not in body
    assert "cartao-item-desconto-loja" not in body
    # 30/12 (pedido do usuário): a lista mora no Catálogo.
    assert "cartao-item-mais-info" not in body
    assert "cartao-item-mais-info" in client.get("/catalogo").data.decode("utf-8")
    assert "home-tese-aviso" not in body
    assert "Não é afiliado à Valve nem recomendação de investimento." in body
    visivel = _texto(body.split("</head>")[1])  # 01/01/2027: a sigla vale no <head>
    assert "CS2" not in visivel and "/100" not in visivel


def test_numeros_tem_a_mesma_redacao_na_home_e_no_status(client, monkeypatch, tmp_path):
    _cenario(tmp_path, monkeypatch, alvos=288)
    status = client.get("/status").data.decode("utf-8")
    # 30/12 (pedido do usuário): o site não diz quantos itens acompanha.
    corpo = status.split("<main", 1)[1].split("</main>", 1)[0]
    # 31/12 (pedido dele): a exceção é a conta de cada coleta, na tabela.
    # Aparece nos dois blocos fechados (detalhes e tabela), nunca à vista.
    assert corpo.count("288") == 2 and "275 de 288 com dado novo" in corpo
    assert "288" not in re.sub(r"<details.*?</details>", "", corpo, flags=re.S)
    assert "itens com nota na lista" not in corpo
    assert "O que cada número conta" not in status
    assert "Itens da coleta completa" not in status
    assert "Itens avaliados" not in status


def test_frescor_um_rotulo_so_e_sem_precos_em_dia_com_coleta_velha(client, monkeypatch, tmp_path):
    _cenario(tmp_path, monkeypatch, idade_h=15.0, intervalo_h="24")
    home = client.get("/").data.decode("utf-8")
    status = client.get("/status").data.decode("utf-8")
    assert "Última coleta há 15 h · completa" in status
    assert "Preços em dia" not in status and "Preços em dia" not in home


def test_frescor_atrasada_igual_nas_duas_paginas(client, monkeypatch, tmp_path):
    _cenario(tmp_path, monkeypatch, idade_h=15.0, intervalo_h="6")
    home = client.get("/").data.decode("utf-8")
    status = client.get("/status").data.decode("utf-8")
    assert "Última coleta há 15 h · completa" in status
    assert "Preços atrasados." in home
    assert "Última atualização: há 15 h" in status
    assert "cabecalho-status-badge-atrasada" in status


def test_ema_nao_aparece_para_quem_visita(client, monkeypatch, tmp_path):
    assert i18n.sem_jargao("Acima da EMA dos últimos 15 dias (-5)") == \
        "Acima da média dos últimos 15 dias (-5)"
    _cenario(tmp_path, monkeypatch, resultados=[
        dict(_item("AK-47 | A (Field-Tested)", 80,
                   reasons=["Abaixo da EMA dos últimos 15 dias (+5)"]),
             breakdown=[{"factor": "momentum", "delta": 5,
                         "label": "Abaixo da EMA dos últimos 15 dias (+5)"}]),
        _item("AWP | B (Field-Tested)", 70)])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "Abaixo da média dos últimos 15 dias" in body
    assert "EMA" not in _texto(body)


def test_avaliar_passo_2_e_ajuda_aceitam_os_mesmos_formatos(client):
    body = client.get("/avaliar").data.decode("utf-8")
    passos = body[body.index('class="avaliar-passos"'):body.index("</ol>")]
    assert "/id/seu-nome" in passos and "/profiles/7656119" in passos
    assert "SteamID64" in passos
    assert "com o número que começa em 7656119" not in body
    ajuda = body[body.index('id="steam-ajuda"'):]
    ajuda = ajuda[:ajuda.index("</p>")]
    assert "/id/seu-nome" in ajuda and "/profiles/76561198" in ajuda


def test_metodo_nao_cita_fator_removido(client):
    for cookie in (None, "en"):
        if cookie:
            client.set_cookie("pref_idioma", cookie)
        body = client.get("/metodo").data.decode("utf-8")
        assert "preço em relação ao habitual" not in body
        assert "perto do preço anunciado" not in body
        assert "close to the listed price" not in body
        faq = re.search(r'<script type="application/ld\+json">\s*(\{\s*"@context"[^<]*"FAQPage".*?)</script>',
                        body, re.S)
        dados = json.loads(faq.group(1))
        resposta = dados["mainEntity"][0]["acceptedAnswer"]["text"]
        assert "habitual" not in resposta and "típico" not in resposta


def test_privacidade_promete_so_o_que_faz(client):
    body = client.get("/privacidade").data.decode("utf-8")
    assert "Nada seu fica no servidor" not in body
    assert "sem seu endereço de internet gravado em disco" in body
    assert "contados por endereço, só na memória" in body
    assert "no topo ou no rodapé" not in body
    assert "Escolher “Português” apaga o cookie" not in body


def test_apresentacao_em_ingles(client, monkeypatch, tmp_path):
    _cenario(tmp_path, monkeypatch)
    client.set_cookie("pref_idioma", "en")
    body = client.get("/").data.decode("utf-8")
    assert "An explained score for every" in body
    assert "More info" in client.get("/catalogo").data.decode("utf-8")
    status = client.get("/status").data.decode("utf-8")
    assert "Last collection 15 h ago · full" in status


def test_nenhum_nome_de_fornecedor_no_texto_do_site():
    """11/12 (pedido do usuário): nome de fornecedor de dados não vai para o
    site. Comentários e blocos de lógica do Jinja ({# #}, {% %}) não chegam
    à página e ficam de fora."""
    from pathlib import Path
    base = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
    nomes = re.compile(r"pricempire|csmarket|skinstrack|csgotrader", re.I)
    achados = []
    for arq in sorted((base / "templates").rglob("*.html")):
        texto = re.sub(r"\{#.*?#\}|\{%.*?%\}", "", arq.read_text(encoding="utf-8"), flags=re.S)
        achados += [f"{arq.name}: {m.group(0)}" for m in nomes.finditer(texto)]
    from lodout.public_site import i18n_en
    achados += [f"i18n: {v}" for v in i18n_en.TEXTOS.values() if nomes.search(v)]
    assert achados == []


def test_home_entrada_login_e_top_antes_do_catalogo(client, monkeypatch, tmp_path):
    """22/12 (pedido do dono): a home é página de entrada. Depois da
    promessa vem um botão só, o de login (desde 28/12, a pedido dele, no
    lugar dos cartões do inventário e da calculadora) e o Top de hoje. Desde
    30/12 (pedido dele), a lista com abas, ordenar e filtros é o Catálogo."""
    _cenario(tmp_path, monkeypatch)
    body = client.get("/").data.decode("utf-8")
    i_promessa = body.index("Nota explicada para cada skin")
    i_ferr = body.index('class="acoes-principais home-acoes home-acoes-topo"')
    i_top = body.index('class="home-top-hoje"')
    assert i_promessa < i_ferr < i_top
    lista = client.get("/catalogo").data.decode("utf-8")
    for marca in ('class="abas-categoria-grupo"', 'aria-label="Vitrine de itens"',
                  'class="form-filtros"', 'class="barra-visao"'):
        assert marca not in body and marca in lista, marca
    ferr = body[i_ferr:i_top]
    assert ferr.split("</header>", 1)[0].count('class="botao-') == 1
    assert 'class="botao-primario" href="/entrar"' in ferr
    assert "home-ferramentas" not in body
    top = body[i_top:body.index("<footer")]
    assert "Última coleta há 15 h · completa" in top
    assert "nota-rotulo" in top
    # Com filtro, busca, outra ordem ou a lista, a home volta a ser o catálogo.
    for url in ("/catalogo?q=ak", "/catalogo?categoria=Rifles", "/catalogo?ordenar=preco", "/catalogo?ver=lista"):
        outra = client.get(url).data.decode("utf-8")
        assert 'class="home-top-hoje"' not in outra, url
        if "q=" in url or "categoria=" in url:  # busca e filtro: sem botão
            assert "home-acoes" not in outra, url


def test_home_nao_diz_quantos_itens_tem(client, monkeypatch, tmp_path):
    """30/12 (pedido do usuário; substitui o rótulo "Com nota" de 22/12): sem
    título "Itens com nota" e sem contagem, porque o site não acompanha todos
    os itens que existem. O total só aparece como resultado de busca ou filtro."""
    _cenario(tmp_path, monkeypatch)
    body = client.get("/catalogo").data.decode("utf-8")
    abas = body.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    assert ">Todas</a>" in abas and "aba-contagem" not in abas
    assert "Itens com nota" not in body and "Todos os itens" not in body
    outra = client.get("/catalogo?q=item").data.decode("utf-8")
    abas = outra.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    assert ">Todas <span" in abas


def test_top_em_dois_grupos_mantem_itens_ordem_e_posicao(client, monkeypatch, tmp_path):
    """22/12: o Top 20 aparece em "Skins" e "Caixas e cápsulas", com os
    MESMOS 20 itens, na mesma ordem dentro de cada grupo e com a posição
    real; abaixo das skins, as próximas skins da lista (21 em diante)."""
    itens = []
    for i in range(30):
        nota = 99 - i
        if i in (4, 9):
            itens.append(_item(f"AK-47 | Skin {i} (Field-Tested)", nota))
        elif i >= 20 and i % 2 == 0:
            itens.append(_item(f"AWP | Depois {i} (Field-Tested)", nota))
        else:
            itens.append({**_item(f"Caixa Teste {i} Case", nota), "category": "Caixas",
                          "is_container": True})
    _cenario(tmp_path, monkeypatch, resultados=itens)
    body = client.get("/").data.decode("utf-8")
    sec = body.split('class="home-top-grupos"', 1)[1].split('id="todos-os-itens"', 1)[0]
    skins, caixas = sec.split('id="titulo-top-caixas"', 1)
    pos = lambda bloco: [int(p) for p in re.findall(r'class="cartao-top-pos"[^>]*>(\d+)<', bloco)]
    assert "2 no Top 20" in skins and "18 no Top 20" in caixas
    assert pos(skins) == [5, 10, 21, 23, 25, 27]
    assert pos(caixas) == [p for p in range(1, 21) if p not in (5, 10)]
    assert "Próximas skins da lista, fora do Top 20" in skins


def test_ranking_diz_a_composicao_e_leva_as_skins(client, monkeypatch):
    from lodout.public_site import notas_historico
    itens = ([{"name": f"Caixa {i} Case", "valor": 90 - i, "media": 90 - i, "coletas": 10} for i in range(15)]
             + [{"name": f"AK-47 | S{i} (Field-Tested)", "valor": 70 - i, "media": 70 - i, "coletas": 10}
                for i in range(5)])
    monkeypatch.setattr(notas_historico, "ranking_consistente",
                        lambda dias, top=20: {"itens": [dict(i) for i in itens], "modo": "media",
                                              "coletas": 10, "desde": time.time() - 9 * 86400})
    body = client.get("/ranking").data.decode("utf-8")
    # 31/12 (pedido do usuário): a composição abre em "Como a média é feita"; o
    # atalho para as skins é a aba do topo.
    painel = body.split('id="ajuda-base-media"', 1)[1].split("</button></span>", 1)[0]
    assert "Nesta lista: 15 caixas e cápsulas e 5 skins." in painel
    assert body.count("Nesta lista:") == 1 and "tipo=skins" in body


def test_novidades_diz_a_ultima_conferencia_e_o_que_o_silencio_significa(client, monkeypatch):
    from lodout import gamedata
    monkeypatch.setattr(gamedata, "load_state", lambda: {"checked_at": time.time() - 4 * 3600})
    body = client.get("/novidades").data.decode("utf-8")
    bloco = body.split('class="novidades-estado', 1)[1].split("</dl>", 1)[0]
    assert "Última conferência dos arquivos" in bloco and "horário de Brasília" in bloco
    assert re.search(r"\d{2}/\d{2}, \d{2}h\d{2}", bloco)
    assert "nada mudou nos arquivos" in body
    assert "novidades-estado-atrasada" not in body
    monkeypatch.setattr(gamedata, "load_state", lambda: {"checked_at": time.time() - 72 * 3600})
    body = client.get("/novidades").data.decode("utf-8")
    assert "novidades-estado-atrasada" in body and "passou de 2 dias" in body
    monkeypatch.setattr(gamedata, "load_state", lambda: {})
    body = client.get("/novidades").data.decode("utf-8")
    assert "Ainda sem conferência registrada" in body and "nada mudou nos arquivos" not in body


def test_grupos_com_menos_de_20_nao_dizem_top_20(client, monkeypatch, tmp_path):
    itens = [_item("AK-47 | A (Field-Tested)", 90),
             {**_item("Caixa Um Case", 80), "category": "Caixas", "is_container": True},
             _item("AWP | B (Field-Tested)", 70)]
    _cenario(tmp_path, monkeypatch, resultados=itens)
    body = client.get("/").data.decode("utf-8")
    sec = body.split('class="home-top-grupos"', 1)[1].split('id="todos-os-itens"', 1)[0]
    assert "no Top 20" not in sec
    assert "2 de 3" in sec and "1 de 3" in sec
