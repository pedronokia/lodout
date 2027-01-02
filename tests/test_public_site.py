"""Testes do site público (Fase 1) -- servidor (Flask test client) + worker.

Sem rede: `server.py` só lê `scan_store`, nunca fala com a Steam. Os
testes de `worker.py` mockam `scan_engine.run_full_scan`.
"""
from __future__ import annotations

import html
import json
import re
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from werkzeug.security import generate_password_hash

from tests.css_contract import css_text as css_contract_text

from lodout import ranking, scan_store, signals
from lodout.public_site import (
    changelog, charts, erro_stats, fmt, icon_cache, latencia, rate_limit,
    scan_progress, user_store, visits, worker, worker_alert,
)
from lodout.public_site import server
from lodout.public_site.server import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    # Enable auto_reload on the jinja environment (created during create_app)
    app.jinja_env.auto_reload = True
    # Clear template cache
    app.jinja_env.cache = {}
    return app.test_client()


def _salva_scan(tmp_path, monkeypatch, resultados, category="Facas"):
    # Captura a funcao ORIGINAL antes do monkeypatch -- referenciar
    # `scan_store.load_last_scan` de dentro da funcao, depois de
    # patcheado, chamaria a propria funcao (auto-referencia infinita).
    original_load = scan_store.load_last_scan
    p = tmp_path / "scanner_last.json"
    scan_store.save_last_scan(category, resultados, path=p)
    
    def _patched_load():
        return original_load(path=p)
    
    monkeypatch.setattr(scan_store, "load_last_scan", _patched_load)


# ── server: / ────────────────────────────────────────────────

def test_index_sem_scan_mostra_vazio(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "A lista aparece ao fim da primeira coleta" in body
    assert 'href="/status">Ver status da coleta</a>' in body


def test_navegacao_principal_indica_pagina_atual(client):
    body = client.get("/metodo").data.decode("utf-8")
    nav = body.split('class="nav-principal"', 1)[1].split("</nav>", 1)[0]
    assert 'href="/metodo" aria-current="page">Método</a>' in nav
    assert 'href="/faq"' in nav


def test_navegacao_inferior_do_celular(client):
    # item #20: barra fixa na base, só visível abaixo de 640px (o CSS
    # esconde; aqui conferimos que o markup e o estado atual existem).
    body = client.get("/ranking").data.decode("utf-8")
    nav = body.split('class="nav-inferior"', 1)[1].split("</nav>", 1)[0]
    assert 'href="/ranking" aria-current="page"' in nav
    assert 'href="/metodo"' in nav
    assert 'href="/faq"' in nav
    # 30/12 (pedido do usuário): Catálogo no lugar do Status (fica no rodapé).
    assert 'href="/catalogo"' in nav and 'href="/status"' not in nav
    assert "icone-ui-inicio" in nav
    assert "icone-ui-ranking" in nav
    # 28/12 (pedido do dono): Mercado no lugar de Avaliar.
    assert 'href="/mercado"' in nav and "icone-ui-mercado" in nav
    assert 'href="/avaliar"' not in body.split("<footer", 1)[0]


def test_rodape_mostra_grade_por_categoria(client):
    """Achado 2026-11-03: a 1a versão em grid de 3 colunas ("Explorar"/
    "Entenda"/"Mais") tinha uma caixa de destaque estranha no link da
    página atual e virava 2 colunas desalinhadas no celular -- revertida
    pra lista simples. Rodada 3 (pedido novo, referência apple.com) traz
    a grade de volta com os dois problemas corrigidos: aria-current é só
    semântico aqui (sem classe/estilo específico ligado a ele -- ver
    teste abaixo) e o CSS força 1 coluna no celular."""
    body = client.get("/").data.decode("utf-8")
    rodape = body.split("<footer", 1)[1]
    assert 'href="/privacidade"' in rodape
    assert 'href="/ranking"' in rodape
    # 05/12 (repositório privado): sem links para o GitHub.
    assert "Sugerir melhoria" not in rodape and "github.com" not in rodape
    assert 'class="rodape-nav"' in rodape
    # 11/12 (rodapé compacto, pedido do usuário): "Mais" saiu; os links
    # legais foram para a barra de baixo (teste em test_identidade.py).
    assert rodape.count('class="rodape-nav-grupo') == 3


def test_rodape_link_da_pagina_atual_nao_tem_classe_propria(client):
    """Acompanha o achado 2026-11-03 (ver teste acima): aria-current no
    rodapé não pode carregar nenhuma classe/estilo próprio -- foi o
    "fundo + box-shadow só nele" que lia como bug da vez passada. Fica
    puramente semântico pra leitor de tela. Desde 11/12 a Início não está
    mais no rodapé (fica no topo): o teste usa o Método."""
    body = client.get("/metodo").data.decode("utf-8")
    rodape = body.split("<footer", 1)[1]
    tag = re.search(r'<a\b[^>]*aria-current="page"[^>]*>', rodape)
    assert tag, "esperava um link com aria-current no rodapé"
    assert "class=" not in tag.group(0)


def test_movimento_reduzido_respeitado_no_css_e_no_botao_de_topo(client):
    css = client.get("/static/style.css").data.decode("utf-8")
    js = client.get("/static/app.js").data.decode("utf-8")
    assert "@media (prefers-reduced-motion:reduce)" in css
    assert '(prefers-reduced-motion: reduce)' in js
    assert 'behavior: reduzirMovimento ? "auto" : "smooth"' in js


def test_contraste_muted_e_alvos_do_cabecalho(client):
    css = client.get("/static/style.css").data.decode("utf-8")
    root = re.search(r":root\s*\{([^}]*)\}", css)
    assert root
    tokens = dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})", root.group(1)))

    def luminancia(cor):
        canais = [int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        canais = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
                  for v in canais]
        return 0.2126 * canais[0] + 0.7152 * canais[1] + 0.0722 * canais[2]

    frente = luminancia(tokens["text-muted"])
    fundo = luminancia(tokens["surface-hover"])
    contraste = (max(frente, fundo) + 0.05) / (min(frente, fundo) + 0.05)

    assert contraste >= 4.5
    assert re.search(r"\.conta-link-entrar\s*\{[^}]*min-height:\s*44px", css)
    assert re.search(
        r"\.topo-linha\s*>\s*\.nav-principal\s*\{\s*grid-column:\s*1\s*/\s*-1;\s*grid-row:\s*2;?\s*\}",
        css,
    )


def test_index_tabela_wrap_focavel_por_teclado(client, monkeypatch, tmp_path):
    """Achado 2026-11-02 (pesquisa de acessibilidade): `.tabela-wrap` tem
    overflow-x: auto (rola a tabela em telas estreitas), mas sem
    role="region"/tabindex/aria-label não dava pra focar e rolar só com
    teclado -- só mouse/touch."""
    resultados = [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert 'class="tabela-wrap" role="region" tabindex="0" aria-label="Tabela de itens recomendados, com rolagem lateral"' in body


def test_index_nao_exibe_visitas_no_rodape_publico_mas_registra_para_o_admin(client, monkeypatch, tmp_path):
    p = tmp_path / "visitas.json"
    monkeypatch.setattr(visits, "_DEFAULT_PATH", p)
    visits.registrar(p, now=time.time())
    visits.registrar(p, now=time.time() + 5)

    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    # 14/12: contador de visitas saiu do rodapé público e fica só no /admin.
    assert "visitas hoje" not in body
    assert visits.total(p) == 3
    assert 'title="Lodout ' in body


def test_index_tem_popover_legenda_raridade(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'class="popover-legenda"' in body
    popover = body.split('class="popover-legenda"', 1)[1].split("</details>", 1)[0]
    assert "Cores da borda" in popover
    for classe, rotulo in [
        ("raridade-consumer", "Nível Consumidor"),
        ("raridade-industrial", "Nível Industrial"),
        ("raridade-milspec", "Nível Militar"),
        ("raridade-restricted", "Restrito"),
        ("raridade-classified", "Secreto"),
        ("raridade-covert", "Oculto"),
        ("raridade-dourado", "faca, luva ou contrabando"),
    ]:
        assert classe in popover
        assert rotulo in popover


def test_index_sem_scan_nao_mostra_popover_legenda(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    body = client.get("/").data.decode("utf-8")
    assert "popover-legenda" not in body


def test_index_mostra_resumo_do_dia_com_alta_e_queda(client, monkeypatch, tmp_path):
    # item #19 da lista de melhorias -- mesma fonte (snapshot do Top 20)
    # já usada no Ranking, agora também na home.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [{"ts": 1000.0, "items": [
            {"name": "X", "score": 90, "position": 1},
            {"name": "Y", "score": 20, "position": 2},
        ]}])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: {"ts": 900.0, "items": [
            {"name": "X", "score": 60, "position": 1},
            {"name": "Y", "score": 50, "position": 2},
        ]})
    body = client.get("/").data.decode("utf-8")
    # 14/12 (pedido do usuário): barra de status na Home mostra só
    # "Próxima atualização em aproximadamente X horas", sem o resumo do Top 20.
    assert 'class="resumo-do-dia"' not in body
    assert 'class="movimentos-do-dia"' not in body


def test_index_resumo_do_dia_mostra_mesmo_sem_mudanca_de_nota(client, monkeypatch, tmp_path):
    # 14/12 (pedido do usuário): resumo do Top 20 saiu da barra da Home
    # (mantido na página /ranking).
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [{"ts": 1000.0, "items": [
            {"name": "X", "score": 90, "position": 1},
            {"name": "Y", "score": 50, "position": 2},
        ]}])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: {"ts": 900.0, "items": [
            {"name": "X", "score": 90, "position": 1},
        ]})
    body = client.get("/").data.decode("utf-8")
    assert 'class="resumo-do-dia"' not in body
    assert "movimentos-do-dia" not in body


def test_index_movimentos_do_dia_removido_da_home(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [{"ts": 1000.0, "items": [
            {"name": "A1", "score": 50, "position": 1},
            {"name": "A2", "score": 58, "position": 2},
        ]}])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: {"ts": 900.0, "items": [
            {"name": "A1", "score": 45, "position": 1},
            {"name": "A2", "score": 50, "position": 2},
        ]})
    body = client.get("/").data.decode("utf-8")
    assert 'class="movimentos-do-dia"' not in body
    assert "Maiores mudanças de nota hoje" not in body


def test_index_resumo_do_dia_some_com_filtro_ativo(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [{"ts": 1000.0, "items": [
            {"name": "X", "score": 90, "position": 1},
        ]}])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: {"ts": 900.0, "items": [
            {"name": "X", "score": 60, "position": 1},
        ]})
    body = client.get("/catalogo?nota_min=50").data.decode("utf-8")
    assert "resumo-do-dia" not in body


def test_index_resumo_do_dia_some_na_pagina_2(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": f"Item {i}", "score": 100 - i, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(15)
    ])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [{"ts": 1000.0, "items": [
            {"name": "X", "score": 90, "position": 1},
        ]}])
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: {"ts": 900.0, "items": [
            {"name": "X", "score": 60, "position": 1},
        ]})
    body = client.get("/catalogo?pagina=2").data.decode("utf-8")
    assert "resumo-do-dia" not in body


def test_index_mostra_hero_destaque_com_maior_nota(client, monkeypatch, tmp_path):
    """14/12 (pedido do usuário): Destaque do dia saiu da Home para a vitrine
    entrar já na primeira dobra, ordenada pela maior nota primeiro."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item Baixo", "score": 40, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item Alto", "score": 95, "price": 2.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 10,
                        "label": "Preço baixo (+10)"}]},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "hero-destaque" not in body
    assert body.index("Item Alto") < body.index("Item Baixo")
    assert ">95<" in body
    assert 'href="/item/Item%20Alto"' in body


def test_index_hero_destaque_some_com_filtro_ativo(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?nota_min=50").data.decode("utf-8")
    assert "hero-destaque" not in body


def test_index_hero_destaque_some_na_pagina_2(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": f"Item {i}", "score": 100 - i, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(15)
    ])
    body = client.get("/catalogo?pagina=2").data.decode("utf-8")
    assert "hero-destaque" not in body


def test_index_hero_destaque_some_ordenado_por_preco(client, monkeypatch, tmp_path):
    # candidatos_pagina[0] só é "o maior nota" quando a ordenação é por
    # nota -- ordenado por preço, o primeiro item pode ter qualquer nota.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ordenar=preco").data.decode("utf-8")
    assert "hero-destaque" not in body


def test_index_hero_destaque_some_sem_candidato(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [])
    body = client.get("/").data.decode("utf-8")
    assert "hero-destaque" not in body


def test_index_hero_destaque_tem_anel_da_nota_e_preco(client, monkeypatch, tmp_path):
    """14/12: cada cartão da vitrine exibe o anel da nota e o preço limpo."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item Alto", "score": 95, "price": 2.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'class="cartao-item-nota nota-alta"' in body
    assert 'class="nota-anel"' in body
    assert '<span class="cartao-item-nota-numero" aria-hidden="true">95</span>' in body
    assert "R$ 2,00" in body


def test_index_vitrine_de_cards_e_o_modo_padrao(client, monkeypatch, tmp_path):
    """Rodada 2: a home abre na Vitrine (grade de cards com imagem
    grande); a tabela continua inteira em ?ver=lista."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "icon": "skin-icon-hash", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert '<ul class="grade-cards"' in body
    assert 'class="cartao-item' in body
    assert 'class="cartao-item-nome"' in body
    assert 'class="cartao-item-imagem-link"' in body
    assert 'class="cartao-item-nota nota-alta"' in body
    assert '<table class="tabela-candidatos tabela-itens"' not in body
    assert "Deslize a tabela para ver mais colunas" not in body


def test_index_vitrine_so_os_6_primeiros_cards_carregam_eager(
        client, monkeypatch, tmp_path):
    # item de performance 2026-11-09: a primeira fileira da Vitrine (até
    # 6 cards, cobre qualquer largura) não pode ter loading="lazy" --
    # medido ao vivo que o LCP era sempre um cartao-item-icon da
    # primeira fileira, e lazy atrasava justamente essa imagem. Os
    # demais, fora da tela inicial, continuam lazy.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": f"Item {i}", "score": 100 - i, "price": 1.0,
         "icon": f"hash{i}", "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []}
        for i in range(8)
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert body.count('class="cartao-item-icon"') == 8
    assert body.count('class="cartao-item-icon" src="/icone/') > 0
    partes = body.split('class="cartao-item-icon"')[1:]
    for i, parte in enumerate(partes):
        esperado = "eager" if i < 6 else "lazy"
        # Até o fim da própria tag <img> (o srcset por largura, 27/11,
        # deixou a tag mais longa que os 200 caracteres de antes).
        tag = parte[:parte.index(">")]
        assert f'loading="{esperado}"' in tag, (
            f"card {i}: esperava loading={esperado!r}")


def test_index_modo_lista_mostra_a_tabela_e_nao_a_vitrine(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert '<table role="grid" class="tabela-candidatos tabela-itens">' in body
    assert "Deslize a tabela para ver mais colunas" in body
    assert '<ul class="grade-cards"' not in body
    assert 'class="cartao-item' not in body


def test_index_seletor_de_visao_preserva_os_filtros(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get(
        "/catalogo?categoria=Rifles&nota_min=70").data.decode("utf-8")
    barra = body.split('class="barra-visao"', 1)[1].split("</nav>", 1)[0]
    hrefs = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', barra)]
    # O seletor Vitrine/Lista saiu da barra em 15/12 (702eaaa3; aceito pelo
    # usuário em 18/12): nenhum link da barra troca para a Lista.
    assert hrefs
    assert all(
        parse_qs(urlsplit(h).query).get("ver") != ["lista"] for h in hrefs)

    for href in hrefs:
        query = parse_qs(urlsplit(href).query)
        assert query["categoria"] == ["Rifles"]
        assert query["nota_min"] == ["70.0"]
        assert query["ver"] in (["vitrine"], ["lista"])
    # A ordenação na Vitrine aparece como links próprios, também com ver.
    assert "Ordenar por:" in barra
    assert 'aria-current="page"' in barra


def test_index_guarda_modo_de_visao_em_cookie(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    resp = client.get("/catalogo?ver=lista")
    cookie = resp.headers.get("Set-Cookie", "")
    assert "pref_ver=lista" in cookie
    assert "Max-Age=31536000" in cookie
    assert "SameSite=Lax" in cookie

    # Sem ?ver na URL, o cookie decide -- a próxima visita continua Lista.
    body = client.get("/catalogo").data.decode("utf-8")
    assert '<table role="grid" class="tabela-candidatos tabela-itens">' in body


def test_index_ver_invalido_cai_na_vitrine(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    body = client.get("/catalogo?ver=tabela").data.decode("utf-8")
    assert '<ul class="grade-cards"' in body
    assert '<table class="tabela-candidatos tabela-itens"' not in body


def test_index_com_scan_lista_candidato(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço baixo (+20)"}]},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Testada em Campo" in body  # localize_name traduziu
    assert "R$" in body
    assert "85" in body


def test_index_exibe_miniatura_e_separa_acoes_do_nome(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "icon": "skin-icon-hash", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])

    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = re.search(
        r'<td class="celula-item"[^>]*>(.*?)</td>', body, re.DOTALL).group(1)
    principal = re.search(
        r'<div class="celula-item-principal">(.*?)</div>',
        celula, re.DOTALL).group(1)
    acoes = re.search(
        r'<div class="celula-item-acoes">(.*?)</div>',
        celula, re.DOTALL).group(1)

    # 23/12 (decisão do usuário): sem a cor da coleta, a raridade vem dos
    # arquivos do jogo -- a Redline é Classified (Secreto).
    assert 'class="icone-item-quadro icone-item-quadro-com-imagem raridade-classified"' in principal
    assert 'src="/icone/skin-icon-hash.webp?v=3&amp;tam=96"' in principal  # 96 px desde 06/12 (quadro de 50 px)
    assert 'class="icone-item"' in principal
    assert "link-item" in principal
    assert "menu-acoes-item" in acoes
    assert "Copiar nome" in acoes
    assert "Copiar link" in acoes
    assert "SteamDB" in acoes
    assert "Detalhes" in acoes
    assert "checkbox-comparar" in acoes
    assert "botao-favorito" in acoes


def test_index_borda_de_raridade_tem_explicacao_no_title(
        client, monkeypatch, tmp_path):
    """achado 2026-11-07: a borda colorida de raridade (cor oficial do
    CS2) não tinha nenhuma explicação na tela -- quem não manja das
    cores via só uma borda sem significado. O `title` (hover) cobre
    quem usa mouse; a explicação completa fica no glossário."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "icon": "skin-icon-hash", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "name_color": "EB4B4B"},
    ])

    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    principal = re.search(
        r'<div class="celula-item-principal">(.*?)</div>',
        body, re.DOTALL).group(1)

    assert "raridade-covert" in principal
    assert 'title="Raridade: Oculto (vermelho)"' in principal


def test_index_sem_raridade_nao_tem_classe_nem_title(
        client, monkeypatch, tmp_path):
    """Sem a cor da coleta e fora dos arquivos do jogo (nome que a base de
    skins não conhece), nenhuma raridade: nunca palpite."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item Inventado | Sem Base (Field-Tested)", "score": 85,
         "price": 50.0, "icon": "skin-icon-hash", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])

    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    principal = re.search(
        r'<div class="celula-item-principal">(.*?)</div>',
        body, re.DOTALL).group(1)

    assert "raridade-" not in principal
    assert "Raridade:" not in principal


def test_raridade_sem_cor_da_coleta_vem_dos_arquivos_do_jogo(
        client, monkeypatch, tmp_path):
    """23/12 (decisão do usuário): quando a coleta não traz a cor, a
    exibição completa a raridade pelos arquivos do jogo (`tradeup_base`) e
    faca/luva (★) fica dourada. Só exibição: a cor da coleta, quando
    existe, continua mandando, e nota e ordem não mudam."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "icon": "a", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "★ Karambit | Fade (Factory New)", "score": 80,
         "price": 5000.0, "icon": "b", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AWP | Asiimov (Field-Tested)", "score": 75,
         "price": 400.0, "icon": "c", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "name_color": "4B69FF"},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celulas = re.findall(
        r'<div class="celula-item-principal">(.*?)</div>', body, re.DOTALL)
    por_nome = {}
    for c in celulas:
        for nome in ("Redline", "Karambit", "Asiimov"):
            if nome in c:
                por_nome[nome] = c
    assert "raridade-classified" in por_nome["Redline"]
    assert "raridade-dourado" in por_nome["Karambit"]
    # A cor da coleta vence a base (Asiimov é Covert no jogo).
    assert "raridade-milspec" in por_nome["Asiimov"]
    assert "raridade-covert" not in por_nome["Asiimov"]
    # A ordem segue a nota.
    assert body.index("Redline") < body.index("Karambit") < body.index("Asiimov")


def test_raridade_faca_luva_usa_quality_id_nao_cor_covert(
        client, monkeypatch, tmp_path):
    """achado 2026-11-07, bug real visto em produção (Ranking, "Sport
    Gloves | Big Game" com borda vermelha em vez de dourada): facas e
    luvas (quality_id="unusual", prefixo ★) chegam da Steam com
    name_color/rarity_id IDÊNTICOS aos de uma skin Covert comum --
    valores reais checados numa Karambit e numas Sport Gloves de
    verdade (lodout.steam_api.get_market_page_data, request único).
    Sem checar quality_id ANTES do mapa de cor/raridade, toda faca/luva
    do site saía com borda vermelha."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "★ Karambit | Doppler (Factory New)", "score": 90,
         "price": 2000.0, "icon": "hash", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "name_color": "eb4b4b", "rarity_id": "Rarity_Ancient_Weapon",
         "quality_id": "unusual"},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    principal = re.search(
        r'<div class="celula-item-principal">(.*?)</div>',
        body, re.DOTALL).group(1)
    assert "raridade-dourado" in principal
    assert "raridade-covert" not in principal


def test_index_reserva_espaco_da_miniatura_sem_hash(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item sem imagem", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])

    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = re.search(
        r'<td class="celula-item"[^>]*>(.*?)</td>', body, re.DOTALL).group(1)

    assert 'class="icone-item-quadro"' in celula
    assert 'class="icone-item-placeholder"' in celula
    assert 'class="icone-item"' not in celula


def test_index_explicita_escala_da_nota_e_rotulo_textual_de_risco(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço baixo (+20)"}]},
    ])
    body = client.get("/").data.decode("utf-8")

    # A escala não aparece no texto desde 20/11 (pedido do usuário).
    assert "0 a 100" not in body and "0\u2013100" not in body and "/100" not in body
    assert "home-tese-aviso" not in body
    assert "Não é afiliado à Valve nem recomendação de investimento." in body
    # Risco baixo é o caso comum: sem coluna nem selo (era uma coluna
    # inteira repetindo "Baixo" em toda linha) -- e sem a frase que
    # explica um selo que não aparece (2026-11-14).
    assert 'class="selo-risco' not in body
    assert "O selo de risco aponta" not in body


def test_index_explica_selo_de_risco_quando_ele_aparece(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "medium"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'class="selo-risco' in body
    assert "possibilidade de uma alta rápida e artificial do preço" in body


def test_index_nota_no_teto_mostra_margem_alem_de_100(client, monkeypatch, tmp_path):
    # Soma dos deltas = 84 sobre a base 50 -> nota crua 134, cortada em
    # 100. Achado de auditoria da nota, 2026-11-04: sem a margem, esse
    # item e outro bem menos bom que também bateu 100 ficavam idênticos
    # na tela.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 100, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 84,
                       "label": "Preço muito abaixo do típico (+84)"}]},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert '<span class="nota-margem"' in celula
    assert ">+34</span>" in celula


def test_index_nota_no_piso_mostra_margem_abaixo_de_0(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 0, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": -84,
                       "label": "Preço muito acima do típico (-84)"}]},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert '<span class="nota-margem"' in celula
    assert ">-34</span>" in celula


def test_index_nota_sem_corte_nao_mostra_margem(client, monkeypatch, tmp_path):
    # score=70 bate exatamente com a soma do breakdown (50+20) -- não
    # houve corte nenhum, então não aparece margem nenhuma.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço abaixo do típico (+20)"}]},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert "nota-margem" not in celula


def test_index_confianca_baixa_vira_selo_ao_lado_da_nota(client, monkeypatch, tmp_path):
    # achado 2026-11-04: signals.data_quality() era calculado a cada
    # scan e nunca exibido -- um item com pouco histórico calculava a
    # MESMA nota que um com dado rico, sem nenhum aviso.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "data_quality": {"confidence": 0.1, "n": 3, "age_days": 60.0,
                          "level": "low", "label": "Confiança low"}},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert 'class="selo-confianca-baixa selo-dado-botao"' in celula
    assert "icone-ui-dado-limitado" in celula
    assert ">Dado limitado</span>" in celula
    # O texto abre ao tocar no selo (popover), não só no `title`.
    assert 'popovertarget="selo-dado-lista-x"' in celula
    assert 'id="selo-dado-lista-x" popover' in celula
    # Texto por falta (11/12), sem "histórico da Steam".
    assert "Histórico de preço curto: 3 pontos de preço." in celula
    assert "60 dias atrás" in celula
    assert "da Steam" not in celula


def test_index_confianca_alta_nao_mostra_selo(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "data_quality": {"confidence": 0.9, "n": 180, "age_days": 1.0,
                          "level": "high", "label": "Confiança high"}},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert "confianca-baixa" not in celula


def test_index_sem_historico_nenhum_mostra_selo_com_texto_proprio(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "data_quality": {"confidence": 0.0, "n": 0, "age_days": None,
                          "level": "none", "label": "sem dados"}},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert 'class="selo-confianca-baixa selo-dado-botao"' in celula
    assert "Sem histórico de preço guardado para este item." in celula


def test_index_risco_medio_vira_selo_ao_lado_da_nota(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "medium"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    celula = body.split('class="celula-nota"', 1)[1].split("</td>", 1)[0]
    assert 'class="selo-risco risco-medium" aria-label="Risco médio"' in celula
    assert ">Risco médio</span>" in celula


def test_index_resume_um_motivo_e_preserva_fatores_completos(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item de teste", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [
             {"factor": "um", "delta": 20, "label": "Preço baixo"},
             {"factor": "dois", "delta": 15, "label": "Boa liquidez"},
             {"factor": "tres", "delta": 10, "label": "Caixa descontinuada"},
         ]},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")

    assert '<main id="conteudo" class="pagina-inicial">' in body
    assert "Preço baixo" in body
    assert '<li class="delta-positivo">Boa liquidez</li>' in body
    assert "<li class=\"delta-positivo\">Caixa descontinuada</li>" in body


def test_index_organiza_filtros_no_celular_e_avisa_rolagem_da_tabela(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item de teste", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")

    assert '<div class="filtros-numericos">' in body
    assert "Deslize a tabela para ver mais colunas" in body


def test_index_exibe_cartoes_mobile_com_rotulos_e_historico_acessivel(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "Caixa de teste",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço abaixo do típico"}]},
    ])
    monkeypatch.setattr(signals, "load_item_history", lambda name: [
        {"ts": "2026-10-28T12:00:00", "price": 48.0},
        {"ts": "2026-10-29T12:00:00", "price": 50.0},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    css = (client.application.root_path
           + "/static/style.css")
    from pathlib import Path
    css_text = css_contract_text(css)

    for label in ("Item", "Preço", "Histórico", "Nota", "Caixa/Cápsula",
                  "Por quê"):
        assert f'data-label="{label}"' in body
    assert "Deslize a tabela para ver mais colunas" in body
    assert 'aria-label="Ver histórico completo de AK-47 | Redline (Testada em Campo)"' in body
    assert ".pagina-inicial table.tabela-itens tbody tr" in css_text
    assert "grid-template-columns: repeat(2, minmax(0, 1fr))" in css_text


def test_index_marca_cabecalho_para_fixacao_no_desktop(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço baixo (+20)"}]},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")

    assert '<thead class="cabecalho-fixo">' in body


def test_index_filtros_ativos_removem_um_filtro_preservando_os_demais(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80,
         "price": 10.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    body = client.get(
        "/catalogo?categoria=Facas&nota_min=70&preco_max=20&q=AK-47"
        "&ordenar=preco&ver=lista&pagina=2").data.decode()
    hrefs = {
        filtro: parse_qs(urlsplit(html.unescape(href)).query)
        for filtro, href in re.findall(
            r'<a class="chip-filtro" data-filtro="([^"]+)" href="([^"]+)"',
            body)
    }

    assert set(hrefs) == {"categoria", "nota_min", "preco_max", "q"}
    for filtro, query in hrefs.items():
        assert filtro not in query
        assert query["ordenar"] == ["preco"]
        assert query["ver"] == ["lista"]
        assert "pagina" not in query
    assert hrefs["categoria"]["nota_min"] == ["70.0"]
    assert hrefs["categoria"]["preco_max"] == ["20.0"]
    assert hrefs["categoria"]["q"] == ["AK-47"]

    limpar = re.search(
        r'<a[^>]*id="limpar-filtros-ativos"[^>]*href="([^"]+)"', body)
    assert limpar
    query_limpa = parse_qs(urlsplit(html.unescape(limpar.group(1))).query)
    assert set(query_limpa) == {"ordenar", "ver"}


def test_chips_filtro_nome_acessivel_contem_o_texto_visivel(
        client, monkeypatch, tmp_path):
    """WCAG 2.5.3 (label in name) / axe label-content-name-mismatch, achado
    ao vivo em 01/12: o chip mostrava "Preço máximo: R$ 100,00" e tinha
    aria-label="Remover preço máximo" -- o nome acessível não continha o
    texto visível, então comando de voz e o axe falhavam. Agora o nome vem
    do conteúdo (sem aria-label) e a ação fica num span
    .visualmente-oculto, que entra no nome sem aparecer na tela."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80,
         "price": 10.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    body = client.get(
        "/catalogo?categoria=Facas&nota_min=70&preco_max=20&q=AK-47").data.decode()
    chips = re.findall(r'<a class="chip-filtro".*?</a>', body, flags=re.S)
    assert len(chips) == 4
    for chip in chips:
        assert "aria-label" not in chip
        assert ('<span class="visualmente-oculto">— remover filtro</span>'
                in chip)
        # Nome acessível = texto do conteúdo (o "×" é aria-hidden e sai);
        # texto visível = o mesmo, sem o span só de leitor de tela.
        nome = re.sub(r"<[^>]+>", "",
                      chip.replace('<span aria-hidden="true">×</span>', ""))
        visivel = " ".join(re.sub(
            r'<span class="visualmente-oculto">.*?</span>', "", nome,
            flags=re.S).split())
        assert visivel and visivel in " ".join(nome.split())


def test_index_sem_atalhos_de_filtro(client, monkeypatch, tmp_path):
    """Pedido do usuário 2026-11-09: remove as pílulas de atalho
    (nota/liquidez/preço) adicionadas na pesquisa de referência
    financeira (TradingView/Finviz) -- fora do site, sem resquício."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80,
         "price": 10.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "atalhos-filtro" not in body
    assert "Liquidez alta" not in body


def test_index_nunca_chama_rede(client, monkeypatch, tmp_path):
    """Garantia estrutural: nenhuma rota de server.py importa steam_api."""
    import lodout.public_site.server as srv
    assert not hasattr(srv, "steam_api")


# ── server: /api/recommendations ────────────────────────────

def test_api_recommendations_sem_scan(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    resp = client.get("/api/recommendations")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["candidatos"] == []
    assert data["ultimo_scan"]["categoria"] is None


def test_api_recommendations_com_scan(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item X", "score": 90, "price": 10.0, "case_label": "",
         "icon": "abc123", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item Y", "score": 40, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "high"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados, category="Caixas")
    resp = client.get("/api/recommendations")
    data = resp.get_json()
    assert data["ultimo_scan"]["categoria"] == "Caixas"
    nomes = [c["name"] for c in data["candidatos"]]
    # Item Y tem pump_risk "high" -- filtrado por buy_candidates (default
    # max_pump_risk="medium")
    assert nomes == ["Item X"]
    assert data["api_version"] == 1
    assert data["candidatos"][0]["icon_url"] == "/icone/abc123.webp?v=3"
    # icon_url_2x pede 384px (2x de 192) desde 2026-11-08 -- antes era
    # cópia do icon_url de 192px (perda de nitidez no hero/vitrine).
    assert (data["candidatos"][0]["icon_url_2x"]
            == "/icone/abc123.webp?v=3&tam=384")


def test_api_recommendations_nao_diz_a_fonte_do_preco(client, monkeypatch,
                                                     tmp_path):
    """06/12: cada item da API pública trazia `"fonte": "csmarket"`."""
    resultados = [{"name": "Item F", "score": 70, "price": 3.0,
                   "case_label": "", "pump_risk": {"level": "low"},
                   "breakdown": [], "fonte": "csmarket"}]
    _salva_scan(tmp_path, monkeypatch, resultados)
    data = client.get("/api/recommendations").get_json()
    assert [c["name"] for c in data["candidatos"]] == ["Item F"]
    assert "fonte" not in data["candidatos"][0]
    assert "csmarket" not in json.dumps(data).lower()


def test_api_recommendations_filtra_owned_vazio_sempre(client, monkeypatch,
                                                        tmp_path):
    """Site publico nao tem login: owned_names e' sempre vazio (ninguem
    'possui' nada), entao nenhum item e' descartado por posse."""
    resultados = [{"name": "Item Z", "score": 60, "price": 1.0,
                  "case_label": "", "pump_risk": {"level": "low"},
                  "breakdown": []}]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/api/recommendations")
    data = resp.get_json()
    assert [c["name"] for c in data["candidatos"]] == ["Item Z"]
    assert data["candidatos"][0]["icon_url"] is None


# ── server: /healthz ─────────────────────────────────────────

def test_healthz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.get_json() == {"ok": True}


# ── server: filtros/busca/ordenar/compacto ──────────────────

def test_index_busca_por_nome(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AWP | Asiimov (Field-Tested)", "score": 70, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/catalogo?q=redline")
    body = resp.data.decode("utf-8")
    assert "Redline" in body
    assert "Asiimov" not in body


def test_index_ordenar_por_preco(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Caro", "score": 90, "price": 100.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Barato", "score": 50, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/catalogo?ordenar=preco")
    body = resp.data.decode("utf-8")
    assert body.index("Barato") < body.index("Caro")


def test_index_cookie_ordenar_segue_secure_cookie_config(client):
    """achado 2026-11-01: `pref_ordenar` não tinha a flag `Secure`
    nenhuma, diferente do cookie de sessão (que já segue
    SESSION_COOKIE_SECURE, ligado em produção via
    PUBLIC_SITE_SECURE_COOKIES=1). `secure=True` fixo quebraria o dev
    local (http) -- por isso segue a MESMA config condicional, não um
    valor fixo."""
    resp = client.get("/catalogo?ordenar=preco")
    cookie = resp.headers.get("Set-Cookie", "")
    assert "pref_ordenar=preco" in cookie
    assert "Secure" not in cookie  # SESSION_COOKIE_SECURE=False no teste

    client.application.config["SESSION_COOKIE_SECURE"] = True
    resp2 = client.get("/catalogo?ordenar=preco")
    assert "Secure" in resp2.headers.get("Set-Cookie", "")


def test_index_nota_min_filtra(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Nota alta", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Nota baixa", "score": 30, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/catalogo?nota_min=50")
    body = resp.data.decode("utf-8")
    assert "Nota alta" in body
    assert "Nota baixa" not in body


def test_index_preco_max_filtra(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Caro", "score": 80, "price": 500.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Barato", "score": 50, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/catalogo?preco_max=10")
    body = resp.data.decode("utf-8")
    assert "Barato" in body
    assert "Caro" not in body


def test_index_liquidez_min_filtra(client, monkeypatch, tmp_path):
    """Pedido numa pesquisa de como outros sites de skin expõem
    liquidez (2026-11-02) -- "pelo menos X" usa a ordem de
    `_LIQUIDEZ_ORDEM` (pior pro melhor), não igualdade exata."""
    resultados = [
        {"name": "Item muito líquido", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "liquidity_depth": {"band": "muito_liquido"}},
        {"name": "Item liquidez moderada", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "liquidity_depth": {"band": "moderado"}},
        {"name": "Item iliquido demais", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "liquidity_depth": {"band": "iliquido"}},
        {"name": "Item sem dado nenhum", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?liquidez_min=moderado").data.decode("utf-8")
    assert "Item muito líquido" in body
    assert "Item liquidez moderada" in body
    assert "Item iliquido demais" not in body
    # Sem o dado, não dá pra confirmar que atende o mínimo pedido.
    assert "Item sem dado nenhum" not in body


def test_index_sem_liquidez_min_mostra_tudo(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Sem dado de liquidez", "score": 50, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/").data.decode("utf-8")
    assert "Sem dado de liquidez" in body


@pytest.mark.parametrize(("parametro", "valor"), [
    ("nota_min", "nan"),
    ("nota_min", "inf"),
    ("nota_min", "-inf"),
    ("preco_max", "nan"),
    ("preco_max", "inf"),
    ("preco_max", "-inf"),
])
def test_index_ignora_filtros_nao_finitos(client, monkeypatch, tmp_path,
                                           parametro, valor):
    resultados = [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 20.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get(f"/catalogo?{parametro}={valor}").data.decode("utf-8")
    assert "Item A" in body
    assert "Item B" in body
    assert f'value="{valor}"' not in body


def test_index_pagina_2(client, monkeypatch, tmp_path):
    resultados = [
        {"name": f"Item {i}", "score": 100 - i, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(25)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    pagina1 = client.get("/catalogo").data.decode("utf-8")
    pagina2 = client.get("/catalogo?pagina=2").data.decode("utf-8")
    pagina3 = client.get("/catalogo?pagina=3").data.decode("utf-8")
    assert "Item 0" in pagina1
    assert "Item 0" not in pagina2
    assert "Item 12" in pagina2
    # 22/12: a página 1 abre com o Top 20 de hoje (os 20 primeiros da mesma
    # lista); a paginação é a da vitrine, que vem depois.
    assert "Item 12" not in pagina1.split('aria-label="Vitrine de itens"', 1)[1]
    assert "Mostrando 1–12<" in pagina1
    assert "Mostrando 13–24<" in pagina2
    assert "Mostrando 25–25<" in pagina3
    # 25 itens / 12 por página = 3 páginas -- cabem todas na janela, sem
    # reticências.
    for pagina_corpo in (pagina1, pagina2, pagina3):
        numeros = pagina_corpo.split('class="paginacao-numeros"', 1)[1].split("</div>", 1)[0]
        assert "paginacao-reticencias" not in numeros
        for n in (1, 2, 3):
            assert f">{n}</a>" in numeros
    atual = pagina2.split('class="paginacao-numeros"', 1)[1].split("</div>", 1)[0]
    assert 'aria-current="page">2</a>' in atual


def test_index_paginacao_numerada_com_muitas_paginas_usa_reticencias(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": f"Item {i}", "score": 100 - (i % 100), "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(173)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?pagina=9").data.decode("utf-8")
    numeros = body.split('class="paginacao-numeros"', 1)[1].split("</div>", 1)[0]
    # 173 itens / 12 por página = 15 páginas. Na página 9, janela de 2:
    # 1 … 7 8 9 10 11 … 15 -- primeira e última sempre visíveis, sem
    # listar as 15 todas.
    assert "paginacao-reticencias" in numeros
    assert 'aria-current="page">9</a>' in numeros
    for n in (1, 7, 8, 9, 10, 11, 15):
        assert f">{n}</a>" in numeros
    assert ">3</a>" not in numeros
    assert ">13</a>" not in numeros


def test_index_paginacao_numerada_some_com_1_pagina_so(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item único", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/").data.decode("utf-8")
    assert "paginacao-numeros" not in body


def test_index_situacao_da_caixa_abaixo_do_nome(client, monkeypatch, tmp_path):
    """29/12 (pedido do usuário): na home, a situação da caixa vem abaixo do
    nome, pequena e cinza, no mesmo formato para toda caixa. A data exata da
    saída (retirements.py) fica na página dela."""
    resultados = [
        {"name": "Gallery Case", "score": 80, "price": 1.0,
         "case_label": "Gallery Case (aposentada em 01/10/2025)",
         "case_retired_at": "2025-10-01",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Shadow Case", "score": 70, "price": 1.0,
         "case_label": "Shadow Case (descontinuada, 2015)",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AK-47 | Redline (Field-Tested)", "score": 69, "price": 170.0,
         "case_label": "Operation Phoenix Weapon Case (descontinuada, 2014)",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    for url, classe in (("/catalogo", "cartao-item-situacao"),
                        ("/catalogo?ver=lista", "caixa-situacao-lista")):
        body = client.get(url).data.decode("utf-8")
        for ano in (2024, 2015):
            assert (f'<span class="{classe}">Descontinuada · lançada em {ano}'
                    "</span>") in body
        if url == "/":
            vitrine = body[body.index('<ul class="grade-cards"'):]
            assert (vitrine.index('class="cartao-item-nome"')
                    < vitrine.index('class="cartao-item-situacao"')
                    < vitrine.index('class="cartao-item-preco"'))
        # Só na própria caixa: a skin não ganha a situação da caixa dela.
        assert "lançada em 2014" not in body
        assert "posentada em" not in body
        assert "selo-descontinuada" not in body


def test_pagina_da_caixa_tem_ficha_curta(client, monkeypatch, tmp_path):
    """29/12 (pedido do usuário: a frase corrida estava genérica): um dado por
    coluna. Sem registro com fonte, não há coluna de saída."""
    import re as _re
    resultados = [
        {"name": "Gallery Case", "score": 80, "price": 1.0,
         "case_label": "Gallery Case (aposentada em 01/10/2025)",
         "case_retired_at": "2025-10-01",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Shadow Case", "score": 70, "price": 1.0,
         "case_label": "Shadow Case (descontinuada, 2015)",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)

    def ficha(nome):
        body = client.get(f"/item/{nome}").data.decode("utf-8")
        bloco = body[body.index('<dl class="caixa-ficha">'):]
        bloco = bloco[:bloco.index("</dl>")]
        return dict(_re.findall(r"<dt>([^<]+)</dt><dd>([^<]+)</dd>", bloco))

    assert ficha("Gallery Case") == {
        "Situação": "Descontinuada", "Lançamento": "2024",
        "Saiu do jogo": "01/10/2025"}
    assert ficha("Shadow Case") == {
        "Situação": "Descontinuada", "Lançamento": "2015"}


def test_index_mostra_contagem_por_categoria(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "A", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [], "category": "Facas"},
        {"name": "B", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [], "category": "Facas"},
        {"name": "C", "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [], "category": "Luvas"},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo").data.decode("utf-8")
    # 30/12 (pedido do usuário): sem busca nem filtro, as abas trazem só o
    # nome; o site não diz quantos itens acompanha.
    assert ">Facas</a>" in body and ">Luvas</a>" in body
    assert "aba-contagem" not in body
    filtrado = client.get("/catalogo?nota_min=1").data.decode("utf-8")
    assert 'Facas <span class="aba-contagem">2</span>' in filtrado
    assert 'Luvas <span class="aba-contagem">1</span>' in filtrado


def test_index_mostra_badge_proximo_scan(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert "badge-cooldown" in body
    assert "Próxima atualização" in body


# ── server: robots/sitemap/404/cache ─────────────────────────

def test_static_app_js_tem_atalho_e_notas_locais(client):
    resp = client.get("/static/app.js")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "keydown" in body
    assert "lodout_notas" in body
    assert "mouseover" in body and "prefetch" in body


def test_robots_txt(client):
    resp = client.get("/robots.txt")
    assert resp.status_code == 200
    assert resp.mimetype == "text/plain"
    assert b"Sitemap:" in resp.data
    assert b"Allow: /" in resp.data


def test_sitemap_xml(client):
    resp = client.get("/sitemap.xml")
    assert resp.status_code == 200
    assert resp.mimetype == "application/xml"
    assert b"<urlset" in resp.data
    assert b"/privacidade" in resp.data


def test_pagina_404_customizada(client):
    resp = client.get("/isso-nao-existe")
    assert resp.status_code == 404
    assert "não existe".encode("utf-8") in resp.data
    assert "icone-ui-lupa" in resp.data.decode("utf-8")


def test_static_tem_cache_control(client):
    resp = client.get("/static/style.css")
    assert resp.status_code == 200
    assert "max-age" in resp.headers.get("Cache-Control", "")


# ── server: polimentos (copiar/agrupar/breakdown/changelog/api) ──

def test_index_tem_botao_copiar_e_atalho_js(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "botao-copiar" in body
    assert 'data-copiar="AK-47 | Redline (Field-Tested)"' in body
    assert "gatilho-spotlight" in body
    assert "static/app.js" in body  # atalho "/" e busca moram no JS externo (CSP)


def test_index_linha_tem_data_nota_pro_selo_de_mudanca(client, monkeypatch,
                                                        tmp_path):
    """app.js compara data-nota de cada <tr> com o que salvou na última
    visita (localStorage) pra desenhar .selo-mudou-nota -- sem o atributo
    certo na linha, a comparação de "o que mudou" nunca dispara."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 73, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'data-nome="X"' in body
    assert 'data-nota="73"' in body


def test_index_detalhe_motivo_mostra_breakdown_completo(client, monkeypatch,
                                                         tmp_path):
    resultados = [
        {"name": "X", "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [
             {"factor": "mediana", "delta": 10, "label": "Preço baixo (+10)"},
             {"factor": "liquidez", "delta": 5, "label": "Bônus de liquidez (+5)"},
             {"factor": "momentum", "delta": -5, "label": "Subiu rápido (-5)"},
         ]},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "lista-breakdown" in body
    # "(+10)" é contribuição pra nota, não porcentagem -- vira "+10 pts".
    # Espaço fixo ( ) entre "·"/número/"pts" pra não quebrar linha
    # deixando "pts" sozinho -- ver _motivo_fmt.
    # Reforma visual (12/12): no cartão, o motivo principal é selo
    # numérico + frase; os outros seguem no formato "· +5 pts".
    assert "Preço baixo\xa0·\xa0+10\xa0pts" in body
    assert "Bônus de liquidez\xa0·\xa0+5\xa0pts" in body
    assert "Subiu rápido\xa0·\xa0-5\xa0pts" in body
    assert "(+10)" not in body
    assert "delta-positivo" in body
    assert "delta-negativo" in body
    # O motivo de maior peso (reasons[0]) já aparece no resumo -- não se repete na lista.
    assert body.count("Preço baixo\xa0·\xa0+10\xa0pts") == 1


def test_index_dica_expandir_so_aparece_com_breakdown(client, monkeypatch,
                                                       tmp_path):
    """.dica-expandir ("ver mais") só faz sentido quando há algo a mais
    pra revelar -- sem breakdown, ou com um breakdown que é só o motivo
    já mostrado no resumo, o <details> não abre em nada novo."""
    resultados = [
        {"name": "Com motivo extra", "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [
             {"factor": "mediana", "delta": 10, "label": "Preço baixo (+10)"},
             {"factor": "momentum", "delta": -5, "label": "Subiu rápido (-5)"},
         ]},
        {"name": "Só o motivo do resumo", "score": 55, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 10,
                        "label": "Preço baixo (+10)"}]},
        {"name": "Sem breakdown", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert body.count("dica-expandir") == 1
    # "recolher" fica depois da lista (fora do <summary>) -- aparece
    # junto com "ver mais", na mesma linha que tem algo a mais pra
    # mostrar.
    assert body.count("botao-recolher-motivo") == 1


def test_changelog_data_por_extenso_e_antigas_recolhidas(client):
    body = client.get("/changelog").data.decode("utf-8")
    primeira = changelog.ENTRADAS[0]["data"]
    assert f'<time datetime="{primeira}">' in body
    assert "de novembro de 2026" in body
    assert f'id="em-{primeira}"' in body
    if len(changelog.ENTRADAS) > 6:
        assert '<details class="changelog-antigas" aria-expanded="false">' in body
        assert f"Ver mudanças mais antigas ({len(changelog.ENTRADAS) - 6})" in body


def test_data_extenso_filtro():
    from lodout.public_site.server import _data_extenso
    assert _data_extenso("2026-03-05") == "5 de março de 2026"
    assert _data_extenso("não é data") == "não é data"


def test_changelog_page(client):
    resp = client.get("/changelog")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Tabela mais clara e ações organizadas" in body
    assert "O espaço da miniatura fica reservado" in body
    assert "2026-10-25" in body
    assert "Formulários e documentação mais claros" in body
    assert "retorno pertence à sessão" in body
    assert "Tabela mais larga em telas grandes" in body
    # Linha do tempo (item #16 da lista de melhorias) -- cada entrada
    # vira uma <section> dentro do wrapper com o trilho via CSS.
    assert 'class="changelog-timeline"' in body
    assert body.count('class="changelog-entrada"') == len(changelog.ENTRADAS)


def test_api_docs_page(client):
    resp = client.get("/api")
    assert resp.status_code == 200
    assert b"/api/recommendations" in resp.data
    body = " ".join(resp.data.decode("utf-8").split())
    assert "60 consultas por minuto por IP" in body
    assert "HTTP 429" in body
    assert "sem limite de taxa específico" not in body
    assert '"api_version": 1' in body
    # Bloco de código rola no celular: precisa receber foco pelo teclado.
    assert '<pre class="bloco-codigo" tabindex="0"' in body
    assert "dashboard" not in body
    assert '"icon_url": "/icone/' in body
    assert "community.cloudflare.steamstatic.com" not in body
    assert "o valor é <code>null</code> quando" in body


def test_changelog_mostra_a_versao_em_ingles_quando_existe(client):
    """14/12: a entrada da logo nova tem versão em inglês; as antigas
    seguem em português, marcadas com lang="pt-BR"."""
    client.set_cookie("pref_idioma", "en")
    body = client.get("/changelog").data.decode("utf-8")
    # Procura pela entrada, não pela posição: entradas novas entram no topo.
    secoes = body.split('class="changelog-entrada"')[1:]
    nova = next(s for s in secoes if "New logo and a cleaner header" in s)
    assert 'lang="pt-BR"' not in nova.split(">")[0]
    from lodout.public_site import changelog as _cl
    pos_antiga = next(i for i, e in enumerate(_cl.ENTRADAS) if not e.get("titulo_en"))
    assert 'lang="pt-BR"' in secoes[pos_antiga].split(">")[0]
    client.set_cookie("pref_idioma", "pt")
    body = client.get("/changelog").data.decode("utf-8")
    assert "Logo nova e topo mais limpo" in body
    assert "New logo and a cleaner header" not in body


def test_rodape_tem_link_changelog_api(client):
    body = client.get("/").data.decode("utf-8")
    # 05/12 (repositório privado, pedido do usuário): o site não aponta
    # mais para o GitHub (rodapé, Sobre e FAQ).
    assert "github.com/pedronokia" not in body
    for rota in ("/sobre", "/faq"):
        pagina = client.get(rota).data.decode("utf-8")
        assert "github.com/pedronokia" not in pagina
        assert "código aberto" not in pagina.lower()
    # 11/12 (rodapé compacto): Novidades e Mudanças viraram um link só,
    # para /novidades, que liga para /changelog.
    assert 'href="/novidades"' in body
    assert 'href="/changelog"' in client.get("/novidades").data.decode("utf-8")
    assert "/api" in body


def test_rodape_nao_afirma_data_futura(client):
    body = client.get("/").data.decode("utf-8")
    assert "Feito por <a" in body
    assert "desde novembro de 2026" not in body


# ── server: rodada final (tendência/ranking/método/health/etc) ──

def test_index_mostra_tendencia_alta(client, monkeypatch, tmp_path):
    def marca_tendencia_alta(candidatos):
        for candidato in candidatos:
            candidato["var_7d"] = 4.2

    monkeypatch.setattr(
        "lodout.public_site.server._enriquecer_com_historico",
        marca_tendencia_alta)
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    # 31/12 (diagnóstico visual, ok do usuário): a variação é a de 7 dias.
    assert "var-preco var-alta" in body
    assert "Subiu 4,2% em 7 dias" in body
    assert "class=\"celula-preco\"" in body


def test_index_mostra_a_variacao_de_7_dias(client, monkeypatch, tmp_path):
    # Até 31/12 era a variação desde a coleta anterior (aqui, +10%), sem dizer
    # o período: o mesmo item caía no Catálogo e subia no Ranking.
    agora = time.time()
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history",
        lambda name: [{"ts": agora - 7 * 86400, "price": 10.0},
                      {"ts": agora - 86400, "price": 8.8},
                      {"ts": agora, "price": 9.68}])
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 9.68, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert "var-preco var-baixa" in body
    assert "Caiu 3,2% em 7 dias" in body
    assert body.count("Variação em 7 dias") == 1
    # A linha do histórico tem a cor do próprio desenho.
    assert "sparkline-baixa" in client.get("/catalogo?ver=lista").data.decode("utf-8")


def test_index_sem_historico_nao_mostra_tendencia(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history",
        lambda name: [])
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "icone-tendencia" not in body


def test_index_busca_com_or(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AWP | Asiimov (Field-Tested)", "score": 70, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Glock-18 | Fade (Factory New)", "score": 60, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo?q=redline+OR+asiimov").data.decode("utf-8")
    assert "Redline" in body
    assert "Asiimov" in body
    assert "Glock" not in body


def test_index_tem_steamdb_link_e_json_ld(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "steamdb.info/search" in body
    assert "application/ld+json" in body


def test_index_sem_selo_maior_nota(client, monkeypatch, tmp_path):
    # A lista já vem ordenada pela nota: o selo só repetia isso.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    assert "selo-top" not in client.get("/").data.decode("utf-8")


def test_index_abas_de_categoria_so_com_dados(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "category": "Rifles", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?categoria=Rifles").data.decode("utf-8")
    abas = body.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    assert ">Todas <span" in abas
    # Decisão 2026-11-11: as abas voltaram a ser só nome + contagem, sem
    # pictograma na frente da palavra.
    assert 'aria-current="page">Rifles <span class="aba-contagem">1</span>' in abas
    assert ">Facas <span" not in abas
    assert "<svg" not in abas


def test_index_abas_de_categoria_sem_icone(client, monkeypatch, tmp_path):
    """Decisão de 2026-11-11: os ícones que ficavam na frente do nome de
    cada categoria saíram -- a barra fica só com nome e contagem."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "category": "Rifles", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Y", "score": 70, "price": 1.0, "case_label": "",
         "category": "Luvas", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    abas = body.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    assert "icone-ui" not in abas
    assert "<svg" not in abas
    assert ">Rifles</a>" in abas
    assert ">Luvas</a>" in abas


def test_index_aba_todas_bate_com_total_mostrado(client, monkeypatch, tmp_path):
    """achado 2026-10-30: a aba "Todas" contava `scan["results"]` cru,
    mas a lista abaixo usa `buy_candidates`, que descarta risco alto de
    pump -- a aba dizia um número e "Mostrando ... de N itens" dizia
    outro, sem explicação nenhuma pro visitante."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Y", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "high"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    abas = body.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    # 30/12 (pedido do usuário): sem filtro, nenhum dos dois diz o total.
    assert ">Todas</a>" in abas and "aba-contagem" not in abas
    assert "Mostrando 1–1<" in body
    body = client.get("/catalogo?nota_min=1").data.decode("utf-8")
    abas = body.split('class="abas-categoria"', 1)[1].split("</nav>", 1)[0]
    assert '>Todas <span class="aba-contagem">1</span>' in abas
    assert "Mostrando 1–1 de 1 item<" in body


def test_index_logo_no_topo(client, monkeypatch, tmp_path):
    """13/12 (pedido do usuário, rodada de escala): a marca volta ao
    cabeçalho, à esquerda. 14/12 (logo nova aprovada pelo usuário): a
    palavra "lodout" em minúsculas, TODA BRANCA, com o "d" e o "o" ligados
    por um traço contínuo. A logo leva à página
    inicial, por isso o menu do topo não tem mais "Início". 30/12 (pedido do
    usuário): o mesmo desenho em alto-relevo, em branco metalizado;
    vira imagem, e o nome fica no `aria-label` do link."""
    _salva_scan(tmp_path, monkeypatch, [])
    body = client.get("/").data.decode("utf-8")
    cabecalho = body.split('<header class="topo', 1)[1].split("</header>", 1)[0]
    assert 'class="logo logo-topo" href="/"' in cabecalho
    # A marca vem antes da navegação, e a navegação não repete o "Início".
    assert cabecalho.index('class="logo logo-topo"') < cabecalho.index('class="nav-principal"')
    nav = cabecalho.split('class="nav-principal"', 1)[1].split("</nav>", 1)[0]
    assert ">Início</a>" not in nav and 'href="/"' not in nav
    assert "lodout-ouro-metal" not in body and 'class="defs-marca"' not in body
    # 02/01/2027 (pedido do usuário): a caixa no topo e a palavra só no rodapé.
    assert 'class="logo-caixa" src="/static/logo-caixa.svg?v=' in cabecalho
    assert 'width="48" height="36"' in cabecalho      # em vetor: nítida em qualquer tela
    assert 'aria-label="Lodout — página inicial"' in cabecalho
    assert client.get("/static/logo-caixa.svg").mimetype == "image/svg+xml"
    rodape = body[body.index("<footer"):]
    assert rodape.index('class="rodape-nome"') < rodape.index("rodape-marca-texto")
    assert 'nome-3d-108.webp' in rodape and 'width="129" height="36" alt="Lodout"' in rodape
    for alto in (36, 72, 108):
        assert client.get(f"/static/nome-3d-{alto}.webp").mimetype == "image/webp"
    assert "logo-caixa" not in rodape
    assert "coracao-relevo" in rodape and 'Feito por <a class="rodape-autor-nome"' in rodape
    assert 'class="logo-icone"' not in body          # símbolo antigo saiu
    assert 'class="logo-aspas"' not in body          # aspas antigas saíram


def test_titulos_das_paginas_usam_o_nome_lodout(client):
    """Decisão de 2026-11-11: nos títulos de página o nome é "Lodout"
    (G maiúsculo). O resto do texto do site continua "lodout"."""
    # 01/01/2027 (ok do usuário): "CS2" no título que o Google mostra.
    assert ("<title>Skins de CS2: preços, altas, quedas e notas — Lodout</title>"
            in client.get("/").data.decode("utf-8"))
    ranking = client.get("/ranking").data.decode("utf-8")
    assert "<title>Ranking de skins de CS2 por nota — Lodout</title>" in ranking
    assert "— lodout</title>" not in ranking


def test_index_tem_input_tag_local(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "input-tag-local" in body
    assert "static/app.js" in body  # localStorage mora no JS externo (CSP)


def test_index_campo_nota_pessoal_nasce_escondido_atras_de_botao(
        client, monkeypatch, tmp_path):
    """O campo de nota ocupava espaço em toda linha da tabela mesmo pra
    quem nunca usa -- nasce `hidden`, só .botao-nota-toggle revela (JS)."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "botao-nota-toggle" in body
    assert 'class="input-tag-local" data-item="X"' in body
    assert body.count("input-tag-local") >= 1
    # O <input> precisa estar hidden por padrão -- sem isso a correção
    # de 2026-10-27 regrediu (volta a aparecer em toda linha).
    idx = body.index('class="input-tag-local"')
    tag_fechamento = body.index(">", idx)
    assert "hidden" in body[idx:tag_fechamento]


def test_index_registra_termo_buscado(client, monkeypatch, tmp_path):
    chamados = []
    monkeypatch.setattr(
        "lodout.public_site.server.buscas.registrar",
        lambda termo: chamados.append(termo))
    monkeypatch.setattr("lodout.scan_store.load_last_scan", lambda: None)
    client.get("/catalogo?q=redline")
    assert chamados == ["redline"]


def test_index_sem_busca_nao_registra_termo(client, monkeypatch):
    chamados = []
    monkeypatch.setattr(
        "lodout.public_site.server.buscas.registrar",
        lambda termo: chamados.append(termo))
    monkeypatch.setattr("lodout.scan_store.load_last_scan", lambda: None)
    client.get("/")
    assert chamados == []


def test_changelog_feed_xml(client):
    import xml.etree.ElementTree as ET

    resp = client.get("/changelog.xml")
    assert resp.status_code == 200
    assert resp.mimetype == "application/rss+xml"
    assert b"<rss" in resp.data
    # Opcional pela spec RSS 2.0, mas sem isso o item não tinha pra
    # onde clicar (achado 2026-11-01).
    body = resp.data.decode("utf-8")
    assert body.count("<link>") == body.count("<item>") + 1  # +1 do <channel>
    assert "<link>http://localhost/changelog</link>" in body

    raiz = ET.fromstring(resp.data)
    itens = raiz.findall("./channel/item")
    assert len(itens) == len(changelog.ENTRADAS)
    guids = [it.findtext("guid") for it in itens]
    links = [it.findtext("link") for it in itens]
    assert len(guids) == len(set(guids))
    assert len(links) == len(set(links))
    assert all(lk.startswith("http://localhost/changelog#em-") for lk in links)


def test_changelog_ids_unicos_e_ancoras_estaveis(client):
    body = client.get("/changelog").data.decode("utf-8")
    ids = re.findall(r'class="changelog-entrada"\s+id="([^"]+)"', body)
    assert len(ids) == len(changelog.ENTRADAS)
    assert len(ids) == len(set(ids))

    # Acrescentar uma nova entrada no topo para a mesma data não muda a
    # âncora nem o guid da entrada anterior.
    base = [{"data": "2026-11-27", "titulo": "A", "itens": ["1"]}]
    com_nova = [{"data": "2026-11-27", "titulo": "B", "itens": ["2"]}] + base
    r1 = changelog.entradas_com_ancora(base)
    r2 = changelog.entradas_com_ancora(com_nova)
    assert r1[0]["ancora"] == "em-2026-11-27"
    assert r2[1]["ancora"] == "em-2026-11-27"
    assert r2[1]["guid"] == "2026-11-27"
    assert r2[0]["ancora"] == "em-2026-11-27-2"
    assert r2[0]["guid"] == "2026-11-27-2"


def test_canonical_e_jsonld_ignoram_query_string_arbitraria(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": []},
    ])
    for rota in ("/ranking", "/metodo", "/status", "/changelog",
                 "/faq", "/glossario", "/como-usar", "/sobre",
                 "/privacidade", "/novidades", "/api",
                 "/item/AK-47%20%7C%20Redline%20(Field-Tested)"):
        body = client.get(f"{rota}?utm_source=teste&fbclid=123").data.decode("utf-8")
        m = re.search(r'<link rel="canonical" href="([^"]+)"', body)
        assert m, rota
        assert "?" not in m.group(1), (rota, m.group(1))
        assert "utm_source" not in body, rota


def test_metodo_page(client):
    resp = client.get("/metodo")
    assert resp.status_code == 200
    assert "O que a nota mede".encode("utf-8") in resp.data


def _historico_notas(pontos):
    """Grava fotos no notas_historico: [(ts, [(nome, nota, posição)]),
    ...], todas completas (com todos os itens)."""
    from lodout.public_site import notas_historico
    for ts, itens in pontos:
        notas_historico.gravar_snapshot(
            {"ts": ts, "items": [{"name": n, "score": sc, "position": pos}
                                 for n, sc, pos in itens]}, agora=ts)


def test_ranking_sem_nada_guardado(client, monkeypatch):
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: [])
    body = client.get("/ranking").data.decode("utf-8")
    assert "Ainda não há notas para esse período" in body


def test_ranking_ordena_pela_nota_media_e_nao_pelo_pico(client, monkeypatch, tmp_path):
    """Pedido 17/11: quem quer comprar procura o que SE MANTÉM bem
    avaliado. "Pico" bateu 100 numa coleta e ficou em 40 nas outras;
    "Firme" ficou sempre em 85: Firme vem primeiro."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 84, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "icon": "skin-icon-hash", "name_color": "EB4B4B"},
    ])
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: [])
    agora = time.time()
    fotos = []
    for d in range(9, -1, -1):
        pico = 100 if d == 0 else 40
        fotos.append((agora - d * 86400 - 60, [
            ("AK-47 | Redline (Field-Tested)", 85, 1 if pico < 85 else 2),
            ("Pico", pico, 1 if pico >= 85 else 3),
            ("Recem", 99, 1) if d == 0 else ("Outro", 60, 4)]))
    _historico_notas(fotos)
    body = client.get("/ranking").data.decode("utf-8")
    assert 'aria-current="true">7 dias<' in body
    assert "Nota média" in body and "Média de" in body
    linhas = body.split('<tbody>', 1)[1]
    assert linhas.index("AK-47 | Redline") < linhas.index("Pico")
    assert "Recem" not in linhas          # 1 coleta só: menos da metade
    # Ícone e raridade vêm do scan atual; o nome leva à página do item.
    assert 'href="/item/AK-47%20%7C%20Redline%20(Field-Tested)"' in body
    assert "raridade-covert" in body and 'class="popover-legenda"' in body
    for chave in ("30d", "90d", "365d"):
        assert f'href="/ranking?periodo={chave}"' in body
    assert client.get("/ranking?periodo=xyz").status_code == 200


def test_ranking_sem_encomenda_em_nenhum_item_esconde_a_coluna(client, monkeypatch, tmp_path):
    """Pedido 11/12: sem valor para sugerir em nenhum item (desde 28/12,
    histórico curto em todos), a coluna sai, em vez de "conferir na Steam"
    em todas as linhas. O título diz o critério e o
    período, com atalho para o Top 20 de hoje."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Sem Fila A", "score": 90, "price": 15.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Sem Fila B", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    agora = time.time()
    snaps = [{"ts": agora - h * 3600, "items": [{"name": "Sem Fila A", "score": 90, "position": 1},
                                                {"name": "Sem Fila B", "score": 80, "position": 2}]}
             for h in (12, 6, 0)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    assert "conferir na Steam" not in body
    assert 'class="th-encomenda"' not in body and "celula-encomenda" not in body
    assert 'id="titulo-top20"' in body and "Ver Top 20 de hoje" in body
    # 29/12 (pedido do usuário): o período fica só no botão do topo.
    assert "— 7 dias" not in body


def test_ranking_sugere_encomenda_pelo_historico(client, monkeypatch, tmp_path):
    """Escolha do usuário (17/11): o site sugere a encomenda e a pessoa só
    copia (mudar fica a critério dela). Desde 28/12 o valor vem do histórico
    do item; número sem "R$" e sem ponto de milhar."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Faca Cara", "score": 90, "price": 1500.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "encomenda": {"maior": 1200.0, "pedidos": 3}},
        {"name": "Sem Fila", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    monkeypatch.setattr("lodout.public_site.server.encomenda.precos_recentes",
                        lambda nome, *a: [1500.0] * 30 if nome == "Faca Cara" else [])
    agora = time.time()
    snaps = [{"ts": agora - h * 3600, "items": [{"name": "Faca Cara", "score": 90, "position": 1},
                                                {"name": "Sem Fila", "score": 80, "position": 2}]}
             for h in (12, 6, 0)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    assert "Encomenda sugerida + taxa</th>" in body  # 01/01/2027, pedido do usuário
    faca = body.split(">Faca Cara<", 1)[1].split("</tr>", 1)[0]
    # 1.500 / 1,15 = 1.304,34 líquidos; com 5% de sobra, 1.242,22.
    assert 'data-copiar-preco="1242,22"' in faca and "R$ 1.242,22" in faca
    # 31/12 (pedido do usuário: "verdade curta na superfície, prova atrás de um
    # toque"): o texto que explica a encomenda aparece uma vez, e não em cada
    # linha; a conta daquele item fica na página dele.
    assert "abaixo do preço" not in faca and "depois da taxa" not in faca
    assert body.count("deixa sobra depois da taxa da Steam") == 1
    assert "A encomenda não vence no fim do dia" in body
    # A fila (R$ 1.200,00) está abaixo do valor sugerido.
    assert body.count("Pode demorar ou não ser atendida") == 1
    # Abrir o item na Steam ao lado do valor: copiar e já ir colar.
    assert 'class="encomenda-steam" href="https://steamcommunity.com/market/listings/730/Faca%20Cara"' in faca
    assert 'target="_blank" rel="noopener"' in faca
    sem_fila = body.split(">Sem Fila<", 1)[1].split("</tr>", 1)[0]
    # 29/11 (crítica): em vez de "sem dado", diz o que fazer e leva à Steam.
    assert "data-copiar-preco" not in sem_fila and "conferir na Steam" in sem_fila
    assert 'class="encomenda-conferir" href="https://steamcommunity.com/market/listings/730/Sem%20Fila"' in sem_fila
    assert "Histórico curto demais para sugerir um valor" in sem_fila
    assert "copiar_preco.js" in body and "data-copiado" in body
    assert 'aria-label="Nota de hoje 90 de 100"' in body
    # Nome longo corta com reticências no ranking, mas o completo fica no title.
    assert 'title="Faca Cara">Faca Cara</a>' in body
    # Não promete lucro, e a barra de meta não fica no Ranking.
    assert "Não é previsão de lucro" in body
    assert "data-meta-lucro" not in body and 'type="range"' not in body


def test_ranking_sem_historico_completo_usa_presenca_no_top20(client, monkeypatch):
    """Antes de 7 dias de notas de todos os itens, a ordem é por quantas
    vezes o item esteve no Top 20 (dado que existe desde o lançamento)."""
    agora = time.time()
    snaps = [{"ts": agora - h * 3600, "items": [
        {"name": "Sempre", "score": 80, "position": 1},
        {"name": "As vezes" if h % 12 == 0 else "Outro", "score": 90, "position": 2}]}
        for h in range(48, -1, -6)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    assert "até completar 7 dias" in body and "das coletas" in body
    linhas = body.split('<tbody>', 1)[1]
    assert linhas.index("Sempre") < linhas.index("As vezes")
    assert "<strong>100%</strong>" in linhas


def test_ranking_mostra_o_que_mudou_desde_ontem(client, monkeypatch):
    agora = time.time()
    h = 3600.0
    snaps = [
        {"ts": agora - 25 * h, "items": [
            {"name": "X", "score": 70, "position": 3},
            {"name": "Y", "score": 72, "position": 1},
            {"name": "Sumiu", "score": 60, "position": 2}]},
        {"ts": agora, "items": [
            {"name": "X", "score": 80, "position": 1},
            {"name": "Y", "score": 70, "position": 2},
            {"name": "Novo", "score": 65, "position": 3}]},
    ]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    mudou = body.split("O que mudou no Top 20 desde ontem", 1)[1]
    entraram = mudou.split('id="titulo-entraram"', 1)[1].split("</section>", 1)[0]
    subiram = mudou.split('id="titulo-subiram"', 1)[1].split("</section>", 1)[0]
    cairam = mudou.split('id="titulo-cairam"', 1)[1].split("</section>", 1)[0]
    assert ">Novo<" in entraram
    assert ">X<" in subiram and "#3" in subiram and "<strong>#1</strong>" in subiram
    assert ">Y<" in cairam
    saidas = mudou.split('id="titulo-saidas"', 1)[1].split("</section>", 1)[0]
    assert "Sumiu" in saidas and "#2" in saidas and "<strong>fora</strong>" in saidas
    assert "nota era 60" in saidas
    # A nota vai na figurinha (anel colorido), não como número solto.
    assert 'aria-label="Nota agora 80 de 100"' in subiram


def test_ranking_o_que_mudou_guarda_o_excesso_em_ver_mais(client, monkeypatch, tmp_path):
    """17/11: com 17 entradas num dia o bloco ficava 3x mais alto que os
    vizinhos. Cada bloco mostra 5 e o resto fica em "Ver mais"."""
    agora = time.time()
    antigos = [{"name": f"Velho {i}", "score": 90, "position": i} for i in range(1, 21)]
    novos = [{"name": f"Novo {i}", "score": 95, "position": i} for i in range(1, 18)] + \
            [{"name": f"Velho {i}", "score": 80, "position": 17 + i} for i in range(1, 4)]
    snaps = [{"ts": agora - 25 * 3600, "items": antigos}, {"ts": agora, "items": novos}]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    mudou = body.split("O que mudou no Top 20 desde ontem", 1)[1]
    entraram = mudou.split('id="titulo-entraram"', 1)[1].split("</section>", 1)[0]
    visiveis, escondidos = entraram.split('<details class="movimento-mais" aria-expanded="false">', 1)
    assert visiveis.count('class="movimento-linha"') == 5
    assert "<summary>Ver mais 12</summary>" in escondidos
    assert escondidos.count('class="movimento-linha"') == 12
    saidas = mudou.split('id="titulo-saidas"', 1)[1].split("</section>", 1)[0]
    assert '<span class="ranking-bloco-n">17</span>' in saidas
    assert "Ver mais 12" in saidas


def test_ranking_completa_imagem_que_falta_com_o_catalogo(client, monkeypatch):
    """Item que a coleta trouxe sem imagem usa a do catálogo (antes,
    quadrado vazio no "Entraram")."""
    agora = time.time()
    snaps = [{"ts": agora - 25 * 3600, "items": [{"name": "X", "score": 70, "position": 1}]},
             {"ts": agora, "items": [{"name": "Sem Foto", "score": 99, "position": 1}]}]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    monkeypatch.setattr("lodout.public_site.catalogo.metadados",
                        lambda nomes: {n: {"icon": "hash-do-catalogo", "raridade": ""}
                                       for n in nomes if n == "Sem Foto"})
    body = client.get("/ranking").data.decode("utf-8")
    entraram = body.split('id="titulo-entraram"', 1)[1].split("</section>", 1)[0]
    assert "hash-do-catalogo" in entraram

def test_usuario_logado_aparece_fora_de_conta(client, monkeypatch, tmp_path):
    """O context processor `_inject_usuario` deve disponibilizar
    `usuario` em QUALQUER página, não só nas rotas de /conta que já
    passavam explicitamente -- achado 2026-10-26: `/ranking` (e as
    outras 20 páginas com `_conta_link.html`) mostravam "Minha conta"
    genérico mesmo logado, porque `usuario` nunca chegava até elas."""
    monkeypatch.setattr(
        user_store, "get_user",
        lambda steamid, path=None: {
            "steamid": steamid, "persona_name": "Fulano",
            "avatar_url": "https://example.com/a.jpg",
        })
    monkeypatch.setattr(
        "lodout.public_site.profile_fetcher._AVATARS_DIR", tmp_path)
    (tmp_path / "123.jpg").write_bytes(b"jpeg")
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    body = client.get("/ranking").data.decode("utf-8")
    assert "Fulano" in body
    assert '<span class="conta-nome">Conta</span>' not in body
    assert 'class="conta-avatar" src="/conta/avatar.jpg?t=48"' in body
    # Nunca o host da Steam direto: fora da CSP, a imagem saía quebrada.
    assert "example.com/a.jpg" not in body


def test_avatar_sem_arquivo_em_disco_nao_renderiza_img(
        client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        user_store, "get_user",
        lambda steamid, path=None: {
            "steamid": steamid, "persona_name": "Fulano",
            "avatar_url": "https://example.com/a.jpg",
        })
    monkeypatch.setattr(
        "lodout.public_site.profile_fetcher._AVATARS_DIR", tmp_path)
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    body = client.get("/ranking").data.decode("utf-8")
    assert "conta-avatar" not in body
    assert client.get("/conta/avatar.jpg").status_code == 404


def test_rota_avatar_serve_o_arquivo_do_usuario_logado(
        client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "lodout.public_site.profile_fetcher._AVATARS_DIR", tmp_path)
    (tmp_path / "123.jpg").write_bytes(b"jpeg-do-123")
    (tmp_path / "456.jpg").write_bytes(b"jpeg-do-456")
    assert client.get("/conta/avatar.jpg").status_code == 302  # sem login
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    resp = client.get("/conta/avatar.jpg")
    assert resp.status_code == 200
    assert resp.data == b"jpeg-do-123"


def test_rota_avatar_serve_reduzido_e_nitido(client, monkeypatch, tmp_path):
    """05/12 (pedido do usuário: o avatar ficava borrado): `?t=48` serve o
    avatar já reduzido a 48 px; lado fora da lista serve o original; o
    topo pede 1x/2x/3x por srcset."""
    from io import BytesIO
    from PIL import Image
    monkeypatch.setattr(
        "lodout.public_site.profile_fetcher._AVATARS_DIR", tmp_path)
    buf = BytesIO()
    Image.new("RGB", (184, 184), (200, 40, 40)).save(buf, "JPEG")
    (tmp_path / "123.jpg").write_bytes(buf.getvalue())
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    resp = client.get("/conta/avatar.jpg?t=48")
    assert resp.status_code == 200
    assert Image.open(BytesIO(resp.data)).size == (48, 48)
    assert (tmp_path / "123-48.jpg").is_file()
    resp = client.get("/conta/avatar.jpg?t=50")
    assert Image.open(BytesIO(resp.data)).size == (184, 184)
    body = client.get("/ranking").data.decode("utf-8")
    assert "/conta/avatar.jpg?t=24 1x" in body and "?t=72 3x" in body
    from lodout.public_site import profile_fetcher
    profile_fetcher.apagar_perfil_cache("123")
    assert not (tmp_path / "123-48.jpg").exists()


def test_usuario_nao_logado_mostra_entrar_com_steam(client):
    body = client.get("/ranking").data.decode("utf-8")
    assert "Entrar com Steam" in body
    assert "conta-pill" not in body


def test_cta_login_sem_legenda_na_barra(client):
    """Revisão da decisão anterior (2026-11-10, cabeçalho estilo Apple):
    a barra agora é marca + menu de ponta a ponta + botão, sem texto de
    apoio no meio -- a legenda saiu para o menu usar toda a largura. O
    "por que logar" continua no FAQ ("Preciso fazer login pra usar?")."""
    body = client.get("/").data.decode("utf-8")
    assert "entrar-cta-legenda" not in body
    assert "Entrar com Steam" in body


def test_usuario_logado_nao_mostra_cta_de_login(client, monkeypatch):
    monkeypatch.setattr(
        user_store, "get_user",
        lambda steamid, path=None: {
            "steamid": steamid, "persona_name": "Fulano",
            "avatar_url": "https://example.com/a.jpg",
        })
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    body = client.get("/").data.decode("utf-8")
    assert "entrar-cta" not in body
    assert "conta-pill" in body


def test_api_health(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["scan"]["disponivel"] is True
    assert data["scan"]["itens"] == 1


def test_api_health_sem_scan(client, monkeypatch):
    monkeypatch.setattr("lodout.scan_store.load_last_scan", lambda: None)
    resp = client.get("/api/health")
    data = resp.get_json()
    assert data["scan"]["disponivel"] is False
    assert data["scan"]["idade_segundos"] is None


def _saude_admin(client, monkeypatch):
    """/admin/saude com sessão de admin: o /api/health completo de antes de
    05/12 (o público ficou enxuto)."""
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "hash-teste-admin")
    with client.session_transaction() as sess:
        sess["admin"] = time.time()
    resp = client.get("/admin/saude")
    assert resp.status_code == 200
    return resp.get_json()


def test_api_health_publica_nao_mostra_os_bastidores(client, monkeypatch):
    """05/12 (pedido do usuário: "temos que nos proteger"): o /api/health
    público diz só se o site está de pé, a idade da coleta e o teste da
    nota. Fonte, créditos, catálogo, rodadas e backups ficam no admin."""
    from lodout import _paths
    _paths.atomic_write_text(
        _paths.DATA_DIR / "backtest_resultado.json",
        '{"itens": 3, "para_frente": {"30": {"por_regua": '
        '{"csmarket_livro_completo": {"n": 1}, "skinstrack_sem_livro": {}}, '
        '"fontes": {"csmarket": 4, "steam": 1}, "moeda": "Retorno pela '
        'mediana di\\u00e1ria de vendas em d\\u00f3lar (CSMarketAPI), base e '
        'alvo da mesma s\\u00e9rie."}}}')
    dados = client.get("/api/health").get_json()
    assert set(dados) == {"ok", "api_version", "scan", "no_ar_desde",
                          "intervalo_horas_configurado", "backtest"}
    texto = json.dumps(dados).lower()
    for proibido in ("csmarket", "skinstrack", "csgotrader", "credito",
                     "catalogo", "cobertura", "backups"):
        assert proibido not in texto
    assert dados["backtest"]["para_frente"]["30"]["por_regua"] == {
        "desde_01_12": {"n": 1}, "em_30_11": {}}
    assert dados["backtest"]["para_frente"]["30"]["fontes"] == {
        "vendas_diarias": 4, "steam": 1}
    assert dados["backtest"]["para_frente"]["30"]["moeda"] == (
        "Retorno pela mediana diária de vendas em dólar, base e alvo da "
        "mesma série.")
    (_paths.DATA_DIR / "backtest_resultado.json").unlink()


def test_admin_saude_so_para_o_dono(client, monkeypatch):
    monkeypatch.setattr(server, "_ADMIN_PASSWORD_HASH", "hash-teste-admin")
    assert client.get("/admin/saude").status_code == 404
    dados = _saude_admin(client, monkeypatch)
    for chave in ("cobertura", "catalogo", "backups", "ultimo_ciclo_worker",
                  "top20_falhas_recentes"):
        assert chave in dados


def test_status_nao_mostra_os_bastidores_da_coleta(client):
    """05/12: o /status público não diz a fonte dos preços, os créditos do
    plano, o bloqueio da Steam nem o ritmo do Top 20."""
    body = client.get("/status").data.decode("utf-8")
    for proibido in ("CSMarketAPI", "Skinstrack", "CSGOTrader", "créditos",
                     "28/11", "a cada 6 horas", "recusa"):
        assert proibido not in body


def test_api_health_expoe_idade_dos_backups(client, monkeypatch):
    from lodout.public_site import db_backup
    monkeypatch.setattr(
        db_backup, "idade_dos_backups",
        lambda **k: {"banco": 5.0, "notas": None, "json": 5.0})
    data = _saude_admin(client, monkeypatch)
    assert data["backups"] == {"banco": 5.0, "notas": None, "json": 5.0}


# ── server: 2a rodada tecnica (500/429/admin/sobre/prefs/cookie) ──

def test_sobre_page(client):
    resp = client.get("/sobre")
    assert resp.status_code == 200
    assert "Por que isso existe".encode("utf-8") in resp.data or \
        "O que é".encode("utf-8") in resp.data


def test_500_customizado(client, monkeypatch):
    @client.application.route("/__boom")
    def _boom():
        raise RuntimeError("erro de teste")
    client.application.config["TESTING"] = False
    client.application.config["PROPAGATE_EXCEPTIONS"] = False
    resp = client.get("/__boom")
    assert resp.status_code == 500
    assert "Algo deu errado do nosso lado".encode("utf-8") in resp.data


def test_429_customizado(client, monkeypatch):
    import flask
    @client.application.route("/__limite")
    def _limite():
        flask.abort(429)
    resp = client.get("/__limite")
    assert resp.status_code == 429
    corpo = resp.data.decode("utf-8")
    # Revisão de 16/11: sem "Voltar pro dashboard"; tentar de novo.
    assert "Muitos acessos" in corpo and "dashboard" not in corpo
    assert 'href="/__limite">Tentar de novo</a>' in corpo


# ── server: erros em /api/* devolvem JSON, não HTML ──────────
# Achado da skill api-and-interface-design (2026-11-05): os handlers de
# 404/500/429 devolviam a mesma página HTML pra qualquer rota, inclusive
# pra quem consome /api/* programaticamente.

def test_api_404_devolve_json(client):
    resp = client.get("/api/isso-nao-existe")
    assert resp.status_code == 404
    assert resp.content_type.startswith("application/json")
    assert resp.get_json()["erro"] == "nao_encontrado"


def test_api_500_devolve_json(client):
    @client.application.route("/api/__boom")
    def _api_boom():
        raise RuntimeError("erro de teste")
    client.application.config["TESTING"] = False
    client.application.config["PROPAGATE_EXCEPTIONS"] = False
    resp = client.get("/api/__boom")
    assert resp.status_code == 500
    assert resp.content_type.startswith("application/json")
    assert resp.get_json()["erro"] == "erro_interno"


def test_api_429_devolve_json(client):
    import flask
    @client.application.route("/api/__limite")
    def _api_limite():
        flask.abort(429)
    resp = client.get("/api/__limite")
    assert resp.status_code == 429
    assert resp.content_type.startswith("application/json")
    assert resp.get_json()["erro"] == "limite_excedido"


def test_pagina_normal_continua_em_html_nos_erros(client):
    """Garantia de que o JSON é só pra /api/*: uma rota fora dali
    continua devolvendo a página de erro de sempre."""
    resp = client.get("/isso-nao-existe")
    assert resp.content_type.startswith("text/html")


def test_admin_sem_hash_configurado_e_404(client, monkeypatch):
    monkeypatch.setattr("lodout.public_site.server._ADMIN_PASSWORD_HASH", "")
    assert client.get("/admin").status_code == 404
    assert client.get("/admin/login").status_code == 404


def test_admin_sem_sessao_redireciona_pro_login(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    resp = client.get("/admin")
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]


def test_admin_login_senha_errada_nao_autentica(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    resp = client.post("/admin/login", data={"senha": "errada"})
    assert resp.status_code == 200
    assert "incorreta" in resp.data.decode("utf-8")
    assert client.get("/admin").status_code == 302


def test_admin_login_senha_certa_autentica_e_funciona(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    login = client.post("/admin/login", data={"senha": "segredo"})
    assert login.status_code == 302
    assert client.get("/admin").status_code == 200



def test_admin_mostra_visitas_por_dia(client, monkeypatch):
    """05/12: o gráfico saiu do /status público e ficou no /admin."""
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.visits.serie_por_dia",
        lambda: [("2026-10-24", 3), ("2026-10-25", 5)])
    client.post("/admin/login", data={"senha": "segredo"})
    body = client.get("/admin").data.decode("utf-8")
    assert "Visitas por dia" in body and "grafico-barras" in body
    assert ">24/10<" in body and ">25/10<" in body
    assert "<title>24/10/2026 — 3 visitas</title>" in body

def test_admin_logout_encerra_sessao(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    with client.session_transaction() as sess:
        sess["csrf_token"] = "token-pre-admin"
    client.post("/admin/login", data={"senha": "segredo"})
    with client.session_transaction() as sess:
        assert sess.get("csrf_token") != "token-pre-admin"
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/logout").status_code == 405
    assert client.post("/admin/logout", data={}).status_code == 403
    with client.session_transaction() as sess:
        token = sess["csrf_token"]
        assert token != "token-pre-admin"
    logout = client.post("/admin/logout", data={"csrf_token": token})
    assert logout.status_code == 302
    assert client.get("/admin").status_code == 302
    with client.session_transaction() as sess:
        assert "csrf_token" not in sess


def test_status_mostra_grafico_e_buscas_populares(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server.visits.serie_por_dia",
        lambda: [("2026-10-24", 3), ("2026-10-25", 5)])
    monkeypatch.setattr(
        "lodout.public_site.server.buscas.mais_buscados",
        lambda limite=10: [("ak-47", 4), ("<script>alert(1)</script>", 2),
                           ("zzzzznomatchxyz", 2)])
    monkeypatch.setattr(
        "lodout.public_site.server.scan_store.load_historico_ciclos",
        lambda: [])
    monkeypatch.setattr(
        "lodout.public_site.server.scan_store.load_last_scan",
        lambda: {"results": [{"name": "AK-47 | Redline (Field-Tested)"}]})
    body = client.get("/status").data.decode("utf-8")
    # 05/12 (pedido do usuário, "retirar isso"): visitas fora do /status;
    # o gráfico de barras foi para o /admin.
    assert "grafico-barras" not in body
    assert "Visitas por dia" not in body and "visitas" not in body.lower().split("<footer", 1)[0]
    # A seção "O que mais se busca aqui" foi removida a pedido do usuário.
    assert "ak-47 — 4x" not in body
    assert "O que mais se busca aqui" not in body
    # Só termos que acham item: testes de sondagem não viram vitrine
    # pública (o admin continua vendo a lista crua).
    assert "zzzzznomatchxyz" not in body
    assert "alert(1)" not in body


# ── server: /status ──────────────────────────────────────────

def test_status_sem_historico(client, monkeypatch, tmp_path):
    from lodout.public_site import uptime, visits
    monkeypatch.setattr(scan_store, "load_historico_ciclos", lambda: [])
    monkeypatch.setattr(uptime, "no_ar_desde", lambda: 0.0)
    monkeypatch.setattr(visits, "total", lambda: 0)
    resp = client.get("/status")
    assert resp.status_code == 200
    assert "Ainda não há histórico".encode("utf-8") in resp.data
    assert "saude-ciclos" not in resp.data.decode("utf-8")


def test_status_mostra_ciclos_com_falha(client, monkeypatch, tmp_path):
    from lodout.public_site import uptime, visits
    monkeypatch.setattr(scan_store, "load_historico_ciclos", lambda: [
        {"ts": 1000.0, "itens": 0, "duracao_min": 26.4, "sucesso": False},
        {"ts": 2000.0, "itens": 185, "duracao_min": 23.1, "sucesso": True},
    ])
    monkeypatch.setattr(uptime, "no_ar_desde", lambda: 0.0)
    monkeypatch.setattr(visits, "total", lambda: 7)
    resp = client.get("/status")
    body = resp.data.decode("utf-8")
    # 05/12: sem dizer o motivo (bloqueio da Steam) na página pública.
    assert "Sem preços novos" in body and "bloqueado" not in body
    # 31/12: "Completa", a mesma palavra do topo (antes "Sucesso").
    assert "Completa</span>" in body
    # Tira de saúde (item #9 da lista de melhorias) -- 1 de 2 ciclos
    # com sucesso, 1 "ok" e 1 "falha".
    faixa = body.split('class="saude-ciclos"', 1)[1].split("</div>", 1)[0]
    assert faixa.count("saude-ciclo-ok") == 1
    assert faixa.count("saude-ciclo-falha") == 1
    assert "1 de 2 coletas completas" in body


# ── server: /feed.xml ────────────────────────────────────────

def test_feed_sem_scan(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    resp = client.get("/feed.xml")
    assert resp.status_code == 200
    assert resp.mimetype == "application/rss+xml"
    assert b"<rss" in resp.data


def test_feed_com_scan_lista_item(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/feed.xml")
    body = resp.data.decode("utf-8")
    assert "<item>" in body
    assert "nota 85" in body
    # Link da própria página do item, não da listagem da Steam --
    # achado 2026-11-01: quem clicava a partir do feed pulava direto
    # pra Steam, sem ver a nota/motivo que é o diferencial do feed.
    assert "<link>http://localhost/item/AK-47%20%7C%20Redline%20(Field-Tested)</link>" in body
    assert "steamcommunity.com/market/listings" not in body


def test_feed_filtrado_por_categoria(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [], "category": "Rifles"},
        {"name": "M9 Bayonet | Doppler", "score": 60,
         "price": 500.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [], "category": "Facas"},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/feed.xml?categoria=Facas").data.decode("utf-8")
    assert "M9 Bayonet" in body
    assert "AK-47" not in body
    # categoria inexistente -- ignora o filtro em vez de devolver vazio
    body_invalida = client.get("/feed.xml?categoria=NaoExiste").data.decode("utf-8")
    assert "AK-47" in body_invalida
    assert "M9 Bayonet" in body_invalida


def test_opensearch_xml(client):
    resp = client.get("/opensearch.xml")
    assert resp.status_code == 200
    assert resp.mimetype == "application/xml"
    assert b"OpenSearchDescription" in resp.data
    assert b"searchTerms" in resp.data


# ── worker ───────────────────────────────────────────────────

def test_categorias_padrao_exclui_adesivos():
    cats = worker.categorias_padrao()
    for pesada in worker._CATEGORIAS_PESADAS:
        assert pesada not in cats
    assert "Caixas" in cats


def test_run_once_grava_scan_store_e_ranking(monkeypatch, tmp_path):
    resultados = [{"name": "A", "score": 80}, {"name": "B", "score": 60}]
    original_save_scan = scan_store.save_last_scan
    original_save_snapshot = ranking.save_snapshot
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: resultados)
    scan_path = tmp_path / "scanner_last.json"
    rank_path = tmp_path / "rankings.json"
    monkeypatch.setattr(
        worker.scan_store, "save_last_scan",
        lambda cat, res: original_save_scan(cat, res, path=scan_path))
    monkeypatch.setattr(
        worker.ranking, "save_snapshot",
        lambda res: original_save_snapshot(res, path=rank_path))

    out = worker.run_once({"Facas": ["A", "B"]})
    assert out == resultados
    saved = scan_store.load_last_scan(path=scan_path)
    assert saved["results"] == resultados
    snaps = ranking.load_snapshots(path=rank_path)
    assert len(snaps) == 1
    assert [it["name"] for it in snaps[0]["items"]] == ["A", "B"]


def test_run_once_ranking_usa_maiores_notas_de_todo_o_scan(
        monkeypatch, tmp_path):
    # Ordem do scan: 25 itens nota 50 e só depois os dois melhores --
    # cortar antes de ordenar deixava os dois de fora do Top 20.
    resultados = ([{"name": f"R{i}", "score": 50} for i in range(25)]
                  + [{"name": "Caixa", "score": 90},
                     {"name": "Capsula", "score": 85}])
    original_save_snapshot = ranking.save_snapshot
    rank_path = tmp_path / "rankings.json"
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: resultados)
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda cat, res: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: None)
    monkeypatch.setattr(
        worker.ranking, "save_snapshot",
        lambda res: original_save_snapshot(res, path=rank_path))

    worker.run_once({"Rifles": ["x"]})
    itens = ranking.load_snapshots(path=rank_path)[0]["items"]
    assert len(itens) == 20
    assert [it["name"] for it in itens[:2]] == ["Caixa", "Capsula"]


def test_run_once_sem_resultado_nao_grava_nada(monkeypatch, tmp_path):
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: [])
    chamado = {"save": False}

    def _boom(*a, **kw):
        chamado["save"] = True

    monkeypatch.setattr(worker.scan_store, "save_last_scan", _boom)
    monkeypatch.setattr(worker.ranking, "save_snapshot", _boom)
    out = worker.run_once({"Facas": ["A"]})
    assert out == []
    assert chamado["save"] is False


def test_run_once_default_usa_categorias_padrao(monkeypatch):
    recebido = {}

    def _fake(categories, on_progress=None, **kw):
        recebido["categories"] = categories
        return []

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    worker.run_once()
    for pesada in worker._CATEGORIAS_PESADAS:
        assert pesada not in recebido["categories"]


def test_run_once_checa_arquivos_do_jogo_antes_do_scan(monkeypatch):
    ordem = []
    monkeypatch.setattr(
        worker.gamedata, "check_for_updates",
        lambda: ordem.append("gamedata") or {
            "changed": False, "events": [], "commit": None, "error": None})

    def _fake(categories, on_progress=None, **kw):
        ordem.append("scan")
        return []

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    worker.run_once({"Facas": ["A"]})
    assert ordem == ["gamedata", "scan"]


def test_run_once_falha_nos_arquivos_do_jogo_nao_impede_scan(
        monkeypatch, caplog):
    def _boom():
        raise RuntimeError("github fora")

    monkeypatch.setattr(worker.gamedata, "check_for_updates", _boom)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: [])
    with caplog.at_level("WARNING", logger="lodout.worker"):
        assert worker.run_once({"Facas": ["A"]}) == []
    assert "checagem dos arquivos do jogo falhou" in caplog.text


def test_run_once_registra_erro_e_mudanca_dos_arquivos_do_jogo(
        monkeypatch, caplog):
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: [])
    monkeypatch.setattr(
        worker.gamedata, "check_for_updates",
        lambda: {"changed": False, "events": [], "commit": None,
                 "error": "network"})
    with caplog.at_level("INFO", logger="lodout.worker"):
        worker.run_once({"Facas": ["A"]})
    assert "erro de network" in caplog.text

    caplog.clear()
    monkeypatch.setattr(
        worker.gamedata, "check_for_updates",
        lambda: {"changed": True, "events": [{"type": "x"}] * 2,
                 "commit": {"sha": "abcdef1234", "date": "2026-11-12"},
                 "error": None})
    with caplog.at_level("INFO", logger="lodout.worker"):
        worker.run_once({"Facas": ["A"]})
    assert "Arquivos do jogo mudaram (abcdef1, 2026-11-12): 2 evento(s)" \
        in caplog.text


def test_run_once_busca_noticias_depois_do_scan(monkeypatch):
    ordem = []
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(
        worker.scan_engine, "run_full_scan",
        lambda categories, on_progress=None, **kw: ordem.append("scan") or [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias",
                        lambda: ordem.append("noticias") or "ok")
    worker.run_once({"Facas": ["A"]})
    assert ordem == ["scan", "noticias"]


def test_run_once_falha_nas_noticias_nao_derruba_ciclo(monkeypatch, caplog):
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: [])

    def _boom():
        raise RuntimeError("fora do ar")

    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", _boom)
    registrou = []
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: registrou.append(a))
    with caplog.at_level("WARNING", logger="lodout.worker"):
        assert worker.run_once({"Facas": ["A"]}) == []
    assert "busca de notícias falhou" in caplog.text
    assert registrou


def test_manter_do_ciclo_anterior_so_alvos_recentes_que_falharam():
    agora = 1_000_000.0
    anterior = {"ts": agora - 6 * 3600, "results": [
        {"name": "Veio", "score": 10, "coletado_em": agora - 6 * 3600},
        {"name": "Falhou", "score": 20, "coletado_em": agora - 6 * 3600},
        {"name": "SemData", "score": 25},
        {"name": "Velho", "score": 30, "coletado_em": agora - 49 * 3600},
        {"name": "ForaDaLista", "score": 40, "coletado_em": agora - 3600},
    ]}
    mantidos = worker._manter_do_ciclo_anterior(
        [{"name": "Veio", "score": 11}], anterior,
        alvos={"Veio", "Falhou", "SemData", "Velho"}, agora=agora)
    assert [m["name"] for m in mantidos] == ["Falhou", "SemData"]
    assert all(m["mantido_do_ciclo_anterior"] for m in mantidos)
    # Sem data própria, vale a data do scan anterior.
    assert mantidos[1]["coletado_em"] == agora - 6 * 3600
    assert worker._manter_do_ciclo_anterior([], None, {"X"}) == []


def test_run_once_mantem_item_que_falhou_e_registra_cobertura(
        monkeypatch, tmp_path):
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scanner_last.json"
    original_save("Todas", [
        {"name": "A", "score": 80, "coletado_em": time.time() - 3600},
        {"name": "B", "score": 70, "coletado_em": time.time() - 3600},
    ], path=scan_path)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(
        worker.scan_store, "save_last_scan",
        lambda cat, res: original_save(cat, res, path=scan_path))
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "ok")

    def _fake(categories, on_progress=None, falhas=None, **kw):
        falhas.append("B")
        return [{"name": "A", "score": 81, "coletado_em": time.time()}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    registrado = {}
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda itens, dur, **kw: registrado.update(
                            itens=itens, **kw))
    out = worker.run_once({"Facas": ["A", "B"]})
    nomes = {r["name"]: r for r in out}
    assert set(nomes) == {"A", "B"}
    assert nomes["B"].get("mantido_do_ciclo_anterior") is True
    assert "mantido_do_ciclo_anterior" not in nomes["A"]
    salvo = {r["name"] for r in original_load(path=scan_path)["results"]}
    assert salvo == {"A", "B"}
    assert {k: registrado[k] for k in ("itens", "alvos", "mantidos",
                                       "falhas")} == {
        "itens": 1, "alvos": 2, "mantidos": 1, "falhas": ["B"]}
    assert registrado["extras"]["ritmo"] == 1.0


def test_run_once_bloqueio_total_nao_regrava_scan(monkeypatch):
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "ok")
    monkeypatch.setattr(
        worker.scan_store, "load_last_scan",
        lambda: {"ts": time.time(), "results": [
            {"name": "A", "score": 1, "coletado_em": time.time()}]})
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: [])
    gravou = []
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda *a: gravou.append(a))
    monkeypatch.setattr(worker.ranking, "save_snapshot",
                        lambda *a: gravou.append(a))
    assert worker.run_once({"Facas": ["A"]}) == []
    assert gravou == []


def test_com_containers_novos_inclui_caixa_e_capsula(monkeypatch):
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [
        {"type": "new_container", "internal": "crate_community_40",
         "name": "Nova Case"},
        {"type": "xpshop_added", "internal": "crate_sticker_pack_x",
         "name": "Nova Sticker Capsule"},
        # Sem tradução: nome interno não existe no Market.
        {"type": "new_container", "internal": "crate_y", "name": "crate_y"},
        # Já está na lista.
        {"type": "new_container", "internal": "crate_z", "name": "Kilowatt Case"},
        # Pacote de souvenir: sufixo não reconhecido, fica de fora.
        {"type": "new_container", "internal": "crate_w",
         "name": "Austin 2025 Inferno Souvenir Package"},
        # Coleção do drop semanal não é container.
        {"type": "drop_pool_added", "internal": "set_x", "name": "X Case"},
    ])
    cats = worker._com_containers_novos(
        {"Caixas": ["Kilowatt Case"], "Cápsulas": [], "Facas": ["F"]})
    assert cats == {"Caixas": ["Kilowatt Case", "Nova Case"],
                    "Cápsulas": ["Nova Sticker Capsule"], "Facas": ["F"]}


def test_com_containers_novos_sem_eventos_devolve_igual(monkeypatch):
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    cats = {"Caixas": ["A"]}
    assert worker._com_containers_novos(cats) is cats


def test_status_mostra_cobertura_e_falhas_do_ultimo_ciclo(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": time.time() - 60, "itens": 180, "duracao_min": 29.0,
                  "sucesso": True, "alvos": 185, "mantidos": 5,
                  "falhas": ["Kilowatt Case", "<b>x</b>"]}])
    body = client.get("/status").data.decode("utf-8")
    # 05/12 ("Deixar só a barra sem esses textos ai"): cobertura e mantidos
    # ficam na tabela; textos extras em volta da barra saíram.
    assert 'class="saude-ciclos"' in body
    assert "itens com preço novo" not in body
    assert "Itens que ficaram sem preço novo" not in body
    # 30/12: a tabela não dizia quantos itens. 31/12 (pedido do usuário): diz a
    # conta de cada coleta; os nomes dos itens sem preço seguem fora.
    tabela = body.split('class="tabela-candidatos tabela-status"', 1)[1]
    assert "180 de 185 com dado novo · 5 com o preço de antes" in tabela
    assert "Kilowatt Case" not in body.split("<main", 1)[1].split("</main>", 1)[0]


def test_status_ciclo_antigo_sem_cobertura_nao_quebra(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": time.time() - 60, "itens": 178, "duracao_min": 28.5,
                  "sucesso": True}])
    body = client.get("/status").data.decode("utf-8")
    assert "itens com preço novo" not in body
    # 30/12: a tabela só diz quando e o resultado.
    assert "178" not in body.split("<main", 1)[1].split("</main>", 1)[0]
    assert body.count('class="status-col-resultado"') == 1


def test_item_avisa_quando_dado_e_do_ciclo_anterior(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 70, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "mantido_do_ciclo_anterior": True},
    ])
    body = client.get("/item/A").data.decode("utf-8")
    assert "Sem preço novo na última coleta" in body


def test_ritmo_sobe_com_429_e_volta_devagar():
    assert worker._ritmo_do_ciclo([]) == 1.0
    # Ciclo antigo, sem o campo: não inventa.
    assert worker._ritmo_do_ciclo([{"ts": 1}]) == 1.0
    assert worker._ritmo_do_ciclo([{"ts": 1, "pausas_429": 2}]) == 1.25
    assert worker._ritmo_do_ciclo(
        [{"ts": 1, "pausas_429": 1, "ritmo": 1.9}]) == worker._RITMO_MAX
    assert worker._ritmo_do_ciclo(
        [{"ts": 1, "pausas_429": 0, "ritmo": 1.5}]) == 1.35
    assert worker._ritmo_do_ciclo(
        [{"ts": 1, "pausas_429": 0, "ritmo": 1.05}]) == 1.0


def test_sem_anuncio_conta_falhas_e_poe_em_espera():
    agora = 1_000_000.0
    reg = {}
    for i in range(3):
        reg = worker._atualizar_sem_anuncio(reg, set(), ["Morto"], agora + i)
    assert reg["Morto"]["seguidas"] == 3
    cats, fora = worker._tirar_itens_em_espera(
        {"Caixas": ["Morto", "Vivo"]}, reg, agora + 3600)
    assert cats == {"Caixas": ["Vivo"]} and fora == ["Morto"]
    # Passado um dia, volta a ser tentado.
    cats, fora = worker._tirar_itens_em_espera(
        {"Caixas": ["Morto"]}, reg, agora + 25 * 3600)
    assert cats == {"Caixas": ["Morto"]} and fora == []
    # Trouxe preço: sai do registro.
    assert worker._atualizar_sem_anuncio(reg, {"Morto"}, [], agora) == {}


def test_sem_anuncio_duas_falhas_ainda_e_tentado():
    reg = {"X": {"seguidas": 2, "ultima": 999.0}}
    cats, fora = worker._tirar_itens_em_espera({"C": ["X"]}, reg, 1000.0)
    assert cats == {"C": ["X"]} and fora == []


def test_run_once_usa_ritmo_e_registra_espera(monkeypatch, tmp_path):
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "ok")
    monkeypatch.setattr(worker, "_caminho_sem_anuncio",
                        lambda: tmp_path / "sem.json")
    (tmp_path / "sem.json").write_text(
        '{"Morto": {"seguidas": 3, "ultima": %f}}' % time.time())
    monkeypatch.setattr(
        worker.scan_store, "load_historico_ciclos",
        lambda: [{"ts": 1, "pausas_429": 1, "ritmo": 1.0}])
    recebido = {}

    def _fake(categories, on_progress=None, falhas=None, ritmo=1.0,
              relatorio=None, **kw):
        recebido.update(categories=categories, ritmo=ritmo)
        relatorio.update(pausas_429=0, sem_preco=["B"],
                         comparacao_fontes={"razao_preco": 1.0})
        falhas.append("B")
        return [{"name": "A", "score": 1}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda *a: None)
    registrado = {}
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda itens, dur, **kw: registrado.update(kw))
    worker.run_once({"Caixas": ["A", "B", "C", "D", "E", "F", "Morto"]})
    assert recebido["ritmo"] == 1.25
    assert "Morto" not in recebido["categories"]["Caixas"]
    assert registrado["extras"]["em_espera"] == ["Morto"]
    assert registrado["extras"]["comparacao_fontes"] == {"razao_preco": 1.0}
    salvo = json.loads((tmp_path / "sem.json").read_text())
    assert salvo["B"]["seguidas"] == 1
    assert salvo["Morto"]["seguidas"] == 3


def test_run_once_falha_geral_nao_conta_como_sem_anuncio(
        monkeypatch, tmp_path):
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "ok")
    monkeypatch.setattr(worker, "_caminho_sem_anuncio",
                        lambda: tmp_path / "sem.json")
    nomes = [f"I{i}" for i in range(10)]

    def _fake(categories, on_progress=None, falhas=None, relatorio=None,
              **kw):
        relatorio.update(pausas_429=0, sem_preco=nomes[1:])
        return [{"name": "I0", "score": 1}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda *a: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: None)
    worker.run_once({"C": nomes})
    assert json.loads((tmp_path / "sem.json").read_text()) == {}


def test_ordenar_poe_atrasados_na_frente(monkeypatch):
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: {
        "ts": 1, "results": [
            {"name": "Alta", "score": 90},
            {"name": "Atrasado", "score": 10,
             "mantido_do_ciclo_anterior": True}]})
    out = worker._ordenar_por_nota_anterior(
        {"C": ["Alta", "Novo", "Atrasado"]})
    assert out == {"C": ["Atrasado", "Alta", "Novo"]}


@pytest.fixture(autouse=True)
def _sem_handler_de_sinal_real(monkeypatch):
    """`worker.main()` instala um handler de SIGTERM -- nos testes ele
    não pode vazar pro processo do pytest."""
    monkeypatch.setattr(worker.signal, "signal", lambda *a, **kw: None)
    # Rodadas rápidas do Top 20 desligadas por padrão nos testes (os de
    # main() conferem a espera exata); os testes delas ligam de volta.
    monkeypatch.setenv("LODOUT_TOP_RAPIDO_HORAS", "0")
    monkeypatch.setattr(worker, "_parar", False)
    monkeypatch.setattr(worker, "_escaneando", False)


def _worker_isolado(monkeypatch, tmp_path):
    monkeypatch.setattr(worker.gamedata, "check_for_updates",
                        lambda: {"changed": False, "error": None})
    monkeypatch.setattr(worker.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(worker.steam_news, "atualizar_noticias", lambda: "ok")
    monkeypatch.setattr(worker, "_caminho_sem_anuncio",
                        lambda: tmp_path / "sem.json")
    monkeypatch.setattr(worker, "_caminho_checkpoint",
                        lambda: tmp_path / "parcial.json")
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos",
                        lambda: [])
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: None)
    salvos = {}
    monkeypatch.setattr(worker.scan_store, "save_last_scan",
                        lambda cat, res: salvos.update(scan=res))
    monkeypatch.setattr(worker.ranking, "save_snapshot",
                        lambda res: salvos.update(ranking=res))
    return salvos


def test_run_once_grava_checkpoint_e_apaga_no_fim(monkeypatch, tmp_path):
    salvos = _worker_isolado(monkeypatch, tmp_path)
    vistos_no_meio = []

    def _fake(categories, on_resultado=None, **kw):
        out = []
        for i in range(6):
            r = {"name": f"I{i}", "score": i}
            out.append(r)
            on_resultado(r)
            if i == 4:
                vistos_no_meio.append(json.loads(
                    (tmp_path / "parcial.json").read_text()))
        return out

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    worker.run_once({"C": [f"I{i}" for i in range(6)]})
    assert len(vistos_no_meio[0]["results"]) == 5
    assert len(salvos["scan"]) == 6
    assert not (tmp_path / "parcial.json").exists()


def test_run_once_retoma_do_checkpoint(monkeypatch, tmp_path):
    salvos = _worker_isolado(monkeypatch, tmp_path)
    (tmp_path / "parcial.json").write_text(json.dumps({
        "inicio": time.time() - 600,
        "results": [{"name": "A", "score": 90}, {"name": "B", "score": 80}]}))
    recebido = {}

    def _fake(categories, pular=None, **kw):
        recebido["pular"] = pular
        return [{"name": "C", "score": 70}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    out = worker.run_once({"X": ["A", "B", "C"]})
    assert recebido["pular"] == {"A", "B"}
    assert [r["name"] for r in out] == ["A", "B", "C"]
    assert {r["name"] for r in salvos["scan"]} == {"A", "B", "C"}
    assert not (tmp_path / "parcial.json").exists()


def test_checkpoint_velho_ou_ruim_e_ignorado(monkeypatch, tmp_path):
    monkeypatch.setattr(worker, "_caminho_checkpoint",
                        lambda: tmp_path / "parcial.json")
    agora = time.time()
    assert worker._carregar_checkpoint(agora) is None
    (tmp_path / "parcial.json").write_text("{quebrado")
    assert worker._carregar_checkpoint(agora) is None
    (tmp_path / "parcial.json").write_text(json.dumps(
        {"inicio": agora - 4 * 3600, "results": [{"name": "A", "score": 1}]}))
    assert worker._carregar_checkpoint(agora) is None
    (tmp_path / "parcial.json").write_text(json.dumps(
        {"inicio": agora - 60, "results": [{"name": "A", "score": 1}, "lixo"]}))
    assert worker._carregar_checkpoint(agora)["results"] == [
        {"name": "A", "score": 1}]


def test_run_once_parada_no_meio_guarda_checkpoint_sem_gravar_scan(
        monkeypatch, tmp_path):
    salvos = _worker_isolado(monkeypatch, tmp_path)

    def _fake(categories, on_resultado=None, cancelled=None, **kw):
        on_resultado({"name": "A", "score": 1})
        worker._parar = True
        assert cancelled() is True
        return [{"name": "A", "score": 1}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    assert worker.run_once({"C": ["A", "B"]}) == []
    assert salvos == {}
    dados = json.loads((tmp_path / "parcial.json").read_text())
    assert [r["name"] for r in dados["results"]] == ["A"]


def test_sigterm_fora_do_scan_sai_e_dentro_so_marca(monkeypatch):
    monkeypatch.setattr(worker, "_escaneando", True)
    worker._ao_receber_sigterm(15, None)
    assert worker._parar is True
    monkeypatch.setattr(worker, "_escaneando", False)
    with pytest.raises(SystemExit):
        worker._ao_receber_sigterm(15, None)


def test_main_com_checkpoint_recente_retoma_sem_esperar(monkeypatch, tmp_path):
    monkeypatch.setattr(worker, "_caminho_checkpoint",
                        lambda: tmp_path / "parcial.json")
    (tmp_path / "parcial.json").write_text(json.dumps(
        {"inicio": time.time() - 60, "results": []}))
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos",
                        lambda: [{"ts": time.time() - 60}])
    rodou = []
    monkeypatch.setattr(worker, "run_once", lambda: rodou.append(1) or [{"name": "x"}])
    chamadas = []

    def _fake_sleep(segundos):
        chamadas.append(segundos)
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", _fake_sleep)
    with pytest.raises(KeyboardInterrupt):
        worker.main(intervalo_horas=6)
    # Sem a espera inicial: rodou o ciclo e só então dormiu o intervalo.
    assert rodou == [1]
    assert chamadas == [6 * 3600]


def _worker_main_uma_volta(monkeypatch):
    """Roda `main()` e para na 1a chamada de `time.sleep` (`while True`
    de verdade pararia a suite). Devolve os segundos passados pra sleep."""
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos", lambda: [])
    monkeypatch.setattr(worker, "run_once", lambda: [{"name": "x"}])
    chamadas = []

    def _fake_sleep(segundos):
        chamadas.append(segundos)
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", _fake_sleep)
    try:
        worker.main()
    except KeyboardInterrupt:
        pass
    return chamadas


def test_main_le_intervalo_do_env(monkeypatch):
    monkeypatch.setenv("LODOUT_WORKER_INTERVAL_HORAS", "2")
    chamadas = _worker_main_uma_volta(monkeypatch)
    assert chamadas == [2 * 3600]


def test_main_sem_env_usa_default(monkeypatch):
    monkeypatch.delenv("LODOUT_WORKER_INTERVAL_HORAS", raising=False)
    chamadas = _worker_main_uma_volta(monkeypatch)
    assert chamadas == [worker._INTERVALO_HORAS_DEFAULT * 3600]


def test_main_parametro_explicito_ignora_env(monkeypatch):
    monkeypatch.setenv("LODOUT_WORKER_INTERVAL_HORAS", "99")
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos", lambda: [])
    monkeypatch.setattr(worker, "run_once", lambda: [{"name": "x"}])
    chamadas = []

    def _fake_sleep(segundos):
        chamadas.append(segundos)
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", _fake_sleep)
    try:
        worker.main(intervalo_horas=1.0)
    except KeyboardInterrupt:
        pass
    assert chamadas == [3600]


# ── server: /item/<name> (página de detalhe) ───────────────

def test_item_detail_404_para_nome_inexistente(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    resp = client.get("/item/Nao Existe")
    assert resp.status_code == 404


def test_item_detail_mostra_nota_e_preco(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": [{"factor": "mediana", "delta": 20, "label": "Preço baixo (+20)"}],
         "reasons": ["Preço abaixo da mediana"]},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/item/AK-47 | Redline (Field-Tested)")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "85" in body
    assert "R$" in body
    # achado 2026-11-08 (referência visual: FACEIT): nota grande só no
    # card de destaque da página do item (um item em foco), diferente
    # do anel compacto de listas/tabelas (home/ranking/comparar/
    # parecidos/watchlist/trades/portfólio).
    # 31/12 (pedido do usuário): o resumo tem um padrão só (`res-*`).
    assert 'class="res-valor res-nota"><span class="nota nota-alta"' in body


def test_item_detail_tem_hero_cinematografico(client, monkeypatch, tmp_path):
    """Rodada 2: cabeçalho virou hero com listras, brilho da raridade e
    a imagem grande inclinada -- sem perder o h1 nem os links."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "icon": "skin-icon-hash", "case_label": "", "category": "Rifles",
         "name_color": "EB4B4B", "pump_risk": {"level": "low"},
         "breakdown": [], "raridade_classe": "raridade-covert", "raridade_titulo": "Raridade: Covert"},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")

    # 13/12 (identidade): a raridade do item vai na seção, para o fio e o
    # brilho na cor dela.
    assert "item-hero-unificado" in body and "raridade-covert" in body
    assert 'class="hero-imagem item-hero-imagem raridade-covert"' in body
    assert 'class="titulo-item"' in body
    assert "Ver no Mercado da Steam" in body


def test_item_detail_fiel_ao_proposito_sem_poluicao(client, monkeypatch, tmp_path):
    """Verifica que a página do item mantém o design calmo e focado:
    sem barras flutuantes intrusivas (sticky bar), sem caixa de arbitragem CSFloat/PIX,
    e sem gavetas de comparação soltas."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "icon": "skin-icon-hash", "case_label": "", "category": "Rifles",
         "name_color": "EB4B4B", "pump_risk": {"level": "low"},
         "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")

    assert 'id="item-sticky-bar"' not in body
    assert 'arbitragem-box' not in body
    assert 'CSFloat' not in body
    assert 'id="barra-comparar"' not in body


def test_item_detail_simulador_limpo_com_copiar_oferta(client, monkeypatch, tmp_path):
    """Verifica que o simulador na ficha do item é limpo, direto e sem abas
    desnecessárias, mantendo o botão de copiar a oferta simulada."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")

    assert 'class="simulador-encomenda-box"' in body
    assert 'id="sim-input-encomenda"' in body
    assert 'id="btn-copiar-sim-oferta"' in body
    assert 'class="simulador-abas"' not in body
    assert 'id="painel-sim-reversa"' not in body


def test_item_detail_sem_fila_tem_botao_copiar_encomenda(client, monkeypatch, tmp_path):
    """Quando o item não tem dados de fila (encomenda_sugestao é None),
    o valor do 'encomende por até' também deve ser um botão copiar-preco."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "category": "Rifles", "pump_risk": {"level": "low"},
         "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    # 21/11: o quadro de encomenda virou o simulador (página enxuta).
    assert 'btn-copiar-simulador' in body
    # 29/11 (crítica): sem fila, o campo começa vazio -- antes vinha com 85%
    # do preço (42,50) e o lucro aparecia em verde sem ninguém digitar. O
    # botão fica desligado até a pessoa digitar uma oferta.
    assert 'data-copiar-preco="42,50"' not in body
    assert 'value="" placeholder="ex.: 45,00"' in body
    slider = body.split('id="sim-slider-encomenda"', 1)[1].split(">", 1)[0]
    assert " hidden" in slider
    botao = body.split('id="btn-copiar-sim-oferta"', 1)[1].split(">", 1)[0]
    assert "disabled" in botao and "data-copiar-preco" not in botao
    assert ">Fila desconhecida<" in body


def test_item_detail_fileira_de_stats_com_nota_em_destaque(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "liquidity_depth": {"days": 45.0, "avg_volume": 2.0, "supply": 90,
                             "band": "fino",
                             "label": "~45d de listagens no ritmo atual (2/dia)"}},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")

    assert 'class="resumo-cards resumo-cards-item"' in body
    assert 'class="card card-nota-destaque"' in body
    assert 'class="card res-liquidez"' in body and "gauge-liquidez-fino" in body
    # A fileira é escopada à página do item -- as páginas internas
    # continuam com os cards normais.
    assert "resumo-cards-item" in body


def test_item_detail_mostra_card_de_liquidez(client, monkeypatch, tmp_path):
    """`signals.liquidity_depth()` já calcula isto em todo scan, mas até
    2026-11-02 não aparecia em lugar nenhum da UI -- achado numa
    pesquisa de como outros sites de skin expõem liquidez."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": [],
         "liquidity_depth": {"days": 45.0, "avg_volume": 2.0, "supply": 90,
                             "band": "fino",
                             "label": "~45d de listagens no ritmo atual (2/dia)"}},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert "Liquidez" in body
    assert "Baixa liquidez" in body
    assert 'class="card res-liquidez"' in body and "gauge-liquidez-fino" in body
    assert "~45d de listagens no ritmo atual (2/dia)" in body


def test_item_detail_sem_liquidity_depth_nao_mostra_card(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/Item X").data.decode("utf-8")
    assert "Liquidez" not in body


def test_index_sparkline_nao_tem_preenchimento_em_gradiente(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    agora = time.time()
    hist = [
        {"ts": agora - 2 * 86400, "price": 10.0},
        {"ts": agora - 1 * 86400, "price": 12.0},
    ]
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history",
        lambda name: hist)
    body = client.get("/").data.decode("utf-8")
    # O gradiente metálico da marca (13/12) saiu com a logo branca de 14/12.
    # No rodapé há o coração da Doação em relevo (30/12): a regra é do gráfico.
    assert "<linearGradient" not in body.split("<footer", 1)[0]
    assert "<polygon" not in body


# ── server: robots.txt / csp-report ─────────────────────────

def test_robots_txt_bloqueia_admin(client):
    resp = client.get("/robots.txt")
    assert "Disallow: /admin" in resp.data.decode("utf-8")


def test_csp_report_aceita_post_e_responde_204(client):
    resp = client.post("/api/csp-report", data='{"csp-report": {}}',
                       content_type="application/csp-report")
    assert resp.status_code == 204


# ── server: banner de scan desatualizado ────────────────────

def test_index_banner_scan_desatualizado(client, monkeypatch, tmp_path):
    resultados = [{"name": "A", "score": 80, "price": 10.0, "case_label": "",
                  "pump_risk": {"level": "low"}, "breakdown": []}]
    p = tmp_path / "scanner_last.json"
    velho = time.time() - 100 * 3600
    scan_store.save_last_scan("Facas", resultados, path=p, now=velho)
    original_load = scan_store.load_last_scan
    monkeypatch.setattr(
        scan_store, "load_last_scan", lambda: original_load(path=p))
    resp = client.get("/")
    body = resp.data.decode("utf-8")
    assert "Preços atrasados." in body and "Valores de " in body
    # Atraso dito uma vez (28/11): só a faixa; a linha de status e o
    # rodapé não repetem.
    assert "atualização atrasada" not in body
    assert "Dados atrasados" not in body
    # Nem a promessa "Próxima atualização: a qualquer momento" (28/11).
    assert "Próxima atualização" not in body


def test_index_sem_banner_quando_scan_recente(client, monkeypatch, tmp_path):
    resultados = [{"name": "A", "score": 80, "price": 10.0, "case_label": "",
                  "pump_risk": {"level": "low"}, "breakdown": []}]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/catalogo").data.decode("utf-8")
    assert "Preços atrasados." not in body
    assert "status-scan-recente" in body


# ── charts: css_class ────────────────────────────────────────

def test_line_chart_svg_css_class_customizavel():
    svg = charts.line_chart_svg(
        [{"total": 1}, {"total": 2}], css_class="mini-sparkline")
    assert 'class="mini-sparkline"' in svg


def test_line_chart_svg_default_mantem_classe_antiga():
    svg = charts.line_chart_svg([{"total": 1}, {"total": 2}])
    assert 'class="grafico-historico"' in svg


# ── scan_progress ─────────────────────────────────────────

def test_scan_progress_round_trip(tmp_path):
    p = tmp_path / "scan_progress.json"
    scan_progress.registrar(5, 185, "AK-47 | Redline", path=p)
    carregado = scan_progress.carregar(path=p)
    assert carregado["indice"] == 5
    assert carregado["total"] == 185
    assert carregado["item"] == "AK-47 | Redline"


def test_scan_progress_ausente_e_none(tmp_path):
    assert scan_progress.carregar(path=tmp_path / "nao_existe.json") is None


def test_admin_mostra_progresso(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.scan_progress.carregar",
        lambda: {"indice": 10, "total": 185, "item": "Item X", "ts": time.time()})
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.get("/admin")
    assert "Item X" in resp.data.decode("utf-8")


def test_admin_formata_quando_dos_ciclos_em_vez_de_timestamp_cru(
        client, monkeypatch):
    """Achado 2026-10-27: /status já formatava `c["ts"]` com idade_txt
    ("há X min") antes de passar pro template; /admin lia a mesma lista
    de scan_store.load_historico_ciclos e mostrava o epoch cru
    (`{{ c.ts|int }}`, tipo "1792500195") porque nunca recebeu o mesmo
    tratamento."""
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    ts_fixo = 1700000000.0  # epoch arbitrário, fixo -- não depende do "agora"
    monkeypatch.setattr(
        "lodout.public_site.server.scan_store.load_historico_ciclos",
        lambda: [{"ts": ts_fixo, "itens": 152,
                 "duracao_min": 22.3, "sucesso": True}])
    client.post("/admin/login", data={"senha": "segredo"})
    body = client.get("/admin").data.decode("utf-8")
    assert "152 itens" in body
    # 31/12: dia e hora da coleta na tabela; a idade fica no title.
    assert 'title="há ' in body and "14/11, 19h13" in body
    assert str(int(ts_fixo)) not in body  # nenhum epoch cru na página


# ── worker_alert ─────────────────────────────────────────────

def test_worker_alert_sem_webhook_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.delenv("LODOUT_ADMIN_DISCORD_WEBHOOK", raising=False)
    ciclos = [{"ts": time.time() - 10 * 3600, "itens": 0}]
    assert worker_alert.verificar_e_alertar(
        ciclos, path=tmp_path / "estado.json") is False


def test_worker_alert_sucesso_recente_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    ciclos = [{"ts": time.time() - 100, "itens": 5}]
    assert worker_alert.verificar_e_alertar(
        ciclos, path=tmp_path / "estado.json") is False


def test_worker_alert_manda_quando_atrasado(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.discord_notify, "enviar", lambda url, msg: True)
    ciclos = [{"ts": time.time() - 10 * 3600, "itens": 0}]
    assert worker_alert.verificar_e_alertar(
        ciclos, path=tmp_path / "estado.json") is True


def test_worker_alert_dedup_nao_manda_de_novo(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(1) or True)
    p = tmp_path / "estado.json"
    ciclos = [{"ts": time.time() - 10 * 3600, "itens": 0}]
    assert worker_alert.verificar_e_alertar(ciclos, path=p) is True
    assert worker_alert.verificar_e_alertar(ciclos, path=p) is False
    assert len(chamadas) == 1


# ── worker_alert: disco cheio ─────────────────────────────────
# `verificar_disco_e_alertar` não tinha NENHUM teste (achado de
# auditoria de cobertura, 2026-11-04) -- justo o alerta pensado pra
# avisar antes do disco da VM encher sem ninguém notar (ver docstring
# do módulo).

def _uso_disco(total=100.0, livre=50.0):
    return SimpleNamespace(total=total, used=total - livre, free=livre)


def test_worker_alert_disco_sem_webhook_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.delenv("LODOUT_ADMIN_DISCORD_WEBHOOK", raising=False)
    monkeypatch.setattr(
        worker_alert.shutil, "disk_usage",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError(
            "não devia nem checar o disco sem webhook configurado")))
    assert worker_alert.verificar_disco_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_disco_acima_do_limite_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.shutil, "disk_usage",
        lambda *a, **k: _uso_disco(total=100.0, livre=50.0))
    assert worker_alert.verificar_disco_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_disco_abaixo_do_limite_manda(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.shutil, "disk_usage",
        lambda *a, **k: _uso_disco(total=100.0, livre=5.0))
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(msg) or True)
    assert worker_alert.verificar_disco_e_alertar(
        path=tmp_path / "estado.json") is True
    assert "5,0%" in chamadas[0]  # vírgula decimal (29/11)


def test_worker_alert_disco_dedup_nao_manda_de_novo(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.shutil, "disk_usage",
        lambda *a, **k: _uso_disco(total=100.0, livre=5.0))
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(1) or True)
    p = tmp_path / "estado.json"
    assert worker_alert.verificar_disco_e_alertar(path=p) is True
    assert worker_alert.verificar_disco_e_alertar(path=p) is False
    assert len(chamadas) == 1


def test_worker_alert_disco_erro_ao_checar_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")

    def _falha(*a, **k):
        raise OSError("disco inacessível")

    monkeypatch.setattr(worker_alert.shutil, "disk_usage", _falha)
    assert worker_alert.verificar_disco_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_disco_total_zero_nao_alerta(monkeypatch, tmp_path):
    # Guarda contra divisão por zero (partição relatando total=0) --
    # sem o `if not uso.total` no código, isto levantaria ZeroDivisionError.
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.shutil, "disk_usage",
        lambda *a, **k: _uso_disco(total=0.0, livre=0.0))
    assert worker_alert.verificar_disco_e_alertar(
        path=tmp_path / "estado.json") is False


# ── worker_alert: backup atrasado ──────────────────────────────

def test_worker_alert_backup_sem_webhook_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.delenv("LODOUT_ADMIN_DISCORD_WEBHOOK", raising=False)
    monkeypatch.setattr(
        worker_alert.db_backup, "idade_dos_backups",
        lambda **k: (_ for _ in ()).throw(AssertionError(
            "não devia nem checar a idade sem webhook configurado")))
    assert worker_alert.verificar_backup_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_backup_sem_nenhum_ainda_nao_alerta(monkeypatch, tmp_path):
    # Instalação nova (nenhum grupo tem backup ainda) não é atraso.
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.db_backup, "idade_dos_backups",
        lambda **k: {"banco": None, "notas": None, "json": None})
    assert worker_alert.verificar_backup_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_backup_recente_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.db_backup, "idade_dos_backups",
        lambda **k: {"banco": 5.0, "notas": 5.0, "json": 5.0})
    assert worker_alert.verificar_backup_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_backup_atrasado_manda(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.db_backup, "idade_dos_backups",
        lambda **k: {"banco": 72.0, "notas": 5.0, "json": None})
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(msg) or True)
    assert worker_alert.verificar_backup_e_alertar(
        path=tmp_path / "estado.json") is True
    assert "banco há 72h" in chamadas[0]
    assert "notas" not in chamadas[0]


def test_worker_alert_backup_dedup_nao_manda_de_novo(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(
        worker_alert.db_backup, "idade_dos_backups",
        lambda **k: {"banco": 72.0, "notas": None, "json": None})
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(1) or True)
    p = tmp_path / "estado.json"
    assert worker_alert.verificar_backup_e_alertar(path=p) is True
    assert worker_alert.verificar_backup_e_alertar(path=p) is False
    assert len(chamadas) == 1


# ── worker_alert: catálogo amplo travado ───────────────────────

def test_worker_alert_catalogo_sem_webhook_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.delenv("LODOUT_ADMIN_DISCORD_WEBHOOK", raising=False)
    monkeypatch.setattr(
        worker_alert.catalogo, "ligado",
        lambda: (_ for _ in ()).throw(AssertionError(
            "não devia nem checar o catálogo sem webhook configurado")))
    assert worker_alert.verificar_catalogo_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_catalogo_desligado_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: False)
    monkeypatch.setattr(
        worker_alert.catalogo, "resumo",
        lambda: (_ for _ in ()).throw(AssertionError(
            "não devia ler o resumo com o catálogo desligado")))
    assert worker_alert.verificar_catalogo_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_catalogo_sem_volta_ainda_nao_alerta(monkeypatch, tmp_path):
    # Catálogo ligado agora mesmo (nenhuma volta completa ainda) não é atraso.
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(
        worker_alert.catalogo, "resumo", lambda: {"ultima_completa_ts": None})
    assert worker_alert.verificar_catalogo_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_catalogo_recente_nao_alerta(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(
        worker_alert.catalogo, "resumo",
        lambda: {"ultima_completa_ts": time.time() - 5 * 3600})
    assert worker_alert.verificar_catalogo_e_alertar(
        path=tmp_path / "estado.json") is False


def test_worker_alert_catalogo_atrasado_manda(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(
        worker_alert.catalogo, "resumo",
        lambda: {"ultima_completa_ts": time.time() - 80 * 3600,
                 "motivo": "bloqueio", "bloqueios": 4})
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(msg) or True)
    assert worker_alert.verificar_catalogo_e_alertar(
        path=tmp_path / "estado.json") is True
    assert "80h" in chamadas[0]
    assert "bloqueio" in chamadas[0]


def test_worker_alert_catalogo_dedup_nao_manda_de_novo(monkeypatch, tmp_path):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(
        worker_alert.catalogo, "resumo",
        lambda: {"ultima_completa_ts": time.time() - 80 * 3600,
                 "motivo": "bloqueio", "bloqueios": 4})
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(1) or True)
    p = tmp_path / "estado.json"
    assert worker_alert.verificar_catalogo_e_alertar(path=p) is True
    assert worker_alert.verificar_catalogo_e_alertar(path=p) is False
    assert len(chamadas) == 1


def test_worker_alert_catalogo_404_em_varias_fatias_alerta_antes_das_72h(
        monkeypatch, tmp_path):
    agora = time.time()
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(worker_alert.catalogo, "resumo", lambda: {
        "ultima_completa_ts": agora - 5 * 3600,  # volta real ainda fresca
        "fim_ultima_rodada_ts": agora - 60,
        "motivo": "incompleta_404",
        "erros_404_fatias_rodada": 10,
        "itens_ultima": 2960,
    })
    chamadas = []
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: chamadas.append(msg) or True)
    p = tmp_path / "estado.json"
    assert worker_alert.verificar_catalogo_e_alertar(now=agora, path=p) is True
    assert "10 categoria(s)" in chamadas[0] and "2960" in chamadas[0]
    # Mesma rodada não gera alerta novo na checagem seguinte.
    assert worker_alert.verificar_catalogo_e_alertar(
        now=agora + 60, path=p) is False
    assert len(chamadas) == 1


def test_worker_alert_catalogo_404_isolado_nao_antecipa_alerta(
        monkeypatch, tmp_path):
    agora = time.time()
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    monkeypatch.setattr(worker_alert.catalogo, "ligado", lambda: True)
    monkeypatch.setattr(worker_alert.catalogo, "resumo", lambda: {
        "ultima_completa_ts": agora - 5 * 3600,
        "fim_ultima_rodada_ts": agora - 60,
        "motivo": "incompleta_404",
        "erros_404_fatias_rodada": 1,
        "itens_ultima": 30000,
    })
    monkeypatch.setattr(
        worker_alert.discord_notify, "enviar",
        lambda url, msg: (_ for _ in ()).throw(AssertionError("nao devia alertar")))
    assert worker_alert.verificar_catalogo_e_alertar(
        now=agora, path=tmp_path / "estado.json") is False


# ── worker: ordenação por nota anterior + progresso ─────────

def test_ordenar_por_nota_anterior_prioriza_nota_alta(monkeypatch, tmp_path):
    scan_path = tmp_path / "scanner_last.json"
    scan_store.save_last_scan(
        "Facas", [{"name": "Baixa", "score": 10}, {"name": "Alta", "score": 90}],
        path=scan_path)
    original_load = scan_store.load_last_scan
    monkeypatch.setattr(
        worker.scan_store, "load_last_scan",
        lambda: original_load(path=scan_path))
    out = worker._ordenar_por_nota_anterior({"Facas": ["Baixa", "Alta", "Nova"]})
    assert out["Facas"][0] == "Alta"
    assert out["Facas"][1] == "Nova"  # score 50 (desconhecida) > 10
    assert out["Facas"][2] == "Baixa"


def test_on_progress_grava_scan_progress(monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        worker.scan_progress, "registrar",
        lambda i, t, nome: chamadas.append((i, t, nome)))
    worker._on_progress("[3/10] AK-47 | Redline")
    assert chamadas == [(3, 10, "AK-47 | Redline")]


def test_on_progress_ignora_mensagem_sem_formato(monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        worker.scan_progress, "registrar",
        lambda *a: chamadas.append(a))
    worker._on_progress("mensagem qualquer")
    assert chamadas == []


# ── server: /comparar ────────────────────────────────────────

def test_comparar_sem_nomes_mostra_vazio(client):
    resp = client.get("/comparar")
    assert resp.status_code == 200
    assert "Nenhum item selecionado" in resp.data.decode("utf-8")


def test_comparar_lista_itens_pedidos(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "medium"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/comparar?nomes=Item A,Item B")
    body = resp.data.decode("utf-8")
    assert "Item A" in body
    assert "Item B" in body


def test_comparar_mostra_icone_com_raridade(client, monkeypatch, tmp_path):
    """achado 2026-11-07: o cabeçalho de /comparar mostrava a imagem
    solta (sem o quadro nem a borda de raridade que a home já tinha) --
    _candidatos_filtrados já calculava icon_url/raridade_classe pra
    esses itens, só o template não usava."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "icon": "hash-a", "name_color": "EB4B4B"},
    ])
    body = client.get("/comparar?nomes=Item A").data.decode("utf-8")
    # Tamanho cheio (88px) desde 2026-11-08 -- até 3 itens lado a lado
    # cabe o mesmo tratamento do destaque da vitrine, não a moldura
    # compacta de 40px (essa continua só em Ranking/listas densas).
    assert "icone-item-quadro-compacto" not in body
    assert "icone-item-quadro-com-imagem" in body
    assert "raridade-covert" in body
    assert 'title="Raridade: Oculto (vermelho)"' in body


def test_comparar_mostra_liquidez(client, monkeypatch, tmp_path):
    """Achado 2026-11-02 (varredura de código morto/consistência): a
    tabela de /comparar tinha Preço/Nota/Caixa/Risco/Tendência mas não
    Liquidez, mesmo o dado já vindo em cada item (mesmo campo usado no
    index e no card de item.html)."""
    resultados = [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "liquidity_depth": {"days": 45.0, "avg_volume": 2.0, "supply": 90,
                             "band": "fino",
                             "label": "~45d de listagens no ritmo atual (2/dia)"}},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "medium"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A,Item B").data.decode("utf-8")
    assert '<td role="cell">Liquidez</td>' in body
    assert 'class="liquidez liquidez-fino"' in body
    assert "~45d de listagens no ritmo atual (2/dia)" in body


def test_comparar_main_sem_pagina_texto(client):
    """.pagina-texto trava <main> em 640px -- bom pra prosa, estreito
    demais pra uma tabela de 2-3 itens: com nome comprido, o texto do
    cabeçalho vazava visualmente pra fora da tabela (achado 2026-11-01).
    /comparar precisa da largura cheia de <main> (960px)."""
    body = client.get("/comparar").data.decode("utf-8")
    assert '<main id="conteudo">' in body
    assert 'class="pagina-texto"' not in body


def test_comparar_nota_fica_dentro_da_celula_certa(client, monkeypatch,
                                                    tmp_path):
    """achado 2026-10-31: a linha "Nota" aplicava class="nota ..." no
    próprio <td> (não num <span> dentro dele, como em index.html/
    item.html) -- .nota tem display:inline-grid (anel), que tira o <td> do
    layout de tabela e todas as notas colapsavam visualmente na
    primeira coluna. A nota precisa estar num <span> dentro do <td>."""
    resultados = [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A,Item B").data.decode("utf-8")
    assert '<td class="nota' not in body
    # Item A (80, a maior nota da linha) ganha o destaque descritivo --
    # ver test_comparar_destaca_menor_preco_e_maior_nota_na_linha.
    assert '<td role="cell" class="valor-destaque-linha"><span class="nota nota-alta">' in body
    assert '<td role="cell"><span class="nota nota-media">' in body
    assert '<span class="nota-numero">80</span>' in body
    assert '<span class="nota-numero">60</span>' in body


def test_comparar_destaca_menor_preco_e_maior_nota_na_linha(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item C", "score": 70, "price": 20.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A,Item B,Item C").data.decode("utf-8")
    linha_preco = body.split(">Preço<", 1)[1].split("</tr>", 1)[0]
    linha_nota = body.split(">Nota<", 1)[1].split("</tr>", 1)[0]
    # Item B tem o menor preço (5.0) e Item A a maior nota (80) -- só
    # esses dois ganham o destaque, nunca um "melhor" geral.
    celulas_preco = linha_preco.split("<td")[1:]
    assert "valor-destaque-linha" in celulas_preco[1]  # Item B
    assert "valor-destaque-linha" not in celulas_preco[0]
    assert "valor-destaque-linha" not in celulas_preco[2]
    assert "menor preço nesta linha" in celulas_preco[1]
    celulas_nota = linha_nota.split("<td")[1:]
    assert "valor-destaque-linha" in celulas_nota[0]  # Item A
    assert "valor-destaque-linha" not in celulas_nota[1]
    assert "valor-destaque-linha" not in celulas_nota[2]
    assert "maior nota nesta linha" in celulas_nota[0]


def test_comparar_sem_destaque_quando_valores_empatam(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 70, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 70, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A,Item B").data.decode("utf-8")
    assert "valor-destaque-linha" not in body


def test_comparar_sem_destaque_com_1_item_so(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 70, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A").data.decode("utf-8")
    assert "valor-destaque-linha" not in body


def test_comparar_com_1_item_mostra_aviso_pra_adicionar_mais(
        client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 70, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A").data.decode("utf-8")
    assert "Só 1 item selecionado" in body
    assert "Compare 2 ou 3" in body


def test_comparar_com_2_itens_nao_mostra_aviso(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item A", "score": 70, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/comparar?nomes=Item A,Item B").data.decode("utf-8")
    assert "Só 1 item selecionado" not in body


def test_comparar_ignora_nome_inexistente(client, monkeypatch, tmp_path):
    resultados = [{"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
                  "pump_risk": {"level": "low"}, "breakdown": []}]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/comparar?nomes=Item A,Fantasma")
    body = resp.data.decode("utf-8")
    assert "Item A" in body
    assert "Fantasma" not in body


# ── server: /readyz ──────────────────────────────────────────

def test_readyz_sem_banco_e_ready(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "lodout.public_site.server.db_backup._DB_PATH",
        tmp_path / "nao_existe.db")
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.get_json()["ready"] is True


def test_readyz_com_banco_valido_e_ready(client, monkeypatch, tmp_path):
    import sqlite3
    db = tmp_path / "x.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.close()
    monkeypatch.setattr("lodout.public_site.server.db_backup._DB_PATH", db)
    resp = client.get("/readyz")
    assert resp.get_json()["ready"] is True


def test_readyz_com_banco_corrompido_nao_e_ready(client, monkeypatch, tmp_path):
    db = tmp_path / "corrompido.db"
    db.write_bytes(b"isto nao e um sqlite valido nem perto")
    monkeypatch.setattr("lodout.public_site.server.db_backup._DB_PATH", db)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.get_json()["ready"] is False


# ── item.html: aposentadoria + preço coletado ──────────────

def test_item_detail_mostra_tempo_de_aposentadoria(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Chroma 2 Case", "score": 85, "price": 1.0, "case_label": "Chroma 2 Case (aposentada em 01/01/2020)",
         "case_retired_at": "2020-01-01", "pump_risk": {"level": "low"},
         "category": "Caixas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/item/Chroma 2 Case")
    corpo = resp.data.decode("utf-8")
    assert "Fora do jogo há" in corpo and "<dd>01/01/2020</dd>" in corpo
    # Vírgula decimal (auditoria técnica 29/11: saía "6.9 anos").
    import re as _re
    assert _re.search(r"\d+,\d anos", corpo) and not _re.search(r"\d+\.\d anos", corpo)


def test_item_detail_sem_data_aposentadoria_nao_mostra_card(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/item/Item X")
    assert "Fora do jogo há" not in resp.data.decode("utf-8")


def test_item_detail_mostra_itens_da_caixa(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Chroma 2 Case", "score": 85, "price": 1.0, "case_label": "Descontinuada",
         "case": "Chroma 2 Case", "pump_risk": {"level": "low"},
         "category": "Caixas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/Chroma 2 Case").data.decode("utf-8")
    assert "desta caixa no Lodout" in body


def test_item_detail_sem_caixa_nao_mostra_card_de_itens(client, monkeypatch, tmp_path):
    resultados = [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/item/Item X").data.decode("utf-8")
    assert "desta caixa no Lodout" not in body


# ── erro_stats ────────────────────────────────────────────────

def test_agregar_por_tipo_conta_por_excecao():
    linhas = [
        "2026-10-25 10:00:00,000 ERROR 500 em /x: ValueError('a')",
        "2026-10-25 10:01:00,000 ERROR 500 em /y: ValueError('b')",
        "2026-10-25 10:02:00,000 ERROR 500 em /z: KeyError('c')",
        "2026-10-25 10:03:00,000 ERROR CSP violation: {}",
    ]
    out = dict(erro_stats.agregar_por_tipo(linhas))
    assert out["ValueError"] == 2
    assert out["KeyError"] == 1
    assert out["CSP violation"] == 1


def test_agregar_por_tipo_linha_sem_match_e_outro():
    out = dict(erro_stats.agregar_por_tipo(["linha qualquer sem padrao"]))
    assert out["Outro"] == 1


def test_serie_por_dia_agrupa_por_data():
    linhas = [
        "2026-10-24 10:00:00,000 ERROR x",
        "2026-10-25 10:00:00,000 ERROR x",
        "2026-10-25 11:00:00,000 ERROR x",
    ]
    out = dict(erro_stats.serie_por_dia(linhas))
    assert out["2026-10-24"] == 1
    assert out["2026-10-25"] == 2


def test_serie_por_dia_limita_quantidade_de_dias():
    linhas = [f"2026-10-{d:02d} 10:00:00,000 ERROR x" for d in range(1, 20)]
    out = erro_stats.serie_por_dia(linhas, dias=5)
    assert len(out) == 5


# ── latencia ──────────────────────────────────────────────────

def test_latencia_resumo_calcula_media():
    latencia.reset()
    latencia.registrar("index", 10.0)
    latencia.registrar("index", 20.0)
    resumo = latencia.resumo()
    assert len(resumo) == 1
    assert resumo[0]["endpoint"] == "index"
    assert resumo[0]["media_ms"] == 15.0
    assert resumo[0]["contagem"] == 2
    latencia.reset()


def test_latencia_ignora_endpoint_vazio():
    latencia.reset()
    latencia.registrar("", 10.0)
    assert latencia.resumo() == []


def test_requisicao_real_registra_latencia(client, monkeypatch, tmp_path):
    latencia.reset()
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    client.get("/")
    resumo = latencia.resumo()
    assert any(r["endpoint"] == "index" for r in resumo)
    latencia.reset()


# ── icon_cache ────────────────────────────────────────────────

def _jpeg_minimo() -> bytes:
    """JPEG de verdade (2x2), não só bytes arbitrários -- a partir de
    2026-11-01 `icon_cache.obter()` reencoda pra WebP (ver
    `_reencodar_webp`), e `Image.open()` rejeita bytes que não são uma
    imagem válida."""
    from io import BytesIO as _BytesIO
    from PIL import Image
    buf = _BytesIO()
    Image.new("RGB", (2, 2), (200, 50, 50)).save(buf, format="JPEG")
    return buf.getvalue()


def test_icon_cache_sem_hash_devolve_none():
    assert icon_cache.obter("") is None


def test_icon_cache_le_do_disco_sem_rede(monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    p = icon_cache._caminho("abc123", icon_cache.TAMANHO_PADRAO)
    # Leitura de cache-hit não reencoda -- devolve o que já tá no disco,
    # bytes arbitrários servem pra testar só esse caminho.
    p.write_bytes(b"fake-webp-bytes")

    def _boom(*a, **kw):
        raise AssertionError("não deveria bater na rede com cache em disco")

    import httpx
    monkeypatch.setattr(httpx, "get", _boom)
    assert icon_cache.obter("abc123") == b"fake-webp-bytes"


def test_icon_cache_falha_de_rede_devolve_none(monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)

    def _boom(*a, **kw):
        raise OSError("rede fora")

    import httpx
    monkeypatch.setattr(httpx, "get", _boom)
    assert icon_cache.obter("semcache") is None


_HASH_REAL = (
    "i0CoZ81Ui0m-9KwlBY1L_18myuGuq1wfhWSaZgMttyVfPaERSR0Wqmu7LAocGIGz3UqlXOLrxM"
    "-vMGmW8VNxu5Dx60noTyL8ypexwjFS4_ega6F_H_eAMWrEwL9JtORqRiSygRI1jDCAnobsLGXB"
    "awMlXJohFLRY5BO5kILiMuzrsQTWi9gWnyr9insYuCZj5LtQVaEk5OSJ2CFIuQ75")


def test_icon_cache_preserva_hash_real_na_url(monkeypatch, tmp_path):
    """Hash da Steam tem "-" e "_" e ~200 caracteres. Um filtro
    `isalnum()[:128]` montava URL que dava 404 pra todo item -- nenhum
    ícone aparecia no site (2026-10-30)."""
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    pedidas = []

    class _Resp:
        status_code = 200
        content = _jpeg_minimo()

    def _get(url, **kw):
        pedidas.append((url, kw))
        return _Resp()

    import httpx
    monkeypatch.setattr(httpx, "get", _get)
    # Reencodado pra WebP (ver _processar) -- não é mais o mesmo
    # byte-a-byte que `content`, só confere a assinatura do formato.
    assert icon_cache.obter(_HASH_REAL)[:4] == b"RIFF"
    url, kw = pedidas[0]
    assert f"/economy/image/{_HASH_REAL}/" in url
    assert kw.get("follow_redirects") is True
    assert icon_cache._caminho(_HASH_REAL, icon_cache.TAMANHO_PADRAO).exists()


def test_icon_cache_sanitiza_hash_malicioso():
    assert icon_cache._sanitizar("../../etc/passwd") == "etcpasswd"


def test_icon_cache_processar_converte_jpeg_valido():
    from PIL import Image
    from io import BytesIO
    saida = icon_cache._processar(_jpeg_minimo(), 192)
    assert saida[:4] == b"RIFF"
    assert saida[8:12] == b"WEBP"
    with Image.open(BytesIO(saida)) as im:
        assert im.format == "WEBP"
        assert im.size == (192, 192)


def test_icon_cache_processar_preserva_transparencia():
    from PIL import Image
    from io import BytesIO

    origem = BytesIO()
    imagem = Image.new("RGBA", (384, 384), (0, 0, 0, 0))
    for x in range(150, 230):
        for y in range(170, 210):
            imagem.putpixel((x, y), (220, 40, 30, 255))
    imagem.save(origem, format="PNG")

    saida = icon_cache._processar(origem.getvalue(), 384)

    with Image.open(BytesIO(saida)) as resultado:
        assert resultado.mode == "RGBA"
        assert resultado.getpixel((2, 2))[3] == 0          # canto continua transparente
        assert resultado.getpixel((192, 192))[3] == 255    # arte no centro


def test_icon_cache_enquadra_a_arte_ocupando_o_quadro():
    """v4: arte pequena com margem transparente grande (caixas ocupavam
    ~50% do quadro da Steam) passa a ocupar 88% do lado, centralizada."""
    from PIL import Image
    from io import BytesIO
    origem = Image.new("RGBA", (384, 384), (0, 0, 0, 0))
    for x in range(120, 312):          # arte 192x96, deslocada pra baixo
        for y in range(200, 296):
            origem.putpixel((x, y), (200, 160, 40, 255))
    buf = BytesIO(); origem.save(buf, format="PNG")
    with Image.open(BytesIO(icon_cache._processar(buf.getvalue(), 384))) as r:
        caixa = r.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    largura = caixa[2] - caixa[0]
    assert abs(largura - 384 * icon_cache._OCUPACAO) <= 2     # ocupa 88%
    centro_y = (caixa[1] + caixa[3]) / 2
    assert abs(centro_y - 192) <= 2                           # centralizada


def test_icon_cache_processar_bytes_invalidos_devolve_none():
    assert icon_cache._processar(b"isso nao e uma imagem", 192) is None


def test_icon_cache_sem_rede_gera_v4_a_partir_do_v3(monkeypatch, tmp_path):
    """Sem CDN, o v4 sai da imagem v3 já guardada -- nunca fica sem ícone
    por causa da troca de versão do cache."""
    from PIL import Image
    from io import BytesIO
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    import httpx
    def _sem_rede(*a, **k):
        raise httpx.ConnectError("sem rede")
    monkeypatch.setattr(httpx, "get", _sem_rede)
    buf = BytesIO(); Image.new("RGBA", (384, 384), (10, 200, 10, 255)).save(buf, format="WEBP")
    icon_cache._caminho_antigo("abc", 384).write_bytes(buf.getvalue())
    dados = icon_cache.obter("abc", 192)
    assert dados[:4] == b"RIFF"
    assert icon_cache._caminho("abc", 192).exists()
    # ler_local nunca usa rede
    assert icon_cache.ler_local("abc", 384)[:4] == b"RIFF"


def test_icon_cache_uma_busca_gera_os_dois_tamanhos(monkeypatch, tmp_path):
    from PIL import Image
    from io import BytesIO
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    buf = BytesIO(); Image.new("RGBA", (384, 384), (10, 200, 10, 255)).save(buf, format="PNG")
    pedidas = []

    class _Resp:
        status_code = 200
        content = buf.getvalue()

    import httpx
    monkeypatch.setattr(httpx, "get", lambda url, **k: pedidas.append(url) or _Resp())
    icon_cache.obter("xyz", 192)
    assert len(pedidas) == 1 and pedidas[0].endswith("/384fx384f")
    assert icon_cache._caminho("xyz", 384).exists()
    icon_cache.obter("xyz", 384)
    assert len(pedidas) == 1      # o de 384 já veio da mesma busca


def test_icon_cache_obter_cacheia_webp_em_disco(monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)

    class _Resp:
        status_code = 200
        content = _jpeg_minimo()

    import httpx
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: _Resp())
    resultado = icon_cache.obter("novohash")
    assert resultado[:4] == b"RIFF"
    caminho = icon_cache._caminho("novohash", icon_cache.TAMANHO_PADRAO)
    assert caminho.suffix == ".webp"
    assert caminho.read_bytes() == resultado


def test_rota_icone_sem_cache_redireciona_pro_cdn(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server.icon_cache.obter", lambda h, t: None)
    resp = client.get("/icone/abc123.webp")
    assert resp.status_code == 302
    assert "steamstatic.com" in resp.headers["Location"]


def test_rota_icone_com_cache_serve_bytes(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server.icon_cache.obter",
        lambda h, t: b"dados-da-imagem")
    resp = client.get("/icone/abc123.webp")
    assert resp.status_code == 200
    assert resp.data == b"dados-da-imagem"
    assert resp.mimetype == "image/webp"
    assert "max-age" in resp.headers.get("Cache-Control", "")


def test_rota_icone_tam_384_passa_pro_icon_cache(client, monkeypatch):
    # srcset 2x pede ?tam=384 (2026-11-08) -- confere que a rota repassa
    # o tamanho pro icon_cache.obter() em vez de ignorar a query string.
    chamadas = []

    def _obter(hash_icone, tamanho):
        chamadas.append(tamanho)
        return b"dados-384"

    monkeypatch.setattr(
        "lodout.public_site.server.icon_cache.obter", _obter)
    resp = client.get("/icone/abc123.webp?tam=384")
    assert resp.status_code == 200
    assert resp.data == b"dados-384"
    assert chamadas == [384]


def test_rota_icone_tam_invalido_cai_no_padrao(client, monkeypatch):
    chamadas = []

    def _obter(hash_icone, tamanho):
        chamadas.append(tamanho)
        return b"x"

    monkeypatch.setattr(
        "lodout.public_site.server.icon_cache.obter", _obter)
    resp = client.get("/icone/abc123.webp?tam=9999")
    assert resp.status_code == 200
    assert chamadas == [icon_cache.TAMANHO_PADRAO]


def test_icon_cache_obter_tamanho_fora_da_lista_cai_no_padrao(
        monkeypatch, tmp_path):
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    p = tmp_path / "abc123.v4.192.webp"
    p.write_bytes(b"ja-em-cache-192")
    # tamanho=999 não existe em TAMANHOS_PERMITIDOS -- cai pro padrão
    # (192) e lê o mesmo arquivo que um `obter("abc123")` sem tamanho leria.
    assert icon_cache.obter("abc123", 999) == b"ja-em-cache-192"


def test_rota_icone_tem_rate_limit(monkeypatch):
    """Sem login, cache miss grava arquivo novo em disco -- sem limite,
    um hash diferente por chamada enche o disco sem fim (achado
    2026-10-27 junto da sanitização em icon_cache.obter()). Passou do
    limite: nada é baixado nem gravado, e o navegador busca a imagem
    direto na Steam (24/12: o 429 deixava a página inteira sem imagem)."""
    buscados = []
    monkeypatch.setattr(
        "lodout.public_site.server.icon_cache.obter",
        lambda h, t: buscados.append(h) or b"x")
    monkeypatch.setattr(rate_limit, "ICON_MAX_HITS", 2)
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    for i in range(2):
        assert c.get(f"/icone/novo{i}.webp").status_code == 200
    r = c.get("/icone/novo9.webp")
    assert r.status_code == 302 and "steamstatic.com" in r.headers["Location"]
    assert r.headers["Cache-Control"] == "no-store"
    assert buscados == ["novo0", "novo1"]


def test_icone_ja_guardado_nao_conta_no_limite(monkeypatch, tmp_path):
    """24/12 (print do usuário): três páginas seguidas passavam de 120
    ícones por minuto e TODAS as imagens da conta quebravam."""
    from lodout.public_site import icon_cache
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    monkeypatch.setattr(rate_limit, "ICON_MAX_HITS", 2)
    icon_cache._caminho("abc123", 144).write_bytes(b"guardado")
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    for _ in range(10):
        r = c.get("/icone/abc123.webp?tam=144")
        assert r.status_code == 200 and r.data == b"guardado"


# ── rate limit nas rotas novas ───────────────────────────────

def test_api_recommendations_tem_rate_limit(monkeypatch):
    # Cria o app DEPOIS de patchear a constante: `rate_limited(...)` é
    # avaliado na hora da decoração (dentro de `create_app()`), não a
    # cada request -- usar o fixture `client` criaria o app antes do
    # monkeypatch valer; os limites são capturados ao criar o app.
    monkeypatch.setattr(rate_limit, "API_MAX_HITS", 2)
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    for _ in range(2):
        assert c.get("/api/recommendations").status_code == 200
    assert c.get("/api/recommendations").status_code == 429


def test_csp_report_tem_rate_limit(monkeypatch):
    monkeypatch.setattr(rate_limit, "CSP_REPORT_MAX_HITS", 2)
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    for _ in range(2):
        assert c.post("/api/csp-report", data="{}").status_code == 204
    assert c.post("/api/csp-report", data="{}").status_code == 429


# ── PWA: manifest + service worker ──────────────────────────

def test_fontes_servem_com_mime_de_fonte(client):
    """As webfonts saem como font/woff2 (a stdlib não conhece .woff2 e o
    server.py registra o tipo) -- application/octet-stream acende
    aviso no console de alguns navegadores."""
    for nome in ("outfit-latin.woff2", "geist-latin.woff2",
                 "geist-mono-latin.woff2"):

        resp = client.get(f"/static/fonts/{nome}?v=1")
        assert resp.status_code == 200
        assert resp.mimetype == "font/woff2"
        assert resp.data[:4] == b"wOF2"


def test_manifest_json_acessivel(client):
    resp = client.get("/static/manifest.json")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["name"] == "Lodout"
    assert data["start_url"] == "/"


def test_manifest_json_tem_icones_png(client):
    """iOS Safari historicamente não aceita SVG em apple-touch-icon, e o
    manifest do Android quer PNG 192/512 pra não cair num ícone genérico
    (achado 2026-11-01). Desde 26/11 há também o 180x180 do iOS, todos
    com `?v=` pra furar o cache de 1 ano do /static."""
    data = client.get("/static/manifest.json").get_json()
    tamanhos = {icone["sizes"] for icone in data["icons"]}
    assert {"180x180", "192x192", "512x512"} <= tamanhos
    assert all(icone["type"] == "image/png" for icone in data["icons"]
               if icone["sizes"] != "any")
    assert all("?v=" in icone["src"] for icone in data["icons"])

    for nome in ("apple-touch-icon.png", "icon-180.png", "icon-192.png", "icon-512.png"):
        resp = client.get(f"/static/{nome}")
        assert resp.status_code == 200
        assert resp.mimetype == "image/png"


def test_manifest_so_tem_os_pngs_da_caixa(client):
    """30/12 (pedido do usuário): o SVG chapado saiu do
    manifest, senão o celular o escolheria no lugar dos PNGs da caixa.
    `?v=7` quebra o cache."""
    data = client.get("/static/manifest.json").get_json()
    assert not [i for i in data["icons"] if i["type"] == "image/svg+xml"]
    assert all(i["src"].endswith("?v=7") for i in data["icons"])


def _pontos_da_caixa(img):
    """Pontos do amarelo da caixa e do preto do símbolo e das ferragens."""
    rgba = img.convert("RGBA")
    pts = [(x, y, rgba.getpixel((x, y))) for x in range(img.width) for y in range(img.height)]
    amarelo = [(x, y) for x, y, c in pts if c[3] > 200 and c[0] > 110 and c[0] > c[2] * 1.6]
    preto = [(x, y) for x, y, c in pts if c[3] > 200 and max(c[:3]) < 80]
    return amarelo, preto


def test_icones_do_app_sao_a_caixa(client):
    """30/12 (pedido do usuário): só a caixa, "no maior tamanho que der" e com
    o fundo transparente. O iPhone é a exceção: ele pinta de preto o que é
    transparente, então ali o fundo é o nosso escuro. O manifest só usa
    `purpose: any`, que o celular não recorta em círculo."""
    import io

    from PIL import Image
    for nome, lado in (("apple-touch-icon.png", 180), ("icon-180.png", 180),
                       ("icon-192.png", 192), ("icon-512.png", 512)):
        img = Image.open(io.BytesIO(client.get(f"/static/{nome}").data))
        assert img.size == (lado, lado)
        cantos = ((0, 0), (lado - 1, 0), (0, lado - 1), (lado - 1, lado - 1))
        if nome.startswith("apple"):
            assert img.mode == "RGB"
            assert all(img.getpixel(c) == (10, 10, 12) for c in cantos)
        else:
            assert all(img.convert("RGBA").getpixel(c)[3] == 0 for c in cantos)
            x0, y0, x1, y1 = img.getchannel("A").getbbox()
            # 31/12 (pedido do usuário: "uma caixa mais gorda, igual a do CS"): mais
            # larga do que alta. Encosta nos dois lados e fica no meio da altura.
            assert (x0, x1) == (0, lado) and lado * 0.8 <= y1 - y0 < lado * 0.95
            assert abs(y0 - (lado - y1)) <= 2
        amarelo, _ = _pontos_da_caixa(img)
        assert len(amarelo) > lado * lado * 0.4
        for eixo, minimo in ((0, 0.9), (1, 0.75)):
            faixa = [p[eixo] for p in amarelo]
            assert max(faixa) - min(faixa) >= lado * minimo
    icones = client.get("/static/manifest.json").get_json()["icons"]
    assert {i["purpose"] for i in icones} == {"any"}
    assert not [i for i in icones if "apple" in i["src"]]


def test_icone_da_aba_e_a_caixa_com_o_simbolo(client):
    """02/01/2027 (pedido do usuário): sem o símbolo, a caixa "não dá referência
    nenhuma ao site". Tampa clara, fresta escura e o "do" grande, legível em 16 px."""
    import io

    from PIL import Image
    for lado in (16, 24, 32, 48):
        img = Image.open(io.BytesIO(client.get(f"/static/favicon-{lado}.png").data)).convert("RGBA")
        soma = lambda x, y: sum(img.getpixel((int((x + .5) * lado / 16), int((y + .5) * lado / 16)))[:3])
        assert soma(8, 0) > soma(1, 14) > 400 and soma(1, 4) < 120   # tampo, corpo e fresta
        assert all(soma(x, 8) < 120 < soma(x, 13) < soma(1, 14) for x in (0, 15))   # as alças na lateral
        assert soma(3, 3) < 120 and soma(12, 3) < 120                # os dois fechos
        assert soma(7, 8) < 250                                      # haste do "d"
        assert soma(4, 11) > 250 and soma(11, 11) > 250              # o furo dos dois anéis
        assert soma(2, 12) < 200 and soma(13, 12) < 200              # o símbolo vai de lado a lado


def test_apple_touch_icon_usa_png_180(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    body = client.get("/").data.decode("utf-8")
    assert ('rel="apple-touch-icon" sizes="180x180" '
            'href="/static/apple-touch-icon.png?v=') in body
    assert 'rel="apple-touch-icon" href="/static/icon-192.png' not in body


def test_sem_preload_de_fonte_custom(client, monkeypatch):
    """Identidade 3.0 (2026-11-09): uma família só, do stack de sistema,
    em todo o site -- Poppins SemiBold não é mais usada como @font-face
    em texto nenhum (só a logo, como contorno SVG). O preload que
    existia pra ela virou peso morto (baixava um arquivo que nenhum CSS
    referenciava mais); removido junto com o arquivo."""
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    body = client.get("/").data.decode("utf-8")
    assert "Poppins" not in body
    # Os preloads das fontes de títulos e corpo são intencionais:
    # aceleram o LCP. O que não pode existir é preload de fonte não usada
    # (Poppins; e a Geist Mono, só de código desde 26/11 -- 28/11).
    assert 'Poppins' not in body
    for nome in ("inter-latin-opsz-normal.woff2", "barlow-condensed-latin-700-normal.woff2"):
        assert nome in body
    assert "geist-mono-latin.woff2" not in body
    # Não deve haver preload de arquivo de fonte Poppins.
    assert not any(
        'rel="preload"' in linha and 'Poppins' in linha
        for linha in body.splitlines()
    )


def test_sw_js_na_raiz_com_scope_amplo(client):
    resp = client.get("/sw.js")
    assert resp.status_code == 200
    assert resp.headers.get("Service-Worker-Allowed") == "/"


def test_index_referencia_manifest_e_theme_color(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: None)
    body = client.get("/").data.decode("utf-8")
    assert "manifest.json" in body
    assert "theme-color" in body


# ── Lote 2: testes de casos de borda (2026-10-26) ───────────

def test_item_detail_nome_com_caracteres_especiais(client, monkeypatch, tmp_path):
    nome = "StatTrak™ Karambit | Doppler (Factory New) ★"
    resultados = [{"name": nome, "score": 90, "price": 5000.0, "case_label": "",
                  "pump_risk": {"level": "low"}, "category": "Facas", "breakdown": []}]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/item/" + nome)
    assert resp.status_code == 200
    assert "90" in resp.data.decode("utf-8")


def test_sitemap_xml_bem_formado(client):
    import xml.etree.ElementTree as ET
    resp = client.get("/sitemap.xml")
    raiz = ET.fromstring(resp.data)  # levanta ParseError se malformado
    assert raiz.tag.endswith("urlset")


def test_robots_txt_conteudo_completo(client):
    corpo = client.get("/robots.txt").data.decode("utf-8")
    assert corpo.startswith("User-agent: *\n")
    assert "Allow: /\n" in corpo
    assert "Disallow: /admin\n" in corpo
    assert "Sitemap: " in corpo
    assert corpo.rstrip("\n").endswith("sitemap.xml")


def test_comparar_trunca_em_3_mesmo_com_mais_nomes(client, monkeypatch, tmp_path):
    resultados = [
        {"name": f"Item {i}", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(5)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/comparar?nomes=" + ",".join(f"Item {i}" for i in range(5)))
    body = resp.data.decode("utf-8")
    presentes = sum(1 for i in range(5) if f"Item {i}" in body)
    assert presentes == 3


def test_fmt_brl_valor_negativo():
    assert fmt.brl(-42.5) == "\u2212R$ 42,50"


def test_fmt_brl_valor_grande():
    assert fmt.brl(1234567.89) == "R$ 1.234.567,89"


def test_csp_report_corpo_vazio_ainda_responde_204(client):
    resp = client.post("/api/csp-report", data="")
    assert resp.status_code == 204


def test_icon_cache_caminho_sanitiza_hash_nao_alfanumerico():
    p = icon_cache._caminho("../../etc/passwd", icon_cache.TAMANHO_PADRAO)
    assert ".." not in p.name
    assert "/" not in p.name
    assert p.parent == icon_cache._CACHE_DIR


def test_icon_cache_requisicao_de_rede_usa_hash_sanitizado(monkeypatch, tmp_path):
    """A rota `/icone/<hash>.webp` repassa o `<hash>` da URL direto pra
    `obter()`, sem validar -- qualquer visitante, sem login. Até
    2026-10-27 só `_caminho()` (o nome do arquivo em disco) sanitizava;
    a chamada de rede usava o hash cru. Trava que a URL batida de
    verdade contém só a parte alfanumérica, nunca o valor original com
    caractere estranho."""
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    urls_chamadas = []

    class _RespostaFalsa:
        status_code = 200
        content = _jpeg_minimo()

    def _get_falso(url, timeout=None, **kw):
        urls_chamadas.append(url)
        return _RespostaFalsa()

    import httpx
    monkeypatch.setattr(httpx, "get", _get_falso)

    resultado = icon_cache.obter("abc/../123?x=1")
    assert resultado[:4] == b"RIFF"
    assert len(urls_chamadas) == 1
    assert "abc123" in urls_chamadas[0]
    assert ".." not in urls_chamadas[0]
    assert "?x=1" not in urls_chamadas[0]


def test_readyz_com_db_path_sendo_diretorio(client, monkeypatch, tmp_path):
    diretorio = tmp_path / "isto_e_pasta"
    diretorio.mkdir()
    monkeypatch.setattr("lodout.public_site.server.db_backup._DB_PATH", diretorio)
    resp = client.get("/readyz")
    assert resp.status_code == 503
    assert resp.get_json()["ready"] is False


# ── Lote 6: pagina /faq ──────────────────────────────────────

def test_faq_page(client):
    resp = client.get("/faq")
    assert resp.status_code == 200
    assert "FAQPage" in resp.data.decode("utf-8")


def test_faq_no_rodape(client):
    body = client.get("/").data.decode("utf-8")
    assert "/faq" in body


def test_faq_menciona_instalacao_pwa(client):
    body = client.get("/faq").data.decode("utf-8")
    assert "tela inicial" in body
    assert body.count('"@type": "Question"') == body.count("<h2 class=\"secao-titulo\">")


def test_como_usar_page(client):
    """Guia para iniciantes (pedido do usuário, 26/11): 4 passos com o
    HowTo para buscadores, links para Método e Glossário (fonte completa),
    sem a escala da nota e sem prometer lucro; listado no rodapé e no
    sitemap."""
    import re as _re
    resp = client.get("/como-usar")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "<h1 class=\"titulo-pagina\">Como usar o Lodout</h1>" in body
    assert body.count('class="passo-uso"') == 4
    assert body.count('"@type": "HowToStep"') == 4
    assert 'href="/metodo"' in body and 'href="/glossario"' in body
    visivel = _re.sub(r"<script.*?</script>|<!--.*?-->", "", body, flags=_re.S)
    assert "/100" not in visivel and "0 a 100" not in visivel
    assert "não prevê" in visivel and "nem garante lucro" in visivel
    rodape = body.split('class="rodape-nav"', 1)[1]
    assert 'href="/como-usar" aria-current="page">Como usar</a>' in rodape
    assert "/como-usar</loc>" in client.get("/sitemap.xml").data.decode("utf-8")


def test_glossario_page(client):
    resp = client.get("/glossario")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "DefinedTermSet" in body
    assert body.count('"@type": "DefinedTerm"') == body.count("<dt ")
    assert "Steam Community Market" in body
    assert "Procura × Oferta" in body
    assert '<dt id="termo-liquidez"><strong>Liquidez</strong></dt>' in body
    assert 'aria-label="Índice do glossário"' in body
    assert 'href="#termo-procura-oferta"' in body
    assert '<dt id="termo-procura-oferta"' in body
    assert 'href="#termo-raridade"' in body
    assert '<dt id="termo-raridade"><strong>Raridade</strong></dt>' in body
    # Termos do glossário não devem ter tabindex="-1": precisam ser
    # alcançáveis com a tecla Tab (WCAG 2.1.1 Keyboard).
    assert 'tabindex="-1"' not in body


def test_sitemap_inclui_faq(client):
    body = client.get("/sitemap.xml").data.decode("utf-8")
    assert "/faq" in body


def test_sitemap_inclui_paginas_de_item_mas_nao_as_de_risco_alto(
        client, monkeypatch, tmp_path):
    """Cada página de item já tem título/descrição/JSON-LD própria --
    sem link no sitemap, um crawler só as acha via paginação da home.
    Mas a lista precisa ser a MESMA que `item_detail` serve (mesmo
    filtro de `_candidatos_filtrados`): um nome fora dela dá 404 na
    página de item, então não pode aparecer aqui -- caso contrário o
    próprio sitemap manda o crawler pra uma URL quebrada."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AWP | Dragon Lore (Factory New)", "score": 80,
         "price": 5000.0, "case_label": "",
         "pump_risk": {"level": "high"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    body = client.get("/sitemap.xml").data.decode("utf-8")
    assert "/item/AK-47%20%7C%20Redline%20(Field-Tested)" in body
    assert "Dragon%20Lore" not in body
    assert client.get(
        "/item/AK-47 | Redline (Field-Tested)").status_code == 200


# ── Lote 8: admin -- disco, usuarios, webhook, log bruto ────

def test_admin_mostra_disco_e_usuarios(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.get("/admin")
    body = resp.data.decode("utf-8")
    assert "Disco livre" in body
    assert "Contas com login" in body


def test_admin_testar_webhook_sem_sessao_e_404(client):
    resp = client.post("/admin/testar-webhook", data={})
    assert resp.status_code == 404


def test_admin_testar_webhook_sem_csrf_e_403(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.post("/admin/testar-webhook", data={})
    assert resp.status_code == 403


def test_admin_testar_webhook_com_csrf_funciona(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.discord_notify.enviar",
        lambda url, msg: True)
    client.post("/admin/login", data={"senha": "segredo"})
    with client.session_transaction() as sess:
        token = sess.get("csrf_token")
    if not token:
        # primeira visita no admin ainda nao gerou token -- visita a
        # pagina (que agora gera via csrf_token()) antes de testar.
        client.get("/admin")
        with client.session_transaction() as sess:
            token = sess["csrf_token"]
    resp = client.post("/admin/testar-webhook", data={"csrf_token": token})
    assert resp.status_code == 302


def test_admin_log_bruto_sem_sessao_e_404(client):
    resp = client.get("/admin/log-bruto")
    assert resp.status_code == 404


def test_admin_log_bruto_com_sessao_baixa_arquivo(client, monkeypatch, tmp_path):
    log = tmp_path / "errors.log"
    log.write_text("linha de erro\n", encoding="utf-8")
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr("lodout.public_site.server._ERROR_LOG_PATH", log)
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.get("/admin/log-bruto")
    assert resp.status_code == 200
    assert b"linha de erro" in resp.data


def test_admin_grafico_erros_tem_tooltip_por_ponto(client, monkeypatch, tmp_path):
    # mesma ronda de /status e /conta/historico: o gráfico de erros do
    # admin também chamava charts.line_chart_svg sem rotulos.
    log = tmp_path / "errors.log"
    log.write_text(
        "2026-11-07 10:00:00,000 ERROR algo\n"
        "2026-11-08 09:00:00,000 ERROR outro\n"
        "2026-11-08 11:00:00,000 ERROR outro2\n",
        encoding="utf-8")
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr("lodout.public_site.server._ERROR_LOG_PATH", log)
    client.post("/admin/login", data={"senha": "segredo"})
    body = client.get("/admin").data.decode("utf-8")
    assert "grafico-erros" in body
    assert "<title>07/11/2026 — 1 erro</title>" in body
    assert "<title>08/11/2026 — 2 erros</title>" in body


def test_admin_backup_download_sem_sessao_e_404(client):
    resp = client.get("/admin/backup/public_site-20261026-120000.db")
    assert resp.status_code == 404


def test_admin_backup_download_com_sessao_baixa_arquivo(client, monkeypatch, tmp_path):
    backup = tmp_path / "public_site-20261026-120000.db"
    backup.write_bytes(b"dados falsos de sqlite")
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.db_backup._BACKUP_DIR", tmp_path)
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.get("/admin/backup/public_site-20261026-120000.db")
    assert resp.status_code == 200
    assert resp.data == b"dados falsos de sqlite"


def test_admin_backup_download_rejeita_nome_fora_do_padrao(client, monkeypatch, tmp_path):
    # Caso que a validação por regex existe pra pegar: nome que tenta
    # escapar do diretório de backups ou que simplesmente não é um
    # backup de verdade.
    alvo = tmp_path / "secreto.txt"
    alvo.write_text("não deveria ser servido", encoding="utf-8")
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.db_backup._BACKUP_DIR", tmp_path)
    client.post("/admin/login", data={"senha": "segredo"})
    for nome in ("../secreto.txt", "secreto.txt", "public_site-123.db",
                "public_site-20261026-120000.db.bak"):
        resp = client.get(f"/admin/backup/{nome}")
        assert resp.status_code in (404, 400), nome


def test_admin_backup_download_arquivo_inexistente_e_404(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.db_backup._BACKUP_DIR", tmp_path)
    client.post("/admin/login", data={"senha": "segredo"})
    resp = client.get("/admin/backup/public_site-20261026-120000.db")
    assert resp.status_code == 404


def test_admin_lista_backups_tem_link_de_download(client, monkeypatch, tmp_path):
    backup = tmp_path / "public_site-20261026-120000.db"
    backup.write_bytes(b"x")
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setattr(
        "lodout.public_site.server.db_backup._BACKUP_DIR", tmp_path)
    client.post("/admin/login", data={"senha": "segredo"})
    body = client.get("/admin").data.decode("utf-8")
    assert "/admin/backup/public_site-20261026-120000.db" in body


def test_disco_info_nao_quebra_sem_dados():
    from lodout.public_site.server import _disco_info
    info = _disco_info()
    assert "livre_fmt" in info


# ── Guarda contra comentário CSS não fechado (achado 2026-10-26) ──

def test_style_css_comentarios_balanceados():
    """Um /* sem */ correspondente engole silenciosamente toda regra
    CSS real até o próximo fechamento -- achado ao vivo nesta mesma
    rodada (ver feedback-comentario-css-nao-fechado na memória do
    projeto). Conta simples de marcadores pega isso sem precisar de
    parser CSS de verdade."""
    import re
    from pathlib import Path

    caminho = (Path(__file__).parent.parent / "lodout" / "public_site"
              / "static" / "style.css")
    css = caminho.read_text(encoding="utf-8")
    abre = len(re.findall(re.escape("/*"), css))
    fecha = len(re.findall(re.escape("*/"), css))
    assert abre == fecha, (
        f"{abre} '/*' contra {fecha} '*/' -- algum comentário não fechou "
        "e pode estar engolindo CSS real (ver style.css)")


def test_classes_com_hidden_tem_guarda_display_none():
    """Gotcha #16 do AGENTS.md: `.classe { display: ... }` tem
    especificidade maior que o `[hidden]` da UA stylesheet sozinho, então
    um elemento que nasce `hidden` no HTML aparece visível mesmo assim se
    a classe define `display`. Já mordeu 3 vezes (.add-item-form,
    .stat-row, .barra-comparar -- achada ao vivo nesta rodada: a barra de
    comparar aparecia com "0/3 selecionados" na tela toda, mesmo sem
    nada marcado). Esta varredura confere TODA classe usada junto de
    `hidden` num template contra uma guarda `.classe[hidden] { display:
    none; }` no CSS, pra pegar a próxima de uma vez."""
    import re
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site"
    css = (raiz / "static" / "style.css").read_text(encoding="utf-8")

    classes_com_hidden = set()
    for template in (raiz / "templates").rglob("*.html"):
        html = template.read_text(encoding="utf-8")
        for tag in re.findall(r"<[a-z][^>]*>", html):
            if re.search(r"\bhidden\b", tag):
                m = re.search(r'class="([^"]+)"', tag)
                if m:
                    classes_com_hidden.update(m.group(1).split())

    # Regras CSS sem comentario, pra nao confundir selector comentado.
    css_sem_comentarios = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

    # Só SELETORES COMPOSTOS SIMPLES contam pra "define display" -- um
    # seletor descendente tipo ".modo-apresentacao .classe { display:
    # none }" é condicional a um ancestral, não sobrescreve o `[hidden]`
    # sozinho (e já é `display: none`, então nem seria o bug mesmo).
    regras_simples = []  # [(seletor_composto, corpo)]
    for seletores, corpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css_sem_comentarios):
        for sel in seletores.split(","):
            sel = sel.strip()
            if sel and not re.search(r"[\s>+~]", sel):
                regras_simples.append((sel, corpo))

    sem_guarda = []
    for classe in sorted(classes_com_hidden):
        token = f".{classe}"
        define_display = any(
            token in sel and "[hidden]" not in sel and "display" in corpo
            for sel, corpo in regras_simples)
        if not define_display:
            continue  # classe nunca define display sozinha -- [hidden] da UA basta
        tem_guarda = any(
            token in sel and "[hidden]" in sel
            and re.search(r"display\s*:\s*none", corpo)
            for sel, corpo in regras_simples)
        if not tem_guarda:
            sem_guarda.append(classe)

    assert not sem_guarda, (
        f"Classe(s) usadas com `hidden` no HTML, com `display` no CSS, "
        f"sem guarda `.classe[hidden] {{ display: none; }}`: {sem_guarda} "
        "-- o elemento aparece mesmo hidden")


def test_todas_as_custom_properties_usadas_estao_definidas():
    """`var(--token)` sem a definição correspondente em `:root` cai pro
    valor inicial da propriedade em vez de dar erro -- quebra silenciosa
    (ex. `border-radius: var(--raio-sm)` com typo vira `border-radius:
    0`, sem aviso nenhum no navegador). Varredura pega isso sem precisar
    de um parser CSS de verdade."""
    import re
    from pathlib import Path

    css = (Path(__file__).parent.parent / "lodout" / "public_site"
          / "static" / "style.css").read_text(encoding="utf-8")
    m = re.search(r":root\s*\{([^}]*)\}", css)
    definidas = set(re.findall(r"--([\w-]+)\s*:", m.group(1)))
    usadas = set(re.findall(r"var\(--([\w-]+)\)", css))
    faltando = usadas - definidas
    assert not faltando, f"var(--x) sem definição em :root: {faltando}"


def test_nenhum_template_usa_style_inline():
    """O CSP do site (`style-src 'self'`, sem 'unsafe-inline') bloqueia
    TODO atributo `style="..."` -- o navegador descarta em silêncio, só
    com um aviso no console, sem quebrar a página visivelmente na hora.
    Achado ao vivo em 2026-10-27: `<col style="width: 28%">` no
    colgroup_itens() nunca funcionou em produção por causa disso --
    table-layout:fixed sem nenhuma largura aplicada caiu pra distribuição
    ~igual entre colunas, truncando o nome do item pra "P…". Largura
    (ou qualquer outro valor) tem que vir de uma classe CSS, nunca de
    `style=` inline."""
    import re
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site" / "templates"
    com_style_inline = []
    for template in raiz.rglob("*.html"):
        html = template.read_text(encoding="utf-8")
        if re.search(r'''\sstyle\s*=\s*["']''', html):
            com_style_inline.append(str(template.relative_to(raiz)))

    assert not com_style_inline, (
        f"Template(s) com style=\"...\" inline, bloqueado pelo CSP "
        f"style-src 'self': {com_style_inline}")


def test_colunas_da_tabela_principal_somam_100_por_cento():
    """As classes que substituíram `<col style="width: ...">` (ver teste
    acima) precisam continuar somando 100% -- senão table-layout:fixed
    sobra/falta espaço na última coluna."""
    import re
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site"
    css = (raiz / "static" / "style.css").read_text(encoding="utf-8")
    html = (raiz / "templates" / "index.html").read_text(encoding="utf-8")

    classes_no_colgroup = re.findall(r'<col class="(col-\w+)">', html)
    assert len(classes_no_colgroup) == 6, (
        f"Esperava 6 colunas no colgroup_itens(), achei {len(classes_no_colgroup)}")

    total = 0
    for classe in classes_no_colgroup:
        m = re.search(r"\." + re.escape(classe) + r"\s*\{\s*width:\s*(\d+)%", css)
        assert m, f"Classe {classe} usada no colgroup mas sem regra de largura em style.css"
        total += int(m.group(1))
    assert total == 100, f"Larguras das colunas somam {total}%, não 100%"


# ── Rodada 4: acessibilidade -- skip-link + noindex em todo template ──

def test_todo_template_tem_skip_link_e_main_com_id():
    """Até 2026-10-26 só `index.html` tinha o link "Pular pro conteúdo"
    e `id="conteudo"` no `<main>` -- as outras 21 páginas (item, ranking,
    conta/*, admin/*, erro 404/429/500 etc.) não tinham nenhum dos dois,
    deixando quem navega só por teclado sem atalho pra pular a barra
    superior. Varredura genérica pra nunca faltar de novo numa página
    nova."""
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site" / "templates"
    sem_skip_link = []
    sem_main_id = []
    for template in raiz.glob("*.html"):  # só as páginas, não partials/
        html = template.read_text(encoding="utf-8")
        if "link-pular-conteudo" not in html:
            sem_skip_link.append(template.name)
        if 'id="conteudo"' not in html:
            sem_main_id.append(template.name)

    assert not sem_skip_link, f"Sem skip-link: {sem_skip_link}"
    assert not sem_main_id, f"<main> sem id=\"conteudo\": {sem_main_id}"


def test_paginas_de_conta_sao_noindex():
    """Páginas pessoais atrás de login nunca devem ser indexadas --
    defesa em profundidade (já não aparecem em sitemap.xml, mas um
    crawler pode achar por outro caminho, ex. um link direto)."""
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site" / "templates"
    paginas = ["conta.html", "conta_excluir.html", "conta_historico.html",
               "conta_watchlist.html"]
    sem_noindex = [
        p for p in paginas
        if "noindex" not in (raiz / p).read_text(encoding="utf-8")
    ]
    assert not sem_noindex, f"Sem <meta name=\"robots\" content=\"noindex\">: {sem_noindex}"


def test_todo_campo_de_formulario_tem_nome_acessivel():
    """Até 2026-10-27, as 4 telas de /conta (adicionar posição, editar
    custo, registrar trade, adicionar à watchlist, webhook do Discord) e
    o login do /admin usavam só `placeholder=`/`title=` pra identificar
    cada campo -- nenhum dos dois é nome acessível de verdade (o
    placeholder some ao digitar, e leitor de tela não anuncia `title`
    como rótulo). `index.html`/`404.html` já faziam certo com `<label>`
    envolvendo o campo; as telas de `/conta` ficaram pra trás. Varredura
    genérica, no mesmo espírito de `test_todo_template_tem_skip_link_e_
    main_com_id`, pra nenhum campo novo repetir o gap: todo `<input>`
    visível (não hidden/submit/checkbox) precisa ter `aria-label=` OU
    estar dentro de um `<label>...</label>`."""
    import re
    from pathlib import Path

    raiz = Path(__file__).parent.parent / "lodout" / "public_site" / "templates"
    sem_nome_acessivel = []
    for template in raiz.rglob("*.html"):
        html = template.read_text(encoding="utf-8")
        blocos_label = re.findall(r"<label\b.*?</label>", html, flags=re.S)
        for campo in re.findall(r"<input\b[^>]*>", html):
            tipo = re.search(r'type="([^"]+)"', campo)
            if tipo and tipo.group(1) in ("hidden", "submit", "checkbox", "radio"):
                continue
            if "aria-label=" in campo or "aria-labelledby=" in campo:
                continue
            if any(campo in bloco for bloco in blocos_label):
                continue
            sem_nome_acessivel.append(f"{template.name}: {campo[:70]}")

    assert not sem_nome_acessivel, (
        "Campo(s) sem aria-label nem <label> envolvendo: " + "; ".join(sem_nome_acessivel))


def test_nav_de_conta_marca_pagina_ativa(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server.user_store.get_user",
        lambda steamid, path=None: None)
    with client.session_transaction() as sess:
        sess["steamid"] = "123"
    body = client.get("/conta/historico").data.decode("utf-8")
    assert 'href="/conta/historico" aria-current="page"' in body
    assert 'href="/conta/watchlist" aria-current="page"' not in body


# ── Rodada 3: performance -- historico so' pra fatia visivel ──

def test_candidatos_filtrados_sem_historico_nao_calcula_sparkline():
    from lodout.public_site.server import _candidatos_filtrados
    scan = {"ts": time.time(), "category": "x", "results": [
        {"name": "Item A", "score": 80, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]}
    out = _candidatos_filtrados(scan, com_historico=False)
    assert "sparkline" not in out[0]
    assert "tendencia" not in out[0]


def test_enriquecer_com_historico_preenche_campos(monkeypatch):
    from lodout.public_site.server import _enriquecer_com_historico
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history",
        lambda name: [{"ts": 1, "price": 10.0}, {"ts": 2, "price": 12.0}])
    candidatos = [{"name": "Item A"}]
    _enriquecer_com_historico(candidatos)
    assert candidatos[0]["tendencia"] == "alta"
    assert "mini-sparkline" in candidatos[0]["sparkline"]
    # 2 pontos é pouco -- a linha ficava tão "confiante" quanto uma de
    # 20 sem nenhum aviso (achado 2026-11-02).
    assert candidatos[0]["historico_curto"] is True
    assert candidatos[0]["historico_pontos"] == 2


def test_index_mostra_selo_de_historico_curto(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    monkeypatch.setattr(signals, "load_item_history", lambda name: [
        {"ts": "2026-10-28T12:00:00", "price": 48.0},
        {"ts": "2026-10-29T12:00:00", "price": 50.0},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert "selo-historico-curto" in body
    assert "histórico curto".encode("utf-8") in body.encode("utf-8")


def test_index_nao_mostra_selo_com_historico_suficiente(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": []},
    ])
    monkeypatch.setattr(
        signals, "load_item_history",
        lambda name: [{"ts": str(i), "price": 50.0 + i} for i in range(10)])
    body = client.get("/").data.decode("utf-8")
    assert "selo-historico-curto" not in body


def test_enriquecer_com_historico_nao_marca_curto_com_pontos_suficientes(
        monkeypatch):
    from lodout.public_site.server import _enriquecer_com_historico
    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history",
        lambda name: [{"ts": i, "price": 10.0 + i} for i in range(5)])
    candidatos = [{"name": "Item A"}]
    _enriquecer_com_historico(candidatos)
    assert candidatos[0]["historico_curto"] is False
    assert candidatos[0]["historico_pontos"] == 5


# ── Rodada 4: performance -- icone so' pra fatia visivel ────────

def test_candidatos_filtrados_sem_icone_nao_builda_url(client):
    # mesmo achado de performance que com_historico=False: profiling
    # 2026-11-09 mostrou url_for("icone_cache", ...) como 42% do tempo
    # de / inteiro, rodando pros ~150-180 candidatos quando só 10
    # aparecem na página.
    from lodout.public_site.server import _candidatos_filtrados
    scan = {"ts": time.time(), "category": "x", "results": [
        {"name": "Item A", "score": 80, "price": 10.0, "icon": "hash123",
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]}
    out = _candidatos_filtrados(scan, com_historico=False, com_icone=False)
    assert out[0]["icon_url"] is None
    assert out[0]["icon_url_2x"] is None


def test_enriquecer_com_icone_preenche_campos(client):
    from lodout.public_site.server import _enriquecer_com_icone
    candidatos = [{"name": "Item A", "icon": "hash123"},
                 {"name": "Item B", "icon": None}]
    with client.application.test_request_context():
        _enriquecer_com_icone(candidatos)
    assert candidatos[0]["icon_url"] == "/icone/hash123.webp?v=3"
    assert candidatos[0]["icon_url_2x"] == "/icone/hash123.webp?v=3&tam=384"
    assert candidatos[1]["icon_url"] is None
    assert candidatos[1]["icon_url_2x"] is None


def test_candidatos_filtrados_com_icone_default_continua_preenchendo(
        client):
    # default (sem passar com_icone) continua True -- nenhum caller que
    # não foi atualizado explicitamente perde o ícone sem querer.
    from lodout.public_site.server import _candidatos_filtrados
    scan = {"ts": time.time(), "category": "x", "results": [
        {"name": "Item A", "score": 80, "price": 10.0, "icon": "hash123",
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ]}
    with client.application.test_request_context():
        out = _candidatos_filtrados(scan, com_historico=False)
    assert out[0]["icon_url"] == "/icone/hash123.webp?v=3"


def test_index_so_enriquece_a_pagina_atual(client, monkeypatch, tmp_path):
    """152 candidatos, só 10 por página -- load_item_history não pode
    ser chamado mais que o necessário pra essa página (acrescido de uma
    pequena folga, caso algum outro ponto do request chame por outro
    motivo)."""
    resultados = [
        {"name": f"Item {i:03d}", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(152)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    chamadas = []

    def _contado(name, *a, **kw):
        chamadas.append(name)
        return []

    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history", _contado)
    resp = client.get("/")
    assert resp.status_code == 200
    assert len(chamadas) <= 17  # página de 12 + folga, nunca os 152


def test_index_so_builda_icone_da_pagina_atual(client, monkeypatch, tmp_path):
    """Mesma família -- url_for("icone_cache", ...) não pode rodar pros
    152 candidatos inteiros quando só 10 aparecem na página (achado de
    performance 2026-11-09, ver _enriquecer_com_icone)."""
    resultados = [
        {"name": f"Item {i:03d}", "score": 50, "price": 1.0, "icon": "h",
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(152)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    from lodout.public_site import server as server_mod
    real_url_for = server_mod.url_for
    chamadas = []

    def _contado(endpoint, *a, **kw):
        if endpoint == "icone_cache":
            chamadas.append(endpoint)
        return real_url_for(endpoint, *a, **kw)

    monkeypatch.setattr(server_mod, "url_for", _contado)
    resp = client.get("/")
    assert resp.status_code == 200
    # 12 da página x 2 (icon_url + icon_url_2x) + os 8 que só aparecem no
    # Top 20 de hoje (22/12) x 2 + folga -- nunca os 152.
    assert len(chamadas) <= 45


def test_item_detail_nao_calcula_historico_dos_outros_candidatos(client, monkeypatch, tmp_path):
    """Mesma família do teste acima (`test_index_so_enriquece_a_pagina_
    atual`) -- `/item/<nome>` mostra UM item, mas até 2026-10-27 chamava
    `_candidatos_filtrados` com o default `com_historico=True`, lendo
    tendência/sparkline dos ~150 candidatos inteiros à toa (nem
    `item.html` nem `_itens_parecidos` usam esses dois campos vindos
    dali -- o gráfico da página usa `signals.load_item_history`
    diretamente, numa chamada à parte)."""
    resultados = [
        {"name": f"Item {i:03d}", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(152)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    chamadas = []

    def _contado(name, *a, **kw):
        chamadas.append(name)
        return []

    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history", _contado)
    resp = client.get("/item/Item 000")
    assert resp.status_code == 200
    assert len(chamadas) <= 2  # só a chamada do gráfico da própria página


def test_comparar_so_enriquece_os_itens_comparados(client, monkeypatch, tmp_path):
    """Mesma família -- `/comparar` mostra no máximo 3 itens
    (`comparar.html` usa `tendencia`), mas até 2026-10-27 calculava
    histórico dos ~150 candidatos inteiros pra exibir só os comparados."""
    resultados = [
        {"name": f"Item {i:03d}", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(152)
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    chamadas = []

    def _contado(name, *a, **kw):
        chamadas.append(name)
        return []

    monkeypatch.setattr(
        "lodout.public_site.server.signals.load_item_history", _contado)
    resp = client.get("/comparar?nomes=Item 000,Item 001,Item 002")
    assert resp.status_code == 200
    # Só os 3 itens comparados, nunca os 152 (2 leituras em memória por item
    # desde 28/12: a tendência e a encomenda sugerida).
    assert set(chamadas) == {"Item 000", "Item 001", "Item 002"}
    assert len(chamadas) <= 6


def test_index_explica_categoria_sem_coleta(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "category": "Rifles", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ], category="Rifles")
    body = client.get("/catalogo?categoria=Facas").data.decode("utf-8")

    assert "Ainda não há itens em Facas" in body
    assert "Nenhum candidato com esses filtros" not in body
    # A busca dentro da categoria aberta mantém a categoria (campo oculto).
    assert '<input type="hidden" name="categoria" value="Facas">' in body


def test_item_detail_nao_repete_motivos(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85,
         "price": 50.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "mediana", "delta": 20,
                       "label": "Preço 18% abaixo do típico (+20)"}]},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode(
        "utf-8")
    main = body[body.index("<main"):]

    # Texto e pontos separados: a etiqueta "+20" leva a cor (com sinal,
    # não só cor) e a frase fica neutra.
    assert main.count("Preço 18% abaixo do típico") == 1
    assert ('<span class="breakdown-pontos" role="img" aria-label="+20 pontos">'
            '+20</span>' in main)
    assert '<span class="breakdown-texto">Preço 18% abaixo do típico</span>' in main


def test_index_traduz_caixa_igual_coluna_item(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AWP | Lightning Strike (Factory New)", "score": 70,
         "price": 600.0,
         "case_label": "CS:GO Weapon Case (descontinuada, 2013)",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")

    assert "Caixa de Armas do CS:GO" in body
    # 29/12: na skin, só o nome da caixa, sem a situação dela.
    assert 'title="Caixa de Armas do CS:GO"' in body
    assert "lançada em" not in body
    assert "<title>Catálogo de skins e caixas de CS2 com preço — Lodout</title>" in body


def test_feed_e_api_nao_leem_historico_de_todos_os_itens(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": f"Item {i}", "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}
        for i in range(30)
    ])
    lidos = []
    monkeypatch.setattr(signals, "load_item_history",
                        lambda name: lidos.append(name) or [])

    assert client.get("/feed.xml").status_code == 200
    assert lidos == []

    resp = client.get("/api/recommendations")
    assert len(resp.get_json()["candidatos"]) == 20
    assert len(lidos) == 20
    assert "sparkline" in resp.get_json()["candidatos"][0]


def test_coluna_caixa_nao_repete_nome_da_propria_capsula(
        client, monkeypatch, tmp_path):
    nome = "Shanghai 2024 Legends Sticker Capsule"
    _salva_scan(tmp_path, monkeypatch, [
        {"name": nome, "score": 82, "price": 3.07,
         "case_label": f"{nome} (descontinuada, 2024)",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "AK-47 | Redline (Field-Tested)", "score": 69, "price": 170.0,
         "case_label": "Operation Phoenix Weapon Case (descontinuada, 2014)",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")

    assert '<span class="caixa-situacao-lista">Descontinuada · lançada em 2024</span>' in body
    assert "lançada em 2014" not in body
    assert f">{nome} (descontinuada" not in body
    assert "Operação Fênix" in body
    assert 'title="Caixa de Armas da Operação Fênix"' in body


def test_favoritos_fora_da_pagina_e_estilos_da_tabela(client):
    from pathlib import Path
    body = client.get("/catalogo").data.decode("utf-8")
    static = Path(client.application.root_path) / "static"
    css = css_contract_text(static / "style.css")
    js = (static / "app.js").read_text(encoding="utf-8")

    assert 'id="lista-favoritos-fora"' in body or "Ainda não há" in body
    assert "mostrarFavoritosFora(Object.keys(favoritos))" in js
    assert "a.textContent = nome" in js  # nunca innerHTML com dado do usuário
    ordenar = css[css.index(".link-ordenar {"):]
    assert "font-size: inherit" in ordenar[:ordenar.index("}")]
    checkbox = css[css.index(".checkbox-comparar {"):]
    assert "appearance: none" in checkbox[:checkbox.index("}")]


def test_run_once_registra_itens_sem_miniatura(monkeypatch, caplog):
    import logging
    resultados = [{"name": "A", "score": 60, "icon": "h"},
                  {"name": "B", "score": 50}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan",
                        lambda categories, on_progress=None, **kw: resultados)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: None)
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)

    with caplog.at_level(logging.INFO):
        worker.run_once({"Rifles": ["A", "B"]})
    assert "Itens sem miniatura: 1 de 2" in caplog.text


def test_run_once_guarda_encerrou_por_429_no_historico(monkeypatch):
    resultados = [{"name": "A", "score": 60, "icon": "h"}]

    def _fake(categories, on_progress=None, **kw):
        relatorio = kw.get("relatorio")
        if relatorio is not None:
            relatorio.update(pausas_429=3, encerrou_por_429=True)
        return resultados

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    registro = {}
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: registro.update(kw))
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    worker.run_once({"Rifles": ["A"]})
    assert registro["extras"]["pausas_429"] == 3
    assert registro["extras"]["encerrou_por_429"] is True


def test_checkpoint_guarda_e_soma_pausas_entre_reinicios(
        monkeypatch, tmp_path):
    caminho = tmp_path / "scan_parcial.json"
    monkeypatch.setattr(worker, "_caminho_checkpoint", lambda: caminho)
    worker._gravar_checkpoint(
        time.time() - 60, [{"name": "A", "score": 60}],
        {"pausas_429": 2, "throttle_silencioso": 1,
         "encerrou_por_429": True})
    retomado = worker._carregar_checkpoint(time.time())
    assert retomado["relatorio"]["pausas_429"] == 2
    assert retomado["relatorio"]["encerrou_por_429"] is True
    somado = worker._mesclar_relatorios(
        retomado["relatorio"],
        {"pausas_429": 1, "throttle_silencioso": 1,
         "encerrou_por_429": False})
    assert somado["pausas_429"] == 3
    assert somado["throttle_silencioso"] == 2
    assert somado["encerrou_por_429"] is True


def test_run_once_soma_pausas_do_checkpoint_ao_retomar(monkeypatch, tmp_path):
    caminho = tmp_path / "scan_parcial.json"
    monkeypatch.setattr(worker, "_caminho_checkpoint", lambda: caminho)
    worker._gravar_checkpoint(
        time.time() - 60, [{"name": "A", "score": 60, "icon": "h"}],
        {"pausas_429": 3, "throttle_silencioso": 1})

    def _fake(categories, on_progress=None, **kw):
        relatorio = kw.get("relatorio")
        if relatorio is not None:
            relatorio.update(pausas_429=2, throttle_silencioso=1,
                             encerrou_por_429=True)
        return [{"name": "B", "score": 50, "icon": "h"}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    monkeypatch.setattr(worker.scan_store, "save_last_scan", lambda *a: None)
    registro = {}
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: registro.update(kw))
    monkeypatch.setattr(worker.ranking, "save_snapshot", lambda res: None)
    worker.run_once({"Rifles": ["A", "B"]})
    extras = registro["extras"]
    assert extras["pausas_429"] == 5
    assert extras["throttle_silencioso"] == 2
    assert extras["encerrou_por_429"] is True
    assert not caminho.exists()  # ciclo fechado apaga o checkpoint


def test_espera_ate_proximo_ciclo_conta_do_ultimo_ciclo(monkeypatch):
    agora = 1_800_000_000.0
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos", lambda: [
        {"ts": agora - 5 * 3600}, {"ts": agora - 3600}])

    assert worker.espera_ate_proximo_ciclo(6, now=agora) == 5 * 3600
    assert worker.espera_ate_proximo_ciclo(0.5, now=agora) == 0.0


def test_espera_ate_proximo_ciclo_sem_historico_e_zero(monkeypatch):
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos", lambda: [])
    assert worker.espera_ate_proximo_ciclo(6) == 0.0


def test_main_reiniciado_logo_apos_ciclo_espera_antes_de_escanear(
        monkeypatch):
    # Reiniciar o worker (deploy) não pode disparar um scan fora da cadência.
    agora = time.time()
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos",
                        lambda: [{"ts": agora - 3600}])
    escaneou = []
    monkeypatch.setattr(worker, "run_once", lambda: escaneou.append(1))
    esperas = []

    def _fake_sleep(segundos):
        esperas.append(segundos)
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", _fake_sleep)
    try:
        worker.main(intervalo_horas=6)
    except KeyboardInterrupt:
        pass
    assert escaneou == []
    assert 5 * 3600 - 5 < esperas[0] <= 5 * 3600


# ── /novidades, saídas do Top 20, histórico no item ─────────────

_EVENTO_ARMORY = {
    "type": "xpshop_removed", "internal": "crate_community_33",
    "name": "Kilowatt Case", "summary": "...", "ts": 1794500000.0,
    "commit_sha": "abc", "commit_date": "2026-11-10T15:00:00Z",
}


def test_novidades_vazia_explica_o_que_vai_aparecer(client, monkeypatch):
    monkeypatch.setattr(server.gamedata, "load_events_log", lambda: [])
    monkeypatch.setattr(server.gamedata, "load_state", lambda: None)
    monkeypatch.setattr(server.steam_news, "carregar_noticias", lambda: [])
    resp = client.get("/novidades")
    assert resp.status_code == 200
    body = resp.data.decode("utf-8")
    assert "Nenhuma mudança detectada até agora" in body
    assert "depois do próximo ciclo de coleta" in body


def test_novidades_mostra_evento_e_noticia(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Kilowatt Case", "score": 70, "price": 5.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ], category="Caixas")
    monkeypatch.setattr(server.gamedata, "load_events_log",
                        lambda: [_EVENTO_ARMORY, {"type": "desconhecido"}])
    monkeypatch.setattr(server.gamedata, "load_state",
                        lambda: {"fetched_at": time.time() - 60})
    monkeypatch.setattr(
        server.steam_news, "carregar_noticias",
        lambda: [{"titulo": "<script>x</script> Notas", "resumo": "Mapa",
                  "url": "https://steamcommunity.com/games/CSGO/1",
                  "ts": 1794500000.0}])
    body = client.get("/novidades").data.decode("utf-8")
    assert "saiu do Arsenal" in body
    assert "10/11/2026" in body
    assert 'href="/item/Kilowatt%20Case"' in body
    assert "&lt;script&gt;x&lt;/script&gt; Notas" in body
    assert "<script>x</script>" not in body
    assert 'href="https://steamcommunity.com/games/CSGO/1"' in body
    assert "desconhecido" not in body


def test_rodape_linka_novidades(client):
    body = client.get("/sobre").data.decode("utf-8")
    assert 'href="/novidades"' in body


def test_ranking_mostra_quem_saiu_do_top(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Z", "score": 41, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    agora = time.time()
    h = 3600.0
    snaps = [
        {"ts": agora - 25 * h, "items": [
            {"name": "X", "score": 70, "position": 1},
            {"name": "Z", "score": 60, "position": 2},
            {"name": "Sumiu", "score": 55, "position": 3}]},
        {"ts": agora, "items": [{"name": "X", "score": 80, "position": 1}]},
    ]
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.latest_before",
        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    saidas = body.split('id="titulo-saidas"', 1)[1].split("</section>", 1)[0]
    assert '<span class="ranking-bloco-n">2</span>' in saidas
    z = saidas.split('href="/item/Z"', 1)[1].split("</li>", 1)[0]
    assert "#2" in z and "<strong>fora</strong>" in z
    assert "nota era 60" in z and 'aria-label="Nota agora 41 de 100"' in z
    # Fora do scan atual: sem link (a página do item daria 404).
    assert 'href="/item/Sumiu"' not in body
    sumiu = saidas.split(">Sumiu<", 1)[1].split("</li>", 1)[0]
    assert "#3" in sumiu and "nota era 55" in sumiu and "Nota agora" not in sumiu


def test_ranking_sem_saidas_nao_mostra_secao(client, monkeypatch):
    agora = time.time()
    snaps = [{"ts": agora - 25 * 3600, "items": [{"name": "X", "score": 70, "position": 1}]},
             {"ts": agora, "items": [{"name": "X", "score": 80, "position": 1}]}]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    saidas = body.split('id="titulo-saidas"', 1)[1].split("</section>", 1)[0]
    assert "Ninguém saiu do Top 20." in saidas and "movimento-linha" not in saidas

def test_item_mostra_historico_no_ranking_e_eventos(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Kilowatt Case", "score": 70, "price": 5.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "category": "Caixas"},
    ], category="Caixas")
    agora = time.time()
    monkeypatch.setattr(
        "lodout.public_site.server.ranking.load_snapshots",
        lambda: [
            {"ts": agora - 86400, "items": [
                {"name": "Kilowatt Case", "score": 70, "position": 4}]},
            {"ts": agora, "items": [
                {"name": "Kilowatt Case", "score": 70, "position": 2}]},
        ])
    monkeypatch.setattr(server.gamedata, "load_events_log",
                        lambda: [_EVENTO_ARMORY,
                                 dict(_EVENTO_ARMORY, name="Outra Caixa")])
    body = client.get("/item/Kilowatt Case").data.decode("utf-8")
    # 21/11: histórico no ranking saiu da página (pedido: mais enxuta).
    assert "no Top 20" not in body and 'class="faixa-dia' not in body
    assert "Mudanças no jogo" in body
    assert "saiu do Arsenal" in body
    assert "Outra Caixa" not in body


def test_status_mostra_ritmo_e_itens_em_espera(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": time.time() - 60, "itens": 180, "duracao_min": 33.0,
                  "sucesso": True, "alvos": 184, "mantidos": 0,
                  "falhas": [], "ritmo": 1.25, "pausas_429": 0,
                  "em_espera": ["Kilowatt Case"]}])
    body = client.get("/status").data.decode("utf-8")
    # 05/12 ("Deixar só a barra sem esses textos ai"): ritmo e listas de
    # espera/falhas saíram da página pública, deixando só a barra e a tabela.
    assert "mais devagar que o normal" not in body
    assert "Itens em espera" not in body
    assert 'class="saude-ciclos"' in body


def test_api_health_expoe_diagnostico_do_ultimo_ciclo(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": 1.0, "itens": 1, "duracao_min": 1.0, "sucesso": True,
                  "pausas_429": 2,
                  "comparacao_fontes": {"razao_preco": 0.01}}])
    dados = _saude_admin(client, monkeypatch)
    assert dados["ultimo_ciclo_worker"]["pausas_429"] == 2
    assert dados["ultimo_ciclo_worker"]["comparacao_fontes"]["razao_preco"] == 0.01


def test_health_expoe_completude_e_pausas_do_ultimo_ciclo(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": 1.0, "itens": 269, "alvos": 283, "sucesso": True,
                  "pausas_429": 6, "encerrou_por_429": True,
                  "abortado": False}])
    ciclo = _saude_admin(client, monkeypatch)["ultimo_ciclo_worker"]
    assert ciclo["pausas_429"] == 6
    assert ciclo["encerrou_por_429"] is True
    assert ciclo["ciclo_completo"] is False
    assert ciclo["ciclo_sem_pausa"] is False


def test_health_expoe_ciclo_completo_sem_pausa(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": 1.0, "itens": 283, "alvos": 283, "sucesso": True,
                  "pausas_429": 0, "encerrou_por_429": False}])
    ciclo = _saude_admin(client, monkeypatch)["ultimo_ciclo_worker"]
    assert ciclo["ciclo_completo"] is True
    assert ciclo["ciclo_sem_pausa"] is True


def test_health_expoe_falhas_recentes_do_top20(client, monkeypatch):
    monkeypatch.setattr(scan_store, "resumo_rodadas_top", lambda: {
        "total": 3, "falhas": 1,
        "rodadas": [
            {"ts": 1.0, "itens": 20, "alvos": 20, "sucesso": True},
            {"ts": 2.0, "itens": 0, "alvos": 20, "sucesso": False,
             "encerrou_por_429": True},
        ]})
    dados = _saude_admin(client, monkeypatch)
    assert dados["top20_total_recentes"] == 3
    assert dados["top20_falhas_recentes"] == 1
    assert len(dados["ultimas_rodadas_top"]) == 2


def test_item_sem_variantes_nao_mostra_secao(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 70, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/item/A").data.decode("utf-8")
    assert "Outras versões desta skin" not in body


# ── alerta de qualidade do scan ─────────────────────────────

def _alerta_qualidade(monkeypatch):
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK", "https://discord/x")
    msgs = []
    monkeypatch.setattr(worker_alert.discord_notify, "enviar",
                        lambda url, msg: msgs.append(msg) or True)
    return msgs


def test_alerta_qualidade_cobertura_baixa(monkeypatch, tmp_path):
    msgs = _alerta_qualidade(monkeypatch)
    ciclos = [{"ts": 1.0, "itens": 120, "alvos": 185}]
    assert worker_alert.verificar_qualidade_e_alertar(
        ciclos, now=1_000_000.0, path=tmp_path / "q.json") is True
    assert "só 120 de 185 itens (65%)" in msgs[0]
    # Dedup de 24 h.
    assert worker_alert.verificar_qualidade_e_alertar(
        ciclos, now=1_000_100.0, path=tmp_path / "q.json") is False


def test_alerta_qualidade_throttle_silencioso(monkeypatch, tmp_path):
    msgs = _alerta_qualidade(monkeypatch)
    ciclos = [{"ts": 1.0, "itens": 184, "alvos": 185,
               "throttle_silencioso": 2}]
    assert worker_alert.verificar_qualidade_e_alertar(
        ciclos, path=tmp_path / "q.json") is True
    assert "throttle silencioso detectado 2x" in msgs[0]


def test_alerta_qualidade_ciclo_bom_ou_antigo_nao_alerta(monkeypatch, tmp_path):
    msgs = _alerta_qualidade(monkeypatch)
    p = tmp_path / "q.json"
    assert worker_alert.verificar_qualidade_e_alertar(
        [{"ts": 1.0, "itens": 180, "alvos": 185}], path=p) is False
    assert worker_alert.verificar_qualidade_e_alertar(
        [{"ts": 1.0, "itens": 50}], path=p) is False
    # Zero item é do alerta de atraso, não deste.
    assert worker_alert.verificar_qualidade_e_alertar(
        [{"ts": 1.0, "itens": 0, "alvos": 185}], path=p) is False
    assert msgs == []


def test_alerta_qualidade_ciclo_bom_no_meio_reseta_dedup(monkeypatch, tmp_path):
    # Achado real (2026-11-21): uma coleta de 28% dispara o alerta; a
    # seguinte vem 100% (recuperou); a próxima volta a degradar bem mais
    # (0,4%) -- isso é um episódio NOVO, não deve ficar mudo só porque
    # ainda está dentro das 24h do primeiro alerta.
    msgs = _alerta_qualidade(monkeypatch)
    p = tmp_path / "q.json"
    base = 1_000_000.0
    assert worker_alert.verificar_qualidade_e_alertar(
        [{"ts": base, "itens": 150, "alvos": 533}],
        now=base, path=p) is True
    assert "28%" in msgs[0]

    # Ainda dentro das 24h, mas sem ciclo bom no meio: fica mudo.
    historico = [
        {"ts": base, "itens": 150, "alvos": 533},
        {"ts": base + 1000.0, "itens": 140, "alvos": 533},
    ]
    assert worker_alert.verificar_qualidade_e_alertar(
        historico, now=base + 1000.0, path=p) is False

    # Um ciclo bom entra no meio (recuperou) -- o próximo degradado é um
    # episódio novo e deve avisar de novo, mesmo < 24h do primeiro alerta.
    historico = [
        {"ts": base, "itens": 150, "alvos": 533},
        {"ts": base + 3000.0, "itens": 533, "alvos": 533},
        {"ts": base + 4000.0, "itens": 2, "alvos": 533},
    ]
    assert worker_alert.verificar_qualidade_e_alertar(
        historico, now=base + 4000.0, path=p) is True
    assert "2 de 533" in msgs[1]


def test_alerta_qualidade_sem_webhook_nao_faz_nada(monkeypatch, tmp_path):
    monkeypatch.delenv("LODOUT_ADMIN_DISCORD_WEBHOOK", raising=False)
    assert worker_alert.verificar_qualidade_e_alertar(
        [{"ts": 1.0, "itens": 1, "alvos": 185}],
        path=tmp_path / "q.json") is False


def test_espera_apos_ciclo_vazio_tenta_antes_com_backoff():
    assert worker._espera_apos_ciclo(6, 0) == 6 * 3600
    assert worker._espera_apos_ciclo(6, 1) == 1 * 3600
    assert worker._espera_apos_ciclo(6, 2) == 2 * 3600
    assert worker._espera_apos_ciclo(6, 3) == 4 * 3600
    assert worker._espera_apos_ciclo(6, 9) == 4 * 3600
    # Nunca depois do intervalo normal.
    assert worker._espera_apos_ciclo(1.5, 3) == 1.5 * 3600


def test_main_ciclo_vazio_dorme_so_1h(monkeypatch):
    monkeypatch.setattr(worker.scan_store, "load_historico_ciclos", lambda: [])
    monkeypatch.setattr(worker, "run_once", lambda: [])
    chamadas = []

    def _fake_sleep(segundos):
        chamadas.append(segundos)
        raise KeyboardInterrupt

    monkeypatch.setattr(worker.time, "sleep", _fake_sleep)
    with pytest.raises(KeyboardInterrupt):
        worker.main(intervalo_horas=6)
    assert chamadas == [3600]


def test_prioridade_do_scan_anterior(monkeypatch):
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: {
        "ts": 1, "results": [
            {"name": "Alta", "score": 90},
            {"name": "Baixa", "score": 10},
            {"name": "Atrasado", "score": 5,
             "mantido_do_ciclo_anterior": True}]})
    p = worker._prioridade_do_scan_anterior()
    assert sorted(p, key=p.get) == ["Atrasado", "Alta", "Baixa"]
    monkeypatch.setattr(worker.scan_store, "load_last_scan", lambda: None)
    assert worker._prioridade_do_scan_anterior() == {}


def test_status_mostra_ciclo_encerrado_cedo(client, monkeypatch):
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": time.time() - 60, "itens": 0, "duracao_min": 1.5,
                  "sucesso": False, "alvos": 185, "abortado": True,
                  "falhas": []}])
    body = client.get("/status").data.decode("utf-8")
    # 05/12: o motivo (Steam sem resposta) não aparece na página pública.
    assert "Sem preços novos" in body and "Steam sem resposta" not in body


def test_estado_do_scan_em_andamento_com_previsao():
    agora = 1_000_000.0
    ciclos = [{"ts": agora - 3600, "itens": 180, "alvos": 180,
               "duracao_min": 30.0, "sucesso": True}]
    e = server._estado_do_scan(
        {"indice": 60, "total": 180, "item": "Kilowatt Case",
         "ts": agora - 10}, ciclos, 6, now=agora)
    # 30 min / 180 itens = 10 s/item; faltam 120 -> 20 min.
    assert e == {"rodando": True, "indice": 60, "total": 180,
                 "item_fmt": "Caixa Quilowatt", "faltam_txt": "~20 min"}


def test_estado_do_scan_parado_mostra_proximo():
    agora = 1_000_000.0
    ciclos = [{"ts": agora - 2 * 3600, "itens": 180, "sucesso": True}]
    # Progresso velho (ciclo já acabou) não conta como "rodando".
    e = server._estado_do_scan(
        {"indice": 180, "total": 180, "item": "X", "ts": agora - 2 * 3600},
        ciclos, 6, now=agora)
    assert e == {"rodando": False, "proximo_txt": "em ~4 h"}
    assert server._estado_do_scan(None, [], 6, now=agora) == {
        "rodando": False, "proximo_txt": None}
    e = server._estado_do_scan(
        {"indice": 3, "total": 180, "item": "X", "ts": agora - 600},
        ciclos, 6, now=agora)
    assert e["rodando"] is False


def test_status_mostra_scan_em_andamento(client, monkeypatch):
    monkeypatch.setattr(
        server.scan_progress, "carregar",
        lambda: {"indice": 42, "total": 185, "item": "<b>x</b>",
                 "ts": time.time()})
    monkeypatch.setattr(
        scan_store, "load_historico_ciclos",
        lambda: [{"ts": time.time() - 6 * 3600, "itens": 185, "alvos": 185,
                  "duracao_min": 30.0, "sucesso": True}])
    body = client.get("/status").data.decode("utf-8")
    # 30/12 (pedido do usuário): a barra anda, sem dizer quantos itens são.
    assert "Coleta em andamento" in body and "42 de 185" not in body
    assert 'value="23" max="100"' in body
    assert "&lt;b&gt;x&lt;/b&gt;" in body
    assert "termina em ~" in body


def test_home_marca_item_com_preco_do_ciclo_anterior(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Velho", "score": 70, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "mantido_do_ciclo_anterior": True,
         "coletado_em": time.time() - 7 * 3600},
        {"name": "Novo", "score": 60, "price": 6.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    for ver in ("vitrine", "lista"):
        body = client.get(f"/catalogo?ver={ver}").data.decode("utf-8")
        rotulo = ">Preço anterior<"
        assert body.count(rotulo) == 1
        # 22/12: o Top de hoje (na página inicial) também marca o item.
        assert client.get("/").data.decode("utf-8").count(rotulo) == 1
        assert "(há 7 h)" in body


def test_fonte_do_ciclo_desligada_por_padrao(monkeypatch):
    monkeypatch.delenv("LODOUT_SCAN_FONTE", raising=False)
    boa = {"comparacao_fontes": {"itens_preco": 170, "razao_preco": 0.01,
                                 "preco_concorda_pct": 99.0}}
    assert worker._fonte_do_ciclo([boa]) == ("ambas", None)


def test_fonte_do_ciclo_ligada_exige_medicao_boa(monkeypatch):
    monkeypatch.setenv("LODOUT_SCAN_FONTE", "pagina")
    boa = {"comparacao_fontes": {"itens_preco": 170, "razao_preco": 0.01,
                                 "preco_concorda_pct": 99.0,
                                 "mediana_concorda_pct": 95.0,
                                 "volume_concorda_pct": 93.8}}
    sem_mediana = {"comparacao_fontes": {"itens_preco": 170,
                                         "razao_preco": 0.01,
                                         "preco_concorda_pct": 100.0,
                                         "volume_concorda_pct": 93.8}}
    assert worker._fonte_do_ciclo([sem_mediana]) == ("ambas", None)
    ruim = {"comparacao_fontes": {"itens_preco": 170, "razao_preco": 0.01,
                                  "preco_concorda_pct": 80.0}}
    pouca = {"comparacao_fontes": {"itens_preco": 5, "razao_preco": 0.01,
                                   "preco_concorda_pct": 100.0}}
    assert worker._fonte_do_ciclo([boa]) == ("pagina", 0.01)
    # Ciclo no modo página sem comparação nova: vale a última boa.
    assert worker._fonte_do_ciclo([boa, {"comparacao_fontes": None},
                                   pouca]) == ("pagina", 0.01)
    # A medição mais recente reprovou: volta pro modo completo.
    assert worker._fonte_do_ciclo([boa, ruim]) == ("ambas", None)
    assert worker._fonte_do_ciclo([]) == ("ambas", None)


def test_fonte_do_ciclo_usa_nota_com_pagina_quando_mediana_fora_da_nota(monkeypatch):
    from lodout import signals

    monkeypatch.setenv("LODOUT_SCAN_FONTE", "pagina")
    monkeypatch.setattr(signals, "_MEDIANA_PESO", 0.0)
    # Cenário real de produção (27/11): mediana diverge (~80%), mas a mediana
    # saiu da nota em 22/11 e `nota_com_pagina` mostra 0 notas alteradas.
    prod = {"comparacao_fontes": {
        "itens_preco": 118,
        "razao_preco": 0.01,
        "preco_concorda_pct": 100.0,
        "volume_concorda_pct": 93.3,
        "mediana_concorda_pct": 80.6,
        "nota_com_pagina": {
            "itens": 120,
            "mudariam": 0,
            "mudariam_pct": 0.0,
            "mais_de_5_pontos": 0,
            "diferenca_media": 0.0,
        },
    }}
    assert worker._fonte_do_ciclo([prod]) == ("pagina", 0.01)

    # Se a nota divergir (mesmo com mediana >= 90%), reprova.
    nota_divergente = {"comparacao_fontes": {
        "itens_preco": 118,
        "razao_preco": 0.01,
        "preco_concorda_pct": 100.0,
        "volume_concorda_pct": 93.3,
        "mediana_concorda_pct": 95.0,
        "nota_com_pagina": {
            "itens": 120,
            "mais_de_5_pontos": 1,
            "diferenca_media": 0.2,
        },
    }}
    assert worker._fonte_do_ciclo([nota_divergente]) == ("ambas", None)

    dif_media_alta = {"comparacao_fontes": {
        "itens_preco": 118,
        "razao_preco": 0.01,
        "preco_concorda_pct": 100.0,
        "volume_concorda_pct": 93.3,
        "nota_com_pagina": {
            "itens": 120,
            "mais_de_5_pontos": 0,
            "diferenca_media": 0.8,
        },
    }}
    assert worker._fonte_do_ciclo([dif_media_alta]) == ("ambas", None)

    amostra_curta = {"comparacao_fontes": {
        "itens_preco": 118,
        "razao_preco": 0.01,
        "preco_concorda_pct": 100.0,
        "volume_concorda_pct": 93.3,
        "nota_com_pagina": {
            "itens": 20,
            "mais_de_5_pontos": 0,
            "diferenca_media": 0.0,
        },
    }}
    assert worker._fonte_do_ciclo([amostra_curta]) == ("ambas", None)

    # Se o peso da mediana voltar no futuro, volta a exigir mediana >= 90%.
    monkeypatch.setattr(signals, "_MEDIANA_PESO", 1.0)
    assert worker._fonte_do_ciclo([prod]) == ("ambas", None)
    prod_mediana_ok = {"comparacao_fontes": {
        **prod["comparacao_fontes"], "mediana_concorda_pct": 92.0,
    }}
    assert worker._fonte_do_ciclo([prod_mediana_ok]) == ("pagina", 0.01)
    assert worker._fonte_do_ciclo([nota_divergente]) == ("ambas", None)


# ── auditoria Web Interface Guidelines (2026-11-13) ─────────────

def test_theme_color_e_do_tema_escuro(client):
    body = client.get("/sobre").data.decode("utf-8")
    assert '<meta name="theme-color" content="#07090D">' in body
    import json as _json
    from pathlib import Path as _P
    manifest = _json.loads((_P(server.__file__).parent / "static"
                            / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["theme_color"] == "#07090D"
    assert manifest["background_color"] == "#0A0A0C"


def test_nome_do_item_nao_e_traduzido_pelo_navegador(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 5.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "category": "Rifles"},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert 'class="titulo-item"' in body
    assert 'translate="no"' in body
    home = client.get("/catalogo?ver=vitrine").data.decode("utf-8")
    assert 'class="cartao-item-nome"' in home and 'translate="no">' in home


def test_css_reserva_espaco_das_barras_fixas_pro_foco():
    from pathlib import Path as _P
    css = css_contract_text(_P(server.__file__).parent / "static" / "style.css")
    assert "scroll-padding-top: calc(var(--altura-topo) + 16px)" in css
    assert "touch-action: manipulation" in css
    # Os campos que só mudavam a borda no foco agora usam focus-visible.
    for sel in (".input-tag-local:focus {", ".input-compacto:focus {",
                ".form-regras input:focus {", ".form-adicionar input:focus {"):
        assert sel not in css


def test_app_js_anuncia_mudancas_pro_leitor_de_tela():
    from pathlib import Path as _P
    js = (_P(server.__file__).parent / "static" / "app.js").read_text(
        encoding="utf-8")
    assert 'setAttribute("aria-live", "polite")' in js
    assert 'anunciar("Copiado")' in js
    assert "selecionados para comparar" in js


def test_css_acabamento_toque_e_tipografia():
    from pathlib import Path as _P
    css = css_contract_text(_P(server.__file__).parent / "static" / "style.css")
    assert "h1, h2, h3 { text-wrap: balance;" in css
    assert "p { text-wrap: pretty; }" in css
    assert ".paginacao-numero:active" in css and "scale(0.97)" in css
    # Área de toque extra só em tela de toque, sem mexer no desktop.
    bloco = css[css.index("@media (pointer: coarse) {\n  .aba-categoria,"):]
    assert ".cartao-item-steam::after { inset: -3px 0 -15px; }" in bloco


# ── textos em linguagem simples (2026-11-13) ────────────────────

def test_textos_sem_jargao_e_sem_promessa(client, monkeypatch):
    agora = time.time()
    snaps = [{"ts": agora - 25 * 3600, "items": [{"name": "X", "score": 70, "position": 1}]},
             {"ts": agora, "items": [{"name": "X", "score": 80, "position": 1}]}]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    ranking = client.get("/ranking").data.decode("utf-8")
    assert "O que mudou no Top 20 desde ontem" in ranking
    assert "Snapshot" not in ranking
    status = client.get("/status").data.decode("utf-8")
    assert "worker" not in status.lower()
    assert "rate limit" not in status
    from pathlib import Path as _P
    raiz = _P(server.__file__).parent / "templates"
    metodo = (raiz / "metodo.html").read_text(encoding="utf-8")
    assert "tende a valorizar" not in metodo
    assert "sem garantia de lucro" in metodo
    glossario = (raiz / "glossario.html").read_text(encoding="utf-8")
    assert "tendem a\n      valorizar" not in glossario
    assert "Não é garantia" in glossario


def test_admin_alerta_de_teste_mostra_resultado_na_secao(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    monkeypatch.setenv("LODOUT_ADMIN_DISCORD_WEBHOOK",
                       "https://discord.com/api/webhooks/1/abc")
    enviados = []
    monkeypatch.setattr(
        "lodout.public_site.server.discord_notify.enviar",
        lambda url, msg: enviados.append(msg) or True)
    client.post("/admin/login", data={"senha": "segredo"})
    painel = client.get("/admin").data.decode("utf-8")
    assert "Enviar alerta de teste" in painel
    with client.session_transaction() as sess:
        token = sess["csrf_token"]
    resp = client.post("/admin/testar-webhook", data={"csrf_token": token})
    assert resp.status_code == 302 and resp.location.endswith("#alertas")
    assert "alerta de teste" in enviados[0]
    depois = client.get(resp.location).data.decode("utf-8")
    assert "Alerta de teste enviado — confira o canal no Discord." in depois


def test_admin_sem_webhook_explica_como_ligar(client, monkeypatch):
    monkeypatch.setattr(
        "lodout.public_site.server._ADMIN_PASSWORD_HASH",
        generate_password_hash("segredo"))
    for v in ("LODOUT_ADMIN_DISCORD_WEBHOOK", "GALASECA_ADMIN_DISCORD_WEBHOOK",
              "SKINVAULT_ADMIN_DISCORD_WEBHOOK"):
        monkeypatch.delenv(v, raising=False)
    client.post("/admin/login", data={"senha": "segredo"})
    painel = client.get("/admin").data.decode("utf-8")
    assert "Enviar alerta de teste" not in painel
    assert "crie o secret <code>ADMIN_DISCORD_WEBHOOK</code>" in painel


def test_senha_admin_por_variavel_vira_hash(monkeypatch):
    from werkzeug.security import check_password_hash as _ok
    for v in ("LODOUT_ADMIN_PASSWORD_HASH", "GALASECA_ADMIN_PASSWORD_HASH",
              "SKINVAULT_ADMIN_PASSWORD_HASH", "GALASECA_ADMIN_PASSWORD",
              "SKINVAULT_ADMIN_PASSWORD"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("LODOUT_ADMIN_PASSWORD", "uma senha longa 'com' $aspas")
    h = server._hash_senha_admin()
    assert h and _ok(h, "uma senha longa 'com' $aspas")
    # Curta demais: /admin continua desligado.
    monkeypatch.setenv("LODOUT_ADMIN_PASSWORD", "curta")
    assert server._hash_senha_admin() == ""
    # Hash pronto tem prioridade sobre a senha.
    monkeypatch.setenv("LODOUT_ADMIN_PASSWORD_HASH", "pbkdf2:sha256:1$x$y")
    assert server._hash_senha_admin() == "pbkdf2:sha256:1$x$y"


def test_secret_key_gravada_com_permissao_restrita(tmp_path, monkeypatch):
    """Achado de auditoria 2026-11-22: a chave de sessão não pode ficar
    legível por qualquer usuário local -- quem a lesse forjaria cookie
    de sessão de qualquer pessoa."""
    import sys
    caminho = tmp_path / "secret.key"
    monkeypatch.setattr(server, "_SECRET_KEY_PATH", caminho)
    chave = server._load_or_create_secret_key()
    assert chave and len(chave) == 32
    if sys.platform != "win32":
        assert oct(caminho.stat().st_mode)[-3:] == "600"
    # Instalação já existente (antes desta mudança): a chave muda de dono
    # do umask padrão pra 0600 na próxima subida, sem invalidar sessões.
    caminho.chmod(0o644)
    chave2 = server._load_or_create_secret_key()
    assert chave2 == chave
    if sys.platform != "win32":
        assert oct(caminho.stat().st_mode)[-3:] == "600"


def test_deploy_repassa_senha_do_admin_sem_aspas_manuais():
    from pathlib import Path as _P
    wf = (_P(server.__file__).parents[2] / ".github" / "workflows"
          / "deploy.yml").read_text(encoding="utf-8")
    # Todos os passos SSH passam secrets via `envs:` (nunca interpolados
    # dentro do `script:` com aspas manuais).
    assert wf.count("ADMIN_PASSWORD") >= 6
    assert wf.count('LODOUT_ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"') == 4
    assert "${{ secrets.ADMIN_PASSWORD }}'" not in wf
    assert "${{ secrets.ADMIN_DISCORD_WEBHOOK }}'" not in wf


def test_arquivo_de_verificacao_do_google(client):
    resp = client.get("/google828fe430d38de239.html")
    assert resp.status_code == 200
    assert resp.data.decode() == (
        "google-site-verification: google828fe430d38de239.html")



# ── rodada rápida do Top 20 ─────────────────────────────────────

def test_dormir_com_rodadas_faz_duas_rodadas_em_6h(monkeypatch):
    monkeypatch.setenv("LODOUT_TOP_RAPIDO_HORAS", "2")
    relogio = {"t": 0.0}
    dormidas, rodadas = [], []
    monkeypatch.setattr(worker.time, "time", lambda: relogio["t"])

    def _sleep(s):
        dormidas.append(s)
        relogio["t"] += s

    monkeypatch.setattr(worker.time, "sleep", _sleep)
    monkeypatch.setattr(worker, "rodada_top",
                        lambda: rodadas.append(relogio["t"]) or [])
    worker._dormir_com_rodadas_top(6 * 3600)
    assert rodadas == [2 * 3600, 4 * 3600]
    assert sum(dormidas) == 6 * 3600


def test_dormir_sem_rodada_quando_desligado_ou_apos_falha(monkeypatch):
    monkeypatch.setattr(worker.time, "sleep", lambda s: None)
    chamou = []
    monkeypatch.setattr(worker, "rodada_top", lambda: chamou.append(1))
    monkeypatch.setenv("LODOUT_TOP_RAPIDO_HORAS", "0")
    worker._dormir_com_rodadas_top(6 * 3600)
    monkeypatch.setenv("LODOUT_TOP_RAPIDO_HORAS", "2")
    worker._dormir_com_rodadas_top(6 * 3600, permitido=False)
    # Coleta completa perto demais: só dorme.
    worker._dormir_com_rodadas_top(2 * 3600)
    assert chamou == []


def test_rodada_top_atualiza_so_o_top_20_sem_mexer_no_ranking(
        monkeypatch, tmp_path):
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scan.json"
    original_save("Todas", [
        {"name": "Top", "score": 90, "price": 10.0, "category": "Facas",
         "data_quality": {"n": 30}},
        {"name": "Fora", "score": 10, "price": 1.0, "category": "Caixas"},
    ], path=scan_path, now=1000.0)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(
        worker.scan_store, "save_last_scan",
        lambda cat, res, now=None: original_save(cat, res, path=scan_path,
                                                 now=now))
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [
        {"ts": 1, "items": [{"name": "Top", "score": 90, "position": 1},
                            {"name": "Sumiu", "score": 50, "position": 2}]}])
    monkeypatch.setattr(worker.ranking, "save_snapshot",
                        lambda *a: (_ for _ in ()).throw(
                            AssertionError("não devia salvar ranking")))
    monkeypatch.setattr(worker.scan_store, "registrar_ciclo",
                        lambda *a, **kw: (_ for _ in ()).throw(
                            AssertionError("não é uma coleta completa")))
    registro = {}
    monkeypatch.setattr(worker.scan_store, "registrar_rodada_top",
                        lambda itens, alvos, dur: registro.update(
                            itens=itens, alvos=alvos))
    recebido = {}

    def _fake(categories, tinham_historico=None, **kw):
        recebido.update(categories=categories, hist=tinham_historico)
        return [{"name": "Top", "score": 95, "price": 12.0}]

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    novos = worker.rodada_top()
    assert [r["name"] for r in novos] == ["Top"]
    assert recebido["categories"] == {"Facas": ["Top"]}
    assert recebido["hist"] == {"Top"}
    salvo = original_load(path=scan_path)
    assert salvo["ts"] == 1000.0  # idade da coleta completa preservada
    assert {r["name"]: r["price"] for r in salvo["results"]} == {
        "Top": 12.0, "Fora": 1.0}
    assert registro == {"itens": 1, "alvos": 1}


def test_rodada_top_usa_csmarket_quando_ligado(monkeypatch, tmp_path):
    """Rodada rápida com o CSMarketAPI (01/12): prepara a listagem só dos
    itens do Top 20, sem histórico e com o gasto registrado à parte, e o
    scan roda com fonte="csmarket" em vez de consultar a Steam."""
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scan.json"
    original_save("Todas", [
        {"name": "Top", "score": 90, "price": 10.0, "category": "Facas",
         "data_quality": {"n": 30}},
    ], path=scan_path, now=1000.0)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(
        worker.scan_store, "save_last_scan",
        lambda cat, res, now=None: original_save(cat, res, path=scan_path,
                                                 now=now))
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [
        {"ts": 1, "items": [{"name": "Top", "score": 90, "position": 1}]}])
    monkeypatch.setattr(worker.scan_store, "registrar_resultado_rodada_top",
                        lambda *a, **k: None)
    monkeypatch.setattr(worker.scan_store, "registrar_rodada_top",
                        lambda *a, **k: None)
    monkeypatch.setattr(worker.fonte_csmarket, "ligado", lambda: True)
    preparado = {}

    def _preparar(nomes, **kw):
        preparado.update(nomes=list(nomes), kw=kw)
        return {"cambio": 5.5, "listagens": {}}
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", _preparar)
    recebido = {}

    def _fake(categories, **kw):
        recebido.update(categories=categories, kw=kw)
        return [{"name": "Top", "score": 95, "price": 12.0}]
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)

    novos = worker.rodada_top()
    assert [r["name"] for r in novos] == ["Top"]
    assert preparado["nomes"] == ["Top"]
    assert preparado["kw"]["com_historico"] is False
    assert preparado["kw"]["registrar_em"] == "ultima_rodada_top"
    assert (preparado["kw"]["renovar_h"] == worker._TOP_CSMARKET_RENOVA_H)
    assert recebido["kw"]["fonte"] == "csmarket"


def test_rodada_top_nao_roda_sem_dado_do_csmarket(monkeypatch, tmp_path):
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scan.json"
    original_save("Todas", [
        {"name": "Top", "score": 90, "price": 10.0, "category": "Facas"},
    ], path=scan_path, now=1000.0)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [
        {"ts": 1, "items": [{"name": "Top", "score": 90, "position": 1}]}])
    monkeypatch.setattr(worker.fonte_csmarket, "ligado", lambda: True)
    monkeypatch.setattr(worker.fonte_csmarket, "preparar",
                        lambda *a, **k: None)

    def _nao_pode_chamar(*a, **kw):
        raise AssertionError("sem dado, o scan não deveria rodar")
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _nao_pode_chamar)
    assert worker.rodada_top() == []


def test_dormir_com_rodadas_csmarket_usa_6h(monkeypatch):
    """Com o CSMarketAPI a rodada rápida volta em 6 h (~2.400 créditos/mês);
    TOP_RAPIDO_HORAS continua mandando quando definido."""
    monkeypatch.delenv("LODOUT_TOP_RAPIDO_HORAS", raising=False)
    monkeypatch.setattr(worker.fonte_csmarket, "ligado", lambda: True)
    relogio = {"t": 0.0}
    dormidas, rodadas = [], []
    monkeypatch.setattr(worker.time, "time", lambda: relogio["t"])

    def _sleep(s):
        dormidas.append(s)
        relogio["t"] += s
    monkeypatch.setattr(worker.time, "sleep", _sleep)
    monkeypatch.setattr(worker, "rodada_top",
                        lambda: rodadas.append(relogio["t"]) or [])
    worker._dormir_com_rodadas_top(18 * 3600)
    assert rodadas == [6 * 3600, 12 * 3600]
    assert sum(dormidas) == 18 * 3600


def test_status_mostra_rodada_top(client, monkeypatch):
    monkeypatch.setattr(scan_store, "load_last_scan",
                        lambda: {"ts": time.time() - 3600, "results": []})
    monkeypatch.setattr(scan_store, "load_rodada_top",
                        lambda: {"ts": time.time() - 600, "itens": 20,
                                 "alvos": 20, "duracao_min": 3.1})
    body = client.get("/status").data.decode("utf-8")
    # 05/12: fica a hora da última atualização do Top 20; o ritmo das
    # rodadas é bastidor e saiu da página pública.
    assert "a cada 2 horas" not in body and "há 10 min" in body
    assert "Última atualização do Top 20: há 10 min." in body


def test_status_separa_coletas_completas_e_falhas_do_top(client, monkeypatch):
    from lodout.public_site import uptime, visits
    monkeypatch.setattr(scan_store, "load_historico_ciclos", lambda: [
        {"ts": 1000.0, "itens": 269, "alvos": 283, "duracao_min": 93.1,
         "sucesso": True, "pausas_429": 6, "encerrou_por_429": True},
        {"ts": 2000.0, "itens": 280, "alvos": 283, "duracao_min": 69.1,
         "sucesso": True, "pausas_429": 3},
        {"ts": 3000.0, "itens": 283, "alvos": 283, "duracao_min": 61.0,
         "sucesso": True, "pausas_429": 0},
    ])
    monkeypatch.setattr(scan_store, "load_rodada_top", lambda: None)
    monkeypatch.setattr(scan_store, "resumo_rodadas_top", lambda: {
        "total": 4, "falhas": 1, "rodadas": []})
    monkeypatch.setattr(uptime, "no_ar_desde", lambda: 0.0)
    monkeypatch.setattr(visits, "total", lambda: 7)
    body = client.get("/status").data.decode("utf-8")
    assert "3 de 3 coletas completas" in body
    # 05/12: pausas da Steam e falhas das rodadas do Top 20 são bastidores
    # (ficam no /admin).
    assert "sem pausa da Steam" not in body
    assert "rodadas do Top 20" not in body


def test_rodada_top_registra_falha_quando_bloqueia(monkeypatch, tmp_path):
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scan.json"
    original_save("Todas", [
        {"name": "A", "score": 90, "price": 10.0, "category": "Facas",
         "data_quality": {"n": 30}},
        {"name": "B", "score": 80, "price": 9.0, "category": "Facas",
         "data_quality": {"n": 30}},
    ], path=scan_path, now=1000.0)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(
        worker.scan_store, "save_last_scan",
        lambda cat, res, now=None: original_save(cat, res, path=scan_path,
                                                  now=now))
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [
        {"ts": 1, "items": [{"name": "A", "score": 90},
                            {"name": "B", "score": 80}]}])

    def _fake(categories, tinham_historico=None, **kw):
        relatorio = kw.get("relatorio")
        if relatorio is not None:
            relatorio.update(pausas_429=1, encerrou_por_429=True)
        return []

    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _fake)
    registro = {}
    boas = []
    def _registra(itens, alvos, duracao_min, **kw):
        registro.update(itens=itens, alvos=alvos, duracao_min=duracao_min,
                        **kw)

    monkeypatch.setattr(worker.scan_store, "registrar_resultado_rodada_top",
                        _registra)
    monkeypatch.setattr(worker.scan_store, "registrar_rodada_top",
                        lambda *a, **kw: boas.append(1))
    assert worker.rodada_top() == []
    assert registro["sucesso"] is False
    assert registro["encerrou_por_429"] is True
    assert registro["pausas_429"] == 1
    assert registro["alvos"] == 2
    assert not boas


# ── imagens de prévia ao compartilhar ───────────────────────────

def test_og_item_gera_png_1200x630_e_cacheia(client, monkeypatch, tmp_path):
    import io as _io
    from PIL import Image as _Image
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "★ Karambit | Fade (Factory New)", "score": 88,
         "price": 4000.0, "case_label": "", "pump_risk": {"level": "low"},
         "breakdown": [], "name_color": "8650AC", "quality_id": "unusual"},
    ])
    monkeypatch.setattr(server.og_cards, "_dir_cache",
                        lambda: tmp_path / "og")
    resp = client.get("/og/item.png?nome=★ Karambit | Fade (Factory New)")
    assert resp.status_code == 200 and resp.mimetype == "image/png"
    assert _Image.open(_io.BytesIO(resp.data)).size == (1200, 630)
    assert len(list((tmp_path / "og").glob("*.png"))) == 1
    # Segunda vez vem do cache (mesmo arquivo, nada novo).
    client.get("/og/item.png?nome=★ Karambit | Fade (Factory New)")
    assert len(list((tmp_path / "og").glob("*.png"))) == 1
    assert client.get("/og/item.png?nome=Inexistente").status_code == 404


def test_paginas_declaram_imagem_de_previa(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 70, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    item = client.get("/item/A").data.decode("utf-8")
    assert '/og/item.png?nome=A"' in item
    assert '<meta name="twitter:card" content="summary_large_image">' in item
    assert item.count('property="og:image"') == 1
    for pagina in ("/ranking", "/novidades", "/metodo", "/status"):
        body = client.get(pagina).data.decode("utf-8")
        assert "/static/og-image.png" in body, pagina
        assert body.count('property="og:image"') == 1, pagina
    home = client.get("/").data.decode("utf-8")
    assert home.count('property="og:image"') == 1


def test_abas_contam_o_que_a_busca_acha(client, monkeypatch, tmp_path):
    """Com busca ativa, a aba diz quantos itens daquela categoria batem com
    a busca -- antes contava o scan inteiro ("Facas 2" com zero resultados
    na tela)."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": []},
        {"name": "★ Karambit | Fade (Factory New)", "score": 70, "price": 9000.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Facas",
         "breakdown": []},
        {"name": "★ Bayonet | Fade (Factory New)", "score": 60, "price": 800.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Facas",
         "breakdown": []},
    ])
    sem_busca = client.get("/catalogo").data.decode("utf-8")
    assert ">Facas</a>" in sem_busca and ">Rifles</a>" in sem_busca

    com_busca = client.get("/catalogo?q=ak-47").data.decode("utf-8")
    assert 'Todas <span class="aba-contagem">1</span>' in com_busca
    assert 'Rifles <span class="aba-contagem">1</span>' in com_busca
    assert ">Facas <span" not in com_busca  # 0 resultados: a aba some

    # Categoria escolhida continua visível mesmo com 0 na busca.
    cat_vazia = client.get("/catalogo?q=ak-47&categoria=Facas").data.decode("utf-8")
    assert 'Facas <span class="aba-contagem">0</span>' in cat_vazia


def test_busca_sem_resultado_explica_e_sugere(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "category": "Rifles",
         "breakdown": []},
    ])
    body = client.get("/catalogo?q=xyzabc").data.decode("utf-8")
    assert "Nenhum item com “xyzabc”" in body
    assert "Tente parte do nome" in body
    assert "Limpar busca</a>" in body
    assert "candidato" not in body.split("<main", 1)[1].lower()


def test_pagina_alem_do_fim_mostra_a_ultima(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": f"Item {i}", "score": 100 - i, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []} for i in range(25)])
    body = client.get("/catalogo?pagina=999").data.decode("utf-8")
    assert "Mostrando 25–25<" in body
    assert "aria-current=\"page\">3<" in body
    assert "Item 24" in body
    assert "Mostrando 1–12" in client.get("/catalogo?pagina=0").data.decode("utf-8")


def test_preload_das_fontes_tem_o_mesmo_endereco_do_css(client):
    """Preload e @font-face com URLs diferentes = a fonte baixada duas
    vezes (Lighthouse, 2026-11-14: 73 KB a mais por visita). Desde 28/11
    são duas fontes com preload (títulos e corpo); os endereços precisam
    bater exatamente."""
    import re
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "lodout" / "public_site"
           / "static" / "style.css").read_text(encoding="utf-8")
    corpo = client.get("/").data.decode("utf-8")
    preloads = re.findall(
        r'rel="preload" as="font"[^>]*href="([^"]+)"', corpo)
    for nome in ("inter-latin-opsz-normal.woff2", "barlow-condensed-latin-700-normal.woff2"):
        no_css = re.search(
            r'url\("(fonts/' + re.escape(nome) + r'[^"]*)"\)', css).group(1)
        assert "/static/" + no_css in preloads


def test_home_funciona_com_relogio_congelado_e_mede_etapas(client, monkeypatch):
    """O roteiro de testes visuais troca `server.time` por um relógio só
    com time(); a medição Server-Timing não pode depender dele (a home
    deu 500 lá em 2026-11-14)."""
    import lodout.public_site.server as server

    class _TempoFixo:
        @staticmethod
        def time():
            return 1_794_600_000.0

    monkeypatch.setattr(server, "time", _TempoFixo)
    resp = client.get("/")
    assert resp.status_code == 200
    etapas = [e.split(";")[0] for e in resp.headers["Server-Timing"].split(", ")]
    assert etapas == ["visitas", "coleta", "filtro", "historico", "icones",
                      "ranking", "pagina"]


def test_rodape_mostra_frescor_dos_dados(client, monkeypatch, tmp_path):
    """Toda página diz quando os dados foram atualizados (era só na
    home); atrasada muda a frase, não só a cor. O texto diz "dados" e
    não "preços": a rodada rápida do Top 20 também grava o arquivo,
    então o horário não é só da coleta completa de preços."""
    import os
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item X", "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}])
    arq = scan_store._DEFAULT_PATH
    monkeypatch.setattr(scan_store, "ts_ultima_gravacao",
                        lambda path=None: time.time() - 2 * 3600)
    body = client.get("/faq").data.decode("utf-8")
    # 30/12 (pedido do usuário): só a última atualização e a hora. A
    # explicação de 18/12 (coleta diária x Top 20) segue no title.
    assert "Última atualização há 2 h" in body
    assert "da coleta diária ou do Top 20" not in body
    assert "Uma coleta por dia; as 20 melhores notas, várias." in body
    assert "Preços atualizados" not in body and "Dados atualizados" not in body
    assert "rodape-frescor-atrasada" not in body

    monkeypatch.setattr(scan_store, "ts_ultima_gravacao",
                        lambda path=None: time.time() - 20 * 3600)
    body = client.get("/faq").data.decode("utf-8")
    assert "Dados atrasados: última atualização há 20 h" in body
    assert "Preços atrasados:" not in body
    assert "rodape-frescor-atrasada" in body


def test_ts_ultima_gravacao_e_so_um_stat(tmp_path):
    p = tmp_path / "scanner_last.json"
    assert scan_store.ts_ultima_gravacao(p) is None
    p.write_text("{}")
    assert abs(scan_store.ts_ultima_gravacao(p) - p.stat().st_mtime) < 1e-6


def test_status_nao_conta_itens_da_lista_nem_os_ocultos(
        client, monkeypatch, tmp_path):
    # Achado 2026-11-14: a linha de status dizia "Preços de 183 itens" e a
    # aba "Todas" 173, sem explicar que 10 ficam fora por risco alto.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "B", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "high"}, "breakdown": []},
    ])
    from lodout.public_site import reserva
    monkeypatch.setattr(scan_store, "_HISTORICO_PATH", tmp_path / "historico.json")
    reserva.limpar_cache()
    body = client.get("/status").data.decode("utf-8")
    # 30/12 (pedido do usuário): saíram as contagens da página. 31/12: sem
    # histórico de coletas, a página não afirma que a coleta foi completa.
    assert "Última coleta " in body and " · completa" not in body
    assert "com nota na lista" not in body and "fora da lista por" not in body


def test_index_status_sem_ocultos_nao_fala_em_risco(
        client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 80, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "#termo-risco" not in body
    assert "fora da lista por" not in body


def test_cartao_alertas_ficam_acima_do_preco(client, monkeypatch, tmp_path):
    # Selo no corpo empurrava o preço daquele cartão e a fileira ficava
    # desalinhada; desde 2026-12-05 os alertas ficam sobre a imagem, antes
    # do corpo e do rodapé.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "X", "score": 70, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "medium"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=vitrine").data.decode("utf-8")
    cartao = body.split('class="cartao-item', 1)[1].split("</li>", 1)[0]
    assert cartao.index("cartao-item-alertas") < cartao.index("cartao-item-corpo")
    assert cartao.index("cartao-item-alertas") < cartao.index("cartao-item-rodape")
    rodape = cartao.split('class="cartao-item-rodape"', 1)[1]
    assert "selo-risco" not in rodape


def test_completar_metadados_do_anterior_preenche_so_o_que_falta():
    # Achado 2026-11-14: item cujo preço veio do priceoverview (sem a
    # listing page) chegava sem imagem/raridade e aparecia no site sem
    # foto, mesmo com os dois gravados na coleta anterior.
    anterior = {"results": [
        {"name": "A", "icon": "hashA", "name_color": "eb4b4b", "rarity_id": "Rarity_Ancient"},
        {"name": "B", "icon": "hashB-velho"},
    ]}
    novos = [
        {"name": "A", "icon": None, "score": 80},
        {"name": "B", "icon": "hashB-novo"},
        {"name": "C"},
    ]
    assert worker._completar_metadados_do_anterior(novos, anterior) == 1
    assert novos[0]["icon"] == "hashA"
    assert novos[0]["name_color"] == "eb4b4b"
    assert novos[0]["rarity_id"] == "Rarity_Ancient"
    # O que veio novo da Steam prevalece; item sem histórico fica como está.
    assert novos[1]["icon"] == "hashB-novo"
    assert "icon" not in novos[2]
    assert worker._completar_metadados_do_anterior(novos, None) == 0


def test_busca_como_no_mercado_da_steam(client, monkeypatch, tmp_path):
    # 2026-11-14: quem usa o site vem do Mercado da Steam e busca pelo nome
    # em inglês, sem acento e com as palavras em qualquer ordem.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Snakebite Case", "score": 70, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])

    def acha(q):
        body = client.get("/catalogo", query_string={"q": q}).data.decode("utf-8")
        return ("Redline (Testada em Campo)" in body, "Ataque Ofídico" in body)

    assert acha("Field-Tested") == (True, False)      # nome em inglês
    assert acha("testada em campo") == (True, False)  # nome em português
    assert acha("redline ak") == (True, False)        # qualquer ordem
    assert acha("ak47") == (True, False)              # sem hífen
    assert acha("AK-47 | Redline") == (True, False)   # copiado da Steam
    assert acha("snakebite case") == (False, True)    # caixa pelo nome da Steam
    assert acha("picada") == (False, True)
    assert acha("redline OR snakebite") == (True, True)
    assert acha("redline snakebite") == (False, False)


def test_busca_ignora_acento():
    from lodout.public_site import server
    assert server._busca_bate("Cápsula de Autógrafo", "capsula autografo")
    assert server._busca_bate("Caixa Revolução", "revolucao")
    assert not server._busca_bate("Caixa Revolução", "fratura")


def test_busca_em_portugues_acha_nome_que_ficou_em_ingles():
    from lodout.public_site import server
    nome = server._nome_para_busca(
        "Copenhagen 2024 Legends Sticker Capsule",
        "Copenhagen 2024 Legends Sticker Capsule")
    assert server._busca_bate(nome, "capsula copenhagen")
    assert server._busca_bate(nome, "adesivo legends")
    assert not server._busca_bate(nome, "faca")


def test_filtros_como_os_do_mercado_da_steam(client, monkeypatch, tmp_path):
    # 2026-11-14: Exterior, Raridade e Versão no "Mais filtros".
    base = {"score": 70, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Redline (Field-Tested)", "name_color": "8847ff"},
        {**base, "name": "StatTrak™ AK-47 | Redline (Minimal Wear)", "name_color": "8847ff"},
        {**base, "name": "Souvenir AWP | Dragon Lore (Factory New)", "name_color": "eb4b4b"},
        {**base, "name": "Snakebite Case"},
    ])

    def nomes(**params):
        body = client.get("/catalogo", query_string=params).data.decode("utf-8")
        return {n for n in ("Redline (Testada em Campo)", "Redline (Pouco Usada)",
                            "Dragon Lore", "Ataque Ofídico") if n in body}

    assert nomes(exterior="ft") == {"Redline (Testada em Campo)"}
    assert nomes(versao="stattrak") == {"Redline (Pouco Usada)"}
    assert nomes(versao="souvenir") == {"Dragon Lore"}
    assert nomes(raridade="covert") == {"Dragon Lore"}
    assert nomes(raridade="restricted", versao="normal") == {"Redline (Testada em Campo)"}
    # Valor inválido na URL é ignorado: o filtro não esconde nada. Ordenando
    # por preço, as 4 variantes aparecem; no ranking por nota, as duas
    # Redline (mesmo skin) dividem UMA vaga desde 01/12 (dedup por skin).
    assert len(nomes(exterior="xyz")) == 3
    assert len(nomes(exterior="xyz", ordenar="preco")) == 4

    body = client.get("/catalogo?exterior=ft&pagina=1").data.decode("utf-8")
    # Filtro aplicado aparece em "Filtrando por" e abre o "Mais filtros".
    assert 'data-filtro="exterior"' in body
    assert "Exterior: Testada em Campo" in body
    assert '<details class="filtros-mais" open aria-expanded="true">' in body
    # Os links da página (paginação, ordem, abas) mantêm o filtro.
    assert "exterior=ft" in body.split('class="abas-categoria"', 1)[1]


def test_filtro_de_versao_so_aparece_com_stattrak_ou_souvenir(
        client, monkeypatch, tmp_path):
    base = {"score": 70, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Redline (Field-Tested)"}])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'name="versao"' not in body
    assert 'name="exterior"' in body


def test_filtro_de_versao_aparece_quando_ha_stattrak(
        client, monkeypatch, tmp_path):
    base = {"score": 70, "price": 10.0, "case_label": "",
            "pump_risk": {"level": "low"}, "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "StatTrak™ AK-47 | Redline (Field-Tested)"}])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'name="versao"' in body


def test_item_mostra_preco_para_revender_sem_prejuizo(client, monkeypatch, tmp_path):
    # 2026-11-15: quem entra compra pensando em revender; a Steam fica com
    # ~15% da venda. R$ 100,00 hoje -> precisa vender por R$ 115,00.
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    # 21/11: a conta fica no simulador ("Venda mínima").
    assert "Venda mínima" in body
    assert "R$ 115,00" in body
    # 28/11: "Taxa da Steam" leva ao Glossário.
    assert '<a href="/glossario#termo-taxa">Taxa da Steam</a> de 15% incluída' in body
    assert "Para vender sem prejuízo, já com a taxa" in body


def test_item_avisa_o_prazo_da_steam_para_revender(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert "Revenda não é imediata" in body
    assert "help.steampowered.com" in body


def test_privacidade_diz_o_que_o_site_faz_de_verdade(client):
    """Revisão de 16/11: a página dizia que o Lodout nunca lia o inventário
    (lê o inventário público desde 15/11) e não falava do login de 30 dias
    nem do webhook do Discord guardado."""
    corpo = client.get("/privacidade").data.decode("utf-8")
    assert "nunca acessa seu inventário" not in corpo
    assert "<strong>inventário público</strong>" in corpo
    assert "por até 30 dias" in corpo
    assert "webhook do Discord" in corpo
    faq = client.get("/faq").data.decode("utf-8")
    assert "O Lodout vê o meu inventário da Steam?" in faq


def test_pagina_de_erro_sem_jargao_e_com_tentar_de_novo(monkeypatch, tmp_path):
    """Revisão de 16/11: a página de erro dizia "Voltar pro dashboard" e
    "Erro interno do servidor", sem a ação mais útil (tentar de novo)."""
    from lodout import portfolio
    from lodout.public_site.server import create_app
    app = create_app()
    app.config["PROPAGATE_EXCEPTIONS"] = False
    c = app.test_client()
    with c.session_transaction() as s:
        s["steamid"] = "76561198000000000"
    monkeypatch.setattr(portfolio, "evaluate_portfolio", lambda *a, **k: 1 / 0)
    r = c.get("/conta")
    corpo = r.data.decode("utf-8")
    assert r.status_code == 500
    assert 'href="/conta">Tentar de novo</a>' in corpo
    assert "dashboard" not in corpo and "Erro interno do servidor" not in corpo



def test_item_home_mostram_comprar_por_encomenda(client, monkeypatch, tmp_path):
    """Pedido 16/11: até quanto encomendar para lucrar 20% revendendo pelo
    preço de hoje (R$ 100 -> R$ 72,46) e a maior encomenda da Steam."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 70, "price": 100.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
         "encomenda": {"maior": 75.5, "pedidos": 1234}},
    ])
    monkeypatch.setattr("lodout.public_site.server.encomenda.precos_recentes",
                        lambda nome, *a: [100.0] * 30)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    # 21/11: encomenda e simulação num bloco só (página enxuta), com a
    # mesma sugestão do Ranking, copiável (28/12: pelo histórico).
    assert "Simular compra" in body
    assert 'data-copiar-preco="82,80"' in body and 'value="82,80"' in body
    assert '<a href="/glossario#termo-encomenda">Encomenda sugerida</a>' in body
    # 28/11: rótulos da ficha levam ao Glossário.
    for termo in ("termo-risco", "termo-caixa-descontinuada"):
        assert f'class="card-label-termo" href="/glossario#{termo}"' in body
    assert "copiar_preco.js" in body and "data-copiado" in body
    # Página inicial: encomenda removida dos cartões para manter alinhamento limpo da vitrine
    home = client.get("/").data.decode("utf-8")
    assert "Encomendar por" not in home


def test_icones_pequenos_nao_baixam_a_versao_grande():
    """Revisão 17/11 (Lighthouse): ícone mostrado com até 56 px não baixa
    a versão de 384 px -- a de 192 já é nítida até em tela de densidade 3,
    e a de 384 pesava o dobro à toa no celular. Desde 28/11 o quadro de
    40 px usa a miniatura de 96 (`icone_mini`) e só a tela 3x pede a de 192."""
    import re
    from pathlib import Path
    pasta = Path(__file__).resolve().parents[1] / "lodout" / "public_site" / "templates"
    for arq in pasta.glob("*.html"):
        for tag in re.findall(r"<img [^>]*>", arq.read_text(encoding="utf-8")):
            w = re.search(r'width="(\d+)"', tag)
            if w and int(w.group(1)) <= 56 and "/icone/" not in tag and "icon_url" in tag:
                assert "icon_url_2x" not in tag and "384" not in tag, f"{arq.name}: {tag[:90]}"
                if w.group(1) == "40":
                    assert "|icone_mini" in tag, f"{arq.name}: {tag[:90]}"


def test_desde_txt_diz_ontem_ou_a_data():
    """Revisão 17/11: "desde o ranking salvo há 1 dia" virou "desde ontem"."""
    import time

    from lodout.public_site import fmt, server
    agora = time.time()
    assert server._desde_txt(agora - 86400) == "desde ontem"
    tres = agora - 3 * 86400
    assert server._desde_txt(tres) == "desde " + fmt.dia_mes_br(tres)


def test_home_mostra_a_tese_do_site(client):
    """Revisão 17/11: o <h1> era oculto e o celular não dizia o que é o site.
    08/12 (pedido do usuário, "o atrativo do site"): o título fala de quem
    vai comprar; "Counter-Strike 2" não quebra no hífen."""
    body = client.get("/").data.decode("utf-8")
    assert ('<h1 class="home-tese-titulo">Antes de comprar uma skin de '
            '<span class="sem-quebra">Counter-Strike 2</span>, entenda '
            '<span class="titulo-destaque">o preço dela</span></h1>') in body
    # 13/12 (identidade, maquete do usuário): "o preço dela" em dourado;
    # o texto do título não muda.
    # 11/12 (pedido do usuário): a promessa troca "e o motivo de cada nota"
    # por "o porquê da nota"; segue o link para o Método.
    assert "histórico e o porquê" in body and 'href="/metodo"' in body


def test_pessoas_no_site_agora(client):
    """Pedido 17/11: o rodapé mostra quantas abas deram sinal nos últimos
    3 minutos; só código aleatório + hora, apagados em 10 minutos."""
    import time

    from lodout.public_site import online, rate_limit
    rate_limit._hits.clear()
    body = client.get("/").data.decode("utf-8")
    assert "online.js" in body
    assert "data-online-n" not in body
    a, b = "a" * 32, "b" * 32
    r = client.post("/api/online", json={"id": a})
    assert r.status_code == 200 and r.get_json() == {"agora": 1}
    assert client.post("/api/online", json={"id": a}).get_json() == {"agora": 1}
    assert client.post("/api/online", json={"id": b}).get_json() == {"agora": 2}
    # Número fica visível apenas no /admin, não no rodapé público.
    rodape = client.get("/").data.decode("utf-8")
    assert "data-online-n" not in rodape
    # Código inválido não grava; sinal velho deixa de contar e some.
    assert client.post("/api/online", json={"id": "<script>"}).status_code == 400
    assert client.post("/api/online", data="x").status_code == 400
    agora = time.time()
    assert online.contar(agora + online.JANELA_S + 1) == 0
    online.marcar("c" * 32, agora + online.GUARDA_S + 1)
    assert online.contar(agora + online.GUARDA_S + 1) == 1
    # Sem cookie de sessão na resposta.
    assert "Set-Cookie" not in client.post("/api/online", json={"id": a}).headers


def test_pessoas_no_site_agora_tem_limite_por_ip(client):
    from lodout.public_site import rate_limit
    rate_limit._hits.clear()
    codigos = [f"{i:032x}" for i in range(rate_limit.ONLINE_MAX_HITS + 3)]
    status = [client.post("/api/online", json={"id": c}).status_code for c in codigos]
    assert status.count(429) == 3
    rate_limit._hits.clear()


def test_icone_da_aba_e_a_caixa_recortada(client):
    """30/12 (pedido do usuário): 16/24/32/48 px trazem a caixa, sem quadrado em
    volta e no maior tamanho que cabe, para se reconhecer mesmo pequena.
    31/12 (pedido do usuário): de frente; encosta nos dois lados e quase em cima e embaixo.
    Vale também no favicon.ico."""
    import io

    from PIL import Image
    body = client.get("/faq").data.decode("utf-8")
    for lado in (16, 24, 32, 48):
        assert f'rel="icon" type="image/png" sizes="{lado}x{lado}"' in body
    assert 'rel="icon" href="/static/favicon.svg' not in body
    for lado in (16, 24, 32, 48):
        img = Image.open(io.BytesIO(client.get(f"/static/favicon-{lado}.png").data)).convert("RGBA")
        assert img.size == (lado, lado)
        x0, y0, x1, y1 = img.getchannel("A").getbbox()
        assert (x0, x1) == (0, lado) and y1 - y0 >= lado * 0.93 and abs(y0 - (lado - y1)) <= lado // 16
        # (02/01/2027: a folga do alto é 1 ponto da grade de 16, na proporção de cada tamanho)
        # 31/12 (pedido do usuário: "a caixa mais gordinha"): o corpo vai até a borda, então
        # só os cantos de cima (o tampo afina para trás) ficam vazios; antes, os de baixo também.
        assert img.getpixel((0, 0))[3] < 128 and img.getpixel((lado - 1, 0))[3] < 128
        amarelo, preto = _pontos_da_caixa(img)
        assert len(amarelo) >= lado * lado * 0.4
        assert len(preto) >= lado * lado * (0.02 if lado == 16 else 0.08)
        # 31/12 (pedido do usuário: "a melhor qualidade possível"): as laterais do
        # corpo caem em pixel inteiro, sem coluna pela metade.
        meio = [img.getpixel((x, lado * 3 // 4))[3] for x in range(lado // 4, lado)]
        assert set(meio) == {255}
    ico = Image.open(io.BytesIO(client.get("/favicon.ico").data))
    assert {(16, 16), (24, 24), (32, 32), (48, 48)} <= ico.info["sizes"]


def test_historico_da_nota_compacta_e_apaga_o_velho():
    """notas_historico (17/11): 35 dias completos; mais velho, 1 foto por
    dia; mais de 400 dias, apagado."""
    from lodout.public_site import notas_historico as nh
    agora = time.time()
    for d in (500, 100, 50, 10, 0):
        for h in (1, 7, 13, 19):
            ts = agora - d * 86400 - h * 3600
            nh.gravar_snapshot({"ts": ts, "items": [{"name": "A", "score": 50 + h, "position": 1}]},
                               agora=agora)
    pontos = nh.serie("A", 600, agora=agora)
    assert all(agora - p["ts"] < 401 * 86400 for p in pontos)   # >400 dias: apagado
    # Mais velho que 35 dias: no máximo 1 foto por dia do calendário (Brasília).
    velhos = [p for p in pontos if agora - p["ts"] > 36 * 86400]
    dias_cal = [int((p["ts"] - 3 * 3600) // 86400) for p in velhos]
    assert len(dias_cal) == len(set(dias_cal)) and len(velhos) >= 2
    recentes = [p for p in pontos if agora - p["ts"] < 11 * 86400]
    assert len(recentes) == 8                                     # recentes: todas
    # A comparação do Ranking acha a foto de 100 dias atrás.
    assert nh.snapshot_ate(agora - 99 * 86400)["items"][0]["name"] == "A"


def test_menu_do_topo_marca_a_pagina_atual(client):
    """Pedido 17/11: no computador, o menu do topo mostra em qual página
    a pessoa está (o celular já marcava na barra de baixo). Desde 23/11
    (pedido do usuário) só com o texto aceso, sem o traço laranja."""
    body = client.get("/ranking").data.decode("utf-8")
    nav = body.split('class="nav-principal"', 1)[1].split("</nav>", 1)[0]
    assert '<a href="/ranking" aria-current="page">Ranking</a>' in nav
    assert nav.count('aria-current="page"') == 1
    from pathlib import Path
    css = css_contract_text(Path(__file__).resolve().parents[1] / "lodout"
                            / "public_site" / "static" / "style.css")
    bloco = css[css.index('.nav-principal a[aria-current="page"] {'):]
    bloco = bloco[:bloco.index("}")]
    assert "color: var(--chrome-texto-forte)" in bloco and "text-shadow" in bloco
    assert '.nav-principal a[aria-current="page"]::after' not in css


def test_api_sugestoes_spotlight_retorna_metadados(client, monkeypatch, tmp_path):
    """Garante que a busca spotlight (/api/sugestoes) devolve metadados
    enriquecidos (preço formatado, score, ícone e raridade_classe)."""
    resultados = [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 88, "price": 85.5,
         "icon": "hash123", "name_color": "eb4b4b", "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ]
    _salva_scan(tmp_path, monkeypatch, resultados)
    resp = client.get("/api/sugestoes?q=redline")
    assert resp.status_code == 200
    dados = resp.json
    assert len(dados) == 1
    it = dados[0]
    assert it["nome"] == "AK-47 | Redline (Field-Tested)"
    assert it["score"] == 88
    assert it["preco_fmt"] == "R$ 85,50"
    assert it["raridade_classe"] == "raridade-covert"
    assert "/icone/hash123.webp" in it["icon_url"]
    assert it["url"] == "/item/AK-47%20%7C%20Redline%20(Field-Tested)"



def test_popover_fecha_com_esc_em_todas_as_paginas_que_o_usam(client):
    """O balão "Cores da borda" do Ranking não fechava com Esc: o Ranking
    não carrega o app.js (revisão 20/11). O fechamento mora no popover.js,
    carregado por toda página que tem o balão."""
    import re as _re
    js = client.get("/static/popover.js").data.decode("utf-8")
    # O seletor pode ter mais classes, mas deve incluir ambos
    assert '.menu-acoes-item[open]' in js
    assert '.popover-legenda[open]' in js
    assert '"Escape"' in js
    for url in ("/", "/ranking"):
        body = client.get(url).data.decode("utf-8")
        if 'class="popover-legenda"' in body or "menu-acoes-item" in body:
            assert _re.search(r'src="/static/popover\.js\?v=', body), url


def test_janela_vendi_fala_em_venda_nao_em_anuncio():
    from pathlib import Path as _P
    js = (_P(server.__file__).parent / "static" / "conta.js").read_text(encoding="utf-8")
    bloco = js.split("data-janela-vendi-dica", 1)[1].split("custoVendi", 1)[0]
    assert "Corrija se anunciou" not in bloco
    assert "Corrija se vendeu por outro valor." in bloco


def test_css_e_js_saem_sem_comentarios_com_cache_e_etag(client):
    """Em produção a pasta do código é montada por cima da imagem, então a
    minificação do build não chegava ao visitante (revisão 20/11: 362 KB de
    CSS, 60 KB disso comentário). O site entrega a versão compactada, idêntica
    à do scripts/minify_static.py, para CSS e todos os JS do site."""
    import importlib.util
    from pathlib import Path as _P
    from lodout.public_site import estaticos_minificados

    pasta = _P(server.__file__).parent / "static"
    for nome in estaticos_minificados.ARQUIVOS:
        fonte = (pasta / nome).read_text(encoding="utf-8")
        resp = client.get(f"/static/{nome}?v=teste")
        assert resp.status_code == 200
        corpo = resp.data.decode("utf-8")
        assert "/*" not in corpo
        assert len(corpo) <= len(fonte)
        assert "max-age=31536000" in resp.headers["Cache-Control"]
        assert "immutable" in resp.headers["Cache-Control"]
        etag = resp.headers["ETag"]
        r304 = client.get(f"/static/{nome}?v=teste", headers={"If-None-Match": etag})
        assert r304.status_code == 304
        # Sem ?v=, não marca immutable.
        r_sem_v = client.get(f"/static/{nome}")
        assert "immutable" not in r_sem_v.headers["Cache-Control"]

    # Runtime e scripts/minify_static.py precisam gerar exatamente a mesma saída.
    spec = importlib.util.spec_from_file_location(
        "minify_static", _P(__file__).resolve().parents[1] / "scripts" / "minify_static.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    css = client.get("/static/style.css").data.decode("utf-8")
    assert css == mod.minify_css((pasta / "style.css").read_text(encoding="utf-8"))
    assert "@media (prefers-reduced-motion:reduce)" in css
    assert css.count("{") == css.count("}")
    # arquivos que não estão na lista seguem o caminho normal do Flask
    assert client.get("/static/manifest.json").status_code == 200


def test_sw_js_so_cacheia_200_mesma_origem_e_limpa_versoes_antigas(client):
    corpo = client.get("/sw.js").data.decode("utf-8")
    assert 'event.request.method !== "GET"' in corpo
    assert "url.origin !== self.location.origin" in corpo
    assert 'resp.status === 200 && resp.type === "basic"' in corpo
    assert "cache.delete(req)" in corpo


def test_previa_de_compartilhamento_usa_a_logomarca():
    """A imagem do WhatsApp/Discord usa a marca oficial "Etiqueta" (05/12:
    etiqueta branca chanfrada, sem TM) sobre o fundo do site, e o
    og-image.png publicado está em dia com o og_cards."""
    import io as _io
    from pathlib import Path as _P
    from PIL import Image as _Img, ImageChops as _Ch
    from lodout.public_site import og_cards
    assert og_cards._LOGO.name == "logo-escura-og.png"
    assert og_cards._LOGO.exists() and og_cards._SIMBOLO.exists()
    novo = _Img.open(_io.BytesIO(og_cards.cartao_padrao())).convert("RGB")
    publicado = _Img.open(_P(og_cards.__file__).parent / "static" / "og-image.png").convert("RGB")
    diff_marca = _Ch.difference(
        novo.crop((100, 100, 610, 320)),
        publicado.crop((100, 100, 610, 320)),
    )
    assert diff_marca.getbbox() is None
    # Fundo do tema Cobalto & Grafite (#0B0E14) em toda a faixa de cima.
    assert novo.getpixel((0, 0)) == (11, 14, 20)
    assert all(novo.getpixel((x, 4)) == (11, 14, 20)
               for x in range(0, og_cards.LARGURA, 25))
    # 02/01/2027 (pedido do usuário): nome em 3D, amarelo, com o infinito preto.
    marca = novo.crop((100, 100, 610, 320))
    pretos = sum(1 for x in range(marca.width) for y in range(marca.height)
                 if (lambda px: max(px) < 45 and abs(px[0] - px[2]) < 6 and px[0] > 25)(marca.getpixel((x, y))))
    laranjas = sum(1 for x in range(marca.width) for y in range(marca.height)
                   if (lambda px: px[0] > 200 and px[1] < 120 and px[2] < 60)(marca.getpixel((x, y))))
    dourados = sum(1 for x in range(marca.width) for y in range(marca.height)
                   if (lambda px: px[0] > 200 and px[1] > 150 and px[2] < 60)(marca.getpixel((x, y))))
    assert pretos > 1500
    assert dourados > 6000
    assert laranjas == 0

def test_queda_recente_usa_virgula_e_sinal_de_menos():
    """Variação percentual usa vírgula e sinal no index (revisão 20/11)."""
    from pathlib import Path as _P
    # 31/12: a home usa a mesma macro do Ranking e de Caixas.
    pasta = _P(server.__file__).parent / "templates"
    assert "{{ variacao(c.var_7d, 7) }}" in (pasta / "index.html").read_text(encoding="utf-8")
    t = (pasta / "partials" / "_variacao.html").read_text(encoding="utf-8")
    assert 'replace(".", ",")' in t and "var-seta" in t


def test_nome_do_jogo_por_extenso(client):
    """No texto do site, "Counter-Strike 2" por extenso, nunca a sigla
    (pedido do usuário, 20/11). Desde 01/01/2027, com o ok dele, a sigla vale
    só no <head> (título e descrição do Google); na página segue por extenso."""
    import re as _re
    for url in ("/", "/ranking", "/metodo", "/faq", "/glossario", "/sobre", "/onde-vender-skins",
                "/onde-comprar-skins", "/lojas/dashskins", "/skins", "/skin/awp-dragon-lore",
                "/status", "/privacidade", "/como-usar"):
        body = client.get(url).data.decode("utf-8")
        visivel = _re.sub(r"<head>.*?</head>|<script.*?</script>|<!--.*?-->", "", body, flags=_re.S)
        assert not _re.search(r"(?<![\w:])CS2\b", visivel), url


def test_index_destaque_do_dia_sem_termometro(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "home-abertura-enxuta" in body
    assert "Termômetro do Mercado" not in body
    assert 'class="guia-nota"' not in body
    assert 'class="market-pulse-grid"' not in body
    assert 'id="campo-busca"' not in body


def test_item_detail_transparencia_sem_fila(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert "Sem encomendas deste item na última coleta" in body
    assert "Copiar oferta" in body


def test_ranking_descricao_dinamica_e_sem_aviso_orfao_no_rodape(client, monkeypatch):
    agora = time.time()
    snaps = [{"ts": agora - h * 3600, "items": [{"name": "Sempre", "score": 80, "position": 1}]}
             for h in range(48, -1, -6)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    assert "Itens mais frequentes no Top 20 no período." in body
    assert "<p>Nota alta não garante lucro.</p>" not in body


def test_index_modo_lista_link_vai_para_pagina_do_item(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert '<a class="link-item" href="/item/AK-47%20%7C%20Redline%20(Field-Tested)" translate="no">AK-47 | Redline (Testada em Campo)</a>' in body


def test_api_sugestoes_entende_or_e_sinonimos_de_faca(client, monkeypatch, tmp_path):
    """Plano de aprimoramento da busca (#1 e #10): /api/sugestoes aceita OR
    no scan (como a home) e encontra Karambit, Bayonet e Hand Wraps por tipo."""
    base = {"price": 50.0, "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Redline (Field-Tested)", "score": 85},
        {**base, "name": "AWP | Asiimov (Field-Tested)", "score": 78},
        {**base, "name": "★ Karambit | Doppler (Factory New)", "score": 72},
        {**base, "name": "★ Bayonet | Fade (Factory New)", "score": 70},
        {**base, "name": "★ Hand Wraps | Cobalt Skull (Field-Tested)", "score": 68},
    ])

    nomes_or = [it["nome"] for it in client.get("/api/sugestoes?q=redline OR asiimov").json]
    assert set(nomes_or) == {
        "AK-47 | Redline (Field-Tested)",
        "AWP | Asiimov (Field-Tested)",
    }

    nomes_or_esp = [it["nome"] for it in client.get("/api/sugestoes?q=redline   OR   asiimov").json]
    assert set(nomes_or_esp) == set(nomes_or)

    assert [it["nome"] for it in client.get("/api/sugestoes?q=faca karambit").json] == [
        "★ Karambit | Doppler (Factory New)",
    ]
    assert [it["nome"] for it in client.get("/api/sugestoes?q=faca bayonet").json] == [
        "★ Bayonet | Fade (Factory New)",
    ]
    assert [it["nome"] for it in client.get("/api/sugestoes?q=luva hand wraps").json] == [
        "★ Hand Wraps | Cobalt Skull (Field-Tested)",
    ]
    # Consulta só com pontuação não devolve itens aleatórios.
    assert client.get("/api/sugestoes?q= | ").json == []


def test_api_sugestoes_mescla_fontes_dedupa_e_prioriza_exato_do_catalogo(
        client, monkeypatch, tmp_path):
    """Plano de aprimoramento da busca (#2 e #11): 10 itens com nota não
    escondem um nome exato do catálogo, duplicados somem e % não age como coringa."""
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 1.0)

    base = {"price": 20.0, "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
    scan_itens = [
        {**base, "name": f"Gamma 2 Case Variante {i}", "score": 80 + i}
        for i in range(10)
    ]
    scan_itens.append({**base, "name": "AK-47 | Redline (Field-Tested)", "score": 88})
    _salva_scan(tmp_path, monkeypatch, scan_itens)

    conn = catalogo.conectar()
    catalogo.gravar(conn, "Caixas e cápsulas", [
        {"hash_name": "Gamma Case", "price": 5.0, "listings": 5},
        {"hash_name": "AK-47 | Redline (Field-Tested)", "price": 20.0, "listings": 9999},
    ] + [
        {"hash_name": f"Gamma 2 Case Catalogo {i}", "price": 5.0, "listings": 5000 - i}
        for i in range(10)
    ])
    conn.close()

    dados = client.get("/api/sugestoes?q=Gamma Case").json
    assert len(dados) == 8
    assert dados[0]["nome"] == "Gamma Case"
    assert dados[0]["score"] is None

    # Deduplicação: item presente no scan e no catálogo aparece 1 vez e mantém a nota.
    dedup = client.get("/api/sugestoes?q=AK-47 | Redline (Field-Tested)").json
    assert [it["nome"] for it in dedup] == ["AK-47 | Redline (Field-Tested)"]
    assert dedup[0]["score"] == 88

    # Coringa LIKE escapado também na API de sugestões.
    assert client.get("/api/sugestoes?q=ak%25").json == []


def test_home_busca_ordena_catalogo_por_relevancia(client, monkeypatch, tmp_path):
    """Continuação do item #2 do plano: na home, o bloco do catálogo (itens
    "sem nota ainda") também começa pelo nome exato, não pelos mais anunciados.

    Em 27/11 a ordem por relevância foi aplicada só nas sugestões; a busca da
    home continuava em `a_venda` (mais anúncios), o que escondia o nome exato
    que a pessoa digitou atrás de itens mais popularizados."""
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 1.0)

    base = {"price": 20.0, "case_label": "", "pump_risk": {"level": "low"},
            "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Slate (Field-Tested)", "score": 80},
    ])

    conn = catalogo.conectar()
    catalogo.gravar(conn, "Caixas e cápsulas", [
        {"hash_name": "Gamma Case", "price": 7.0, "listings": 5},
        {"hash_name": "Gamma Case Especial", "price": 6.0, "listings": 12},
        {"hash_name": "Gamma 2 Case", "price": 5.0, "listings": 5000},
    ])
    conn.close()

    body = client.get("/catalogo?q=gamma+case").data.decode("utf-8")
    nomes = re.findall(r'data-nome="([^"]+)"', body)
    # Exato, depois prefixo, e só então o mais anunciado.
    assert nomes[:3] == ["Gamma Case", "Gamma Case Especial", "Gamma 2 Case"]

    # A ordem que a pessoa escolheu (preço) continua mandando.
    body_preco = client.get("/catalogo?q=gamma+case&ordenar=preco").data.decode("utf-8")
    nomes_preco = re.findall(r'data-nome="([^"]+)"', body_preco)
    assert nomes_preco[:3] == ["Gamma 2 Case", "Gamma Case Especial", "Gamma Case"]


def test_top20_uma_vaga_por_skin(client, monkeypatch, tmp_path):
    """01/12, com o CSMarketAPI trazendo livro de ofertas para quase todos:
    4 desgastes da mesma AK não são 4 recomendações. No ranking por nota
    (vitrine, categoria e /api/recommendations) cada skin aparece UMA vez,
    na sua melhor variante -- sem mudar a nota de nenhuma. Com busca ou
    ordenando por preço, a pessoa está explorando variantes: todas ficam."""
    base = {"price": 20.0, "case_label": "", "pump_risk": {"level": "low"},
            "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Elite Build (Well-Worn)", "score": 95,
         "category": "Rifles"},
        {**base, "name": "AK-47 | Elite Build (Minimal Wear)", "score": 90,
         "category": "Rifles"},
        {**base, "name": "StatTrak™ AK-47 | Elite Build (Factory New)",
         "score": 85, "category": "Rifles"},
        {**base, "name": "M4A1-S | Night Terror (Field-Tested)", "score": 80,
         "category": "Rifles"},
        {**base, "name": "M4A1-S | Night Terror (Battle-Scarred)", "score": 75,
         "category": "Rifles"},
        {**base, "name": "M4A1-S | Decimator (Field-Tested)", "score": 70,
         "category": "Rifles"},
    ])

    def nomes(url):
        body = client.get(url).data.decode("utf-8")
        return re.findall(r'data-nome="([^"]+)"', body)

    esperado = ["AK-47 | Elite Build (Well-Worn)",
                "M4A1-S | Night Terror (Field-Tested)",
                "M4A1-S | Decimator (Field-Tested)"]
    assert nomes("/catalogo") == esperado
    assert nomes("/catalogo?categoria=Rifles") == esperado
    # StatTrak e o 2º desgaste de cada skin não repetem vaga na vitrine.
    assert len(nomes("/catalogo")) == 3
    dados = client.get("/api/recommendations").json["candidatos"]
    assert [c["name"] for c in dados] == esperado
    # Exploração continua mostrando todas as variantes.
    assert len([n for n in nomes("/catalogo?q=Elite+Build") if "Elite Build" in n]) == 3
    assert len([n for n in nomes("/catalogo?ordenar=preco") if "Elite Build" in n]) == 3


def test_catalogo_mostra_a_data_real_do_preco(client, monkeypatch, tmp_path):
    """01/12: só ~47% do catálogo recebe preço diário (Skinstrack); o resto
    está parado desde 23-27/11. Antes, TODO cartão dizia "Preço do dia".
    Agora o fresco diz "Preço do dia" e o parado mostra a idade real."""
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "CAMBIO_FIXO", 1.0)
    base = {"price": 20.0, "case_label": "", "pump_risk": {"level": "low"},
            "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "AK-47 | Slate (Field-Tested)", "score": 80},
    ])
    agora = time.time()
    conn = catalogo.conectar()
    catalogo.gravar(conn, "Caixas e cápsulas", [
        {"hash_name": "Gamma Case", "price": 7.0, "listings": 5},
    ], agora=agora - 5 * 86400)
    catalogo.gravar(conn, "Caixas e cápsulas", [
        {"hash_name": "Gamma 2 Case", "price": 5.0, "listings": 8},
    ], agora=agora)
    conn.close()

    body = client.get("/catalogo?q=gamma&ver=lista").data.decode("utf-8")
    assert "Preço do dia" in body
    assert "Preço atualizado há 5 dias" in body
    cartao_velho = body.split('data-nome="Gamma Case"', 1)[1].split("</li>", 1)[0]
    assert "Preço do dia" not in cartao_velho
    assert "Preço atualizado há 5 dias" in cartao_velho
    lista = client.get("/catalogo?q=gamma&ver=lista").data.decode("utf-8")
    assert "Preço atualizado há 5 dias" in lista
    assert "Preço parado há mais de 30 dias fica de fora" in lista


def test_cobertura_coleta_resume_itens_e_creditos(monkeypatch):
    """Painel de cobertura (01/12): quantos vieram com preço novo, quantos
    ficaram de fora e se o plano grátis aguenta o ritmo -- sem SSH."""
    from lodout import fonte_csmarket
    monkeypatch.setattr(fonte_csmarket, "_ler_estado", lambda: {
        "ultimo_ciclo": {"listagens": 281, "historicos": 40, "erros": 6}})
    c = server._cobertura_coleta({
        "alvos": 288, "itens": 274, "mantidos": 8, "falhas": ["x"] * 14})
    assert c["cobertura_pct"] == 95.1
    assert c["itens_com_dado_novo"] == 274 and c["alvos"] == 288
    assert c["mantidos_do_ciclo_anterior"] == 8 and c["falhas"] == 14
    assert c["creditos_ultimo_ciclo"] == 321
    assert c["creditos_estimados_mes"] == 321 * 30
    assert c["plano_creditos_mes"] == 20000
    assert c["abaixo_de_97_pct"] is True
    assert c["estimativa_acima_do_plano"] is False
    assert server._cobertura_coleta(None) == {}


def test_health_expoe_cobertura_da_coleta(client, monkeypatch):
    assert "cobertura" in _saude_admin(client, monkeypatch)


def test_candidatos_filtrados_formatar_false_e_enriquecer_formatacao():
    from lodout.public_site import server

    scan = {"results": [
        {
            "name": "AK-47 | Redline (Field-Tested)",
            "score": 82,
            "price": 120.5,
            "category": "Rifles",
            "case_label": "aposentada em 10/01/2020",
            "pump_risk": {"level": "low"},
            "data_quality": {"level": "high", "n": 90, "age_days": 0.5},
            "breakdown": [{"label": "Spread", "delta": 20}],
        },
        {
            "name": "Item Risco Alto",
            "score": 95,
            "price": 50.0,
            "category": "Rifles",
            "pump_risk": {"level": "high"},
            "breakdown": [],
        },
    ]}
    cru = server._candidatos_filtrados(
        scan, com_historico=False, com_icone=False, formatar=False)
    assert [c["name"] for c in cru] == ["AK-47 | Redline (Field-Tested)"]
    assert "price_fmt" not in cru[0]
    assert "market_url" not in cru[0]

    server._enriquecer_formatacao(cru)
    completo = server._candidatos_filtrados(
        scan, com_historico=False, com_icone=False, formatar=True)
    assert cru == completo


def test_candidato_por_nome_respeita_risco_alto_e_formata_item():
    from lodout.public_site import server

    scan = {"results": [
        {
            "name": "AK-47 | Slate (Field-Tested)",
            "score": 74,
            "price": 18.0,
            "category": "Rifles",
            "pump_risk": {"level": "low"},
            "breakdown": [{"label": "Liquidez", "delta": 15}],
        },
        {
            "name": "Skin Pump (Factory New)",
            "score": 99,
            "price": 300.0,
            "category": "Rifles",
            "pump_risk": {"level": "high"},
            "breakdown": [],
        },
    ]}
    item = server._candidato_por_nome(scan, "AK-47 | Slate (Field-Tested)")
    assert item is not None
    assert item["price_fmt"] == "R$ 18,00"
    assert item["reasons"] == ["Liquidez"]
    assert "market_url" in item
    # Item com risco alto continua bloqueado, exatamente como em buy_candidates.
    assert server._candidato_por_nome(scan, "Skin Pump (Factory New)") is None
    assert server._candidato_por_nome(scan, "Inexistente") is None
    assert server._candidato_por_nome(None, "AK-47 | Slate (Field-Tested)") is None


def test_compilar_busca_e_busca_bate_compilada_cobrem_or_e_pontuacao():
    from lodout.public_site import server

    assert server._compilar_busca(None) is None
    assert server._compilar_busca("   ") is None
    assert server._compilar_busca("---") is None
    assert server._busca_bate_compilada("qualquer coisa", None) is True

    grupos_pontuacao = server._compilar_busca("!!!")
    assert grupos_pontuacao is not None
    assert server._busca_bate_compilada("ak47 redline", grupos_pontuacao) is False

    grupos_or = server._compilar_busca("redline OR cápsula")
    assert server._busca_bate_compilada("ak47 | redline", grupos_or) is True
    assert server._busca_bate_compilada("capsula legends", grupos_or) is True
    assert server._busca_bate_compilada("awp asiimov", grupos_or) is False


def test_busca_topo_carregado_em_todas_as_paginas_com_cabecalho(client):
    """O atalho da busca (Ctrl+K) funciona em todo o site. Desde 30/12 (pedido
    do usuário) o botão de buscar fica no Catálogo, e não mais no topo."""
    import re as _re
    for rota in ("/", "/ranking", "/metodo", "/faq", "/status", "/como-usar",
                 "/changelog", "/glossario", "/novidades", "/privacidade",
                 "/sobre", "/api", "/pagina-inexistente-404"):
        body = client.get(rota).data.decode("utf-8")
        assert "gatilho-spotlight" not in body, rota
        assert "gatilho-filtros-topo" not in body, rota
        assert _re.search(r'src="/static/busca_topo\.js\?v=', body), rota
        assert 'role="combobox"' in body, rota

    js = client.get("/static/busca_topo.js").data.decode("utf-8")
    assert "AbortController" in js
    assert "res.status === 429" in js
    assert '"nota-alta"' in js and '"nota-media"' in js and '"nota-baixa"' in js
    assert "aria-activedescendant" in js and "aria-selected" in js


def test_app_js_atalhos_respeitam_modificadores_e_sem_style_inline(client):
    js = client.get("/static/app.js").data.decode("utf-8")
    assert "if (e.ctrlKey || e.metaKey || e.altKey) return;" in js
    assert 'window.addEventListener("pageshow"' in js
    assert 'style="' not in js
    assert "campo-busca" not in js
    assert "link-secundario" not in js





# ── Auditoria 2 (28/11) ─────────────────────────────────────────────

def test_paginas_publicas_tem_previa_de_compartilhamento(client):
    """Ranking, Método, FAQ etc. não tinham og:title/og:description: ao
    compartilhar no WhatsApp, a prévia vinha sem título próprio."""
    import re
    for caminho in ("/ranking", "/metodo", "/faq", "/glossario", "/status",
                    "/changelog", "/como-usar", "/api", "/sobre",
                    "/novidades", "/privacidade"):
        body = client.get(caminho).data.decode("utf-8")
        titulo = re.search(r"<title>([^<]*)</title>", body).group(1)
        assert f'<meta property="og:title" content="{titulo}">' in body, caminho
        assert '<meta property="og:description" content="' in body, caminho
        assert '<meta name="twitter:title" content="' in body, caminho
        assert body.count('property="og:image"') == 1, caminho


def test_json_ld_do_item_e_valido_e_aponta_para_a_steam(
        client, monkeypatch, tmp_path):
    """O "&" do endereço da imagem saía como "&amp;" dentro do JSON, e a
    oferta apontava para o Lodout, que não vende nada (28/11)."""
    import json
    import re
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 85, "price": 50.0,
         "icon": "skin-icon-hash", "case_label": "", "category": "Rifles",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    blocos = [json.loads(b) for b in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', body, re.S)]
    produto = next(b for b in blocos if b.get("@type") == "Product")
    assert "&amp;" not in produto["image"]
    oferta = produto["offers"]
    assert oferta["url"].startswith("https://steamcommunity.com/market/")
    assert "Steam" in oferta["seller"]["name"]


def test_links_da_steam_na_vitrine_dizem_qual_item(client, monkeypatch, tmp_path):
    """12 links "Steam" iguais na vitrine: o leitor de tela não sabia de
    qual item era cada um (28/11)."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 1.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo").data.decode("utf-8")
    assert 'class="cartao-item-mais-info"' in body
    assert 'href="/item/AK-47%20%7C%20Redline%20(Field-Tested)"' in body
    lista = client.get("/catalogo?ver=lista").data.decode("utf-8")
    assert 'aria-label="Ver na Steam: AK-47' in lista or "Ver na Steam" not in lista


def test_simulador_avisa_valor_invalido():
    """"abc" ou "0" deixavam na tela o resultado do valor anterior (28/11)."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "lodout" / "public_site"
          / "static" / "app.js").read_text(encoding="utf-8")
    assert '"Valor inválido"' in js
    assert 'setAttribute("aria-invalid"' in js
    assert "btnCopiarSimOferta.disabled = sim" in js


def test_filtros_do_topo_levam_o_foco_para_o_painel():
    """Abrir os filtros pelo topo rolava a página, mas o Tab seguia pelo
    topo (28/11): o foco agora entra no painel e volta ao fechar."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "lodout" / "public_site"
          / "static" / "busca_topo.js").read_text(encoding="utf-8")
    assert "primeiro.focus(" in js
    assert "function devolverFoco()" in js


def test_icone_de_96_sai_do_v4_em_disco_sem_rede(monkeypatch, tmp_path):
    """Miniatura para os quadros de 40px (28/11): reduz o v4 de 384 que já
    está em disco, sem ir ao CDN da Steam."""
    from io import BytesIO

    from PIL import Image
    monkeypatch.setattr(icon_cache, "_CACHE_DIR", tmp_path)
    buf = BytesIO()
    Image.new("RGBA", (384, 384), (200, 100, 50, 255)).save(buf, format="WEBP")
    icon_cache._caminho("abc123", 384).write_bytes(buf.getvalue())

    def _boom(*a, **kw):
        raise AssertionError("miniatura não pode ir à rede com o v4 em disco")

    import httpx
    monkeypatch.setattr(httpx, "get", _boom)
    dados = icon_cache.obter("abc123", 96)
    with Image.open(BytesIO(dados)) as im:
        assert im.size == (96, 96)
    assert icon_cache._caminho("abc123", 96).exists()


def test_filtro_icone_mini():
    from lodout.public_site.server import _icone_mini
    assert _icone_mini("/icone/abc.webp?v=3") == "/icone/abc.webp?v=3&tam=96"
    assert _icone_mini("/icone/abc.webp") == "/icone/abc.webp?tam=96"
    # Já com tamanho, de fora do site ou vazio: volta igual.
    assert _icone_mini("/icone/abc.webp?v=3&tam=384") == "/icone/abc.webp?v=3&tam=384"
    assert _icone_mini("https://community.steamstatic.com/x") == "https://community.steamstatic.com/x"
    assert _icone_mini(None) is None


def test_noticias_da_steam_separam_itens_colados():
    """Desde nov/2026 a Steam manda as notas com os itens colados e "\\"
    entre as seções (28/11)."""
    from lodout import steam_news
    bruto = ("\\CobblestoneFixed a spot where the bomb could be thrown out of "
             "reachFixed some bad wall bang locations\\Updated slow reload "
             "animation for the AWPOptimized ground burn decals")
    limpo = steam_news._texto_limpo(bruto)
    assert limpo == ("Cobblestone · Fixed a spot where the bomb could be thrown "
                     "out of reach · Fixed some bad wall bang locations · Updated "
                     "slow reload animation for the AWP · Optimized ground burn decals")
    # Idempotente, e não quebra nomes nem texto normal.
    assert steam_news._separar_itens(limpo) == limpo
    assert steam_news._separar_itens("Added CSPrecache.IsServerLoading") == \
        "Added CSPrecache.IsServerLoading"
    assert steam_news._separar_itens("Watch it on YouTube. Fixed bugs.") == \
        "Watch it on YouTube. Fixed bugs."


def test_noticias_gravadas_coladas_saem_separadas(monkeypatch, tmp_path):
    from lodout import steam_news
    from lodout._paths import atomic_write_text
    import json
    monkeypatch.setattr(steam_news, "_caminho", lambda: tmp_path / "n.json")
    atomic_write_text(tmp_path / "n.json", json.dumps({"itens": [
        {"titulo": "Counter-Strike 2 Update", "resumo": "\\InfernoFixed aFixed b",
         "url": None, "ts": 1.0}]}))
    assert steam_news.carregar_noticias()[0]["resumo"] == "Inferno · Fixed a · Fixed b"


def test_pagina_sem_internet_e_o_service_worker(client):
    """Auditoria 28/11: o app instalado, aberto sem internet, mostrava o
    erro do navegador. Agora mostra /offline, que não tem preço nem nota
    (o site continua sem guardar páginas com dados)."""
    resp = client.get("/offline")
    assert resp.status_code == 200
    corpo = resp.data.decode("utf-8")
    assert "Sem conexão com a internet" in corpo
    assert "R$" not in corpo and "noindex" in corpo
    sw = client.get("/sw.js").data.decode("utf-8")
    assert 'const OFFLINE = "/offline";' in sw
    assert 'event.request.mode === "navigate"' in sw
    assert "cache.add(OFFLINE)" in sw


def test_anuncios_da_valve_marcados_em_ingles():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "lodout" / "public_site"
            / "templates" / "novidades.html").read_text(encoding="utf-8")
    # Título da Valve marcado como inglês (o "Counter-Strike 2 Update"
    # genérico vai traduzido, sem a marca); o resumo, que só existe em
    # inglês, aparece só na página em inglês (18/12) e continua marcado.
    assert "{% set _lang_titulo = '' if n.titulo_traduzido else ' lang=\"en\"' %}" in html
    assert '<span{{ _lang_titulo|safe }}>{{ n.titulo }}</span>' in html
    assert '<p class="novidade-texto" lang="en">{{ n.resumo }}</p>' in html


def test_busca_com_erro_de_digitacao_sugere_e_a_rapida_corrige(
        client, monkeypatch, tmp_path):
    """Auditoria 29/11: "asimov" não achava nada (nem na busca rápida)."""
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "_vocabulario", lambda: frozenset())
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AWP | Asiimov (Field-Tested)", "score": 80, "price": 10.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    body = client.get("/catalogo?q=asimov").data.decode("utf-8")
    assert "Você quis dizer" in body and "q=asiimov" in body
    # A busca rápida já devolve o item da palavra corrigida.
    nomes = [i["nome"] for i in client.get("/api/sugestoes?q=asimov").get_json()]
    assert "AWP | Asiimov (Field-Tested)" in nomes
    # Sem nada parecido, sem sugestão.
    body = client.get("/catalogo?q=zzzzqq").data.decode("utf-8")
    assert "Você quis dizer" not in body


def test_sugerir_busca_nao_mexe_no_que_ja_existe(monkeypatch):
    from lodout.public_site import catalogo
    monkeypatch.setattr(catalogo, "_vocabulario",
                        lambda: frozenset({"asiimov", "redline", "luvas"}))
    assert catalogo.sugerir_busca("asimov") == "asiimov"
    assert catalogo.sugerir_busca("luvaz") == "luvas"
    assert catalogo.sugerir_busca("redlin") is None      # já casa por pedaço
    assert catalogo.sugerir_busca("ak47") is None        # curta/sem parecida
    assert catalogo.sugerir_busca("a or b") is None


_ITENS_ESTRANHOS = [
    {"name": "Nota Texto", "score": "abc", "price": 10.0},
    {"name": "Nota Nula", "score": None, "price": None},
    {"name": "Nota Negativa", "score": -40, "price": -5},
    {"name": "Nota Enorme", "score": 9999, "price": 1e12},
    {"name": "Sem Campos"},
    {"name": "★ Emoji 🔥 | Ünïcödé (Factory New)", "score": 50, "price": 1.0},
    {"name": "Barra / e % e # e ?", "score": 50, "price": 1.0},
    {"name": "x" * 400, "score": 50, "price": 1.0},
    {"name": "Risco Texto", "score": 70, "price": 2.0, "pump_risk": "high",
     "breakdown": "nada", "reasons": "texto"},
    {"name": "Breakdown Ruim", "score": 70, "price": 2.0,
     "breakdown": [{"factor": None}, "x", {"delta": "a"}], "reasons": [None, 3]},
    {"name": "Categoria Nula", "score": 70, "price": 2.0, "category": None,
     "case_label": None},
]


def test_paginas_aguentam_itens_com_dados_estranhos(client, monkeypatch, tmp_path):
    """Auditoria 29/11 (robustez): nota em texto, preço negativo, campos
    faltando, emoji e nomes enormes na coleta não derrubam nenhuma página
    nem aparecem como "None"/"nan" na tela."""
    import urllib.parse as up
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 10.0,
         "case_label": "", "pump_risk": {"level": "low"}, "breakdown": []},
        *_ITENS_ESTRANHOS])
    paginas = ["/", "/?ver=lista", "/?ordenar=preco", "/?q=a", "/ranking",
               "/status", "/comparar?nomes=Nota%20Texto,Nota%20Nula,Sem%20Campos",
               "/api/recommendations", "/api/sugestoes?q=no", "/feed.xml"]
    paginas += ["/item/" + up.quote(i["name"], safe="") for i in _ITENS_ESTRANHOS]
    for u in paginas:
        r = client.get(u)
        assert r.status_code < 500, u
        if "html" in (r.content_type or ""):
            corpo = r.data.decode("utf-8")
            assert ">None<" not in corpo and "R$ nan" not in corpo, u


def test_paginas_aguentam_coleta_corrompida(client, monkeypatch, tmp_path):
    p = tmp_path / "scanner_last.json"
    p.write_text("{isto não é json", encoding="utf-8")
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    for u in ("/", "/?ver=lista", "/ranking", "/status", "/item/Glove%20Case",
              "/api/recommendations", "/api/health"):
        assert client.get(u).status_code < 500, u


def test_sugestao_do_simulador_diz_a_idade_e_avisa_atraso(client, monkeypatch, tmp_path):
    """Auditoria 29/11: com a coleta 1 dia atrasada, a sugestão de
    encomenda e o "Copiar oferta" vinham sem dizer de quando eram."""
    import time as _t
    from lodout import prices
    resultados = [{"name": "AK-47 | Redline (Field-Tested)", "score": 80, "price": 100.0,
                   "case_label": "", "pump_risk": {"level": "low"}, "breakdown": [],
                   "encomenda": {"maior": 75.5, "pedidos": 1234}}]
    p = tmp_path / "scanner_last.json"
    velho = _t.time() - 30 * 3600
    scan_store.save_last_scan("Rifles", resultados, path=p, now=velho)
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: original(path=p))
    monkeypatch.setattr(scan_store, "ts_ultima_gravacao", lambda path=None: velho)
    monkeypatch.setattr("lodout.public_site.server.encomenda.precos_recentes",
                        lambda nome, *a: [100.0] * 30)
    body = client.get("/item/AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert "Encomenda sugerida</a>" in body
    assert "simulador-aviso-atraso" in body
    assert "A coleta está atrasada: confira a maior encomenda na Steam" in body
    comp = client.get("/comparar?nomes=AK-47 | Redline (Field-Tested)").data.decode("utf-8")
    assert "com os dados da última coleta (há 1 dia e 6 h)" in comp


def test_grafico_escapa_aspas_no_atributo():
    """Auditoria técnica 29/11: o rótulo ia para data-info="..." escapando
    só <, > e &; aspas podiam fechar o atributo."""
    from lodout.public_site import charts
    import inspect
    assert """_xml_escape(rotulo, {'"': '&quot;'})""" in inspect.getsource(charts)


def test_tamanho_no_painel_com_virgula():
    from lodout.public_site.server import _tamanho_fmt
    assert _tamanho_fmt(1258291) == "1,2 MB"
    assert _tamanho_fmt(340 * 1024) == "340,0 KB"
    assert _tamanho_fmt(500) == "500 B"


def test_ranking_com_top20_parado_data_a_comparacao(client, monkeypatch):
    """Crítica 29/11: com a coleta parada, o título dizia "desde ontem" e o
    texto "Top 20 de agora", comparando fotos de dois dias atrás."""
    h = 3600.0
    agora = time.time()
    snaps = [
        {"ts": agora - 74 * h, "items": [{"name": "X", "score": 70, "position": 1}]},
        {"ts": agora - 48 * h, "items": [{"name": "X", "score": 80, "position": 1}]},
    ]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    antes = server.fmt.dia_mes_br(agora - 74 * h)
    depois = server.fmt.dia_mes_br(agora - 48 * h)
    assert "O que mudou no Top 20 desde ontem" not in body
    assert f"O que mudou no Top 20 de {antes} para {depois}" in body
    assert "A coleta não atualizou o Top 20 depois disso." in body
    assert "Top 20 de agora" not in body


def test_ranking_mostra_o_valor_mesmo_com_a_fila_cheia(client, monkeypatch, tmp_path):
    """28/12 (pedido do usuário, com vídeo: "tá parecendo que não compensa
    encomendar nenhum item"): com a fila já no preço de hoje, a linha segue
    com o valor e o Copiar; o quanto já oferecem fica na explicação."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Fila Cheia", "score": 90, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": [],
         "encomenda": {"maior": 10.0, "pedidos": 5}},
    ])
    monkeypatch.setattr("lodout.public_site.server.encomenda.precos_recentes",
                        lambda nome, *a: [10.0] * 30)
    agora = time.time()
    snaps = [{"ts": agora - hh * 3600, "items": [{"name": "Fila Cheia", "score": 90, "position": 1}]}
             for hh in (12, 6, 0)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    linha = body.split(">Fila Cheia<", 1)[1].split("</tr>", 1)[0]
    assert 'data-copiar-preco="8,27"' in linha and "Não compensa" not in body
    # 31/12: o "já oferecem" fica na página do item, e não em cada linha.
    assert "Já oferecem" not in linha
    assert 'class="encomenda-steam"' in linha and "conferir na Steam" not in linha
    # O filtro "Só com encomenda" saiu: o endereço antigo abre a lista toda.
    antigo = client.get("/ranking?so_enc=1").data.decode("utf-8")
    assert ">Fila Cheia<" in antigo and "Só com encomenda" not in antigo


def test_item_por_que_mostra_a_conta_da_nota(client, monkeypatch, tmp_path):
    """Crítica 29/11: os fatores somavam +35 e a nota era 85, sem dizer de
    onde vinham os outros 50. O "Por quê" vira um extrato."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Conta Certa", "score": 85, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "spread", "delta": 25, "label": "Fácil de comprar e vender (+25)"},
                       {"factor": "trend", "delta": 15, "label": "Preço subindo (+15)"},
                       {"factor": "x", "delta": -5, "label": "Algo ruim (-5)"}]},
        {"name": "Passou Do Limite", "score": 100, "price": 10.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "spread", "delta": 25, "label": "A (+25)"},
                       {"factor": "book", "delta": 20, "label": "B (+20)"},
                       {"factor": "t", "delta": 15, "label": "C (+15)"}]},
    ])
    body = client.get("/item/Conta Certa").data.decode("utf-8")
    porque = body.split(">Por quê<", 1)[1].split("Como a nota é calculada", 1)[0]
    assert "Ponto de partida: todo item começa aqui" in porque
    assert "Fácil de comprar" in porque and "Nota de hoje" in porque
    assert porque.index("Ponto de partida") < porque.index("Nota de hoje")
    assert ">= 85<" in porque and "a soma dá" not in porque
    corte = client.get("/item/Passou Do Limite").data.decode("utf-8")
    assert "a soma dá 110, mas a nota para no limite" in corte and ">= 100<" in corte


def test_metodo_explica_o_ponto_de_partida(client):
    body = client.get("/metodo").data.decode("utf-8")
    # 30/11 (outra sessão): o exemplo virou um extrato visual como o do item.
    assert "Todo item começa em 50" in body and "Ponto de partida" in body


def test_comparar_diz_a_janela_da_variacao(client, monkeypatch, tmp_path):
    """Crítica 29/11: "Tendência: caiu" no Comparar contradizia "+15 Preço
    subindo nos últimos 7 dias" no item. A linha compara só as duas últimas
    coletas: o rótulo diz isso e mostra quanto."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item A", "score": 80, "price": 9.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
        {"name": "Item B", "score": 60, "price": 5.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    hist = {"Item A": [{"price": 10.0, "ts": 1}, {"price": 9.0, "ts": 2}], "Item B": []}
    monkeypatch.setattr(server.signals, "load_item_history", lambda n: hist.get(n, []))
    body = client.get("/comparar?nomes=Item A,Item B").data.decode("utf-8")
    linha = body.split("Preço desde a coleta anterior", 1)[1].split("</tr>", 1)[0]
    assert "caiu 10,0%" in linha and "—" in linha
    assert ">Tendência<" not in body


def test_home_abas_mostram_as_maiores_e_guardam_o_resto():
    """Crítica 29/11: 9 abas de categoria à vista. Ficam as 3 maiores e a
    escolhida, na ordem de sempre; sobrando só 1, mostra todas."""
    cats = ["Caixas", "Facas", "Luvas", "Pistolas", "Rifles", "SMGs"]
    cont = {"Caixas": 2, "Facas": 9, "Luvas": 1, "Pistolas": 3, "Rifles": 4, "SMGs": 1}
    r = server._abas_categoria(cats, cont, None)
    assert r["abas_visiveis"] == ["Facas", "Pistolas", "Rifles"]
    assert r["abas_extras"] == ["Caixas", "Luvas", "SMGs"]
    r = server._abas_categoria(cats, cont, "Luvas")
    assert "Luvas" in r["abas_visiveis"] and "Luvas" not in r["abas_extras"]
    r = server._abas_categoria(cats[:4], {"Caixas": 2, "Facas": 9, "Luvas": 1, "Pistolas": 3}, None)
    assert r["abas_extras"] == [] and len(r["abas_visiveis"]) == 4


def test_home_sem_sobretitulo_e_abertura_curta(client, monkeypatch, tmp_path):
    """Crítica 29/11: sem etiqueta em cima de título (DESIGN.md) e abertura
    em 2 frases, mantendo o que a tese de 22/11 pediu."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item Alto", "score": 95, "price": 2.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "x", "delta": 10, "label": "Preço baixo (+10)"}],
         "reasons": ["Preço baixo (+10)"]},
    ])
    body = client.get("/").data.decode("utf-8")
    assert "home-tese-selo" not in body and "Dados públicos da Steam</strong>" not in body
    assert "home-tese-aviso" not in body
    assert "Não é afiliado à Valve nem recomendação de investimento." in body
    assert "hero-destaque" not in body
    assert "Item Alto" in body


def test_medidor_de_liquidez_usa_as_faixas_do_sinal():
    """Crítica 29/11 (2ª rodada): o CSS tinha raso/medio/profundo e o
    template gera as faixas de signals.liquidity_depth; "Líquida" aparecia
    com 0 de 4 barras."""
    from pathlib import Path
    css = (Path(server.__file__).parent / "static" / "style.css").read_text(encoding="utf-8")
    for faixa in server._LIQUIDEZ_LABELS:
        assert f".gauge-liquidez-{faixa.replace('_', '-')} " in css, faixa
    assert "gauge-liquidez-raso" not in css and "gauge-liquidez-profundo" not in css


def test_ranking_mesmo_dia_mostra_a_hora():
    """Crítica 29/11: as fotos comparadas caíam no mesmo dia e saía
    "de 27/11 para 27/11"."""
    import datetime as _dt
    base = _dt.datetime(2026, 11, 27, 1, 5, tzinfo=server.fmt.FUSO_BR).timestamp()
    r = server._quando_comparacao({"ts": base + 22 * 3600}, {"ts": base})
    assert r == {"atual_quando": "27/11, 23h05", "anterior_quando": "27/11, 1h05"}
    r = server._quando_comparacao({"ts": base + 26 * 3600}, {"ts": base})
    assert r == {"atual_quando": "28/11", "anterior_quando": "27/11"}


def test_item_sem_fatores_mostra_o_extrato_e_o_motivo(client, monkeypatch, tmp_path):
    """Crítica 29/11: a nota 50 sem fatores parecia nota média."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Neutro", "score": 50, "price": 3.7, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    porque = client.get("/item/Neutro").data.decode("utf-8").split(">Por quê<", 1)[1].split("Como a nota", 1)[0]
    assert "Ponto de partida" in porque and ">= 50<" in porque
    assert "Nenhum fator somou ou tirou pontos: faltam as encomendas" in porque


def test_ranking_marca_nota_de_hoje_sem_fatores(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Neutro", "score": 50, "price": 3.7, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []},
    ])
    agora = time.time()
    snaps = [{"ts": agora - hh * 3600, "items": [{"name": "Neutro", "score": 90, "position": 1}]}
             for hh in (12, 6, 0)]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda *a, **k: snaps)
    body = client.get("/ranking").data.decode("utf-8")
    assert "hoje · sem fatores" in body


def test_home_data_o_destaque_com_a_coleta_atrasada(client, monkeypatch, tmp_path):
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Item Alto", "score": 95, "price": 2.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "x", "delta": 45, "label": "A (+45)"}]},
    ])
    ts = time.time() - 3 * 86400
    original = scan_store.load_last_scan
    monkeypatch.setattr(scan_store, "load_last_scan", lambda: {**original(), "ts": ts})
    body = client.get("/").data.decode("utf-8")
    assert "Preços atrasados." in body
    assert server.fmt.dia_mes_br(ts) in body


def test_status_conta_a_historia_antes_dos_numeros(client, monkeypatch):
    """Crítica 29/11 (2ª rodada): a Status abria com visitas, não dizia numa
    frase por que os preços estão parados e o título da lista dizia 40 itens
    sem preço quando eram 288 (o registro só guarda 40 nomes)."""
    agora = time.time()
    monkeypatch.setattr(scan_store, "load_historico_ciclos", lambda *a, **k: [
        {"ts": agora - 3600, "itens": 0, "alvos": 288, "mantidos": 0,
         "duracao_min": 31.2, "sucesso": False, "encerrou_por_429": True,
         "pausas_429": 6, "falhas": [f"Item {i}" for i in range(40)]}])
    monkeypatch.setattr(scan_store, "ts_ultima_gravacao", lambda *a, **k: agora - 3 * 86400)
    # 11/12: o /status usa a idade da coleta completa; sem scan carregado,
    # volta para a hora do arquivo (isolado de scans de outros testes).
    monkeypatch.setattr(scan_store, "load_last_scan", lambda *a, **k: None)
    body = client.get("/status").data.decode("utf-8")
    assert "Última atualização: há 3 dias" in body
    # 05/12: sem dizer que a Steam recusou (bastidor) e sem textos extras
    # em volta da barra ("Deixar só a barra sem esses textos ai").
    assert "não trouxe preços novos" in body and "Steam recusou" not in body
    assert "Itens que ficaram sem preço novo" not in body
    coletas = body.index('id="titulo-ultimas-coletas"')
    assert body.index('class="status-resumo"') < coletas
    # 05/12 (pedido do usuário): visitas fora do /status.
    assert "Visitas por dia" not in body and "Visitas ao site" not in body


def test_novidades_nao_mostra_codigo_interno_do_jogo(monkeypatch):
    """Crítica 29/11 (3ª rodada): "crate_souvenirs_singapore2026_all" aparecia
    como nome em Novidades."""
    agora = time.time()
    monkeypatch.setattr(server.gamedata, "load_events_log", lambda: [
        {"type": "new_container", "name": "crate_souvenirs_singapore2026_all", "ts": agora - 3600},
        {"type": "new_container", "name": "Fracture Case", "ts": agora - 7200}])
    ev = {e["nome"]: e for e in server._eventos_do_jogo(set())}
    # 18/12: o texto diz o tipo pelo código ("souvenirs" -> pacote).
    assert ev["crate_souvenirs_singapore2026_all"]["nome_fmt"] == \
        "Pacote de lembrança ainda sem nome público"
    assert "ainda sem nome público" not in ev["Fracture Case"]["nome_fmt"]
    assert "no Mercado da Steam" in ev["Fracture Case"]["explicacao"]


def test_idade_conta_as_horas_ate_3_dias():
    """Crítica 29/11 (3ª rodada): 47 h aparecia como "há 1 dia"."""
    agora = 1_000_000.0
    assert scan_store.idade_txt(agora - 47 * 3600, now=agora) == "há 1 dia e 23 h"
    assert scan_store.idade_txt(agora - 24 * 3600, now=agora) == "há 1 dia"
    assert scan_store.idade_txt(agora - 80 * 3600, now=agora) == "há 3 dias"


def test_extrato_marca_fator_de_outro_desgaste(client, monkeypatch, tmp_path):
    """Crítica 29/11 (3ª rodada): +20 pela fila enquanto o simulador dizia
    que a fila não veio -- o livro era de outro desgaste."""
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "Aprox", "score": 70, "price": 3.7, "case_label": "",
         "pump_risk": {"level": "low"}, "order_book_approx": True,
         "breakdown": [{"factor": "book", "delta": 20, "label": "Mais gente querendo comprar (+20)"}]},
    ])
    body = client.get("/item/Aprox").data.decode("utf-8")
    assert "pela fila de outro desgaste do mesmo skin" in body
    assert "a nota usou as de outro" in body


def test_ranking_explica_saidas_por_falta_de_dado(client, monkeypatch, tmp_path):
    """Crítica 29/11 (3ª rodada): saídas "nota era 100 -> 50" pareciam colapso
    do mercado; vinham da coleta sem fila (nota de hoje sem fatores)."""
    nomes = ["A", "B", "C", "D"]
    _salva_scan(tmp_path, monkeypatch, [
        {"name": n, "score": 50, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []} for n in nomes])
    agora = time.time()
    snaps = [
        {"ts": agora - 25 * 3600, "items": [{"name": n, "score": 100, "position": i + 1} for i, n in enumerate(nomes)]},
        {"ts": agora, "items": [{"name": "Z", "score": 90, "position": 1}]},
    ]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    body = client.get("/ranking").data.decode("utf-8")
    assert "4 das 4 saídas são por falta de dado, não pelo mercado." in body


def test_ranking_sem_aviso_quando_as_saidas_tem_a_fila(client, monkeypatch, tmp_path):
    nomes = ["A", "B", "C", "D"]
    _salva_scan(tmp_path, monkeypatch, [
        {"name": n, "score": 60, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "spread", "delta": 25, "label": "Fácil (+25)"},
                       {"factor": "trend", "delta": -15, "label": "Caindo (-15)"}]} for n in nomes])
    agora = time.time()
    snaps = [
        {"ts": agora - 25 * 3600, "items": [{"name": n, "score": 90, "position": i + 1} for i, n in enumerate(nomes)]},
        {"ts": agora, "items": [{"name": "Z", "score": 90, "position": 1}]},
    ]
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    assert "ranking-aviso-sem-fatores" not in client.get("/ranking").data.decode("utf-8")


def test_steam_news_separa_palavras_coladas_sem_quebrar_nomes():
    """Crítica 29/11 (3ª rodada): "updatesStability", "downloadsCamera" e
    "improvements:Added" nos resumos de Novidades."""
    from lodout.steam_news import _separar_itens
    assert _separar_itens("viewer improvements:Added new downloadsCamera controls updatesStability fixes") == (
        "viewer improvements: Added new downloads · Camera controls updates · Stability fixes")
    assert _separar_itens("YouTube and IsServerLoading on macOS and iPhone") == (
        "YouTube and IsServerLoading on macOS and iPhone")


# ── Preços pelo Skinstrack (30/11) ───────────────────────────

def _scan_skinstrack(tmp_path, monkeypatch, com_fonte=True):
    base = {"case_label": "", "pump_risk": {"level": "low"},
            "breakdown": [{"factor": "spread", "delta": 25,
                           "label": "Fácil de comprar e vender (+25)"}]}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "Nova Fonte", "score": 75, "price": 10.0,
         **({"fonte": "skinstrack"} if com_fonte else {})},
        {**base, "name": "Capsula Velha", "score": 60, "price": 3.0,
         "mantido_do_ciclo_anterior": True, "fora_da_fonte": True},
    ])


def test_skinstrack_avisos_no_item_metodo_e_status(client, monkeypatch, tmp_path):
    _scan_skinstrack(tmp_path, monkeypatch)
    item = client.get("/item/Nova Fonte").data.decode("utf-8")
    porque = item.split(">Por quê<", 1)[1].split("Como a nota é calculada", 1)[0]
    assert "os fatores de procura e de negociação ficaram fora da nota" in porque
    assert "valores da última coleta na Steam" not in item
    capsula = client.get("/item/Capsula Velha").data.decode("utf-8")
    assert "Sem atualização por enquanto: valores da última coleta na Steam" in capsula
    assert "os fatores de procura e de negociação" not in capsula
    metodo = client.get("/metodo").data.decode("utf-8")
    # 05/12: o Método não cita mais as fontes (pedido do usuário).
    assert 'id="fonte"' not in metodo and "Skinstrack" not in metodo
    assert "CS2" not in metodo.split("</head>", 1)[1]  # 01/01/2027: "CS2" vale só no <head> (título do Google); no corpo, não.
    monkeypatch.setattr(scan_store, "load_rodada_top",
                        lambda: {"ts": 1.0, "itens": 20, "alvos": 20})
    status = client.get("/status").data.decode("utf-8")
    # 05/12: o /status não diz mais de onde vêm os preços.
    assert "Skinstrack" not in status and "A cada 6 horas" not in status
    assert "Última atualização do Top 20" not in status
    home = client.get("/").data.decode("utf-8")
    assert "Último preço da Steam" in home and "Sem atualização por enquanto." in home


def test_skinstrack_item_diz_a_hora_do_dado(client, monkeypatch, tmp_path):
    """30/11: "coletado há 2 min" era a hora do ciclo; o preço da fonte é de
    horas antes. Item do Skinstrack mostra a hora do próprio dado."""
    base = {"case_label": "", "pump_risk": {"level": "low"}, "breakdown": []}
    _salva_scan(tmp_path, monkeypatch, [
        {**base, "name": "Da Fonte", "score": 50, "price": 10.0,
         "fonte": "skinstrack", "coletado_em": time.time() - 6 * 3600}])
    monkeypatch.setattr(server.signals, "load_item_history",
                        lambda nome, *a, **k: [{"ts": time.time() - 60, "price": 10.0}])
    body = client.get("/item/Da Fonte").data.decode("utf-8")
    assert "coletado há 6 h" in body


def test_idade_do_preco_sem_skinstrack_usa_o_historico():
    agora = time.time()
    hist = [{"ts": agora - 7200, "price": 1.0}]
    assert server._idade_do_preco({"coletado_em": agora - 99999}, hist) == scan_store.idade_txt(agora - 7200)
    assert server._idade_do_preco({}, []) is None


def test_sem_skinstrack_textos_de_sempre(client, monkeypatch, tmp_path):
    _scan_skinstrack(tmp_path, monkeypatch, com_fonte=False)
    assert server._fonte_skinstrack_ativa() is False
    assert 'id="fonte"' not in client.get("/metodo").data.decode("utf-8")
    monkeypatch.setattr(scan_store, "load_rodada_top",
                        lambda: {"ts": 1.0, "itens": 20, "alvos": 20})
    status = client.get("/status").data.decode("utf-8")
    # 05/12: texto único da coleta, sem a fonte nem o ritmo.
    assert "Última atualização do Top 20" in status
    item = client.get("/item/Nova Fonte").data.decode("utf-8")
    assert "os fatores de procura e de negociação" not in item


def test_rodada_top_espera_com_a_fonte_parada(monkeypatch, tmp_path):
    """08/12: com a sondagem marcando a fonte parada, a rodada rápida
    (que não tem reserva) nem consulta a fonte."""
    original_save = scan_store.save_last_scan
    original_load = scan_store.load_last_scan
    scan_path = tmp_path / "scan.json"
    original_save("Todas", [
        {"name": "Top", "score": 90, "price": 10.0, "category": "Facas"},
    ], path=scan_path, now=1000.0)
    monkeypatch.setattr(worker.scan_store, "load_last_scan",
                        lambda: original_load(path=scan_path))
    monkeypatch.setattr(worker.ranking, "load_snapshots", lambda: [
        {"ts": 1, "items": [{"name": "Top", "score": 90, "position": 1}]}])
    monkeypatch.setattr(worker.fonte_csmarket, "ligado", lambda: True)
    monkeypatch.setattr(worker.fonte_csmarket, "fonte_parada", lambda: {"desde": 1.0})

    def _nao_pode_chamar(*a, **kw):
        raise AssertionError("com a fonte parada, a rodada não consulta nada")
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", _nao_pode_chamar)
    monkeypatch.setattr(worker.scan_engine, "run_full_scan", _nao_pode_chamar)
    assert worker.rodada_top() == []

    # A sondagem da própria rodada acha a fonte parada: também não roda.
    estado = {"parada": None}
    monkeypatch.setattr(worker.fonte_csmarket, "fonte_parada", lambda: estado["parada"])

    def _preparar(*a, **k):
        estado["parada"] = {"desde": 1.0}
        return {"listagens": {}}
    monkeypatch.setattr(worker.fonte_csmarket, "preparar", _preparar)
    assert worker.rodada_top() == []


# ── Coleta pela reserva, sem a fila (11/12) ──────────────────

def _ranking_com_reserva(tmp_path, monkeypatch, reserva_em):
    from lodout import fonte_csmarket
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 40, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"},
         "breakdown": [{"factor": "trend", "delta": -10, "label": "Caindo (-10)"}]}])
    agora = time.time()
    snaps = [
        {"ts": agora - 25 * 3600, "items": [{"name": "A", "score": 90, "position": 1},
                                             {"name": "B", "score": 85, "position": 2}]},
        {"ts": agora, "items": [{"name": "Z", "score": 95, "position": 1},
                                {"name": "A", "score": 40, "position": 2}]},
    ]
    monkeypatch.setattr("lodout.scan_store._HISTORICO_PATH", tmp_path / "historico.json")
    monkeypatch.setattr("lodout.public_site.server.ranking.load_snapshots", lambda: snaps)
    monkeypatch.setattr("lodout.public_site.server.ranking.latest_before",
                        lambda ts: next((s for s in reversed(snaps) if s["ts"] < ts), None))
    if reserva_em is not None:
        fonte_csmarket.registrar_reserva(snaps[reserva_em]["ts"] + 5)
    return client_get_ranking


def client_get_ranking(client):
    return client.get("/ranking").data.decode("utf-8")


def test_ranking_nao_compara_nota_com_a_coleta_pela_reserva(client, monkeypatch, tmp_path):
    _ranking_com_reserva(tmp_path, monkeypatch, reserva_em=1)
    body = client_get_ranking(client)
    assert "veio sem encomendas, então as notas dos dois dias não se comparam" in body
    assert "ranking-aviso-reserva" in body
    assert "nota era 90" not in body       # A: 90 -> 40 pela falta da fila
    assert "nota era 85" not in body       # B saiu: nota de antes some
    assert "fora" in body                  # a saída continua listada


def test_ranking_compara_nota_quando_as_duas_coletas_tem_a_fila(client, monkeypatch, tmp_path):
    _ranking_com_reserva(tmp_path, monkeypatch, reserva_em=None)
    body = client_get_ranking(client)
    assert "ranking-aviso-reserva" not in body
    assert "nota era 90" in body and "nota era 85" in body


def test_aviso_da_reserva_na_home_e_no_ranking(client, monkeypatch, tmp_path):
    from lodout import scan_store
    from lodout.public_site import reserva
    monkeypatch.setattr("lodout.scan_store._HISTORICO_PATH", tmp_path / "historico.json")
    _salva_scan(tmp_path, monkeypatch, [
        {"name": "A", "score": 40, "price": 1.0, "case_label": "",
         "pump_risk": {"level": "low"}, "breakdown": []}])
    frase = "A última coleta veio sem encomendas e vendas do dia"
    scan_store.registrar_ciclo(1, 1.0, alvos=1, extras={"reserva": False})
    reserva.limpar_cache()
    assert frase not in client.get("/").data.decode("utf-8")
    scan_store.registrar_ciclo(1, 1.0, alvos=1, extras={"reserva": True})
    reserva.limpar_cache()
    for url in ("/", "/ranking"):
        body = client.get(url).data.decode("utf-8")
        assert frase in body and 'class="aviso-reserva aviso-coleta"' in body, url
        # 20/12: a nota sai incompleta, não necessariamente mais baixa.
        # 31/12: uma linha à vista; a explicação abre em "Saiba mais".
        assert "Notas incompletas hoje</span>" in body, url
        assert "mais baixas que o normal" not in body, url
    # Em inglês, traduzido.
    client.set_cookie("pref_idioma", "en")
    corpo_en = client.get("/").data.decode("utf-8")
    assert "The last collection came without buy orders and daily sales" in corpo_en
    assert "Incomplete scores today" in corpo_en
    assert "lower than usual" not in corpo_en
    client.delete_cookie("pref_idioma")
    # A primeira coleta normal tira o aviso.
    scan_store.registrar_ciclo(1, 1.0, alvos=1, extras={"reserva": False})
    reserva.limpar_cache()
    assert frase not in client.get("/ranking").data.decode("utf-8")


def test_changelog_da_mais_nova_para_a_mais_antiga(client):
    """22/12: o /changelog abre nas mudanças mais recentes, da mais nova para
    a mais antiga (datas iguais ficam na ordem em que foram escritas), na
    página em PT e EN e no RSS."""
    from lodout.public_site import changelog
    datas = [str(e["data"]) for e in changelog.ENTRADAS]
    assert datas == sorted(datas, reverse=True)
    for cookie in ("pt", "en"):
        client.set_cookie("pref_idioma", cookie)
        body = client.get("/changelog").data.decode("utf-8")
        achadas = re.findall(r'<time datetime="(\d{4}-\d{2}-\d{2})"', body)
        assert achadas[0] == datas[0]
        assert achadas == sorted(achadas, reverse=True)
    feed = client.get("/changelog.xml").data.decode("utf-8")
    guids = re.findall(r'<guid isPermaLink="false">(\d{4}-\d{2}-\d{2})', feed)
    assert guids == sorted(guids, reverse=True)
