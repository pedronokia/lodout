"""Top 20 só com nota completa e selo "Dado limitado" / "Nota parcial"
(11/12, pedido do usuário).

Item da expansão (sem a fila de encomendas e sem as vendas do dia, com
histórico diário curto) chegava à mesma nota que um item com todos os
dados e ocupava 10 das 20 primeiras vagas da home; o selo marcava 73% da
lista com uma régua feita para a série por hora da Steam.
"""
from __future__ import annotations

import time

from lodout import recommendations, scan_store, signals
from lodout.public_site.server import create_app

_AGORA = time.time()


def _completo(nome, nota, **extra):
    return {"name": nome, "score": nota, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": [],
            "category": "Rifles", "book": "Mais compradores",
            "order_book_approx": False, "volume": 120, "supply": 800,
            "encomenda": {"maior": 9.5, "pedidos": 300},
            "data_quality": {"n": 2000, "age_days": 3.0, "level": "high",
                             "dias": 2000, "desde_ts": _AGORA - 2000 * 86400},
            **extra}


def _expansao(nome, nota, n=9, **extra):
    desde = _AGORA - (n - 1) * 86400
    return {"name": nome, "score": nota, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": [],
            "category": "Rifles", "fonte": "skinstrack", "book": "",
            "order_book_approx": False, "volume": None, "supply": 594,
            "encomenda": {"maior": 9.0, "pedidos": None},
            "data_quality": {"n": n, "age_days": 0.4, "level": "very_low",
                             "dias": n, "desde_ts": desde},
            **extra}


# ── regra ───────────────────────────────────────────────────────────


def test_faltas_item_completo_e_item_da_expansao():
    assert recommendations.faltas_da_nota(_completo("A", 90)) == []
    assert recommendations.faltas_da_nota(_expansao("B", 95)) == [
        "fila", "vendas", "historico_curto"]
    sem_oferta = _completo("C", 90, supply=None)
    assert recommendations.faltas_da_nota(sem_oferta) == ["oferta"]
    aproximada = _completo("D", 90, book="Mais compradores ~",
                           order_book_approx=True)
    assert recommendations.faltas_da_nota(aproximada) == ["fila"]


def test_faltas_historico_vazio_e_velho():
    sem = _completo("A", 90, data_quality={"n": 0, "age_days": None})
    assert recommendations.faltas_da_nota(sem) == ["sem_historico"]
    velho = _completo("B", 90, data_quality={"n": 500, "age_days": 45.0})
    assert recommendations.faltas_da_nota(velho) == ["historico_velho"]


def test_campo_ausente_nao_conta_como_falta():
    # Registro montado à mão, sem os campos da coleta: nada foi medido.
    assert recommendations.faltas_da_nota({"name": "X", "score": 70}) == []
    assert recommendations.selo_do_dado({"name": "X", "score": 70}) is None


def test_selo_limitado_parcial_ou_nenhum():
    assert recommendations.selo_do_dado(_completo("A", 90)) is None
    # 9 dias: média de 15 dias e "maior preço já registrado" não rodam.
    assert recommendations.selo_do_dado(_expansao("B", 95, n=9)) == "limitado"
    # 12 dias: os fatores de preço rodam; falta fila, vendas e 30 dias.
    assert recommendations.selo_do_dado(_expansao("C", 95, n=12)) == "parcial"
    # Histórico longo (cópia antiga) sem fila nem vendas: parcial.
    assert recommendations.selo_do_dado(_expansao("D", 95, n=1029)) == "parcial"
    velho = _completo("E", 90, data_quality={"n": 500, "age_days": 45.0})
    assert recommendations.selo_do_dado(velho) == "limitado"


def test_completos_primeiro_mantem_a_ordem_de_cada_grupo():
    itens = ([_expansao("X1", 99), _completo("C1", 95), _expansao("X2", 94)]
             + [_completo(f"C{i}", 90 - i) for i in range(2, 22)])
    out = recommendations.completos_primeiro(itens)
    nomes = [r["name"] for r in out]
    assert nomes[:21] == ["C1"] + [f"C{i}" for i in range(2, 22)]
    assert nomes[21:] == ["X1", "X2"]


