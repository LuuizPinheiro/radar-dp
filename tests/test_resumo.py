from datetime import date

from radar_dp.ia import ErroIA
from radar_dp.modelos import ItemBruto, ItemResumido
from radar_dp.resumo import AVISO_SEM_RESUMO, resumir

a = ItemBruto("DOU", "Portaria A", "MTE", date(2026, 12, 4), "https://fonte/a", "texto a")
b = ItemBruto("eSocial", "Notícia B", "eSocial", date(2026, 12, 4), "https://fonte/b", "texto b")


def test_resumo_usa_link_da_fonte_mesmo_se_ia_inventar():
    resp = '[{"indice":0,"relevante":true,"resumo":"r","na_pratica":"p","link":"https://falso","titulo":"Outro"}]'
    out, avisos = resumir([a], lambda p: resp)
    assert out == [ItemResumido(a, "r", "p")] and avisos == []


def test_descarta_irrelevante():
    out, _ = resumir([a], lambda p: '[{"indice":0,"relevante":false,"resumo":"","na_pratica":""}]')
    assert out == []


def test_json_invalido_vira_item_sem_resumo():
    out, avisos = resumir([a], lambda p: "desculpe, não consigo")
    assert out == [ItemResumido(a, "", "")] and avisos == [AVISO_SEM_RESUMO]
    assert AVISO_SEM_RESUMO == "Resumo automático indisponível hoje."


def test_erro_ia_vira_item_sem_resumo_e_aviso_unico():
    def falha(p):
        raise ErroIA("cota")
    out, avisos = resumir([a, b], falha, lote=1)
    assert [o.item for o in out] == [a, b] and avisos == [AVISO_SEM_RESUMO]


def test_aceita_cerca_markdown():
    out, _ = resumir([a], lambda p: '```json\n[{"indice":0,"relevante":true,"resumo":"r","na_pratica":"p"}]\n```')
    assert out[0].resumo == "r"


def test_indice_desconhecido_e_ignorado_e_omitido_some():
    out, _ = resumir([a, b], lambda p: '[{"indice":7,"relevante":true,"resumo":"x","na_pratica":"y"},'
                                       '{"indice":1,"relevante":true,"resumo":"rb","na_pratica":"pb"}]')
    assert out == [ItemResumido(b, "rb", "pb")]


def test_lotes_e_prompt_tem_itens_numerados():
    prompts = []

    def fake(p):
        prompts.append(p)
        return "[]"
    resumir([a, b, a], fake, lote=2)
    assert len(prompts) == 2
    assert "[0]" in prompts[0] and "Portaria A" in prompts[0] and "Notícia B" in prompts[0]
    assert "JSON" in prompts[0]


def test_lista_vazia_nao_chama_ia():
    def nunca(p):
        raise AssertionError("não devia chamar")
    assert resumir([], nunca) == ([], [])


def test_resumo_longo_e_cortado():
    longo = "palavra " * 500
    out, _ = resumir([a], lambda p: '[{"indice":0,"relevante":true,"resumo":"%s","na_pratica":"%s"}]' % (longo, longo))
    assert len(out[0].resumo) <= 500 and len(out[0].na_pratica) <= 250
