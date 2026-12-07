// /gerenciar: validar, criar, corrigir e remover prazos do data/prazos.yaml pelo Telegram.
// Nada é gravado antes de "Está certo", "Salvar" ou "Sim, remover". O estado da conversa fica em
// `rascunhos`; cada botão leva o token do fluxo, então botão de um fluxo antigo não faz nada.
import { semAcento } from "./busca";
import { buscarJson, hojeSaoPaulo } from "./comandos";
import { alterarPrazos, ErroGitHub, lerPrazos } from "./github";
import { criarNoTexto, ErroRegra, lerRegras, removerNoTexto, substituirNoTexto, validarNoTexto } from "./prazos/arquivo";
import { proximosVencimentos } from "./prazos/calculo";
import {
  dataIsoValida, descrever, novoId, validarRegra,
  type Ajuste, type DiasUteis, type Esfera, type Regra, type Tipo,
} from "./prazos/regras";
import { hashChat } from "./seguranca";
import { apagarRascunho, gravarRascunho, lerRascunho, type Rascunho } from "./rascunhos";
import { enviar, esc, responderBotao, type Botao } from "./telegram";
import type { Env } from "./tipos";

export const EXPIRADO = "Essa ação expirou. Use /gerenciar para começar de novo.";
export const ERRO_GITHUB = "Não consegui acessar o calendário no GitHub agora. Tente de novo em alguns minutos.";
export const SALVO = "✅ Salvo! O site atualiza em uns 2 minutos e o boletim de amanhã já usa a mudança.";
export const CANCELADO = "Ok, cancelei. Nada foi alterado.";
const SUMIU = "Não encontrei essa regra no calendário (alguém mudou o arquivo?). Use /gerenciar para recomeçar.";
const USE_BOTOES = "Toque num dos botões (ou /cancelar para sair).";

class ErroArquivo extends Error {}

// ---------------------------------------------------------------- estado

type Campos = {
  obrigacao?: string;
  esfera?: Esfera;
  tipo?: Tipo;
  dia?: number;
  n?: number;
  mes?: number;
  datas?: string[];
  dias_uteis?: DiasUteis;
  ajuste?: Ajuste;
  base_legal?: string;
  link?: string;
  observacao?: string;
};

type Dados = {
  t: string; // token do fluxo, vai em todo botão
  id?: string;
  campos?: Campos;
  original?: Campos;
  ids?: string[];
  pulados?: string[];
  validadas?: number;
  sugestao?: string;
};

type Estado = Rascunho & { dados: Dados };

const chave = (chatId: number) => hashChat(chatId); // como a tabela conversas: sem o id do chat no banco
const novoToken = () => crypto.randomUUID().replace(/-/g, "").slice(0, 8);
const bt = (texto: string, acao: string, t: string): Botao => ({ texto, dados: `${acao}|${t}` });

async function guardar(env: Env, chatId: number, e: Estado): Promise<void> {
  await gravarRascunho(env.DB, await chave(chatId), e);
}

// ---------------------------------------------------------------- arquivo

async function lerArquivo(env: Env): Promise<{ texto: string; regras: Regra[] }> {
  const { texto } = await lerPrazos(env);
  try {
    return { texto, regras: lerRegras(texto) };
  } catch (e) {
    throw new ErroArquivo(e instanceof Error ? e.message : "erro");
  }
}

/** Aplica a edição e confere que o arquivo inteiro continua válido (o boletim não pode quebrar). */
function conferido(editar: (texto: string) => string): (texto: string) => string {
  return (texto) => {
    const novo = editar(texto);
    lerRegras(novo);
    return novo;
  };
}

