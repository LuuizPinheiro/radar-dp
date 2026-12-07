import { afterEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { guardarTroca, ultimasTrocas } from "../src/memoria";
import { AVISO_DADOS, temDadoPessoal } from "../src/seguranca";
import { quebrar } from "../src/telegram";
import { CHAT, criarEnv, ctx, mockFetch, requisicao } from "./ajuda";

afterEach(() => vi.unstubAllGlobals());

describe("webhook", () => {
  it("sem secret correto → 401", async () => {
    const { enviadas } = mockFetch();
    const r = await worker.fetch(requisicao("/ajuda", { segredo: "errado" }), criarEnv(), ctx);
    expect(r.status).toBe(401);
    expect(enviadas).toHaveLength(0);
  });

  it("outros caminhos → 404", async () => {
    const r = await worker.fetch(new Request("https://bot.test/"), criarEnv(), ctx);
    expect(r.status).toBe(404);
  });

  it("chat não autorizado é ignorado", async () => {
    const { enviadas } = mockFetch();
    const r = await worker.fetch(requisicao("/ajuda", { chat: 999 }), criarEnv(), ctx);
    expect(r.status).toBe(200);
    expect(enviadas).toHaveLength(0);
  });

  it("update sem texto é ignorado", async () => {
    const { enviadas } = mockFetch();
    const req = new Request("https://bot.test/telegram", {
      method: "POST",
      headers: { "X-Telegram-Bot-Api-Secret-Token": "segredo" },
      body: JSON.stringify({ update_id: 1, message: { chat: { id: CHAT }, photo: [] } }),
    });
    expect((await worker.fetch(req, criarEnv(), ctx)).status).toBe(200);
    expect(enviadas).toHaveLength(0);
  });

  it("corpo inválido não derruba", async () => {
    mockFetch();
    const req = new Request("https://bot.test/telegram", {
      method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": "segredo" }, body: "{xx",
    });
    expect((await worker.fetch(req, criarEnv(), ctx)).status).toBe(200);
  });

  it("update repetido não responde duas vezes", async () => {
    const { textos } = mockFetch();
    const env = criarEnv();
    await worker.fetch(requisicao("/ajuda", { updateId: 5 }), env, ctx);
    await worker.fetch(requisicao("/ajuda", { updateId: 5 }), env, ctx);
    expect(textos()).toHaveLength(1);
  });

  it("CPF é recusado sem chamar IA", async () => {
    const { textos, outras } = mockFetch();
    const env = criarEnv();
    await worker.fetch(requisicao("A funcionária 123.456.789-09 tem direito a férias?"), env, ctx);
    expect(textos()).toEqual([AVISO_DADOS]);
    expect(outras).toHaveLength(0);
    expect(await ultimasTrocas(env.DB, "qualquer")).toEqual([]);
    const linhas = await env.DB.prepare("SELECT count(*) AS n FROM conversas").first<number>("n");
    expect(linhas).toBe(0);
  });

  it("/ajuda responde com comandos e rodapé", async () => {
    const { textos } = mockFetch();
    await worker.fetch(requisicao("/ajuda"), criarEnv(), ctx);
    const [t] = textos();
    expect(t).toContain("Claudinha do RH");
    expect(t).toContain("/hoje");
    expect(t).toContain("/prazos");
    expect(t).toContain("Informativo, não substitui a publicação oficial nem orientação jurídica.");
  });

  it("/start e /ajuda@bot também respondem", async () => {
    const { textos } = mockFetch();
    const env = criarEnv();
    await worker.fetch(requisicao("/start"), env, ctx);
    await worker.fetch(requisicao("/ajuda@ClaudinhaBot"), env, ctx);
    expect(textos()).toHaveLength(2);
  });
});

describe("segurança", () => {
  it("detecta CPF e PIS com e sem máscara", () => {
    expect(temDadoPessoal("cpf 12345678909")).toBe(true);
    expect(temDadoPessoal("cpf 123.456.789-09")).toBe(true);
    expect(temDadoPessoal("pis 120.12345.67-8")).toBe(true);
    expect(temDadoPessoal("Lei 8.036/1990, art. 15, prazo de 20 dias")).toBe(false);
    expect(temDadoPessoal("Súmula 437 do TST")).toBe(false);
  });
});

describe("telegram", () => {
  it("quebrar respeita 4096 e não corta tag", () => {
    const linhas = Array.from({ length: 400 }, (_, i) => `<b>Linha ${i}</b> ${"x".repeat(20)}`);
    const partes = quebrar(linhas.join("\n"));
    expect(partes.length).toBeGreaterThan(1);
    for (const p of partes) {
      expect(p.length).toBeLessThanOrEqual(4096);
      expect((p.match(/<b>/g) ?? []).length).toBe((p.match(/<\/b>/g) ?? []).length);
    }
    expect(partes.join("\n")).toBe(linhas.join("\n"));
  });

  it("quebrar corta linha gigante sem perder texto", () => {
    const partes = quebrar("a".repeat(9000));
    expect(partes.every((p) => p.length <= 4096)).toBe(true);
    expect(partes.join("")).toBe("a".repeat(9000));
  });
});

describe("memória", () => {
  it("guardarTroca mantém só as 3 últimas", async () => {
    const env = criarEnv();
    for (let i = 1; i <= 5; i++) await guardarTroca(env.DB, "abc", `p${i}`, `r${i}`, i);
    await guardarTroca(env.DB, "outro", "x", "y", 9);
    const trocas = await ultimasTrocas(env.DB, "abc");
    expect(trocas.map((t) => t.pergunta)).toEqual(["p3", "p4", "p5"]);
    expect(await ultimasTrocas(env.DB, "outro")).toHaveLength(1);
  });
});
