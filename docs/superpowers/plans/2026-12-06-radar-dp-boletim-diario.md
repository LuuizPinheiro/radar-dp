# Radar DP — Plano 1: Boletim diário — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Todo dia útil, coletar publicações oficiais relevantes para DP, resumi-las com IA gratuita e entregar o boletim por Telegram, e-mail e site (GitHub Pages).

**Architecture:** Pacote Python `radar_dp` executado por um workflow do GitHub Actions. Um Cloudflare Worker com cron (`workers/despertador`) dispara o workflow às 06:30 BRT. O cron do próprio Actions fica como reserva. Cada boletim vira um JSON versionado em `data/boletins/`. O site MkDocs é gerado a partir desses JSONs.

**Tech Stack:** Python 3.12, httpx, PyYAML, feedparser, beautifulsoup4, holidays, mkdocs-material, pytest, respx. TypeScript + wrangler + vitest no Worker.

**Spec:** `docs/superpowers/specs/2026-12-06-radar-dp-design.md` (seções 6.1, 6.5, 6.6, 6.7, 6.8)

**Fora deste plano:** Plano 2 — calendário de prazos (seção 6.2). Plano 3 — acervo e bot de perguntas (seções 6.3 e 6.4).

## Global Constraints

- Custo zero: só serviços com plano gratuito. Nenhuma dependência paga.
- Todo texto para o usuário em português.
- Segredos só por variáveis de ambiente (GitHub Secrets / Cloudflare Secrets). Nada de e-mail, chat ID ou chave no repositório.
- **O link de cada item vem sempre da fonte, nunca da IA.** O título também vem da fonte.
- Resumo nunca sem link.
- No máximo **uma** mensagem de boletim por dia (com quebra em partes só pelo limite de tamanho do Telegram).
- Dia sem novidade: enviar "Sem novidades relevantes hoje." para ela saber que o robô rodou.
- Rodapé do boletim: "Informativo, não substitui a publicação oficial nem orientação jurídica."
- IA: Gemini (principal), Groq (reserva), escolhidos por configuração.
- Licença MIT, com crédito ao repositório ctresb/leis no README.

## Review Focus

1. **Cota gratuita da IA esgotada ou os dois provedores fora do ar:** o boletim sai mesmo assim, com título + órgão + link de cada item e o aviso "Resumo automático indisponível hoje". Teste na Task 5.
2. **Uma fonte fora do ar ou com o HTML mudado:** as demais fontes seguem e o boletim mostra "Fonte X indisponível hoje". Teste na Task 3.
3. **Workflow rodando duas vezes no mesmo dia** (despertador + cron de reserva): nada é enviado em dobro. Teste na Task 9.
4. **Títulos com `&`, `<` ou `>` e boletins acima de 4096 caracteres:** a mensagem do Telegram não quebra e é dividida em partes. Teste na Task 6.
5. **IA devolve JSON inválido ou um link inventado:** o item usa o link da fonte e, com JSON inválido, cai no modo sem resumo. Teste na Task 5.

---

## Estrutura de arquivos

```
pyproject.toml                 dependências e config do pytest
config.yaml                    perfil, fontes, palavras-chave, provedores de IA
LICENSE  README.md  .gitignore
radar_dp/
  __init__.py
  modelos.py                   ItemBruto, ItemResumido, Boletim
  config.py                    Config, Segredos, carregar_config()
  ia.py                        gerar() com fallback entre provedores
  fontes/__init__.py           criar_fontes(), coletar_todas()
  fontes/dou.py                FonteDOU (leitura do DOU no in.gov.br)
  fontes/rss.py                FonteRSS (gov.br, TST, STF)
  filtro.py                    prefiltrar(), Vistos
  resumo.py                    resumir()
  boletim.py                   montar/salvar/carregar e formatadores
  envio.py                     enviar_telegram(), enviar_email()
  site.py                      gerar_site()
  executar.py                  orquestração + CLI (python -m radar_dp.executar)
data/boletins/                 AAAA-MM-DD.json (commitados pelo workflow)
data/vistos.json
site_src/                      fonte do MkDocs (gerada) + mkdocs.yml na raiz
tests/                         um arquivo por módulo + tests/fixtures/
.github/workflows/boletim.yml
workers/despertador/           Worker TS com cron
```

---

