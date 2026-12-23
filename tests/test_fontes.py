from datetime import date
from pathlib import Path

import httpx
import pytest

from radar_dp.config import Config, FonteConfig
from radar_dp.fontes import coletar_todas, criar_fontes
from radar_dp.fontes.dou import FonteDOU
from radar_dp.fontes.govbr import FonteGovBr
from radar_dp.fontes.rede import buscar, descrever_erro
from radar_dp.fontes.rss import FonteRSS
from radar_dp.modelos import Falha, ItemBruto

FX = Path(__file__).parent / "fixtures"
DOU_URL = "https://www.in.gov.br/leiturajornal"


def fixture(nome):
    return (FX / nome).read_bytes()


def test_dou_extrai_itens_da_fixture(respx_mock):
    rota = respx_mock.get(DOU_URL).mock(return_value=httpx.Response(200, content=fixture("dou_leiturajornal.html")))
    itens = FonteDOU("DOU", DOU_URL).coletar(date(2026, 12, 4), date(2026, 12, 4), httpx.Client())
    assert rota.calls.last.request.url.params["data"] == "04-12-2026"
    assert rota.calls.last.request.url.params["secao"] == "do1"
    assert len(itens) == 2
    p = itens[0]
    assert p.fonte == "DOU"
    assert p.titulo == "PORTARIA MTE Nº 1.234, DE 3 DE DEZEMBRO DE 2026"
    assert p.orgao == "Ministério do Trabalho e Emprego/Gabinete do Ministro"
    assert p.link == "https://www.in.gov.br/web/dou/-/portaria-mte-n-1.234-de-3-de-dezembro-de-2026-123"
    assert p.data == date(2026, 12, 4)
    assert "registro eletrônico de ponto" in p.texto


def test_dou_um_request_por_dia(respx_mock):
    rota = respx_mock.get(DOU_URL).mock(return_value=httpx.Response(200, content=fixture("dou_leiturajornal.html")))
    FonteDOU("DOU", DOU_URL).coletar(date(2026, 12, 3), date(2026, 12, 4), httpx.Client())
    assert rota.call_count == 2


def test_dou_fora_do_ar_levanta(respx_mock):
    respx_mock.get(DOU_URL).mock(return_value=httpx.Response(404, text="Não foi possível encontrar a página"))
    with pytest.raises(Exception):
        FonteDOU("DOU", DOU_URL).coletar(date(2026, 12, 4), date(2026, 12, 4), httpx.Client())


def test_govbr_formato_tile(respx_mock):
    url = "https://www.gov.br/esocial/pt-br/noticias/colecao-TODAS-NOTICIAS"
    respx_mock.get(url).mock(return_value=httpx.Response(200, content=fixture("govbr_tile.html")))
    itens = FonteGovBr("eSocial", url, []).coletar(date(2026, 11, 27), date(2026, 11, 27), httpx.Client())
    titulos = [i.titulo for i in itens]
    assert any(t.startswith("Fim da escala 6x1") for t in titulos)
    assert all(i.data == date(2026, 11, 27) and i.orgao == "eSocial" for i in itens)
    assert all(i.link.startswith("https://www.gov.br/esocial/") for i in itens)
    assert any("16 de dezembro" in i.texto for i in itens)


def test_govbr_formato_lista(respx_mock):
    url = "https://www.gov.br/previdencia/pt-br/noticias"
    respx_mock.get(url).mock(return_value=httpx.Response(200, content=fixture("govbr_lista.html")))
    itens = FonteGovBr("Previdência", url, []).coletar(date(2026, 12, 4), date(2026, 12, 4), httpx.Client())
    assert any(i.titulo.startswith("Fala.BR passa a receber") for i in itens)
    assert all(i.data == date(2026, 12, 4) for i in itens)


def test_govbr_formato_entry_com_mes_na_url(respx_mock):
    rota = respx_mock.get("https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/novembro").mock(
        return_value=httpx.Response(200, content=fixture("govbr_entry.html"))
    )
    url = "https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/{ano}/{mes}"
    itens = FonteGovBr("MTE", url, []).coletar(date(2026, 11, 4), date(2026, 11, 5), httpx.Client())
    assert rota.called and itens
    assert all(date(2026, 11, 4) <= i.data <= date(2026, 11, 5) for i in itens)


def test_govbr_mes_na_url_cobre_virada_de_mes(respx_mock):
    base = "https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/2026/"
    nov = respx_mock.get(base + "novembro").mock(return_value=httpx.Response(200, content=b"<html></html>"))
    dez = respx_mock.get(base + "dezembro").mock(return_value=httpx.Response(200, content=b"<html></html>"))
    url = "https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/{ano}/{mes}"
    FonteGovBr("MTE", url, []).coletar(date(2026, 11, 30), date(2026, 12, 1), httpx.Client())
    assert nov.called and dez.called


def test_govbr_filtro(respx_mock):
    url = "https://www.gov.br/previdencia/pt-br/noticias"
    respx_mock.get(url).mock(return_value=httpx.Response(200, content=fixture("govbr_lista.html")))
    itens = FonteGovBr("Previdência", url, ["WHATSAPP"]).coletar(date(2026, 12, 4), date(2026, 12, 4), httpx.Client())
    assert itens and all("whatsapp" in (i.titulo + i.texto).lower() for i in itens)


