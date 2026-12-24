import { esc } from "./telegram";
import { RODAPE, type Env } from "./tipos";

export function textoAjuda(assistente: string): string {
  return [
    `👋 Oi! Aqui é a <b>${esc(assistente)}</b>.`,
    "",
    "Pode me perguntar sobre rotinas de DP. Eu respondo citando o artigo da lei, com link para a fonte.",
    "<i>Ex.: “Quantos dias de férias tem quem faltou 10 vezes?”</i>",
    "",
    "Comandos:",
    "/hoje: boletim de hoje",
    "/prazos: próximos vencimentos",
    "/gerenciar: validar, criar, corrigir ou remover prazos",
    "/cancelar: sair do /gerenciar sem salvar",
    "/ajuda: esta mensagem",
    "",
    "🔒 Não envie dados pessoais de funcionários (CPF, PIS, nomes com salário etc.).",
    `<i>${RODAPE}</i>`,
  ].join("\n");
}

export const COMO_PERGUNTAR = [
  "💬 É só mandar: escreva a sua dúvida aqui na conversa, do jeito que você falaria.",
  "<i>Ex.: “Quantos dias de férias tem quem faltou 10 vezes?”</i>",
  "",
  "🔒 Sem nomes, CPF ou salários de funcionários.",
].join("\n");

// ---------- dados publicados pelo site (GitHub Pages) ----------

export type ItemBoletim = { titulo: string; orgao: string; fonte: string; link: string; resumo: string; na_pratica: string };
export type AlertaPrazo = { obrigacao: string; vencimento: string; limite_pratico: string; dias_uteis: number; base_legal: string; link: string };
export type BoletimApi = { data: string; itens: ItemBoletim[]; avisos: string[]; sem_fontes?: boolean; prazos: AlertaPrazo[] };
export type BoletinsApi = { gerado_em: string; boletins: BoletimApi[] };
export type PrazosApi = {
  gerado_em: string;
  proximos: { data: string; obrigacao: string; base_legal: string; link: string }[];
  em_revisao: number;
};

export async function buscarJson<T>(env: Env, caminho: "api/boletins.json" | "api/prazos.json" | "api/feriados.json"): Promise<T | null> {
  try {
    const r = await fetch(new URL(caminho, env.SITE_URL).toString(), { signal: AbortSignal.timeout(10_000) });
    if (!r.ok) return null;
    return (await r.json()) as T;
  } catch {
    return null;
  }
}

/** "2026-12-07" → "07/12" */
export function dm(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

export function hojeSaoPaulo(agora = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(agora); // AAAA-MM-DD
}

export async function cmdHoje(env: Env, hoje = hojeSaoPaulo()): Promise<string> {
  const dados = await buscarJson<BoletinsApi>(env, "api/boletins.json");
  const b = dados?.boletins?.[0];
  if (!b) return `Não consegui abrir o boletim agora. Veja no site: ${esc(env.SITE_URL)}`;

  const titulo = b.data === hoje ? `📋 <b>Boletim de hoje (${dm(b.data)})</b>` : `📋 <b>Último boletim (${dm(b.data)})</b>`;
  const linhas = [titulo, ""];
  if (b.prazos?.length) {
    linhas.push("⏰ <b>Prazos próximos</b>");
    for (const a of b.prazos) {
      linhas.push(`• ${esc(a.obrigacao)}: vence ${dm(a.vencimento)} (<a href="${esc(a.link)}">${esc(a.base_legal)}</a>)`);
    }
    linhas.push("");
  }
  const itens = b.itens ?? [];
  if (!itens.length) linhas.push(b.sem_fontes ? "Nesse dia não consegui consultar as fontes oficiais." : "Sem novidades relevantes nesse dia.");
  itens.forEach((it, i) => {
    linhas.push(`${i + 1}. <a href="${esc(it.link)}">${esc(it.titulo)}</a>`);
    if (it.na_pratica) linhas.push(`   👉 ${esc(it.na_pratica)}`);
  });
  for (const aviso of b.avisos ?? []) linhas.push(`⚠️ ${esc(aviso)}`);
  linhas.push("", `🌐 <a href="${esc(env.SITE_URL)}">Boletim completo no site</a>`, `<i>${RODAPE}</i>`);
  return linhas.join("\n");
}

export async function cmdPrazos(env: Env): Promise<string> {
  const dados = await buscarJson<PrazosApi>(env, "api/prazos.json");
  if (!dados) return `Não consegui abrir o calendário agora. Veja no site: ${esc(env.SITE_URL)}prazos/`;
  const linhas = ["⏰ <b>Próximos prazos</b> (60 dias)", ""];
  const proximos = dados.proximos ?? [];
  if (!proximos.length) linhas.push("Nenhum prazo validado nos próximos 60 dias.");
  for (const p of proximos) {
    linhas.push(`• ${dm(p.data)} — ${esc(p.obrigacao)} (<a href="${esc(p.link)}">${esc(p.base_legal)}</a>)`);
  }
  if (Number(dados.em_revisao) > 0) {
    linhas.push("", `🕵️ ${Number(dados.em_revisao)} regra(s) aguardando validação: ${esc(env.SITE_URL)}prazos-em-revisao/`);
  }
  linhas.push("", `<i>${RODAPE}</i>`);
  return linhas.join("\n");
}