### Task 1: Projeto, modelos e configuração

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `LICENSE` (MIT), `config.yaml`, `radar_dp/__init__.py`, `radar_dp/modelos.py`, `radar_dp/config.py`
- Test: `tests/test_modelos.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `ItemBruto(fonte: str, titulo: str, orgao: str, data: date, link: str, texto: str)` — dataclass frozen.
  - `ItemResumido(item: ItemBruto, resumo: str, na_pratica: str)` — frozen. `resumo == ""` significa "sem resumo".
  - `Boletim(data: date, itens: list[ItemResumido], avisos: list[str], enviado_telegram: bool = False, enviado_email: bool = False)` com `to_dict() -> dict` e `Boletim.from_dict(d: dict) -> Boletim` (datas em ISO `AAAA-MM-DD`).
  - `FonteConfig(tipo: Literal["dou", "rss"], nome: str, url: str, filtro: list[str])`, `ProvedorConfig(nome: Literal["gemini", "groq"], modelo: str)`, `Config(uf: str, municipio: str, setor: str, palavras_chave: list[str], orgaos: list[str], fontes: list[FonteConfig], provedores: list[ProvedorConfig])`.
  - `carregar_config(caminho: Path) -> Config`.
  - `Segredos(gemini_key: str | None, groq_key: str | None, telegram_token: str | None, telegram_chat_ids: list[str], gmail_user: str | None, gmail_app_password: str | None, email_destinatarios: list[str])` e `Segredos.do_ambiente(env: Mapping[str, str] = os.environ) -> Segredos`. Variáveis: `GEMINI_API_KEY`, `GROQ_API_KEY`, `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_IDS`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `EMAIL_DESTINATARIOS` (listas separadas por vírgula, com espaços removidos e itens vazios descartados).

- [ ] **Step 1:** `git init`, criar `pyproject.toml` (Python >=3.12; deps: httpx, pyyaml, feedparser, beautifulsoup4, holidays, mkdocs-material; dev: pytest, respx), `.gitignore` (`.venv/`, `_site/`, `__pycache__/`, `.env`) e `LICENSE` MIT. Rodar `pip install -e ".[dev]"`. Esperado: instala sem erro.
- [ ] **Step 2: Testes que falham**

```python
def test_boletim_ida_e_volta():
    item = ItemBruto("DOU", "Portaria MTE nº 1", "MTE", date(2026, 12, 7), "https://x/1", "texto")
    b = Boletim(date(2026, 12, 7), [ItemResumido(item, "r", "p")], ["aviso"])
    assert Boletim.from_dict(b.to_dict()) == b
    assert b.to_dict()["data"] == "2026-12-07"

def test_segredos_listas():
    s = Segredos.do_ambiente({"TELEGRAM_CHAT_IDS": " 1, 2 ,", "EMAIL_DESTINATARIOS": "a@x.com"})
    assert s.telegram_chat_ids == ["1", "2"]
    assert s.email_destinatarios == ["a@x.com"]
    assert s.gemini_key is None

def test_config_exemplo_carrega():
    c = carregar_config(Path("config.yaml"))
    assert c.uf == "PR" and c.municipio == "Francisco Beltrão"
    assert [p.nome for p in c.provedores] == ["gemini", "groq"]
    assert any(f.tipo == "dou" for f in c.fontes)
```

- [ ] **Step 3:** Rodar `pytest tests/test_modelos.py tests/test_config.py -v`. Esperado: FAIL (módulos inexistentes).
- [ ] **Step 4:** Implementar `modelos.py` e `config.py`. Escrever o `config.yaml` com:
  - perfil `PR` / `Francisco Beltrão` / `cooperativa de credito`;
  - palavras-chave: `CLT, eSocial, FGTS, DCTFWeb, contribuição previdenciária, salário-mínimo, salário mínimo, igualdade salarial, transparência salarial, CAGED, RAIS, férias, 13º, décimo terceiro, aviso prévio, jornada, trabalhista, previdenciári, INSS, cooperativa, súmula, orientação jurisprudencial, repercussão geral`;
  - órgãos: `Ministério do Trabalho e Emprego, Secretaria Especial da Receita Federal, Ministério da Previdência Social, Instituto Nacional do Seguro Social, Conselho Monetário Nacional, Banco Central do Brasil`;
  - fontes: `dou` (`https://www.in.gov.br/leiturajornal`) e `rss` para eSocial, Receita Federal, FGTS Digital/MTE, INSS, TST e STF. As URLs RSS são confirmadas na Task 3, Step 1.
  - provedores: `gemini` / `gemini-2.5-flash` e `groq` / `llama-3.3-70b-versatile`, conferindo na documentação oficial o nome atual do modelo gratuito.
