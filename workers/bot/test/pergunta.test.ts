import { afterEach, describe, expect, it, vi } from "vitest";
import { hojeSaoPaulo } from "../src/comandos";
import { guardarTroca } from "../src/memoria";
import { dominioOficial } from "../src/noticias";
import { renderizar, type Fonte } from "../src/pergunta";
import { hashChat } from "../src/seguranca";
import { RODAPE } from "../src/tipos";
import { CHAT, criarEnv, mockFetch, requisicao, rodar } from "./ajuda";
import { SQL_TRECHOS } from "./d1";

afterEach(() => vi.unstubAllGlobals());

const GEMINI = "https://generativelanguage.googleapis.com/";
const gemini = (texto: string) => Response.json({ candidates: [{ content: { parts: [{ text: texto }] } }] });

/** Rota da IA: o prompt de planejamento começa com "PLANEJAR"; o de resposta, com "RESPONDER". */
function ia(plano: object, resposta: object, prompts: string[] = []) {
  return (url: string, init?: RequestInit) => {
    if (!url.startsWith(GEMINI)) return undefined;
    const prompt: string = JSON.parse(String(init?.body)).contents[0].parts[0].text;
    prompts.push(prompt);
    return gemini(JSON.stringify(prompt.startsWith("PLANEJAR") ? plano : resposta));
  };
}

const chamadasIA = (outras: string[]) => outras.filter((u) => u.startsWith(GEMINI)).length;
const ultima = (textos: string[]) => textos[textos.length - 1];

function boletins(link: string) {
  return (url: string) =>
    url.endsWith("api/boletins.json")
      ? Response.json({
          gerado_em: "x",
          boletins: [{
            data: hojeSaoPaulo(),
            avisos: [],
            prazos: [],
            itens: [{ titulo: "FGTS Digital muda prazo de recolhimento", orgao: "MTE", fonte: "gov.br",
              link, resumo: "Novo prazo do FGTS Digital.", na_pratica: "" }],
          }],
        })
      : undefined;
}

