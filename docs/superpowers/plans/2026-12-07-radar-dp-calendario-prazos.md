# Radar DP — Calendário de Prazos (Fase 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Calcular os vencimentos das obrigações de DP (governo + empregador) a partir de um arquivo de regras com base legal, avisar no boletim diário (Telegram e e-mail) 3 dias úteis antes, 1 dia útil antes e no dia, e publicar no site o calendário e a página "Prazos em revisão".

**Architecture:** Um pacote `radar_dp/prazos/` com três peças puras (calendário de dias úteis, leitura das regras YAML, cálculo de vencimentos) e uma função de alertas do dia. `_montar` grava os alertas no `Boletim` (campo novo `prazos`), assim o envio usa exatamente o que foi montado. Os formatadores ganham a seção "⏰ Prazos próximos", e o gerador do site ganha duas páginas.

**Tech Stack:** Python 3.12, PyYAML, `holidays` (já é dependência), pytest, MkDocs Material.

**Spec:** `docs/superpowers/specs/2026-12-06-radar-dp-design.md`, seção 6.2.

## Global Constraints

- Escopo: governo + empregador. Prazos de reclamatórias e processos ficam **fora**.
- Toda regra tem `base_legal` e `link` não vazios (regra de ouro: nada entra sem referência oficial). Uma regra sem esses campos é erro de carga.
- Toda regra começa com `validado: false`. **Regra não validada não dispara alerta**, só aparece em "Prazos em revisão".
- O vencimento só se move pelos dias não úteis que a regra considera (calendário `nacional` = sábados, domingos e feriados nacionais; calendário `salario` = domingos e feriados nacionais, porque o sábado conta como dia útil no 5º dia útil).
- Feriados do PR e de Francisco Beltrão **não mudam o vencimento**. Eles só antecipam o alerta (o "limite prático" é o último dia útil local até o vencimento).
- Antecedência padrão dos alertas: `[3, 1, 0]` dias úteis locais, configurável em `config.yaml` (`prazos.antecedencia`).
- Uma falha no calendário nunca derruba o boletim. Ela vira o aviso `"Calendário de prazos indisponível hoje."`.
- Boletins JSON antigos (sem o campo `prazos`) continuam carregando.
- Nada de dado pessoal de empregado (férias de fulano etc.). Regras dependentes de evento individual são `informativo`, sem data calculada.

## Review Focus

1. **Vencimento em fim de semana ou feriado nacional, para cada `ajuste`.** `antecipa` cai no dia útil anterior, `prorroga` no seguinte, `nenhum` não mexe. Teste: `test_ajuste_*` na Task 1 e `test_fgts_antecipa_quando_dia_20_e_domingo` na Task 3.
2. **Feriado local no dia do vencimento.** O texto mostra o vencimento real e o alerta conta até o dia útil local anterior. Teste: `test_feriado_local_antecipa_alerta_sem_mudar_vencimento` na Task 4.
3. **Virada de ano.** Regra mensal em dezembro precisa gerar janeiro do ano seguinte. Regra anual consultada em 21/12 precisa ir para o ano seguinte. Teste: `test_mensal_vira_o_ano` e `test_anual_passado_vai_para_o_ano_seguinte` na Task 3.
4. **Boletim salvo antes desta fase** (JSON sem `prazos`) é carregado e reenviado sem erro. Teste: `test_boletim_antigo_sem_prazos_carrega` na Task 4.
5. **YAML de regras quebrado** (tipo desconhecido, sem link) no meio da execução: o boletim sai com aviso e não quebra. Teste: `test_regras_invalidas_viram_aviso` na Task 4.

---

## File Structure