- [ ] **Step 5:** Rodar os testes. Esperado: PASS.
- [ ] **Step 6:** Commit `feat: estrutura do projeto, modelos e configuração`.

---

### Task 2: IA com fallback entre provedores

**Files:**
- Create: `radar_dp/ia.py`
- Test: `tests/test_ia.py`

**Interfaces:**
- Consumes: `ProvedorConfig`, `Segredos` (Task 1).
- Produces: `class ErroIA(Exception)`; `gerar(prompt: str, provedores: list[ProvedorConfig], segredos: Segredos, cliente: httpx.Client) -> str`. Tenta os provedores em ordem. Pula os que não têm chave. Em erro HTTP, timeout ou resposta vazia, passa para o próximo. Se todos falharem, levanta `ErroIA`.

Chamadas REST via httpx, sem SDK, para não depender de mudança de biblioteca:
- Gemini: `POST https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent`, com header `x-goog-api-key`, body `{"contents":[{"parts":[{"text": prompt}]}]}`, texto em `candidates[0].content.parts[0].text`.
- Groq: `POST https://api.groq.com/openai/v1/chat/completions`, com `Authorization: Bearer`, body `{"model": modelo, "messages":[{"role":"user","content": prompt}]}`, texto em `choices[0].message.content`.
- Timeout de 60 s por chamada.

- [ ] **Step 1: Testes que falham** (respx)

```python
def test_usa_gemini_quando_ok(respx_mock): ...      # Gemini 200 → retorna o texto; Groq nunca chamado
def test_cai_para_groq_quando_gemini_429(respx_mock): ...  # Gemini 429 → texto do Groq
def test_pula_provedor_sem_chave(respx_mock): ...   # gemini_key=None → só Groq chamado
def test_erro_quando_todos_falham(respx_mock):
    # Gemini 500, Groq 503
    with pytest.raises(ErroIA): gerar("p", provs, segredos, httpx.Client())
```

- [ ] **Step 2:** `pytest tests/test_ia.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `gerar` em `radar_dp/ia.py`.
- [ ] **Step 4:** `pytest tests/test_ia.py -v`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: cliente de IA com Gemini e reserva Groq`.

---

### Task 3: Fontes (DOU e RSS)

**Files:**
- Create: `radar_dp/fontes/__init__.py`, `radar_dp/fontes/dou.py`, `radar_dp/fontes/rss.py`, `tests/fixtures/dou_leiturajornal.html`, `tests/fixtures/*.xml`
- Test: `tests/test_fontes.py`

**Interfaces:**
- Consumes: `ItemBruto`, `FonteConfig`.
- Produces:
  - `class Fonte(Protocol): nome: str; def coletar(self, desde: date, ate: date, cliente: httpx.Client) -> list[ItemBruto]`.
  - `FonteDOU(nome: str, url: str)`. Para cada dia de `desde` a `ate`, faz `GET {url}?data=DD-MM-AAAA&secao=do1`, lê o JSON embutido em `<script id="params" type="application/json">` (lista `jsonArray`) e mapeia `title`→titulo, `hierarchyStr`→orgao, `content`→texto e `https://www.in.gov.br/web/dou/-/{urlTitle}`→link.
  - `FonteRSS(nome: str, url: str, filtro: list[str])`. Lê o feed com feedparser e mantém as entradas com data entre `desde` e `ate`. Se `filtro` não for vazio, mantém só as entradas cujo título ou resumo contém algum termo (sem diferenciar maiúsculas e acentos).
  - `criar_fontes(config: Config) -> list[Fonte]`.
  - `coletar_todas(fontes: list[Fonte], desde: date, ate: date, cliente: httpx.Client) -> tuple[list[ItemBruto], list[str]]`. Uma fonte que levanta exceção vira o aviso `"Fonte {nome} indisponível hoje."` e as demais continuam.

