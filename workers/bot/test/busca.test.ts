import { afterEach, describe, expect, it, vi } from "vitest";
import { buscar, consultaFts, referenciasDiretas } from "../src/busca";
import { ErroIA, gerarIA } from "../src/ia";
import { criarEnv, mockFetch } from "./ajuda";
import { SQL_TRECHOS } from "./d1";

afterEach(() => vi.unstubAllGlobals());

describe("consultaFts", () => {
  it("escapa operadores e aspas", async () => {
    const q = consultaFts(['férias "x"', "a OR b", "-*", "", "NEAR(", "período aquisitivo"]);
    expect(q).toBe('"ferias x" OR "a or b" OR "near" OR "periodo aquisitivo"');
    const env = criarEnv({}, SQL_TRECHOS);
    // roda no FTS5 de verdade sem erro de sintaxe
    await env.DB.prepare("SELECT rotulo FROM trechos WHERE trechos MATCH ?").bind(q).all();
  });

  it("limita a 12 termos e remove repetidos", () => {
    const termos = Array.from({ length: 20 }, (_, i) => `termo${i}`);
    expect(consultaFts([...termos, "termo0"]).split(" OR ")).toHaveLength(12);
    expect(consultaFts(["Férias", "ferias"])).toBe('"ferias"');
  });

  it("sem termos devolve vazio", () => {
    expect(consultaFts([])).toBe("");
    expect(consultaFts(["", "  ", "*"])).toBe("");
  });
});

describe("referenciasDiretas", () => {
  it("acha artigo, sufixo e norma", () => {
    expect(referenciasDiretas("o que diz o art. 130-A da CLT?")).toEqual([{ apelido: "CLT", artigo: "Art. 130-A" }]);
    expect(referenciasDiretas("artigo 7º da CF")).toEqual([{ apelido: "CF", artigo: "Art. 7º" }]);
    expect(referenciasDiretas("e o art 487?")).toEqual([{ artigo: "Art. 487" }]);
    expect(referenciasDiretas("quantos dias de férias?")).toEqual([]);
  });
});

describe("buscar", () => {
  it('acha Art. 130 da CLT por "ferias"', async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const r = await buscar(env.DB, ["ferias", "faltas"], "quantos dias de férias com faltas?");
    expect(r[0].rotulo).toBe("Art. 130");
    expect(r[0].link).toContain("normas.leg.br");
    expect(r[0].data_texto).toBe("2026-10-13");
  });

  it('referência direta "art. 130-A da CLT" vem primeiro', async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const r = await buscar(env.DB, ["ferias"], "o que diz o art. 130-A da CLT?");
    expect(r[0].rotulo).toBe("Art. 130-A");
    expect(new Set(r.map((t) => t.rotulo)).size).toBe(r.length);
  });

  it("referência direta acha artigo dividido em partes", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const r = await buscar(env.DB, [], "o que diz o art. 7º da CF?");
    expect(r.map((t) => t.rotulo)).toEqual(["Art. 7º (parte 1)"]);
  });

  it("sem termos e sem referência não consulta", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const espiao = vi.spyOn(env.DB, "prepare");
    expect(await buscar(env.DB, [], "oi")).toEqual([]);
    expect(espiao).not.toHaveBeenCalled();
  });

  it("acervo ainda não indexado não derruba", async () => {
    const env = criarEnv(); // sem tabela trechos
    expect(await buscar(env.DB, ["ferias"], "férias")).toEqual([]);
  });
});

describe("gerarIA", () => {
  const gemini = (url: string) => url.includes("generativelanguage.googleapis.com");
  const groq = (url: string) => url.includes("api.groq.com");

  it("usa o Gemini com a chave no header", async () => {
    const { fn } = mockFetch((url) =>
      gemini(url) ? Response.json({ candidates: [{ content: { parts: [{ text: "oi" }] } }] }) : undefined);
    expect(await gerarIA(criarEnv(), "p", false)).toBe("oi");
    const [url, init] = fn.mock.calls[0];
    expect(String(url)).toContain("models/gemini-teste:generateContent");
    expect(String(url)).not.toContain("gk");
    expect((init!.headers as Record<string, string>)["x-goog-api-key"]).toBe("gk");
  });

  it("cai no Groq quando Gemini dá 429", async () => {
    mockFetch(
      (url) => (gemini(url) ? new Response("cota", { status: 429 }) : undefined),
      (url) => (groq(url) ? Response.json({ choices: [{ message: { content: "do groq" } }] }) : undefined),
    );
    expect(await gerarIA(criarEnv(), "p", true)).toBe("do groq");
  });

  it("os dois fora lançam ErroIA sem vazar chave", async () => {
    mockFetch(() => new Response("erro gk qk", { status: 500 }));
    const erro = await gerarIA(criarEnv(), "p", false).catch((e) => e);
    expect(erro).toBeInstanceOf(ErroIA);
    expect(String(erro.message)).not.toMatch(/gk|qk/);
  });

  it("sem chaves configuradas lança ErroIA", async () => {
    mockFetch();
    await expect(gerarIA(criarEnv({ GEMINI_API_KEY: undefined, GROQ_API_KEY: undefined }), "p", false))
      .rejects.toBeInstanceOf(ErroIA);
  });
});
