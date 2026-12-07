# Prazos pelo Telegram Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Claudinha do RH passa a validar, criar (passo a passo), corrigir e remover regras de `data/prazos.yaml` pelo Telegram, gravando no GitHub e remontando o site sozinha.

**Architecture:** O Worker `workers/bot` ganha um fluxo `/gerenciar` com botões (callback_query) e estado em D1 (`rascunhos`). As regras são lidas e gravadas pela API de conteúdo do GitHub, editando o YAML com o pacote `yaml` (preserva comentários). O cálculo de vencimentos é copiado para TypeScript e usa `api/feriados.json`, publicado pelo site Python; um arquivo de casos compartilhado prova que os dois cálculos coincidem. Um workflow novo "Site" remonta o Pages a cada push em `data/prazos.yaml`.

**Tech Stack:** TypeScript (Cloudflare Workers, vitest, `yaml` ^2), Python 3.12 (holidays, pytest), GitHub Actions, API do Telegram e do GitHub.

**Spec:** `docs/superpowers/specs/2026-12-07-prazos-pelo-telegram-design.md`

## Global Constraints

- Fonte única: `data/prazos.yaml`. O bot só grava regras que `radar_dp/prazos/regras.py::_montar` aceitaria (mesmos tipos, parâmetros, faixas, `base_legal` não vazia, `link` começando com `https://` ou `http://`).
- Comentários, ordem e regras não tocadas do `prazos.yaml` ficam idênticos após qualquer edição.
- Regra criada pelo Telegram: `validado: true`. "Está certo" e "Salvar" de correção também gravam `validado: true`.
- Quem pode usar: qualquer chat de `TELEGRAM_CHAT_IDS`; botões só de chat privado autorizado.
- Token do GitHub (`GH_TOKEN`, fine-grained, Contents: Read and write, só `radar-dp`) nunca em log, URL ou mensagem. Repositório em `[vars] GH_REPO = "LuuizPinheiro/radar-dp"`.
- Commit: `prazos: <validar|criar|corrigir|remover> <id> (via Telegram)`.
- Rascunho expira em 30 minutos sem resposta.
- Workflow "Site": grupo de concorrência `site` (nunca `boletim`); não coleta nem envia boletim.
- Textos em português simples; nada é gravado antes de "Salvar"/"Está certo"/"Remover".

## Review Focus

1. **Duas edições ao mesmo tempo** (os dois salvam quase juntos, ou o boletim faz commit no meio). Esperado: em 409 relê o arquivo, reaplica a mudança uma vez; se falhar de novo, "Não consegui salvar agora, tente de novo." e nada dito como salvo. Teste: `github: conflito relê e reaplica uma vez` (Task 4).
2. **YAML gerado pelo bot e lido pelo Python.** Esperado: a saída do bot carrega em `carregar_regras` sem erro. Teste: `test_saida_do_bot_carrega` (Task 3, lado Python) + snapshot `arquivo: saída igual ao fixture` (Task 3, lado TS).
3. **Botão velho ou rascunho expirado** (ela toca num botão de ontem). Esperado: "Essa ação expirou. Use /gerenciar para começar de novo." Teste: `gerenciar: botão sem rascunho ou expirado avisa` (Task 6).
4. **Respostas inválidas no passo a passo** ("35", "31/02", "abc", link sem http, obrigação vazia). Esperado: explica em uma linha e repete a mesma pergunta, sem avançar. Teste: `gerenciar: resposta inválida repete a pergunta` (Task 6).
5. **GitHub fora ou `GH_TOKEN` ausente.** Esperado: "Não consegui acessar o calendário no GitHub agora." e nenhum "salvo". Teste: `gerenciar: sem GH_TOKEN avisa e não grava` (Task 6).

---

### Task 1: Feriados publicados, casos compartilhados e workflow "Site"

**Files:**
- Modify: `radar_dp/site.py` (novo `_gerar_api_feriados`, chamado em `gerar_site`; novo `main` para `python -m radar_dp.site`)
- Create: `radar_dp/site_cli.py` *(ou `__main__` em `site.py`; escolha do construtor)*, `.github/workflows/site.yml`, `tests/fixtures/vencimentos.json`
- Test: `tests/test_site.py`, `tests/test_vencimentos_compartilhados.py`