- Create `radar_dp/prazos/__init__.py`: reexporta a API pública do pacote.
- Create `radar_dp/prazos/calendario.py`: dias úteis (nacional, salário, local) e ajuste.
- Create `radar_dp/prazos/regras.py`: dataclass `Regra` e `carregar_regras` (validação).
- Create `radar_dp/prazos/calculo.py`: `proximos_vencimentos` e `alertas_do_dia`.
- Create `data/prazos.yaml`: regras iniciais, todas com `validado: false`.
- Modify `radar_dp/modelos.py`: `AlertaPrazo` e o campo `Boletim.prazos`.
- Modify `radar_dp/config.py` e `config.yaml`: bloco `prazos` (antecedência e feriados locais).
- Modify `radar_dp/executar.py`: monta os alertas em `_montar`.
- Modify `radar_dp/boletim.py`: seção "⏰ Prazos próximos" nos três formatos.
- Modify `radar_dp/site.py`, `mkdocs.yml`, `README.md`: páginas `prazos.md` e `prazos-em-revisao.md`.
- Tests: `tests/test_prazos_calendario.py`, `tests/test_prazos_regras.py`, `tests/test_prazos_calculo.py`, mais ajustes em `test_modelos.py`, `test_config.py`, `test_executar.py`, `test_boletim.py` e `test_site.py`.

---

### Task 1: Calendário de dias úteis

**Files:**
- Create: `radar_dp/prazos/__init__.py`, `radar_dp/prazos/calendario.py`
- Test: `tests/test_prazos_calendario.py`

**Interfaces:**
- Produces:
  - `Calendario(uf: str = "PR", feriados_locais: list[str] = [])`. `feriados_locais` usa o formato `"MM-DD"` (recorrente todo ano).
  - `Calendario.util(d: date, tipo: Literal["nacional","salario","local"]) -> bool`
  - `Calendario.ajustar(d: date, ajuste: Literal["antecipa","prorroga","nenhum"], tipo="nacional") -> date`
  - `Calendario.dias_uteis_entre(inicio: date, fim: date, tipo="local") -> int`, que conta os dias úteis em `(inicio, fim]` e devolve 0 se `fim <= inicio`.
- Regras dos tipos:
  - `nacional`: seg–sex e fora de `holidays.Brazil(years=...)`.
  - `salario`: seg–sáb e fora dos feriados nacionais.
  - `local`: `nacional` e também fora de `holidays.Brazil(subdiv=uf)` e de `feriados_locais`. (A lib não marca 19/12 no PR; se a empresa folga nesse dia, ele entra em `feriados_locais`.)

- [ ] **Step 1: Write the failing tests**

```python
from datetime import date
from radar_dp.prazos.calendario import Calendario

cal = Calendario(uf="PR", feriados_locais=["08-15"])

def test_sabado_util_so_no_calendario_salario():
    sab = date(2027, 1, 9)
    assert not cal.util(sab, "nacional")
    assert cal.util(sab, "salario")

def test_feriado_nacional_nao_e_util_em_nenhum():
    for tipo in ("nacional", "salario", "local"):
        assert not cal.util(date(2026, 12, 25), tipo)

def test_feriado_municipal_so_afeta_local():
    # Obs.: a lib `holidays` não traz 19/12 como feriado do PR (verificado em 07/12/2026);
    # feriados estaduais/municipais extras entram por `feriados_locais`.
    assert cal.util(date(2026, 12, 18), "local")        # sexta comum
    padroeira = date(2028, 8, 15)                       # terça
    assert cal.util(padroeira, "nacional") and not cal.util(padroeira, "local")

def test_ajuste_antecipa_prorroga_nenhum():
    domingo = date(2026, 12, 20)
    assert cal.ajustar(domingo, "antecipa") == date(2026, 12, 18)
    assert cal.ajustar(domingo, "prorroga") == date(2026, 12, 21)
    assert cal.ajustar(domingo, "nenhum") == domingo

def test_dias_uteis_entre_conta_intervalo_aberto_no_inicio():
    assert cal.dias_uteis_entre(date(2026, 12, 14), date(2026, 12, 18)) == 4
    assert cal.dias_uteis_entre(date(2026, 12, 18), date(2026, 12, 18)) == 0
    assert cal.dias_uteis_entre(date(2026, 12, 18), date(2026, 12, 14)) == 0
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_prazos_calendario.py -q`. Expected: FAIL, `ModuleNotFoundError: radar_dp.prazos`.
- [ ] **Step 3: Implement `Calendario` in `radar_dp/prazos/calendario.py`.** Cache one `holidays` object per year and type. `ajustar` walks one day at a time until it reaches `util(d, tipo)`. `__init__.py` reexports `Calendario`.
- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: PASS (5 passed).
- [ ] **Step 5: Commit** `feat(prazos): calendário de dias úteis nacional, salário e local`.

