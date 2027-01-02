"""O galaseca.com precisa continuar levando para o lodout.com (02/01/2027)."""
from __future__ import annotations

import importlib.util
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

_RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture()
def hc():
    spec = importlib.util.spec_from_file_location("check_site_health", _RAIZ / "scripts/check_site_health.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _verificar(hc, *respostas, dominios=("galaseca.com",)):
    fila, pedidos = list(respostas), []

    def fetcher(url):
        pedidos.append(url)
        return fila.pop(0)

    return hc.verificar_desvio("https://lodout.com/", list(dominios), fetcher=fetcher, espera_s=0), pedidos


_CERTO = (301, "https://lodout.com/ranking", None)


def test_desvio_certo_nao_avisa_e_mantem_o_caminho(hc):
    problemas, pedidos = _verificar(hc, _CERTO, _CERTO, dominios=("galaseca.com", "www.galaseca.com"))
    assert problemas == []
    assert pedidos == ["https://galaseca.com/ranking", "https://www.galaseca.com/ranking"]


@pytest.mark.parametrize("resposta", [
    (0, "", "timed out"),                          # o que aconteceu: IP velho, sem resposta
    (200, "", None),                               # outra pessoa no IP velho
    (302, "https://lodout.com/ranking", None),     # temporário: o Google não transfere
    (301, "https://lodout.com/", None),            # perde o caminho
    (301, "https://outro.exemplo/ranking", None),
])
def test_desvio_quebrado_avisa_com_o_que_fazer(hc, resposta):
    problemas, pedidos = _verificar(hc, resposta, resposta)
    assert len(pedidos) == 2
    assert len(problemas) == 1 and "galaseca.com" in problemas[0] and "registro A" in problemas[0]


def test_falha_passageira_nao_avisa(hc):
    assert _verificar(hc, (0, "", "reset"), _CERTO)[0] == []


def test_leitura_nao_segue_o_desvio(hc):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(301)
            self.send_header("Location", "https://lodout.com/ranking")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    try:
        assert hc._http_get_desvio(f"http://127.0.0.1:{srv.server_port}/ranking") == _CERTO
    finally:
        srv.server_close()


def test_main_falha_quando_o_desvio_quebra(hc, monkeypatch, capsys):
    monkeypatch.delenv("ADMIN_DISCORD_WEBHOOK", raising=False)
    monkeypatch.setattr(hc, "verificar_saude", lambda *a, **k: [])
    monkeypatch.setattr(hc, "verificar_desvio", lambda base, doms: [f"{d} quebrou" for d in doms])
    assert hc.main(["https://lodout.com", "--dominio-antigo", "galaseca.com"]) == 1
    assert "galaseca.com quebrou" in capsys.readouterr().out
    assert hc.main(["https://lodout.com"]) == 0


def test_rotina_confere_os_dois_enderecos_e_a_troca_de_ip_lembra_deles():
    wf = _RAIZ / ".github/workflows"
    saude = (wf / "health-check.yml").read_text(encoding="utf-8")
    assert "--dominio-antigo galaseca.com" in saude and "--dominio-antigo www.galaseca.com" in saude
    for nome in ("trocar-ip-vm.yml", "migrar-vm.yml"):
        assert "galaseca.com" in (wf / nome).read_text(encoding="utf-8")
