import { afterEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";

const env = { GH_REPO: "u/radar-dp", GH_TOKEN: "t" };
const ctx = { waitUntil: () => {} } as any;

afterEach(() => vi.unstubAllGlobals());

describe("despertador", () => {
  it("dispara o workflow com ref main", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    await worker.scheduled({} as any, env, ctx);
    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.github.com/repos/u/radar-dp/actions/workflows/boletim.yml/dispatches",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ ref: "main" }) }),
    );
    const headers = fetchMock.mock.calls[0][1].headers;
    expect(headers.Authorization).toBe("Bearer t");
    expect(headers["User-Agent"]).toBe("radar-dp-despertador");
  });

  it("falha se GitHub não responder 204", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("bad", { status: 401 })));
    await expect(worker.scheduled({} as any, env, ctx)).rejects.toThrow("401");
  });
});
