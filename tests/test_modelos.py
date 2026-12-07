from datetime import date

from radar_dp.modelos import Boletim, ItemBruto, ItemResumido


def test_boletim_ida_e_volta():
    item = ItemBruto("DOU", "Portaria MTE nº 1", "MTE", date(2026, 12, 7), "https://x/1", "texto")
    b = Boletim(date(2026, 12, 7), [ItemResumido(item, "r", "p")], ["aviso"])
    assert Boletim.from_dict(b.to_dict()) == b
    assert b.to_dict()["data"] == "2026-12-07"


def test_boletim_flags_de_envio_padrao_falso():
    b = Boletim(date(2026, 12, 7), [], [])
    assert b.enviado_telegram is False and b.enviado_email is False
    assert Boletim.from_dict({**b.to_dict(), "enviado_email": True}).enviado_email is True


def test_boletim_com_semana_ida_e_volta():
    item = ItemBruto("DOU", "t", "MTE", date(2026, 12, 2), "https://x/2", "")
    b = Boletim(date(2026, 12, 7), [], [], semana=[ItemResumido(item, "r", "p")],
                semana_inicio=date(2026, 11, 30), destaques_semana=["d1"])
    assert Boletim.from_dict(b.to_dict()) == b
    assert Boletim.from_dict({"data": "2026-12-08", "itens": []}).semana == []


def test_boletim_antigo_sem_prazos_carrega():
    assert Boletim.from_dict({"data": "2026-12-08", "itens": []}).prazos == []


def test_boletim_prazos_ida_e_volta():
    from radar_dp.modelos import AlertaPrazo
    a = AlertaPrazo("FGTS Digital", date(2026, 12, 18), date(2026, 12, 17), 1, "Lei 8.036/1990", "https://gov.br/x")
    b = Boletim(date(2026, 12, 15), [], [], prazos=[a])
    assert Boletim.from_dict(b.to_dict()) == b
    assert b.to_dict()["prazos"][0]["vencimento"] == "2026-12-18"
