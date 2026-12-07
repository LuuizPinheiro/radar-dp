# Radar DP — Design

> Assistente gratuito e open source para profissionais de RH / Departamento Pessoal:
> boletim diário de novidades trabalhistas e previdenciárias, alertas de prazos de
> obrigações e um bot de perguntas que responde **citando a lei**.
>
> Data: 2026-12-06 · Status: rascunho para aprovação
> Nome "Radar DP": provisório (chamada do Claude).

## 1. Intenção e porquê

- **Para quem (primeira usuária):** profissional de RH/DP numa cooperativa de crédito
  (Cresol, Francisco Beltrão – PR). Ela tem acesso limitado a sites na rede do trabalho,
  mas usa celular pessoal (WhatsApp e Telegram) durante o expediente.
- **Dor:** acompanhar todo dia mudanças em legislação trabalhista/previdenciária e prazos de
  eSocial, DCTFWeb, FGTS Digital, CAGED, RAIS, Relatório de Transparência e Igualdade
  Salarial, folha e reclamatórias — com acesso restrito a portais.
- **Por que open source:** servir à área de DP em geral e compor o portfólio do autor no
  GitHub. Por isso o núcleo é **genérico** e o perfil da usuária (estado, município, setor
  cooperativa de crédito) é **configuração**.
- **Restrição dura:** **custo zero.** Só serviços com plano gratuito.

## 2. Objetivos

1. **Boletim diário (dias úteis):** resumo curto do que saiu de relevante para DP
   (leis, decretos, portarias, INs, notícias oficiais de eSocial/RFB/FGTS Digital/MTE/INSS),
   cada item com 2–3 linhas, "o que muda na prática" e link da fonte oficial.
2. **Alertas de prazo:** calendário de obrigações com aviso antes do vencimento,
   ajustado para dias úteis e feriados (nacionais, PR e Francisco Beltrão).
3. **Perguntas e respostas no Telegram:** respostas baseadas em trechos de normas
   indexadas, sempre com **norma + artigo + link**. Sem base → diz que não encontrou.
4. **Três canais:**
   - **Telegram:** boletim + alertas + perguntas (canal principal).
   - **E-mail:** só o boletim de notícias.
   - **Site público (GitHub Pages):** arquivo dos boletins + calendário de prazos. Vitrine
     do portfólio.
5. **Fácil de forkar:** qualquer pessoa sobe a própria instância com contas gratuitas,
   seguindo o README.

## 3. Não-objetivos (v1)

- Receber ou processar dados de funcionários (nomes, CPF, salários, casos concretos).
- Cálculos de folha, rescisão, férias.
- Convenções coletivas (CCT/ACT) — não há fonte pública estruturada confiável; fica para v2.
- Caixa de perguntas no site público (gastaria a cota gratuita com terceiros).
- WhatsApp (API oficial é paga).
- Legislação estadual/municipal no acervo de perguntas (o repositório base não tem PR;
  para DP o que importa é quase todo federal).

## 4. Anti-objetivos (falha mesmo que "funcione")

- **Inventar** artigo, norma, prazo ou data. Pior falha possível. Na dúvida, o sistema
  cala e manda conferir a fonte.
- Qualquer cobrança/cartão de crédito exigido.
- Vazar dados: o bot avisa que não deve receber dados pessoais (no plano gratuito do
  Gemini, o Google pode usar as conversas para treinar modelos).
- Virar spam: no máximo **uma** mensagem de boletim por dia + alertas de prazo.
- Responder estranhos e gastar a cota: o bot só atende chat IDs autorizados.

## 5. Abordagens consideradas

| | Abordagem | Troca | Decisão |
|---|---|---|---|
| A | Tudo serverless (Actions + Pages + função + banco vetorial gratuito) | grátis, mais peças | — |
| B | Um servidor (VPS/Render) com tudo | simples, mas custa e precisa manutenção | descartada (custo) |
| **C** | **Misto:** rotina diária em GitHub Actions/Pages; só o bot de perguntas sempre ligado num Worker gratuito | grátis; boletim independe do bot; separa parte pública da parte que consome IA | **escolhida pelo usuário** |

