import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import httpx
import pytest

from radar_dp.boletim import carregar, salvar
from radar_dp.config import Config, Segredos
from radar_dp.executar import eh_dia_util, executar, horario_permitido, main
from radar_dp.ia import ErroIA
from radar_dp.modelos import Boletim, ItemBruto
from radar_dp.resumo import AVISO_SEM_RESUMO

D = date(2026, 12, 7)  # segunda-feira
TG = "https://api.telegram.org/botTOK/sendMessage"
CFG = Config("PR", "Francisco Beltrão", "cooperativa de credito", ["fgts"], [], [], [])
SEG = Segredos("g", None, "TOK", ["99"], "eu@gmail.com", "senha", ["ela@x.com"])
SEG2 = Segredos("g", None, "TOK", ["11", "22"], "eu@gmail.com", "senha", ["ela@x.com"])
ITEM = ItemBruto("eSocial", "Nova versão do eSocial", "eSocial", D, "https://fonte/1", "texto")


class FonteEspia:
    nome = "eSocial"

    def __init__(self, itens=(ITEM,)):
        self.itens = list(itens)
        self.janelas = []

    def coletar(self, desde, ate, cliente):
        self.janelas.append((desde, ate))
        return self.itens


class FakeSMTP:
    enviados = 0

    def __init__(self, *a):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, *a):
        pass

    def send_message(self, msg):
        FakeSMTP.enviados += 1


@pytest.fixture(autouse=True)
def zera_smtp():
    FakeSMTP.enviados = 0


def ia_ok(prompt):
    return '[{"indice":0,"relevante":true,"resumo":"Resumo.","na_pratica":"Atualizar."}]'


def rodar(tmp_path, data=D, fonte=None, gerar_fn=ia_ok, smtp=FakeSMTP, segredos=SEG, enviar=True):
    return executar(data, tmp_path, CFG, segredos, httpx.Client(), fontes=[fonte or FonteEspia()],
                    gerar_fn=gerar_fn, smtp_factory=smtp, enviar=enviar)


def test_dia_util():
    assert eh_dia_util(D)
    assert not eh_dia_util(date(2026, 12, 5))   # sábado
    assert not eh_dia_util(date(2026, 12, 25))  # Natal


def test_fim_de_semana_nao_faz_nada(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200))
    assert rodar(tmp_path, data=date(2026, 12, 5)) is None and not rota.called


def test_feriado_nacional_nao_faz_nada(tmp_path):
    assert rodar(tmp_path, data=date(2026, 12, 25)) is None


