from datetime import date

from radar_dp.boletim import (RODAPE, SEM_NOVIDADES, carregar, formatar_email, formatar_markdown,
                              formatar_telegram, salvar, ultimo_salvo)
from radar_dp.modelos import Boletim, ItemBruto, ItemResumido

D = date(2026, 12, 7)


def ir(titulo="Portaria X", resumo="Resumo.", pratica="Muda algo.", n=0):
    item = ItemBruto("DOU", titulo, "MTE", D, f"https://fonte/{n}?a=1&b=2", "texto")
    return ItemResumido(item, resumo, pratica)


def boletim_com_n_itens(n):
    return Boletim(D, [ir(f"Portaria número {i} " + "x" * 150, "r" * 100, "p" * 40, i) for i in range(n)], [])


def test_telegram_escapa_html():
    msg = "".join(formatar_telegram(Boletim(D, [ir(titulo="Lei <A> & B")], [])))
    assert "Lei &lt;A&gt; &amp; B" in msg
    assert 'href="https://fonte/0?a=1&amp;b=2"' in msg
    assert RODAPE in msg and "07/12/2026" in msg


def test_telegram_mostra_resumo_e_na_pratica():
    msg = formatar_telegram(Boletim(D, [ir()], []))[0]
    assert "Resumo." in msg and "Na prática: Muda algo." in msg


def test_telegram_item_sem_resumo_nao_mostra_na_pratica():
    msg = formatar_telegram(Boletim(D, [ir(resumo="", pratica="")], []))[0]
    assert "Na prática" not in msg and "Portaria X" in msg


def test_telegram_divide_sem_cortar_item():
    partes = formatar_telegram(boletim_com_n_itens(60))
    assert len(partes) > 1 and all(len(p) <= 4096 for p in partes)
    assert sum(p.count("<a href") for p in partes) == 60
    assert RODAPE in partes[-1]


def test_sem_itens_diz_sem_novidades():
    assert SEM_NOVIDADES in formatar_telegram(Boletim(D, [], []))[0]
    assert SEM_NOVIDADES == "Sem novidades relevantes hoje."


def test_avisos_aparecem():
    assert "Fonte eSocial indisponível hoje." in formatar_telegram(Boletim(D, [], ["Fonte eSocial indisponível hoje."]))[0]


def test_salvar_carregar_e_ultimo(tmp_path):
    assert ultimo_salvo(tmp_path) is None and carregar(D, tmp_path) is None
    salvar(Boletim(date(2026, 12, 4), [], []), tmp_path)
    salvar(Boletim(date(2026, 12, 7), [ir(titulo="Ação ç")], []), tmp_path)
    assert ultimo_salvo(tmp_path) == date(2026, 12, 7)
    assert carregar(date(2026, 12, 4), tmp_path).data == date(2026, 12, 4)
    assert "Ação ç" in (tmp_path / "2026-12-07.json").read_text(encoding="utf-8")


def test_email_assunto_e_corpos():
    assunto, texto, html = formatar_email(boletim_com_n_itens(2))
    assert assunto == "Radar DP — 07/12/2026 (2 novidades)"
    assert "https://fonte/1?a=1&b=2" in texto and RODAPE in texto
    assert "<html" in html and "&amp;b=2" in html


def test_email_assunto_singular_e_sem_novidades():
    assert formatar_email(boletim_com_n_itens(1))[0] == "Radar DP — 07/12/2026 (1 novidade)"
    assunto, texto, _ = formatar_email(Boletim(D, [], []))
    assert assunto == "Radar DP — 07/12/2026 (sem novidades)" and SEM_NOVIDADES in texto


def test_markdown():
    md = formatar_markdown(Boletim(D, [ir(titulo="Portaria [X]")], ["Fonte DOU indisponível hoje."]))
    assert md.startswith("# Boletim de 07/12/2026")
    assert r"[Portaria \[X\]](https://fonte/0?a=1&b=2)" in md
    assert "Fonte DOU indisponível hoje." in md and RODAPE in md


def test_bloco_gigante_nao_quebra_html():
    import re
    b = Boletim(D, [ir(titulo="T & <x>", resumo="&<" * 5000, pratica="p")], [])
    partes = formatar_telegram(b)
    assert all(len(p) <= 4096 for p in partes)
    for p in partes:
        assert p.count("<a ") == p.count("</a>") and p.count("<b>") == p.count("</b>")
        assert not re.search(r"&(?!amp;|lt;|gt;|quot;|#x27;)", p)
