"""Variação do preço por período, minigráfico do Ranking e faixa de
desgaste (26/12). Só apresentação: nada disto entra na nota."""
import re
import time
from pathlib import Path

import pytest

from lodout.public_site import server, variacao

AGORA = 1_800_000_000.0
DIA = 86400


def _serie(dias, preco=lambda i: 100.0 + i, agora=AGORA):
    return [{"ts": agora - (dias - i) * DIA, "price": preco(i)} for i in range(dias + 1)]


def test_variacao_vai_do_comeco_do_periodo_ao_ultimo_preco():
    # 40 dias, de 100 a 140; há 7 dias valia 133.
    assert variacao.variacao_pct(_serie(40), 7, AGORA) == round((140 / 133 - 1) * 100, 1)
    assert variacao.variacao_pct(_serie(40), 30, AGORA) == round((140 / 110 - 1) * 100, 1)


def test_sem_historico_que_cubra_o_periodo_nao_ha_porcentagem():
    assert variacao.variacao_pct(_serie(40), 90, AGORA) is None
    assert variacao.variacao_pct(_serie(4), 7, AGORA) is None
    assert variacao.variacao_pct([], 7, AGORA) is None
    # O último preço é de 5 dias atrás: não descreve "os últimos 7 dias".
    assert variacao.variacao_pct(_serie(40, agora=AGORA - 5 * DIA), 7, AGORA) is None


def test_faixa_de_desgaste_vem_dos_arquivos_do_jogo():
    faixa = variacao.faixa_de_desgaste("AK-47 | Redline (Field-Tested)")
    assert (faixa["min"], faixa["max"]) == (0.1, 0.7)
    # A Redline não existe Nova de Fábrica: a faixa começa em 0,10.
    assert [t["desgaste"] for t in faixa["trechos"]] == [
        "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred"]
    assert [t["desgaste"] for t in faixa["trechos"] if t["atual"]] == ["Field-Tested"]
    st = variacao.faixa_de_desgaste("StatTrak™ AK-47 | Redline (Field-Tested)")
    assert st == faixa


def test_faixa_de_desgaste_de_faca_e_sem_palpite():
    faca = variacao.faixa_de_desgaste("★ Karambit | Fade (Factory New)")
    assert (faca["min"], faca["max"]) == (0.0, 0.08)
    assert variacao.faixa_de_desgaste("★ StatTrak™ Karambit | Fade (Factory New)") == faca
    for nome in ("Fracture Case", "★ Karambit", "AK-47 | Nao Existe (Field-Tested)"):
        assert variacao.faixa_de_desgaste(nome) is None


@pytest.fixture
def cliente(monkeypatch):
    agora = time.time()
    itens = [{"name": n, "category": "Rifles", "score": s, "price": p, "case_label": "",
              "breakdown": [], "pump_risk": {"level": "low"}, "volume": 90, "supply": 900}
             for n, s, p in (("AK-47 | Redline (Field-Tested)", 90, 140.0),
                             ("AWP | Asiimov (Field-Tested)", 80, 500.0),
                             ("Fracture Case", 70, 2.0))]
    monkeypatch.setattr(server.scan_store, "load_last_scan",
                        lambda *a, **k: {"ts": agora, "results": [dict(i) for i in itens]})
    fotos = [{"ts": agora - h * 3600,
              "items": [{"name": i["name"], "score": i["score"], "position": k + 1}
                        for k, i in enumerate(itens)]} for h in (12, 6, 0)]
    monkeypatch.setattr(server.ranking, "load_snapshots", lambda *a, **k: fotos)
    series = {"AK-47 | Redline (Field-Tested)": _serie(40, agora=agora),
              "AWP | Asiimov (Field-Tested)": _serie(40, lambda i: 600.0 - i, agora)}
    monkeypatch.setattr(server, "_historico_do_item", lambda n: series.get(n, []))
    return server.create_app().test_client()


