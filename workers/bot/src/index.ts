import { cmdHoje, cmdPrazos, textoAjuda } from "./comandos";
import { primeiraVez } from "./memoria";
import { responderPergunta } from "./pergunta";
import { AVISO_DADOS, autorizado, temDadoPessoal } from "./seguranca";
import { enviar } from "./telegram";
import type { Env } from "./tipos";

type Update = { update_id?: number; message?: { chat?: { id?: number }; text?: string } };

function comando(texto: string): string | null {
  const m = texto.trim().match(/^\/([a-z]+)(?:@\w+)?(?:\s|$)/i);
  return m ? m[1].toLowerCase() : null;
}

export async function tratarMensagem(env: Env, chatId: number, texto: string): Promise<void> {
  if (temDadoPessoal(texto)) {
    await enviar(env, chatId, AVISO_DADOS);
    return;
  }
  switch (comando(texto)) {
    case "start":
    case "ajuda":
    case "help":
      await enviar(env, chatId, textoAjuda(env.ASSISTENTE));
      return;
    case "hoje":
      await enviar(env, chatId, await cmdHoje(env));
      return;
    case "prazos":
      await enviar(env, chatId, await cmdPrazos(env));
      return;
    default:
      if (texto.trim().startsWith("/")) {
        await enviar(env, chatId, textoAjuda(env.ASSISTENTE));
        return;
      }
      await enviar(env, chatId, await responderPergunta(env, chatId, texto.trim()));
  }
}

export default {
  async fetch(req: Request, env: Env, _ctx: ExecutionContext): Promise<Response> {
    const url = new URL(req.url);
    if (req.method !== "POST" || url.pathname !== "/telegram") {
      return new Response("Not found", { status: 404 });
    }
    if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("Unauthorized", { status: 401 });
    }

    let update: Update;
    try {
      update = (await req.json()) as Update;
    } catch {
      return new Response("ok");
    }
    const chatId = update.message?.chat?.id;
    const texto = update.message?.text;
    if (typeof update.update_id !== "number" || typeof chatId !== "number" || typeof texto !== "string") {
      return new Response("ok");
    }
    if (!autorizado(chatId, env)) {
      console.log("chat não autorizado ignorado");
      return new Response("ok");
    }
    if (!(await primeiraVez(env.DB, update.update_id))) {
      return new Response("ok");
    }

    try {
      await tratarMensagem(env, chatId, texto);
    } catch (erro) {
      console.error("falha ao tratar mensagem:", erro instanceof Error ? erro.message : "erro");
    }
    // Sempre 200: um erro não pode fazer o Telegram reenviar o mesmo update em loop.
    return new Response("ok");
  },
};
