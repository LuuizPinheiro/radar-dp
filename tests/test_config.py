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