---

### Task 2: Regras em YAML (com as fontes oficiais)

**Files:**
- Create: `radar_dp/prazos/regras.py`, `data/prazos.yaml`
- Test: `tests/test_prazos_regras.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Regra(id: str, obrigacao: str, esfera: Literal["governo","empregador"], tipo: str, parametros: dict, ajuste: str, dias_uteis: Literal["nacional","salario"], base_legal: str, link: str, validado: bool, observacao: str = "")`
  - `carregar_regras(caminho: Path) -> list[Regra]`, que lança `ValueError` com o `id` na mensagem quando a regra é inválida.
- Tipos válidos e seus parâmetros:

| tipo | parâmetros | significado |
|---|---|---|
| `mensal_dia` | `dia` | dia fixo de cada mês, ajustado |
| `mensal_n_dia_util` | `n` | n-ésimo dia útil do mês (calendário `dias_uteis`) |
| `mensal_ultimo_dia_util` | (nenhum) | último dia útil do mês |
| `anual` | `mes`, `dia` | data fixa no ano, ajustada |
| `datas` | `datas` (lista ISO) | datas publicadas por ato (ex.: MTE), sem ajuste |
| `informativo` | (nenhum) | regra de referência, sem data calculada e nunca alerta |

- Validação (cada item é `ValueError`):
  - `tipo` fora da tabela
  - parâmetro obrigatório faltando
  - `base_legal` ou `link` vazio
  - `link` que não começa com `https://` ou `http://`
  - `ajuste` fora de `antecipa|prorroga|nenhum`
  - `id` repetido
- Defaults: `ajuste: nenhum` e `dias_uteis: nacional`.

- [ ] **Step 1: Write the failing tests**