async function executar(env: Env, chatId: number, trabalho: () => Promise<void>): Promise<void> {
  try {
    await trabalho();
  } catch (e) {
    if (e instanceof ErroGitHub) {
      console.error("github:", e.message);
      await enviar(env, chatId, ERRO_GITHUB);
    } else if (e instanceof ErroRegra) {
      await enviar(env, chatId, SUMIU);
    } else if (e instanceof ErroArquivo) {
      await enviar(
        env, chatId,
        `⚠️ O arquivo de prazos no GitHub tem um erro e não consegui lê-lo:\n<i>${esc(e.message)}</i>\nEle precisa ser corrigido no GitHub.`,
      );
    } else throw e;
  }
}

// ---------------------------------------------------------------- textos

const ESFERAS: Record<Esfera, string> = { governo: "🏛️ Governo", empregador: "🏢 Empregador" };
const FREQUENCIAS: [Tipo, string][] = [
  ["mensal_dia", "Todo mês, dia fixo"],
  ["mensal_n_dia_util", "Todo mês, Nº dia útil"],
  ["mensal_ultimo_dia_util", "Último dia útil do mês"],
  ["anual", "Todo ano"],
  ["datas", "Datas específicas"],
  ["informativo", "Sem data fixa (só referência)"],
];
const AJUSTES: [Ajuste, string][] = [["antecipa", "⬅️ Antecipa"], ["prorroga", "➡️ Prorroga"], ["nenhum", "Fica no dia"]];

const dois = (n: number) => String(n).padStart(2, "0");
const br = (iso: string) => iso.split("-").reverse().join("/");

async function feriados(env: Env): Promise<Set<string> | null> {
  const dados = await buscarJson<{ nacionais?: string[] }>(env, "api/feriados.json");
  return Array.isArray(dados?.nacionais) ? new Set(dados.nacionais) : null;
}

/** Cartão de uma regra: o que vence, quando, base legal e as próximas 3 datas. */
async function cartao(env: Env, r: Regra): Promise<string> {
  const linhas = [
    `📋 <b>${esc(r.obrigacao)}</b> (${r.esfera})`,
    `Quando: ${esc(descrever(r))}`,
    `Base legal: <a href="${esc(r.link)}">${esc(r.base_legal)}</a>`,
  ];
  if (r.observacao) linhas.push(`⚠️ Observação: ${esc(r.observacao)}`);
  if (r.tipo !== "informativo") {
    const f = await feriados(env);
    if (!f) linhas.push("<i>As próximas datas aparecem no site em alguns minutos.</i>");
    else {
      const datas = proximosVencimentos(r, hojeSaoPaulo(), 3, f);
      linhas.push(`Próximos vencimentos: ${datas.length ? datas.map(br).join(" · ") : "nenhum cadastrado"}`);
    }
  }
  return linhas.join("\n");
}

// ---------------------------------------------------------------- menu

export async function iniciarGerenciar(env: Env, chatId: number): Promise<void> {
  await executar(env, chatId, async () => {
    const { regras } = await lerArquivo(env);
    const pendentes = regras.filter((r) => !r.validado).length;
    const t = novoToken();
    await guardar(env, chatId, { fluxo: "menu", passo: "menu", dados: { t } });
    await enviar(env, chatId, "🗂️ <b>Calendário de prazos</b>\nO que você quer fazer?", [
      [bt(`✅ Validar pendentes (${pendentes})`, "m:validar", t)],
      [bt("➕ Novo prazo", "m:novo", t)],
      [bt("✏️ Corrigir", "m:corrigir", t), bt("🗑️ Remover", "m:remover", t)],
    ]);
  });
}

export async function cancelar(env: Env, chatId: number): Promise<void> {
  await apagarRascunho(env.DB, await chave(chatId));
  await enviar(env, chatId, CANCELADO);
}

// ---------------------------------------------------------------- validar