def test_completos_primeiro_sem_itens_completos_suficientes_nao_reordena():
    # Ciclo de reserva: nenhum item tem a fila de encomendas.
    itens = [_expansao("X1", 99), _completo("C1", 95), _expansao("X2", 94)]
    assert recommendations.completos_primeiro(itens) == itens
    # O universo decide (aba com poucos itens completos num scan cheio).
    universo = itens + [_completo(f"C{i}", 50) for i in range(2, 22)]
    out = recommendations.completos_primeiro(itens, universo=universo)
    assert [r["name"] for r in out] == ["C1", "X1", "X2"]


def test_completos_primeiro_com_vagas_so_reserva_as_primeiras():
    # Só as `vagas` primeiras posições são dos completos; o resto volta
    # à ordem em que veio (a da nota), completos e incompletos juntos.
    itens = ([_expansao("X1", 99), _completo("C1", 95), _expansao("X2", 94)]
             + [_completo(f"C{i}", 90 - i) for i in range(2, 22)]
             + [_expansao("X3", 60), _completo("C22", 59)])
    out = recommendations.completos_primeiro(itens, vagas=20)
    nomes = [r["name"] for r in out]
    assert nomes[:20] == ["C1"] + [f"C{i}" for i in range(2, 21)]
    assert nomes[20:] == ["X1", "X2", "C21", "X3", "C22"]
    # Na reserva (menos de 20 completos no universo), nada muda.
    poucos = [_expansao("X1", 99), _completo("C1", 95)]
    assert recommendations.completos_primeiro(poucos, vagas=20) == poucos


def test_data_quality_diz_dias_e_desde():
    dia = 86400
    base = 1_700_000_000 - (1_700_000_000 % dia)
    hist = [{"time": base + i * dia + h * 3600, "price_median": 1.0}
            for i in range(5) for h in (0, 1)]
    dq = signals.data_quality(hist, now=base + 5 * dia)
    assert dq["n"] == 10 and dq["dias"] == 5
    assert dq["desde_ts"] == base


# ── home, API, busca e página do item ───────────────────────────────


def _cliente(tmp_path, monkeypatch, resultados):
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan("Todas as categorias", resultados, path=p)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _scan_misto():
    return ([_expansao("AK-47 | Frontside Misty (Field-Tested)", 99),
             _expansao("AWP | Atheris (Factory New)", 98, n=1029)]
            + [_completo(f"Glock-18 | Skin {i} (Field-Tested)", 90 - i)
               for i in range(25)])


