// Notícias: casa a pergunta com itens recentes do boletim e lê a página oficial para confirmar.
import { semAcento } from "./busca";
import type { BoletimApi, ItemBoletim } from "./comandos";

export type ItemNoticia = ItemBoletim & { data: string };

const DOMINIOS = ["gov.br", "in.gov.br", "planalto.gov.br", "normas.leg.br", "camara.leg.br", "senado.leg.br", "stf.jus.br", "tst.jus.br"];
const DIAS = 30;
const MAX_PAGINA = 6000;

const norm = (s: string) => semAcento(s).toLowerCase();

export function dominioOficial(url: string): boolean {
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return false;
  }
  if (u.protocol !== "https:") return false;
  const host = u.hostname.toLowerCase();
  return DOMINIOS.some((d) => host === d || host.endsWith(`.${d}`));
}

/** Itens dos últimos 30 dias, ordenados por quantos termos aparecem no título/resumo. */
export function casarNoticias(boletins: BoletimApi[], termos: string[], hoje: string, max = 3): ItemNoticia[] {
  const limite = new Date(`${hoje}T00:00:00Z`).getTime() - DIAS * 86400_000;
  const chaves = [...new Set(termos.map(norm).map((t) => t.trim()).filter((t) => t.length > 2))];
  const pontuados: { item: ItemNoticia; pontos: number }[] = [];
  for (const b of boletins) {
    if (new Date(`${b.data}T00:00:00Z`).getTime() < limite) continue;
    for (const item of b.itens ?? []) {
      const alvo = norm(`${item.titulo} ${item.resumo}`);
      const pontos = chaves.filter((c) => alvo.includes(c)).length;
      if (pontos > 0) pontuados.push({ item: { ...item, data: b.data }, pontos });
    }
  }
  return pontuados.sort((a, b) => b.pontos - a.pontos).slice(0, max).map((p) => p.item);
}

const MAX_BYTES = 200_000;

/** Lê no máximo `limite` bytes do corpo (páginas do gov.br passam de 1 MB). */
async function lerInicio(r: Response, limite: number): Promise<string> {
  if (!r.body) return "";
  const leitor = r.body.getReader();
  const partes: Uint8Array[] = [];
  let total = 0;
  while (total < limite) {
    const { done, value } = await leitor.read();
    if (done) break;
    partes.push(value);
    total += value.length;
  }
  await leitor.cancel().catch(() => {});
  const tudo = new Uint8Array(total);
  let pos = 0;
  for (const p of partes) {
    tudo.set(p, pos);
    pos += p.length;
  }
  return new TextDecoder().decode(tudo.subarray(0, limite));
}

/** Texto da página oficial (sem scripts/estilos/tags). "" se não for oficial, não for HTML ou falhar. */
export async function lerPaginaOficial(url: string, ms = 6_000): Promise<string> {
  if (!dominioOficial(url)) return "";
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(ms), redirect: "follow" });
    if (!r.ok || !dominioOficial(r.url || url)) return "";
    if (!/text\/html|application\/xhtml/i.test(r.headers.get("content-type") ?? "")) return "";
    const html = await lerInicio(r, MAX_BYTES);
    return html
      .replace(/<script\b[\s\S]*?<\/script\s*>/gi, " ")
      .replace(/<style\b[\s\S]*?<\/style\s*>/gi, " ")
      .replace(/<[^>]+>/g, " ")
      .replace(/&nbsp;/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, MAX_PAGINA);
  } catch {
    return "";
  }
}
