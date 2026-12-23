# Etapa 1: o boletim chega na hora e com conteúdo

Data: 23/12/2026. Aprovado pelo usuário no chat ("Pode começar"), na ordem: 1) funcionar bem,
2) visual, 3) Telegram. Este documento cobre só a etapa 1.

## Por que

- Todos os envios desde 08/12 saíram pelo cron reserva do GitHub, com horas de atraso (até 01:44 da manhã).
- DOU e STF falharam em todos os boletins; em 23/12 falharam as 7 fontes. Metade dos boletins saiu vazia.
- Um boletim sem nenhuma fonte consultada dizia "Sem novidades relevantes hoje", o que é falso.

## Decisões

- **Horário:** 06:30 (Brasília). O despertador tenta às 06:30, 06:50 e 07:20 e não dispara se o boletim já
  foi enviado. O token do GitHub é limpo dos caracteres que o terminal gruda ao colar.
- **Cron reserva** fora de 06:00–20:00 não envia nada (não acorda ninguém nem gasta o boletim do dia seguinte).
- **Rede:** 3 tentativas com espera, conexão limitada a 10 s, fontes em paralelo. 403/404 não são repetidos.
- **Nada se perde:** cada fonte guarda até que dia foi lida com sucesso (`data/coleta.json`); depois de uma
  falha, a próxima coleta volta até lá (no máximo 7 dias).
- **Tudo fora do ar:** se nenhuma fonte abrir antes de 07:15, o boletim espera o próximo disparo do despertador.
- **Virada de mês:** página mensal que ainda não existe (404) conta como vazia se outro mês da janela abriu.
- **Honestidade:** falhas viram uma linha só no boletim; sem nenhuma fonte, o texto diz que não deu para consultar.
- **Detalhes técnicos** vão só para o administrador (`TELEGRAM_ADMIN_CHAT_ID`, opcional) e para as anotações do Actions.
- **Filtro:** palavra-chave casa no início da palavra; siglas casam inteiras ("RAIS" não casa com "gerais").
- **Fontes:** saem STF (recusa acesso automático); entram TST, Agência Brasil (Justiça), Câmara (Trabalho),
  Senado e normativos do Banco Central (cooperativas). Projeto de lei é apresentado como projeto.
- **Remetente:** só troca de secrets (`GMAIL_USER`, `GMAIL_APP_PASSWORD`); sem mudança de código.

## Alternativas descartadas

- Ler o DOU por um intermediário no Brasil: a página responde bem daqui e falha rápido no GitHub, o que sugere
  bloqueio aos servidores dele. Antes de decidir, o próximo envio registra o erro exato. Se for bloqueio, o
  caminho preferido é o INLABS (serviço oficial da Imprensa Nacional para acesso automático, com cadastro grátis).
- Só trocar o horário do cron do GitHub: o atraso é do próprio GitHub.
- CSJT, TRT-9 e OCB: sem feed e com notícias quase só institucionais; ficam para depois.
