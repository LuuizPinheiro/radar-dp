import { cancelar, iniciarGerenciar, tratarBotao, tratarTextoGerenciar } from "./gerenciar";
import { cmdHoje, cmdPrazos, COMO_PERGUNTAR, textoAjuda } from "./comandos";
import { primeiraVez } from "./memoria";
import { responderPergunta } from "./pergunta";
import { AVISO_DADOS, autorizado, idsAutorizados, temDadoPessoal } from "./seguranca";
import { enviar, enviarFoto, responderBotao } from "./telegram";
import type { Env } from "./tipos";

type Update = {
  update_id?: number;
  message?: { chat?: { id?: number }; text?: string };
  callback_query?: { id?: string; data?: string; message?: { chat?: { id?: number; type?: string } } };
};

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
      await enviarFoto(env, chatId, new URL("img/claudinha-acenando.jpg", env.SITE_URL).toString());
      await enviar(env, chatId, textoAjuda(env.ASSISTENTE));
      return;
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
    case "gerenciar":
      await iniciarGerenciar(env, chatId);
      return;
    case "cancelar":
      await cancelar(env, chatId);
      return;
    default:
      if (texto.trim().startsWith("/")) {
        await enviar(env, chatId, textoAjuda(env.ASSISTENTE));
        return;
      }
      // Durante o /gerenciar, o texto é a resposta do passo, não pergunta para a IA.
      if (await tratarTextoGerenciar(env, chatId, texto)) return;
      await enviar(env, chatId, await responderPergunta(env, chatId, texto.trim()));
  }
}

/** Botões do boletim diário (radar_dp/boletim.py, teclado_telegram): valem sempre, sem rascunho. */
async function tratarBotaoBoletim(env: Env, chatId: number, callbackId: string, dados: string): Promise<boolean> {
  if (dados !== "r:prazos" && dados !== "r:perguntar") return false;
  await responderBotao(env, callbackId);
  await enviar(env, chatId, dados === "r:prazos" ? await cmdPrazos(env) : COMO_PERGUNTAR);
  return true;
}

export const AVISO_ERRO = "😕 Tive um erro ao responder. Tente de novo em instantes.";

async function processar(env: Env, chatId: number, trabalho: () => Promise<void>): Promise<void> {
  try {
    await trabalho();
  } catch (erro) {
    console.error("falha ao tratar mensagem:", erro instanceof Error ? erro.message.slice(0, 120) : "erro");
    try {
      await enviar(env, chatId, AVISO_ERRO);
    } catch {
      // sem saída: o Telegram está fora
    }
  }
}

export default {
  async fetch(req: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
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
    if (typeof update.update_id !== "number") return new Response("ok");

    const botao = update.callback_query;
    if (botao && typeof botao.id === "string") {
      const chatBotao = botao.message?.chat?.id;
      // Botões só valem em conversa privada com chat autorizado; os demais só perdem o "carregando".
      if (typeof chatBotao !== "number" || botao.message?.chat?.type !== "private" || !autorizado(chatBotao, env)) {
        ctx.waitUntil(responderBotao(env, botao.id));
        return new Response("ok");
      }
      if (!(await primeiraVez(env.DB, update.update_id))) return new Response("ok");
      const callbackId = botao.id;
      const dados = botao.data ?? "";
      ctx.waitUntil(processar(env, chatBotao, async () => {
        if (await tratarBotaoBoletim(env, chatBotao, callbackId, dados)) return;
        await tratarBotao(env, chatBotao, callbackId, dados);
      }));
      return new Response("ok");
    }

    const chatId = update.message?.chat?.id;
    const texto = update.message?.text;
    if (typeof chatId !== "number" || typeof texto !== "string") {
      return new Response("ok");
    }
    if (!autorizado(chatId, env)) {
      // Só os 4 últimos dígitos: o bastante para comparar sem expor o ID inteiro no log.
      const finais = idsAutorizados(env).map((id) => `…${id.slice(-4)}`).join(", ") || "nenhum";
      console.log(`chat não autorizado ignorado (chegou …${String(chatId).slice(-4)}; autorizados: ${finais})`);
      return new Response("ok");
    }
    if (!(await primeiraVez(env.DB, update.update_id))) {
      return new Response("ok");
    }

    // Responde 200 na hora e trabalha em segundo plano: a IA pode levar dezenas de segundos,
    // e o update já foi marcado como visto (um reenvio do Telegram seria descartado).
    ctx.waitUntil(processar(env, chatId, () => tratarMensagem(env, chatId, texto)));
    return new Response("ok");
  },
};