def test_fluxo_completo(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    b = rodar(tmp_path)
    assert b.enviado_telegram and b.enviado_email and FakeSMTP.enviados == 1
    assert "Nova versão do eSocial" in json.loads(rota.calls.last.request.content)["text"]
    salvo = carregar(D, tmp_path / "data/boletins")
    assert salvo.itens[0].resumo == "Resumo." and salvo.enviado_telegram
    assert "https://fonte/1" in json.loads((tmp_path / "data/vistos.json").read_text(encoding="utf-8"))


def test_execucao_dupla_nao_reenvia(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    coletas = len(fonte.janelas)
    rodar(tmp_path, fonte=fonte)
    assert rota.call_count == 1 and FakeSMTP.enviados == 1 and len(fonte.janelas) == coletas


def test_reenvia_so_canal_que_faltou(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(side_effect=[httpx.Response(500), httpx.Response(200, json={"ok": True})])
    fonte = FonteEspia()
    b1 = rodar(tmp_path, fonte=fonte)
    coletas = len(fonte.janelas)
    assert not b1.enviado_telegram and b1.enviado_email
    b2 = rodar(tmp_path, fonte=fonte)
    assert b2.enviado_telegram and rota.call_count == 2
    assert FakeSMTP.enviados == 1 and len(fonte.janelas) == coletas


def test_item_ja_visto_nao_volta(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    rodar(tmp_path)
    b = rodar(tmp_path, data=date(2026, 12, 8))
    assert b.itens == []


def test_janela_desde_ultimo_boletim(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    salvar(Boletim(date(2026, 12, 4), [], [], True, True), tmp_path / "data/boletins")
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    assert fonte.janelas[0] == (date(2026, 12, 4), D)  # inclui o dia do último boletim (notícias da tarde)


def test_janela_maxima_de_7_dias(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    salvar(Boletim(date(2026, 10, 1), [], [], True, True), tmp_path / "data/boletins")
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    assert fonte.janelas[0] == (date(2026, 11, 30), D)


def test_sem_historico_olha_um_dia(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    assert fonte.janelas[0] == (date(2026, 12, 6), D)


def test_ia_fora_ainda_envia(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))

    def falha(p):
        raise ErroIA("x")
    b = rodar(tmp_path, gerar_fn=falha)
    assert b.enviado_telegram and AVISO_SEM_RESUMO in b.avisos and b.itens[0].item == ITEM


def test_main_fim_de_semana_retorna_zero_e_gera_site(tmp_path):
    Path(tmp_path / "config.yaml").write_text(Path("config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["--data", "2026-12-05", "--raiz", str(tmp_path)]) == 0
    assert (tmp_path / "site_src/index.md").exists()


def test_log_de_falha_nao_vaza_token(tmp_path, respx_mock, caplog):
    respx_mock.post(TG).mock(return_value=httpx.Response(500))
    with caplog.at_level("ERROR"):
        rodar(tmp_path)
    assert "Telegram" in caplog.text and "TOK" not in caplog.text


def test_item_da_tarde_do_dia_anterior_entra(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    rodar(tmp_path, fonte=FonteEspia(itens=[]))  # boletim de segunda às 06:30, sem nada
    tarde = ItemBruto("MTE", "Publicado segunda à tarde", "MTE", D, "https://fonte/tarde", "")
    b = rodar(tmp_path, data=date(2026, 12, 8), fonte=FonteEspia(itens=[tarde]))
    assert [i.item.link for i in b.itens] == ["https://fonte/tarde"]


def test_falha_em_um_chat_nao_reenvia_para_o_outro(tmp_path, respx_mock):
    def responder(request):
        chat = json.loads(request.content)["chat_id"]
        return httpx.Response(403 if chat == "11" and responder.primeira else 200, json={"ok": True})
    responder.primeira = True
    rota = respx_mock.post(TG).mock(side_effect=responder)
    b1 = rodar(tmp_path, segredos=SEG2)
    assert not b1.enviado_telegram
    chats_1 = [json.loads(c.request.content)["chat_id"] for c in rota.calls]
    assert "22" in chats_1  # o chat 11 falhar não impede o 22
    responder.primeira = False
    b2 = rodar(tmp_path, segredos=SEG2)
    chats_2 = [json.loads(c.request.content)["chat_id"] for c in rota.calls][len(chats_1):]
    assert b2.enviado_telegram and chats_2 == ["11"]
    assert '"11"' not in (tmp_path / "data/boletins/2026-12-07.json").read_text(encoding="utf-8")  # chat ID não vai ao repo público


def test_so_montar_nao_envia_e_depois_envia(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    fonte = FonteEspia()
    b = rodar(tmp_path, fonte=fonte, enviar=False)
    assert not rota.called and FakeSMTP.enviados == 0 and not b.enviado_telegram
    assert carregar(D, tmp_path / "data/boletins") is not None
    coletas = len(fonte.janelas)
    b = rodar(tmp_path, fonte=fonte)
    assert b.enviado_telegram and b.enviado_email and len(fonte.janelas) == coletas


def test_main_silencia_log_de_url_do_httpx(tmp_path):
    import logging
    Path(tmp_path / "config.yaml").write_text(Path("config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    main(["--data", "2026-12-05", "--raiz", str(tmp_path)])
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


def test_link_do_site_vai_no_telegram(tmp_path, respx_mock):
    from dataclasses import replace
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    executar(D, tmp_path, replace(CFG, site_url="https://u.github.io/radar-dp/"), SEG, httpx.Client(),
             fontes=[FonteEspia()], gerar_fn=ia_ok, smtp_factory=FakeSMTP)
    assert "https://u.github.io/radar-dp/" in json.loads(rota.calls.last.request.content)["text"]


def test_assistente_assina_o_telegram(tmp_path, respx_mock):
    from dataclasses import replace
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    executar(D, tmp_path, replace(CFG, assistente="Claudinha do RH"), SEG, httpx.Client(),
             fontes=[FonteEspia()], gerar_fn=ia_ok, smtp_factory=FakeSMTP)
    assert "Claudinha do RH" in json.loads(rota.calls[0].request.content)["text"]


def test_segunda_traz_resumo_da_semana(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    antigo = ItemBruto("eSocial", "Notícia de quarta", "eSocial", date(2026, 12, 2), "https://fonte/quarta", "")
    fonte = FonteEspia(itens=[ITEM, antigo])

    def ia(p):
        if "Publicações:" in p:
            return '[{"indice":0,"relevante":true,"resumo":"R","na_pratica":"P"},' \
                   '{"indice":1,"relevante":true,"resumo":"R","na_pratica":"P"}]'
        return '["Destaque da semana"]'
    b = rodar(tmp_path, fonte=fonte, gerar_fn=ia)
    assert (date(2026, 11, 30), date(2026, 12, 6)) in fonte.janelas
    assert [i.item.link for i in b.semana] == ["https://fonte/quarta"]
    assert b.destaques_semana == ["Destaque da semana"] and b.semana_inicio == date(2026, 11, 30)


def test_terca_nao_traz_resumo_da_semana(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    fonte = FonteEspia()
    b = rodar(tmp_path, data=date(2026, 12, 8), fonte=fonte)
    assert b.semana == [] and len(fonte.janelas) == 1


def _prazos_yaml(tmp_path, conteudo):
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "prazos.yaml").write_text(conteudo, encoding="utf-8")


def test_montar_inclui_prazos_validados(tmp_path):
    # D = 07/12/2026 (segunda): regra que vence no dia 7 → alerta "hoje"
    _prazos_yaml(tmp_path, """
- id: teste
  obrigacao: Obrigação teste
  esfera: governo
  tipo: mensal_dia
  parametros: {dia: 7}
  base_legal: Lei 1
  link: https://gov.br/x
  validado: true
""")
    b = rodar(tmp_path, enviar=False)
    assert [a.obrigacao for a in b.prazos] == ["Obrigação teste"]
    assert carregar(D, tmp_path / "data/boletins").prazos[0].dias_uteis == 0


def test_regras_invalidas_viram_aviso(tmp_path):
    from radar_dp.executar import AVISO_PRAZOS
    _prazos_yaml(tmp_path, "- id: ruim\n  tipo: semanal\n")
    b = rodar(tmp_path, enviar=False)
    assert b.prazos == [] and AVISO_PRAZOS in b.avisos
    assert carregar(D, tmp_path / "data/boletins") is not None


def test_sem_arquivo_de_prazos_sem_aviso(tmp_path):
    from radar_dp.executar import AVISO_PRAZOS
    b = rodar(tmp_path, enviar=False)
    assert b.prazos == [] and AVISO_PRAZOS not in b.avisos


def test_main_gera_paginas_de_prazos(tmp_path):
    Path(tmp_path / "config.yaml").write_text(Path("config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "prazos.yaml").write_text(Path("data/prazos.yaml").read_text(encoding="utf-8"),
                                                   encoding="utf-8")
    assert main(["--data", "2026-12-05", "--raiz", str(tmp_path)]) == 0
    revisao = (tmp_path / "site_src/prazos-em-revisao.md").read_text(encoding="utf-8")
    assert "FGTS Digital" in revisao and "18/12/2026" in revisao


def test_feriado_local_mal_formatado_nao_derruba_a_execucao(tmp_path):
    texto = Path("config.yaml").read_text(encoding="utf-8").replace('"08-15"', '"15/08"')
    assert '"15/08"' in texto
    Path(tmp_path / "config.yaml").write_text(texto, encoding="utf-8")
    assert main(["--data", "2026-12-05", "--raiz", str(tmp_path)]) == 0
    assert (tmp_path / "site_src/index.md").exists()


def test_feriado_local_mal_formatado_vira_aviso_no_boletim(tmp_path):
    from dataclasses import replace
    from radar_dp.executar import AVISO_PRAZOS
    _prazos_yaml(tmp_path, "[]\n")
    b = executar(D, tmp_path, replace(CFG, feriados_locais=["15/08"]), SEG, httpx.Client(),
                 fontes=[FonteEspia()], gerar_fn=ia_ok, smtp_factory=FakeSMTP, enviar=False)
    assert AVISO_PRAZOS in b.avisos


# ---------- falhas das fontes ----------

class FonteFora:
    nome = "DOU"

    def coletar(self, desde, ate, cliente):
        raise httpx.ConnectTimeout("t")


def executar_com(tmp_path, fontes, data=D, segredos=SEG, **kw):
    return executar(data, tmp_path, CFG, segredos, httpx.Client(), fontes=fontes, gerar_fn=ia_ok,
                    smtp_factory=FakeSMTP, **kw)


def test_fonte_que_falhou_e_relida_desde_a_ultima_leitura(tmp_path):
    ontem = date(2026, 12, 8)
    executar_com(tmp_path, [FonteEspia()], data=D, enviar=False)
    executar_com(tmp_path, [type("F", (FonteFora,), {"nome": "eSocial"})(), type("G", (FonteEspia,), {"nome": "MTE"})()],
                 data=ontem, enviar=False)
    volta = FonteEspia()
    executar_com(tmp_path, [volta], data=date(2026, 12, 9), enviar=False)
    assert volta.janelas[0] == (D, date(2026, 12, 9))


def test_falha_parcial_vira_uma_linha(tmp_path):
    b = executar_com(tmp_path, [FonteFora(), FonteEspia()], enviar=False)
    assert b.avisos == ["Não consegui consultar hoje: DOU. Tento de novo no próximo boletim."]
    assert [(f.fonte, f.erro) for f in b.falhas] == [("DOU", "ConnectTimeout")] and not b.sem_fontes
    assert carregar(D, tmp_path / "data" / "boletins") == b


def test_nenhuma_fonte_nao_diz_sem_novidades(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200))
    b = executar_com(tmp_path, [FonteFora()])
    corpo = json.loads(rota.calls[0].request.content)["text"]
    assert b.sem_fontes and "Sem novidades" not in corpo and "não consegui consultar as fontes" in corpo.lower()


def test_nenhuma_fonte_espera_o_proximo_disparo(tmp_path):
    assert executar_com(tmp_path, [FonteFora()], adiar_se_vazio=True) is None
    assert carregar(D, tmp_path / "data" / "boletins") is None and FakeSMTP.enviados == 0


def test_detalhe_tecnico_so_para_o_administrador(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(return_value=httpx.Response(200))
    seg = replace(SEG, telegram_admin="7")
    executar_com(tmp_path, [FonteFora(), FonteEspia()], segredos=seg, reserva="13:20")
    envios = [json.loads(c.request.content) for c in rota.calls]
    tecnicos = [e for e in envios if e["chat_id"] == "7"]
    assert len(tecnicos) == 1 and "DOU: ConnectTimeout" in tecnicos[0]["text"] and "13:20" in tecnicos[0]["text"]
    assert all("ConnectTimeout" not in e["text"] for e in envios if e["chat_id"] != "7")
    executar_com(tmp_path, [FonteFora()], segredos=seg, reserva="13:20")
    assert len([c for c in rota.calls if json.loads(c.request.content)["chat_id"] == "7"]) == 1


@pytest.mark.parametrize("evento,hora,pode", [
    ("schedule", 1, False), ("schedule", 21, False), ("schedule", 7, True), ("workflow_dispatch", 1, True), ("", 1, True)])
def test_reserva_so_envia_em_horario_decente(evento, hora, pode):
    assert horario_permitido(evento, hora) is pode


def test_registro_de_coleta_corrompido_nao_derruba(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "coleta.json").write_text("<<<<<<< HEAD", encoding="utf-8")
    assert executar_com(tmp_path, [FonteEspia()], enviar=False).itens


def test_motivo_da_falha_e_anotado_mesmo_quando_adia(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    executar_com(tmp_path, [FonteFora()], enviar=False, adiar_se_vazio=True)
    assert "::warning title=Fonte indisponível::DOU: ConnectTimeout" in capsys.readouterr().out
