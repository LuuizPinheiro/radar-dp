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
/** O que a IA devolve. `resposta` (texto livre) é aceito como reserva quando os campos não vêm. */
export type RespostaIA = {
  resposta_direta?: string;
  pontos?: string[];
  exemplo?: string;
  atencao?: string;
  proximo_passo?: string;
  resposta?: string;
  citacoes: number[];
  sem_base: boolean;
};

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
    "Extraia até 8 termos de busca curtos, com as palavras-chave da pergunta e sinônimos técnicos.",
    "Ex.: \"quantos dias de férias tem quem faltou 10 vezes?\" → [\"férias\", \"faltas\", \"período aquisitivo\", \"proporção\"].",
    "Não use palavras genéricas como \"dias\", \"empregado\" ou \"lei\" sozinhas.",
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

const texto = (v: unknown) => (typeof v === "string" ? v : "");

function lerResposta(bruto: string): RespostaIA {
  const d = lerJson(bruto) as Record<string, unknown> | null;
  const pontos = Array.isArray(d?.pontos) ? d.pontos.filter((p): p is string => typeof p === "string") : [];
  const r: RespostaIA = {
    resposta_direta: texto(d?.resposta_direta),
    pontos,
    exemplo: texto(d?.exemplo),
    atencao: texto(d?.atencao),
    proximo_passo: texto(d?.proximo_passo),
    resposta: texto(d?.resposta),
    citacoes: Array.isArray(d?.citacoes) ? d.citacoes.filter((n): n is number => Number.isInteger(n)) : [],
    sem_base: d?.sem_base === true,
  };
  if (!d || (!r.resposta_direta && !r.resposta)) r.sem_base = true;
  return r;
}

const MAX_RESPOSTA = 2500;
// URLs, "www.x", domínios soltos (o Telegram transforma em link mesmo em HTML), t.me e @usuário.
const URL_SOLTA = /\b(?:https?:\/\/|www\.)\S+|\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:\/\S*)?|(?<![\w@])@\w{3,}/gi;
// Linhas que a IA às vezes copia do layout: títulos, lista de fontes e rodapé.
const ECO = /^\W*(resumo pr[aá]tico|onde ler a lei completa|fontes?( oficial| oficiais)?|como funciona|exemplo|aten[cç][aã]o|pr[oó]ximo passo)\W*$|^\W*informativo, n[aã]o substitui|^\s*\[\d+\]\s+\S.*(—|\(\d{4}-\d{2}-\d{2}\))/i;

/** Texto da IA sem nada que vire link, e com tamanho limitado. */
export function limparTexto(texto: string): string {
  return texto.slice(0, MAX_RESPOSTA).replace(URL_SOLTA, "");
}

type Conteudo = { direta: string; pontos: string[]; exemplo: string; atencao: string; proximo: string };

/** Limpa cada campo: tira links, eco do layout e marcadores [n] que não existem. */
function normalizar(resp: RespostaIA, validos: Set<number>): Conteudo {
  const limpar = (t: string) =>
    limparTexto(t)
      .split("\n")
      .filter((l) => !ECO.test(l))
      .join("\n")
      .replace(/\[(\d+)\]/g, (m, n) => (validos.has(Number(n)) ? m : ""))
      .replace(/[ \t]{2,}/g, " ")
      .replace(/ +([.,;:])/g, "$1")
      .trim();
  const tirarMarcador = (l: string) => l.replace(/^\s*(?:[•\-*·]|\d+[.)])\s*/, "").trim();

  let direta = limpar(resp.resposta_direta ?? "");
  let pontos = (resp.pontos ?? []).map(limpar).map(tirarMarcador).filter(Boolean);
  if (!direta && resp.resposta) {
    // reserva: texto livre → primeira linha é a resposta direta; as demais viram tópicos
    const linhas = limpar(resp.resposta).split("\n").map((l) => l.trim()).filter(Boolean);
    direta = tirarMarcador(linhas.shift() ?? "");
    pontos = [...linhas.map(tirarMarcador).filter(Boolean), ...pontos];
  }
  return {
    direta: direta.replace(/\s*\n\s*/g, " "),
    pontos: pontos.slice(0, 5),
    exemplo: limpar(resp.exemplo ?? ""),
    atencao: limpar(resp.atencao ?? ""),
    proximo: limpar(resp.proximo_passo ?? ""),
  };
}

function textoDoConteudo(c: Conteudo): string {
  return [c.direta, ...c.pontos.map((p) => `• ${p}`), c.exemplo, c.atencao, c.proximo].filter(Boolean).join("\n");
}

/** "2026-10-13" → "13/10/2026" */
function dataBr(iso: string): string {
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : iso;
}

