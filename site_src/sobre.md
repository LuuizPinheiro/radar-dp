# Sobre o Radar DP

O Radar DP é um projeto **gratuito e open source** que acompanha, todo dia útil, as
publicações oficiais que interessam a quem trabalha com RH e Departamento Pessoal:
legislação trabalhista e previdenciária, eSocial, DCTFWeb, FGTS Digital, igualdade salarial
e jurisprudência trabalhista.

## Como funciona

1. Um robô coleta as publicações do Diário Oficial da União e das páginas de notícias
   oficiais (eSocial, Receita Federal, Ministério do Trabalho e Emprego, INSS, Ministério da
   Previdência Social, TST, Câmara, Senado e Banco Central) e da Agência Brasil.
2. Um filtro separa o que é de DP e uma IA gratuita escreve um resumo curto de cada item.
3. O boletim é entregue por Telegram, por e-mail e publicado aqui.

O título e o link de cada item vêm sempre da fonte oficial, e não da IA.

## Bot de perguntas

No Telegram, a Claudinha do RH responde dúvidas de Departamento Pessoal:

- **O que ela responde:** regras da CLT, da Constituição, das leis de FGTS, INSS, eSocial e
  afins, e das súmulas e OJs do TST. Cada resposta cita o artigo e tem o link da fonte e a
  data do texto usado.
- **Notícias:** ela só confirma uma novidade se encontrar o item no boletim com link de site
  oficial (gov.br, Diário Oficial, Planalto, Câmara, Senado, STF ou TST). Se não encontrar, diz que não
  conseguiu confirmar.
- **O que ela não responde:** casos que dependem de convenção coletiva, de regulamento
  interno ou de interpretação jurídica. Também não responde assuntos fora do acervo. Nesses
  casos, ela avisa que não encontrou base, em vez de inventar.
- **Comandos:** `/hoje` (boletim do dia) e `/prazos` (próximos vencimentos).
- **Calendário de prazos:** com `/gerenciar`, quem é autorizado valida, cria, corrige e remove
  prazos pela conversa, sem abrir o GitHub. Nada é gravado antes da confirmação, e cada
  mudança fica registrada no histórico do projeto.
- **Dados pessoais:** mensagens com CPF ou PIS são recusadas. O bot guarda só as 3 últimas
  perguntas e respostas da conversa, para entender perguntas de continuação.

## Avisos importantes

- **Informativo, não substitui a publicação oficial nem orientação jurídica.** Confira sempre
  o link oficial antes de aplicar qualquer mudança.
- Os resumos são automáticos e podem conter erros.
- **Não envie dados pessoais de funcionários** (nomes, CPF, salários) para o bot.

## Faça o seu

O código está no GitHub. O README explica como montar a sua própria instância, também gratuita.
