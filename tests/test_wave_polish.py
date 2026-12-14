"""Testes de regressão para melhorias de UX, performance e acessibilidade (Waves 6–7)."""
from __future__ import annotations

from pathlib import Path

from tests.css_contract import css_text
import re

RAIZ = Path(__file__).resolve().parent.parent
STATIC = RAIZ / "lodout" / "public_site" / "static"
TEMPLATES = RAIZ / "lodout" / "public_site" / "templates"


def test_imagens_de_lista_e_modais_usam_decoding_async():
    for rel in (
        "index.html",
        "conta.html",
        "conta_watchlist.html",
        "item_catalogo.html",
        "partials/_dialogo_vendi.html",
    ):
        html = (TEMPLATES / rel).read_text(encoding="utf-8")
        imgs = re.findall(r"<img\b[^>]*>", html)
        assert imgs, f"Esperava ao menos 1 <img> em {rel}"
        for tag in imgs:
            assert 'decoding="async"' in tag, f"Falta decoding=async em {rel}: {tag}"


def test_campos_de_busca_e_simulador_tem_enterkeyhint():
    assert 'enterkeyhint="search"' in (TEMPLATES / "partials/_spotlight.html").read_text(encoding="utf-8")
    assert 'enterkeyhint="search"' in (TEMPLATES / "conta.html").read_text(encoding="utf-8")
    assert 'enterkeyhint="search"' in (TEMPLATES / "404.html").read_text(encoding="utf-8")
    assert 'enterkeyhint="done"' in (TEMPLATES / "partials/_simulador.html").read_text(encoding="utf-8")


