import type { Env } from "./tipos";

export const LIMITE = 4096;

export function esc(texto: string): string {
  return texto.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Quebra por linhas (as tags HTML do bot nunca atravessam linhas); linha gigante é cortada. */
export function quebrar(texto: string, limite = LIMITE): string[] {
  const partes: string[] = [];
  let atual = "";
  for (let linha of texto.split("\n")) {
    while (linha.length > limite) {
      if (atual) {
        partes.push(atual);
        atual = "";
      }
      partes.push(linha.slice(0, limite));
      linha = linha.slice(limite);
    }
    const candidato = atual ? `${atual}\n${linha}` : linha;
    if (candidato.length <= limite) {
      atual = candidato;
    } else {
      partes.push(atual);
      atual = linha;
    }
  }
  if (atual) partes.push(atual);
  return partes;
}

class ErroTelegram extends Error {
  constructor(metodo: string, readonly status: number) {
    super(`Telegram ${metodo}: HTTP ${status}`); // sem URL: ela tem o token
  }
}

async function chamar(env: Env, metodo: string, corpo: unknown): Promise<void> {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/${metodo}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(corpo),
  });
  if (!r.ok) throw new ErroTelegram(metodo, r.status);
}

/** HTML do bot → texto puro (para o reenvio quando o Telegram recusa o HTML). */
export function textoPuro(html: string): string {
  return html
    .replace(/<[^>]+>/g, "")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&amp;/g, "&");
}

export type Botao = { texto: string; dados: string };

const MAX_DADOS = 64; // limite do Telegram para callback_data, em bytes

function tecladoInline(teclado: Botao[][]) {
  return {
    inline_keyboard: teclado.map((linha) =>
      linha.map((b) => {
        if (new TextEncoder().encode(b.dados).length > MAX_DADOS) throw new Error(`dados de botão acima de ${MAX_DADOS} bytes`);
        return { text: b.texto, callback_data: b.dados };
      }),
    ),
  };
}

/** Envia HTML (quebrado em partes); o teclado, se houver, vai na última parte. */
export async function enviar(env: Env, chatId: number, html: string, teclado?: Botao[][]): Promise<void> {
  const marcacao = teclado ? { reply_markup: tecladoInline(teclado) } : {};
  const partes = quebrar(html);
  for (const [i, parte] of partes.entries()) {
    const base = { chat_id: chatId, disable_web_page_preview: true, ...(i === partes.length - 1 ? marcacao : {}) };
    try {
      await chamar(env, "sendMessage", { ...base, text: parte, parse_mode: "HTML" });
    } catch (erro) {
      if (!(erro instanceof ErroTelegram) || erro.status !== 400) throw erro;
      await chamar(env, "sendMessage", { ...base, text: textoPuro(parte) });
    }
  }
}

/** Foto por URL; é só enfeite, então uma falha não impede a mensagem que vem depois. */
export async function enviarFoto(env: Env, chatId: number, url: string): Promise<void> {
  try {
    await chamar(env, "sendPhoto", { chat_id: chatId, photo: url });
  } catch {
    // ignorado
  }
}

/** Tira o "carregando" do botão tocado; falha aqui é só cosmética. */
export async function responderBotao(env: Env, callbackId: string, aviso?: string): Promise<void> {
  try {
    await chamar(env, "answerCallbackQuery", { callback_query_id: callbackId, ...(aviso ? { text: aviso } : {}) });
  } catch {
    // ignorado
  }
}

export async function digitando(env: Env, chatId: number): Promise<void> {
  try {
    await chamar(env, "sendChatAction", { chat_id: chatId, action: "typing" });
  } catch {
    // só cosmético
  }
}