```python
def test_carrega_arquivo_real_e_todas_comecam_nao_validadas():
    regras = carregar_regras(Path("data/prazos.yaml"))
    ids = {r.id for r in regras}
    assert {"esocial-periodicos", "fgts-digital", "dctfweb", "darf-contribuicoes",
            "salario", "decimo-terceiro-1", "decimo-terceiro-2",
            "transparencia-salarial", "ferias"} <= ids
    assert all(not r.validado for r in regras)
    assert all(r.base_legal and r.link.startswith("http") for r in regras)

@pytest.mark.parametrize("quebra", [
    {"tipo": "semanal"}, {"link": ""}, {"base_legal": ""},
    {"link": "javascript:alert(1)"}, {"ajuste": "talvez"}, {"parametros": {}},
])
def test_regra_invalida_falha_com_id(tmp_path, quebra):
    base = {"id": "x", "obrigacao": "X", "esfera": "governo", "tipo": "mensal_dia",
            "parametros": {"dia": 20}, "base_legal": "Lei 1", "link": "https://gov.br", "validado": False}
    (tmp_path / "p.yaml").write_text(yaml.safe_dump([base | quebra]), encoding="utf-8")
    with pytest.raises(ValueError, match="x"):
        carregar_regras(tmp_path / "p.yaml")

def test_id_repetido_falha(tmp_path): ...  # duas regras com id "x" → ValueError
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_prazos_regras.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `carregar_regras` and write `data/prazos.yaml` with exactly these rules.** All have `validado: false`. The `observacao` field records what still needs checking.

| id | obrigacao | esfera | tipo / parâmetros | ajuste / dias_uteis | base_legal | link | observacao |
|---|---|---|---|---|---|---|---|
| esocial-periodicos | eSocial: eventos periódicos e fechamento da folha (S-1200 a S-1299) | governo | mensal_dia `dia: 15` | antecipa / nacional | Manual de Orientação do eSocial (MOS S-1.3); decisão do Comitê Gestor do eSocial | https://www.gov.br/esocial/pt-br/noticias/comite-gestor-confirma-que-havera-mudanca-no-prazo-de-envio-do-fechamento-de-folha | Conferir no MOS vigente se o dia 15 antecipa quando não há expediente bancário. |
| fgts-digital | FGTS Digital: recolhimento mensal | governo | mensal_dia `dia: 20` | antecipa / nacional | Lei 8.036/1990, art. 15, na redação da Lei 14.438/2022 | https://www.gov.br/esocial/pt-br/noticias/vem-ai-o-fgts-digital | Fontes divergem sobre o ajuste em dia não útil; conferir no FAQ oficial do FGTS Digital (https://www.caixa.gov.br/Downloads/fgts-manuais-e-cartilhas-operacionais/FAQ_Externa_Empregador_FGTS_Digital_V9.pdf). |
| dctfweb | DCTFWeb mensal: entrega da declaração | governo | mensal_ultimo_dia_util | nenhum / nacional | IN RFB 2.237/2024, na redação da IN RFB 2.248/2025 | https://www.gov.br/pt-br/servicos/declarar-debitos-e-creditos-previdenciarios-e-de-outras-entidades-e-fundos | (vazio) |
| darf-contribuicoes | DARF das contribuições previdenciárias (DCTFWeb): pagamento | governo | mensal_dia `dia: 20` | antecipa / nacional | Lei 8.212/1991, art. 30, I, "b" | https://www.planalto.gov.br/ccivil_03/leis/l8212cons.htm | Conferir na lei se a regra é antecipar ou prorrogar quando não há expediente bancário no dia 20. |
| salario | Pagamento do salário mensal | empregador | mensal_n_dia_util `n: 5` | nenhum / salario | CLT, art. 459, § 1º (sábado conta como dia útil, conforme orientação do MTE) | https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm | Conferir a IN MTP 2/2021 sobre o sábado. |
| decimo-terceiro-1 | 13º salário: 1ª parcela | empregador | anual `mes: 11, dia: 30` | antecipa / nacional | Lei 4.749/1965, art. 2º | https://www.planalto.gov.br/ccivil_03/leis/l4749.htm | (vazio) |
| decimo-terceiro-2 | 13º salário: 2ª parcela | empregador | anual `mes: 12, dia: 20` | antecipa / nacional | Lei 4.749/1965, art. 1º | https://www.planalto.gov.br/ccivil_03/leis/l4749.htm | (vazio) |
| transparencia-salarial | Relatório de Transparência Salarial (empresas com 100+ empregados): publicação | governo | datas `datas: []` | nenhum / nacional | Lei 14.611/2023; Decreto 11.795/2023, art. 2º, § 4º; Portaria MTE 3.714/2023, art. 5º | https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/igualdade-salarial | Publicação em março e setembro; as datas exatas saem em ato do MTE a cada semestre. Cadastrar quando forem publicadas. |
| ferias | Férias: pagamento até 2 dias antes do início | empregador | informativo | nenhum / nacional | CLT, art. 145 | https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm | Depende da data de cada empregado; fica só como referência. |

- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(prazos): regras de vencimento com base legal (todas a validar)`.

---

### Task 3: Cálculo dos próximos vencimentos

**Files:**
- Create: `radar_dp/prazos/calculo.py`
- Test: `tests/test_prazos_calculo.py`