def test_spotlight_tem_cache_aria_busy_e_atalhos_home_end():
    js = (STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert "cacheBusca" in js
    assert 'setAttribute("aria-busy", "true")' in js
    assert 'e.key === "Home"' in js
    assert 'e.key === "End"' in js
    assert 'decoding="async"' in js


def test_prefetch_respeita_savedata_e_tem_limite():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "saveData" in js
    assert "MAX_PREFETCH" in js
    assert 'addEventListener("focusin"' in js
    assert 'querySelector("dialog[open]")' in js


def test_conta_js_tem_fallback_copia_keepalive_e_aria_sort():
    js = (STATIC / "conta.js").read_text(encoding="utf-8")
    assert 'document.execCommand("copy")' in js
    assert "sincronizarAriaSort" in js
    assert 'setAttribute("aria-sort"' in js
    assert "keepalive: true" in js
    assert 'setAttribute("aria-busy", "true")' in js


def test_online_js_pausa_offline_e_retoma_online():
    js = (STATIC / "online.js").read_text(encoding="utf-8")
    assert "navigator.onLine === false" in js
    assert 'addEventListener("online", avisar)' in js


def test_popover_js_fecha_outros_menus_e_como_ler():
    js = (STATIC / "popover.js").read_text(encoding="utf-8")
    assert ".como-ler[open]" in js
    assert ".separar-lote[open]" in js
    assert 'addEventListener("toggle"' in js
def test_simulador_suporta_setas_teclado_e_blur():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'e.key !== "ArrowUp" && e.key !== "ArrowDown"' in js
    assert "e.shiftKey ? 1 : 0.1" in js
    assert 'input.addEventListener("blur"' in js


def test_favoritos_e_comparar_sincronizam_entre_abas_e_bfcache():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'addEventListener("storage"' in js
    assert 'e.key === "lodout_favoritos"' in js
    assert "sincronizarComparar" in js


def test_api_docs_tem_botao_copiar_url():
    html = (TEMPLATES / "api_docs.html").read_text(encoding="utf-8")
    js = (STATIC / "copiar_preco.js").read_text(encoding="utf-8")
    assert "data-copiar-texto" in html
    assert "copiar_preco.js" in html
    assert "data-copiar-texto" in js
def test_minificador_otimizado_preserva_strings_calc_e_template_literals():
    from lodout.public_site.estaticos_minificados import minificar_css, minificar_js

    css = "a { padding: calc(100% - 12px); content: \"( keep )\"; margin: 0 ; }"
    out_css = minificar_css(css)
    assert "calc(100% - 12px)" in out_css
    assert '"( keep )"' in out_css
    assert "margin:0}" in out_css

    js = """
    // comentario
    function f() {
      var s = `linha1
        linha2`;
      return /abc/.test(s);
    }
    """
    out_js = minificar_js(js)
    assert "comentario" not in out_js
    assert "        linha2`;" in out_js
    assert "\nfunction f() {" in "\n" + out_js
    assert "\nreturn /abc/.test(s);" in out_js
def test_todas_as_paginas_tem_landmarks_aria_skip_link_e_viewport():
    paginas = sorted(p for p in TEMPLATES.glob("*.html"))
    assert len(paginas) >= 20
    for pagina in paginas:
        html = pagina.read_text(encoding="utf-8")
        assert 'lang="pt-BR"' in html, f"{pagina.name} sem lang=pt-BR"
        assert 'name="viewport"' in html, f"{pagina.name} sem meta viewport"
        assert 'id="conteudo"' in html, f"{pagina.name} sem id=conteudo"
        assert "link-pular-conteudo" in html, f"{pagina.name} sem skip-link"
        assert "<main" in html, f"{pagina.name} sem <main>"


def test_nenhum_target_blank_sem_noopener():
    for pagina in sorted(TEMPLATES.rglob("*.html")):
        html = pagina.read_text(encoding="utf-8")
        for tag in re.findall(r'<a\b[^>]*target=["\']_blank["\'][^>]*>', html):
            assert "noopener" in tag, f"target=_blank sem noopener em {pagina.name}: {tag}"


def test_css_suporta_alto_contraste_forced_colors_e_reduced_motion():
    css = css_text(STATIC / "style.css")
    assert "@media (prefers-contrast: more)" in css
    assert "@media (forced-colors: active)" in css
    assert "scroll-behavior: auto;" in css


# =========================================================================
# Wave 10 — Blocos 55 a 60 (PWA, Erros/SEO, Scrollbars, Focus Trap, Forms)
# =========================================================================

def test_wave10_manifest_pwa_shortcuts_e_offline():
    import json
    m = json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))
    assert m.get("id") == "/"
    assert "games" in m.get("categories", [])
    urls = {s["url"] for s in m.get("shortcuts", [])}
    assert {"/ranking", "/conta", "/comparar", "/status"}.issubset(urls)
    off = (TEMPLATES / "offline.html").read_text(encoding="utf-8")
    assert 'name="robots" content="noindex"' in off
    assert 'name="theme-color" content="#07090D"' in off
    assert "botao-acao" in off


def test_wave10_paginas_erro_noindex_e_robots_cache():
    for name in ["403.html", "404.html", "429.html", "500.html"]:
        html = (TEMPLATES / name).read_text(encoding="utf-8")
        assert 'name="robots" content="noindex"' in html, f"{name} sem noindex"
        assert 'name="theme-color" content="#07090D"' in html, f"{name} sem theme-color"
    srv = (STATIC.parent / "server.py").read_text(encoding="utf-8")
    assert 'resp.headers["Cache-Control"] = "public, max-age=3600"' in srv


def test_wave10_css_scrollbars_overscroll_e_scroll_margin():
    css = css_text(STATIC / "style.css")
    assert "scrollbar-color:" in css
    assert "overscroll-behavior-x: contain;" in css
    assert "scroll-margin-top: calc(var(--altura-topo) + 16px);" in css


