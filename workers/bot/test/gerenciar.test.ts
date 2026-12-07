import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CANCELADO, ERRO_GITHUB, EXPIRADO, SALVO } from "../src/gerenciar";
import { lerRegras } from "../src/prazos/arquivo";
import { AVISO_DADOS } from "../src/seguranca";
import type { Env } from "../src/tipos";
import { SQL_TRECHOS } from "./d1";
import { CHAT, criarEnv, mockFetch, requisicao, requisicaoBotao, rodar } from "./ajuda";

afterEach(() => vi.unstubAllGlobals());

const ENTRADA = readFileSync("test/fixtures/prazos-entrada.yaml", "utf-8").replace(/\r\n/g, "\n");
const FERIADOS: string[] = JSON.parse(readFileSync("../../tests/fixtures/vencimentos.json", "utf-8")).feriados;
const b64 = (t: string) => Buffer.from(t, "utf-8").toString("base64");
const deB64 = (t: string) => Buffer.from(t, "base64").toString("utf-8");

/** GitHub e site falsos; o arquivo muda a cada PUT. */
function cenario(opcoes: { feriados?: boolean } = {}) {
  let atual = ENTRADA;
  let versao = 1;
  const puts: { message: string; texto: string }[] = [];
  const m = mockFetch(async (url, init) => {
    if (url.startsWith("https://api.github.com/repos/dono/repo/contents/data/prazos.yaml")) {
      if ((init?.method ?? "GET") === "GET") return Response.json({ content: b64(atual), sha: `s${versao}` });
      const corpo = JSON.parse(String(init!.body));
      atual = deB64(corpo.content);
      versao++;
      puts.push({ message: corpo.message, texto: atual });
      return Response.json({ content: { sha: `s${versao}` } });
    }
    if (url.endsWith("api/feriados.json")) {
      return opcoes.feriados === false ? new Response("", { status: 404 }) : Response.json({ gerado_em: "2026-12-07", nacionais: FERIADOS });
    }
    return undefined;
  });
  const mensagens = () => m.enviadas.filter((e) => e.metodo === "sendMessage").map((e) => e.corpo);
  const ultima = () => mensagens().at(-1)!.text as string;
  return { ...m, puts, mensagens, ultima };
}
type Cenario = ReturnType<typeof cenario>;

const digitar = (env: Env, texto: string) => rodar(requisicao(texto), env);

/** Toca no botão (da mensagem mais recente que tem botões) cujo rótulo contém `rotulo`. */
async function tocar(c: Cenario, env: Env, rotulo: string) {
  const comBotoes = c.mensagens().filter((m) => m.reply_markup).at(-1);
  const botoes = (comBotoes?.reply_markup.inline_keyboard ?? []).flat() as { text: string; callback_data: string }[];
  const b = botoes.find((x) => x.text.includes(rotulo));
  if (!b) throw new Error(`botão "${rotulo}" não encontrado em: ${botoes.map((x) => x.text).join(" | ")}`);
  return rodar(requisicaoBotao(b.callback_data), env);
}

const regra = (texto: string, id: string) => lerRegras(texto).find((r) => r.id === id);

