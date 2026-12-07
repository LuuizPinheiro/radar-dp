// Regras de prazo (data/prazos.yaml). A validação espelha radar_dp/prazos/regras.py::_montar:
// o bot nunca grava algo que o boletim (Python) recusaria.
import { semAcento } from "../busca";

export type Tipo = "mensal_dia" | "mensal_n_dia_util" | "mensal_ultimo_dia_util" | "anual" | "datas" | "informativo";
export type Ajuste = "antecipa" | "prorroga" | "nenhum";
export type DiasUteis = "nacional" | "salario";
export type Esfera = "governo" | "empregador";

export type Regra = {
  id: string;
  obrigacao: string;
  esfera: Esfera;
  tipo: Tipo;
  parametros: Record<string, unknown>;
  ajuste: Ajuste;
  dias_uteis: DiasUteis;
  base_legal: string;
  link: string;
  validado: boolean;
  observacao?: string;
};

export const TIPOS: Record<Tipo, string[]> = {
  mensal_dia: ["dia"],
  mensal_n_dia_util: ["n"],
  mensal_ultimo_dia_util: [],
  anual: ["mes", "dia"],
  datas: ["datas"],
  informativo: [],
};
const AJUSTES: Ajuste[] = ["antecipa", "prorroga", "nenhum"];
const DIAS: DiasUteis[] = ["nacional", "salario"];
const ESFERAS: Esfera[] = ["governo", "empregador"];

const inteiro = (v: unknown, min: number, max: number) =>
  typeof v === "number" && Number.isInteger(v) && v >= min && v <= max;

/** "AAAA-MM-DD" de uma data que existe. */
export function dataIsoValida(s: unknown): boolean {
  if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

function erroParametros(tipo: Tipo, p: Record<string, unknown>): string | null {
  for (const nome of TIPOS[tipo]) if (!(nome in p)) return `parâmetro '${nome}' ausente`;
  if (tipo === "mensal_dia" && !inteiro(p.dia, 1, 31)) return "dia deve ser de 1 a 31";
  if (tipo === "mensal_n_dia_util" && !inteiro(p.n, 1, 22)) return "n deve ser de 1 a 22";
  if (tipo === "anual") {
    if (!inteiro(p.mes, 1, 12) || !inteiro(p.dia, 1, 31)) return "mes/dia inválidos";
    const mm = String(p.mes).padStart(2, "0");
    const dd = String(p.dia).padStart(2, "0");
    if (!dataIsoValida(`2024-${mm}-${dd}`)) return "data anual inexistente";
  }
  if (tipo === "datas") {
    if (!Array.isArray(p.datas)) return "datas deve ser uma lista";
    for (const d of p.datas) if (!dataIsoValida(d)) return `data inválida ${JSON.stringify(d)} (use AAAA-MM-DD)`;
  }
  return null;
}

const texto = (v: unknown) => (v === undefined || v === null ? "" : String(v)).trim();

export function validarRegra(dados: unknown): { regra: Regra } | { erro: string } {
  if (!dados || typeof dados !== "object" || Array.isArray(dados)) return { erro: "Cada regra deve ser um mapa" };
  const d = dados as Record<string, unknown>;
  const id = texto(d.id);
  if (!id) return { erro: "Regra sem id" };
  const erro = (msg: string) => ({ erro: `Regra '${id}': ${msg}` });

  const tipo = d.tipo as Tipo;
  if (!(typeof tipo === "string" && tipo in TIPOS)) return erro(`tipo desconhecido ${JSON.stringify(d.tipo)}`);
  const parametros = (d.parametros ?? {}) as Record<string, unknown>;
  if (typeof parametros !== "object" || Array.isArray(parametros)) return erro("parametros deve ser um mapa");
  const problema = erroParametros(tipo, parametros);
  if (problema) return erro(problema);
  const ajuste = (d.ajuste ?? "nenhum") as Ajuste;
  if (!AJUSTES.includes(ajuste)) return erro(`ajuste inválido ${JSON.stringify(d.ajuste)}`);
  const dias_uteis = (d.dias_uteis ?? "nacional") as DiasUteis;
  if (!DIAS.includes(dias_uteis)) return erro(`dias_uteis inválido ${JSON.stringify(d.dias_uteis)}`);
  const esfera = d.esfera as Esfera;
  if (!ESFERAS.includes(esfera)) return erro(`esfera inválida ${JSON.stringify(d.esfera)}`);
  const obrigacao = texto(d.obrigacao);
  const base_legal = texto(d.base_legal);
  const link = texto(d.link);
  if (!obrigacao) return erro("obrigacao vazia");
  if (!base_legal) return erro("base_legal vazia (nenhum prazo entra sem referência oficial)");
  if (!link.startsWith("https://") && !link.startsWith("http://")) return erro("link oficial ausente ou inválido");
  const validado = d.validado ?? false;
  if (typeof validado !== "boolean") return erro("validado deve ser true ou false");
  const observacao = texto(d.observacao);
  return {
    regra: {
      id, obrigacao, esfera, tipo, parametros: { ...parametros }, ajuste, dias_uteis, base_legal, link, validado,
      ...(observacao ? { observacao } : {}),
    },
  };
}

/** Id a partir da obrigação: minúsculas, sem acento, hífens; único entre os existentes. */
export function novoId(obrigacao: string, existentes: string[]): string {
  const base = semAcento(obrigacao).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40)
    .replace(/-+$/, "") || "prazo";
  let id = base;
  for (let i = 2; existentes.includes(id); i++) id = `${base.slice(0, 37)}-${i}`;
  return id;
}

const AJUSTE_TEXTO: Record<Ajuste, string> = {
  antecipa: "se cair em fim de semana ou feriado, antecipa",
  prorroga: "se cair em fim de semana ou feriado, prorroga",
  nenhum: "",
};

const dois = (n: unknown) => String(n).padStart(2, "0");

/** O "Quando:" em linguagem simples (mesma ideia de radar_dp/site.py::_descricao). */
export function descrever(r: Regra): string {
  const p = r.parametros;
  let base: string;
  if (r.tipo === "mensal_dia") base = `todo dia ${p.dia}`;
  else if (r.tipo === "mensal_n_dia_util") base = `${p.n}º dia útil do mês${r.dias_uteis === "salario" ? " (sábado conta)" : ""}`;
  else if (r.tipo === "mensal_ultimo_dia_util") base = "último dia útil do mês";
  else if (r.tipo === "anual") base = `todo ano em ${dois(p.dia)}/${dois(p.mes)}`;
  else if (r.tipo === "datas") {
    const datas = (p.datas as string[]) ?? [];
    base = datas.length ? `nas datas ${datas.map((d) => d.split("-").reverse().join("/")).join(", ")}` : "datas ainda não cadastradas";
  } else return "sem data fixa (só referência)";
  const ajuste = AJUSTE_TEXTO[r.ajuste];
  return ajuste ? `${base}; ${ajuste}` : base;
}