describe("perguntas", () => {
  it("pergunta: responde citando artigo com link e data do texto", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const { textos, enviadas } = mockFetch(ia(
      { tipo: "lei", termos: ["férias", "faltas"] },
      { resposta: "Quem faltou até 5 vezes tem 30 dias de férias [1].", citacoes: [1], sem_base: false },
    ));
    await rodar(requisicao("o que diz o art. 130 da CLT?"), env);
    const t = ultima(textos());
    expect(enviadas[0].metodo).toBe("sendChatAction");
    expect(t).toContain("30 dias de férias [1]");
    expect(t).toContain('[1] <a href="https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452">CLT — Art. 130</a> · texto de 13/10/2026');
    expect(t).toContain(RODAPE);
  });

  it("renderiza: descarta citação fora do intervalo e remove URLs", () => {
    const fontes: Fonte[] = [
      { n: 1, titulo: "CLT — Art. 130", link: "https://normas.leg.br/a", data: "2026-10-13", texto: "..." },
      { n: 2, titulo: "CLT — Art. 487", link: "https://normas.leg.br/b", data: "2026-10-13", texto: "..." },
    ];
    const t = renderizar(
      { resposta: "Veja https://golpe.exemplo.com/x aqui [1] e [5] <b>", citacoes: [1, 5], sem_base: false },
      fontes,
      "lei",
    );
    expect(t).not.toContain("golpe.exemplo.com");
    expect(t).toContain("&lt;b&gt;");
    expect(t).toContain('[1] <a href="https://normas.leg.br/a">');
    expect(t).not.toContain("[5] <a");
    expect(t).not.toContain("normas.leg.br/b");
    expect(t).toContain(RODAPE);
  });

  it('pergunta: sem trechos responde "Não encontrei base" sem chamar a IA de resposta', async () => {
    const env = criarEnv(); // sem tabela trechos
    const { textos, outras } = mockFetch(ia({ tipo: "lei", termos: ["férias"] }, { resposta: "inventado", citacoes: [1] }));
    await rodar(requisicao("quantos dias de férias?"), env);
    const t = ultima(textos());
    expect(t).toContain("Não encontrei base nas normas indexadas para responder com segurança.");
    expect(t).toContain('<a href="https://www.planalto.gov.br/">Planalto</a>');
    expect(t).not.toContain("inventado");
    expect(chamadasIA(outras)).toBe(1); // só o planejamento
  });

  it("pergunta: notícia confirmada usa link oficial do boletim", async () => {
    const env = criarEnv();
    const link = "https://www.gov.br/trabalho/pt-br/noticias/fgts";
    const prompts: string[] = [];
    const { textos, outras } = mockFetch(
      ia({ tipo: "noticia", termos: ["FGTS Digital", "prazo"] },
        { resposta: "O prazo do FGTS Digital mudou [1].", citacoes: [1], sem_base: false }, prompts),
      boletins(link),
      (url) => (url === link ? new Response("<html><script>alert(1)</script><p>Prazo   do FGTS passa ao dia 20</p></html>", { headers: { "content-type": "text/html; charset=utf-8" } }) : undefined),
    );
    await rodar(requisicao("é verdade que o prazo do FGTS Digital mudou?"), env);
    const t = ultima(textos());
    expect(outras).toContain(link);
    expect(t).toContain(`[1] <a href="${link}">FGTS Digital muda prazo de recolhimento</a>`);
    const resposta = prompts.find((p) => p.startsWith("RESPONDER"))!;
    expect(resposta).toContain("Prazo do FGTS passa ao dia 20");
    expect(resposta).not.toContain("alert(1)");
  });

  it("pergunta: notícia sem fonte oficial diz que não confirmou", async () => {
    const env = criarEnv();
    const link = "https://blog.exemplo.com/fgts";
    const { textos, outras } = mockFetch(
      ia({ tipo: "noticia", termos: ["FGTS Digital"] }, { resposta: "boato confirmado", citacoes: [1], sem_base: false }),
      boletins(link),
    );
    await rodar(requisicao("o FGTS Digital mudou?"), env);
    const t = ultima(textos());
    expect(t).toContain("Não consegui confirmar essa notícia em fonte oficial.");
    expect(t).not.toContain("boato");
    expect(outras).not.toContain(link);
  });

  it("dominioOficial: aceita gov.br e subdomínios, recusa gov.br.exemplo.com e http", () => {
    expect(dominioOficial("https://www.gov.br/x")).toBe(true);
    expect(dominioOficial("https://gov.br/")).toBe(true);
    expect(dominioOficial("https://www.in.gov.br/web/dou")).toBe(true);
    expect(dominioOficial("https://normas.leg.br/?urn=1")).toBe(true);
    expect(dominioOficial("https://portal.stf.jus.br/")).toBe(true);
    expect(dominioOficial("https://www.tst.jus.br/")).toBe(true);
    expect(dominioOficial("https://gov.br.exemplo.com/")).toBe(false);
    expect(dominioOficial("https://exemplogov.br/")).toBe(false);
    expect(dominioOficial("http://www.gov.br/")).toBe(false);
    expect(dominioOficial("não é url")).toBe(false);
  });

  it("pergunta: IA fora responde aviso", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const { textos } = mockFetch(() => new Response("erro", { status: 500 }));
    await rodar(requisicao("quantos dias de férias?"), env);
    expect(ultima(textos())).toContain("😕 A IA está indisponível agora.");
  });

  it("pergunta: usa as 3 últimas trocas no prompt", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    const chat = await hashChat(CHAT);
    for (let i = 1; i <= 4; i++) await guardarTroca(env.DB, chat, `pergunta antiga ${i}`, `resposta ${i}`, i);
    const prompts: string[] = [];
    mockFetch(ia({ tipo: "lei", termos: ["aviso prévio"] },
      { resposta: "São 30 dias [1].", citacoes: [1], sem_base: false }, prompts));
    await rodar(requisicao("e o art 487?"), env);
    const resposta = prompts.find((p) => p.startsWith("RESPONDER"))!;
    expect(resposta).toContain("pergunta antiga 4");
    expect(resposta).toContain("pergunta antiga 2");
    expect(resposta).not.toContain("pergunta antiga 1");
    const { results } = await env.DB.prepare("SELECT pergunta FROM conversas WHERE chat = ?").bind(chat).all();
    expect(results.map((r: any) => r.pergunta)).toContain("e o art 487?");
  });
});
