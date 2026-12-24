from datetime import date, timedelta
from html import escape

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


# ---------- prazos ----------
from radar_dp.modelos import AlertaPrazo  # noqa: E402


def alerta(**k):
    base = {"obrigacao": "FGTS Digital", "vencimento": D, "limite_pratico": D, "dias_uteis": 0,
            "base_legal": "Lei 8.036/1990", "link": "https://gov.br/x"}
    return AlertaPrazo(**(base | k))


def test_telegram_mostra_prazos_antes_das_noticias():
    msg = "".join(formatar_telegram(Boletim(D, [ir()], [], prazos=[alerta()])))
    assert "⏰ <b>Prazos próximos</b>" in msg
    assert msg.index("⏰") < msg.index(escape(ir().item.titulo))
    assert "vence " + D.strftime("%d/%m") + " (hoje)" in msg and 'href="https://gov.br/x"' in msg
    assert "Base legal: Lei 8.036/1990" in msg


def test_contagem_e_feriado_local():
    msg = "".join(formatar_telegram(Boletim(D, [], [], prazos=[
        alerta(dias_uteis=1),
        alerta(obrigacao="DCTFWeb", dias_uteis=3, limite_pratico=D - timedelta(days=1))])))
    assert "amanhã (próximo dia útil)" in msg and "em 3 dias úteis" in msg
    assert "📌 Feriado local: deixe pronto até " + (D - timedelta(days=1)).strftime("%d/%m") in msg


def test_prazo_escapa_html():
    msg = "".join(formatar_telegram(Boletim(D, [], [], prazos=[alerta(obrigacao="A <b> & B")])))
    assert "A &lt;b&gt; &amp; B" in msg


def test_telegram_muitos_prazos_respeita_limite():
    prazos = [alerta(obrigacao=f"Obrigação {i} " + "x" * 300) for i in range(30)]
    partes = formatar_telegram(Boletim(D, [ir()], [], prazos=prazos))
    assert all(len(p) <= 4096 for p in partes)
    assert sum(p.count("Obrigação ") for p in partes) == 30


def test_email_assunto_e_caixa_de_prazos():
    assunto, texto, html = formatar_email(Boletim(D, [], [], prazos=[alerta(), alerta(obrigacao="DCTFWeb")]))
    assert "⏰ 2 prazos" in assunto and "#fff8e1" in html and "FGTS Digital" in texto
    assert "PRAZOS PRÓXIMOS" in texto and 'href="https://gov.br/x"' in html
    assunto1, _, _ = formatar_email(Boletim(D, [], [], prazos=[alerta()]))
    assert assunto1.endswith("⏰ 1 prazo")


def test_markdown_tem_secao_de_prazos():
    md = formatar_markdown(Boletim(D, [ir()], [], prazos=[alerta(obrigacao="Prazo [x]")]))
    assert "## ⏰ Prazos próximos" in md and r"Prazo \[x\]" in md and "(https://gov.br/x)" in md
    assert md.index("Prazos próximos") < md.index("## [")


def test_sem_prazos_nada_muda():
    b = Boletim(D, [ir()], [])
    assert "⏰" not in "".join(formatar_telegram(b))
    assunto, texto, html = formatar_email(b)
    assert "⏰" not in assunto + texto + html and "⏰" not in formatar_markdown(b)


def test_vencimento_em_fim_de_semana_nao_fala_em_feriado():
    sab, sex = date(2026, 12, 5), date(2026, 12, 4)
    msg = "".join(formatar_telegram(Boletim(sex, [], [], prazos=[alerta(vencimento=sab, limite_pratico=sex)])))
    assert "Feriado local" not in msg and "fim de semana" in msg
    assert "(hoje)" not in msg and "prazo prático: hoje" in msg


def test_feriado_local_usa_prazo_pratico():
    ter, seg = date(2028, 8, 15), date(2028, 8, 14)
    msg = "".join(formatar_telegram(Boletim(seg, [], [], prazos=[alerta(vencimento=ter, limite_pratico=seg)])))
    assert "📌 Feriado local: deixe pronto até 14/08." in msg and "prazo prático: hoje" in msg


# ---------- visual "Claudinha" ----------

def test_telegram_primeira_novidade_aberta_e_as_demais_recolhidas():
    msg = "".join(formatar_telegram(boletim_misto()))
    assert msg.count("<blockquote>") == 1 and msg.count("<blockquote expandable>") == 2
    assert msg.index("<blockquote>") < msg.index("<blockquote expandable>")
    assert msg.count("</blockquote>") == 3


def test_telegram_grande_nunca_corta_blockquote():
    for p in formatar_telegram(boletim_com_n_itens(60)):
        assert p.count("<blockquote") == p.count("</blockquote>")


def test_teclado_do_boletim_tem_prazos_pergunta_e_site():
    from radar_dp.boletim import teclado_telegram
    assert teclado_telegram("https://s/") == [
        [{"text": "⏰ Meus prazos", "callback_data": "r:prazos"},
         {"text": "💬 Fazer uma pergunta", "callback_data": "r:perguntar"}],
        [{"text": "🌐 Ver no site", "url": "https://s/"}]]
    assert len(teclado_telegram("")) == 1


def test_email_mostra_a_personagem_so_com_assistente():
    assert 'src="cid:claudinha"' in formatar_email(boletim_misto(), assistente="Claudinha do RH")[2]
    assert "cid:" not in formatar_email(boletim_misto())[2]


def test_email_se_ajusta_ao_celular():
    assert '<meta name="viewport" content="width=device-width,initial-scale=1">' in formatar_email(boletim_misto())[2]
