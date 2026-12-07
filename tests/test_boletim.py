from datetime import date

from radar_dp.boletim import (RODAPE, SEM_NOVIDADES, carregar, formatar_email, formatar_markdown,
                              formatar_telegram, salvar, ultimo_salvo)
from radar_dp.modelos import Boletim, ItemBruto, ItemResumido

D = date(2026, 12, 7)


def ir(titulo="Portaria X", resumo="Resumo.", pratica="Muda algo.", n=0, fonte="DOU", orgao="MTE"):
    item = ItemBruto(fonte, titulo, orgao, D, f"https://fonte/{n}?a=1&b=2", "texto")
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
    assert "Resumo." in msg and "<b>Na prática:</b> Muda algo." in msg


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


def boletim_misto():
    return Boletim(D, [
        ir("Nova versão do leiaute", n=1, fonte="eSocial", orgao="eSocial"),
        ir("Portaria sobre ponto", n=2, fonte="DOU", orgao="Ministério do Trabalho e Emprego/Gabinete"),
        ir("Prazo da DCTFWeb", n=3, fonte="eSocial", orgao="eSocial"),
    ], [])


def test_telegram_agrupa_por_fonte_numera_e_conta():
    msg = "".join(formatar_telegram(boletim_misto()))
    assert "3 novidades" in msg
    assert msg.count("<b>eSocial</b>") == 1 and msg.count("<b>Diário Oficial da União</b>") == 1
    # os dois itens do eSocial ficam juntos, na ordem em que apareceram
    assert msg.index("Nova versão do leiaute") < msg.index("Prazo da DCTFWeb") < msg.index("Portaria sobre ponto")
    assert "1." in msg and "3." in msg
    assert "Ministério do Trabalho e Emprego/Gabinete" in msg  # órgão do ato do DOU aparece


def test_telegram_link_do_site_no_rodape():
    msg = "".join(formatar_telegram(boletim_misto(), site_url="https://u.github.io/radar-dp/"))
    assert 'href="https://u.github.io/radar-dp/"' in msg


def test_email_agrupa_destaca_e_tem_botao():
    assunto, texto, html = formatar_email(boletim_misto(), site_url="https://u.github.io/radar-dp/")
    assert assunto == "Radar DP — 07/12/2026 (3 novidades)"
    assert "3 novidades em 2 fontes" in html
    assert html.count(">eSocial<") == 1 and html.count(">Diário Oficial da União<") == 1
    assert html.count("Ler na fonte oficial") == 3
    assert "Na prática" in html and "https://u.github.io/radar-dp/" in html
    assert html.index("Nova versão do leiaute") < html.index("Prazo da DCTFWeb") < html.index("Portaria sobre ponto")
    assert "ESOCIAL" in texto and "1. Nova versão do leiaute" in texto


def test_email_aviso_em_destaque():
    html = formatar_email(Boletim(D, [], ["Fonte DOU indisponível hoje."]))[2]
    assert "Fonte DOU indisponível hoje." in html and "#fff4e5" in html.lower()


def test_telegram_personalizado_com_assistente():
    msg = formatar_telegram(boletim_misto(), assistente="Claudinha do RH")[0]
    assert msg.startswith("☀️ <b>Bom dia! Aqui é a Claudinha do RH</b>")
    assert "Radar DP" in msg and "3 novidades" in msg
    assert "— Claudinha do RH" in "".join(formatar_telegram(boletim_misto(), assistente="Claudinha do RH"))


def test_email_personalizado_com_assistente():
    _, texto, html = formatar_email(boletim_misto(), assistente="Claudinha do RH")
    assert "Bom dia! Aqui é a Claudinha do RH" in html and "Bom dia! Aqui é a Claudinha do RH" in texto


def test_sem_assistente_nao_tem_saudacao():
    assert "Bom dia" not in "".join(formatar_telegram(boletim_misto()))


def boletim_com_semana():
    return Boletim(D, [ir("Diária", n=1)], [], semana=[
        ir("Semanal eSocial", n=2, fonte="eSocial", orgao="eSocial"),
        ir("Semanal DOU", n=3)], semana_inicio=date(2026, 11, 30), destaques_semana=["Destaque & um"])


def test_telegram_semana_em_mensagem_separada():
    partes = formatar_telegram(boletim_com_semana())
    assert "Resumo da semana" not in partes[0] and "Diária" in partes[0]
    semanal = "".join(partes[1:])
    assert "🗓️ <b>Resumo da semana passada</b>" in semanal and "30/11 a 06/12" in semanal
    assert "Destaque &amp; um" in semanal and "Semanal eSocial" in semanal and "Semanal DOU" in semanal


def test_telegram_sem_semana_nao_tem_resumo():
    assert "Resumo da semana" not in "".join(formatar_telegram(boletim_misto()))


def test_email_com_semana():
    assunto, texto, html = formatar_email(boletim_com_semana())
    assert assunto == "Radar DP — 07/12/2026 (1 novidade + resumo da semana)"
    assert "Resumo da semana passada" in html and "30/11 a 06/12" in html and "Semanal DOU" in html
    assert html.index("Diária") < html.index("Resumo da semana passada")
    assert "RESUMO DA SEMANA PASSADA" in texto


def test_markdown_com_semana():
    md = formatar_markdown(boletim_com_semana())
    assert "## Resumo da semana passada (30/11 a 06/12)" in md and "Semanal eSocial" in md


def test_semana_grande_divide_sem_quebrar_html():
    import re
    semana = [ir(f"Item & <{i}> " + "x" * 200, pratica="p" * 200, n=i, fonte=f"F{i % 3}") for i in range(80)]
    b = Boletim(D, [], [], semana=semana, semana_inicio=date(2026, 11, 30), destaques_semana=["d"] * 5)
    partes = formatar_telegram(b)
    assert len(partes) > 2 and all(len(p) <= 4096 for p in partes)
    assert sum(p.count("<a href") for p in partes) == 80
    for p in partes:
        assert p.count("<a ") == p.count("</a>") and p.count("<b>") == p.count("</b>")
        assert not re.search(r"&(?!amp;|lt;|gt;|quot;|#x27;)", p)