async function mostrarPendente(env: Env, chatId: number, d: Dados, regras?: Regra[]): Promise<void> {
  const todas = regras ?? (await lerArquivo(env)).regras;
  const pulados = d.pulados ?? [];
  const fila = todas.filter((r) => !r.validado && !pulados.includes(r.id));
  const validadas = d.validadas ?? 0;
  if (!fila.length) {
    await apagarRascunho(env.DB, await chave(chatId));
    const resto = pulados.length ? ` ${pulados.length} pulada(s) continua(m) pendente(s).` : "";
    await enviar(env, chatId, `🎉 Pronto! ${validadas} regra(s) validada(s).${resto}`);
    return;
  }
  const r = fila[0];
  await guardar(env, chatId, { fluxo: "validar", passo: "revisar", dados: { t: d.t, id: r.id, pulados, validadas } });
  await enviar(env, chatId, `🔎 <b>Para validar</b> (faltam ${fila.length})\n\n${await cartao(env, r)}`, [
    [bt("✅ Está certo", "v:ok", d.t)],
    [bt("✏️ Corrigir", "v:corrigir", d.t), bt("⏭️ Pular", "v:pular", d.t)],
  ]);
}

async function validar(env: Env, chatId: number, d: Dados, apagarObservacao: boolean): Promise<void> {
  const id = d.id!;
  let novo = "";
  await alterarPrazos(env, `prazos: validar ${id} (via Telegram)`, conferido((texto) => {
    novo = validarNoTexto(texto, id, { apagarObservacao });
    return novo;
  }));
  await enviar(env, chatId, "✅ Validada!");
  await mostrarPendente(env, chatId, { ...d, validadas: (d.validadas ?? 0) + 1 }, lerRegras(novo));
}

// ---------------------------------------------------------------- passo a passo (novo e corrigir)

type Passo =
  | "obrigacao" | "esfera" | "frequencia" | "dia" | "n" | "sabado" | "data_anual" | "datas"
  | "ajuste" | "base_legal" | "link" | "observacao";

const PASSOS_DE_BOTAO: Passo[] = ["esfera", "frequencia", "sabado", "ajuste"];

function seguinte(passo: Passo, c: Campos): Passo | "resumo" {
  switch (passo) {
    case "obrigacao": return "esfera";
    case "esfera": return "frequencia";
    case "frequencia":
      return ({ mensal_dia: "dia", mensal_n_dia_util: "n", anual: "data_anual", datas: "datas" } as Partial<Record<Tipo, Passo>>)[c.tipo!] ?? "base_legal";
    case "dia":
    case "data_anual": return "ajuste";
    case "n": return "sabado";
    case "sabado":
    case "datas":
    case "ajuste": return "base_legal";
    case "base_legal": return "link";
    case "link": return "observacao";
    case "observacao": return "resumo";
  }
}

/** Valor atual do passo em palavras (para "Atual: …" na correção); null se não há. */
function atual(passo: Passo, c: Campos): string | null {
  switch (passo) {
    case "obrigacao": return c.obrigacao ?? null;
    case "esfera": return c.esfera ? ESFERAS[c.esfera] : null;
    case "frequencia": return FREQUENCIAS.find(([t]) => t === c.tipo)?.[1] ?? null;
    case "dia": return c.dia !== undefined ? String(c.dia) : null;
    case "n": return c.n !== undefined ? String(c.n) : null;
    case "sabado": return c.dias_uteis ? (c.dias_uteis === "salario" ? "Sim" : "Não") : null;
    case "data_anual": return c.mes !== undefined && c.dia !== undefined ? `${dois(c.dia)}/${dois(c.mes)}` : null;
    case "datas": return c.datas ? (c.datas.length ? c.datas.map(br).join(", ") : "nenhuma") : null;
    case "ajuste": return AJUSTES.find(([a]) => a === c.ajuste)?.[1] ?? null;
    case "base_legal": return c.base_legal ?? null;
    case "link": return c.link ?? null;
    case "observacao": return c.observacao || null;
  }
}

