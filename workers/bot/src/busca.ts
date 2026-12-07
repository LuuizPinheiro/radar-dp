// Busca no acervo (tabela FTS5 "trechos", criada pelo workflow "Acervo").

export type Trecho = {
  apelido: string;
  norma: string;
  rotulo: string;
  texto: string;
  link: string;
  data_texto: string;
};

const MAX_TERMOS = 12;
const COLUNAS = "apelido, norma, rotulo, texto, link, data_texto";

export function semAcento(texto: string): string {
  return texto.normalize("NFD").replace(/\p{M}/gu, "");
}

/** Monta uma consulta FTS5 segura: cada termo vira uma frase entre aspas, unidas por OR. */
export function consultaFts(termos: string[]): string {
  const vistos = new Set<string>();
  for (const termo of termos) {
    const limpo = semAcento(termo)
      .toLowerCase()
      .replace(/[^\p{L}\p{N} ]+/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (limpo) vistos.add(limpo);
    if (vistos.size === MAX_TERMOS) break;
  }
  return [...vistos].map((t) => `"${t}"`).join(" OR ");
}

const NORMAS: Record<string, string> = { clt: "CLT", cf: "CF", constituicao: "CF" };
const REF = /\bart(?:igo)?\.?\s*(\d{1,4})\s*(?:º|°|o\b)?(?:\s*-\s*([a-z])\b)?(?:[^\n?.]{0,12}?\bd[aoe]\s+(clt|cf|constitui[cç][aã]o))?/giu;

export function referenciasDiretas(pergunta: string): { apelido?: string; artigo: string }[] {
  const refs: { apelido?: string; artigo: string }[] = [];
  for (const m of pergunta.matchAll(REF)) {
    const n = Number(m[1]);
    let artigo = n <= 9 ? `Art. ${n}º` : `Art. ${n}`;
    if (m[2]) artigo += `-${m[2].toUpperCase()}`;
    const norma = m[3] ? NORMAS[semAcento(m[3]).toLowerCase()] : undefined;
    refs.push(norma ? { apelido: norma, artigo } : { artigo });
  }
  return refs.slice(0, 3);
}

export async function buscar(db: D1Database, termos: string[], pergunta: string, k = 8): Promise<Trecho[]> {
  const consulta = consultaFts(termos);
  const refs = referenciasDiretas(pergunta);
  if (!consulta && !refs.length) return [];

  const achados: Trecho[] = [];
  const chave = (t: Trecho) => `${t.apelido}|${t.rotulo}`;
  const adicionar = (lista: Trecho[]) => {
    for (const t of lista) {
      if (achados.length < k && !achados.some((a) => chave(a) === chave(t))) achados.push(t);
    }
  };

  try {
    for (const ref of refs) {
      const sql = `SELECT ${COLUNAS} FROM trechos WHERE (rotulo = ? OR rotulo LIKE ?)` +
        (ref.apelido ? " AND apelido = ?" : "") + " LIMIT 3";
      const valores = [ref.artigo, `${ref.artigo} (parte%`, ...(ref.apelido ? [ref.apelido] : [])];
      const { results } = await db.prepare(sql).bind(...valores).all<Trecho>();
      adicionar(results);
    }
    if (consulta) {
      const { results } = await db
        .prepare(`SELECT ${COLUNAS} FROM trechos WHERE trechos MATCH ? ORDER BY bm25(trechos, 5.0, 1.0, 3.0, 1.0) LIMIT ?`)
        .bind(consulta, k)
        .all<Trecho>();
      adicionar(results);
    }
  } catch (erro) {
    // ex.: índice ainda não criado pelo workflow "Acervo"
    console.error("busca no acervo falhou:", erro instanceof Error ? erro.message : "erro");
    return achados;
  }
  return achados;
}