IA: API do Claude descartada por custo (decisão do usuário: totalmente grátis). Escolha:
**Gemini Flash (plano gratuito)** como principal, **Groq** como reserva, atrás de uma
interface de provedor trocável por configuração.

## 6. Arquitetura

```
                 ┌──────────────── GitHub (repo público) ────────────────┐
 cron dias úteis │  Actions: coletar → filtrar → resumir (Gemini)        │
 ~06:30 BRT ───► │     │                                                  │
                 │     ├─► data/boletins/AAAA-MM-DD.json (commit)         │
                 │     ├─► site estático → GitHub Pages                   │
                 │     ├─► e-mail (Gmail SMTP, senha de app)              │
                 │     └─► Telegram (mensagem do boletim + alertas)       │
                 │                                                         │
 cron semanal ─► │  Actions: montar índice de normas → Cloudflare D1      │
                 └─────────────────────────────────────────────────────────┘

 Telegram ⇄ webhook ⇄ Cloudflare Worker (TypeScript)
                          ├─ busca FTS5 no D1 (normas + boletins + prazos)
                          └─ Gemini (Groq de reserva) → resposta com citações
```

Linguagens: **Python** para rotinas, coleta e site (mesma linguagem dos scripts do
repositório de leis); **TypeScript** no Worker (suporte mais maduro na Cloudflare).
Chamada do Claude, ajustável pelo builder.

### 6.1 Coleta e boletim diário

- **Fontes (oficiais):**
  - DOU — dados abertos da Imprensa Nacional (INLabs, cadastro gratuito) ou a busca
    pública do in.gov.br; seções 1 (atos normativos).
  - Notícias oficiais: portal do eSocial, Receita Federal (DCTFWeb/contribuições),
    FGTS Digital, MTE, INSS/Previdência.
  - Tribunais (chamada do Claude): **só** súmulas, OJs e precedentes vinculantes novos ou
    alterados do TST, e temas de repercussão geral do STF sobre matéria trabalhista ou
    previdenciária. Decisões de casos individuais ficam fora.
  - O builder confirma as URLs/formatos (RSS, HTML ou XML) e o que cada uma permite.
- **Filtro em duas etapas:** (1) pré-filtro barato por palavras-chave e órgãos (CLT,
  eSocial, FGTS, contribuição previdenciária, salário-mínimo, DCTFWeb, igualdade salarial,
  cooperativa, MTE, RFB, INSS, CMN/BCB quando tratar de pessoal…); (2) a IA classifica a
  relevância para DP e resume. Lista de palavras/órgãos em arquivo de configuração.
- **Deduplicação:** estado salvo no próprio repo (itens já vistos), para não repetir notícia.
- **Formato de cada item:** título · órgão · data · 2–3 linhas de resumo · "na prática" ·
  link oficial. Resumo **nunca** sem link.
- **Resumo semanal (decisão do usuário, 07/12/2026):** no primeiro dia útil de cada semana,
  além do boletim do dia, vai um **resumo da semana anterior** (segunda a domingo): de 3 a 5
  destaques escritos pela IA e a lista das novidades por fonte, com links oficiais. No Telegram,
  é uma mensagem separada; no e-mail, uma seção no fim. A semana é coletada de novo nas fontes,
  reaproveitando os resumos já feitos.
- **Dia sem novidade:** mensagem curta "sem novidades relevantes hoje", para ela saber
  que o robô rodou. (Chamada do Claude.)
- **Persistência:** cada boletim é um JSON versionado no repo (histórico = linha do tempo,
  e os commits diários mantêm o agendamento do Actions ativo, que é desligado após
  60 dias sem atividade).

### 6.2 Calendário de prazos

- **Escopo (decisão da usuária): governo + empregador.**
  - Governo: eSocial (eventos periódicos), DCTFWeb e DARF de contribuições, FGTS Digital,
    Relatório de Transparência e Igualdade Salarial e similares.
  - Empregador: salário até o 5º dia útil, parcelas do 13º, pagamento de férias antes do
    início e outras regras fixas previstas em lei.
  - **Fora:** prazos de reclamatórias e processos, que dependem de cada caso.
- Arquivo de regras (YAML) com cada obrigação: nome, periodicidade, regra do vencimento,
  regra de ajuste (antecipa/prorroga em dia não útil), **base legal + link**.