function pergunta(passo: Passo, d: Dados, corrigindo: boolean): { texto: string; teclado: Botao[][] } {
  const t = d.t;
  const r = (rotulo: string, valor: string) => bt(rotulo, `r:${valor}`, t);
  let texto: string;
  let teclado: Botao[][] = [];
  switch (passo) {
    case "obrigacao":
      texto = "Qual é a obrigação?\n<i>Ex.: Vale-transporte: entrega</i>";
      break;
    case "esfera":
      texto = "É do governo ou do empregador?";
      teclado = [[r(ESFERAS.governo, "governo"), r(ESFERAS.empregador, "empregador")]];
      break;
    case "frequencia":
      texto = "Com que frequência vence?";
      teclado = FREQUENCIAS.map(([tipo, rotulo]) => [r(rotulo, tipo)]);
      break;
    case "dia":
      texto = "Qual dia do mês? (1 a 31)";
      break;
    case "n":
      texto = "Qual dia útil do mês? (1 a 22)\n<i>Ex.: 5 para o 5º dia útil</i>";
      break;
    case "sabado":
      texto = "Sábado conta como dia útil?";
      teclado = [[r("Sim", "sim"), r("Não", "nao")]];
      break;
    case "data_anual":
      texto = "Qual a data? (dd/mm)\n<i>Ex.: 30/11</i>";
      break;
    case "datas":
      texto = "Quais datas? (dd/mm/aaaa, separadas por vírgula)\n<i>Ex.: 31/03/2027, 30/09/2027</i>";
      break;
    case "ajuste":
      texto = "Se cair em fim de semana ou feriado:";
      teclado = [AJUSTES.map(([a, rotulo]) => r(rotulo, a))];
      break;
    case "base_legal":
      texto = "Qual a base legal?\n<i>Ex.: Lei 7.418/1985, art. 4º</i>";
      break;
    case "link":
      texto = "Qual o link oficial? (começando com https://)";
      if (d.sugestao) teclado = [[r("🔗 Usar o link da lei no Planalto", "planalto")]];
      break;
    case "observacao":
      texto = "Alguma observação? Escreva, ou toque em Pular.";
      break;
  }
  const valor = corrigindo ? atual(passo, d.campos ?? {}) : null;
  if (valor !== null) {
    texto += `\nAtual: <b>${esc(valor)}</b>`;
    teclado.push([r("Manter", "=")]);
  }
  if (passo === "observacao") teclado.push(valor !== null ? [r("Apagar observação", "apagar")] : [r("Pular", "pular")]);
  return { texto, teclado };
}

const PASSO_NUMERO = /^\s*(\d{1,2})\s*º?\s*$/;

