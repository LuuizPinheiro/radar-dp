# Prazos pelo Telegram — design

Data: 07/12/2026. Projeto Radar DP (bot "Claudinha do RH").

## Por que

Quem conhece os prazos de DP é a esposa do usuário (RH/DP da Cresol). Hoje, para validar, corrigir ou
criar um prazo, alguém precisa editar `data/prazos.yaml` no GitHub, o que ela não faz no dia a dia.
Ela quer cuidar do calendário **conversando com a Claudinha no Telegram**, sem GitHub e sem depender
do marido.

Sucesso: ela valida as 9 regras pendentes e cadastra prazos novos sozinha, pelo celular, e no dia
seguinte os alertas já aparecem no boletim.

## Objetivos

- Validar regras pendentes, uma por vez, vendo base legal, link e os próximos 3 vencimentos.
- Corrigir uma regra existente.
- Criar uma regra nova **passo a passo** (escolha do usuário: perguntas uma de cada vez, com botões).
- Remover uma regra.
- Cada alteração vira um commit em `data/prazos.yaml` no GitHub e o site é remontado sozinho.

## Não objetivos

- Criar prazo por texto livre interpretado pela IA (opção descartada pelo usuário).
- Prazos por empregado (férias individuais, rescisões de alguém específico).
- Fluxo de aprovação entre duas pessoas.
- Editar outras partes do `config.yaml`.

## Antiobjetivos (seria um fracasso mesmo "funcionando")

