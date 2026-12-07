from datetime import date

from radar_dp.boletim import salvar
from radar_dp.ia import ErroIA
from radar_dp.modelos import Boletim, ItemBruto, ItemResumido
from radar_dp.semanal import gerar_destaques, montar_semana, primeiro_dia_util_da_semana, semana_anterior


def bruto(n, d=date(2026, 12, 2), fonte="eSocial"):
    return ItemBruto(fonte, f"Notícia {n}", fonte, d, f"https://fonte/{n}", "texto")


def test_semana_anterior_vai_de_segunda_a_domingo():
    assert semana_anterior(date(2026, 12, 7)) == (date(2026, 11, 30), date(2026, 12, 6))
    assert semana_anterior(date(2026, 12, 8)) == (date(2026, 11, 30), date(2026, 12, 6))


def test_primeiro_dia_util_da_semana():
    assert primeiro_dia_util_da_semana(date(2026, 12, 7))        # segunda comum
    assert not primeiro_dia_util_da_semana(date(2026, 12, 8))    # terça
    assert not primeiro_dia_util_da_semana(date(2026, 12, 5))    # sábado
    assert primeiro_dia_util_da_semana(date(2026, 11, 3))        # 02/11 (Finados) caiu numa segunda


def test_destaques_lista_curta():
    out = gerar_destaques([ItemResumido(bruto(1), "r", "p")], lambda p: '["A", "B"]')
    assert out == ["A", "B"]


def test_destaques_falha_vira_lista_vazia():
    def falha(p):
        raise ErroIA("x")
    assert gerar_destaques([ItemResumido(bruto(1), "r", "p")], falha) == []
    assert gerar_destaques([ItemResumido(bruto(1), "r", "p")], lambda p: "não é json") == []


def test_destaques_sem_itens_nao_chama_ia():
    def nunca(p):
        raise AssertionError
    assert gerar_destaques([], nunca) == []


def test_destaques_no_maximo_cinco():
    assert len(gerar_destaques([ItemResumido(bruto(1), "r", "p")], lambda p: '["1","2","3","4","5","6","7"]')) == 5


def test_montar_semana_reaproveita_resumo_ja_feito(tmp_path):
    ja = ItemResumido(bruto(1), "resumo antigo", "pratica antiga")
    salvar(Boletim(date(2026, 12, 2), [ja], [], True, True), tmp_path)
    prompts = []

    def ia(p):
        prompts.append(p)
        if "Publicações:" in p:
            return '[{"indice":0,"relevante":true,"resumo":"novo","na_pratica":"np"}]'
        return '["Destaque"]'
    itens, destaques, avisos = montar_semana(date(2026, 12, 7), tmp_path, [bruto(1), bruto(2)], ia)
    assert [i.item.link for i in itens] == ["https://fonte/1", "https://fonte/2"]
    assert itens[0].resumo == "resumo antigo" and itens[1].resumo == "novo"
    assert "Notícia 1" not in "".join(p for p in prompts if "Publicações:" in p)  # não resumiu de novo
    assert destaques == ["Destaque"] and avisos == []


def test_montar_semana_ignora_itens_fora_da_semana(tmp_path):
    fora = bruto(9, d=date(2026, 12, 7))
    itens, _, _ = montar_semana(date(2026, 12, 7), tmp_path, [fora],
                                lambda p: '[{"indice":0,"relevante":true,"resumo":"r","na_pratica":"p"}]')
    assert itens == []