/** Aplica a resposta ao passo. Devolve a explicação do erro, ou null se deu certo. */
function aplicar(passo: Passo, c: Campos, d: Dados, entrada: { texto?: string; botao?: string }): string | null {
  const { botao } = entrada;
  if (botao === "=") return atual(passo, c) !== null ? null : USE_BOTOES;
  if (PASSOS_DE_BOTAO.includes(passo) && botao === undefined) return USE_BOTOES;
  const texto = (entrada.texto ?? "").trim();
  switch (passo) {
    case "obrigacao":
      if (botao !== undefined || !texto) return "Escreva o nome da obrigação.";
      if (texto.length > 150) return "Nome muito longo; use até 150 letras.";
      c.obrigacao = texto;
      return null;
    case "esfera":
      if (botao !== "governo" && botao !== "empregador") return USE_BOTOES;
      c.esfera = botao;
      return null;
    case "frequencia": {
      const tipo = FREQUENCIAS.find(([t]) => t === botao)?.[0];
      if (!tipo) return USE_BOTOES;
      if (tipo !== c.tipo) {
        // outra frequência: os parâmetros antigos não servem mais
        delete c.dia; delete c.n; delete c.mes; delete c.datas;
        c.ajuste = tipo === "mensal_dia" || tipo === "anual" ? undefined : "nenhum";
        c.dias_uteis = tipo === "mensal_n_dia_util" ? undefined : "nacional";
        c.tipo = tipo;
      }
      return null;
    }
    case "dia":
    case "n": {
      const max = passo === "dia" ? 31 : 22;
      const m = botao === undefined ? texto.match(PASSO_NUMERO) : null;
      const v = m ? Number(m[1]) : NaN;
      if (!(v >= 1 && v <= max)) return `Digite só o número, de 1 a ${max}.`;
      c[passo] = v;
      return null;
    }
    case "sabado":
      if (botao !== "sim" && botao !== "nao") return USE_BOTOES;
      c.dias_uteis = botao === "sim" ? "salario" : "nacional";
      return null;
    case "data_anual": {
      const m = botao === undefined ? texto.match(/^(\d{1,2})\/(\d{1,2})$/) : null;
      if (!m || !dataIsoValida(`2024-${dois(Number(m[2]))}-${dois(Number(m[1]))}`)) {
        return "Use o formato dd/mm, com uma data que existe (ex.: 31/01).";
      }
      c.dia = Number(m[1]);
      c.mes = Number(m[2]);
      return null;
    }
    case "datas": {
      const partes = botao === undefined ? texto.split(/[,;\s]+/).filter(Boolean) : [];
      const datas: string[] = [];
      for (const p of partes) {
        const m = p.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
        const iso = m ? `${m[3]}-${dois(Number(m[2]))}-${dois(Number(m[1]))}` : "";
        if (!dataIsoValida(iso)) return `Não entendi “${p}”. Use dd/mm/aaaa, separadas por vírgula.`;
        if (!datas.includes(iso)) datas.push(iso);
      }
      if (!datas.length) return "Use dd/mm/aaaa, separadas por vírgula (ex.: 31/03/2027, 30/09/2027).";
      c.datas = datas.sort();
      return null;
    }
    case "ajuste": {
      const a = AJUSTES.find(([x]) => x === botao)?.[0];
      if (!a) return USE_BOTOES;
      c.ajuste = a;
      return null;
    }
    case "base_legal":
      if (botao !== undefined || !texto) return "Escreva a base legal (lei, artigo).";
      if (texto.length > 300) return "Texto muito longo; use até 300 letras.";
      c.base_legal = texto;
      return null;
    case "link":
      if (botao === "planalto" && d.sugestao) {
        c.link = d.sugestao;
        return null;
      }
      if (botao !== undefined || !/^https?:\/\/\S+$/.test(texto) || texto.length > 500) {
        return "O link precisa começar com https:// (copie o endereço da página oficial).";
      }
      c.link = texto;
      return null;
    case "observacao":
      if (botao === "pular" || botao === "apagar") {
        delete c.observacao;
        return null;
      }
      if (botao !== undefined || !texto) return "Escreva a observação, ou toque em Pular.";
      if (texto.length > 500) return "Observação muito longa; use até 500 letras.";
      c.observacao = texto;
      return null;
  }
}

