import sqlite3
from dataclasses import replace
from pathlib import Path

from radar_dp.acervo.fatiar import Trecho
from radar_dp.acervo.montar import NormaAcervo, PastaAcervo, gerar_sql, main, montar_trechos
from radar_dp.config import carregar_config

LEIS = Path(__file__).parent / "fixtures" / "leis"
CFG = replace(
    carregar_config(Path("config.yaml")),
    acervo_normas=[
        NormaAcervo("CLT", "federal/decretos-lei/1943/del-5452-1943-05-01.md", None),
        NormaAcervo("CF", "constituicao.md", (7, 11)),
        NormaAcervo("Lei X", "federal/leis-ordinarias/1990/nao-existe.md", None),
    ],
    acervo_pastas=[PastaAcervo("TST", "jurisprudencia/tst/sumulas"),
                   PastaAcervo("TST", "jurisprudencia/tst/nao-existe")],
)


def _banco(sql: str) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.executescript(sql)
    return con


def test_montar_com_fixtures():
    trechos, avisos = montar_trechos(LEIS, CFG)
    apelidos = {t.apelido for t in trechos}
    assert apelidos == {"CLT", "CF", "TST"}
    assert not any(t.apelido == "CF" and t.rotulo.startswith("ADCT") for t in trechos)
    assert {t.rotulo for t in trechos if t.apelido == "TST"} == {"Súmula nº 1", "Súmula nº 10"}
    assert avisos == ["Arquivo ausente no acervo: federal/leis-ordinarias/1990/nao-existe.md",
                      "Pasta ausente no acervo: jurisprudencia/tst/nao-existe"]


def test_sql_roda_no_sqlite_com_fts5():
    trechos, _ = montar_trechos(LEIS, CFG)
    con = _banco(gerar_sql(trechos))
    rotulos = [r[0] for r in con.execute("SELECT rotulo FROM trechos WHERE trechos MATCH 'ferias' "
                                         "ORDER BY bm25(trechos) LIMIT 10")]
    assert "Art. 130" in rotulos
    total = con.execute("SELECT count(*) FROM trechos").fetchone()[0]
    assert total == len(trechos)


def test_sql_recria_a_tabela():
    sql = gerar_sql([Trecho("A", "N", "Art. 1º", "x", "https://l", "2026-01-01")])
    assert sql.startswith("DROP TABLE IF EXISTS trechos;")
    assert "BEGIN" not in sql.upper() and "COMMIT" not in sql.upper()
    con = _banco(sql)
    con.executescript(sql)  # rodar duas vezes não duplica
    assert con.execute("SELECT count(*) FROM trechos").fetchone()[0] == 1


def test_sql_escapa_aspas():
    texto = "D'Ávila disse: 'olá'; DROP TABLE x; --\nlinha 2"
    con = _banco(gerar_sql([Trecho("A", "N", "Art. 1º", texto, "https://l", "")]))
    assert con.execute("SELECT texto FROM trechos").fetchone()[0] == texto


def test_cli_gera_arquivo(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(Path("config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    saida = tmp_path / "acervo.sql"
    assert main(["--leis", str(LEIS), "--config", str(cfg), "--saida", str(saida)]) == 0
    assert "trechos" in capsys.readouterr().out
    assert "Art. 130" in saida.read_text(encoding="utf-8")


def test_cli_sem_trechos_sai_com_1(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(Path("config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["--leis", str(tmp_path), "--config", str(cfg), "--saida", str(tmp_path / "a.sql")]) == 1
    assert not (tmp_path / "a.sql").exists()


def test_cli_caminhos_lista_config(capsys):
    assert main(["--caminhos", "--config", "config.yaml"]) == 0
    linhas = capsys.readouterr().out.splitlines()
    assert linhas[0] == "federal/decretos-lei/1943/del-5452-1943-05-01.md"
    assert "constituicao.md" in linhas
    assert "jurisprudencia/tst/sumulas/" in linhas


def test_link_do_planalto_com_ancora_do_artigo():
    cfg = replace(CFG, acervo_normas=[
        NormaAcervo("CLT", "federal/decretos-lei/1943/del-5452-1943-05-01.md", None,
                    "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm"),
    ], acervo_pastas=[])
    trechos, _ = montar_trechos(LEIS, cfg)
    links = {t.rotulo: t.link for t in trechos}
    assert links["Art. 130"] == "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm#art130"


def test_ancora_do_planalto():
    from radar_dp.acervo.montar import ancora_planalto
    assert ancora_planalto("Art. 130-A (parte 2)") == "#art130a"
    assert ancora_planalto("Art. 7º") == "#art7"
    assert ancora_planalto("ADCT Art. 10") == ""
    assert ancora_planalto("Súmula nº 1") == ""


def test_config_le_link_do_planalto():
    cfg = carregar_config(Path("config.yaml"))
    clt = next(n for n in cfg.acervo_normas if n.apelido == "CLT")
    assert clt.planalto == "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm"
    assert all(n.planalto and n.planalto.startswith("https://www.planalto.gov.br/") for n in cfg.acervo_normas)
