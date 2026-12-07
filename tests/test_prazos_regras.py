from pathlib import Path

import pytest
import yaml

from radar_dp.prazos.regras import carregar_regras

RAIZ = Path(__file__).resolve().parent.parent

BASE = {"id": "x", "obrigacao": "X", "esfera": "governo", "tipo": "mensal_dia",
        "parametros": {"dia": 20}, "base_legal": "Lei 1", "link": "https://gov.br", "validado": False}


def _escrever(tmp_path, regras):
    caminho = tmp_path / "p.yaml"
    caminho.write_text(yaml.safe_dump(regras, allow_unicode=True), encoding="utf-8")
    return caminho


def test_carrega_arquivo_real_e_todas_comecam_nao_validadas():
    regras = carregar_regras(RAIZ / "data" / "prazos.yaml")
    ids = {r.id for r in regras}
    assert {"esocial-periodicos", "fgts-digital", "dctfweb", "darf-contribuicoes",
            "salario", "decimo-terceiro-1", "decimo-terceiro-2",
            "transparencia-salarial", "ferias"} <= ids
    assert all(not r.validado for r in regras)
    assert all(r.base_legal and r.link.startswith("http") for r in regras)


def test_defaults_de_ajuste_e_dias_uteis(tmp_path):
    [r] = carregar_regras(_escrever(tmp_path, [BASE]))
    assert r.ajuste == "nenhum" and r.dias_uteis == "nacional" and r.observacao == ""
    assert r.parametros == {"dia": 20}


@pytest.mark.parametrize("quebra", [
    {"tipo": "semanal"}, {"link": ""}, {"base_legal": ""},
    {"link": "javascript:alert(1)"}, {"ajuste": "talvez"}, {"parametros": {}},
    {"esfera": "outra"}, {"dias_uteis": "lunar"}, {"parametros": {"dia": 40}},
    {"tipo": "datas", "parametros": {"datas": ["31/03/2027"]}},
])
def test_regra_invalida_falha_com_id(tmp_path, quebra):
    with pytest.raises(ValueError, match="x"):
        carregar_regras(_escrever(tmp_path, [BASE | quebra]))


def test_id_repetido_falha(tmp_path):
    with pytest.raises(ValueError, match="x"):
        carregar_regras(_escrever(tmp_path, [BASE, BASE]))


def test_validado_precisa_ser_booleano(tmp_path):
    with pytest.raises(ValueError, match="x"):
        carregar_regras(_escrever(tmp_path, [BASE | {"validado": "sim"}]))