**Interfaces:**
- Produces: `api/feriados.json` = `{"gerado_em": "AAAA-MM-DD", "nacionais": ["AAAA-MM-DD", ...]}` com os feriados de `holidays.Brazil()` (sem subdivisão) de `hoje.year` até `hoje.year + 3`, ordenados.
- Produces: `tests/fixtures/vencimentos.json` = `{"feriados": ["AAAA-MM-DD", ...], "casos": [{"regra": {<campos do YAML>}, "a_partir": "AAAA-MM-DD", "n": 3, "esperado": ["AAAA-MM-DD", ...]}]}`. `feriados` = `holidays.Brazil()` de 2026 a 2030. Casos: as 8 regras com data do `data/prazos.yaml` atual a partir de 2026-12-07, mais `mensal_dia` dia 31 (fevereiro usa o último dia), `mensal_dia` dia 31 com `prorroga` (cruza para o mês seguinte), `anual` 30/11 com `antecipa`, `mensal_n_dia_util` n=5 com `salario`, `mensal_ultimo_dia_util`, `datas` com uma data passada e uma futura. Os `esperado` são gerados uma vez pelo `proximos_vencimentos` do Python e revisados à mão.
- Produces: CLI `python -m radar_dp.site --raiz .` que só roda `gerar_site(...)` com `Calendario(config.uf, config.feriados_locais)` e `hoje` em America/Sao_Paulo.

- [ ] **Step 1: Write the failing tests**
  - `test_api_feriados`: `gerar_site(..., hoje=date(2026,12,7))` grava `api/feriados.json`; contém `"2026-12-25"`, `"2027-04-21"`, `"2029-11-20"`; não contém `"2026-08-15"` (feriado só local); está ordenado.
  - `test_vencimentos_compartilhados`: para cada caso do fixture, `proximos_vencimentos(_montar(caso["regra"]), date.fromisoformat(caso["a_partir"]), caso["n"], Calendario())` == `esperado`.
  - `test_cli_site_nao_envia`: `main(["--raiz", tmp])` com boletins de fixture gera `site_src/index.md` e `api/feriados.json` sem chamar rede (sem httpx).
- [ ] **Step 2: Run** `.venv/Scripts/python -m pytest -q tests/test_site.py tests/test_vencimentos_compartilhados.py` — Expected: FAIL.
- [ ] **Step 3: Implement** `_gerar_api_feriados(pasta_site, hoje)` e a CLI; gere o fixture com os valores do Python (escreva o JSON à mão a partir de uma execução única e revise as datas de dezembro/janeiro manualmente).
- [ ] **Step 4: Workflow** `.github/workflows/site.yml`: `on: push: paths: [data/prazos.yaml]` + `workflow_dispatch`; `concurrency: {group: site, cancel-in-progress: true}`; checkout `main`, Python 3.12, `pip install -e .`, `python -m radar_dp.site`, `mkdocs build --strict` (env `NO_MKDOCS_2_WARNING: "1"`), `upload-pages-artifact`, job `publicar` com `deploy-pages@v4`; permissões `contents: read, pages: write, id-token: write`. Não faz commit.
- [ ] **Step 5: Run** `.venv/Scripts/python -m pytest -q` e `mkdocs build --strict` — Expected: PASS.
- [ ] **Step 6: Commit** `feat(site): feriados para o bot, casos de vencimento compartilhados e workflow Site`

### Task 2: Regras e cálculo de vencimentos em TypeScript

**Files:**
- Create: `workers/bot/src/prazos/regras.ts`, `workers/bot/src/prazos/calculo.ts`
- Test: `workers/bot/test/prazos-calculo.test.ts`