- [ ] **Step 1: Capturar fixtures reais.** Baixar a página `leiturajornal` de um dia útil recente e confirmar a estrutura descrita acima. Se mudou, ajustar o mapeamento e registrar no commit. Encontrar e confirmar a URL RSS de cada fonte (nos portais gov.br, normalmente `<seção>/RSS`; no TST e no STF, a página de notícias). Salvar uma amostra de cada feed em `tests/fixtures/`. Para fonte sem RSS, trocar por outra fonte oficial com RSS ou removê-la do `config.yaml`, e anotar no README.
- [ ] **Step 2: Testes que falham**

```python
def test_dou_extrai_itens_da_fixture(respx_mock):
    # fixture servida para a data 2026-12-04
    itens = FonteDOU("DOU", URL).coletar(date(2026,12,4), date(2026,12,4), httpx.Client())
    assert itens and all(i.link.startswith("https://www.in.gov.br/web/dou/-/") for i in itens)
    assert all(i.fonte == "DOU" for i in itens)

def test_rss_respeita_janela_e_filtro(respx_mock): ...  # entradas fora da janela e sem termo do filtro somem

def test_fonte_quebrada_vira_aviso():
    class Quebrada:
        nome = "eSocial"
        def coletar(self, *a): raise RuntimeError("html mudou")
    itens, avisos = coletar_todas([Quebrada(), FonteFake([item])], D, D, httpx.Client())
    assert itens == [item]
    assert avisos == ["Fonte eSocial indisponível hoje."]
```

- [ ] **Step 3:** `pytest tests/test_fontes.py -v`. Esperado: FAIL.
- [ ] **Step 4:** Implementar `dou.py`, `rss.py` e `__init__.py`.
- [ ] **Step 5:** `pytest tests/test_fontes.py -v`. Esperado: PASS.
- [ ] **Step 6:** Commit `feat: coleta do DOU e de feeds oficiais`.

---

### Task 4: Pré-filtro e itens já vistos

**Files:**
- Create: `radar_dp/filtro.py`
- Test: `tests/test_filtro.py`

**Interfaces:**
- Consumes: `ItemBruto`.
- Produces:
  - `prefiltrar(itens: list[ItemBruto], palavras: list[str], orgaos: list[str]) -> list[ItemBruto]`. Mantém o item se `titulo + texto` contém uma palavra-chave ou se `orgao` começa com um órgão da lista. Comparação sem acento e sem diferenciar maiúsculas. Itens do RSS (`fonte != "DOU"`) passam direto, porque o filtro deles já foi aplicado na fonte.
  - `class Vistos`: `Vistos.carregar(caminho: Path) -> Vistos` (arquivo ausente = vazio), `novos(itens) -> list[ItemBruto]`, `marcar(itens) -> None`, `salvar() -> None`. A chave é o `link`. Entradas com mais de 90 dias são descartadas ao salvar.

- [ ] **Step 1: Testes que falham**

```python
def test_prefiltro_acento_e_caixa():
    i = item(titulo="Portaria altera regras do ESOCIAL", orgao="Ministério da Saúde")
    assert prefiltrar([i], ["esocial"], []) == [i]

def test_prefiltro_por_orgao():
    i = item(titulo="Portaria nº 9", orgao="Ministério do Trabalho e Emprego/Gabinete")
    assert prefiltrar([i], [], ["Ministério do Trabalho e Emprego"]) == [i]

def test_prefiltro_descarta_irrelevante():
    assert prefiltrar([item(titulo="Edital de pesca", orgao="MPA")], ["fgts"], ["Ministério do Trabalho e Emprego"]) == []

def test_vistos_nao_repete(tmp_path):
    v = Vistos.carregar(tmp_path / "v.json"); v.marcar([a]); v.salvar()
    assert Vistos.carregar(tmp_path / "v.json").novos([a, b]) == [b]
```

- [ ] **Step 2:** `pytest tests/test_filtro.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `filtro.py`. Normalizar com `unicodedata.normalize("NFKD")` sem os combinantes e `.casefold()`.
- [ ] **Step 4:** `pytest tests/test_filtro.py -v`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: pré-filtro por palavra-chave/órgão e controle de vistos`.

---

### Task 5: Classificação e resumo com IA

**Files:**
- Create: `radar_dp/resumo.py`
- Test: `tests/test_resumo.py`

