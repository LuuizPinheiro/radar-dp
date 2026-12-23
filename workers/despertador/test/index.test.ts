import { afterEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";

const env = { GH_REPO: "u/radar-dp", GH_TOKEN: "t" };
const ctx = { waitUntil: () => {} } as any;
const evento = { scheduledTime: Date.parse("2026-12-24T09:30:00Z") };

afterEach(() => vi.unstubAllGlobals());

/** GitHub falso: `boletim` responde a consulta; `disparo` responde o POST. */
function github(boletim: () => Response, disparo = 204) {
  const fn = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "POST" ? new Response(null, { status: disparo }) : boletim());
  vi.stubGlobal("fetch", fn);
  return { fn, posts: () => fn.mock.calls.filter((c) => c[1]?.method === "POST") };
}
const naoExiste = () => new Response("", { status: 404 });

describe("despertador", () => {
  it("dispara o workflow com ref main", async () => {
    const g = github(naoExiste);
    await worker.scheduled(evento, env, ctx);
    expect(g.fn.mock.calls[0][0]).toBe("https://api.github.com/repos/u/radar-dp/contents/data/boletins/2026-12-24.json?ref=main");
    const [url, init] = g.posts()[0];
    expect(url).toBe("https://api.github.com/repos/u/radar-dp/actions/workflows/boletim.yml/dispatches");
    expect(init!.body).toBe(JSON.stringify({ ref: "main" }));
    const headers = init!.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer t");
    expect(headers["User-Agent"]).toBe("radar-dp-despertador");
  });

  it("não dispara se o boletim do dia já foi enviado", async () => {
    const g = github(() => Response.json({ enviado_telegram: true, enviado_email: true }));
    await worker.scheduled(evento, env, ctx);
    expect(g.posts()).toHaveLength(0);
  });

  it("dispara se falta um canal ou se a consulta falha", async () => {
    let g = github(() => Response.json({ enviado_telegram: true, enviado_email: false }));
    await worker.scheduled(evento, env, ctx);
    expect(g.posts()).toHaveLength(1);
    g = github(() => { throw new Error("rede"); });
    await worker.scheduled(evento, env, ctx);
    expect(g.posts()).toHaveLength(1);
  });

  it("limpa o que o terminal gruda no token ao colar", async () => {
    const g = github(naoExiste);
    await worker.scheduled(evento, { ...env, GH_TOKEN: "\u001b[200~github_pat_A1\u001b[201~\r\n" }, ctx);
    expect((g.posts()[0][1]!.headers as Record<string, string>).Authorization).toBe("Bearer github_pat_A1");
  });

  it("falha se GitHub não responder 204", async () => {
    github(naoExiste, 401);
    await expect(worker.scheduled(evento, env, ctx)).rejects.toThrow("401");
  });
});
