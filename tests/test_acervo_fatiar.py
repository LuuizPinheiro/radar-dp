from pathlib import Path

from radar_dp.acervo.fatiar import Trecho, fatiar_documento, fatiar_norma

LEIS = Path(__file__).parent / "fixtures" / "leis"
CLT = (LEIS / "federal/decretos-lei/1943/del-5452-1943-05-01.md").read_text(encoding="utf-8")
CF = (LEIS / "constituicao.md").read_text(encoding="utf-8")
SUMULA = (LEIS / "jurisprudencia/tst/sumulas/sumula-10.md").read_text(encoding="utf-8")


def _por_rotulo(trechos: list[Trecho]) -> dict[str, Trecho]:
    return {t.rotulo: t for t in trechos}


def test_fatia_clt_por_artigo():
    t = _por_rotulo(fatiar_norma(CLT, "CLT"))["Art. 130"]
    assert "30 (trinta) dias corridos" in t.texto and "§ 2º" in t.texto
    assert "Art. 131" not in t.texto
    assert t.apelido == "CLT" and t.norma == "Decreto-Lei nº 5.452 de 01/05/1943"
    assert t.link == "https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452"
    assert t.data_texto == "2026-10-13"


def test_texto_comeca_no_artigo_sem_negrito():
    t = _por_rotulo(fatiar_norma(CLT, "CLT"))["Art. 129"]
    assert t.texto.startswith("Art. 129. Todo empregado") and "**" not in t.texto


def test_artigos_do_decreto_que_aprova_a_clt_sao_descartados():
    trechos = fatiar_norma(CLT, "CLT")
    arts1 = [t for t in trechos if t.rotulo == "Art. 1º"]
    assert len(arts1) == 1 and "Esta Consolidação estatui" in arts1[0].texto
    assert len({t.rotulo for t in trechos}) == len(trechos)


def test_artigo_termina_no_titulo_seguinte():
    t = _por_rotulo(fatiar_norma(CLT, "CLT"))["Art. 2º"]
    assert "CAPÍTULO" not in t.texto


def test_fatia_artigo_com_sufixo_e_ignora_revogado():
    rotulos = _por_rotulo(fatiar_norma(CLT, "CLT"))
    assert "Art. 130-A" not in rotulos and "Art. 128" not in rotulos
    assert "Art. 131" in rotulos


def test_fatia_artigo_grande_em_partes():
    trechos = [t for t in fatiar_norma(CLT, "CLT", max_chars=300) if t.rotulo.startswith("Art. 130")]
    assert all(len(t.texto) <= 300 for t in trechos)
    assert [t.rotulo for t in trechos][:2] == ["Art. 130 (parte 1)", "Art. 130 (parte 2)"]
    assert "§ 2º" in " ".join(t.texto for t in trechos)


def test_fatia_cf_so_arts_7_a_11():
    trechos = fatiar_norma(CF, "CF", artigos=(7, 11))
    base = list(dict.fromkeys(t.rotulo.split(" (parte")[0] for t in trechos))
    assert base == ["Art. 7º", "Art. 8º", "Art. 9º", "Art. 10", "Art. 11"]
    assert trechos[0].rotulo == "Art. 7º (parte 1)"   # art. 7º passa de 4.000 caracteres
    assert "trabalhadores urbanos e rurais" in trechos[0].texto
    t = trechos[0]
    assert t.norma == "Constituição Federal de 1988"
    assert t.link.startswith("https://www.planalto.gov.br/ccivil_03/constituicao/")
    assert t.data_texto == "2026-10-20"


def test_cf_adct_tem_rotulo_proprio():
    rotulos = [t.rotulo for t in fatiar_norma(CF, "CF")]
    assert "Art. 6º" in rotulos and "ADCT Art. 6º" in rotulos


def test_fatia_sumula():
    [t] = fatiar_documento(SUMULA, "TST")
    assert t.rotulo == "Súmula nº 10"
    assert t.link == "https://www.tst.jus.br/documents/10157/63003/Livro-Internet.pdf"
    assert "PROFESSOR" in t.texto and t.data_texto == "2026-10-15"


def test_formatos_alternativos_de_artigo():
    md = ("---\ntitulo: \"Lei X\"\nfonte: \"https://normas.leg.br/x\"\nbaixado_em: 2026-10-13\n---\n# Lei X\n\n"
          "**Art**. 1º A gratificação será paga até 20 de dezembro.\n\n"
          "**Art**. 10 o empregador pagará metade.\n\n"
          "**Art.5-G.** Texto do cinco-G.\n\n"
          "**Art. 7º-A** Texto do sete-A.\n")
    t = _por_rotulo(fatiar_norma(md, "X"))
    assert set(t) == {"Art. 1º", "Art. 10", "Art. 5º-G", "Art. 7º-A"}  # rótulo normalizado
    assert t["Art. 1º"].texto == "Art. 1º A gratificação será paga até 20 de dezembro."
    assert "o empregador" in t["Art. 10"].texto


def test_documento_gigante_e_limitado():
    md = ("---\ntitulo: \"Súmula nº 463 do TST\"\nfonte: \"https://tst\"\n---\n# Súmula nº 463 do TST\n\n"
          + "\n".join("linha de texto " * 20 for _ in range(200)))
    trechos = fatiar_documento(md, "TST")
    assert len(trechos) == 3 and all(len(t.texto) <= 4000 for t in trechos)
