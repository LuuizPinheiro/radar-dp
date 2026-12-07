// Perguntas livres: planeja a busca, junta fontes numeradas e pede à IA uma resposta só com elas.
import { buscar } from "./busca";
import { buscarJson, hojeSaoPaulo, type BoletinsApi } from "./comandos";
import { ErroIA, gerarIA, type SessaoIA } from "./ia";
import { guardarTroca, ultimasTrocas, type Troca } from "./memoria";
import { casarNoticias, dominioOficial, lerPaginaOficial } from "./noticias";
import { hashChat } from "./seguranca";
import { digitando, esc, textoPuro } from "./telegram";
import { RODAPE, type Env } from "./tipos";

export type Tipo = "lei" | "noticia";
export type Fonte = { n: number; titulo: string; link: string; data?: string; texto: string; noticia?: boolean };
export type RespostaIA = { resposta: string; citacoes: number[]; sem_base: boolean };

export const AVISO_IA =
  "😕 A IA está indisponível agora. Tente de novo em alguns minutos. Enquanto isso, /hoje e /prazos funcionam.";
const SEM_BASE_LEI =
  'Não encontrei base nas normas indexadas para responder com segurança.\nConfira em: <a href="https://www.planalto.gov.br/">Planalto</a> ou na fonte oficial do assunto.';
const SEM_BASE_NOTICIA = "Não consegui confirmar essa notícia em fonte oficial.";
const MAX_TEXTO_FONTE = 4000; // igual ao max_chars do fatiamento (radar_dp/acervo/fatiar.py)
const PRAZO_TOTAL = 25_000; // ctx.waitUntil tem ~30 s depois da resposta ao Telegram

function lerJson(texto: string): unknown {
  try {
    return JSON.parse(texto.replace(/^\s*```(?:json)?\s*|\s*```\s*$/g, ""));
  } catch {
    return null;
  }
}

function historicoTexto(historico: Troca[]): string {
  if (!historico.length) return "(sem conversa anterior)";
  return historico.map((t) => `Pergunta: ${t.pergunta}\nResposta: ${t.resposta}`).join("\n---\n");
}

export async function planejar(
  env: Env, pergunta: string, historico: Troca[], sessao?: SessaoIA,
): Promise<{ tipo: Tipo; termos: string[] }> {
  const prompt = [
    "PLANEJAR. Você ajuda a buscar em leis trabalhistas brasileiras (CLT, Constituição, leis do FGTS, INSS, eSocial, súmulas do TST).",
    'Classifique a pergunta: "lei" (dúvida sobre regra, direito, cálculo) ou "noticia" (novidade, mudança recente, "é verdade que...").',
    "Extraia até 8 termos de busca, incluindo sinônimos técnicos (ex.: férias → \"férias\", \"período aquisitivo\").",
    'Responda só JSON: {"tipo": "lei" | "noticia", "termos": ["..."]}',
    "",
    `Conversa anterior:\n${historicoTexto(historico)}`,
    "",
    `Pergunta: ${pergunta}`,
  ].join("\n");
  const dados = lerJson(await gerarIA(env, prompt, true, sessao)) as { tipo?: unknown; termos?: unknown } | null;
  const termos = Array.isArray(dados?.termos) ? dados.termos.filter((t): t is string => typeof t === "string").slice(0, 8) : [];
  if (dados && (dados.tipo === "lei" || dados.tipo === "noticia") && termos.length) {
    return { tipo: dados.tipo, termos };
  }
  return { tipo: "lei", termos: pergunta.split(/[^\p{L}\p{N}]+/u).filter((p) => p.length > 3) };
}

function lerResposta(texto: string): RespostaIA {
  const d = lerJson(texto) as Partial<RespostaIA> | null;
  return {
    resposta: typeof d?.resposta === "string" ? d.resposta : "",
    citacoes: Array.isArray(d?.citacoes) ? d.citacoes.filter((n): n is number => Number.isInteger(n)) : [],
    sem_base: d?.sem_base === true || typeof d?.resposta !== "string",
  };
}

const MAX_RESPOSTA = 2500;
// URLs, "www.x", domínios soltos (o Telegram transforma em link mesmo em HTML), t.me e @usuário.
const URL_SOLTA = /\b(?:https?:\/\/|www\.)\S+|\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:\/\S*)?|(?<![\w@])@\w{3,}/gi;

/** Texto da IA sem nada que vire link, e com tamanho limitado. */
export function limparTexto(texto: string): string {
  return texto.slice(0, MAX_RESPOSTA).replace(URL_SOLTA, "");
}