**Interfaces:**
- Consumes: `ItemBruto`, `ItemResumido`, `ErroIA`.
- Produces: `resumir(itens: list[ItemBruto], gerar_fn: Callable[[str], str], lote: int = 10) -> tuple[list[ItemResumido], list[str]]`.
  - Para cada lote, monta um prompt com o perfil (DP de cooperativa de crédito, genérico para qualquer DP) e os itens numerados (título, órgão, até 1500 caracteres de texto).
  - Pede **só JSON**: `[{"indice": int, "relevante": bool, "resumo": str, "na_pratica": str}]`. O resumo tem até 3 linhas. `na_pratica` é uma frase com o que muda para o DP. O prompt proíbe inventar normas, datas ou números ausentes do texto.
  - Remove cercas ```` ```json ```` antes de chamar `json.loads`.
  - Itens com `relevante: false` saem. Índices desconhecidos são ignorados.
  - `ItemResumido.item` é sempre o `ItemBruto` original, então título e link nunca vêm da IA.
  - Com `ErroIA` ou JSON inválido num lote, os itens daquele lote entram com `resumo=""` e `na_pratica=""`, e o aviso `"Resumo automático indisponível hoje."` é adicionado uma única vez.

- [ ] **Step 1: Testes que falham**

```python
def test_resumo_usa_link_da_fonte_mesmo_se_ia_inventar():
    resp = '[{"indice":0,"relevante":true,"resumo":"r","na_pratica":"p","link":"https://falso"}]'
    out, avisos = resumir([a], lambda p: resp)
    assert out[0].item.link == a.link and out[0].resumo == "r" and avisos == []

def test_descarta_irrelevante():
    out, _ = resumir([a], lambda p: '[{"indice":0,"relevante":false,"resumo":"","na_pratica":""}]')
    assert out == []

def test_json_invalido_vira_item_sem_resumo():
    out, avisos = resumir([a], lambda p: "desculpe, não consigo")
    assert out == [ItemResumido(a, "", "")] and avisos == ["Resumo automático indisponível hoje."]

def test_erro_ia_vira_item_sem_resumo():
    def falha(p): raise ErroIA("cota")
    out, avisos = resumir([a, b], falha)
    assert [o.item for o in out] == [a, b] and len(avisos) == 1

def test_aceita_cerca_markdown():
    out, _ = resumir([a], lambda p: '```json\n[{"indice":0,"relevante":true,"resumo":"r","na_pratica":"p"}]\n```')
    assert out[0].resumo == "r"
```

- [ ] **Step 2:** `pytest tests/test_resumo.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `resumir`.
- [ ] **Step 4:** `pytest tests/test_resumo.py -v`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: resumo com IA sem confiar em links gerados`.

---

### Task 6: Boletim — montagem, persistência e formatação

**Files:**
- Create: `radar_dp/boletim.py`
- Test: `tests/test_boletim.py`

**Interfaces:**
- Consumes: `Boletim`, `ItemResumido`.
- Produces:
  - `RODAPE = "Informativo, não substitui a publicação oficial nem orientação jurídica."`
  - `SEM_NOVIDADES = "Sem novidades relevantes hoje."`
  - `salvar(b: Boletim, pasta: Path) -> Path` (`pasta/AAAA-MM-DD.json`, UTF-8, `ensure_ascii=False`, indentado).
  - `carregar(data: date, pasta: Path) -> Boletim | None`.
  - `ultimo_salvo(pasta: Path) -> date | None`.
  - `formatar_telegram(b: Boletim, limite: int = 4096) -> list[str]`. Usa HTML do Telegram (`<b>`, `<a href>`), com `html.escape` em todo texto vindo de fora. O cabeçalho é `📋 Radar DP — DD/MM/AAAA`. Cada item mostra título em negrito com link, órgão, resumo e "Na prática: …" (os dois últimos só se não vazios). Depois vêm os avisos e o rodapé. Quebra só entre itens, para nenhuma parte passar do `limite`.
  - `formatar_email(b: Boletim) -> tuple[str, str, str]`, que devolve `(assunto, texto_puro, html)`, com assunto `Radar DP — DD/MM/AAAA (N novidades)`.
  - `formatar_markdown(b: Boletim) -> str` (página do site).

- [ ] **Step 1: Testes que falham**

```python
def test_telegram_escapa_html():
    b = boletim_com(titulo="Lei <A> & B")
    msg = "".join(formatar_telegram(b))
    assert "Lei &lt;A&gt; &amp; B" in msg and RODAPE in msg