def test_rss_respeita_janela_e_filtro(respx_mock):
    url = "https://noticias.stf.jus.br/feed/"
    respx_mock.get(url).mock(return_value=httpx.Response(200, content=fixture("stf_feed.xml")))
    todos = FonteRSS("STF", url, []).coletar(date(2000, 1, 1), date(2100, 1, 1), httpx.Client())
    assert len(todos) == 10 and all(i.link.startswith("https://noticias.stf.jus.br/") for i in todos)
    nenhum = FonteRSS("STF", url, []).coletar(date(1990, 1, 1), date(1990, 1, 2), httpx.Client())
    assert nenhum == []
    filtrados = FonteRSS("STF", url, ["termo-que-nao-existe-xyz"]).coletar(date(2000, 1, 1), date(2100, 1, 1), httpx.Client())
    assert filtrados == []


class FonteFake:
    def __init__(self, nome, itens=None, erro=None):
        self.nome, self.itens, self.erro = nome, itens or [], erro

    def coletar(self, desde, ate, cliente):
        if self.erro:
            raise self.erro
        return self.itens


def test_fonte_quebrada_vira_aviso():
    item = ItemBruto("MTE", "t", "MTE", date(2026, 12, 4), "https://x", "")
    itens, falhas = coletar_todas(
        [FonteFake("eSocial", erro=RuntimeError("html mudou")), FonteFake("MTE", [item])],
        date(2026, 12, 4), date(2026, 12, 4), httpx.Client(),
    )
    assert itens == [item]
    assert falhas == [Falha("eSocial", "RuntimeError")]


def test_coleta_retoma_do_ultimo_dia_lido():
    pedidos = {}

    class Espia(FonteFake):
        def coletar(self, desde, ate, cliente):
            pedidos[self.nome] = desde
            return []

    d = date(2026, 12, 10)
    coletar_todas([Espia("DOU"), Espia("MTE")], date(2026, 12, 9), d, httpx.Client(),
                  desde_por_fonte={"DOU": date(2026, 12, 5)})
    assert pedidos == {"DOU": date(2026, 12, 5), "MTE": date(2026, 12, 9)}


def test_buscar_tenta_de_novo_quando_a_conexao_cai(respx_mock):
    rota = respx_mock.get("https://x.test/").mock(
        side_effect=[httpx.ConnectTimeout("t"), httpx.Response(503), httpx.Response(200, text="ok")])
    assert buscar(httpx.Client(), "https://x.test/").text == "ok" and rota.call_count == 3


def test_buscar_nao_insiste_quando_o_site_recusa(respx_mock):
    rota = respx_mock.get("https://x.test/").mock(return_value=httpx.Response(403))
    with pytest.raises(httpx.HTTPStatusError):
        buscar(httpx.Client(), "https://x.test/")
    assert rota.call_count == 1


def test_descrever_erro_diz_o_status():
    r = httpx.Response(403, request=httpx.Request("GET", "https://x.test/?token=1"))
    assert descrever_erro(httpx.HTTPStatusError("m", request=r.request, response=r)) == "HTTP 403"
    assert descrever_erro(httpx.ConnectTimeout("t")) == "ConnectTimeout"


def test_govbr_mes_que_ainda_nao_existe_nao_derruba_a_fonte(respx_mock):
    base = "https://www.gov.br/trabalho-e-emprego/pt-br/noticias-e-conteudo/"
    respx_mock.get(base + "2026/dezembro").mock(return_value=httpx.Response(200, content=b"<html></html>"))
    respx_mock.get(base + "2027/janeiro").mock(return_value=httpx.Response(404))
    fonte = FonteGovBr("MTE", base + "{ano}/{mes}", [])
    assert fonte.coletar(date(2026, 12, 30), date(2027, 1, 4), httpx.Client()) == []
    with pytest.raises(httpx.HTTPStatusError):  # só 404: a página mudou de lugar
        fonte.coletar(date(2027, 1, 4), date(2027, 1, 5), httpx.Client())


def test_rss_usa_o_dia_de_brasilia_e_tira_html(respx_mock):
    xml = ("<rss version='2.0'><channel><item><title>T</title><link>https://a.test/1</link>"
           "<pubDate>Wed, 23 Dec 2026 01:30:00 GMT</pubDate>"
           "<description>&lt;p&gt;Férias &lt;b&gt;coletivas&lt;/b&gt;&lt;/p&gt;</description></item></channel></rss>")
    respx_mock.get("https://a.test/rss").mock(return_value=httpx.Response(200, content=xml.encode()))
    itens = FonteRSS("TST", "https://a.test/rss", []).coletar(date(2026, 12, 22), date(2026, 12, 22), httpx.Client())
    assert [(i.data, i.texto) for i in itens] == [(date(2026, 12, 22), "Férias coletivas")]


def test_rss_que_nao_e_feed_e_falha(respx_mock):
    respx_mock.get("https://a.test/rss").mock(return_value=httpx.Response(200, text="<html>manutenção</html>"))
    with pytest.raises(ValueError):
        FonteRSS("TST", "https://a.test/rss", []).coletar(date(2026, 12, 22), date(2026, 12, 22), httpx.Client())


def test_criar_fontes_por_tipo():
    cfg = Config("PR", "X", "s", [], [], [
        FonteConfig("dou", "DOU", DOU_URL, []),
        FonteConfig("govbr", "eSocial", "https://g", []),
        FonteConfig("rss", "STF", "https://r", ["x"]),
    ], [])
    tipos = [type(f) for f in criar_fontes(cfg)]
    assert tipos == [FonteDOU, FonteGovBr, FonteRSS]
