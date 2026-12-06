import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from radar_dp.boletim import carregar, salvar
from radar_dp.config import Config, Segredos
from radar_dp.executar import eh_dia_util, executar, main
from radar_dp.ia import ErroIA
from radar_dp.modelos import Boletim, ItemBruto
from radar_dp.resumo import AVISO_SEM_RESUMO

D = date(2026, 12, 7)  # segunda-feira
TG = "https://api.telegram.org/botTOK/sendMessage"
CFG = Config("PR", "Francisco Beltrão", "cooperativa de credito", ["fgts"], [], [], [])
SEG = Segredos("g", None, "TOK", ["99"], "eu@gmail.com", "senha", ["ela@x.com"])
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


def rodar(tmp_path, data=D, fonte=None, gerar_fn=ia_ok, smtp=FakeSMTP):
    return executar(data, tmp_path, CFG, SEG, httpx.Client(), fontes=[fonte or FonteEspia()],
                    gerar_fn=gerar_fn, smtp_factory=smtp)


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
    rodar(tmp_path, fonte=fonte)
    assert rota.call_count == 1 and FakeSMTP.enviados == 1 and len(fonte.janelas) == 1


def test_reenvia_so_canal_que_faltou(tmp_path, respx_mock):
    rota = respx_mock.post(TG).mock(side_effect=[httpx.Response(500), httpx.Response(200, json={"ok": True})])
    fonte = FonteEspia()
    b1 = rodar(tmp_path, fonte=fonte)
    assert not b1.enviado_telegram and b1.enviado_email
    b2 = rodar(tmp_path, fonte=fonte)
    assert b2.enviado_telegram and rota.call_count == 2
    assert FakeSMTP.enviados == 1 and len(fonte.janelas) == 1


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
    assert fonte.janelas == [(date(2026, 12, 5), D)]


def test_janela_maxima_de_7_dias(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    salvar(Boletim(date(2026, 10, 1), [], [], True, True), tmp_path / "data/boletins")
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    assert fonte.janelas == [(date(2026, 11, 30), D)]


def test_sem_historico_olha_um_dia(tmp_path, respx_mock):
    respx_mock.post(TG).mock(return_value=httpx.Response(200, json={"ok": True}))
    fonte = FonteEspia()
    rodar(tmp_path, fonte=fonte)
    assert fonte.janelas == [(date(2026, 12, 6), D)]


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
