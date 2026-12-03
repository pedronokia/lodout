"""Testes de regressão para melhorias de UX, performance e acessibilidade (Waves 6–7)."""
from __future__ import annotations

from pathlib import Path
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
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "@media (prefers-contrast: more)" in css
    assert "@media (forced-colors: active)" in css
    assert "scroll-behavior: auto;" in css
