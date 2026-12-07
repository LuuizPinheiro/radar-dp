// Utilidades dos testes: env falso, requisições de webhook e captura das mensagens enviadas.
import { vi } from "vitest";
import type { Env } from "../src/tipos";
import { criarD1 } from "./d1";

export const CHAT = 4242;

export function criarEnv(extra: Partial<Env> = {}, sql = ""): Env {
  return {
    DB: criarD1(sql),
    SITE_URL: "https://site.test/radar-dp/",
    ASSISTENTE: "Claudinha do RH",
    GEMINI_MODELO: "gemini-teste",
    GROQ_MODELO: "groq-teste",
    TELEGRAM_TOKEN: "TOK",
    TELEGRAM_CHAT_IDS: `${CHAT}, 77`,
    WEBHOOK_SECRET: "segredo",
    GEMINI_API_KEY: "gk",
    GROQ_API_KEY: "qk",
    GH_TOKEN: "ght",
    GH_REPO: "dono/repo",
    ...extra,
  };
}

let updateId = 1000;

export function requisicao(texto: string, opcoes: { chat?: number; segredo?: string; updateId?: number } = {}) {
  const corpo = {
    update_id: opcoes.updateId ?? updateId++,
    message: { message_id: 1, chat: { id: opcoes.chat ?? CHAT, type: "private" }, text: texto },
  };
  return new Request("https://bot.test/telegram", {
    method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": opcoes.segredo ?? "segredo", "content-type": "application/json" },
    body: JSON.stringify(corpo),
  });
}

export type Rota = (url: string, init?: RequestInit) => Response | Promise<Response> | undefined;

/** Mocka fetch: chamadas ao Telegram são gravadas; as demais vão para `rotas` (na ordem). */
export function mockFetch(...rotas: Rota[]) {
  const enviadas: { metodo: string; corpo: any }[] = [];
  const outras: string[] = [];
  const fn = vi.fn(async (entrada: RequestInfo | URL, init?: RequestInit) => {
    const url = String(entrada instanceof Request ? entrada.url : entrada);
    if (url.startsWith("https://api.telegram.org/")) {
      enviadas.push({ metodo: url.split("/").pop()!, corpo: JSON.parse(String(init?.body ?? "{}")) });
      return Response.json({ ok: true, result: {} });
    }
    outras.push(url);
    for (const rota of rotas) {
      const r = await rota(url, init);
      if (r) return r;
    }
    return new Response("não mockado", { status: 404 });
  });
  vi.stubGlobal("fetch", fn);
  const textos = () => enviadas.filter((e) => e.metodo === "sendMessage").map((e) => e.corpo.text as string);
  return { fn, enviadas, outras, textos };
}

export const pendentes: Promise<unknown>[] = [];
export const ctx = {
  waitUntil: (p: Promise<unknown>) => { pendentes.push(p); },
  passThroughOnException: () => {},
} as unknown as ExecutionContext;

/** Chama o worker e espera o trabalho em segundo plano (ctx.waitUntil). */
export async function rodar(req: Request, env: Env): Promise<Response> {
  const { default: worker } = await import("../src/index");
  const r = await worker.fetch(req, env, ctx);
  await Promise.all(pendentes.splice(0));
  return r;
}

/** Toque num botão (callback_query) vindo de `chat` (privado por padrão). */
export function requisicaoBotao(dados: string, opcoes: { chat?: number; tipo?: string; updateId?: number } = {}) {
  const corpo = {
    update_id: opcoes.updateId ?? updateId++,
    callback_query: {
      id: `cb${updateId}`,
      data: dados,
      message: { message_id: 9, chat: { id: opcoes.chat ?? CHAT, type: opcoes.tipo ?? "private" } },
    },
  };
  return new Request("https://bot.test/telegram", {
    method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": "segredo", "content-type": "application/json" },
    body: JSON.stringify(corpo),
  });
}