def test_telegram_divide_sem_cortar_item():
    b = boletim_com_n_itens(60)  # cada item ~300 chars
    partes = formatar_telegram(b)
    assert len(partes) > 1 and all(len(p) <= 4096 for p in partes)
    assert sum(p.count("<a href") for p in partes) == 60

def test_sem_itens_diz_sem_novidades():
    assert SEM_NOVIDADES in formatar_telegram(Boletim(D, [], []))[0]

def test_avisos_aparecem():
    assert "Fonte eSocial indisponível hoje." in formatar_telegram(Boletim(D, [], ["Fonte eSocial indisponível hoje."]))[0]

def test_salvar_carregar_e_ultimo(tmp_path):
    salvar(Boletim(date(2026,12,4), [], []), tmp_path); salvar(Boletim(date(2026,12,7), [], []), tmp_path)
    assert ultimo_salvo(tmp_path) == date(2026,12,7)
    assert carregar(date(2026,12,4), tmp_path).data == date(2026,12,4)

def test_email_assunto():
    assert formatar_email(boletim_com_n_itens(2))[0] == "Radar DP — 07/12/2026 (2 novidades)"
```

- [ ] **Step 2:** `pytest tests/test_boletim.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `boletim.py`.
- [ ] **Step 4:** `pytest tests/test_boletim.py -v`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: montagem e formatação do boletim`.

---

### Task 7: Envio por Telegram e e-mail

**Files:**
- Create: `radar_dp/envio.py`
- Test: `tests/test_envio.py`

**Interfaces:**
- Consumes: `Segredos`.
- Produces:
  - `enviar_telegram(mensagens: list[str], token: str, chat_ids: list[str], cliente: httpx.Client) -> None`. Faz `POST https://api.telegram.org/bot{token}/sendMessage` com `parse_mode=HTML` e `disable_web_page_preview=true`, para cada chat e cada parte, na ordem. Levanta exceção em resposta não-2xx.
  - `enviar_email(assunto: str, texto: str, html: str, segredos: Segredos, smtp_factory=smtplib.SMTP_SSL) -> None`. Usa `smtp.gmail.com:465`, login com `gmail_user` e `gmail_app_password`, e uma mensagem multipart/alternative. Os destinatários vão em **Bcc**, com `To` = remetente. Não faz nada se a lista estiver vazia.

- [ ] **Step 1: Testes que falham**

```python
def test_telegram_envia_partes_em_ordem(respx_mock): ...  # 2 chats × 2 partes = 4 POSTs, ordem preservada
def test_telegram_erro_levanta(respx_mock): ...          # 400 → exceção
def test_email_usa_bcc_e_app_password():
    fake = FakeSMTP()
    enviar_email("A", "t", "<p>t</p>", segredos, smtp_factory=lambda h, p: fake)
    assert fake.login_args == ("eu@gmail.com", "senha-app")
    assert fake.msg["Bcc"] == "a@x.com, b@x.com" and fake.msg["To"] == "eu@gmail.com"
```

- [ ] **Step 2:** `pytest tests/test_envio.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `envio.py`.
- [ ] **Step 4:** `pytest tests/test_envio.py -v`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: envio por Telegram e Gmail`.

---

### Task 8: Site (MkDocs)

**Files:**
- Create: `radar_dp/site.py`, `mkdocs.yml`, `site_src/sobre.md`
- Test: `tests/test_site.py`

**Interfaces:**
- Consumes: `carregar`, `formatar_markdown` (Task 6).
- Produces: `gerar_site(pasta_boletins: Path, pasta_site: Path) -> None`. Escreve `pasta_site/boletins/AAAA-MM-DD.md` para cada JSON, `pasta_site/index.md` (último boletim + link para o arquivo) e `pasta_site/arquivo.md` (lista do mais novo ao mais antigo). Não mexe em `sobre.md`.
- `mkdocs.yml`: `docs_dir: site_src`, `site_dir: _site`, tema `material` em `language: pt-BR`, nav Início / Arquivo / Sobre.
- `sobre.md`: como funciona, fontes, aviso legal (rodapé), aviso de dados pessoais e "como fazer o seu" (link para o README).

- [ ] **Step 1: Testes que falham**