**Interfaces:**
- Consumes: `Calendario` (Task 1), `Regra` (Task 2).
- Produces: `proximos_vencimentos(regra: Regra, a_partir: date, n: int, cal: Calendario) -> list[date]`.
  - Returns the first `n` due dates `>= a_partir`, already adjusted, in ascending order.
  - `informativo` returns `[]`.
  - `datas` returns only the future dates from the list.
  - For `mensal_*`, a due date in month M is the obligation for competência M-1. This function only returns dates.
  - `mensal_dia` with `dia` larger than the month length uses the month's last day.
  - It looks at most 24 months ahead, so it never loops forever.

- [ ] **Step 1: Write the failing tests.** Use a `regra(**campos)` helper that builds a valid `Regra`.

```python
def test_fgts_antecipa_quando_dia_20_e_domingo():
    r = regra(tipo="mensal_dia", parametros={"dia": 20}, ajuste="antecipa")
    assert proximos_vencimentos(r, date(2026, 12, 1), 1, cal) == [date(2026, 12, 18)]

def test_mensal_vira_o_ano():
    r = regra(tipo="mensal_dia", parametros={"dia": 15}, ajuste="nenhum")
    assert proximos_vencimentos(r, date(2026, 12, 16), 2, cal) == [date(2027, 1, 15), date(2027, 2, 15)]

def test_quinto_dia_util_conta_sabado_no_calendario_salario():
    r = regra(tipo="mensal_n_dia_util", parametros={"n": 5}, dias_uteis="salario")
    # jan/2027: 1 (feriado), 2 sáb, 4, 5, 6, 7 → 5º dia útil = 07/01
    assert proximos_vencimentos(r, date(2027, 1, 1), 1, cal) == [date(2027, 1, 7)]

def test_ultimo_dia_util():
    r = regra(tipo="mensal_ultimo_dia_util", parametros={})
    assert proximos_vencimentos(r, date(2027, 1, 1), 1, cal) == [date(2027, 1, 29)]  # 31 = domingo

def test_anual_passado_vai_para_o_ano_seguinte():
    r = regra(tipo="anual", parametros={"mes": 12, "dia": 20}, ajuste="antecipa")
    assert proximos_vencimentos(r, date(2026, 12, 21), 1, cal) == [date(2027, 12, 20)]
    assert proximos_vencimentos(r, date(2026, 12, 1), 1, cal) == [date(2026, 12, 18)]

def test_datas_e_informativo():
    assert proximos_vencimentos(regra(tipo="datas", parametros={"datas": ["2026-01-05", "2027-03-31"]}),
                                date(2026, 12, 7), 3, cal) == [date(2027, 3, 31)]
    assert proximos_vencimentos(regra(tipo="informativo", parametros={}), date(2026, 12, 7), 3, cal) == []
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_prazos_calculo.py -q`. Expected: FAIL (`proximos_vencimentos` is not defined).
- [ ] **Step 3: Implement `proximos_vencimentos`.** Iterate month by month starting at `a_partir`'s month (and year by year for `anual`). Compute the raw date, apply `cal.ajustar(d, regra.ajuste, regra.dias_uteis)`, keep dates `>= a_partir`, and stop at `n`.
- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(prazos): cálculo dos próximos vencimentos`.

---

### Task 4: Alertas do dia no boletim (modelo, config e montagem)

**Files:**
- Modify: `radar_dp/prazos/calculo.py`, `radar_dp/modelos.py`, `radar_dp/config.py`, `config.yaml`, `radar_dp/executar.py`
- Test: `tests/test_prazos_calculo.py`, `tests/test_modelos.py`, `tests/test_config.py`, `tests/test_executar.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces:
  - `@dataclass(frozen=True) AlertaPrazo(obrigacao: str, vencimento: date, limite_pratico: date, dias_uteis: int, base_legal: str, link: str)` in `modelos.py`, with `to_dict`/`from_dict`. `limite_pratico` differs from `vencimento` only when a local holiday or weekend falls on the due date.
  - `Boletim.prazos: list[AlertaPrazo] = []`, serialized as `"prazos"`. `from_dict` uses `d.get("prazos", [])`.
  - `alertas_do_dia(regras: list[Regra], hoje: date, cal: Calendario, antecedencia: list[int]) -> list[AlertaPrazo]`, ordered by `vencimento`.
  - `Config.prazos_antecedencia: list[int] = [3, 1, 0]` and `Config.feriados_locais: list[str] = []`, read from the YAML block `prazos: {antecedencia: [...], feriados_locais: [...]}`.
  - `config.yaml` gets `feriados_locais: ["08-15"]` (Nossa Senhora da Glória, padroeira) with the comment `# conferir no art. 134 da Lei Orgânica de Francisco Beltrão`.
