import { esc } from "./telegram";
import { RODAPE } from "./tipos";

export function textoAjuda(assistente: string): string {
  return [
    `👋 Oi! Aqui é a <b>${esc(assistente)}</b>.`,
    "",
    "Pode me perguntar sobre rotinas de DP. Eu respondo citando o artigo da lei, com link para a fonte.",
    "<i>Ex.: “Quantos dias de férias tem quem faltou 10 vezes?”</i>",
    "",
    "Comandos:",
    "/hoje: boletim de hoje",
    "/prazos: próximos vencimentos",
    "/ajuda: esta mensagem",
    "",
    "🔒 Não envie dados pessoais de funcionários (CPF, PIS, nomes com salário etc.).",
    `<i>${RODAPE}</i>`,
  ].join("\n");
}
