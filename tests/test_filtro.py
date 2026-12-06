from datetime import date, timedelta

from radar_dp.filtro import Vistos, prefiltrar
from radar_dp.modelos import ItemBruto


def item(titulo="t", orgao="o", fonte="DOU", link=None, texto="", data=date(2026, 12, 4)):
    return ItemBruto(fonte, titulo, orgao, data, link or f"https://x/{titulo}", texto)


def test_prefiltro_acento_e_caixa():
    i = item(titulo="Portaria altera regras do ESOCIAL", orgao="Ministério da Saúde")
    assert prefiltrar([i], ["esocial"], []) == [i]


def test_prefiltro_termo_com_acento_no_texto():
    i = item(titulo="Portaria nº 5", texto="dispõe sobre férias coletivas")
    assert prefiltrar([i], ["ferias"], []) == [i]


def test_prefiltro_por_orgao():
    i = item(titulo="Portaria nº 9", orgao="Ministério do Trabalho e Emprego/Gabinete")
    assert prefiltrar([i], [], ["Ministério do Trabalho e Emprego"]) == [i]


def test_prefiltro_descarta_irrelevante():
    assert prefiltrar([item(titulo="Edital de pesca", orgao="MPA")], ["fgts"], ["Ministério do Trabalho e Emprego"]) == []


def test_prefiltro_deixa_passar_fontes_que_nao_sao_dou():
    i = item(titulo="Notícia qualquer", fonte="eSocial")
    assert prefiltrar([i], ["fgts"], []) == [i]


def test_vistos_nao_repete(tmp_path):
    a, b = item("a"), item("b")
    v = Vistos.carregar(tmp_path / "v.json")
    v.marcar([a])
    v.salvar()
    assert Vistos.carregar(tmp_path / "v.json").novos([a, b]) == [b]


def test_vistos_esquece_depois_de_90_dias(tmp_path):
    antigo = item("velho")
    v = Vistos.carregar(tmp_path / "v.json", hoje=date(2026, 1, 1))
    v.marcar([antigo])
    v.salvar()
    v2 = Vistos.carregar(tmp_path / "v.json", hoje=date(2026, 1, 1) + timedelta(days=91))
    v2.salvar()
    assert Vistos.carregar(tmp_path / "v.json").novos([antigo]) == [antigo]
