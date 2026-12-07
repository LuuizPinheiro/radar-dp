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

async function chamar(env: Env, metodo: string, corpo: unknown): Promise<void> {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/${metodo}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(corpo),
  });
  if (!r.ok) throw new Error(`Telegram ${metodo}: HTTP ${r.status}`); // sem URL: ela tem o token
}

export async function enviar(env: Env, chatId: number, html: string): Promise<void> {
  for (const parte of quebrar(html)) {
    await chamar(env, "sendMessage", {
      chat_id: chatId,
      text: parte,
      parse_mode: "HTML",
      disable_web_page_preview: true,
    });
  }
}

export async function digitando(env: Env, chatId: number): Promise<void> {
  try {
    await chamar(env, "sendChatAction", { chat_id: chatId, action: "typing" });
  } catch {
    // só cosmético
  }
}