function montar(resp: RespostaIA, fontes: Fonte[], tipo: Tipo): { html: string; memoria: string } {
  const c = normalizar(resp, new Set(fontes.map((f) => f.n)));
  // As citações valem pelo que está no texto: a lista de fontes é exatamente o que foi citado.
  const marcados = new Set([...textoDoConteudo(c).matchAll(/\[(\d+)\]/g)].map((m) => Number(m[1])));
  // Reserva: a IA às vezes esquece os [n] no texto; aí vale a lista "citacoes" (só números válidos).
  const bruto = [resp.resposta_direta, resp.resposta, resp.exemplo, resp.atencao, resp.proximo_passo, ...(resp.pontos ?? [])].join(" ");
  const usadas = /\[\d+\]/.test(bruto) ? marcados : new Set(resp.citacoes);
  const citadas = fontes.filter((f) => usadas.has(f.n));
  if (resp.sem_base || !citadas.length || !c.direta) {
    const aviso = tipo === "noticia" ? SEM_BASE_NOTICIA : SEM_BASE_LEI;
    return { html: `${aviso}\n\n<i>${RODAPE}</i>`, memoria: textoPuro(aviso) };
  }
  const linhas = [`✅ <b>${esc(c.direta)}</b>`];
  const secao = (titulo: string, corpo: string[]) => {
    if (corpo.length) linhas.push("", titulo, ...corpo);
  };
  secao("📋 <b>Como funciona</b>", c.pontos.map((p) => `• ${esc(p)}`));
  secao("🧮 <b>Exemplo</b>", c.exemplo ? [esc(c.exemplo)] : []);
  secao("⚠️ <b>Atenção</b>", c.atencao ? [esc(c.atencao)] : []);
  secao("👉 <b>Próximo passo</b>", c.proximo ? [esc(c.proximo)] : []);
  secao(
    tipo === "noticia" ? "📚 <b>Fonte oficial</b>" : "📚 <b>Onde ler a lei completa</b>",
    citadas.map((f) => {
      const data = f.data ? ` · ${f.noticia ? "boletim de" : "texto de"} ${esc(dataBr(f.data))}` : "";
      return `[${f.n}] <a href="${esc(f.link)}">${esc(f.titulo)}</a>${data}`;
    }),
  );
  linhas.push("", `<i>${RODAPE}</i>`);
  return { html: linhas.join("\n"), memoria: textoDoConteudo(c) };
}

/** Monta o HTML final. Links e datas vêm só das fontes; URLs escritas pela IA são removidas. */
export function renderizar(resp: RespostaIA, fontes: Fonte[], tipo: Tipo): string {
  return montar(resp, fontes, tipo).html;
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
    for (const t of await buscar(env.DB, plano.termos, pergunta, 10)) {
      fontes.push({ n: fontes.length + 1, titulo: `${t.apelido} — ${t.rotulo}`, link: t.link, data: t.data_texto, texto: t.texto });
    }

    let resp: RespostaIA = { citacoes: [], sem_base: true };
    const temNoticiaOficial = plano.tipo !== "noticia" || fontes.some((f) => f.noticia);
    if (fontes.length && temNoticiaOficial) {
      const prompt = [
        `RESPONDER. Você é a ${env.ASSISTENTE}, assistente de Departamento Pessoal de uma cooperativa de crédito no Paraná.`,
        "Quem pergunta faz a rotina de DP e precisa saber o que fazer agora. Seja proativa e prática.",
        "Regras:",
        "- Use SOMENTE as fontes numeradas abaixo. Não use conhecimento próprio. Prefira artigo de lei; súmula do TST é complemento.",
        "- Dê o número, o prazo ou o valor concreto sempre que a fonte permitir (ex.: \"24 dias\", \"até o dia 20\").",
        "- Se faltar algum dado na pergunta, responda para o caso mais comum e diga qual caso considerou.",
        "- Cite as fontes como [n] no fim de cada frase que vem delas. Não escreva links, URLs, títulos nem lista de fontes.",
        "- Português simples, frases curtas, sem juridiquês.",
        "- Se as fontes não sustentam a resposta, use sem_base: true.",
        plano.tipo === "noticia" ? "- Notícia: só confirme o que estiver na fonte oficial; se não estiver, sem_base: true." : "",
        "Responda só JSON com estes campos:",
        '{"resposta_direta": "1 frase que responde a pergunta, com o número/prazo/valor [n]",',
        ' "pontos": ["2 a 4 tópicos curtos: a regra, como fazer ou calcular, exceções [n]"],',
        ' "exemplo": "exemplo com números, ou \"\" se não ajudar",',
        ' "atencao": "o que pode mudar a resposta (convenção coletiva, exceções), ou \"\"",',
        ' "proximo_passo": "o que conferir ou fazer em seguida no DP, ou \"\"",',
        ' "citacoes": [1], "sem_base": false}',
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

    const { html, memoria } = montar(resp, fontes, plano.tipo);
    // Diagnóstico sem dados pessoais: o que foi achado e o que a IA devolveu.
    console.log(JSON.stringify({
      tipo: plano.tipo, termos: plano.termos, fontes: fontes.map((f) => f.titulo).slice(0, 10),
      sem_base: resp.sem_base, citacoes: resp.citacoes, tem_direta: Boolean(resp.resposta_direta || resp.resposta),
    }));
    try {
      await guardarTroca(env.DB, chat, pergunta, memoria);
    } catch {
      console.error("não consegui gravar a conversa");
    }
    return html;
  } catch (erro) {
    if (erro instanceof ErroIA) return AVISO_IA;
    throw erro;
  }
}
