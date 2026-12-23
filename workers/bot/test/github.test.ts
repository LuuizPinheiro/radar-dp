import { afterEach, describe, expect, it, vi } from "vitest";
import { alterarPrazos, ErroGitHub, lerPrazos } from "../src/github";
import { criarEnv } from "./ajuda";

afterEach(() => vi.unstubAllGlobals());

const URL_ARQ = "https://api.github.com/repos/dono/repo/contents/data/prazos.yaml";
const b64 = (t: string) => Buffer.from(t, "utf-8").toString("base64");
const deB64 = (t: string) => Buffer.from(t, "base64").toString("utf-8");

type Chamada = { metodo: string; url: string; corpo?: any; headers: Record<string, string> };

/** GitHub falso: cada GET devolve o próximo conteúdo/sha; cada PUT devolve o próximo status. */
function github(conteudos: { texto: string; sha: string }[], statusPut: number[]) {
  const chamadas: Chamada[] = [];
  let g = 0;
  let p = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const metodo = init?.method ?? "GET";
    chamadas.push({ metodo, url, corpo: init?.body ? JSON.parse(String(init.body)) : undefined, headers: init?.headers as any });
    if (metodo === "GET") {
      const c = conteudos[Math.min(g++, conteudos.length - 1)];
      return Response.json({ content: b64(c.texto).replace(/(.{60})/g, "$1\n"), encoding: "base64", sha: c.sha });
    }
    const st = statusPut[Math.min(p++, statusPut.length - 1)];
    return st === 200 ? Response.json({ content: { sha: "novo" } }) : Response.json({ message: "conflito" }, { status: st });
  }));
  return chamadas;
}

describe("github", () => {
  it("github: lê o arquivo decodificando base64 com acentos", async () => {
    const chamadas = github([{ texto: "- id: ferias\n  obrigacao: \"Férias\"\n", sha: "s1" }], []);
    const r = await lerPrazos(criarEnv());
    expect(r).toEqual({ texto: "- id: ferias\n  obrigacao: \"Férias\"\n", sha: "s1" });
    expect(chamadas[0].url).toBe(`${URL_ARQ}?ref=main`);
    expect(chamadas[0].headers.authorization).toBe("Bearer ght");
    expect(chamadas[0].headers["user-agent"]).toBe("radar-dp-bot");
  });

  it("github: grava com sha, branch main e mensagem", async () => {
    const chamadas = github([{ texto: "a: 1\n", sha: "s1" }], [200]);
    await alterarPrazos(criarEnv(), "prazos: validar fgts-digital (via Telegram)", (t) => `${t}b: 2 é\n`);
    const put = chamadas.find((c) => c.metodo === "PUT")!;
    expect(put.url).toBe(URL_ARQ);
    expect(put.corpo.sha).toBe("s1");
    expect(put.corpo.branch).toBe("main");
    expect(put.corpo.message).toBe("prazos: validar fgts-digital (via Telegram)");
    expect(deB64(put.corpo.content)).toBe("a: 1\nb: 2 é\n");
  });

  it("github: conflito relê e reaplica uma vez", async () => {
    const chamadas = github([{ texto: "v1\n", sha: "s1" }, { texto: "v2\n", sha: "s2" }], [409, 200]);
    const alterar = vi.fn((t: string) => `${t}+\n`);
    await alterarPrazos(criarEnv(), "m", alterar);
    expect(alterar).toHaveBeenCalledTimes(2);
    const puts = chamadas.filter((c) => c.metodo === "PUT");
    expect(puts[1].corpo.sha).toBe("s2");
    expect(deB64(puts[1].corpo.content)).toBe("v2\n+\n");
  });

  it("github: dois conflitos lançam ErroGitHub", async () => {
    github([{ texto: "v\n", sha: "s" }], [409, 409]);
    await expect(alterarPrazos(criarEnv(), "m", (t) => t + "x")).rejects.toBeInstanceOf(ErroGitHub);
  });

  it("github: mensagem calculada depois da edição", async () => {
    const chamadas = github([{ texto: "v\n", sha: "s" }], [200]);
    let id = "";
    await alterarPrazos(criarEnv(), () => `criar ${id}`, (t) => { id = "x"; return t + "x"; });
    expect(chamadas.find((c) => c.metodo === "PUT")!.corpo.message).toBe("criar x");
  });

  it("github: prazo total de 20 s não começa outra tentativa", async () => {
    let agora = 0;
    vi.spyOn(Date, "now").mockImplementation(() => agora);
    const chamadas = github([{ texto: "v\n", sha: "s" }], [409, 200]);
    const lento = vi.mocked(fetch).getMockImplementation()!;
    vi.mocked(fetch).mockImplementation(async (...a: any[]) => { agora += 8_000; return lento(...(a as [any, any])); });
    await expect(alterarPrazos(criarEnv(), "m", (t) => t + "x")).rejects.toBeInstanceOf(ErroGitHub);
    expect(chamadas.length).toBe(2); // GET + PUT(409); a releitura passaria dos 20 s
    vi.restoreAllMocks();
  });

  it("github: limpa o que o terminal gruda no token", async () => {
    const chamadas = github([{ texto: "v", sha: "s" }], []);
    await lerPrazos(criarEnv({ GH_TOKEN: "\u001b[200~ght\u001b[201~\r" }));
    expect(chamadas[0].headers.authorization).toBe("Bearer ght");
  });

  it("github: sem GH_TOKEN lança sem chamar fetch", async () => {
    const chamadas = github([{ texto: "v\n", sha: "s" }], [200]);
    await expect(lerPrazos(criarEnv({ GH_TOKEN: undefined }))).rejects.toBeInstanceOf(ErroGitHub);
    await expect(alterarPrazos(criarEnv({ GH_TOKEN: "" }), "m", (t) => t)).rejects.toBeInstanceOf(ErroGitHub);
    expect(chamadas.length).toBe(0);
  });

  it("github: erro nunca contém o token", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("Bad credentials ght", { status: 401 })));
    const erro = await lerPrazos(criarEnv({ GH_TOKEN: "segredo-do-token" })).catch((e) => e);
    expect(erro).toBeInstanceOf(ErroGitHub);
    expect(String(erro.message)).not.toContain("segredo-do-token");
  });
});