- O bot gravar um YAML que o Python recusa e o calendário do boletim sumir ("Calendário de prazos
  indisponível hoje").
- A Claudinha dizer "salvo" e a mudança não estar no GitHub.
- Perder os comentários e a organização do `prazos.yaml`.
- Um token com mais poder do que o necessário, ou qualquer segredo em log ou no repositório.
- Remontar o site disparando o "Boletim diário" e, com isso, enviar o boletim do dia fora de hora.

## Restrições

- Fonte única continua sendo `data/prazos.yaml` (o boletim diário e o site leem de lá).
- "Regra de ouro" do arquivo: nenhum prazo sem `base_legal` e `link` (http/https). A validação do bot
  deve aceitar exatamente o que `radar_dp/prazos/regras.py::_montar` aceita, nem mais nem menos.
- Tudo grátis; só chats autorizados (`TELEGRAM_CHAT_IDS`); recusa de CPF/PIS continua valendo nos
  textos digitados.
- Português, linguagem simples, sem jargão (ela não é programadora).

## Abordagens consideradas

1. **Bot grava no arquivo do GitHub** (escolhida pelo usuário). O Worker lê e grava
   `data/prazos.yaml` pela API de conteúdo do GitHub e o push dispara a remontagem do site. Mantém o
   arquivo como fonte única e o histórico de alterações; custa um token novo do GitHub.
2. Prazos no D1 da Cloudflare. Instantâneo, mas o boletim e o site passariam a depender da Cloudflare,
   perde-se o histórico e o projeto deixa de ser "um arquivo simples" para quem o copia.
3. Bot anota no D1 e o boletim aplica no dia seguinte. Sem token novo, mas "salvei e não apareceu"
   confunde.

## Como funciona (decidido com o usuário)

### Quem pode usar

Qualquer chat em `TELEGRAM_CHAT_IDS` (hoje, o usuário e a esposa, em conversa privada) pode validar,
criar, corrigir e remover (decidido pelo usuário). Os rascunhos e os botões são por chat; por garantia,
o bot só aceita `callback_query` de chat privado autorizado e ignora botões de outro chat.

### Entrada

- Comando novo **`/gerenciar`** (e aparece na `/ajuda`). Mostra um menu com botões:
  `[✅ Validar pendentes (N)] [➕ Novo prazo] [✏️ Corrigir] [🗑️ Remover]`.
- `/cancelar` encerra qualquer fluxo em andamento, a qualquer momento.

### Validar pendentes

Mostra a primeira regra com `validado: false`:

```
📋 FGTS Digital: recolhimento mensal  (governo)
Quando: todo dia 20; se cair em fim de semana ou feriado, antecipa
Base legal: Lei 8.036/1990, art. 15 …   (link)
⚠️ Observação: Fontes divergem sobre o ajuste…
Próximos vencimentos: 18/12/2026 · 20/01/2027 · 20/02/2027

[✅ Está certo] [✏️ Corrigir] [⏭️ Pular]
```

"Está certo" grava `validado: true` e passa para a próxima. Se a regra tem `observacao`, antes de gravar
a Claudinha pergunta "A observação ainda vale?" `[Manter] [Apagar]` (as observações atuais são
lembretes do tipo "conferir…", que ficariam contraditórios numa regra validada). Ao final:
"Pronto! N regra(s) validadas." *(Chamada minha.)*

### Novo prazo (passo a passo)

Uma pergunta por mensagem, com botões quando a resposta é escolha:

1. "Qual é a obrigação?" (texto, ex.: "Vale-transporte: entrega")
2. "É do governo ou do empregador?" `[🏛️ Governo] [🏢 Empregador]`
3. "Com que frequência vence?" `[Todo mês, dia fixo] [Todo mês, Nº dia útil] [Último dia útil do mês]
   [Todo ano] [Datas específicas] [Sem data fixa (só referência)]`
4. Conforme a frequência:
   - dia fixo → "Qual dia do mês?" (1–31)
   - Nº dia útil → "Qual dia útil?" (1–22) e depois "Sábado conta como dia útil?" `[Sim] [Não]`
     (Sim → `dias_uteis: salario`; Não → `nacional`)
   - todo ano → "Qual a data? (dd/mm)"
   - datas específicas → "Quais datas? (dd/mm/aaaa, separadas por vírgula)"
5. Só para dia fixo e todo ano: "Se cair em fim de semana ou feriado:" `[⬅️ Antecipa] [➡️ Prorroga]
   [Fica no dia]`. Nos demais tipos, `ajuste: nenhum`.
6. "Qual a base legal?" (texto, ex.: "Lei 7.418/1985, art. 4º")
7. "Qual o link oficial?" (texto começando com http/https). Se a base legal citar uma norma do acervo
   (CLT, Lei 8.036 etc.), oferecer `[Usar link do Planalto: …]`.
8. "Alguma observação?" (texto) `[Pular]`
9. Resumo no mesmo formato da validação, com os próximos 3 vencimentos:
   `[✅ Salvar] [🔁 Recomeçar] [❌ Cancelar]`

Prazo criado pelo Telegram já entra com **`validado: true`** e gera alerta a partir do boletim do dia
seguinte: quem cria é a própria pessoa que valida, e o resumo com as próximas datas é a conferência
(decidido pelo usuário).

### Corrigir

Escolhe a regra numa lista de botões (obrigações em ordem). Refaz o passo a passo com os valores
atuais: cada pergunta mostra "Atual: …" e um botão `[Manter]`. Termina no mesmo resumo com
`[✅ Salvar]`. Corrigir uma regra pendente e salvar também a valida.

### Remover

Lista de botões → resumo da regra → `[🗑️ Remover] [Cancelar]`.

### Respostas inválidas

Resposta fora do esperado (ex.: "dia 35", data inexistente, link sem http) → a Claudinha explica em
uma linha e repete a mesma pergunta. Nada é gravado até o "Salvar".

## Partes técnicas decididas

- **Gravação:** API de conteúdo do GitHub (`GET`/`PUT /repos/{repo}/contents/data/prazos.yaml`),
  usando o `sha` lido para não sobrescrever alteração de outra pessoa; em conflito (409), relê e
  reaplica uma vez, senão avisa "não consegui salvar, tente de novo".
  Commit com mensagem `prazos: <validar|criar|corrigir|remover> <id> (via Telegram)`.
- **Token:** fine-grained do GitHub, só o repositório `radar-dp`, permissão **Contents: Read and
  write**. Segredo `GH_TOKEN` no Worker do bot; nome do repositório em `[vars] GH_REPO`. Nunca em log.
- **Preservar o arquivo:** editar com um parser que mantém comentários e ordem (ex.: pacote `yaml`
  com `parseDocument`), alterando só o bloco da regra.
- **Remontar o site:** workflow novo **"Site"** (`on: push` em `data/prazos.yaml` + `workflow_dispatch`),
  que só gera `site_src` a partir dos boletins salvos e publica no Pages — **sem** coletar nem enviar
  boletim. Push feito com token pessoal dispara workflows (o `GITHUB_TOKEN` não). Grupo de
  concorrência **próprio** (`site`), nunca o do "Boletim diário": no GitHub um run novo na fila
  cancela o que estava esperando no mesmo grupo, e isso poderia derrubar o boletim das 06:30. Os dois
  montam o site a partir da `main` (o boletim faz commit antes de publicar), então o deploy mais novo
  sempre contém os boletins e os prazos mais recentes. *(Chamada minha.)*
- **Datas do resumo:** o site passa a publicar `api/feriados.json` (feriados nacionais dos próximos
  3 anos, gerados pelo mesmo `holidays` do Python). O bot calcula os próximos 3 vencimentos com uma
  cópia do cálculo de `radar_dp/prazos/calculo.py` usando essa lista, para não haver duas fontes de
  feriados. Testes garantem que os dois cálculos dão as mesmas datas. Se o JSON não abrir, o resumo
  mostra a regra em palavras e diz que as datas aparecem no site.
- **Estado da conversa:** tabela nova no D1 (`rascunhos`: chat em hash, passo, dados em JSON, ts),
  expira em 30 minutos sem resposta. Os botões usam `callback_query` do Telegram; só chats
  autorizados.
- **id da regra nova:** gerado da obrigação (minúsculas, sem acento, hífens), único no arquivo.
- **Durante um fluxo**, texto digitado é resposta do passo, não pergunta para a IA. Comandos
  (`/cancelar`, `/ajuda` etc.) continuam valendo.

## Deixado para o construtor

- Textos exatos de cada mensagem (seguindo os exemplos acima e o tom da Claudinha).
- Organização dos arquivos no `workers/bot` e nomes internos.
- Como paginar listas grandes de regras nos botões.
- Conteúdo exato do `callback_data` (limite de 64 bytes do Telegram).
- Passos de instalação no README (token novo, `GH_REPO`, rodar `schema.sql` de novo).