- `alertas_do_dia` algorithm:
  - If `not cal.util(hoje, "local")`, return `[]`. On a local holiday she isn't working, and every local business day already has its own bulletin, so no alert is lost.
  - For each rule with `validado is True`, take `proximos_vencimentos(regra, hoje, 2, cal)`.
  - For each due date `v`:
    - `limite = v if cal.util(v, "local") else` the last local business day before `v`.
    - Skip if `limite < hoje`.
    - `k = cal.dias_uteis_entre(hoje, limite, "local")`.
    - Alert if `k in antecedencia`.
- `_montar`:
  - After building the `Boletim`, run `cal = Calendario(config.uf, config.feriados_locais)` and `boletim.prazos = alertas_do_dia(carregar_regras(raiz / "data" / "prazos.yaml"), data, cal, config.prazos_antecedencia)` inside a `try`.
  - On any `Exception`, log the error type and append `AVISO_PRAZOS = "Calendário de prazos indisponível hoje."` to `boletim.avisos`.
  - If the file doesn't exist, set `prazos = []` with no warning (an installation without a calendar).

- [ ] **Step 1: Write the failing tests**

```python
# test_prazos_calculo.py
def test_alerta_3_1_e_0_dias_uteis_so_para_validadas():
    r = regra(tipo="mensal_dia", parametros={"dia": 15}, validado=True)   # 15/01/2027 sexta
    nao = regra(id="y", tipo="mensal_dia", parametros={"dia": 15}, validado=False)
    dias = {d: alertas_do_dia([r, nao], d, cal, [3, 1, 0]) for d in
            [date(2027, 1, 12), date(2027, 1, 13), date(2027, 1, 14), date(2027, 1, 15)]}
    assert [a.dias_uteis for a in dias[date(2027, 1, 12)]] == [3]
    assert dias[date(2027, 1, 13)] == []
    assert [a.dias_uteis for a in dias[date(2027, 1, 14)]] == [1]
    assert [a.dias_uteis for a in dias[date(2027, 1, 15)]] == [0]

def test_feriado_local_antecipa_alerta_sem_mudar_vencimento():
    r = regra(tipo="anual", parametros={"mes": 8, "dia": 15}, ajuste="nenhum", validado=True)
    [a] = alertas_do_dia([r], date(2028, 8, 14), cal, [0])   # 15/08/2028 terça = padroeira
    assert a.vencimento == date(2028, 8, 15) and a.limite_pratico == date(2028, 8, 14)

def test_sem_alerta_em_feriado_local():
    r = regra(tipo="anual", parametros={"mes": 8, "dia": 16}, validado=True)
    assert alertas_do_dia([r], date(2028, 8, 15), cal, [0, 1, 3]) == []

# test_modelos.py
def test_boletim_antigo_sem_prazos_carrega(): ...   # from_dict sem "prazos" → prazos == []
def test_boletim_prazos_ida_e_volta(): ...          # to_dict/from_dict preserva AlertaPrazo

# test_config.py
def test_bloco_prazos_padrao_e_lido(): ...          # sem bloco → [3,1,0] e []; com bloco → valores do YAML

# test_executar.py (reuse the existing fixtures: fake fontes + gerar_fn)
def test_montar_inclui_prazos_validados(tmp_path): ...  # prazos.yaml with a validated rule due today → boletim.prazos has 1 item
def test_regras_invalidas_viram_aviso(tmp_path): ...    # prazos.yaml with tipo "semanal" → bulletin saved, warning present, prazos == []
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests -q`. Expected: the new tests fail; the 99 old tests pass.
- [ ] **Step 3: Implement** `AlertaPrazo`, `Boletim.prazos`, the `Config` fields, `alertas_do_dia`, and the hook in `_montar`, following the Interfaces above.
- [ ] **Step 4: Run the tests and confirm they pass.** Same command. Expected: everything PASSES.
- [ ] **Step 5: Commit** `feat(prazos): alertas do dia gravados no boletim`.