**Interfaces:**
- Consumes: `tests/fixtures/vencimentos.json` (Task 1), lido no teste via `readFileSync("../../tests/fixtures/vencimentos.json")`.
- Produces (`regras.ts`):
  - `type Tipo = "mensal_dia" | "mensal_n_dia_util" | "mensal_ultimo_dia_util" | "anual" | "datas" | "informativo"`
  - `type Regra = { id: string; obrigacao: string; esfera: "governo" | "empregador"; tipo: Tipo; parametros: Record<string, unknown>; ajuste: "antecipa" | "prorroga" | "nenhum"; dias_uteis: "nacional" | "salario"; base_legal: string; link: string; validado: boolean; observacao?: string }`
  - `validarRegra(dados: unknown): { regra: Regra } | { erro: string }` — mesmas regras e mensagens equivalentes às de `_montar` (incl. defaults `ajuste: "nenhum"`, `dias_uteis: "nacional"`).
  - `novoId(obrigacao: string, existentes: string[]): string` — minúsculas, sem acento, não alfanumérico → `-`, sem hífens nas pontas, máx. 40; se existir, sufixo `-2`, `-3`…
  - `descrever(r: Regra): string` — frase do "Quando:" (ex.: "todo dia 20; se cair em fim de semana ou feriado, antecipa"), coerente com `radar_dp/site.py::_descricao`.
- Produces (`calculo.ts`):
  - `type Feriados = Set<string>` (AAAA-MM-DD)
  - `diaUtil(d: string, tipo: "nacional" | "salario", feriados: Feriados): boolean`
  - `proximosVencimentos(r: Regra, aPartir: string, n: number, feriados: Feriados): string[]` — porta fiel de `calculo.py` (inclui começar um mês antes e `MESES_A_FRENTE = 36`). Datas como string ISO; aritmética em UTC.

- [ ] **Step 1: Write the failing tests**
  - `calculo: casos compartilhados com o Python` — para cada caso do fixture, com feriados = `holidays` do Python do fixture *(o fixture da Task 1 inclui `"feriados": [...]` de 2026–2030 para o teste não depender da rede)*, `proximosVencimentos(...)` == `esperado`.
  - `validarRegra: recusa o que o Python recusa` — tipo desconhecido; `dia: 0`; `dia: 32`; `n: 23`; `anual` 31/02; `datas: ["2027-13-01"]`; `base_legal: ""`; `link: "www.x.com"`; `esfera: "outro"`; `validado: "sim"`; cada um retorna `{erro}`.
  - `novoId: gera slug único` — `novoId("Vale-Transporte: entrega", [])` == `"vale-transporte-entrega"`; com esse id já existente → `"vale-transporte-entrega-2"`.
- [ ] **Step 2: Run** `cd workers/bot && npx vitest run test/prazos-calculo.test.ts` — Expected: FAIL (módulos ausentes).
- [ ] **Step 3: Implement** os dois módulos.
- [ ] **Step 4: Run** `npx vitest run && npx tsc --noEmit` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): regras e cálculo de vencimentos em TypeScript, conferidos com o Python`

### Task 3: Edição do prazos.yaml preservando o arquivo

**Files:**
- Modify: `workers/bot/package.json` (dependência `yaml` ^2)
- Create: `workers/bot/src/prazos/arquivo.ts`, `workers/bot/test/fixtures/prazos-entrada.yaml` (cópia do `data/prazos.yaml` atual), `workers/bot/test/fixtures/prazos-saida.yaml`
- Test: `workers/bot/test/prazos-arquivo.test.ts`, `tests/test_prazos_bot.py`

**Interfaces:**
- Consumes: `Regra`, `validarRegra` (Task 2).
- Produces (`arquivo.ts`), todas puras, recebem e devolvem o texto do YAML:
  - `lerRegras(texto: string): Regra[]` (lança `Error` se alguma regra é inválida)
  - `validarNoTexto(texto: string, id: string, opcoes: { apagarObservacao: boolean }): string`
  - `criarNoTexto(texto: string, regra: Regra): string` — anexa ao fim; mesmo estilo das demais (aspas duplas em textos, `parametros` em fluxo `{dia: 20}`), linha em branco antes.
  - `substituirNoTexto(texto: string, id: string, regra: Regra): string` — mantém a posição e o `id` original.
  - `removerNoTexto(texto: string, id: string): string`
  - Erro `ErroRegra` para id inexistente.

- [ ] **Step 1: Write the failing tests**
  - `arquivo: validar só muda a linha validado e preserva comentários` — diff entre entrada e saída é exatamente `validado: false` → `true` no bloco `fgts-digital`; todas as linhas `#` iguais.
  - `arquivo: validar com apagarObservacao remove só a observação daquela regra`.
  - `arquivo: criar, substituir e remover mantêm as outras regras idênticas`.
  - `arquivo: saída igual ao fixture` — aplica, em ordem, validar `fgts-digital` (apagando observação), criar `vale-transporte-entrega` (mensal_n_dia_util n=5, salario, base "Lei 7.418/1985, art. 4º", link do Planalto `https://www.planalto.gov.br/ccivil_03/leis/l7418.htm`), substituir `salario` (n=5 → 6) e remover `ferias`; resultado == `test/fixtures/prazos-saida.yaml` (gerar uma vez e revisar à mão).
  - Python `test_saida_do_bot_carrega`: `carregar_regras(Path("workers/bot/test/fixtures/prazos-saida.yaml"))` não lança; `vale-transporte-entrega` validado; `ferias` ausente.