describe("gerenciar", () => {
  it("gerenciar: menu mostra a contagem de pendentes", async () => {
    const c = cenario();
    await digitar(criarEnv(), "/gerenciar");
    const botoes = c.mensagens().at(-1)!.reply_markup.inline_keyboard.flat().map((b: any) => b.text);
    expect(botoes).toContain("✅ Validar pendentes (9)");
    expect(botoes).toEqual(expect.arrayContaining(["➕ Novo prazo", "✏️ Corrigir", "🗑️ Remover"]));
  });

  it("gerenciar: validar com observação pergunta e grava", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Validar pendentes");
    expect(c.ultima()).toContain("eSocial: eventos periódicos");
    expect(c.ultima()).toMatch(/\d\d\/\d\d\/\d{4} · \d\d\/\d\d\/\d{4} · \d\d\/\d\d\/\d{4}/);
    await tocar(c, env, "Está certo");
    expect(c.ultima()).toContain("A observação ainda vale?");
    expect(c.puts).toHaveLength(0);
    await tocar(c, env, "Apagar");
    expect(c.puts).toHaveLength(1);
    expect(c.puts[0].message).toBe("prazos: validar esocial-periodicos (via Telegram)");
    const r = regra(c.puts[0].texto, "esocial-periodicos")!;
    expect(r.validado).toBe(true);
    expect(r.observacao).toBeUndefined();
    expect(regra(c.puts[0].texto, "fgts-digital")!.observacao).toBeDefined();
    expect(c.ultima()).toContain("FGTS Digital");
  });

  it("gerenciar: pular e terminar a lista de pendentes", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Validar pendentes");
    for (let i = 0; i < 9; i++) await tocar(c, env, "Pular");
    expect(c.ultima()).toContain("Pronto!");
    expect(c.puts).toHaveLength(0);
  });

  it("gerenciar: novo prazo passo a passo grava regra validada", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    expect(c.ultima()).toContain("Qual é a obrigação?");
    await digitar(env, "Vale-transporte: entrega");
    await tocar(c, env, "Empregador");
    await tocar(c, env, "Nº dia útil");
    await digitar(env, "5");
    expect(c.ultima()).toContain("Sábado conta como dia útil?");
    await tocar(c, env, "Sim");
    await digitar(env, "Lei 7.418/1985, art. 4º");
    await digitar(env, "https://www.planalto.gov.br/ccivil_03/leis/l7418.htm");
    await tocar(c, env, "Pular");
    expect(c.ultima()).toContain("Vale-transporte: entrega");
    expect(c.ultima()).toContain("5º dia útil do mês (sábado conta)");
    expect(c.ultima()).toMatch(/\d\d\/\d\d\/\d{4} · \d\d\/\d\d\/\d{4} · \d\d\/\d\d\/\d{4}/);
    expect(c.puts).toHaveLength(0);
    await tocar(c, env, "Salvar");
    expect(c.puts).toHaveLength(1);
    expect(c.puts[0].message).toBe("prazos: criar vale-transporte-entrega (via Telegram)");
    expect(c.puts[0].texto).toContain("- id: \"vale-transporte-entrega\"");
    expect(c.puts[0].texto).toContain("  dias_uteis: salario");
    const r = regra(c.puts[0].texto, "vale-transporte-entrega")!;
    expect(r).toMatchObject({ validado: true, tipo: "mensal_n_dia_util", parametros: { n: 5 }, esfera: "empregador", ajuste: "nenhum" });
    expect(c.ultima()).toBe(SALVO);
  });

  it("gerenciar: novo com obrigação que já existe avisa e não grava", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Pagamento do salário mensal");
    await tocar(c, env, "Empregador");
    await tocar(c, env, "Último dia útil");
    await digitar(env, "Lei 1/2000");
    await digitar(env, "https://exemplo.gov.br/lei");
    await tocar(c, env, "Pular");
    await tocar(c, env, "Salvar");
    expect(c.puts).toHaveLength(0);
    expect(c.ultima()).toContain("Já existe um prazo chamado");
  });

  it("gerenciar: resumo sem feriados avisa que as datas saem no site", async () => {
    const c = cenario({ feriados: false });
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Teste");
    await tocar(c, env, "Governo");
    await tocar(c, env, "Último dia útil");
    await digitar(env, "Lei 1/2000");
    await digitar(env, "https://exemplo.gov.br/lei");
    await tocar(c, env, "Pular");
    expect(c.ultima()).toContain("As próximas datas aparecem no site em alguns minutos.");
  });

  it("gerenciar: base legal do acervo sugere o link oficial sem âncora", async () => {
    const c = cenario();
    const env = criarEnv({}, SQL_TRECHOS);
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Teste");
    await tocar(c, env, "Empregador");
    await tocar(c, env, "Último dia útil");
    await digitar(env, "Decreto-Lei 5.452/1943, art. 459");
    await tocar(c, env, "Usar o link da lei");
    await tocar(c, env, "Pular");
    await tocar(c, env, "Salvar");
    expect(regra(c.puts[0].texto, "teste")!.link).toBe("https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452");
  });

  it("gerenciar: resposta inválida repete a pergunta", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "");
    expect(c.ultima()).toContain("Qual é a obrigação?");
    expect(c.ultima()).toContain("⚠️");
    await digitar(env, "Teste");
    await tocar(c, env, "Governo");
    await tocar(c, env, "dia fixo");
    await digitar(env, "35");
    expect(c.ultima()).toContain("⚠️");
    expect(c.ultima()).toContain("Qual dia do mês?");
    await digitar(env, "10");
    await tocar(c, env, "Antecipa");
    await digitar(env, "Lei 1/2000");
    await digitar(env, "www.x.com");
    expect(c.ultima()).toContain("⚠️");
    expect(c.ultima()).toContain("Qual o link oficial?");

    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Outro");
    await tocar(c, env, "Governo");
    await tocar(c, env, "Todo ano");
    await digitar(env, "31/02");
    expect(c.ultima()).toContain("⚠️");
    expect(c.ultima()).toContain("Qual a data?");
    await digitar(env, "31/01");
    expect(c.ultima()).toContain("Se cair em fim de semana ou feriado");
    expect(c.puts).toHaveLength(0);
  });

  it("gerenciar: texto em passo de botão pede para tocar no botão", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Teste");
    await digitar(env, "governo");
    expect(c.ultima()).toContain("É do governo ou do empregador?");
    expect(c.ultima()).toContain("⚠️");
  });

  it("gerenciar: corrigir mantém valores com Manter e valida", async () => {
    const c = cenario();
    const env = criarEnv();
    const antes = regra(ENTRADA, "salario")!;
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Corrigir");
    await tocar(c, env, "Pagamento do salário mensal");
    expect(c.ultima()).toContain("Atual:");
    await tocar(c, env, "Manter"); // obrigação
    await tocar(c, env, "Manter"); // esfera
    await tocar(c, env, "Manter"); // frequência
    expect(c.ultima()).toContain("Qual dia útil");
    await digitar(env, "6");
    await tocar(c, env, "Manter"); // sábado
    await tocar(c, env, "Manter"); // base legal
    await tocar(c, env, "Manter"); // link
    await tocar(c, env, "Manter"); // observação
    expect(c.ultima()).toContain("6º dia útil do mês (sábado conta)");
    await tocar(c, env, "Salvar");
    expect(c.puts).toHaveLength(1);
    expect(c.puts[0].message).toBe("prazos: corrigir salario (via Telegram)");
    const depois = regra(c.puts[0].texto, "salario")!;
    expect(depois).toEqual({ ...antes, parametros: { n: 6 }, validado: true });
    expect(lerRegras(c.puts[0].texto)).toHaveLength(9);
  });

  it("gerenciar: remover pede confirmação e grava", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Remover");
    await tocar(c, env, "DCTFWeb mensal");
    expect(c.ultima()).toContain("Remover este prazo?");
    expect(c.puts).toHaveLength(0);
    await tocar(c, env, "Sim, remover");
    expect(c.puts).toHaveLength(1);
    expect(c.puts[0].message).toBe("prazos: remover dctfweb (via Telegram)");
    expect(regra(c.puts[0].texto, "dctfweb")).toBeUndefined();
    expect(lerRegras(c.puts[0].texto)).toHaveLength(8);
  });

  it("gerenciar: rascunho guarda o chat em hash, não o id", async () => {
    cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    const linhas = await env.DB.prepare("SELECT chat FROM rascunhos").all<{ chat: string }>();
    expect(linhas.results).toHaveLength(1);
    expect(linhas.results[0].chat).not.toContain(String(CHAT));
  });

  it("gerenciar: botão sem rascunho ou expirado avisa", async () => {
    const c = cenario();
    const env = criarEnv();
    await rodar(requisicaoBotao("s:salvar|zzzzzz"), env);
    expect(c.ultima()).toBe(EXPIRADO);
    await digitar(env, "/gerenciar");
    await env.DB.prepare("UPDATE rascunhos SET ts = 0").run();
    await tocar(c, env, "Novo prazo");
    expect(c.ultima()).toBe(EXPIRADO);
  });

  it("gerenciar: botão de um fluxo anterior não vale no novo", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    const velho = c.mensagens().at(-1)!.reply_markup.inline_keyboard.flat().find((b: any) => b.text.includes("Remover")).callback_data;
    await digitar(env, "/gerenciar");
    await rodar(requisicaoBotao(velho), env);
    expect(c.ultima()).toBe(EXPIRADO);
  });

  it("gerenciar: /cancelar no meio não grava", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Teste");
    await digitar(env, "/cancelar");
    expect(c.ultima()).toBe(CANCELADO);
    await tocar(c, env, "Governo");
    expect(c.ultima()).toBe(EXPIRADO);
    expect(c.puts).toHaveLength(0);
  });

  it("gerenciar: sem GH_TOKEN avisa e não grava", async () => {
    const c = cenario();
    await digitar(criarEnv({ GH_TOKEN: undefined }), "/gerenciar");
    expect(c.ultima()).toBe(ERRO_GITHUB);
    expect(c.puts).toHaveLength(0);
    expect(c.outras.some((u) => u.includes("api.github.com"))).toBe(false);
  });

  it("gerenciar: GitHub recusando a gravação não diz salvo", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Remover");
    await tocar(c, env, "DCTFWeb mensal");
    c.fn.mockImplementation(async (entrada: any, init?: RequestInit) => {
      const url = String(entrada);
      if (url.startsWith("https://api.telegram.org/")) {
        c.enviadas.push({ metodo: url.split("/").pop()!, corpo: JSON.parse(String(init?.body ?? "{}")) });
        return Response.json({ ok: true });
      }
      if ((init?.method ?? "GET") === "GET") return Response.json({ content: b64(ENTRADA), sha: "s1" });
      return new Response("", { status: 409 });
    });
    await tocar(c, env, "Sim, remover");
    expect(c.ultima()).toBe(ERRO_GITHUB);
  });

  it("gerenciar: texto com rascunho ativo não vai para a IA", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Quantos dias de férias tem quem faltou 10 vezes?");
    expect(c.outras.some((u) => u.includes("generativelanguage") || u.includes("groq"))).toBe(false);
    expect(c.ultima()).toContain("É do governo ou do empregador?");
  });

  it("gerenciar: CPF digitado num passo é recusado", async () => {
    const c = cenario();
    const env = criarEnv();
    await digitar(env, "/gerenciar");
    await tocar(c, env, "Novo prazo");
    await digitar(env, "Funcionário 123.456.789-09");
    expect(c.ultima()).toBe(AVISO_DADOS);
    await digitar(env, "Teste");
    expect(c.ultima()).toContain("É do governo ou do empregador?");
  });
});