/** Monta o HTML final. Links e datas vêm só das fontes; URLs escritas pela IA são removidas. */
export function renderizar(resp: RespostaIA, fontes: Fonte[], tipo: Tipo): string {
  const validos = new Set(fontes.map((f) => f.n));
  // As citações valem pelo que está no texto: marcador inválido some, e a lista é exatamente o que sobrou.
  const texto = limparTexto(resp.resposta)
    .replace(/\[(\d+)\]/g, (m, n) => (validos.has(Number(n)) ? m : ""))
    .replace(/[ \t]{2,}/g, " ")
    .replace(/ +([.,;:])/g, "$1")
    .trim();
  const marcados = new Set([...texto.matchAll(/\[(\d+)\]/g)].map((m) => Number(m[1])));
  const citadas = fontes.filter((f) => marcados.has(f.n));
  if (resp.sem_base || !citadas.length || !texto) {
    return `${tipo === "noticia" ? SEM_BASE_NOTICIA : SEM_BASE_LEI}\n\n<i>${RODAPE}</i>`;
  }
  const titulo = tipo === "noticia" ? "📚 <b>Fonte oficial</b>" : "📚 <b>Onde ler a lei completa</b>";
  const linhas = ["📌 <b>Resumo prático</b>", esc(texto), "", titulo];
  for (const f of citadas) {
    const data = f.data ? ` (${f.noticia ? "boletim de" : "texto de"} ${esc(f.data)})` : "";
    linhas.push(`[${f.n}] <a href="${esc(f.link)}">${esc(f.titulo)}</a>${data}`);
  }
  linhas.push("", `<i>${RODAPE}</i>`);
  return linhas.join("\n");
}

export async function responderPergunta(env: Env, chatId: number, pergunta: string): Promise<string> {
  await digitando(env, chatId);
  const chat = await hashChat(chatId);
  const sessao: SessaoIA = { prazo: Date.now() + PRAZO_TOTAL, falhos: new Set() };
  try {
    const historico = await ultimasTrocas(env.DB, chat).catch(() => [] as Troca[]);
    const plano = await planejar(env, pergunta, historico, sessao);

    const fontes: Fonte[] = [];
    if (plano.tipo === "noticia") {
      const dados = await buscarJson<BoletinsApi>(env, "api/boletins.json");
      const itens = casarNoticias(dados?.boletins ?? [], plano.termos, hojeSaoPaulo()).filter((i) => dominioOficial(i.link));
      for (const [i, item] of itens.entries()) {
        const pagina = i === 0 ? await lerPaginaOficial(item.link) : "";
        fontes.push({
          n: fontes.length + 1, titulo: item.titulo, link: item.link, data: item.data, noticia: true,
          texto: [item.resumo, pagina && `Página oficial: ${pagina}`].filter(Boolean).join("\n"),
        });
      }
    }
    for (const t of await buscar(env.DB, plano.termos, pergunta, 8)) {
      fontes.push({ n: fontes.length + 1, titulo: `${t.apelido} — ${t.rotulo}`, link: t.link, data: t.data_texto, texto: t.texto });
    }

    let resp: RespostaIA = { resposta: "", citacoes: [], sem_base: true };
    const temNoticiaOficial = plano.tipo !== "noticia" || fontes.some((f) => f.noticia);
    if (fontes.length && temNoticiaOficial) {
      const prompt = [
        `RESPONDER. Você é a ${env.ASSISTENTE}, assistente de Departamento Pessoal de uma cooperativa de crédito no Paraná.`,
        "Regras:",
        "- Use SOMENTE as fontes numeradas abaixo. Não use conhecimento próprio.",
        "- Cite as fontes no texto como [n]. Não escreva links nem URLs.",
        "- Escreva um resumo prático para quem faz a rotina de DP, em português simples:",
        "  1) primeira linha: a resposta direta, em 1 frase;",
        "  2) depois, de 2 a 4 tópicos curtos, um por linha, começando com \"• \" (a regra, como fazer ou calcular, exceções e o que conferir);",
        "  3) quando ajudar, um exemplo com números.",
        "- Ponha a citação [n] no fim de cada tópico que vem de uma fonte.",
        "- Se as fontes não sustentam a resposta, use sem_base: true.",
        plano.tipo === "noticia" ? "- Notícia: só confirme o que estiver na fonte oficial; se não estiver, sem_base: true." : "",
        'Responda só JSON: {"resposta": "...", "citacoes": [1, 2], "sem_base": false}',
        "",
        `Conversa anterior:\n${historicoTexto(historico)}`,
        "",
        "Fontes:",
        ...fontes.map((f) => `[${f.n}] ${f.titulo}${f.data ? ` (${f.data})` : ""}\n${f.texto.slice(0, MAX_TEXTO_FONTE)}`),
        "",
        `Pergunta: ${pergunta}`,
      ].filter((l) => l !== "").join("\n");
      resp = lerResposta(await gerarIA(env, prompt, true, sessao));
    }

    const html = renderizar(resp, fontes, plano.tipo);
    try {
      await guardarTroca(env.DB, chat, pergunta, textoPuro(html));
    } catch {
      console.error("não consegui gravar a conversa");
    }
    return html;
  } catch (erro) {
    if (erro instanceof ErroIA) return AVISO_IA;
    throw erro;
  }
}