- [ ] **Step 2: Run** os dois testes — Expected: FAIL.
- [ ] **Step 3: Implement** com `parseDocument` do `yaml` (edição de nós, `toString({ lineWidth: 0 })`); se o `yaml` reformatar linhas não tocadas, edite só o trecho de texto do bloco da regra (do `- id:` até o próximo `- id:`/comentário de seção) — o teste de diff decide.
- [ ] **Step 4: Run** `npm test`, `npx tsc --noEmit`, `.venv/Scripts/python -m pytest -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): edição do prazos.yaml preservando comentários`

### Task 4: Leitura e gravação no GitHub

**Files:**
- Create: `workers/bot/src/github.ts`
- Modify: `workers/bot/src/tipos.ts` (`GH_TOKEN?: string; GH_REPO: string`), `workers/bot/wrangler.toml` (`GH_REPO`), `workers/bot/test/ajuda.ts` (env de teste com `GH_TOKEN: "ght"`, `GH_REPO: "dono/repo"`)
- Test: `workers/bot/test/github.test.ts`

**Interfaces:**
- Produces:
  - `class ErroGitHub extends Error` (mensagem sem token)
  - `lerPrazos(env: Env): Promise<{ texto: string; sha: string }>` — `GET https://api.github.com/repos/${GH_REPO}/contents/data/prazos.yaml?ref=main`, headers `authorization: Bearer`, `accept: application/vnd.github+json`, `user-agent: radar-dp-bot`; conteúdo base64 → UTF-8.
  - `alterarPrazos(env: Env, mensagem: string, alterar: (texto: string) => string): Promise<void>` — lê, aplica, `PUT` com `sha` e `branch: "main"`; em 409/422 de sha relê e tenta mais uma vez; depois lança `ErroGitHub`. Sem `GH_TOKEN` lança `ErroGitHub` sem chamar a rede. Timeout 10 s por chamada.

- [ ] **Step 1: Write the failing tests**
  - `github: lê o arquivo decodificando base64 com acentos` (ex.: "Férias").
  - `github: grava com sha, branch main e mensagem` — corpo do PUT tem `sha`, `branch: "main"`, `message: "prazos: validar fgts-digital (via Telegram)"`, `content` em base64 UTF-8.
  - `github: conflito relê e reaplica uma vez` — 1º PUT 409, 2º GET novo sha, 2º PUT 200; `alterar` chamado 2 vezes.
  - `github: dois conflitos lançam ErroGitHub`.
  - `github: sem GH_TOKEN lança sem chamar fetch`; `github: erro nunca contém o token`.
