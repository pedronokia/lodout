"""Área da conta (27/12): imagem no Histórico, nome curto em inglês e texto sem repetição."""
from pathlib import Path

import pytest

from lodout.public_site import catalogo, db, user_portfolio, user_vendidos
from lodout.public_site.server import create_app
from tests.test_watchlist_routes import _login

SID = "76561198000000000"
RAIZ = Path(__file__).resolve().parents[1] / "lodout" / "public_site"
CSS = (RAIZ / "static" / "style.css").read_text(encoding="utf-8")
CONTA = CSS[CSS.index("/* Conta (27/12)"):]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "public_site.db")
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    _login(c, monkeypatch, SID)
    return c


def test_historico_mostra_a_imagem_do_item_vendido(client, monkeypatch):
    monkeypatch.setattr(catalogo, "metadados",
                        lambda nomes: {"Clutch Case": {"icon": "abc123", "raridade": ""}})
    user_vendidos.adicionar(SID, "Clutch Case", 3.0, 5.0, 2)
    user_vendidos.adicionar(SID, "Item Sem Imagem", 3.0, 5.0, 1)
    html = client.get("/conta/historico").get_data(as_text=True)
    assert html.count('class="icone-item"') == 1
    assert "/icone/abc123" in html
    assert "Lucro somado das vendas" not in html   # já está no quadro de cima


def test_nome_do_item_em_ingles_vem_sem_o_desgaste(client):
    user_portfolio.add_position(SID, "AK-47 | Redline (Field-Tested)", 10.0, 1)
    client.set_cookie("pref_idioma", "en")
    html = client.get("/conta").get_data(as_text=True)
    assert '>AK-47 | Redline</span>' in html


def test_recompensa_desbloqueada_nao_repete_a_barra_cheia():
    modelo = (RAIZ / "templates" / "conta_recompensas.html").read_text(encoding="utf-8")
    assert '{% if not b.desbloqueada %}<progress class="recompensa-progresso-barra"' in modelo


def test_dourado_fora_dos_filtros_e_barras_da_conta():
    bloco = CONTA[:CONTA.index("/* Celular pequeno")]
    assert "var(--ouro)" not in bloco and "var(--accent)" not in bloco
    assert ".historico-chip, .historico-ordem-pill).ativo { border-color: transparent; background: var(--toque-forte)" in bloco


def test_venda_sugerida_aparece_em_cada_item_da_lista(client, monkeypatch):
    from lodout.public_site import account
    user_portfolio.add_position(SID, "AK-47 | Redline (Field-Tested)", 10.0, 1)
    monkeypatch.setattr(account, "_venda_sugerida", lambda row: {
        "valor_fmt": "R$ 60,00", "copiar": "60,00", "texto": "Preço típico de 30 dias."})
    html = client.get("/conta").get_data(as_text=True)
    assert '<span class="conta-tile-venda" data-tile-venda><span>Vender por</span> <strong>R$ 60,00</strong>' in html
    monkeypatch.setattr(account, "_venda_sugerida", lambda row: None)
    assert 'data-tile-venda hidden>' in client.get("/conta").get_data(as_text=True)


@pytest.mark.parametrize("borda", ["cobalto", "safira"])
def test_borda_azul_nao_segue_o_dourado_do_tema(borda):
    regra = CSS[CSS.index(f".avatar-borda-{borda},"):]
    regra = regra[:regra.index("}")]
    assert "--accent" not in regra and "--ouro" not in regra


def test_favorito_sem_alerta_nao_repete_o_aviso(client):
    from lodout.public_site import user_watchlist
    user_watchlist.add_item(SID, "Clutch Case")
    assert "linha-sem-alerta" in client.get("/conta/favoritos").get_data(as_text=True)
    user_watchlist.update_rules(SID, "Clutch Case", {"price_below": 5.0})
    assert "linha-sem-alerta" not in client.get("/conta/favoritos").get_data(as_text=True)


def test_discord_depois_da_lista_e_desgaste_embaixo_do_nome(client):
    from lodout.public_site import user_watchlist
    user_watchlist.add_item(SID, "AK-47 | Redline (Field-Tested)")
    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert html.index("tabela-conta-lista") < html.index("alerta-discord")
    assert '<span class="titulo-desgaste">(Testada em Campo)</span>' in html


def test_novidades_vazias_ficam_numa_linha(client):
    from lodout.public_site import user_watchlist
    user_watchlist.add_item(SID, "Clutch Case")
    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert "fav-mudou-vazio" in html
    assert '<h2 class="visualmente-oculto" id="novidades-titulo">' in html