---

### Task 5: Seção "⏰ Prazos próximos" no Telegram, e-mail e site do boletim

**Files:**
- Modify: `radar_dp/boletim.py`
- Test: `tests/test_boletim.py`

**Interfaces:**
- Consumes: `Boletim.prazos` (Task 4).
- Produces: no new signatures. `formatar_telegram`, `formatar_email` and `formatar_markdown` include the section when `b.prazos` is not empty.
- Fixed wording:
  - Section title: `⏰ Prazos próximos`
  - Countdown: `hoje` if `dias_uteis == 0`, `amanhã (próximo dia útil)` if 1, otherwise `em {k} dias úteis`.
  - Item line (Telegram): `• <b>{obrigacao}</b>: vence {dd/mm} ({contagem})`. On the next line: `<i>Base legal: {base_legal}</i> · <a href="{link}">fonte</a>`.
  - When `limite_pratico != vencimento`, add the line `📌 Feriado local: deixe pronto até {dd/mm do limite_pratico}.`
- Placement:
  - Telegram: the section is a block right after the header, before the news. If the header plus the section don't fit, it becomes a message of its own.
  - E-mail: an amber box `#fff8e1` right after the header.
  - The subject gets ` · ⏰ N prazo(s)` when there are alerts.
  - Markdown: `## ⏰ Prazos próximos` before the news.
- Everything goes through `escape` (HTML) or `_md_escape`.

- [ ] **Step 1: Write the failing tests**

```python
def alerta(**k): return AlertaPrazo(**({"obrigacao": "FGTS Digital", "vencimento": D, "limite_pratico": D,
    "dias_uteis": 0, "base_legal": "Lei 8.036/1990", "link": "https://gov.br/x"} | k))

def test_telegram_mostra_prazos_antes_das_noticias():
    msg = "".join(formatar_telegram(Boletim(D, [ir()], [], prazos=[alerta()])))
    assert msg.index("⏰") < msg.index(ir().item.titulo)
    assert "vence " + D.strftime("%d/%m") + " (hoje)" in msg and 'href="https://gov.br/x"' in msg

def test_contagem_e_feriado_local():
    msg = "".join(formatar_telegram(Boletim(D, [], [], prazos=[
        alerta(dias_uteis=1), alerta(obrigacao="DCTFWeb", dias_uteis=3, limite_pratico=D - timedelta(days=1))])))
    assert "amanhã (próximo dia útil)" in msg and "em 3 dias úteis" in msg and "📌 Feriado local" in msg

def test_prazo_escapa_html():
    msg = "".join(formatar_telegram(Boletim(D, [], [], prazos=[alerta(obrigacao="A <b> & B")])))
    assert "A &lt;b&gt; &amp; B" in msg

def test_email_assunto_e_caixa_de_prazos():
    assunto, texto, html = formatar_email(Boletim(D, [], [], prazos=[alerta()]))
    assert "⏰ 1 prazo" in assunto and "#fff8e1" in html and "FGTS Digital" in texto

def test_markdown_tem_secao_de_prazos(): ...
def test_sem_prazos_nada_muda(): ...   # output identical to today's when prazos == []
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_boletim.py -q`. Expected: FAIL on the new tests.
- [ ] **Step 3: Implement** a helper `_contagem_prazo(a: AlertaPrazo) -> str` and the three sections, following the wording above.
- [ ] **Step 4: Run the tests and confirm they pass.** Run: `.venv/Scripts/python -m pytest tests -q`. Expected: everything PASSES.
- [ ] **Step 5: Commit** `feat(prazos): seção de prazos próximos no Telegram, e-mail e site`.

