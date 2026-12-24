import httpx
import pytest

from radar_dp.config import Segredos
from radar_dp.envio import enviar_email, enviar_telegram

URL = "https://api.telegram.org/botTOK/sendMessage"


def test_telegram_envia_partes_em_ordem(respx_mock):
    rota = respx_mock.post(URL).mock(return_value=httpx.Response(200, json={"ok": True}))
    enviar_telegram(["p1", "p2"], "TOK", ["10", "20"], httpx.Client())
    corpos = [httpx.Request("POST", c.request.url, content=c.request.content).read() for c in rota.calls]
    import json
    envios = [(json.loads(c)["chat_id"], json.loads(c)["text"]) for c in corpos]
    assert envios == [("10", "p1"), ("10", "p2"), ("20", "p1"), ("20", "p2")]
    primeiro = json.loads(corpos[0])
    assert primeiro["parse_mode"] == "HTML" and primeiro["disable_web_page_preview"] is True


def test_telegram_erro_levanta(respx_mock):
    respx_mock.post(URL).mock(return_value=httpx.Response(400, json={"ok": False}))
    with pytest.raises(httpx.HTTPStatusError):
        enviar_telegram(["p"], "TOK", ["1"], httpx.Client())


class FakeSMTP:
    def __init__(self):
        self.login_args = None
        self.msg = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, senha):
        self.login_args = (user, senha)

    def send_message(self, msg):
        self.msg = msg


def segredos(dest=("a@x.com", "b@x.com")):
    return Segredos(None, None, None, [], "eu@gmail.com", "senha-app", list(dest))


def test_email_usa_bcc_e_app_password():
    fake = FakeSMTP()
    chamadas = []

    def fabrica(host, porta):
        chamadas.append((host, porta))
        return fake
    enviar_email("Assunto", "texto", "<p>t</p>", segredos(), smtp_factory=fabrica)
    assert chamadas == [("smtp.gmail.com", 465)]
    assert fake.login_args == ("eu@gmail.com", "senha-app")
    assert fake.msg["Bcc"] == "a@x.com, b@x.com" and fake.msg["To"] == "eu@gmail.com"
    assert fake.msg["Subject"] == "Assunto"
    tipos = [p.get_content_type() for p in fake.msg.iter_parts()]
    assert tipos == ["text/plain", "text/html"]


def test_email_sem_destinatarios_nao_conecta():
    def fabrica(host, porta):
        raise AssertionError("não devia conectar")
    enviar_email("A", "t", "<p>t</p>", segredos(dest=()), smtp_factory=fabrica)


def test_email_com_nome_do_remetente():
    fake = FakeSMTP()
    enviar_email("A", "t", "<p>t</p>", segredos(), smtp_factory=lambda h, p: fake, remetente_nome="Claudinha do RH")
    assert fake.msg["From"] == "Claudinha do RH <eu@gmail.com>"


def test_teclado_vai_so_na_ultima_parte(respx_mock):
    import json
    rota = respx_mock.post(URL).mock(return_value=httpx.Response(200, json={"ok": True}))
    teclado = [[{"text": "Site", "url": "https://s/"}]]
    enviar_telegram(["p1", "p2"], "TOK", ["10"], httpx.Client(), teclado=teclado)
    corpos = [json.loads(c.request.content) for c in rota.calls]
    assert "reply_markup" not in corpos[0]
    assert corpos[1]["reply_markup"] == {"inline_keyboard": teclado}


def test_email_leva_a_imagem_junto_quando_o_html_usa():
    fake = FakeSMTP()
    enviar_email("A", "t", '<img src="cid:claudinha">', segredos(), smtp_factory=lambda h, p: fake)
    imagens = [p for p in fake.msg.walk() if p.get_content_type() == "image/jpeg"]
    assert len(imagens) == 1 and imagens[0]["Content-ID"] == "<claudinha>"
    assert imagens[0].get_content_disposition() == "inline"
    assert len(imagens[0].get_content()) < 40_000


def test_email_sai_mesmo_sem_o_arquivo_da_imagem(monkeypatch, tmp_path):
    import radar_dp.envio as envio
    monkeypatch.setattr(envio, "IMAGEM_EMAIL", tmp_path / "nao-existe.jpg")
    fake = FakeSMTP()
    enviar_email("A", "t", '<img src="cid:claudinha">', segredos(), smtp_factory=lambda h, p: fake)
    assert fake.msg is not None