/** Se a base legal cita uma norma do acervo (CLT, Lei 8.036…), o link do Planalto dela. */
async function sugerirLink(env: Env, baseLegal: string): Promise<string | undefined> {
  const escapar = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  try {
    const { results } = await env.DB
      .prepare("SELECT apelido, norma, link FROM trechos GROUP BY apelido")
      .all<{ apelido: string; norma: string; link: string }>();
    const base = semAcento(baseLegal).toLowerCase();
    for (const n of results) {
      const apelido = semAcento(n.apelido).toLowerCase();
      const numero = n.norma.match(/n[ºo°]\s*([\d.]+\d)/i)?.[1];
      const citaApelido = new RegExp(`(^|[^a-z0-9])${escapar(apelido)}([^a-z0-9]|$)`).test(base);
      const citaNumero = numero !== undefined && new RegExp(`(^|[^\\d.])${escapar(numero)}([^\\d.]|$)`).test(base);
      if ((citaApelido || citaNumero) && /^https?:\/\//.test(n.link)) return n.link.split("#")[0];
    }
  } catch {
    // sem acervo carregado: sem sugestão
  }
  return undefined;
}

function regraDe(c: Campos, id: string): { regra: Regra } | { erro: string } {
  const parametros: Record<string, unknown> =
    c.tipo === "mensal_dia" ? { dia: c.dia }
    : c.tipo === "mensal_n_dia_util" ? { n: c.n }
    : c.tipo === "anual" ? { mes: c.mes, dia: c.dia }
    : c.tipo === "datas" ? { datas: c.datas ?? [] }
    : {};
  return validarRegra({
    id, obrigacao: c.obrigacao, esfera: c.esfera, tipo: c.tipo, parametros,
    ajuste: c.ajuste ?? "nenhum", dias_uteis: c.dias_uteis ?? "nacional",
    base_legal: c.base_legal, link: c.link, observacao: c.observacao, validado: true,
  });
}

function camposDe(r: Regra): Campos {
  const p = r.parametros as Record<string, unknown>;
  const c: Campos = {
    obrigacao: r.obrigacao, esfera: r.esfera, tipo: r.tipo, ajuste: r.ajuste, dias_uteis: r.dias_uteis,
    base_legal: r.base_legal, link: r.link,
  };
  if (r.observacao) c.observacao = r.observacao;
  if (typeof p.dia === "number") c.dia = p.dia;
  if (typeof p.n === "number") c.n = p.n;
  if (typeof p.mes === "number") c.mes = p.mes;
  if (Array.isArray(p.datas)) c.datas = p.datas.map(String);
  return c;
}

async function perguntar(env: Env, chatId: number, e: Estado, aviso = ""): Promise<void> {
  const passo = e.passo as Passo;
  if (passo === "link" && e.dados.campos?.base_legal) e.dados.sugestao = await sugerirLink(env, e.dados.campos.base_legal);
  await guardar(env, chatId, e);
  const { texto, teclado } = pergunta(passo, e.dados, e.fluxo === "corrigir");
  await enviar(env, chatId, aviso ? `⚠️ ${esc(aviso)}\n\n${texto}` : texto, teclado.length ? teclado : undefined);
}

async function mostrarResumo(env: Env, chatId: number, e: Estado): Promise<void> {
  const v = regraDe(e.dados.campos ?? {}, e.dados.id ?? "novo");
  if ("erro" in v) {
    // não deveria acontecer (cada passo já foi conferido); recomeça para não gravar algo inválido
    console.error("resumo inválido:", v.erro);
    e.passo = "obrigacao";
    await perguntar(env, chatId, e, "Algo ficou incompleto; vamos refazer as perguntas.");
    return;
  }
  e.passo = "resumo";
  await guardar(env, chatId, e);
  await enviar(env, chatId, `Confira:\n\n${await cartao(env, v.regra)}`, [
    [bt("✅ Salvar", "s:salvar", e.dados.t)],
    [bt("🔁 Recomeçar", "s:recomecar", e.dados.t), bt("❌ Cancelar", "s:cancelar", e.dados.t)],
  ]);
}

async function responder(env: Env, chatId: number, e: Estado, entrada: { texto?: string; botao?: string }): Promise<void> {
  const passo = e.passo as Passo;
  const campos = { ...(e.dados.campos ?? {}) };
  const erro = aplicar(passo, campos, e.dados, entrada);
  if (erro) {
    await perguntar(env, chatId, e, erro);
    return;
  }
  e.dados.campos = campos;
  const proximo = seguinte(passo, campos);
  if (proximo === "resumo") {
    await mostrarResumo(env, chatId, e);
    return;
  }
  e.passo = proximo;
  await perguntar(env, chatId, e);
}

async function iniciarCorrecao(env: Env, chatId: number, t: string, r: Regra): Promise<void> {
  const campos = camposDe(r);
  await enviar(env, chatId, `✏️ Corrigindo <b>${esc(r.obrigacao)}</b>. Toque em <b>Manter</b> para deixar como está.`);
  await perguntar(env, chatId, { fluxo: "corrigir", passo: "obrigacao", dados: { t, id: r.id, campos, original: campos } });
}

async function salvar(env: Env, chatId: number, e: Estado): Promise<void> {
  const campos = e.dados.campos ?? {};
  if (e.fluxo === "novo") {
    const { regras } = await lerArquivo(env);
    const id = novoId(campos.obrigacao ?? "", regras.map((r) => r.id));
    const v = regraDe(campos, id);
    if ("erro" in v) throw new Error(v.erro);
    await alterarPrazos(env, `prazos: criar ${id} (via Telegram)`, conferido((texto) => {
      if (lerRegras(texto).some((r) => r.id === id)) throw new ErroRegra(`id ${id} já existe`);
      return criarNoTexto(texto, v.regra);
    }));
  } else {
    const id = e.dados.id!;
    const v = regraDe(campos, id);
    if ("erro" in v) throw new Error(v.erro);
    await alterarPrazos(env, `prazos: corrigir ${id} (via Telegram)`, conferido((texto) => substituirNoTexto(texto, id, v.regra)));
  }
  await apagarRascunho(env.DB, await chave(chatId));
  await enviar(env, chatId, SALVO);
}

// ---------------------------------------------------------------- corrigir / remover: escolher a regra

async function listar(env: Env, chatId: number, fluxo: "corrigir" | "remover", t: string): Promise<void> {
  const { regras } = await lerArquivo(env);
  if (!regras.length) {
    await apagarRascunho(env.DB, await chave(chatId));
    await enviar(env, chatId, "Não há prazos cadastrados.");
    return;
  }
  const ordem = [...regras].sort((a, b) => a.obrigacao.localeCompare(b.obrigacao, "pt-BR"));
  await guardar(env, chatId, { fluxo, passo: "escolher", dados: { t, ids: ordem.map((r) => r.id) } });
  const corta = (s: string) => (s.length > 55 ? `${s.slice(0, 54)}…` : s);
  await enviar(
    env, chatId,
    fluxo === "corrigir" ? "Qual prazo você quer corrigir?" : "Qual prazo você quer remover?",
    ordem.map((r, i) => [bt(`${r.validado ? "" : "⏳ "}${corta(r.obrigacao)}`, `e:${i}`, t)]),
  );
}

// ---------------------------------------------------------------- entradas

export async function tratarBotao(env: Env, chatId: number, callbackId: string, dados: string): Promise<void> {
  await responderBotao(env, callbackId);
  const [acao, t] = dados.split("|");
  const e = (await lerRascunho(env.DB, await chave(chatId))) as Estado | null;
  if (!e || !t || e.dados?.t !== t) {
    await enviar(env, chatId, EXPIRADO);
    return;
  }
  await executar(env, chatId, () => aoBotao(env, chatId, e, acao));
}

async function aoBotao(env: Env, chatId: number, e: Estado, acao: string): Promise<void> {
  const [grupo, valor = ""] = [acao.slice(0, acao.indexOf(":")), acao.slice(acao.indexOf(":") + 1)];
  const d = e.dados;
  const naoCabe = () => enviar(env, chatId, EXPIRADO);

  if (grupo === "m") {
    if (e.passo !== "menu") return naoCabe();
    if (valor === "validar") return mostrarPendente(env, chatId, { t: d.t, pulados: [], validadas: 0 });
    if (valor === "novo") return perguntar(env, chatId, { fluxo: "novo", passo: "obrigacao", dados: { t: d.t, campos: {} } });
    if (valor === "corrigir" || valor === "remover") return listar(env, chatId, valor, d.t);
    return naoCabe();
  }

  if (grupo === "v" && e.fluxo === "validar" && e.passo === "revisar") {
    const { regras } = await lerArquivo(env);
    const r = regras.find((x) => x.id === d.id);
    if (!r) throw new ErroRegra(SUMIU);
    if (valor === "pular") return mostrarPendente(env, chatId, { ...d, pulados: [...(d.pulados ?? []), r.id] }, regras);
    if (valor === "corrigir") return iniciarCorrecao(env, chatId, d.t, r);
    if (valor === "ok") {
      if (!r.observacao) return validar(env, chatId, d, false);
      await guardar(env, chatId, { ...e, passo: "observacao" });
      await enviar(env, chatId, `A observação ainda vale?\n<i>${esc(r.observacao)}</i>`, [
        [bt("Manter", "o:manter", d.t), bt("Apagar", "o:apagar", d.t)],
      ]);
      return;
    }
    return naoCabe();
  }

  if (grupo === "o" && e.fluxo === "validar" && e.passo === "observacao") {
    if (valor !== "manter" && valor !== "apagar") return naoCabe();
    return validar(env, chatId, d, valor === "apagar");
  }

  if (grupo === "e" && e.passo === "escolher" && (e.fluxo === "corrigir" || e.fluxo === "remover")) {
    const id = d.ids?.[Number(valor)];
    const { regras } = await lerArquivo(env);
    const r = regras.find((x) => x.id === id);
    if (!r) throw new ErroRegra(SUMIU);
    if (e.fluxo === "corrigir") return iniciarCorrecao(env, chatId, d.t, r);
    await guardar(env, chatId, { fluxo: "remover", passo: "confirmar", dados: { t: d.t, id: r.id } });
    await enviar(env, chatId, `Remover este prazo?\n\n${await cartao(env, r)}`, [
      [bt("🗑️ Sim, remover", "x:remover", d.t), bt("Cancelar", "x:cancelar", d.t)],
    ]);
    return;
  }

  if (grupo === "x" && e.fluxo === "remover" && e.passo === "confirmar") {
    if (valor === "cancelar") return cancelar(env, chatId);
    if (valor !== "remover") return naoCabe();
    const id = d.id!;
    await alterarPrazos(env, `prazos: remover ${id} (via Telegram)`, conferido((texto) => removerNoTexto(texto, id)));
    await apagarRascunho(env.DB, await chave(chatId));
    await enviar(env, chatId, SALVO);
    return;
  }

  if (grupo === "s" && e.passo === "resumo" && (e.fluxo === "novo" || e.fluxo === "corrigir")) {
    if (valor === "cancelar") return cancelar(env, chatId);
    if (valor === "salvar") return salvar(env, chatId, e);
    if (valor === "recomecar") {
      return perguntar(env, chatId, { ...e, passo: "obrigacao", dados: { ...d, campos: { ...(d.original ?? {}) } } });
    }
    return naoCabe();
  }

  if (grupo === "r" && (e.fluxo === "novo" || e.fluxo === "corrigir") && e.passo !== "resumo") {
    return responder(env, chatId, e, { botao: valor });
  }

  return naoCabe();
}

/** Texto digitado durante um fluxo é a resposta do passo. Devolve false se não há fluxo para responder. */
export async function tratarTextoGerenciar(env: Env, chatId: number, texto: string): Promise<boolean> {
  const e = (await lerRascunho(env.DB, await chave(chatId))) as Estado | null;
  if (!e || e.passo === "menu") return false; // só o menu aberto: a pergunta vai para a IA
  await executar(env, chatId, async () => {
    if ((e.fluxo === "novo" || e.fluxo === "corrigir") && e.passo !== "resumo") {
      await responder(env, chatId, e, { texto });
    } else {
      await enviar(env, chatId, `⚠️ ${USE_BOTOES}`);
    }
  });
  return true;
}