def test_linha_da_raridade_e_reta():
    # Pedido do usuário (28/12): os cantos de baixo arredondados faziam a
    # linha colorida subir nas pontas.
    from pathlib import Path
    from lodout.public_site import server
    css = (Path(server.__file__).parent / "static" / "style.css").read_text("utf-8")
    regra = css.split("/* 44. Linha da raridade")[1].split("}")[0]
    for classe in (".conta-insp-palco", ".cartao-item-imagem", ".podio-palco",
                   ".icone-item-quadro-com-imagem", ".item-veja-imagem",
                   ".item-desgaste-chip.atual"):
        assert classe in regra
    assert "border-bottom-left-radius: 0" in regra
    assert "border-bottom-right-radius: 0" in regra


# ── 4ª rodada (28/12): detalhes numa folha no celular ─────────────────────

CONTA_JS = (RAIZ / "static" / "conta.js").read_text(encoding="utf-8")


def test_detalhes_do_item_abrem_por_cima_no_celular(client):
    user_portfolio.add_position(SID, "Clutch Case", None, 1)
    html = client.get("/conta").get_data(as_text=True)
    assert 'data-insp-fechar aria-label="Fechar" hidden' in html
    assert "Toque num item para ver os detalhes." in html
    assert 'insp.setAttribute("popover", "auto")' in CONTA_JS
    rodada = CSS.split("/* 46. Conta, 4ª rodada")[1]
    assert ".conta-inspector[popover]:not(:popover-open) { display: none; }" in rodada


def test_preencher_agora_usa_a_grade_e_nao_a_tabela_escondida():
    # A tabela fica escondida: focar um campo dela não fazia nada.
    bloco = CONTA_JS.split('querySelector("[data-preencher]")')[1][:900]
    assert 'selecionarNaGrade(alvo.closest("tr"), true)' in bloco
    assert 'addEventListener("conta:selecionar"' in CONTA_JS


def test_favorito_sem_alerta_convida_a_criar(client):
    from lodout.public_site import user_watchlist
    user_watchlist.add_item(SID, "Clutch Case")
    assert "Criar alerta<" in client.get("/conta/favoritos").get_data(as_text=True)
    user_watchlist.update_rules(SID, "Clutch Case", {"price_below": 5.0})
    html = client.get("/conta/favoritos").get_data(as_text=True)
    assert "Editar alertas<" in html and "Criar alerta<" not in html


def test_borda_bloqueada_diz_isso_uma_vez():
    modelo = (RAIZ / "templates" / "conta_recompensas.html").read_text(encoding="utf-8")
    assert modelo.count("{{ t('Bloqueada') }}") == 1


def test_cartao_da_conta_nunca_termina_vazio(client):
    """30/12: a última linha diz o anúncio, a venda, o empate ou o que falta."""
    import re
    from lodout.public_site import user_store
    base = {"quantity": 1, "source": "steam"}
    user_store.save_user_json(SID, "portfolio", [
        {**base, "name": "Caixa A", "cost": 10.0, "fora_desde": 1.0, "anunciado": True, "anuncio_preco": 14.5},
        {**base, "name": "Caixa B", "cost": 10.0},
        {**base, "name": "Caixa C", "cost": None}])
    corpo = client.get("/conta").data.decode("utf-8")
    linhas = [" ".join(re.sub(r"<[^>]+>", " ", x).split())
              for x in re.findall(r'class="conta-tile-venda"(?![^>]*hidden)[^>]*>(.*?</strong>)', corpo)]
    assert linhas == ["Anunciado por R$ 14,50", "Empate R$ 11,50", "Falta quanto pagou"]


def test_conta_sem_lucro_de_hoje():
    """30/12 (pedido do usuário): "Todas essas informações do lucro hoje" saem."""
    from lodout.public_site import account
    assert not [k for k in account._textos_totais({"pnl": 4.65, "pnl_pct": 3.4}) if k.startswith("lucro")]


def test_selos_da_conta_so_com_simbolo_e_nome_para_leitor_de_tela():
    fonte = (Path(__file__).parents[1] / "lodout/public_site/templates/conta.html").read_text(encoding="utf-8")
    for chave, icone, texto in (("anunciado", "etiqueta-cheia", "Anunciado"), ("fora", "saiu", "Fora")):
        selo = fonte.split(f'class="conta-tile-tag conta-tile-tag-{chave}"', 1)[1].split("{% e", 1)[0]
        assert f"title=\"{{{{ t('{texto}') }}}}\"" in selo and f'icone("{icone}")' in selo
        assert f"<span class=\"visualmente-oculto\">{{{{ t('{texto}') }}}}</span>" in selo