def _texto(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_ranking_sem_a_coluna_do_preco_no_periodo(cliente):
    """30/12 (pedido do usuário): sem a coluna nem o minigráfico; a variação
    fica só no pódio, junto do preço."""
    html = cliente.get("/ranking").get_data(as_text=True)
    assert "celula-7d" not in html and "mini-sparkline" not in html
    assert "Preço no período" not in html
    podio = re.findall(r'<article class="podio-card.*?</article>', html, re.DOTALL)
    assert "Subiu 5,3% em 7 dias" in _texto(podio[0])
    assert "Caiu 1,2% em 7 dias" in _texto(podio[1])
    assert " em 7 dias" not in _texto(podio[2])  # sem preço guardado, nunca 0%


def test_ranking_com_medalhas_steam_em_cores_e_imagem_grande(cliente):
    """30/12 (pedido do usuário)."""
    html = cliente.get("/ranking").get_data(as_text=True)
    celulas = re.findall(r'<td role="cell" class="ranking-pos".*?</td>', html, re.DOTALL)
    assert len(celulas) >= 3
    for n, celula in enumerate(celulas, 1):
        # 01/01/2027 (pedido do usuário, com o print da FACEIT): pílula com o número
        # e a medalha em TODOS os lugares; do 4º em diante, a mesma cor. Dentro vai
        # o NOSSO ícone (a marca deles não entra).
        cor = min(n, 4)
        assert f"medalha-{cor}.svg" in celula and f"selo-lugar-{cor}" in celula
        assert _texto(celula).strip() == f"#{n}"
    fonte = (Path(server.__file__).parent / "templates" / "ranking.html").read_text(encoding="utf-8")
    assert "icone_1x" not in fonte and fonte.count("icone_grande") >= 3
    assert fonte.count('logo_steam("logo-steam")') == 2 and 'icone("steam")' not in fonte


def test_item_mostra_a_mesma_variacao_no_preco_e_no_botao_do_periodo(cliente):
    # 29/12 (pedido do usuário: datas demais): o preço segue o período do gráfico.
    html = cliente.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)").get_data(as_text=True)
    quadro = html[html.index("card-preco-steam"):][:1500]
    assert "Subiu 27,3% em 30 dias" in _texto(quadro) and "7 dias" not in _texto(quadro)
    sete = cliente.get("/item/AK-47%20%7C%20Redline%20(Field-Tested)?periodo=7").get_data(as_text=True)
    quadro = _texto(sete[sete.index("card-preco-steam"):][:1500])
    assert "Subiu 5,3% em 7 dias" in quadro and "30 dias" not in quadro
    nav = html[html.index('<nav class="item-historico-periodos"'):]
    nav = nav[:nav.index("</nav>")]
    assert "Subiu 5,3% em 7 dias" in _texto(nav) and "em 30 dias" in _texto(nav)
    # 40 dias de histórico não dizem nada sobre 90.
    assert "em 90 dias" not in _texto(nav)
    assert "Desgaste desta skin: de 0,10 a 0,70" in _texto(html)


def test_variacao_em_ingles(cliente):
    cliente.set_cookie("pref_idioma", "en")
    html = cliente.get("/ranking").get_data(as_text=True)
    assert "Up 5.3% in 7 days" in _texto(html)


def test_cores_da_pilula_do_ranking_sao_as_das_medalhas():
    """01/01/2027: a pílula (CSS) e a medalha (SVG gerado) usam a mesma cor, e o
    número lê bem sobre o fundo translúcido, a 35% (4,5:1 ou mais)."""
    import importlib.util
    raiz = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("gerar_marca_svg", raiz / "scripts" / "gerar_marca_svg.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    css = (Path(server.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")

    def luz(cor):
        canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in canais]
        return .2126 * r + .7152 * g + .0722 * b

    def mistura(a, b, parte):
        return "#" + "".join(f"{round(int(a[i:i + 2], 16) * parte + int(b[i:i + 2], 16) * (1 - parte)):02X}" for i in (1, 3, 5))

    for lugar, cor in mod.CORES_LUGAR.items():
        nome = "--lugar-demais" if lugar == 4 else f"--lugar-{lugar}"
        assert f"{nome}: {cor};" in css
        fundo, numero = mistura(cor, "#101115", .35), mistura(cor, "#FFFFFF", .55)
        if lugar == 4:  # do 4º em diante, um cinza simples (pedido do usuário)
            fundo, numero = mistura(cor, "#101115", .14), cor
            canais = [int(cor[i:i + 2], 16) for i in (1, 3, 5)]
            assert max(canais) - min(canais) <= 16
        assert (luz(numero) + .05) / (luz(fundo) + .05) >= 4.5
    assert "color-mix(in srgb, var(--lugar) 35%, transparent)" in css


def test_selo_do_lugar_nao_compete_com_o_item():
    """01/01/2027 (pedido do usuário): selo pequeno e imagem do item maior; a sobra de
    largura vai para o item, e no celular estreito a imagem não cobre o selo."""
    css = (Path(server.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    bloco = css.split("/* 85. Lugar no Ranking", 1)[1]
    assert "height: 20px;" in bloco and "{ flex: none; width: 96px; min-width: 96px; height: 72px; }" in bloco
    assert "& .ranking-pos-celular:has(> .selo-lugar) { flex: none; min-width: 0; }" in bloco
    assert "thead th:nth-child(2) { width: auto; }" in bloco
