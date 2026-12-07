// Notícias: casa a pergunta com itens recentes do boletim e lê a página oficial para confirmar.
import { semAcento } from "./busca";
import type { BoletimApi, ItemBoletim } from "./comandos";

export type ItemNoticia = ItemBoletim & { data: string };

const DOMINIOS = ["gov.br", "in.gov.br", "planalto.gov.br", "normas.leg.br", "stf.jus.br", "tst.jus.br"];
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

/** Texto da página oficial (sem scripts/estilos/tags). "" se não for oficial ou falhar. */
export async function lerPaginaOficial(url: string): Promise<string> {
  if (!dominioOficial(url)) return "";
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(10_000), redirect: "follow" });
    if (!r.ok || !dominioOficial(r.url || url)) return "";
    const html = await r.text();
    return html
      .replace(/<(script|style)\b[\s\S]*?<\/\1\s*>/gi, " ")
      .replace(/<[^>]+>/g, " ")
      .replace(/&nbsp;/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, MAX_PAGINA);
  } catch {
    return "";
  }
}
