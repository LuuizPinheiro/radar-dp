# 📋 Radar DP

Boletim diário **gratuito e open source** com as novidades trabalhistas e previdenciárias que
interessam a quem trabalha com **RH e Departamento Pessoal**: legislação, eSocial, DCTFWeb,
FGTS Digital, igualdade salarial e jurisprudência trabalhista.

Todo dia útil, por volta das 06:30, o Radar DP:

1. coleta as publicações oficiais do Diário Oficial da União e das páginas de notícias do
   eSocial, da Receita Federal, do Ministério do Trabalho e Emprego, do INSS, do Ministério da
   Previdência Social, do TST, da Câmara, do Senado, do Banco Central e da Agência Brasil;
2. separa o que é de DP com um filtro e com uma IA gratuita (Gemini, com Groq de reserva), que
   escreve um resumo curto e o que muda na prática;
3. entrega o boletim por **Telegram**, por **e-mail** e publica no **site** (GitHub Pages).

No primeiro dia útil de cada semana, vem junto um **resumo da semana passada** com os destaques
e todas as novidades de segunda a domingo.

> **Informativo, não substitui a publicação oficial nem orientação jurídica.** O título e o link
> de cada item vêm sempre da fonte oficial, nunca da IA. Confira o link antes de aplicar qualquer
> mudança.

> **Não envie dados pessoais de funcionários** (nomes, CPF, salários). No plano gratuito do
> Gemini, o Google pode usar o conteúdo enviado para melhorar seus produtos.

## Custo: zero

| Parte | Serviço (plano gratuito) |
|---|---|
| Rotina diária e site | GitHub Actions + GitHub Pages (repositório público) |
| Horário pontual | Cloudflare Workers (cron) |
| IA | Google Gemini e Groq |
| Mensagens | Telegram Bot API |
| E-mail | Gmail (senha de app) |

## Monte o seu (cerca de 1 hora)