- [ ] **Step 2: Run** `npx vitest run test/github.test.ts` — Expected: FAIL.
- [ ] **Step 3: Implement** (`btoa`/`atob` com `TextEncoder`/`TextDecoder` para UTF-8).
- [ ] **Step 4: Run** `npm test && npx tsc --noEmit` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): leitura e gravação do prazos.yaml no GitHub`

### Task 5: Botões do Telegram e rascunhos

**Files:**
- Modify: `workers/bot/src/telegram.ts`, `workers/bot/src/index.ts`, `workers/bot/schema.sql`, `workers/bot/test/d1.ts` (schema já é lido do arquivo), `workers/bot/test/ajuda.ts` (helper `requisicaoBotao(dados: string, opcoes?)`)
- Create: `workers/bot/src/rascunhos.ts`
- Test: `workers/bot/test/botoes.test.ts`

**Interfaces:**
- Produces (`telegram.ts`):
  - `type Botao = { texto: string; dados: string }` (`dados` ≤ 64 bytes, conferido com `ErroTelegram`-like `Error` se exceder)
  - `enviar(env, chatId, html, teclado?: Botao[][])` — com teclado manda `reply_markup: { inline_keyboard }`; o reenvio em texto puro mantém o teclado.
  - `responderBotao(env, callbackId: string, aviso?: string): Promise<void>` (`answerCallbackQuery`; erros ignorados).
- Produces (`rascunhos.ts`), tabela `rascunhos (chat TEXT PRIMARY KEY, estado TEXT NOT NULL, ts INTEGER NOT NULL)`:
  - `type Rascunho = { fluxo: "novo" | "corrigir" | "validar" | "remover"; passo: string; dados: Record<string, unknown> }`
  - `lerRascunho(db, chat: string, agora = Date.now()): Promise<Rascunho | null>` (null se > 30 min, e apaga)
  - `gravarRascunho(db, chat, r: Rascunho, agora = Date.now())`, `apagarRascunho(db, chat)`
- Produces (`index.ts`): `Update` inclui `callback_query?: { id: string; data?: string; message?: { chat?: { id?: number; type?: string } } }`; callback de chat autorizado e `type === "private"` chama `tratarBotao(env, chatId, callbackId, dados)` (Task 6) via `ctx.waitUntil`; outros são ignorados com `responderBotao` vazio. Dedup por `update_id` vale para os dois.

- [ ] **Step 1: Write the failing tests**
  - `botoes: enviar com teclado manda inline_keyboard`.
  - `botoes: callback de chat não autorizado é ignorado`; `botoes: callback de grupo é ignorado`.
  - `rascunhos: expira após 30 minutos` (lê com `agora` + 31 min → null).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**; `tratarBotao` pode começar como stub que só chama `responderBotao` (substituído na Task 6).
- [ ] **Step 4: Run** `npm test && npx tsc --noEmit` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bot): botões do Telegram e rascunhos de conversa`

### Task 6: Fluxo /gerenciar

**Files:**
- Create: `workers/bot/src/gerenciar.ts`
- Modify: `workers/bot/src/index.ts` (comandos `/gerenciar` e `/cancelar`; texto livre com rascunho ativo vai para `tratarTextoGerenciar` em vez de `responderPergunta`), `workers/bot/src/comandos.ts` (`textoAjuda` lista `/gerenciar` e `/cancelar`)
- Test: `workers/bot/test/gerenciar.test.ts`

**Interfaces:**
- Consumes: Tasks 2–5; feriados via `buscarJson(env, "api/feriados.json")` (amplie a união de caminhos de `buscarJson`).
- Produces:
  - `iniciarGerenciar(env, chatId): Promise<void>` — menu `[✅ Validar pendentes (N)] [➕ Novo prazo] [✏️ Corrigir] [🗑️ Remover]`.
  - `tratarBotao(env, chatId, callbackId, dados): Promise<void>`
  - `tratarTextoGerenciar(env, chatId, texto): Promise<boolean>` — `true` se havia rascunho e o texto foi consumido.
  - `cancelar(env, chatId)` — apaga rascunho e responde "Ok, cancelei. Nada foi alterado."
