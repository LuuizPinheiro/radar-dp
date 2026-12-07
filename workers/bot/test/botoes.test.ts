import { afterEach, describe, expect, it, vi } from "vitest";
import { apagarRascunho, gravarRascunho, lerRascunho } from "../src/rascunhos";
import { enviar } from "../src/telegram";
import { CHAT, criarEnv, mockFetch, requisicaoBotao, rodar } from "./ajuda";

afterEach(() => vi.unstubAllGlobals());

describe("botoes", () => {
  it("botoes: enviar com teclado manda inline_keyboard", async () => {
    const { enviadas } = mockFetch();
    await enviar(criarEnv(), CHAT, "Escolha:", [[{ texto: "Sim", dados: "s" }, { texto: "Não", dados: "n" }]]);
    expect(enviadas[0].corpo.reply_markup).toEqual({
      inline_keyboard: [[{ text: "Sim", callback_data: "s" }, { text: "Não", callback_data: "n" }]],
    });
  });

  it("botoes: teclado vai só na última parte de mensagem longa", async () => {
    const { enviadas } = mockFetch();
    await enviar(criarEnv(), CHAT, "x".repeat(5000), [[{ texto: "Ok", dados: "ok" }]]);
    expect(enviadas).toHaveLength(2);
    expect(enviadas[0].corpo.reply_markup).toBeUndefined();
    expect(enviadas[1].corpo.reply_markup).toBeDefined();
  });

  it("botoes: dados acima de 64 bytes são recusados", async () => {
    mockFetch();
    await expect(enviar(criarEnv(), CHAT, "x", [[{ texto: "a", dados: "é".repeat(33) }]])).rejects.toThrow();
  });

  it("botoes: callback de chat não autorizado é ignorado", async () => {
    const { enviadas } = mockFetch();
    const r = await rodar(requisicaoBotao("menu", { chat: 999 }), criarEnv());
    expect(r.status).toBe(200);
    expect(enviadas.filter((e) => e.metodo === "sendMessage")).toHaveLength(0);
  });

  it("botoes: callback de grupo é ignorado", async () => {
    const { enviadas } = mockFetch();
    await rodar(requisicaoBotao("menu", { tipo: "group" }), criarEnv());
    expect(enviadas.filter((e) => e.metodo === "sendMessage")).toHaveLength(0);
    expect(enviadas.some((e) => e.metodo === "answerCallbackQuery")).toBe(true);
  });

  it("botoes: callback autorizado é respondido", async () => {
    const { enviadas } = mockFetch();
    await rodar(requisicaoBotao("menu"), criarEnv());
    expect(enviadas.some((e) => e.metodo === "answerCallbackQuery")).toBe(true);
  });
});

describe("rascunhos", () => {
  it("rascunhos: grava, lê e apaga", async () => {
    const db = criarEnv().DB;
    const r = { fluxo: "novo" as const, passo: "esfera", dados: { obrigacao: "X" } };
    await gravarRascunho(db, "1", r, 1000);
    expect(await lerRascunho(db, "1", 2000)).toEqual(r);
    await apagarRascunho(db, "1");
    expect(await lerRascunho(db, "1", 2000)).toBeNull();
  });

  it("rascunhos: expira após 30 minutos", async () => {
    const db = criarEnv().DB;
    await gravarRascunho(db, "1", { fluxo: "remover", passo: "confirmar", dados: {} }, 0);
    expect(await lerRascunho(db, "1", 31 * 60_000)).toBeNull();
    expect(await lerRascunho(db, "1", 0)).toBeNull(); // foi apagado
  });
});
