// Edição do data/prazos.yaml preservando comentários e regras não tocadas.
// Cada regra é um bloco de texto que começa em "- id: …"; as edições mexem só nas linhas desse bloco.
import { parse } from "yaml";
import { validarRegra, type Regra } from "./regras";

export class ErroRegra extends Error {}

/** Trabalha sempre com LF e devolve com a quebra de linha original (o checkout no Windows usa CRLF). */
function comQuebras(texto: string, editar: (t: string) => string): string {
  const crlf = texto.includes("\r\n");
  const saida = editar(crlf ? texto.replace(/\r\n/g, "\n") : texto);
  return crlf ? saida.replace(/\n/g, "\r\n") : saida;
}

/** Todas as regras do arquivo, validadas como o Python faria. Lança Error se alguma for inválida. */
export function lerRegras(texto: string): Regra[] {
  const dados = parse(texto) ?? [];
  if (!Array.isArray(dados)) throw new Error("prazos.yaml deve ser uma lista de regras");
  const vistos = new Set<string>();
  return dados.map((item) => {
    const v = validarRegra(item);
    if ("erro" in v) throw new Error(v.erro);
    if (vistos.has(v.regra.id)) throw new Error(`Regra '${v.regra.id}': id repetido`);
    vistos.add(v.regra.id);
    return v.regra;
  });
}

/** [início, fim) das linhas do bloco da regra; o bloco termina antes do próximo "- id:", comentário ou linha em branco. */
function bloco(linhas: string[], id: string): [number, number] {
  const inicio = linhas.findIndex((l) => {
    const m = l.match(/^- id:\s*(.+?)\s*$/);
    return m !== null && m[1].replace(/^["']|["']$/g, "") === id;
  });
  if (inicio < 0) throw new ErroRegra(`Regra '${id}' não encontrada`);
  let fim = inicio + 1;
  while (fim < linhas.length && /^\s+\S/.test(linhas[fim]) && !/^\s*#/.test(linhas[fim])) fim++;
  return [inicio, fim];
}

// String JSON é escalar YAML válido entre aspas duplas. Além disso, escapa o que o PyYAML (YAML 1.1)
// recusa ou trata como quebra de linha: DEL, controles C1 (inclui U+0085), U+2028/2029, BOM, U+FFFE/FFFF.
const PYYAML_ESCAPA = /[\u007f-\u009f\u2028\u2029\ufeff\ufffe\uffff]/g;
const str = (s: string) =>
  JSON.stringify(s).replace(PYYAML_ESCAPA, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);

function parametrosYaml(r: Regra): string | null {
  const p = r.parametros;
  const pares = Object.entries(p).map(([k, v]) =>
    Array.isArray(v) ? `${k}: [${v.map((x) => str(String(x))).join(", ")}]` : `${k}: ${v}`,
  );
  return pares.length ? `{${pares.join(", ")}}` : null;
}

/** Bloco YAML de uma regra, no mesmo estilo do arquivo. */
export function blocoDaRegra(r: Regra): string[] {
  const linhas = [`- id: ${str(r.id)}`, // entre aspas: "no", "off", "010" mudariam de tipo no YAML 1.1
    `  obrigacao: ${str(r.obrigacao)}`, `  esfera: ${r.esfera}`, `  tipo: ${r.tipo}`];
  const params = parametrosYaml(r);
  if (params) linhas.push(`  parametros: ${params}`);
  linhas.push(
    `  ajuste: ${r.ajuste}`,
    `  dias_uteis: ${r.dias_uteis}`,
    `  base_legal: ${str(r.base_legal)}`,
    `  link: ${str(r.link)}`,
  );
  if (r.observacao) linhas.push(`  observacao: ${str(r.observacao)}`);
  linhas.push(`  validado: ${r.validado}`);
  return linhas;
}

export function validarNoTexto(texto: string, id: string, opcoes: { apagarObservacao: boolean }): string {
  return comQuebras(texto, (texto) => {
    const linhas = texto.split("\n");
    const [inicio, fim] = bloco(linhas, id);
    const novo: string[] = [];
    let temValidado = false;
    for (const l of linhas.slice(inicio, fim)) {
      if (opcoes.apagarObservacao && /^\s+observacao:/.test(l)) continue;
      if (/^\s+validado:/.test(l)) {
        novo.push("  validado: true");
        temValidado = true;
      } else novo.push(l);
    }
    if (!temValidado) novo.push("  validado: true");
    linhas.splice(inicio, fim - inicio, ...novo);
    return linhas.join("\n");
  });
}

export function criarNoTexto(texto: string, regra: Regra): string {
  return comQuebras(texto, (texto) => {
    const base = texto.replace(/\s+$/, "");
    return `${base}\n\n${blocoDaRegra(regra).join("\n")}\n`;
  });
}

export function substituirNoTexto(texto: string, id: string, regra: Regra): string {
  return comQuebras(texto, (texto) => {
    const linhas = texto.split("\n");
    const [inicio, fim] = bloco(linhas, id);
    linhas.splice(inicio, fim - inicio, ...blocoDaRegra({ ...regra, id }));
    return linhas.join("\n");
  });
}

export function removerNoTexto(texto: string, id: string): string {
  return comQuebras(texto, (texto) => {
    const linhas = texto.split("\n");
    const [inicio, fim] = bloco(linhas, id);
    // leva junto uma linha em branco vizinha, para não deixar buracos duplos
    const [de, ate] = linhas[fim] === "" ? [inicio, fim + 1] : inicio > 0 && linhas[inicio - 1] === "" ? [inicio - 1, fim] : [inicio, fim];
    linhas.splice(de, ate - de);
    return linhas.join("\n").replace(/\n+$/, "\n");
  });
}