def test_api_top20_so_com_nota_completa(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    dados = c.get("/api/recommendations").get_json()
    nomes = [it["name"] for it in dados["candidatos"]]
    assert len(nomes) == 20
    assert nomes[0] == "Glock-18 | Skin 0 (Field-Tested)"
    assert "AK-47 | Frontside Misty (Field-Tested)" not in nomes
    assert "AWP | Atheris (Factory New)" not in nomes


def test_home_vitrine_comeca_pelos_completos_e_busca_acha_os_outros(
        tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    home = c.get("/catalogo").data.decode("utf-8")
    assert "Frontside Misty" not in home
    assert "Glock-18 | Skin 0" in home
    busca = c.get("/catalogo?q=frontside").data.decode("utf-8")
    assert "Frontside Misty" in busca
    assert ">Dado limitado</span>" in busca


def test_home_em_reserva_volta_a_ordem_da_nota(tmp_path, monkeypatch):
    itens = [_expansao(f"AK-47 | Skin {i} (Field-Tested)", 99 - i)
             for i in range(25)]
    c = _cliente(tmp_path, monkeypatch, itens)
    nomes = [it["name"] for it in
             c.get("/api/recommendations").get_json()["candidatos"]]
    assert nomes[0] == "AK-47 | Skin 0 (Field-Tested)"


def test_item_da_expansao_mostra_o_que_falta_sem_citar_a_steam(
        tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    pagina = c.get("/item/AK-47 | Frontside Misty (Field-Tested)").data.decode("utf-8")
    # O selo leva ao bloco visível logo abaixo do resumo da nota.
    assert 'class="selo-confianca-baixa selo-dado-link" href="#dado-da-nota"' in pagina
    bloco = pagina.split('id="dado-da-nota"', 1)[1].split("</div>", 1)[0]
    assert "Histórico de preço curto: 9 dias, desde" in bloco
    assert "Sem a fila de encomendas" in bloco
    assert "Sem as vendas do dia" in bloco
    assert "Steam" not in bloco
    assert "Dado limitado" in bloco
    # Texto à vista, não num atributo: cada frase é um parágrafo.
    assert '<p class="card-dado-nota-frase">Histórico de preço curto' in bloco
    # O bloco fica no resumo da nota, antes do "Por quê".
    assert pagina.index('id="dado-da-nota"') < pagina.index('id="por-que"')


def test_item_com_historico_longo_e_fatores_faltando_tem_nota_parcial(
        tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    pagina = c.get("/item/AWP | Atheris (Factory New)").data.decode("utf-8")
    assert 'class="selo-confianca-baixa selo-nota-parcial selo-dado-link"' in pagina
    assert ">Nota parcial</a>" in pagina
    bloco = pagina.split('id="dado-da-nota"', 1)[1].split("</div>", 1)[0]
    assert "Sem a fila de encomendas" in bloco
    assert "Nota parcial" in bloco
    assert "Histórico de preço curto" not in pagina


def test_item_completo_sem_selo(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    pagina = c.get("/item/Glock-18 | Skin 0 (Field-Tested)").data.decode("utf-8")
    assert "selo-confianca-baixa" not in pagina


def test_selo_em_ingles(tmp_path, monkeypatch):
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    c.set_cookie("pref_idioma", "en")
    pagina = c.get("/item/AK-47 | Frontside Misty (Field-Tested)").data.decode("utf-8")
    assert "Short price history: 9 days, since" in pagina
    assert "Without the buy order queue" in pagina
    assert ">Limited data</a>" in pagina
    parcial = c.get("/item/AWP | Atheris (Factory New)").data.decode("utf-8")
    assert ">Partial score</a>" in parcial
    busca = c.get("/catalogo?q=frontside").data.decode("utf-8")
    assert ">Limited data</span></button>" in busca
    assert ">Close</button>" in busca


def test_busca_abre_o_texto_do_selo_ao_tocar(tmp_path, monkeypatch):
    # No celular o `title` não aparece (11/12): o selo é um botão que abre
    # um popover com as mesmas frases, na lista e nos cartões.
    c = _cliente(tmp_path, monkeypatch, _scan_misto())
    for ver, onde in (("lista", "lista"), ("vitrine", "cartao")):
        pagina = c.get(f"/catalogo?q=frontside&ver={ver}").data.decode("utf-8")
        assert f'popovertarget="selo-dado-{onde}-' in pagina
        assert '<button type="button" class="selo-confianca-baixa selo-dado-botao" popovertarget="selo-dado-' in pagina
        pid = pagina.split('popovertarget="', 1)[1].split('"', 1)[0]
        painel = pagina.split(f'id="{pid}" popover', 1)[1].split("</div>", 1)[0]
        assert '<p class="selo-dado-titulo">Dado limitado</p>' in painel
        assert "Histórico de preço curto: 9 dias, desde" in painel
        assert "Sem a fila de encomendas" in painel
        assert "Steam" not in painel
        assert f'popovertarget="{pid}" popovertargetaction="hide">Fechar</button>' in painel
    parcial = c.get("/catalogo?q=atheris").data.decode("utf-8")
    assert "selo-confianca-baixa selo-dado-botao selo-nota-parcial" in parcial


# ── worker: Top 20 gravado ──────────────────────────────────────────


def test_worker_top20_gravado_so_com_nota_completa(monkeypatch, tmp_path):
    from lodout.public_site import worker
    monkeypatch.delenv("LODOUT_FONTE_PRECOS", raising=False)
    novos = _scan_misto()
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, **kw: [dict(r) for r in novos])
    monkeypatch.setattr(worker.expansao_skinstrack, "avaliar_expansao",
                        lambda ja: [])
    gravado = {}
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda cat, res: gravado.update(res=res))
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo", lambda *a, **k: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot",
                        lambda res: gravado.update(top=res))
    monkeypatch.setattr(worker.notas_historico, "gravar_snapshot",
                        lambda snap: gravado.update(notas=snap))
    monkeypatch.setattr(worker, "_caminho_sem_anuncio", lambda: tmp_path / "s.json")
    worker.run_once({"Rifles": [r["name"] for r in novos]})
    top = [r["name"] for r in gravado["top"]]
    assert len(top) == 20
    assert all(n.startswith("Glock-18") for n in top)
    # O histórico das notas segue com todos os itens, na ordem da nota.
    assert gravado["notas"]["items"][0]["name"] == (
        "AK-47 | Frontside Misty (Field-Tested)")


def test_skin_com_desgaste_completo_e_representada_por_ele(tmp_path, monkeypatch):
    # A vaga por skin escolhe o desgaste completo, mesmo com nota menor.
    itens = ([_expansao("AK-47 | Redline (Minimal Wear)", 99),
              _completo("AK-47 | Redline (Field-Tested)", 80)]
             + [_completo(f"Glock-18 | Skin {i} (Field-Tested)", 90 - i)
                for i in range(25)])
    c = _cliente(tmp_path, monkeypatch, itens)
    nomes = [it["name"] for it in
             c.get("/api/recommendations").get_json()["candidatos"]]
    assert "AK-47 | Redline (Field-Tested)" in nomes
    assert "AK-47 | Redline (Minimal Wear)" not in nomes


def test_lista_padrao_da_vaga_21_em_diante_volta_a_ordem_da_nota(
        tmp_path, monkeypatch):
    from lodout.public_site import server
    itens = _scan_misto() + [_expansao("M4A1-S | Nightmare (Field-Tested)",
                                       60, n=3)]
    _cliente(tmp_path, monkeypatch, itens)
    scan = scan_store.load_last_scan()
    lista = server._candidatos_filtrados(
        scan, None, None, None, "", "nota", None, com_historico=False,
        com_icone=False, formatar=False, dedup_skin=True,
        completos_primeiro=True)
    nomes = [c["name"] for c in lista]
    assert nomes[:20] == [f"Glock-18 | Skin {i} (Field-Tested)"
                          for i in range(20)]
    # Vaga 21 em diante: nota pura (99 e 98 da expansão antes dos 70-66).
    assert nomes[20:23] == ["AK-47 | Frontside Misty (Field-Tested)",
                            "AWP | Atheris (Factory New)",
                            "Glock-18 | Skin 20 (Field-Tested)"]
    notas = [c["score"] for c in lista[20:]]
    assert notas == sorted(notas, reverse=True)
    assert nomes[-1] == "M4A1-S | Nightmare (Field-Tested)"


def test_nota_parcial_que_so_repete_o_aviso_da_reserva_sai_da_linha(monkeypatch):
    """23/12: com a coleta na reserva, o aviso do topo já diz que faltam a
    fila e as vendas do dia; o selo "Nota parcial" só fica no item a que
    falta mais alguma coisa. "Dado limitado" aparece sempre, e fora da
    reserva nada muda."""
    from lodout.public_site import server, reserva
    so_fila = {"nota_parcial": True, "faltas_nota": ["fila", "vendas"]}
    com_mais = {"nota_parcial": True, "faltas_nota": ["fila", "historico_curto"]}
    limitado = {"confianca_baixa": True, "faltas_nota": ["fila", "vendas"]}
    completo = {"nota_parcial": False, "faltas_nota": []}
    monkeypatch.setattr(reserva, "ativa", lambda: True)
    assert server._selo_dado_visivel(so_fila) is False
    assert server._selo_dado_visivel(com_mais) is True
    assert server._selo_dado_visivel(limitado) is True
    assert server._selo_dado_visivel(completo) is False
    monkeypatch.setattr(reserva, "ativa", lambda: False)
    assert server._selo_dado_visivel(so_fila) is True
    assert server._selo_dado_visivel(com_mais) is True
    assert server._CAMPOS_FORA_DA_API.count("faltas_nota") == 1
