import httpx
import pytest

from radar_dp.config import ProvedorConfig, Segredos
from radar_dp.ia import ErroIA, gerar

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/gemini-x:generateContent"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
PROVS = [ProvedorConfig("gemini", "gemini-x"), ProvedorConfig("groq", "llama-x")]


def segredos(gemini="g-key", groq="q-key"):
    return Segredos(gemini, groq, None, [], None, None, [])


def resposta_gemini(texto):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": texto}]}}]})


def resposta_groq(texto):
    return httpx.Response(200, json={"choices": [{"message": {"content": texto}}]})


def test_usa_gemini_quando_ok(respx_mock):
    g = respx_mock.post(GEMINI).mock(return_value=resposta_gemini("oi"))
    q = respx_mock.post(GROQ).mock(return_value=resposta_groq("nao"))
    assert gerar("p", PROVS, segredos(), httpx.Client()) == "oi"
    assert g.calls.last.request.headers["x-goog-api-key"] == "g-key"
    assert not q.called


def test_cai_para_groq_quando_gemini_429(respx_mock):
    respx_mock.post(GEMINI).mock(return_value=httpx.Response(429))
    q = respx_mock.post(GROQ).mock(return_value=resposta_groq("reserva"))
    assert gerar("p", PROVS, segredos(), httpx.Client()) == "reserva"
    assert q.calls.last.request.headers["authorization"] == "Bearer q-key"


def test_pula_provedor_sem_chave(respx_mock):
    g = respx_mock.post(GEMINI).mock(return_value=resposta_gemini("oi"))
    respx_mock.post(GROQ).mock(return_value=resposta_groq("groq"))
    assert gerar("p", PROVS, segredos(gemini=None), httpx.Client()) == "groq"
    assert not g.called


def test_resposta_vazia_passa_para_proximo(respx_mock):
    respx_mock.post(GEMINI).mock(return_value=httpx.Response(200, json={"candidates": []}))
    respx_mock.post(GROQ).mock(return_value=resposta_groq("groq"))
    assert gerar("p", PROVS, segredos(), httpx.Client()) == "groq"


def test_erro_quando_todos_falham(respx_mock):
    respx_mock.post(GEMINI).mock(return_value=httpx.Response(500))
    respx_mock.post(GROQ).mock(return_value=httpx.Response(503))
    with pytest.raises(ErroIA):
        gerar("p", PROVS, segredos(), httpx.Client())