- Passos do "novo" (ids de passo): `obrigacao` → `esfera` → `frequencia` → (`dia` | `n` → `sabado` | `data_anual` | `datas`) → `ajuste` (só `mensal_dia`/`anual`) → `base_legal` → `link` → `observacao` → `resumo`. "Corrigir" usa os mesmos passos com `[Manter]` e "Atual: …". Resumo usa `descrever` + `proximosVencimentos(..., 3, ...)`; sem feriados, mostra "As próximas datas aparecem no site em alguns minutos." Sugestão de link: se `base_legal` casa com o apelido/número de uma norma do acervo, consulta `SELECT link FROM trechos WHERE apelido = ? LIMIT 1` e remove a âncora `#…`.
- Mensagens fixas: expirado "Essa ação expirou. Use /gerenciar para começar de novo."; erro GitHub "Não consegui acessar o calendário no GitHub agora. Tente de novo em alguns minutos."; salvo "✅ Salvo! O site atualiza em uns 2 minutos e o boletim de amanhã já usa a mudança."

- [ ] **Step 1: Write the failing tests** (GitHub e Telegram mockados com `mockFetch`; arquivo inicial = `test/fixtures/prazos-entrada.yaml`):
  - `gerenciar: menu mostra a contagem de pendentes` (9).
  - `gerenciar: validar com observação pergunta e grava` — "Está certo" → "A observação ainda vale?" → "Apagar" → PUT com `validado: true` e sem observação de `esocial-periodicos`; próxima pendente é mostrada.
  - `gerenciar: novo prazo passo a passo grava regra validada` — respostas: "Vale-transporte: entrega" → Empregador → Nº dia útil → "5" → Sim (sábado) → "Lei 7.418/1985, art. 4º" → link `https://www.planalto.gov.br/ccivil_03/leis/l7418.htm` → Pular → resumo com 3 datas → Salvar; PUT contém `id: vale-transporte-entrega`, `dias_uteis: salario`, `validado: true`; mensagem de commit `prazos: criar vale-transporte-entrega (via Telegram)`.
  - `gerenciar: resposta inválida repete a pergunta` — "35" no passo `dia`, "31/02" em `data_anual`, "www.x.com" em `link`, "" em `obrigacao`: cada um responde a explicação e repete a pergunta; nenhum PUT.
  - `gerenciar: corrigir mantém valores com Manter e valida` (muda só `n` de `salario` para 6).
  - `gerenciar: remover pede confirmação e grava`.
  - `gerenciar: botão sem rascunho ou expirado avisa`.
  - `gerenciar: /cancelar no meio não grava`.
  - `gerenciar: sem GH_TOKEN avisa e não grava`.
  - `gerenciar: texto com rascunho ativo não vai para a IA` (nenhuma chamada ao Gemini).
  - `gerenciar: CPF digitado num passo é recusado` (AVISO_DADOS, rascunho mantido).
- [ ] **Step 2: Run** `npx vitest run test/gerenciar.test.ts` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test && npx tsc --noEmit` — Expected: PASS (suite inteira).
- [ ] **Step 5: Commit** `feat(bot): gerenciar prazos pelo Telegram (validar, criar, corrigir, remover)`

### Task 7: Instalação e documentação

**Files:**
- Modify: `README.md` (seção "Calendário de prazos" e "Bot de perguntas"), `site_src/sobre.md`

**Interfaces:** documentação. README, em PowerShell e passo a passo:
1. Criar token fine-grained: só `radar-dp`, **Contents: Read and write**, validade longa.
2. `cd workers\bot`; `$v = Read-Host "Token do GitHub"`; `$v | npx wrangler secret put GH_TOKEN` (explicar o porquê do `|`: colar no prompt do wrangler pode grudar caracteres invisíveis).
3. `npx wrangler d1 execute radar-dp --remote --file schema.sql` (cria `rascunhos`; seguro rodar de novo).
4. `npx wrangler deploy`.
5. No Telegram: `/gerenciar`.
Também: como validar pelo Telegram, que prazo criado já vale a partir do boletim seguinte, e que o histórico de mudanças fica no GitHub (commits "via Telegram").

- [ ] **Step 1: Write the docs.**
- [ ] **Step 2: Verify** `mkdocs build --strict`, `.venv/Scripts/python -m pytest -q`, `cd workers/bot && npm test` — Expected: PASS.
- [ ] **Step 3: Commit** `docs: gerenciar prazos pelo Telegram`
