"""Testes do backup rotativo do public_site.db (db_backup.py)."""
from __future__ import annotations

import sqlite3

from lodout.public_site import db_backup


def _cria_db(path):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    conn.close()


def test_sem_db_nao_faz_nada(tmp_path):
    db = tmp_path / "nao_existe.db"
    out = tmp_path / "backups"
    assert db_backup.fazer_backup_se_necessario(db, out) is None


def test_primeiro_backup_cria_arquivo(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    resultado = db_backup.fazer_backup_se_necessario(db, out, now=1000.0)
    assert resultado is not None
    assert resultado.exists()
    # Conteudo de verdade (backup via API do sqlite, nao arquivo vazio)
    conn = sqlite3.connect(str(resultado))
    assert conn.execute("SELECT x FROM t").fetchone() == (1,)
    conn.close()


def test_nao_duplica_dentro_da_janela(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    db_backup.fazer_backup_se_necessario(db, out, now=1000.0)
    segundo = db_backup.fazer_backup_se_necessario(db, out, now=1000.0 + 3600)
    assert segundo is None
    assert len(list(out.glob("public_site-*.db"))) == 1


def test_faz_novo_apos_a_janela(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    db_backup.fazer_backup_se_necessario(db, out, now=1000.0)
    segundo = db_backup.fazer_backup_se_necessario(db, out, now=1000.0 + 21 * 3600)
    assert segundo is not None
    assert len(list(out.glob("public_site-*.db"))) == 2


def test_mantem_apenas_os_7_mais_recentes(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    for i in range(10):
        db_backup.fazer_backup_se_necessario(db, out, now=1000.0 + i * 21 * 3600)
    assert len(list(out.glob("public_site-*.db"))) == db_backup._MANTER


def test_restore_de_verdade_preserva_dados_completos(tmp_path):
    """Round-trip completo: grava várias linhas, faz backup, "restaura"
    (copia o arquivo do backup pra um caminho novo, igual quem for
    restaurar via scp faria) e confere que TODAS as linhas sobrevivem
    -- não só uma fixture isolada (o que `test_primeiro_backup_cria_
    arquivo` já cobria, mas com um único valor fixo)."""
    import shutil

    db = tmp_path / "x.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE usuarios (steamid TEXT, nome TEXT)")
    linhas = [(f"7656119900000{i:02d}", f"jogador{i}") for i in range(20)]
    conn.executemany("INSERT INTO usuarios VALUES (?, ?)", linhas)
    conn.commit()
    conn.close()

    out = tmp_path / "backups"
    backup_path = db_backup.fazer_backup_se_necessario(db, out, now=1000.0)
    assert backup_path is not None

    restaurado = tmp_path / "restaurado.db"
    shutil.copy(backup_path, restaurado)

    conn = sqlite3.connect(str(restaurado))
    linhas_restauradas = conn.execute(
        "SELECT steamid, nome FROM usuarios ORDER BY steamid").fetchall()
    conn.close()
    assert linhas_restauradas == sorted(linhas)


# ── Backup dos JSON globais (scan_store/ranking) ────────────

def test_json_sem_nenhum_arquivo_nao_faz_nada(tmp_path):
    out = tmp_path / "backups"
    paths = {"scanner_last": tmp_path / "nao_existe.json"}
    assert db_backup.fazer_backup_json_se_necessario(paths, out) is None


def test_json_primeiro_backup_cria_zip_com_conteudo(tmp_path):
    import json
    import zipfile

    scan_path = tmp_path / "scanner_last.json"
    scan_path.write_text(json.dumps({"ts": 1, "results": []}), encoding="utf-8")
    out = tmp_path / "backups"
    resultado = db_backup.fazer_backup_json_se_necessario(
        {"scanner_last": scan_path}, out, now=1000.0)
    assert resultado is not None
    with zipfile.ZipFile(resultado) as zf:
        assert "scanner_last.json" in zf.namelist()
        conteudo = json.loads(zf.read("scanner_last.json"))
        assert conteudo["ts"] == 1


def test_json_nao_duplica_dentro_da_janela(tmp_path):
    scan_path = tmp_path / "scanner_last.json"
    scan_path.write_text("{}", encoding="utf-8")
    out = tmp_path / "backups"
    paths = {"scanner_last": scan_path}
    db_backup.fazer_backup_json_se_necessario(paths, out, now=1000.0)
    segundo = db_backup.fazer_backup_json_se_necessario(
        paths, out, now=1000.0 + 3600)
    assert segundo is None
    assert len(list(out.glob("json-*.zip"))) == 1


def test_json_mantem_apenas_os_7_mais_recentes(tmp_path):
    scan_path = tmp_path / "scanner_last.json"
    scan_path.write_text("{}", encoding="utf-8")
    out = tmp_path / "backups"
    paths = {"scanner_last": scan_path}
    for i in range(10):
        db_backup.fazer_backup_json_se_necessario(
            paths, out, now=1000.0 + i * 21 * 3600)
    assert len(list(out.glob("json-*.zip"))) == db_backup._MANTER


# ── Backup de notas_historico.sqlite3 e limpeza em erro ─────

def test_notas_backup_cria_respeita_janela_e_rotaciona(tmp_path):
    notas_db = tmp_path / "notas_historico.sqlite3"
    _cria_db(notas_db)
    out = tmp_path / "backups"

    primeiro = db_backup.fazer_backup_notas_se_necessario(notas_db, out, now=1000.0)
    assert primeiro is not None
    assert primeiro.name.startswith("notas_historico-")
    assert primeiro.suffix == ".sqlite3"
    conn = sqlite3.connect(str(primeiro))
    assert conn.execute("SELECT x FROM t").fetchone() == (1,)
    conn.close()

    # Dentro da janela de 20h não duplica
    assert db_backup.fazer_backup_notas_se_necessario(
        notas_db, out, now=1000.0 + 3600) is None

    # Rotaciona em _MANTER
    for i in range(1, 10):
        db_backup.fazer_backup_notas_se_necessario(
            notas_db, out, now=1000.0 + i * 21 * 3600)
    assert len(list(out.glob("notas_historico-*.sqlite3"))) == db_backup._MANTER


def test_backup_sqlite_falho_nao_deixa_arquivo_parcial(tmp_path):
    corrompido = tmp_path / "public_site.db"
    corrompido.write_bytes(b"nao e um banco sqlite valido")
    out = tmp_path / "backups"

    assert db_backup.fazer_backup_se_necessario(corrompido, out, now=1000.0) is None
    assert list(out.glob("public_site-*.db")) == []


# ── idade_dos_backups (/api/health + alerta de backup atrasado) ─────

def test_idade_sem_nenhum_backup_e_tudo_none(tmp_path):
    out = tmp_path / "backups"
    assert db_backup.idade_dos_backups(out, now=1000.0) == {
        "banco": None, "notas": None, "json": None}


def test_idade_so_do_grupo_que_tem_backup(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    db_backup.fazer_backup_se_necessario(db, out, now=1000.0)

    idades = db_backup.idade_dos_backups(out, now=1000.0 + 5 * 3600)
    assert idades["banco"] == 5.0
    assert idades["notas"] is None
    assert idades["json"] is None


def test_idade_usa_o_mais_recente_do_grupo(tmp_path):
    db = tmp_path / "x.db"
    _cria_db(db)
    out = tmp_path / "backups"
    db_backup.fazer_backup_se_necessario(db, out, now=1000.0)
    db_backup.fazer_backup_se_necessario(db, out, now=1000.0 + 21 * 3600)

    idades = db_backup.idade_dos_backups(out, now=1000.0 + 21 * 3600 + 3600)
    assert idades["banco"] == 1.0



# ── dados da coleta (01/01/2027) ────────────────────────────────────

def _bancos_da_coleta(raiz):
    for _, origem in db_backup._DA_COLETA:
        arq = raiz / origem
        arq.parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(arq)
        c.execute("CREATE TABLE t (x)")
        c.execute("INSERT INTO t VALUES (7)")
        c.commit()
        c.close()


def test_backup_da_coleta_copia_os_tres_bancos_e_abre(tmp_path, monkeypatch):
    monkeypatch.setattr(db_backup._paths, "DATA_DIR", tmp_path)
    _bancos_da_coleta(tmp_path)
    out = tmp_path / "bk"
    feitos = db_backup.fazer_backup_coleta_se_necessario(out, now=1_800_000_000.0)
    assert len(feitos) == 3
    for f in feitos:
        c = sqlite3.connect(f)
        assert c.execute("SELECT x FROM t").fetchone() == (7,)
        c.close()
    assert db_backup.fazer_backup_coleta_se_necessario(out, now=1_800_000_000.0 + 3600) == []
    assert db_backup.idade_dos_backups_da_coleta(out, now=1_800_000_000.0 + 7200) == {
        "livro": 2.0, "mercado": 2.0, "vendas_dia": 2.0}
    for d in range(1, 10):
        db_backup.fazer_backup_coleta_se_necessario(out, now=1_800_000_000.0 + d * 86400)
    assert len(list(out.glob("coleta_livro-*.sqlite3"))) == db_backup._MANTER


def test_backup_da_coleta_sem_bancos_nao_faz_nada(tmp_path, monkeypatch):
    monkeypatch.setattr(db_backup._paths, "DATA_DIR", tmp_path)
    assert db_backup.fazer_backup_coleta_se_necessario(tmp_path / "bk") == []


def test_os_caminhos_sao_os_que_a_coleta_usa(tmp_path, monkeypatch):
    """Um banco que mude de lugar deixaria a cópia vazia em silêncio."""
    from lodout import fonte_csmarket, fonte_skinstrack, vendas_dia
    monkeypatch.setattr(db_backup._paths, "DATA_DIR", tmp_path)
    usados = {fonte_csmarket._arq_livro_diario(), fonte_skinstrack._pasta() / "historico.sqlite3",
              tmp_path / "csgotrader" / "vendas_dia.sqlite3"}
    assert {tmp_path / o for _, o in db_backup._DA_COLETA} == usados
    assert "vendas_dia.sqlite3" in open(vendas_dia.__file__, encoding="utf-8").read()