def test_wave10_focus_trap_reabertura_e_atalho_barra_dialog():
    cjs = (STATIC / "conta.js").read_text(encoding="utf-8")
    assert 'if (!dialog.open || e.key !== "Tab") return;' in cjs
    assert 'dialog.removeEventListener("keydown", trapFocus)' not in cjs
    assert 'if (document.querySelector("dialog[open]")) return;' in cjs

    bjs = (STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert 'container.addEventListener("keydown", trapFocus);' in bjs
    assert "lastFocusedElement && lastFocusedElement.isConnected" in bjs


def test_wave10_inputs_mobile_inputmode_e_autocomplete():
    wl = (TEMPLATES / "conta_watchlist.html").read_text(encoding="utf-8")
    assert 'name="webhook_url" class="input-webhook" autocomplete="off" spellcheck="false"' in wl
    assert 'inputmode="decimal" name="price_below"' in wl
    assert 'inputmode="numeric" name="score_above"' in wl

    conta = (TEMPLATES / "conta.html").read_text(encoding="utf-8")
    assert 'id="adicionar-quantity" name="quantity" min="1" value="1" inputmode="numeric"' in conta

    al = (TEMPLATES / "admin_login.html").read_text(encoding="utf-8")
    assert 'autocomplete="current-password"' in al


# =========================================================================
# Wave 11 — Blocos 61 a 66 (SW, Cache HTTP, Charts A11y, Copy/Share, Comparar)
# =========================================================================

def test_wave11_sw_teto_cache_e_quota_guard():
    sw = (STATIC / "sw.js").read_text(encoding="utf-8")
    assert "MAX_STATIC_ENTRIES = 60" in sw
    assert "cache.put(event.request, resp.clone()).catch(" in sw


def test_wave11_http_cache_offline_e_api_health():
    srv = (STATIC.parent / "server.py").read_text(encoding="utf-8")
    assert 'resp.headers["Cache-Control"] = "public, max-age=3600"' in srv
    assert 'resp.headers["Cache-Control"] = "no-store"' in srv


def test_wave11_app_js_clipboard_fallback_e_clear_timeout():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function copiarComFallback(" in js
    assert 'document.execCommand("copy")' in js
    assert "clearTimeout(btnCompartilhar._compartilharTimer)" in js


def test_wave11_comparar_botao_copiar_link_e_live_region():
    html = (TEMPLATES / "comparar.html").read_text(encoding="utf-8")
    assert "botao-copiar-comparar" in html
    assert 'data-copiar-texto="{{ request.url }}"' in html
    assert "copiar_preco.js" in html
    assert 'aria-live="polite" data-copiado' in html


# =========================================================================
# Wave 12 — Blocos 67 a 72 (Popover ARIA, Focus-Within, Print & Live Region)
# =========================================================================

def test_wave12_popover_aria_expanded_sync():
    js = (STATIC / "popover.js").read_text(encoding="utf-8")
    assert "function sincronizarAria(" in js
    assert 'resumo.setAttribute("aria-expanded"' in js
    assert "SELETOR_BASE" in js


def test_wave12_css_focus_within_e_print_polish():
    css = css_text(STATIC / "style.css")
    assert "tr.linha-watchlist:focus-within" in css
    assert "table.tabela-top20 tbody tr:focus-within" in css
    assert ".spotlight-overlay," in css
    assert ".comparar-acoes," in css
    assert ".conta-tabela-wrap,\n  .tabela-wrap {" in css


def test_wave12_copiar_preco_live_region_automatica():
    js = (STATIC / "copiar_preco.js").read_text(encoding="utf-8")
    assert "function obterAviso()" in js
    assert 'el.setAttribute("aria-atomic", "true")' in js
    assert 'el.setAttribute("role", "status")' in js


def test_lote6_comparar_no_item_e_api_copiar_margin():
    it = (TEMPLATES / "item.html").read_text(encoding="utf-8")
    assert "botao-comparar-item" in it
    assert 'id="barra-comparar"' not in it
    ajs = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "pintarBotoesComparar" in ajs
    assert 'closest(".botao-comparar-item")' in ajs
    css = css_text(STATIC / "style.css")
    assert "button.copiar-preco.botao-copiar-api" in css


def test_lote7_grid_item_api_margin_e_comparar_remover():
    css = css_text(STATIC / "style.css")
    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    assert "button.copiar-preco.api-copiar-btn" in css
    cmp = (TEMPLATES / "comparar.html").read_text(encoding="utf-8")
    assert "data-remover-comparar" in cmp
    assert "data-limpar-comparar-pagina" in cmp
    ajs = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'closest("[data-remover-comparar]")' in ajs
    assert 'closest("[data-limpar-comparar-pagina]")' in ajs


def test_wave17_toast_mobile_comparar_block_e_catalogo():
    css = css_text(STATIC / "style.css")
    assert "bottom: calc(74px + env(safe-area-inset-bottom, 0px));" in css
    assert ".hero-item > .hero-item-grade {" in css
    assert ".watchlist-cabecalho-lista {" in css
    ic = (TEMPLATES / "item_catalogo.html").read_text(encoding="utf-8")
    assert 'id="toast-notificacao"' in ic


def test_wave18_filtros_3x2_barra_comparar_item_e_404_mobile():
    css = css_text(STATIC / "style.css")
    assert "grid-template-columns: repeat(3, minmax(0, 1fr));" in css
    assert ".barra-comparar .link-comparar {" in css
    assert ".hero-item-acoes .botao-copiar:not(.copiado) .icone-ui-copiar {" in css
    assert ".form-404 input[type=\"search\"] {" in css
    assert "main.pagina-texto form.form-404 > input[type=\"search\"] {" in css

def test_wave19_filtros_scroll_metodo_940_e_conta_mobile_select():
    css = css_text(STATIC / "style.css")
    assert "scroll-margin-top: 64px;" in css
    assert ":not(.metodo-secao):not(.como-usar-limites)" in css
    assert "body.pagina-conta main.conta-painel .conta-lista-cabecalho > .conta-lista-titulos {" in css
    assert "body.pagina-conta main.conta-painel .status-inventario > .status-inventario-texto {" in css
    assert "background-image: none;" in css
    bjs = (STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert 'block: "start"' in bjs
    assert "rectFiltros.bottom > window.innerHeight" in bjs

def test_wave20_paginacao_mobile_vitrine_conta_rodape_e_spotlight_eager():
    css = css_text(STATIC / "style.css")
    assert "nav.paginacao .paginacao-numeros {" in css
    assert ".grade-cards > .cartao-item .cartao-item-nome {" in css
    assert "body.pagina-conta .campo-adicionar input[name=\"cost\"] {" in css
    assert "body.pagina-conta .link-excluir-conta .conta-baixar a," in css
    assert "form.form-filtros .filtros-mais-acoes button.botao-aplicar-filtros {" in css
    bjs = (STATIC / "busca_topo.js").read_text(encoding="utf-8")
    assert 'loading="eager" decoding="async">' in bjs

def test_wave21_popover_cores_mobile_dialogos_50_50_e_como_ler_simetrico():
    css = css_text(STATIC / "style.css")
    assert ".barra-visao .popover-legenda .popover-legenda-conteudo," in css
    assert "dialog.dialogo-confirmar .dialogo-acoes {" in css
    assert "form.form-filtros .filtros-mais-acoes a.botao-limpar-filtros {" in css
    assert ".como-ler .como-ler-lista {" in css
    assert ".popover-legenda .popover-legenda-lista .icone-item-quadro {" in css
    assert "header.topo .topo-busca-grupo .botao-filtro-topo {" in css

def test_wave22_lcp_fetchpriority_e_navbar_anonima_mobile():
    css = css_text(STATIC / "style.css")
    assert "@media (max-width: 640px) {\n}" not in css
    assert "header.topo .topo-linha > .entrar-cta {" in css
    assert "'fetchpriority': 'high'" in (TEMPLATES / "item.html").read_text(encoding="utf-8")
    assert 'fetchpriority="high"' in (TEMPLATES / "item_catalogo.html").read_text(encoding="utf-8")
    assert 'fetchpriority="high"' in (TEMPLATES / "comparar.html").read_text(encoding="utf-8")
    assert 'fetchpriority="high"' in (TEMPLATES / "ranking.html").read_text(encoding="utf-8")

def test_wave23_avatar_circulo_1_1_fonte_nitida_e_navbar_polida():
    css = css_text(STATIC / "style.css")
    assert "min-width: 28px;" in css
    assert "aspect-ratio: 1 / 1;" in css
    assert "header.topo .nav-principal a[aria-current=\"page\"] {" in css
    assert "text-shadow: none;" in css
    assert "header.topo .conta-pill .conta-avatar {" in css


def test_polimento_ondas_13_12_paleta_neutra_mono_conta_e_mobile():
    css = css_text(STATIC / "style.css")
    # Wave 1: sem fundos azul-marinho herdados em calculadora/caixas/guias/popovers
    assert "rgba(15, 22, 34," not in css
    assert "rgba(15, 20, 30," not in css
    assert "rgba(8, 12, 20," not in css
    # Wave 1: lucro negativo/positivo com cor de significado, sem borda dourada
    assert ".simulador-metrica-card.card-destaque-lucro:has(.texto-positivo)" in css
    assert ".simulador-metrica-card.card-destaque-lucro:has(.texto-perigo)" in css
    # Wave 2: conta-row-buff em bloco próprio + padding mobile do simulador
    assert "body.pagina-conta .tabela-conta .conta-row-buff" in css
    assert "html body .simulador-unico .simulador-metrica-card.card-destaque-lucro" in css
    # Wave 3: rodapé livre da barra inferior mobile + 3 KPIs em /capsulas + /avaliar mono
    assert "padding-bottom: calc(80px + env(safe-area-inset-bottom));" in css
    assert "section.caixas-resumo:not(#_):has(> .caixas-kpi:nth-child(3):last-child)" in css
    assert "html body .pagina-status .hero-acoes a.home-hero-link-acao" in css
    assert "main.avaliar-painel :is(.avaliar-resumo, .avaliar-exemplo) .card-valor" in css


def test_polimento_ondas_4_a_6_tradeup_changelog_api_e_guias():
    css = css_text(STATIC / "style.css")
    # Wave 4: timeline unica no /changelog + Copiar URL em sans
    assert ".changelog-timeline::before {\n  content: none;\n}" in css
    assert "button.copiar-preco.api-copiar-btn {\n  margin: 0;\n  font-family: var(--font-sans);\n}" in css
    # Wave 5: /trade-up 3 colunas no desktop, sans na busca e em Melhor/Pior saida
    assert ".pagina-tradeup .tradeup-resumo.tradeup-resumo-cards {\n  display: grid;\n  grid-template-columns: repeat(3, minmax(0, 1fr));" in css
    assert ".pagina-tradeup .tradeup-campos { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }" in css
    # Wave 6: .guia-meta-barra agrupa links à direita + primeiras miniaturas eager
    assert ".guia-meta-barra > .guias-atualizacao {\n  margin-right: auto;\n}" in css
    guia_html = (TEMPLATES / "guia_detalhe.html").read_text(encoding="utf-8")
    assert "loading=\"{{ 'eager' if loop.index0 < 6 else 'lazy' }}\"" in guia_html


def test_polimento_ondas_9_a_11_ranking_comparar_hero_caixas_e_rodape():
    css = css_text(STATIC / "style.css")
    # Wave 9: #3 do Ranking em bronze (desktop e celular) + alinhamento de Remover e 2x2 no /comparar
    assert ".tabela-top20 tbody tr:nth-child(3) .ranking-pos-num {\n  color: #d49b6a;" in css
    assert ".tabela-top20 tbody tr:nth-child(3) .ranking-pos-celular { color: #d49b6a; }" in css
    assert ".comparar-cabecalho-inner .comparar-remover-item {\n    margin-top: auto;" in css
    assert "table.tabela-comparar tr.linha-comparar-parceiros .parceiros-chips {" in css
    # Wave 10: cartoes de preco e nota do destaque da Home com mesma altura
    assert "html body .home-vitrine .hero-destaque > .hero-badge {\n    grid-row: 2;\n    align-self: stretch;" in css
    # Wave 11: /caixas sem ponto solto antes da contagem e rodape legal compacto no celular
    caixas_html = (TEMPLATES / "caixas.html").read_text(encoding="utf-8")
    assert ">· {{ t('{n} de {m} skins acompanhadas'" not in caixas_html
    assert "html body footer.rodape nav.rodape-legal {\n    gap: 4px 8px;\n  }" in css


def test_polimento_ondas_12_a_14_hero_topo_rodape_rss_preco_item_e_comparar_mobile():
    css = css_text(STATIC / "style.css")
    assert "margin-top: 0;\n    margin-left: calc(min(360px, calc(100% - 140px)) + var(--sp-3));" in css
    assert "html body footer.rodape nav.rodape-legal {\n    gap: 4px 8px;\n  }" in css
    assert "html body table.tabela-comparar thead th.celula-comparar-cabecalho {\n    position: static;\n  }" in css
    assert "main.pagina-item .resumo-cards-item .card-valor .num-sep" in css
    item_html = (TEMPLATES / "item.html").read_text(encoding="utf-8")
    assert "{{ item.price_fmt|preco_mono }}" in item_html


def test_polimento_ondas_15_a_17_preco_sem_gap_flex_tokens_neutros_e_ranking():
    css = css_text(STATIC / "style.css")
    assert "#f1f5f9" not in css.lower()
    assert ".tabela-top20 thead th:nth-child(2) { width: 40%; }" in css
    assert "main.pagina-item .resumo-cards-item .card-valor .preco-valor-unico" in css
    assert '<span class="preco-valor-unico">{{ item.price_fmt|preco_mono }}</span>' in (
        TEMPLATES / "item.html").read_text(encoding="utf-8")
    assert '<span class="preco-valor-unico">{{ item.price_fmt|preco_mono }}</span>' in (
        TEMPLATES / "item_catalogo.html").read_text(encoding="utf-8")


def test_identidade_grafite_ouro_waves_e_f_g():
    css = css_text(STATIC / "style.css")
    assert "html body .num-sep,\nhtml body .home-numero-valor .num-sep," in css
    assert "margin-inline: 0;" in css
    assert "box-shadow: inset 0 -3px 0 var(--ouro-borda);" in css
    assert "html body header.topo .topo-busca-grupo .botao-filtro-topo {" in css
    assert "html body form.form-filtros .filtros-mais-acoes a.botao-limpar-filtros {" in css
    assert "html body footer.rodape {\n  background: var(--bg);" in css


def test_proporcao_logo_topo_rodape_e_trilho_seletores_mobile():
    css = css_text(STATIC / "style.css")
    assert "html body header.topo .logo-topo .logo-marca svg {\n  height: 21px;" in css
    assert "html body footer.rodape .rodape-marca-logo svg {\n  height: 26px;" in css
    assert "html body header.topo .logo-topo .logo-marca svg {\n    height: 18px;\n  }" in css
    assert "html body main :is(.seletor-visao, .seletor-ordenar, .seletor-periodo) {\n    height: auto;" in css


def test_vitrine_mostra_apenas_nota_sem_rotulo_forte_fraco_na_imagem():
    html = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    for trecho in html.split('<div class="cartao-item-nota-area">')[1:]:
        bloco = trecho.split("</div>", 1)[0]
        assert "nota_rotulo_html" not in bloco


def test_home_como_funciona_e_ler_nota_minimalistas():
    css = css_text(STATIC / "style.css")
    assert "html body .pagina-inicial .home-tese .home-passos-titulo {\n  font-size: var(--fs-base);" in css
    assert "html body .pagina-inicial .home-tese ol.home-passos > li {\n  padding: 9px 12px 9px 38px;" in css
    assert "html body .pagina-inicial .home-tese ul.ler-nota > li.mini-cartao {\n  padding: 9px 12px;" in css
