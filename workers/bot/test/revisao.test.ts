// Achados da revisão final da fase 3.
import { afterEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { cmdHoje } from "../src/comandos";
import { lerPaginaOficial } from "../src/noticias";
import { renderizar, type Fonte } from "../src/pergunta";
import { enviar } from "../src/telegram";
import { CHAT, criarEnv, mockFetch, requisicao, rodar } from "./ajuda";
import { SQL_TRECHOS } from "./d1";

afterEach(() => vi.unstubAllGlobals());

const GEMINI = "https://generativelanguage.googleapis.com/";
const GROQ = "https://api.groq.com/";
const gemini = (t: string) => Response.json({ candidates: [{ content: { parts: [{ text: t }] } }] });
const groq = (t: string) => Response.json({ choices: [{ message: { content: t } }] });
const prompt = (init?: RequestInit) => {
  const b = JSON.parse(String(init?.body));
  return (b.contents?.[0].parts[0].text ?? b.messages[0].content) as string;
};
const ultima = (t: string[]) => t[t.length - 1];

const fontes: Fonte[] = [
  { n: 1, titulo: "CLT — Art. 130", link: "https://normas.leg.br/a", data: "2026-10-13", texto: "..." },
  { n: 2, titulo: "CLT — Art. 487", link: "https://normas.leg.br/b", data: "2026-10-13", texto: "..." },
];

describe("revisão: citações", () => {
  it("renderiza: marcador inválido some do texto", () => {
    const t = renderizar({ resposta: "São 30 dias [1] e [5].", citacoes: [1, 5], sem_base: false }, fontes, "lei");
    expect(t).not.toContain("[5]");
    expect(t).toContain("São 30 dias [1]");
  });

  it("renderiza: fonte citada no texto entra na lista mesmo fora de citacoes", () => {
    const t = renderizar({ resposta: "Aviso prévio de 30 dias [2].", citacoes: [1], sem_base: false }, fontes, "lei");
    expect(t).toContain('[2] <a href="https://normas.leg.br/b">');
    expect(t).not.toContain('[1] <a href="https://normas.leg.br/a">');
  });

  it("renderiza: sem marcador válido no texto vira sem base", () => {
    const t = renderizar({ resposta: "São 30 dias [9].", citacoes: [1], sem_base: false }, fontes, "lei");
    expect(t).toContain("Não encontrei base");
  });

  it("renderiza: remove domínios soltos, t.me e @usuário, mas mantém números de lei e valores", () => {
    const t = renderizar({
      resposta: "Veja www.golpe.com e golpe.com.br/x, HTTPS://A.B/c, t.me/canal, fale com @golpista. Lei 8.036/1990, R$ 1.412,00, art. 7º [1].",
      citacoes: [1], sem_base: false,
    }, fontes, "lei");
    for (const ruim of ["golpe", "A.B", "t.me", "@golpista"]) expect(t).not.toContain(ruim);
    expect(t).toContain("Lei 8.036/1990");
    expect(t).toContain("R$ 1.412,00");
  });
});

describe("revisão: robustez", () => {
  it("prompt de resposta leva o trecho inteiro (até 4.000 caracteres)", async () => {
    const longo = `Art. 999. ${"x".repeat(3400)} MARCADOR_FINAL`;
    const env = criarEnv({}, `${SQL_TRECHOS}\nINSERT INTO trechos VALUES ('CLT','CLT','Art. 999','${longo}','https://normas.leg.br/c','2026-10-13');`);
    const prompts: string[] = [];
    mockFetch((url, init) => {
      if (!url.startsWith(GEMINI)) return undefined;
      const p = prompt(init);
      prompts.push(p);
      return gemini(JSON.stringify(p.startsWith("PLANEJAR") ? { tipo: "lei", termos: ["x"] } : { resposta: "ok [1]", citacoes: [1] }));
    });
    await rodar(requisicao("o que diz o art. 999 da CLT?"), env);
    expect(prompts.find((p) => p.startsWith("RESPONDER"))).toContain("MARCADOR_FINAL");
  });

  it("Gemini que falhou não é tentado de novo na mesma pergunta", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    let chamadasGemini = 0;
    const { textos } = mockFetch((url, init) => {
      if (url.startsWith(GEMINI)) {
        chamadasGemini++;
        return new Response("fora", { status: 503 });
      }
      if (!url.startsWith(GROQ)) return undefined;
      const p = prompt(init);
      return groq(JSON.stringify(p.startsWith("PLANEJAR") ? { tipo: "lei", termos: ["férias"] } : { resposta: "30 dias [1].", citacoes: [1] }));
    });
    await rodar(requisicao("o que diz o art. 130 da CLT?"), env);
    expect(chamadasGemini).toBe(1);
    expect(ultima(textos())).toContain("30 dias [1]");
  });

  it("webhook responde na hora e faz a pergunta em segundo plano", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    mockFetch(() => new Promise<Response>(() => {})); // IA que nunca responde
    const espera: Promise<unknown>[] = [];
    const ctx = { waitUntil: (p: Promise<unknown>) => espera.push(p), passThroughOnException: () => {} } as unknown as ExecutionContext;
    const r = await worker.fetch(requisicao("quantos dias de férias?"), env, ctx);
    expect(r.status).toBe(200);
    expect(espera.length).toBe(1);
  });

  it("falha ao gravar a conversa não impede a resposta", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    await env.DB.prepare("DROP TABLE conversas").run();
    const { textos } = mockFetch((url, init) =>
      url.startsWith(GEMINI)
        ? gemini(JSON.stringify(prompt(init).startsWith("PLANEJAR") ? { tipo: "lei", termos: ["férias"] } : { resposta: "30 dias [1].", citacoes: [1] }))
        : undefined);
    await rodar(requisicao("o que diz o art. 130 da CLT?"), env);
    expect(ultima(textos())).toContain("30 dias [1]");
  });

  it("/hoje aguenta boletim sem itens no JSON", async () => {
    const env = criarEnv();
    mockFetch((url) => (url.endsWith("api/boletins.json") ? Response.json({ gerado_em: "x", boletins: [{ data: "2026-12-07" }] }) : undefined));
    expect(await cmdHoje(env, "2026-12-07")).toContain("Sem novidades relevantes nesse dia.");
  });

  it("enviar: se o Telegram recusar o HTML, reenvia como texto puro", async () => {
    const env = criarEnv();
    const corpos: any[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_u: string, init?: RequestInit) => {
      const c = JSON.parse(String(init?.body));
      corpos.push(c);
      return c.parse_mode ? new Response("Bad Request: can't parse entities", { status: 400 }) : Response.json({ ok: true });
    }));
    await enviar(env, CHAT, 'Veja <a href="https://normas.leg.br/a">CLT &amp; CF</a>');
    expect(corpos.length).toBe(2);
    expect(corpos[1].parse_mode).toBeUndefined();
    expect(corpos[1].text).toBe("Veja CLT & CF");
  });

  it("erro geral ao tratar mensagem gera aviso curto", async () => {
    const env = criarEnv();
    const { textos } = mockFetch((url) => (url.endsWith("api/prazos.json") ? Response.json({ gerado_em: "x" }) : undefined));
    await rodar(requisicao("/prazos"), env);
    expect(ultima(textos())).toMatch(/Nenhum prazo validado|Tive um erro/);
  });
});

