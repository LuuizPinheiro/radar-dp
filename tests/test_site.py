from datetime import date

from radar_dp.boletim import salvar
from radar_dp.modelos import Boletim, ItemBruto, ItemResumido
from radar_dp.site import gerar_site


def boletim(d):
    item = ItemBruto("DOU", f"Portaria de {d.isoformat()}", "MTE", d, "https://fonte/x", "")
    return Boletim(d, [ItemResumido(item, "r", "p")], [])


def test_gera_paginas(tmp_path):
    salvar(boletim(date(2026, 12, 4)), tmp_path / "b")
    salvar(boletim(date(2026, 12, 7)), tmp_path / "b")
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert "Portaria de 2026-12-07" in (tmp_path / "s/boletins/2026-12-07.md").read_text("utf-8")
    assert (tmp_path / "s/boletins/2026-12-04.md").exists()
    arq = (tmp_path / "s/arquivo.md").read_text("utf-8")
    assert arq.index("07/12/2026") < arq.index("04/12/2026")
    assert "boletins/2026-12-04.md" in arq
    inicio = (tmp_path / "s/index.md").read_text("utf-8")
    assert "Portaria de 2026-12-07" in inicio and "arquivo.md" in inicio


def test_nao_mexe_no_sobre(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s/sobre.md").write_text("meu texto", encoding="utf-8")
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert (tmp_path / "s/sobre.md").read_text("utf-8") == "meu texto"
    assert "Ainda não há boletins" in (tmp_path / "s/index.md").read_text("utf-8")


# ---------- prazos ----------
import yaml  # noqa: E402

from radar_dp.prazos.calendario import Calendario  # noqa: E402


def _regras(tmp_path, regras):
    caminho = tmp_path / "prazos.yaml"
    caminho.write_text(yaml.safe_dump(regras, allow_unicode=True), encoding="utf-8")
    return caminho


def _regra(**k):
    base = {"id": "fgts", "obrigacao": "FGTS", "esfera": "governo", "tipo": "mensal_dia",
            "parametros": {"dia": 20}, "ajuste": "antecipa", "base_legal": "Lei 8.036/1990",
            "link": "https://gov.br/fgts", "validado": True}
    return base | k


def _gerar(tmp_path, regras_path):
    gerar_site(tmp_path / "b", tmp_path / "s", regras_path=regras_path, cal=Calendario(), hoje=date(2026, 12, 7))
    s = tmp_path / "s"
    return (s / "prazos.md").read_text("utf-8"), (s / "prazos-em-revisao.md").read_text("utf-8")


def test_site_gera_paginas_de_prazos(tmp_path):
    regras = _regras(tmp_path, [
        _regra(),
        _regra(id="outra", obrigacao="Outra", esfera="empregador", validado=False,
               observacao="Conferir a regra."),
        _regra(id="ferias", obrigacao="Férias", esfera="empregador", tipo="informativo", parametros={}),
        _regra(id="rts", obrigacao="RTS", tipo="datas", parametros={"datas": []}, validado=False),
    ])
    cal_md, rev_md = _gerar(tmp_path, regras)
    assert "18/12/2026" in cal_md and "20/01/2027" in cal_md and "Outra" not in cal_md
    assert "(https://gov.br/fgts)" in cal_md
    assert "Outra" in rev_md and "🕵️ a validar" in rev_md and "✅ validada" in rev_md
    assert rev_md.index("Governo") < rev_md.index("Empregador")
    assert "Conferir a regra." in rev_md and "sem data calculada" in rev_md
    assert "datas ainda não publicadas" in rev_md
    assert "Dia 20 de cada mês" in rev_md and "antecipa" in rev_md
    assert rev_md.count("](https://") >= 4
    assert "Só as validadas geram alerta" in rev_md


def test_sem_validadas_mostra_convite_para_revisao(tmp_path):
    cal_md, _ = _gerar(tmp_path, _regras(tmp_path, [_regra(validado=False)]))
    assert "Nenhum prazo validado ainda" in cal_md and "prazos-em-revisao.md" in cal_md


def test_arquivo_de_regras_ausente_gera_paginas_explicando(tmp_path):
    cal_md, rev_md = _gerar(tmp_path, tmp_path / "nao-existe.yaml")
    assert "não configurado" in cal_md and "não configurado" in rev_md


def test_regras_invalidas_nao_derrubam_o_site(tmp_path):
    cal_md, rev_md = _gerar(tmp_path, _regras(tmp_path, [_regra(tipo="semanal")]))
    assert "indisponível" in cal_md and "indisponível" in rev_md
    assert (tmp_path / "s" / "index.md").exists()


def test_sem_regras_path_nao_gera_paginas(tmp_path):
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert not (tmp_path / "s" / "prazos.md").exists()


# ---------- API JSON para o bot ----------
import json  # noqa: E402

from radar_dp.modelos import AlertaPrazo  # noqa: E402


def test_api_boletins_json(tmp_path):
    a = AlertaPrazo("FGTS", date(2026, 12, 18), date(2026, 12, 18), 3, "Lei", "https://gov.br/f")
    b1 = boletim(date(2026, 12, 4))
    b2 = boletim(date(2026, 12, 7))
    b2.prazos = [a]
    b2.avisos = ["Fonte DOU indisponível hoje."]
    salvar(b1, tmp_path / "b")
    salvar(b2, tmp_path / "b")
    gerar_site(tmp_path / "b", tmp_path / "s")
    dados = json.loads((tmp_path / "s/api/boletins.json").read_text("utf-8"))
    assert [x["data"] for x in dados["boletins"]] == ["2026-12-07", "2026-12-04"]
    item = dados["boletins"][0]["itens"][0]
    assert item == {"titulo": "Portaria de 2026-12-07", "orgao": "MTE", "fonte": "DOU",
                    "link": "https://fonte/x", "resumo": "r", "na_pratica": "p"}
    assert dados["boletins"][0]["prazos"][0]["vencimento"] == "2026-12-18"
    assert dados["boletins"][0]["avisos"] == ["Fonte DOU indisponível hoje."]


def test_api_boletins_limita_a_30(tmp_path):
    from datetime import timedelta
    for i in range(35):
        salvar(boletim(date(2026, 10, 1) + timedelta(days=i)), tmp_path / "b")
    gerar_site(tmp_path / "b", tmp_path / "s")
    dados = json.loads((tmp_path / "s/api/boletins.json").read_text("utf-8"))
    assert len(dados["boletins"]) == 30 and dados["boletins"][0]["data"] == "2026-11-04"


def test_api_prazos_json_so_validadas(tmp_path):
    regras = _regras(tmp_path, [_regra(), _regra(id="outra", obrigacao="Outra", validado=False)])
    gerar_site(tmp_path / "b", tmp_path / "s", regras_path=regras, cal=Calendario(), hoje=date(2026, 12, 7))
    dados = json.loads((tmp_path / "s/api/prazos.json").read_text("utf-8"))
    assert dados["gerado_em"] == "2026-12-07" and dados["em_revisao"] == 1
    assert dados["proximos"][0] == {"data": "2026-12-18", "obrigacao": "FGTS", "base_legal": "Lei 8.036/1990",
                                    "link": "https://gov.br/fgts"}
    assert all(p["obrigacao"] == "FGTS" for p in dados["proximos"])
    assert [p["data"] for p in dados["proximos"]] == ["2026-12-18", "2027-01-20"]   # só 60 dias


def test_api_sem_regras_nao_gera_prazos_json(tmp_path):
    gerar_site(tmp_path / "b", tmp_path / "s")
    assert not (tmp_path / "s/api/prazos.json").exists()
    assert (tmp_path / "s/api/boletins.json").exists()


def test_api_feriados(tmp_path):
    gerar_site(tmp_path / "b", tmp_path / "s", hoje=date(2026, 12, 7))
    dados = json.loads((tmp_path / "s" / "api" / "feriados.json").read_text(encoding="utf-8"))
    assert dados["gerado_em"] == "2026-12-07"
    nac = dados["nacionais"]
    assert "2026-12-25" in nac and "2027-04-21" in nac and "2029-11-20" in nac
    assert "2026-08-15" not in nac
    assert nac == sorted(nac)
    assert not any(d.startswith("2030") for d in nac)


def test_cli_site_nao_envia(tmp_path, monkeypatch):
    import shutil

    import httpx

    from radar_dp.site import main
    shutil.copy("config.yaml", tmp_path / "config.yaml")
    (tmp_path / "data").mkdir()
    shutil.copy("data/prazos.yaml", tmp_path / "data" / "prazos.yaml")
    salvar(boletim(date(2026, 12, 4)), tmp_path / "data" / "boletins")
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rede")))
    assert main(["--raiz", str(tmp_path)]) == 0
    assert (tmp_path / "site_src" / "index.md").exists()
    assert (tmp_path / "site_src" / "api" / "feriados.json").exists()
    assert (tmp_path / "site_src" / "prazos.md").exists()


# ---------- página inicial ----------

def _inicio(tmp_path, b, **k):
    salvar(b, tmp_path / "b")
    gerar_site(tmp_path / "b", tmp_path / "s", hoje=date(2026, 12, 7), assistente="Claudinha do RH", **k)
    return (tmp_path / "s/index.md").read_text("utf-8")


def test_inicio_apresenta_a_assistente_e_escapa_html(tmp_path):
    item = ItemBruto("DOU", "Lei <b> & B", "MTE", date(2026, 12, 7), "https://fonte/x?a=1&b=2", "")
    html = _inicio(tmp_path, Boletim(date(2026, 12, 7), [ItemResumido(item, "r", "p <i>")], []))
    assert "Claudinha do RH" in html and "1 novidade" in html and "img/claudinha-lendo.jpg" in html
    assert "Lei &lt;b&gt; &amp; B" in html and "p &lt;i&gt;" in html and "a=1&amp;b=2" in html
    assert html.count("<h1") == 1


def test_inicio_sem_novidades_e_sem_fontes_dizem_coisas_diferentes(tmp_path):
    d = date(2026, 12, 7)
    vazio = _inicio(tmp_path / "1", Boletim(d, [], []))
    fora = _inicio(tmp_path / "2", Boletim(d, [], [], sem_fontes=True))
    assert "Sem novidades relevantes" in vazio and "não consegui consultar" in fora
    assert "Sem novidades" not in fora


def test_inicio_mostra_so_prazos_validados(tmp_path):
    regras = _regras(tmp_path, [_regra(), _regra(id="outra", obrigacao="Outra", validado=False)])
    html = _inicio(tmp_path, boletim(date(2026, 12, 7)), regras_path=regras, cal=Calendario())
    assert "FGTS" in html and "<b>18</b>" in html and "Outra" not in html


def test_inicio_sem_prazo_validado_convida_a_validar(tmp_path):
    regras = _regras(tmp_path, [_regra(validado=False)])
    html = _inicio(tmp_path, boletim(date(2026, 12, 7)), regras_path=regras, cal=Calendario())
    assert "Nenhum prazo validado ainda" in html and "prazos-em-revisao/" in html


def test_inicio_mostra_avisos_e_semana(tmp_path):
    b = boletim(date(2026, 12, 7))
    b.avisos = ["Fonte DOU indisponível hoje."]
    b.semana, b.semana_inicio = [b.itens[0]], date(2026, 11, 30)
    html = _inicio(tmp_path, b)
    assert "Fonte DOU indisponível hoje." in html
    assert "semana passada" in html and "boletins/2026-12-07/" in html