```python
def test_gera_paginas(tmp_path):
    salvar(boletim(date(2026,12,4)), tmp_path/"b"); salvar(boletim(date(2026,12,7)), tmp_path/"b")
    gerar_site(tmp_path/"b", tmp_path/"s")
    assert (tmp_path/"s/boletins/2026-12-07.md").exists()
    arq = (tmp_path/"s/arquivo.md").read_text("utf-8")
    assert arq.index("07/12/2026") < arq.index("04/12/2026")
    assert "07/12/2026" in (tmp_path/"s/index.md").read_text("utf-8")
```

- [ ] **Step 2:** `pytest tests/test_site.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `site.py`, `mkdocs.yml` e `sobre.md`.
- [ ] **Step 4:** `pytest tests/test_site.py -v`. Esperado: PASS. Depois, `mkdocs build --strict`. Esperado: termina sem erro e cria `_site/index.html`.
- [ ] **Step 5:** Commit `feat: site estático dos boletins`.

---

### Task 9: Orquestração e CLI

**Files:**
- Create: `radar_dp/executar.py`, `radar_dp/__main__.py` (opcional)
- Test: `tests/test_executar.py`

**Interfaces:**
- Consumes: tudo acima.
- Produces:
  - `eh_dia_util(d: date) -> bool`: segunda a sexta e fora dos feriados nacionais (`holidays.Brazil()`). Feriados locais não contam aqui, porque são assunto do Plano 2.
  - `executar(data: date, raiz: Path, config: Config, segredos: Segredos, cliente: httpx.Client, fontes: list[Fonte] | None = None, gerar_fn: Callable[[str], str] | None = None) -> Boletim | None`. Retorna `None` em dia não útil. Fluxo:
    1. Se `carregar(data)` existe com `enviado_telegram` e `enviado_email` verdadeiros, retorna esse boletim sem enviar nada (trava contra execução dupla).
    2. Se o boletim já existe mas está parcialmente enviado, reaproveita-o e envia só o canal que falta. Não coleta de novo.
    3. Senão, `desde` = dia seguinte ao `ultimo_salvo()`, limitado a no máximo 7 dias antes de `data`. Sem histórico, `desde = data - 1`. `ate = data`.
    4. `coletar_todas` → `prefiltrar` → `Vistos.novos` → `resumir` → `Boletim` → `salvar`.
    5. Envia pelo Telegram, marca `enviado_telegram` e salva. Depois envia o e-mail, marca `enviado_email` e salva. Uma falha num canal não impede o outro, e o erro é registrado no log.
    6. `Vistos.marcar(todos os itens novos)` e salvar.
  - `main(argv: list[str] | None = None) -> int`. Aceita `--data AAAA-MM-DD` (padrão: hoje em `America/Sao_Paulo`) e `--raiz .`. Também gera o site via `gerar_site`. Devolve 1 se os dois canais falharem e 0 nos demais casos.

- [ ] **Step 1: Testes que falham** (fontes e IA falsas; Telegram com respx; SMTP falso)

```python
def test_fim_de_semana_nao_faz_nada(tmp_path): assert executar(date(2026,12,5), ...) is None
def test_feriado_nacional_nao_faz_nada(tmp_path): assert executar(date(2026,12,25), ...) is None

def test_execucao_dupla_nao_reenvia(tmp_path, respx_mock):
    executar(D, ...); executar(D, ...)
    assert telegram_route.call_count == 1 and smtp.enviados == 1

def test_reenvia_so_canal_que_faltou(tmp_path, respx_mock):
    # 1ª execução: Telegram 500, e-mail ok → 2ª execução: só Telegram é chamado, sem nova coleta
    ...

def test_janela_desde_ultimo_boletim(tmp_path):
    salvar(Boletim(date(2026,12,4), [], [], True, True), tmp_path/"data/boletins")
    executar(date(2026,12,7), ..., fontes=[espia])
    assert espia.janela == (date(2026,12,5), date(2026,12,7))

def test_ia_fora_ainda_envia(tmp_path, respx_mock):
    def falha(p): raise ErroIA("x")
    b = executar(D, ..., gerar_fn=falha)
    assert b.enviado_telegram and "Resumo automático indisponível hoje." in b.avisos