describe("revisão: página oficial", () => {
  it("ignora PDF e outros tipos que não são HTML", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("%PDF-1.7 conteúdo", { headers: { "content-type": "application/pdf" } })));
    expect(await lerPaginaOficial("https://www.gov.br/doc.pdf")).toBe("");
  });

  it("lê só o começo de páginas enormes", async () => {
    let lidos = 0;
    const pedaco = new TextEncoder().encode("<div>abc</div>".repeat(1000)); // 14 KB
    const corpo = new ReadableStream<Uint8Array>({
      start(c) { c.enqueue(new TextEncoder().encode("<p>INICIO</p>")); },
      pull(c) {
        lidos += pedaco.length;
        if (lidos > 2_000_000) c.close(); else c.enqueue(pedaco);
      },
    });
    vi.stubGlobal("fetch", vi.fn(async () => new Response(corpo, { headers: { "content-type": "text/html; charset=utf-8" } })));
    const t = await lerPaginaOficial("https://www.gov.br/x");
    expect(t.startsWith("INICIO")).toBe(true);
    expect(t.length).toBeLessThanOrEqual(6000);
    expect(lidos).toBeLessThan(400_000);
  });
});

describe("chats autorizados", () => {
  it("aceita IDs com caracteres invisíveis, aspas ou espaços colados junto", async () => {
    const { autorizado } = await import("../src/seguranca");
    const env = criarEnv({ TELEGRAM_CHAT_IDS: '\u001b[200~"4242"\u001b[201~\r\n' });
    expect(autorizado(4242, env)).toBe(true);
    expect(autorizado(424, env)).toBe(false);
    expect(autorizado(-100, criarEnv({ TELEGRAM_CHAT_IDS: " 7 ; -100 " }))).toBe(true);
  });
});

describe("formato da resposta", () => {
  it("resposta de lei tem resumo prático e onde ler a lei completa", () => {
    const t = renderizar({ resposta: "São 24 dias.\n• De 6 a 14 faltas: 24 dias [1].", citacoes: [1], sem_base: false }, fontes, "lei");
    expect(t.startsWith("📌 <b>Resumo prático</b>\n")).toBe(true);
    expect(t).toContain("• De 6 a 14 faltas: 24 dias [1].");
    expect(t).toContain("📚 <b>Onde ler a lei completa</b>");
  });

  it("resposta de notícia lista as fontes oficiais", () => {
    const fn: Fonte[] = [{ n: 1, titulo: "FGTS", link: "https://www.gov.br/x", data: "2026-12-07", texto: "", noticia: true }];
    const t = renderizar({ resposta: "Mudou [1].", citacoes: [1], sem_base: false }, fn, "noticia");
    expect(t).toContain("📚 <b>Fonte oficial</b>");
  });

  it("prompt pede resumo prático em tópicos", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const prompts: string[] = [];
    mockFetch((url, init) => {
      if (!url.startsWith(GEMINI)) return undefined;
      const p = prompt(init);
      prompts.push(p);
      return gemini(JSON.stringify(p.startsWith("PLANEJAR") ? { tipo: "lei", termos: ["férias"] } : { resposta: "ok [1]", citacoes: [1] }));
    });
    await rodar(requisicao("o que diz o art. 130 da CLT?"), env);
    const r = prompts.find((p) => p.startsWith("RESPONDER"))!;
    expect(r).toContain("resumo prático");
    expect(r).toContain("• ");
  });
});