1. **Faça um fork** deste repositório e mantenha-o **público** (Actions e Pages grátis).
2. **Ajuste o `config.yaml`**: UF, município, palavras-chave e fontes.
3. **Bot do Telegram:** fale com o [@BotFather](https://t.me/BotFather), use `/newbot` e guarde o
   token. Mande qualquer mensagem para o seu bot e abra
   `https://api.telegram.org/bot<TOKEN>/getUpdates` para descobrir o seu `chat.id`.
4. **Gmail:** ative a verificação em duas etapas na conta e crie uma
   [senha de app](https://myaccount.google.com/apppasswords).
5. **IA:** crie uma chave gratuita no [Google AI Studio](https://aistudio.google.com/apikey) e,
   como reserva, outra no [Groq](https://console.groq.com/keys).
6. **Secrets do GitHub** (*Settings → Secrets and variables → Actions*):

   | Secret | Exemplo |
   |---|---|
   | `GEMINI_API_KEY` | chave do Google AI Studio |
   | `GROQ_API_KEY` | chave do Groq (opcional) |
   | `TELEGRAM_TOKEN` | token do BotFather |
   | `TELEGRAM_CHAT_IDS` | `123456789` (vários separados por vírgula) |
   | `GMAIL_USER` | `voce@gmail.com` |
   | `GMAIL_APP_PASSWORD` | senha de app de 16 letras |
   | `EMAIL_DESTINATARIOS` | `ela@empresa.com.br, outra@x.com` |
   | `TELEGRAM_ADMIN_CHAT_ID` | opcional: chat de quem cuida do robô, para os avisos técnicos |

7. **GitHub Pages:** em *Settings → Pages*, escolha a fonte **GitHub Actions**.
8. **Teste:** em *Actions → Boletim diário → Run workflow*. O boletim chega no Telegram e no
   e-mail, e o site aparece em `https://<usuario>.github.io/<repositorio>/`.
9. **Despertador (horário pontual):** o agendamento do GitHub costuma atrasar horas. Para
   receber às 06:30:
   - crie um token *fine-grained* no GitHub, só para este repositório e com a permissão
     **Actions: Read and write**;
   - edite `GH_REPO` em `workers/despertador/wrangler.toml`;
   - rode:

     ```powershell
     cd workers\despertador
     npm install
     npx wrangler login
     $v = Read-Host "Token do GitHub (Actions)"
     $v | npx wrangler secret put GH_TOKEN
     npx wrangler deploy
     ```

   Ele tenta às 06:30, 06:50 e 07:20, e não faz nada se o boletim do dia já saiu.

   O cron do próprio GitHub (07:15) continua como reserva, só envia entre 06h e 20h, e o Radar DP nunca envia o mesmo
   boletim duas vezes.

## Calendário de prazos

As regras ficam em [`data/prazos.yaml`](data/prazos.yaml) (escopo: governo + empregador).
Cada uma tem base legal e link oficial. Prazos de processos e reclamatórias ficam de fora.

- **Validar, criar, corrigir ou remover pelo Telegram:** mande `/gerenciar` para a Claudinha
  (veja [Gerenciar prazos pelo Telegram](#gerenciar-prazos-pelo-telegram)). Não precisa abrir o GitHub.
- **Validar pelo GitHub:** abra a página **Prazos em revisão** do site. Ela mostra a regra, a
  fonte e os próximos 3 vencimentos calculados. Confira na fonte oficial e troque
  `validado: false` para `validado: true` no YAML. **Só regras validadas geram alerta.**
- **Alertas:** no boletim do dia, na seção "⏰ Prazos próximos", 3 dias úteis antes, 1 dia útil
  antes e no dia. A antecedência fica em `prazos.antecedencia` no `config.yaml`.
- **Feriados locais:** use `prazos.feriados_locais` (formato `MM-DD`) no `config.yaml`. Eles
  **não mudam o vencimento**, só antecipam o aviso: o boletim diz "deixe pronto até…".
- **Datas que mudam todo semestre** (ex.: Relatório de Transparência Salarial): cadastre em
  `parametros.datas` quando o MTE publicar.

## Bot de perguntas (Cloudflare)

A Claudinha do RH responde no Telegram perguntas de DP com base em leis e súmulas, citando o
artigo e o link da fonte. Também tem os comandos `/hoje` (boletim) e `/prazos` (vencimentos).
O bot roda num Worker gratuito da Cloudflare (`workers/bot`), e o acervo de leis fica num banco
D1, atualizado todo domingo pelo workflow **Acervo**.

1. Instale as dependências e entre na Cloudflare:

   ```powershell
   cd workers\bot
   npm install
   npx wrangler login
   ```

   Se o npm avisar sobre scripts de instalação bloqueados, rode `npm approve-scripts` e aprove o `wrangler`.

2. Crie o banco e cole o `database_id` que aparecer no campo `database_id` do `wrangler.toml`:

   ```powershell
   npx wrangler d1 create radar-dp
   ```

3. Crie as tabelas do bot:

   ```powershell
   npx wrangler d1 execute radar-dp --remote --file schema.sql
   ```

4. Cadastre os 5 segredos. Cada comando pede o valor, que não fica no código nem no histórico:

   | Segredo | O que é | Onde conseguir |
   |---|---|---|
   | `TELEGRAM_TOKEN` | token do bot | @BotFather (o mesmo do boletim serve) |
   | `TELEGRAM_CHAT_IDS` | quem pode usar o bot, separados por vírgula | o mesmo valor do secret do GitHub |
   | `WEBHOOK_SECRET` | texto aleatório que prova que a chamada veio do Telegram | invente um (só letras, números, `_` e `-`) |
   | `GEMINI_API_KEY` | IA principal | [Google AI Studio](https://aistudio.google.com/apikey) |
   | `GROQ_API_KEY` | IA reserva | [console.groq.com](https://console.groq.com/keys) |

   ```powershell
   npx wrangler secret put TELEGRAM_TOKEN
   ```

   Repita o comando para cada um dos outros quatro segredos.

5. Publique o Worker e anote o endereço `https://radar-dp-bot.<subdominio>.workers.dev`:

   ```powershell
   npx wrangler deploy
   ```

6. Carregue o acervo:
   - Na Cloudflare, crie um API token pelo modelo **Edit Cloudflare Workers** e adicione a permissão **D1: Edit**.
   - No GitHub, cadastre os secrets `CLOUDFLARE_API_TOKEN` (o token) e `CLOUDFLARE_ACCOUNT_ID` (aparece no painel da Cloudflare, em **Workers & Pages**).
   - Em **Actions**, rode o workflow **Acervo** manualmente.

7. Ligue o Telegram ao Worker. As variáveis de ambiente evitam que o token fique no histórico do PowerShell:

   ```powershell
   $env:TG = Read-Host "Token do bot"
   $env:WH = Read-Host "WEBHOOK_SECRET"
   Invoke-RestMethod "https://api.telegram.org/bot$env:TG/setWebhook" -Method Post -Body @{url="https://radar-dp-bot.<subdominio>.workers.dev/telegram"; secret_token=$env:WH}
   ```

   A resposta deve ter `ok: True`. Mande `/ajuda` para o bot e teste.

**Como o bot responde:**
- Ele só usa os trechos de lei encontrados no acervo. O link e a data do texto vêm do acervo, nunca da IA.
- Se não houver base, ele diz isso, em vez de inventar.
- Perguntas sobre notícias só são confirmadas com fonte oficial (gov.br, in.gov.br, planalto.gov.br, normas.leg.br, stf.jus.br ou tst.jus.br).
- Mensagens com CPF ou PIS são recusadas.
- Só os chats autorizados recebem resposta.
- A conversa guarda apenas as 3 últimas trocas, identificadas por um hash do chat.

### Gerenciar prazos pelo Telegram

Com `/gerenciar`, qualquer chat autorizado valida, cria, corrige ou remove prazos conversando com
a Claudinha, com botões e uma pergunta por vez. Cada mudança vira um commit em
`data/prazos.yaml` (mensagem `prazos: … (via Telegram)`), então o histórico fica no GitHub. O
workflow **Site** remonta o site em uns 2 minutos, e o boletim do dia seguinte já usa a mudança.

- **Validar pendentes:** mostra uma regra por vez, com base legal, link e os próximos 3
  vencimentos. "Está certo" marca `validado: true`. Se a regra tiver observação, ela pergunta
  se a observação ainda vale.
- **Novo prazo:** pergunta a obrigação, se é do governo ou do empregador, a frequência, o dia, a
  base legal, o link oficial e uma observação opcional. No fim, mostra um resumo com as
  próximas datas e só grava depois do "Salvar". **Prazo criado pelo Telegram já entra
  validado** e passa a gerar alerta.
- **Corrigir:** refaz as mesmas perguntas mostrando o valor atual, com um botão **Manter**.
  Salvar uma correção também valida a regra.
- **Remover:** pede confirmação antes de apagar.
- `/cancelar` sai a qualquer momento sem gravar nada. Uma conversa parada por 30 minutos expira.

**Instalação** (uma vez, depois do bot já funcionando):

1. No GitHub, crie um token em **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens**: em **Repository access** escolha só o repositório `radar-dp`; em
   **Permissions**, **Contents: Read and write**. Escolha uma validade longa e anote a data
   para renovar.

2. Cadastre o token no Worker. Use o `|`: colar direto no prompt do wrangler pode grudar
   caracteres invisíveis no valor.

   ```powershell
   cd workers\bot
   $v = Read-Host "Token do GitHub"
   $v | npx wrangler secret put GH_TOKEN
   ```

3. Se o seu repositório não for `LuuizPinheiro/radar-dp`, troque `GH_REPO` em `[vars]` no
   `wrangler.toml`.

4. Crie a tabela nova (pode rodar de novo sem problema) e publique:

   ```powershell
   npx wrangler d1 execute radar-dp --remote --file schema.sql
   npx wrangler deploy
   ```

5. No Telegram, mande `/gerenciar`.

## Desenvolvimento

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"   # Linux/macOS: .venv/bin/pip
.venv/Scripts/pytest -q
python -m radar_dp.executar --data 2026-12-04   # sem as variáveis, só coleta e salva
mkdocs serve                                     # pré-visualiza o site
```

Estrutura principal:

- `radar_dp/fontes/`: coleta (DOU, páginas gov.br, RSS);
- `radar_dp/filtro.py`: pré-filtro e itens já vistos;
- `radar_dp/resumo.py`: IA;
- `radar_dp/boletim.py`: formatação;
- `radar_dp/envio.py`: Telegram e e-mail;
- `radar_dp/prazos/`: calendário de prazos (dias úteis, regras e alertas);
- `radar_dp/acervo/`: fatia as leis do acervo e gera o SQL do D1;
- `workers/bot/`: bot de perguntas (testes: `cd workers/bot; npm test`);
- `radar_dp/executar.py`: orquestração;
- `data/boletins/`: histórico em JSON;
- `site_src/`: páginas do site.

### Limitações conhecidas

- **DOU:** a página "Leitura do Jornal" do in.gov.br abre no Brasil, mas falhou em todos os envios
  feitos pelo GitHub em dezembro de 2026. O motivo aparece nos avisos da execução, em *Actions*.
- **STF:** o site recusa acesso automático. As decisões chegam pela Agência Brasil.
- **Fonte fora do ar:** o boletim avisa em uma linha e, no dia seguinte, relê o que faltou (até 7 dias).
- **Acervo do bot:** ainda faltam o Decreto 3.048/1999 (Regulamento da Previdência), a
  Portaria MTP 671/2021 e a IN RFB 2.237/2024, porque não estão no ctresb/leis. Sobre esses
  temas, o bot responde que não encontrou base.
- O texto do acervo pode estar atrasado em relação ao Planalto. A data do texto aparece em cada citação.
- Os portais gov.br não têm RSS. Se mudarem o layout, a fonte vira um aviso no boletim até
  alguém ajustar `radar_dp/fontes/govbr.py`.

## Créditos e licença

- Acervo de legislação do bot de perguntas: [ctresb/leis](https://github.com/ctresb/leis)
  (MIT), de João Davi.
- Licença: [MIT](LICENSE).