```

- [ ] **Step 2:** `pytest tests/test_executar.py -v`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `executar.py`. O `gerar_fn` padrão é `lambda p: gerar(p, config.provedores, segredos, cliente)`.
- [ ] **Step 4:** `pytest -v`, a suíte inteira. Esperado: PASS.
- [ ] **Step 5: Teste manual real (opcional, com as chaves do autor num `.env` fora do git).** Rodar `python -m radar_dp.executar --data <último dia útil>`. Esperado: mensagem no Telegram do autor, e-mail recebido e JSON criado em `data/boletins/`.
- [ ] **Step 6:** Commit `feat: orquestração diária com trava contra envio duplo`.

---

### Task 10: Workflow do GitHub Actions, despertador na Cloudflare e README

**Files:**
- Create: `.github/workflows/boletim.yml`, `.github/workflows/testes.yml`, `workers/despertador/{package.json,wrangler.toml,src/index.ts,test/index.test.ts}`, `README.md`

**Interfaces:**
- Consumes: `python -m radar_dp.executar`.
- Produces:
  - `boletim.yml`:
    - gatilhos `workflow_dispatch` e `schedule: "15 10 * * 1-5"` (reserva, 07:15 BRT);
    - `concurrency: {group: boletim, cancel-in-progress: false}`;
    - permissões `contents: write`, `pages: write`, `id-token: write`;
    - passos: checkout → setup-python 3.12 → `pip install -e .` → `python -m radar_dp.executar` com os 7 secrets do Task 1 como env → commit e push de `data/` e `site_src/` se houver mudança (autor "radar-dp-bot") → `mkdocs build --strict` → `actions/upload-pages-artifact` (`_site`) → `actions/deploy-pages`.
  - `testes.yml`: roda `pytest` em push e PR.
  - Worker `despertador`:
    - `wrangler.toml` com `crons = ["30 9 * * 1-5"]` (06:30 BRT);
    - `scheduled()` faz `POST https://api.github.com/repos/{GH_REPO}/actions/workflows/boletim.yml/dispatches` com body `{"ref":"main"}` e headers `Authorization: Bearer {GH_TOKEN}`, `Accept: application/vnd.github+json` e `User-Agent: radar-dp-despertador`;
    - `GH_REPO` como var e `GH_TOKEN` como secret (PAT fine-grained só com `Actions: write` neste repositório). Lança erro se o status não for 204.
  - `README.md`: o que é; o aviso legal; a regra de não enviar dados pessoais (e que o plano gratuito do Gemini pode usar as conversas para treinamento); um passo a passo de fork (criar o bot no @BotFather, obter o chat ID, criar a senha de app do Gmail com 2FA, criar as chaves Gemini e Groq, cadastrar os secrets, ativar o Pages com a fonte "GitHub Actions", fazer o deploy do despertador com `npx wrangler deploy`); o crédito ao ctresb/leis (MIT); e a licença.

- [ ] **Step 1: Teste do Worker que falha (vitest)**

```ts
it("dispara o workflow com ref main", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetchMock);
  await worker.scheduled({} as any, { GH_REPO: "u/radar-dp", GH_TOKEN: "t" }, ctx);
  expect(fetchMock).toHaveBeenCalledWith(
    "https://api.github.com/repos/u/radar-dp/actions/workflows/boletim.yml/dispatches",
    expect.objectContaining({ method: "POST", body: JSON.stringify({ ref: "main" }) }));
});
it("falha se GitHub não responder 204", async () => { /* 401 → rejects */ });
```

- [ ] **Step 2:** `cd workers/despertador && npm test`. Esperado: FAIL.
- [ ] **Step 3:** Implementar `src/index.ts` e `wrangler.toml`.
- [ ] **Step 4:** `npm test`. Esperado: PASS.
- [ ] **Step 5:** Escrever `boletim.yml`, `testes.yml` e o `README.md`. Validar a sintaxe dos workflows com `actionlint`, se estiver disponível; senão, com a primeira execução de `workflow_dispatch` depois do push.
- [ ] **Step 6:** Commit `feat: agendamento diário, deploy do site e README`.
- [ ] **Step 7 (com o autor, fora do código):** criar o repositório público no GitHub, cadastrar os secrets, ativar o Pages, fazer o deploy do Worker e rodar o `workflow_dispatch` uma vez. Esperado: boletim no Telegram e no e-mail da usuária e site publicado. Publicar no GitHub exige a confirmação do autor.
