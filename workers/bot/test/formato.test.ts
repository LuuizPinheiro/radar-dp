// Formato das respostas: layout montado pelo código, IA só preenche os campos.
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderizar, type Fonte } from "../src/pergunta";
import { hashChat } from "../src/seguranca";
import { RODAPE } from "../src/tipos";
import { CHAT, criarEnv, mockFetch, requisicao, rodar } from "./ajuda";
import { SQL_TRECHOS } from "./d1";

afterEach(() => vi.unstubAllGlobals());

const GEMINI = "https://generativelanguage.googleapis.com/";
const gemini = (t: string) => Response.json({ candidates: [{ content: { parts: [{ text: t }] } }] });
const promptDe = (init?: RequestInit) => JSON.parse(String(init?.body)).contents[0].parts[0].text as string;

const fontes: Fonte[] = [
  { n: 1, titulo: "CLT — Art. 130", link: "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm#art130", data: "2026-10-13", texto: "..." },
  { n: 2, titulo: "TST — Súmula nº 81", link: "https://www.tst.jus.br/livro.pdf", data: "2026-10-15", texto: "..." },
];

const completa = {
  resposta_direta: "Quem faltou 10 vezes sem justificativa tem direito a 24 dias corridos de férias [1].",
  pontos: ["Até 5 faltas: 30 dias [1].", "De 6 a 14 faltas: 24 dias [1]."],
  exemplo: "Período aquisitivo com 10 faltas injustificadas → 24 dias de férias.",
  atencao: "Faltas justificadas por lei não contam [1].",
  proximo_passo: "Confira no ponto as faltas do período aquisitivo antes de lançar as férias.",
  citacoes: [1],
  sem_base: false,
};

describe("formato da resposta estruturada", () => {
  it("monta resposta direta em negrito e seções na ordem", () => {
    const t = renderizar(completa, fontes, "lei");
    expect(t.startsWith("✅ <b>Quem faltou 10 vezes sem justificativa tem direito a 24 dias corridos de férias [1].</b>")).toBe(true);
    const ordem = ["📋 <b>Como funciona</b>", "• Até 5 faltas: 30 dias [1].", "🧮 <b>Exemplo</b>", "⚠️ <b>Atenção</b>",
      "👉 <b>Próximo passo</b>", "📚 <b>Onde ler a lei completa</b>", `<i>${RODAPE}</i>`];
    let pos = 0;
    for (const trecho of ordem) {
      const i = t.indexOf(trecho, pos);
      expect(i, trecho).toBeGreaterThanOrEqual(pos);
      pos = i;
    }
    expect(t).toContain('[1] <a href="https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm#art130">CLT — Art. 130</a> · texto de 13/10/2026');
  });

  it("sem marcadores no texto, usa a lista de citações da IA", () => {
    const t = renderizar({ resposta_direta: "São 24 dias de férias.", pontos: ["De 6 a 14 faltas: 24 dias."], citacoes: [1, 9], sem_base: false }, fontes, "lei");
    expect(t).toContain("✅ <b>São 24 dias de férias.</b>");
    expect(t).toContain('[1] <a href="https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm#art130">');
    expect(t).not.toContain("[9]");
  });

  it("omite seções vazias", () => {
    const t = renderizar({ resposta_direta: "São 30 dias [1].", pontos: [], citacoes: [1], sem_base: false }, fontes, "lei");
    expect(t).not.toContain("Como funciona");
    expect(t).not.toContain("Exemplo");
    expect(t).not.toContain("Próximo passo");
  });

  it("remove títulos, lista de fontes e rodapé que a IA copiou para o texto", () => {
    const t = renderizar({
      resposta: "📌 Resumo prático\n📌 Resumo prático\nAs faltas reduzem as férias [2].\n• Regra geral [2].\n\n📚 Onde ler a lei completa\n[1] TST — Súmula nº 81 (2026-10-15)\n\nInformativo, não substitui a publicação oficial nem orientação jurídica.",
      citacoes: [2], sem_base: false,
    }, fontes, "lei");
    expect(t).not.toContain("Resumo prático");
    expect(t.match(/Onde ler a lei completa/g)?.length).toBe(1);
    expect(t.match(/Informativo, não substitui/g)?.length).toBe(1);
    expect(t).not.toContain("(2026-10-15)");
    expect(t).toContain("✅ <b>As faltas reduzem as férias [2].</b>");
    expect(t).toContain("• Regra geral [2].");
  });
});

describe("pedido à IA e memória", () => {
  function ia(prompts: string[]) {
    return (url: string, init?: RequestInit) => {
      if (!url.startsWith(GEMINI)) return undefined;
      const p = promptDe(init);
      prompts.push(p);
      return gemini(JSON.stringify(p.startsWith("PLANEJAR") ? { tipo: "lei", termos: ["férias", "faltas"] } : completa));
    };
  }

  it("prompt pede resposta proativa em campos", async () => {
    const prompts: string[] = [];
    mockFetch(ia(prompts));
    await rodar(requisicao("quantos dias de férias tem quem faltou 10 vezes?"), criarEnv({}, SQL_TRECHOS));
    const r = prompts.find((p) => p.startsWith("RESPONDER"))!;
    for (const campo of ["resposta_direta", "pontos", "exemplo", "atencao", "proximo_passo"]) expect(r).toContain(campo);
    expect(r).toMatch(/número|prazo|valor/);
    const plano = prompts.find((p) => p.startsWith("PLANEJAR"))!;
    expect(plano).toContain("faltas");
  });

  it("memória guarda só o conteúdo, sem títulos nem fontes", async () => {
    const env = criarEnv({}, SQL_TRECHOS);
    mockFetch(ia([]));
    await rodar(requisicao("quantos dias de férias tem quem faltou 10 vezes?"), env);
    const { results } = await env.DB.prepare("SELECT resposta FROM conversas WHERE chat = ?").bind(await hashChat(CHAT)).all();
    const salva = String((results[0] as any).resposta);
    expect(salva).toContain("24 dias corridos");
    expect(salva).not.toContain("Onde ler");
    expect(salva).not.toContain("Informativo");
    expect(salva).not.toContain("✅");
  });
});
