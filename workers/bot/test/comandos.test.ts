import { afterEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { cmdHoje, cmdPrazos } from "../src/comandos";
import { criarEnv, ctx, mockFetch, requisicao } from "./ajuda";

afterEach(() => vi.unstubAllGlobals());

const BOLETINS = {
  gerado_em: "2026-12-07",
  boletins: [
    {
      data: "2026-12-07",
      itens: [
        { titulo: "Portaria <MTE> nº 1", orgao: "MTE", fonte: "DOU", link: "https://www.in.gov.br/x?a=1&b=2",
          resumo: "Muda o eSocial.", na_pratica: "Atualizar o leiaute." },
      ],
      avisos: [],
      prazos: [{ obrigacao: "FGTS Digital", vencimento: "2026-12-18", limite_pratico: "2026-12-18", dias_uteis: 3,
                 base_legal: "Lei 8.036/1990", link: "https://gov.br/fgts" }],
    },
  ],
};

const PRAZOS = {
  gerado_em: "2026-12-07",
  proximos: [{ data: "2026-12-18", obrigacao: "FGTS Digital", base_legal: "Lei 8.036/1990", link: "https://gov.br/fgts" }],
  em_revisao: 8,
};

const site = (dados: Record<string, unknown>) => (url: string) => {
  for (const [caminho, corpo] of Object.entries(dados)) {
    if (url === `https://site.test/radar-dp/${caminho}`) return Response.json(corpo);
  }
  return undefined;
};

describe("/hoje", () => {
  it("mostra itens com link e prazos do dia", async () => {
    mockFetch(site({ "api/boletins.json": BOLETINS }));
    const t = await cmdHoje(criarEnv(), "2026-12-07");
    expect(t).toContain("07/12");
    expect(t).toContain('<a href="https://www.in.gov.br/x?a=1&amp;b=2">');
    expect(t).toContain("Atualizar o leiaute.");
    expect(t).toContain("FGTS Digital");
    expect(t).not.toContain("Último boletim");
  });

  it("escapa HTML do título", async () => {
    mockFetch(site({ "api/boletins.json": BOLETINS }));
    expect(await cmdHoje(criarEnv(), "2026-12-07")).toContain("Portaria &lt;MTE&gt; nº 1");
  });

  it("avisa quando é boletim antigo", async () => {
    mockFetch(site({ "api/boletins.json": BOLETINS }));
    expect(await cmdHoje(criarEnv(), "2026-12-09")).toContain("Último boletim (07/12)");
  });

  it("boletim sem itens diz que não há novidades", async () => {
    const vazio = { gerado_em: "x", boletins: [{ data: "2026-12-07", itens: [], avisos: ["Fonte DOU indisponível hoje."], prazos: [] }] };
    mockFetch(site({ "api/boletins.json": vazio }));
    const t = await cmdHoje(criarEnv(), "2026-12-07");
    expect(t).toContain("Sem novidades relevantes");
    expect(t).toContain("Fonte DOU indisponível hoje.");
  });

  it("site fora responde aviso com link", async () => {
    mockFetch(() => new Response("erro", { status: 500 }));
    const t = await cmdHoje(criarEnv(), "2026-12-07");
    expect(t).toContain("Não consegui abrir o boletim agora");
    expect(t).toContain("https://site.test/radar-dp/");
  });
});

describe("/prazos", () => {
  it("lista e avisa regras em revisão", async () => {
    mockFetch(site({ "api/prazos.json": PRAZOS }));
    const t = await cmdPrazos(criarEnv());
    expect(t).toContain("• 18/12 — FGTS Digital");
    expect(t).toContain('<a href="https://gov.br/fgts">Lei 8.036/1990</a>');
    expect(t).toContain("8 regra(s) aguardando validação");
    expect(t).toContain("https://site.test/radar-dp/prazos-em-revisao/");
  });

  it("sem prazos validados", async () => {
    mockFetch(site({ "api/prazos.json": { gerado_em: "x", proximos: [], em_revisao: 0 } }));
    const t = await cmdPrazos(criarEnv());
    expect(t).toContain("Nenhum prazo validado nos próximos 60 dias.");
    expect(t).not.toContain("aguardando validação");
  });

  it("site fora responde aviso", async () => {
    mockFetch(() => new Response("erro", { status: 503 }));
    expect(await cmdPrazos(criarEnv())).toContain("Não consegui abrir o calendário agora");
  });
});

describe("roteamento", () => {
  it("/hoje e /prazos pelo webhook", async () => {
    const { textos } = mockFetch(site({ "api/boletins.json": BOLETINS, "api/prazos.json": PRAZOS }));
    const env = criarEnv();
    await worker.fetch(requisicao("/hoje"), env, ctx);
    await worker.fetch(requisicao("/prazos"), env, ctx);
    expect(textos()[0]).toContain("Portaria");
    expect(textos()[1]).toContain("FGTS Digital");
  });
});
