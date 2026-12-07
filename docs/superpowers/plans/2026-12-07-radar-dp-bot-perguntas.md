# Radar DP — Acervo e Bot de Perguntas (Fase 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A usuária pergunta no Telegram ("quantos dias de férias com 10 faltas?") e a Claudinha do RH responde só com base nos artigos indexados, citando norma, artigo, link oficial e data do texto. Os comandos `/hoje`, `/prazos` e `/ajuda` também funcionam pelo bot.

**Architecture:**
- **Parte A (Python, GitHub Actions):** toda semana, um sparse checkout do `ctresb/leis` baixa só as normas configuradas. Elas são fatiadas por artigo (ou por súmula/OJ) e gravadas num SQL que recria a tabela FTS5 no Cloudflare D1. O site passa a publicar `api/boletins.json` e `api/prazos.json`, arquivos estáticos que o bot lê.
- **Parte B (TypeScript, Cloudflare Worker `workers/bot`):** recebe o webhook do Telegram e só atende chat IDs autorizados. O fluxo de uma pergunta é:
  1. A IA extrai os termos de busca.
  2. O FTS5 (BM25) e as referências diretas a artigos trazem os trechos.
  3. Se a pergunta é sobre notícia, o bot confirma no boletim e na página oficial (lista de domínios permitidos).
  4. A IA responde só com os trechos numerados.
  5. O Worker monta as fontes a partir dos trechos. **Link nunca vem da IA.**

**Tech Stack:**
- Python 3.12 (já existente).
- TypeScript, vitest e wrangler 4.
- Cloudflare D1 com FTS5 (`unicode61 remove_diacritics 2`).
- Nos testes, `node:sqlite` (Node 24, tem FTS5) faz o papel do D1.
- Gemini REST com Groq de reserva.

**Spec:** `docs/superpowers/specs/2026-12-06-radar-dp-design.md`, seções 6.3, 6.4, 6.6, 6.8 e 7.

## Global Constraints

- **Custo zero.** Limites do plano free do D1: 5 milhões de linhas lidas/dia, 100 mil escritas/dia, 500 MB por banco e 50 queries por invocação. A reindexação semanal precisa caber em 100 mil escritas: o alvo é menos de 15 mil trechos.
- **Não clonar o acervo inteiro (~8,5 GB).** Usar sparse checkout só dos caminhos configurados.
- **Crédito ao ctresb/leis (MIT)** no README e na página "Sobre".
- **Resposta só com base nos trechos.** Se não houver base, o texto é exatamente: `Não encontrei base nas normas indexadas para responder com segurança.`, seguido de uma sugestão de onde conferir.
- **Links e datas das fontes vêm sempre dos trechos ou dos itens do boletim, nunca da IA.**
- **Rodapé fixo em toda resposta:** `Informativo, não substitui a publicação oficial nem orientação jurídica.`
- **Toda fonte de norma mostra a data do texto:** `texto de AAAA-MM-DD` (`baixado_em` do cabeçalho).
- **Perguntas sobre notícias:** confirmar no item do boletim (link oficial) e, quando possível, na página oficial lida na hora. Domínios permitidos: `gov.br` e subdomínios, `in.gov.br`, `planalto.gov.br`, `normas.leg.br`, `stf.jus.br`, `tst.jus.br`. Se não houver confirmação oficial, o bot diz isso claramente e não completa com conhecimento da IA.
- **Só chat IDs autorizados.**
  - O secret `TELEGRAM_CHAT_IDS` guarda os IDs.
  - O webhook é validado pelo header `X-Telegram-Bot-Api-Secret-Token` (secret `WEBHOOK_SECRET`).
  - Chat não autorizado é ignorado sem resposta.