---

### Task 6: Páginas "Calendário de prazos" e "Prazos em revisão" no site

**Files:**
- Modify: `radar_dp/site.py`, `mkdocs.yml`, `README.md`, `.github/workflows/boletim.yml` (only if the site step doesn't already receive `raiz`)
- Test: `tests/test_site.py`

**Interfaces:**
- Consumes: `carregar_regras`, `proximos_vencimentos`, `Calendario`.
- Produces: `gerar_site(pasta_boletins: Path, pasta_site: Path, regras_path: Path | None = None, cal: Calendario | None = None, hoje: date | None = None) -> None`. With `regras_path` present, it also writes:
  - `prazos.md`: "Calendário de prazos". A table of the **validated** rules, with the due dates of the next 6 months, sorted by date. Columns: Data | Obrigação | Base legal (link). If no rule is validated, it shows: `Nenhum prazo validado ainda. Veja [Prazos em revisão](prazos-em-revisao.md).`
  - `prazos-em-revisao.md`: **all** rules, grouped by Governo / Empregador. For each rule:
    - status (`✅ validada` / `🕵️ a validar`)
    - human-readable rule (e.g. "Dia 20 de cada mês; em dia não útil, antecipa")
    - base legal with link
    - `observacao`
    - the next 3 due dates (or "sem data calculada" / "datas ainda não publicadas")
  - At the top of the page: *"Confira cada regra na fonte oficial. Só as validadas geram alerta."*
  - `mkdocs.yml` nav gets `Prazos: prazos.md` and `Prazos em revisão: prazos-em-revisao.md`.
  - The call site that generates the site (`executar.main` or the workflow) passes `raiz / "data" / "prazos.yaml"`.
  - README gets a "Calendário de prazos" section: how to validate a rule (change `validado: true` in `data/prazos.yaml` after checking the source) and how to add local holidays.

- [ ] **Step 1: Write the failing tests**

```python
def test_site_gera_paginas_de_prazos(tmp_path):
    regras = tmp_path / "prazos.yaml"   # "FGTS" validated (dia 20, antecipa) and "Outra" not validated
    gerar_site(tmp_path / "b", tmp_path / "s", regras_path=regras, cal=Calendario(), hoje=date(2026, 12, 7))
    cal_md = (tmp_path / "s" / "prazos.md").read_text(encoding="utf-8")
    rev_md = (tmp_path / "s" / "prazos-em-revisao.md").read_text(encoding="utf-8")
    assert "18/12/2026" in cal_md and "Outra" not in cal_md   # only the validated one
    assert "Outra" in rev_md
    assert "🕵️ a validar" in rev_md and "✅ validada" in rev_md
    assert rev_md.count("](https://") >= 2

def test_sem_validadas_mostra_convite_para_revisao(tmp_path): ...
def test_sem_arquivo_de_regras_nao_gera_paginas(tmp_path): ...
```

- [ ] **Step 2: Run the tests and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_site.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the pages, the call site, `mkdocs.yml` and the README section.
- [ ] **Step 4: Verify the build.**
  - Run: `.venv/Scripts/python -m pytest -q`. Expected: everything PASSES.
  - Run: `.venv/Scripts/python -c "from pathlib import Path; from radar_dp.site import gerar_site; gerar_site(Path('data/boletins'), Path('site_src'), Path('data/prazos.yaml'))"` and then `.venv/Scripts/mkdocs build --strict`. Expected: no warnings, and `_site/prazos-em-revisao/index.html` exists.
- [ ] **Step 5: Commit** `feat(prazos): páginas de calendário e de revisão no site`.