- Feriados (chamada do Claude): **o vencimento** só se move pelos dias não úteis que a
  regra de cada obrigação considera (em geral feriados nacionais e/ou dias sem expediente
  bancário). Feriados do PR e de Francisco Beltrão (lista manual no config) **não mudam o
  vencimento**: só antecipam o alerta, para ela não ser pega de surpresa num feriado local.
- Validação das regras (chamada do Claude): cada regra tem o campo `validado: true/false`.
  O builder gera uma página/tabela legível ("Prazos em revisão": obrigação, regra, base
  legal, próximos 3 vencimentos calculados). A usuária confere e o autor marca as regras
  aprovadas. Regra não validada não dispara alerta.
- Alertas no Telegram com antecedência configurável (padrão: 3 dias úteis e 1 dia útil
  antes, e no dia).
- **Regra de ouro:** nenhum prazo entra no calendário sem referência oficial conferida.
  As regras iniciais (eSocial periódicos, DCTFWeb, DARF de contribuições, FGTS Digital,
  Relatório de Transparência e Igualdade Salarial etc.) são levantadas pelo builder **em
  fonte oficial**, não de memória, e validadas pela usuária antes de ativar.

### 6.3 Acervo para perguntas

- **Base:** repositório [ctresb/leis](https://github.com/ctresb/leis) (MIT, dar crédito).
  Os arquivos federais têm **texto compilado vigente** (ex.: a CLT traz a Reforma de 2017),
  com cabeçalho YAML: `versao_texto`, `fonte` (normas.leg.br) e `baixado_em`.
- **Não clonar o acervo inteiro** (~8,5 GB). Baixar só a lista de normas configurada
  (sparse checkout ou download direto dos arquivos).
- **Lista inicial (o builder confirma os caminhos e completa):** CLT (DL 5.452/1943);
  CF arts. 7º–11; Lei 8.036/1990 (FGTS); Leis 8.212 e 8.213/1991; Decreto 3.048/1999;
  Lei 14.611/2023 e seu decreto; Lei 4.090/1962 (13º); Lei 605/1949 (DSR);
  Lei 7.418/1985 (VT); Lei 12.506/2011 (aviso prévio); Lei 10.101/2000 (PLR);
  Lei 7.998/1990 (seguro-desemprego); Lei 11.770/2008; Lei 5.764/1971 (cooperativas);
  LC 130/2009 (cooperativas de crédito); Lei 13.709/2018 (LGPD); Portaria MTP 671/2021;
  INs da RFB sobre contribuições previdenciárias e DCTFWeb (pasta `reguladores/rfb`);
  súmulas e OJs do TST (`jurisprudencia/tst`).
- **Atualização:** o repositório base é mantido por uma pessoa e pode atrasar. Rotina
  semanal reindexa; para as normas-núcleo, o builder avalia buscar o texto compilado
  direto da fonte do cabeçalho (normas.leg.br) quando estiver mais novo. Toda resposta
  mostra a data do texto usado ("texto de AAAA-MM-DD").
- **Índice:** quebrar por artigo (com parágrafos/incisos), guardando norma, artigo, link e
  data. Busca textual **FTS5 (BM25) no Cloudflare D1**. Busca vetorial fica para v2.
  Os boletins e o calendário também entram no índice ("o que mudou no FGTS este mês?").

### 6.4 Bot de perguntas (Telegram)

- Webhook do Telegram → Worker. Só responde **chat IDs autorizados** (config).
- Fluxo: pergunta → IA gera termos de busca/sinônimos → FTS5 traz os k trechos mais
  relevantes → IA responde **só com base nos trechos**, citando norma, artigo e link →
  se os trechos não sustentam a resposta: "Não encontrei base nas normas indexadas"
  + sugestão de onde conferir.
- Rodapé fixo curto: "Informativo, não substitui a publicação oficial nem orientação jurídica."
- Contexto: as últimas 3 trocas da conversa (guardadas no D1). Chamada do Claude.
- Comandos úteis: `/prazos` (próximos vencimentos), `/hoje` (boletim do dia),
  `/ajuda`.
- Ao detectar CPF ou padrão de dado pessoal na mensagem: recusa e lembra a regra.
- **Perguntas sobre notícias (decisão do usuário, 06/12/2026):** quando a pergunta for sobre uma
  notícia ou novidade, a resposta tem que ser confirmada em **fonte oficial**:
  - o item do boletim (com o link oficial salvo);
  - o texto da norma no acervo;
  - quando necessário, a própria página oficial (DOU, gov.br, STF/TST), lida na hora.

  A resposta cita o link oficial usado. Se a notícia não puder ser confirmada numa fonte
  oficial, o bot diz isso claramente e não completa com conhecimento próprio da IA.
  Sites não oficiais (blogs, portais de notícias) não servem de confirmação.

### 6.5 Site (GitHub Pages)

- Gerador estático em Python (ex.: MkDocs Material). Chamada do Claude.
- Páginas: boletim do dia, arquivo por data/tema, calendário de prazos, "sobre"
  (como funciona, fontes, aviso legal, como forkar).
- Sem caixa de perguntas na v1.

### 6.6 IA

- Interface única `gerar(prompt, …)` com provedores **Gemini** (principal) e **Groq**
  (reserva automática quando estourar a cota ou falhar). Provedor e modelo no config.
- Os limites gratuitos mudam; o builder confere os limites atuais na documentação oficial
  de cada provedor e dimensiona (uso esperado: 1 boletim/dia + dezenas de perguntas/dia).

### 6.7 Horário, contas e usuários (chamadas do Claude)

- **Pontualidade:** o cron do GitHub Actions costuma atrasar de 15 a 60 minutos. Um cron
  trigger do Cloudflare Worker (gratuito) dispara o workflow via `workflow_dispatch` às
  06:30 BRT. O cron do Actions fica como reserva, com trava para não enviar o boletim duas vezes.
- **Contas:** a instância de produção é do autor (GitHub, Cloudflare, Gmail, chaves de IA).
  A usuária só recebe mensagens e faz perguntas. O repositório também sai pronto para fork,
  com um README passo a passo.
- **DOU:** INLabs se a conta gratuita funcionar. Se não, a busca pública do in.gov.br.
  O coletor aceita as duas fontes.
- **Usuários:** v1 com uma usuária, em conversa privada com o bot. A lista de chat IDs
  autorizados aceita vários. O histórico das últimas 3 trocas é guardado por chat.

### 6.8 Configuração e segredos

- `config.yaml` público: perfil (UF, município, setor), fontes, palavras-chave, normas do
  acervo, horários, antecedência dos alertas.
- Segredos só em GitHub Secrets / Cloudflare Secrets: chaves de IA, token do bot do
  Telegram, senha de app do Gmail, chat IDs e e-mails dos destinatários.
  **Nada de e-mail ou chat ID pessoal no repositório público.**

## 7. Restrições

- Custo zero: GitHub (repo público: Actions e Pages grátis), Cloudflare Workers + D1
  (plano free), Telegram Bot API, Gmail SMTP, Gemini/Groq (planos gratuitos).
- Rede do trabalho restrita: os canais de uso diário são o celular (Telegram) e o e-mail.
- Licença do projeto: MIT, com crédito ao ctresb/leis no README.
- Tudo em português.

## 8. Critérios de sucesso

- Ela recebe todo dia útil, até ~07:00, o boletim no Telegram e no e-mail, sem precisar
  abrir nenhum portal.
- Nenhum alerta de prazo errado; cada prazo com base legal clicável.
- Perguntas comuns de DP (férias, aviso prévio, FGTS, 13º, jornada, afastamentos) são
  respondidas com artigo citado; perguntas fora do acervo recebem "não encontrei".
- Um terceiro consegue subir a própria instância seguindo o README em menos de 1 hora.

## 9. Deixado para o builder

- URLs e formatos exatos das fontes; parsers.
- Escolhas de biblioteca (cliente Telegram, gerador do site, template de e-mail).
- Esquema do D1 e estratégia de chunking por artigo.
- Prompts de classificação, resumo e resposta (com testes de "não inventar").
- Levantamento das regras de prazo em fonte oficial (para validação da usuária).
- Ordem de entrega (sugestão: boletim por Telegram → e-mail → site → calendário → bot de
  perguntas).