- **Mensagem com CPF ou PIS** (11 dígitos, com ou sem máscara): o bot recusa sem chamar a IA e lembra a regra: "Não envie dados pessoais de funcionários para o bot." Nada dessa mensagem é gravado.
- **Contexto da conversa:** as últimas 3 trocas por chat ficam no D1. O chat é guardado como sha256[:16] e as trocas mais antigas são apagadas.
- **Duplicatas:** cada `update_id` é processado uma vez só (tabela `updates`).
- **Telegram:** HTML com `escape` em todo texto dinâmico e mensagens de no máximo 4096 caracteres, quebradas por linha.
- **Segredos só em Cloudflare Secrets ou GitHub Secrets.** Nenhum chat ID ou token no repositório, e nenhum segredo em log.
- **Modelo de IA:** `gemini-2.5-flash` foi descontinuado e a API redireciona para `gemini-3.5-flash-lite` ([Models](https://ai.google.dev/gemini-api/docs/models), [Deprecations](https://ai.google.dev/gemini-api/docs/deprecations)). O config do boletim e o do bot passam a usar `gemini-3.5-flash-lite`. O Groq `llama-3.3-70b-versatile` continua de reserva.

## Review Focus

1. **A IA inventa citação ou link:** responde citando `[7]` quando só há 5 trechos, ou escreve uma URL no texto. Esperado: citação inválida é descartada, a URL no texto da IA é removida, e sem citação válida a resposta vira "Não encontrei base…". Teste: `renderiza: descarta citação fora do intervalo e remove URLs` na Task 8.
2. **Pergunta com termos que quebram o FTS5:** aspas, `*`, `-`, `OR` e acentos. Esperado: busca sem erro de sintaxe, sem acento casa com acento, e com zero termos não consulta. Teste: `consultaFts: escapa operadores e aspas` na Task 7.
3. **Telegram reenvia o mesmo update** (timeout do webhook). Esperado: uma resposta só. Teste: `webhook: update repetido não responde duas vezes` na Task 5.
4. **Artigo com sufixo e parágrafos** ("Art. 130-A", "§ 1º"), artigo enorme e a CF só nos arts. 7º a 11. Esperado: trecho por artigo com rótulo certo, partes `(parte 2)` abaixo de 4.000 caracteres, e só os artigos pedidos da CF. Teste: `test_fatia_*` na Task 1.
5. **IA fora do ar (Gemini e Groq).** Esperado: a resposta diz que a IA está indisponível agora e sugere tentar mais tarde. `/hoje` e `/prazos` continuam funcionando. Teste: `pergunta: IA fora responde aviso` na Task 8.

---

## File Structure

**Parte A (Python)**
- `radar_dp/acervo/__init__.py`
- `radar_dp/acervo/fatiar.py`: Markdown do ctresb/leis para `Trecho`.
- `radar_dp/acervo/montar.py`: lê a lista do config, fatia e gera o SQL. CLI `python -m radar_dp.acervo`.
- `radar_dp/site.py` (modificar): grava `api/boletins.json` e `api/prazos.json`.
- `config.yaml` (modificar): bloco `acervo:` e troca do modelo Gemini.
- `.github/workflows/acervo.yml`: semanal, com sparse checkout, SQL e `wrangler d1 execute`.
- `tests/test_acervo_fatiar.py`, `tests/test_acervo_montar.py` e `tests/fixtures/leis/…` (Markdown mínimo no formato real).

**Parte B (Worker)**
- `workers/bot/`: `package.json`, `wrangler.toml`, `tsconfig.json`, `schema.sql`.
- `workers/bot/src/index.ts`: roteamento do webhook.
- `workers/bot/src/telegram.ts`: envio, escape e quebra.
- `workers/bot/src/seguranca.ts`: chat autorizado, hash e detecção de CPF/PIS.
- `workers/bot/src/comandos.ts`: `/ajuda`, `/start`, `/hoje` e `/prazos`.
- `workers/bot/src/ia.ts`: Gemini com Groq de reserva.
- `workers/bot/src/busca.ts`: FTS5 e referências diretas.
- `workers/bot/src/noticias.ts`: casar a pergunta com o boletim e ler a página oficial.
- `workers/bot/src/pergunta.ts`: orquestra uma pergunta e renderiza a resposta.
- `workers/bot/src/memoria.ts`: trocas da conversa e `update_id`.
- `workers/bot/test/d1.ts`: adaptador `D1Database` sobre `node:sqlite` (só testes).
- `workers/bot/test/*.test.ts`.
- `.github/workflows/testes.yml` (modificar): job `bot` com Node 24.
- `README.md` (modificar): seção "Bot de perguntas" com o passo a passo.

---

## Parte A — Acervo e dados para o bot

### Task 1: Fatiar normas em trechos

**Files:** Create `radar_dp/acervo/__init__.py`, `radar_dp/acervo/fatiar.py`, `tests/test_acervo_fatiar.py`, `tests/fixtures/leis/` (one CLT-style file, one súmula, and a `constituicao.md` reduced to arts. 6–12, all in the real format seen on 07/12/2026).

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Trecho(apelido: str, norma: str, rotulo: str, texto: str, link: str, data_texto: str)`
    - `apelido`: e.g. "CLT".
    - `norma`: the file's `titulo`.
    - `rotulo`: "Art. 130", "Art. 130-A", "Súmula 10", or "Art. 7º (parte 2)".
  - `fatiar_norma(markdown: str, apelido: str, artigos: tuple[int, int] | None = None, max_chars: int = 4000) -> list[Trecho]`
    - Articles start at lines matching `^\*\*Art\. (\d+)(º|°|\.)?(-[A-Z])?`. The text runs until the next article or the next `#` heading.
    - The article number is normalized: `Art. 7º`, `Art. 10`, `Art. 130-A`.
    - `artigos=(7, 11)` keeps only that range.
    - Articles whose whole text is a revocation note (`^\*\*Art\. …\*\* \*\(.*revogad`) are dropped.
  - `fatiar_documento(markdown: str, apelido: str) -> list[Trecho]`: a single trecho for súmulas and OJs, with `rotulo` = the `# ` title without " do TST".
- Header handling:
  - YAML header (`---`): `titulo`, `fonte`, `baixado_em`.
  - `constituicao.md` has no YAML. Use `norma` = "Constituição Federal de 1988", the `link` from the first blockquote URL, and `data_texto` from "obtido em AAAA-MM-DD".
  - `data_texto` empty when the source doesn't give it.
- Splitting: an article longer than `max_chars` is cut at paragraph boundaries into `(parte N)`.

- [ ] **Step 1: Write the failing tests**
  - `test_fatia_clt_por_artigo`: "Art. 130" contains "30 (trinta) dias corridos" and "§ 2º". `link` is the `fonte`. `data_texto` == "2026-10-13".
  - `test_fatia_artigo_com_sufixo_e_ignora_revogado`: "Art. 130-A" with only a revocation note does not show up.
  - `test_fatia_artigo_grande_em_partes`: `max_chars=300`. Every `len(texto) <= 300`, and the labels are "(parte 1)", "(parte 2)".
  - `test_fatia_cf_so_arts_7_a_11`: `artigos=(7, 11)` gives exactly arts. 7º to 11. `link` starts with `https://www.planalto.gov.br`.
  - `test_fatia_sumula`: `rotulo == "Súmula nº 10"` and `link` is the TST PDF.
- [ ] **Step 2: Run and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_acervo_fatiar.py -q`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `fatiar.py` (regex plus line scan; YAML through `yaml.safe_load` of the header block). Add `radar_dp.acervo` to `pyproject.toml` packages.
- [ ] **Step 4: Run and confirm they pass.** Same command. Expected: PASS.
- [ ] **Step 5: Commit** `feat(acervo): fatiar normas do ctresb/leis por artigo`.

### Task 2: Montar o SQL do índice (lista no config)

**Files:** Create `radar_dp/acervo/montar.py`, `radar_dp/acervo/__main__.py`, `tests/test_acervo_montar.py`. Modify `config.yaml`, `radar_dp/config.py`, `tests/test_config.py`.

**Interfaces:**
- `config.yaml` gets the block below. The paths were confirmed via the GitHub API on 07/12/2026.

```yaml
acervo:
  repositorio: https://github.com/ctresb/leis.git
  normas:
    - {apelido: CLT, caminho: federal/decretos-lei/1943/del-5452-1943-05-01.md}
    - {apelido: CF, caminho: constituicao.md, artigos: [7, 11]}
    - {apelido: Lei do FGTS, caminho: federal/leis-ordinarias/1990/lei-8036-1990-05-11.md}
    - {apelido: Lei de Custeio da Previdência, caminho: federal/leis-ordinarias/1991/lei-8212-1991-07-24.md}
    - {apelido: Lei de Benefícios da Previdência, caminho: federal/leis-ordinarias/1991/lei-8213-1991-07-24.md}
    - {apelido: Lei do 13º, caminho: federal/leis-ordinarias/1962/lei-4090-1962-07-13.md}
    - {apelido: Lei do 13º (parcelas), caminho: federal/leis-ordinarias/1965/lei-4749-1965-08-12.md}
    - {apelido: Lei do DSR, caminho: federal/leis-ordinarias/1949/lei-605-1949-01-05.md}
    - {apelido: Lei do Vale-Transporte, caminho: federal/leis-ordinarias/1985/lei-7418-1985-12-16.md}
    - {apelido: Lei do Seguro-Desemprego, caminho: federal/leis-ordinarias/1990/lei-7998-1990-01-11.md}
    - {apelido: Lei da PLR, caminho: federal/leis-ordinarias/2000/lei-10101-2000-12-19.md}
    - {apelido: Lei da Empresa Cidadã, caminho: federal/leis-ordinarias/2008/lei-11770-2008-09-09.md}
    - {apelido: Lei do Aviso Prévio, caminho: federal/leis-ordinarias/2011/lei-12506-2011-10-11.md}
    - {apelido: LGPD, caminho: federal/leis-ordinarias/2018/lei-13709-2018-08-14.md}
    - {apelido: Lei da Igualdade Salarial, caminho: federal/leis-ordinarias/2023/lei-14611-2023-07-03.md}
    - {apelido: Decreto da Igualdade Salarial, caminho: federal/decretos/2023/dec-11795-2023-11-23.md}
    - {apelido: Lei das Cooperativas, caminho: federal/leis-ordinarias/1971/lei-5764-1971-12-16.md}
    - {apelido: Lei das Cooperativas de Crédito, caminho: federal/leis-complementares/2009/lcp-130-2009-04-17.md}
    - {apelido: Lei do Doméstico, caminho: federal/leis-complementares/2015/lcp-150-2015-06-01.md}
  pastas:
    - {apelido: TST, caminho: jurisprudencia/tst/sumulas}
    - {apelido: TST, caminho: jurisprudencia/tst/orientacoes-jurisprudenciais}
```

- Missing from the collection on 07/12/2026 (they go into the README as a known limitation, not into the config): Decreto 3.048/1999, Portaria MTP 671/2021, IN RFB 2.237/2024.
- Produces:
  - `NormaAcervo(apelido, caminho, artigos: tuple[int,int] | None)` and `PastaAcervo(apelido, caminho)`.
  - `Config.acervo_repositorio: str = ""`, `Config.acervo_normas: list[NormaAcervo] = []`, `Config.acervo_pastas: list[PastaAcervo] = []`.
  - `montar_trechos(raiz_leis: Path, config: Config) -> tuple[list[Trecho], list[str]]`. Returns the trechos plus warnings like "Arquivo ausente no acervo: <caminho>". A missing file is a warning, never an error.
  - `gerar_sql(trechos: list[Trecho]) -> str`, which produces:
    - `DROP TABLE IF EXISTS trechos;`
    - `CREATE VIRTUAL TABLE trechos USING fts5(apelido, norma, rotulo, texto, link UNINDEXED, data_texto UNINDEXED, tokenize='unicode61 remove_diacritics 2');`
    - one `INSERT INTO trechos VALUES (...)` per trecho, with literals escaped (`'` → `''`).
    - Nothing else: no `BEGIN`/`COMMIT`, which D1 rejects.
  - CLI: `python -m radar_dp.acervo --leis <dir> --config config.yaml --saida acervo.sql`. It prints the warnings and `N trechos`, and exits with 1 if `N == 0` (protects against wiping the index).

- [ ] **Step 1: Write the failing tests**
  - `test_montar_com_fixtures`: the fixture dir mimics the paths. Covers the CLT, the CF with arts. 7–11, and the súmulas folder. A missing path becomes a warning.
  - `test_sql_roda_no_sqlite_com_fts5`: run `gerar_sql` on `sqlite3` in memory. `SELECT rotulo FROM trechos WHERE trechos MATCH 'ferias'` finds "Art. 130", because the accent is removed.
  - `test_sql_escapa_aspas`: a text with `'` round-trips intact.
  - `test_cli_sem_trechos_sai_com_1`.
  - `test_config_le_acervo`: in `test_config.py`, the real config has more than 15 normas and the CLT is first.
- [ ] **Step 2: Run and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_acervo_montar.py tests/test_config.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** The `.md` files in each folder are read in `sorted()` order. Also switch `ia.provedores[0].modelo` in `config.yaml` to `gemini-3.5-flash-lite`.
- [ ] **Step 4: Run and confirm they pass.** Run the full suite with `pytest -q`. Expected: PASS. If `test_config` pins the model name, update it to the new value.
- [ ] **Step 5: Commit** `feat(acervo): índice FTS5 das normas configuradas`.

### Task 3: Workflow semanal de reindexação

**Files:** Create `.github/workflows/acervo.yml`. Modify `README.md` (short section; the full guide is in Task 9).

**Interfaces:**
- Triggers: `workflow_dispatch` plus `schedule: "0 9 * * 0"` (Sunday 06:00 BRT).
- Steps:
  1. `actions/checkout@v5`.
  2. Sparse checkout of the collection:

     ```bash
     git clone --depth 1 --filter=blob:none --no-checkout --sparse https://github.com/ctresb/leis.git leis
     cd leis
     git sparse-checkout set --no-cone $(python -m radar_dp.acervo --caminhos --config ../config.yaml)
     git checkout
     ```

     `--caminhos` prints the configured paths, one per line, with folders ending in `/`.
  3. `python -m radar_dp.acervo --leis leis --config config.yaml --saida acervo.sql`.
  4. `npx --yes wrangler@4 d1 execute radar-dp --remote --file acervo.sql`, with env `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` (secrets).
  5. If either secret is missing, a step prints "Cloudflare não configurado; índice não enviado" and ends with success, so the repo stays forkable.
- `--caminhos` gets a test: `test_cli_caminhos_lista_config`.

- [ ] **Step 1: Write the failing test** `test_cli_caminhos_lista_config`.
- [ ] **Step 2: Run and confirm it fails.** Run: `.venv/Scripts/python -m pytest tests/test_acervo_montar.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `--caminhos` and the workflow.
- [ ] **Step 4: Verify locally that the real sparse checkout works.**
  1. Run the three clone/sparse commands above into the scratchpad.
  2. Run `python -m radar_dp.acervo --leis <scratch>/leis --config config.yaml --saida <scratch>/acervo.sql`.
  3. Expected: more than 2,000 and fewer than 15,000 trechos, and the warnings list only the paths that really are missing.
  4. Load the SQL into local `sqlite3` and search for "ferias": the CLT's "Art. 130" is among the first 5.
  5. Record the trecho count and the size in the ledger.
- [ ] **Step 5: Commit** `ci(acervo): reindexação semanal no D1`.

### Task 4: JSON estático para o bot (`api/boletins.json`, `api/prazos.json`)

**Files:** Modify `radar_dp/site.py`, `tests/test_site.py`.

**Interfaces:**
- `gerar_site` (existing signature) also writes the following files when it gets `regras_path`; `boletins.json` is always written:
  - `site_src/api/boletins.json`: `{"gerado_em": "AAAA-MM-DD", "boletins": [{"data", "itens": [{"titulo","orgao","fonte","link","resumo","na_pratica"}], "avisos", "prazos": [AlertaPrazo.to_dict()]}]}`.
    - Covers the last 30 saved bulletins, newest first.
    - Uses `ensure_ascii=False`.
  - `site_src/api/prazos.json`: `{"gerado_em": ..., "proximos": [{"data","obrigacao","base_legal","link"}], "em_revisao": N}`.
    - `proximos` holds due dates of **validated** rules in the next 60 days, sorted.
    - `em_revisao` is the number of unvalidated rules.
- MkDocs copies `.json` files from `docs_dir`, so the site serves them at `<site_url>api/…`.

- [ ] **Step 1: Write the failing tests.**
  - `test_api_boletins_json`: 2 bulletins, newest first, link preserved.
  - `test_api_prazos_json_so_validadas`.
  - `test_api_sem_regras_nao_gera_prazos_json`.
- [ ] **Step 2: Run and confirm they fail.** Run: `.venv/Scripts/python -m pytest tests/test_site.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** Run `pytest -q`, then `mkdocs build --strict`. Expected: PASS, and `_site/api/boletins.json` exists.
- [ ] **Step 5: Commit** `feat(site): JSON de boletins e prazos para o bot`.

---

## Parte B — Worker `workers/bot`

Every worker task runs its tests with `cd workers/bot && npm test`. The D1 used in tests is `test/d1.ts`, a minimal `D1Database` (`prepare().bind().all()/first()/run()`, `batch`, `exec`) over `node:sqlite` `DatabaseSync(':memory:')`, which has FTS5. `fetch` is mocked with `vi.stubGlobal`.

### Task 5: Esqueleto do bot (webhook, segurança, memória, `/ajuda`)

**Files:**
- Create `workers/bot/package.json` (copy of the despertador's, with `name: radar-dp-bot`, plus `typescript` and `@cloudflare/workers-types` in devDeps).
- Create `workers/bot/wrangler.toml`, `tsconfig.json`, `schema.sql`, `src/index.ts`, `src/telegram.ts`, `src/seguranca.ts`, `src/memoria.ts`, `src/comandos.ts`, `test/d1.ts`, and `test/webhook.test.ts`.
- Modify `.github/workflows/testes.yml`: new job `bot`, Node 24, `npm install && npm test`.

**Interfaces:**
- `wrangler.toml`:
  - `name = "radar-dp-bot"`.
  - `[[d1_databases]] binding = "DB", database_name = "radar-dp", database_id = "COLE_AQUI_O_ID"`.
  - `[vars]`: `SITE_URL = "https://luuizpinheiro.github.io/radar-dp/"`, `ASSISTENTE = "Claudinha do RH"`, `GEMINI_MODELO = "gemini-3.5-flash-lite"`, `GROQ_MODELO = "llama-3.3-70b-versatile"`.
  - A comment lists the secrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_IDS`, `WEBHOOK_SECRET`, `GEMINI_API_KEY`, `GROQ_API_KEY`.
- `schema.sql`:
  - `CREATE TABLE IF NOT EXISTS updates (update_id INTEGER PRIMARY KEY, ts INTEGER NOT NULL);`
  - `CREATE TABLE IF NOT EXISTS conversas (chat TEXT NOT NULL, ts INTEGER NOT NULL, pergunta TEXT NOT NULL, resposta TEXT NOT NULL);`
  - an index on `conversas(chat, ts)`.
- `interface Env { DB: D1Database; SITE_URL; ASSISTENTE; GEMINI_MODELO; GROQ_MODELO; TELEGRAM_TOKEN; TELEGRAM_CHAT_IDS; WEBHOOK_SECRET; GEMINI_API_KEY?; GROQ_API_KEY? }`
- `seguranca.ts`:
  - `autorizado(chatId: number, env) -> boolean` (CSV in the secret).
  - `hashChat(chatId) -> Promise<string>` (sha256 hex[:16] via `crypto.subtle`).
  - `temDadoPessoal(texto) -> boolean`: matches `\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b` (CPF) or `\b\d{3}\.?\d{5}\.?\d{2}-?\d\b` (PIS).
- `memoria.ts`:
  - `primeiraVez(db, updateId) -> Promise<boolean>`: `INSERT OR IGNORE`, then check `changes`.
  - `ultimasTrocas(db, chatHash, n=3)`.
  - `guardarTroca(db, chatHash, pergunta, resposta)`: inserts, then deletes everything except the 3 most recent rows for that chat.
- `telegram.ts`:
  - `esc(texto)`.
  - `quebrar(texto, limite=4096) -> string[]`: breaks on `\n`, never in the middle of a tag.
  - `enviar(env, chatId, html)`: `sendMessage` with `parse_mode: "HTML"` and `disable_web_page_preview: true`, sent in parts.
- `index.ts` `fetch` handler:
  - Only accepts `POST /telegram`. Any other path returns 404.
  - Checks `X-Telegram-Bot-Api-Secret-Token === WEBHOOK_SECRET` (otherwise 401).
  - Ignores updates without `message.text` and unauthorized chats; both return 200 with no reply.
  - Dedups via `primeiraVez`.
  - Personal data in the message: replies with `AVISO_DADOS = "🔒 Não envie dados pessoais de funcionários (CPF, PIS etc.) para o bot. Reformule a pergunta sem esses dados."`.
  - `/start` and `/ajuda` reply with `textoAjuda(env.ASSISTENTE)`. That text lists `/hoje`, `/prazos`, a question example and the footer.
  - Any other text calls `responderPergunta`, which is a stub until Task 8 and replies with the help text.
  - Always returns 200 after processing.

- [ ] **Step 1: Write the failing tests** in `test/webhook.test.ts`:
  - `webhook: sem secret correto → 401`
  - `webhook: chat não autorizado é ignorado` (fetch to Telegram never called)
  - `webhook: update repetido não responde duas vezes`
  - `webhook: CPF é recusado sem chamar IA` (the only fetch is `sendMessage` with AVISO_DADOS, and nothing is saved in `conversas`)
  - `/ajuda responde com comandos`
  - `quebrar respeita 4096 e não corta tag`
  - `guardarTroca mantém só as 3 últimas`
- [ ] **Step 2: Run and confirm they fail.** Run: `cd workers/bot && npm install && npm test`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run and confirm they pass.** Same command. Expected: PASS. Also run `npx tsc --noEmit`: no errors.
- [ ] **Step 5: Commit** `feat(bot): webhook do Telegram com chats autorizados, dedup e proteção de dados`.

### Task 6: `/hoje` e `/prazos`

**Files:** Modify `src/comandos.ts`, `src/index.ts`. Create `test/comandos.test.ts`.

**Interfaces:**
- `buscarJson<T>(env, caminho: "api/boletins.json" | "api/prazos.json") -> Promise<T | null>`. Fetch with a 10 s timeout. A network error or non-200 status returns `null`.
- `cmdHoje(env, hoje: string) -> Promise<string>`:
  - Uses the most recent bulletin.
  - If its date is not today, the title says "Último boletim (dd/mm)".
  - Lists the numbered titles with official links and the "Na prática" line, then the deadlines of that bulletin.
  - On failure: "Não consegui abrir o boletim agora. Veja no site: <SITE_URL>".
- `cmdPrazos(env) -> Promise<string>`:
  - One line per deadline: `• dd/mm — <obrigação> (<a href=link>base legal</a>)`.
  - Empty list: "Nenhum prazo validado nos próximos 60 dias."
  - When `em_revisao > 0`, adds "<N> regra(s) aguardando validação: <SITE_URL>prazos-em-revisao/".
- "Today" is the date in America/Sao_Paulo (`Intl.DateTimeFormat`).

- [ ] **Step 1: Write the failing tests**:
  - `/hoje mostra itens com link`
  - `/hoje avisa quando é boletim antigo`
  - `/prazos lista e avisa regras em revisão`
  - `/prazos com site fora responde aviso`
  - `/hoje escapa HTML do título`
- [ ] **Step 2: Run and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run and confirm they pass.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): comandos /hoje e /prazos`.

### Task 7: Busca no acervo e cliente de IA

**Files:** Create `src/busca.ts`, `src/ia.ts`, `test/busca.test.ts`, `test/ia.test.ts`.

**Interfaces:**
- `type Trecho = { apelido; norma; rotulo; texto; link; data_texto }`.
- `consultaFts(termos: string[]) -> string`:
  - For each term, strip accents, keep only `[\p{L}\p{N} ]`, and drop empty terms. Terms with a space become a phrase `"..."`; others are quoted (`"ferias"`).
  - Terms are joined with ` OR `. At most 12 terms.
  - Returns `""` when there are no terms.
- `referenciasDiretas(pergunta: string) -> {apelido?: string; artigo: string}[]`: detects "art. 130", "artigo 7º", "art. 130-A", and optionally "da CLT" / "da CF".
- `buscar(db, termos: string[], pergunta: string, k = 8) -> Promise<Trecho[]>`:
  - Fetches the direct references first: `rotulo = 'Art. N'`, or `LIKE 'Art. N (parte%'`, filtered by `apelido` when given.
  - Then runs `SELECT … FROM trechos WHERE trechos MATCH ? ORDER BY bm25(trechos, 5.0, 1.0, 3.0, 1.0) LIMIT ?`.
  - Merges without duplicates, up to `k`.
  - With an empty query and no references, returns `[]` without running SQL.
- `gerarIA(env, prompt: string, json: boolean) -> Promise<string>`:
  - Calls Gemini `v1beta/models/{GEMINI_MODELO}:generateContent` with the `x-goog-api-key` header and `responseMimeType: application/json` when `json`.
  - If Gemini fails (non-2xx or empty), calls Groq (`/openai/v1/chat/completions`).
  - If both fail, throws `ErroIA`.
  - Errors never include the key. Timeout is 25 s per provider.

- [ ] **Step 1: Write the failing tests**:
  - `consultaFts: escapa operadores e aspas` (input `['férias "x"', 'a OR b', '-*', '']` gives a valid query that runs on node:sqlite without error)
  - `buscar: acha Art. 130 da CLT por "ferias"` (fixture with 3 trechos)
  - `buscar: referência direta "art. 130-A da CLT" vem primeiro`
  - `buscar: sem termos não consulta`
  - `gerarIA: cai no Groq quando Gemini dá 429`
  - `gerarIA: os dois fora lançam ErroIA sem vazar chave`
- [ ] **Step 2: Run and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run and confirm they pass.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): busca FTS5 no acervo e IA com reserva`.

### Task 8: Responder perguntas (leis e notícias)

**Files:** Create `src/noticias.ts`, `src/pergunta.ts`, `test/pergunta.test.ts`. Modify `src/index.ts` (swap the stub).

**Interfaces:**
- `planejar(env, pergunta, historico) -> Promise<{tipo: "lei" | "noticia"; termos: string[]}>`:
  - JSON prompt: "classify and extract up to 8 search terms and synonyms (e.g., férias → 'férias', 'período aquisitivo')".
  - If the JSON is invalid: `tipo: "lei"`, and the terms are the question's words with more than 3 letters.
- `noticias.ts`:
  - `casarNoticias(boletins, termos, max = 3) -> ItemNoticia[]`: scores by terms in title/resumo, no accents, last 30 days.
  - `dominioOficial(url) -> boolean`: https only, host in the Global Constraints list or a subdomain of it.
  - `lerPaginaOficial(url) -> Promise<string>`:
    - Only when `dominioOficial`.
    - Strips `<script>`, `<style>` and tags, collapses whitespace, and caps at 6,000 characters.
    - Timeout 10 s; on failure returns `""`.
- Sources used in the answer: `type Fonte = { n: number; titulo: string; link: string; data?: string; texto: string }`.
  - Law trechos become `titulo` = `${apelido} — ${rotulo}` with `data` = `data_texto`.
  - News items become `titulo` = the item title, `data` = the bulletin date, and `texto` = resumo plus the official page.
- Answer prompt (JSON):

  ```json
  {"resposta": "...", "citacoes": [1, 3], "sem_base": false}
  ```

  - Rules for the AI:
    - Use only the numbered sources.
    - Cite as [n].
    - Don't write links.
    - If the sources don't support the answer, set `sem_base: true`.
    - For news, without an official source with the content, `sem_base: true`.
  - It includes the last 3 exchanges as context and the profile (cooperativa de crédito, PR).
- `renderizar(resp, fontes, assistente) -> string` (pure):
  - Drops citations that aren't valid `n` values.
  - Strips `https?://\S+` from the AI text.
  - If `sem_base` or there are no valid citations:
    - `Não encontrei base nas normas indexadas para responder com segurança.`
    - followed by `Confira em: <a href="https://www.planalto.gov.br/">Planalto</a> ou na fonte oficial do assunto.`
    - For news: `Não consegui confirmar essa notícia em fonte oficial.`
  - Otherwise: the escaped text, then `📚 <b>Fontes</b>`, one line per cited source: `[n] <a href="link">titulo</a> (texto de AAAA-MM-DD)`.
  - Always ends with the footer.
- `responderPergunta(env, chatId, pergunta) -> Promise<string>`:
  1. history
  2. `planejar`
  3. `buscar` (k = 8)
  4. if `noticia`: `buscarJson("api/boletins.json")`, then `casarNoticias`, then `lerPaginaOficial` of the best match
  5. if there are no sources: `sem_base` without calling the answer AI
  6. answer AI
  7. `renderizar`
  8. `guardarTroca`, storing the rendered answer text without HTML
  9. return
  - Sends `sendChatAction typing` at the start.
  - On `ErroIA`: "😕 A IA está indisponível agora. Tente de novo em alguns minutos. Enquanto isso, /hoje e /prazos funcionam."

- [ ] **Step 1: Write the failing tests**:
  - `pergunta: responde citando artigo com link e data do texto`
  - `renderiza: descarta citação fora do intervalo e remove URLs`
  - `pergunta: sem trechos responde "Não encontrei base" sem chamar a IA de resposta`
  - `pergunta: notícia confirmada usa link oficial do boletim`
  - `pergunta: notícia sem fonte oficial diz que não confirmou` (link not from gov.br is never fetched)
  - `dominioOficial: aceita gov.br e subdomínios, recusa gov.br.exemplo.com e http`
  - `pergunta: IA fora responde aviso`
  - `pergunta: usa as 3 últimas trocas no prompt`
- [ ] **Step 2: Run and confirm they fail.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run and confirm they pass.** Run `npm test` and `npx tsc --noEmit`. Expected: PASS, no type errors.
- [ ] **Step 5: Commit** `feat(bot): perguntas com resposta baseada no acervo e confirmação oficial de notícias`.

### Task 9: Guia de instalação do bot e página "Sobre"

**Files:** Modify `README.md`, `site_src/sobre.md`.

**Interfaces:** documentation only. The README section "Bot de perguntas (Cloudflare)" lists the steps in PowerShell, in order:
1. `cd workers\bot`, `npm install` and `npx wrangler login`.
2. `npx wrangler d1 create radar-dp`, then paste the `database_id` into `wrangler.toml`.
3. `npx wrangler d1 execute radar-dp --remote --file schema.sql`.
4. `npx wrangler secret put` for each of the 5 secrets (what each one is and where to get it).
5. `npx wrangler deploy`.
6. Create a Cloudflare API token ("Edit Cloudflare Workers" template plus D1 Edit) and add the GitHub secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. Then run the "Acervo" workflow manually.
7. Register the webhook. This PowerShell command uses environment variables so the token doesn't go into history:
   `Invoke-RestMethod "https://api.telegram.org/bot$env:TG/setWebhook" -Method Post -Body @{url="https://radar-dp-bot.<subdominio>.workers.dev/telegram"; secret_token=$env:WH}`

Also in the README:
- "Limitações": normas missing from the collection, plus "texto do acervo pode atrasar em relação ao Planalto".
- Credit to ctresb/leis.

`sobre.md` says what the bot answers, what it doesn't answer, and the personal-data rule.

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Verify.** `mkdocs build --strict` passes. Then run the whole suite: `pytest -q` and `cd workers/bot && npm test`. Expected: all PASS.
- [ ] **Step 3: Commit** `docs(bot): guia de instalação do bot de perguntas`.
