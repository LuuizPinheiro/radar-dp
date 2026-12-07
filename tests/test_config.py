from pathlib import Path

from radar_dp.config import Segredos, carregar_config


def test_segredos_listas():
    s = Segredos.do_ambiente({"TELEGRAM_CHAT_IDS": " 1, 2 ,", "EMAIL_DESTINATARIOS": "a@x.com"})
    assert s.telegram_chat_ids == ["1", "2"]
    assert s.email_destinatarios == ["a@x.com"]
    assert s.gemini_key is None


def test_segredos_vazio_vira_none():
    s = Segredos.do_ambiente({"GEMINI_API_KEY": "  "})
    assert s.gemini_key is None and s.telegram_chat_ids == []


def test_config_exemplo_carrega():
    c = carregar_config(Path("config.yaml"))
    assert c.uf == "PR" and c.municipio == "Francisco Beltrão"
    assert [p.nome for p in c.provedores] == ["gemini", "groq"]
    assert any(f.tipo == "dou" for f in c.fontes)
    assert "eSocial" in c.palavras_chave


def test_config_tem_site_url():
    assert carregar_config(Path("config.yaml")).site_url == "https://luuizpinheiro.github.io/radar-dp/"


def test_config_tem_assistente():
    assert carregar_config(Path("config.yaml")).assistente == "Claudinha do RH"


def test_bloco_prazos_padrao_e_lido(tmp_path):
    texto = Path("config.yaml").read_text(encoding="utf-8")
    c = carregar_config(Path("config.yaml"))
    assert c.prazos_antecedencia == [3, 1, 0] and "08-15" in c.feriados_locais
    import yaml
    dados = yaml.safe_load(texto)
    dados.pop("prazos", None)
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    sem = carregar_config(tmp_path / "c.yaml")
    assert sem.prazos_antecedencia == [3, 1, 0] and sem.feriados_locais == []
    dados["prazos"] = {"antecedencia": [5, 0], "feriados_locais": ["12-14"]}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    com = carregar_config(tmp_path / "c.yaml")
    assert com.prazos_antecedencia == [5, 0] and com.feriados_locais == ["12-14"]


def test_antecedencia_invalida_usa_padrao(tmp_path):
    import yaml
    dados = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    dados["prazos"] = {"antecedencia": ["três"], "feriados_locais": []}
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(dados, allow_unicode=True), encoding="utf-8")
    assert carregar_config(tmp_path / "c.yaml").prazos_antecedencia == [3, 1, 0]


def test_config_le_acervo():
    c = carregar_config(Path("config.yaml"))
    assert len(c.acervo_normas) > 15
    assert c.acervo_normas[0].apelido == "CLT"
    cf = next(n for n in c.acervo_normas if n.apelido == "CF")
    assert cf.caminho == "constituicao.md" and cf.artigos == (7, 11)
    assert {p.caminho for p in c.acervo_pastas} == {"jurisprudencia/tst/sumulas",
                                                   "jurisprudencia/tst/orientacoes-jurisprudenciais"}
    assert c.acervo_repositorio == "https://github.com/ctresb/leis.git"


def test_modelo_gemini_atualizado():
    assert carregar_config(Path("config.yaml")).provedores[0].modelo == "gemini-3.5-flash-lite"
