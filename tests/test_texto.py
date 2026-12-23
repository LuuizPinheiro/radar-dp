from radar_dp.texto import contem_algum


def test_sigla_casa_so_a_palavra_inteira():
    assert not contem_algum("Condições gerais das empresas federais", ["RAIS"])
    assert contem_algum("Entrega da RAIS 2026", ["RAIS"]) and contem_algum("(eSocial)", ["eSocial"])


def test_termo_casa_no_inicio_da_palavra():
    assert contem_algum("Contribuições previdenciárias", ["previdenciári"])
    assert not contem_algum("Curso de subtrabalho", ["trabalh"])
    assert contem_algum("Pagamento do 13º salário", ["13º"])
