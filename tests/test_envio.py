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
