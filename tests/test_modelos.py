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
