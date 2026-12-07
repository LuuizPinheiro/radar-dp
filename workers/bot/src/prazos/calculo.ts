// Cópia fiel de radar_dp/prazos/calculo.py (conferida por tests/fixtures/vencimentos.json).
// Feriados nacionais vêm do site (api/feriados.json), gerados pelo mesmo `holidays` do Python.
import type { Regra } from "./regras";

export type Feriados = Set<string>;

const MESES_A_FRENTE = 36;

const iso = (d: Date) => d.toISOString().slice(0, 10);
const data = (ano: number, mes: number, dia: number) => new Date(Date.UTC(ano, mes - 1, dia));
const somar = (d: Date, dias: number) => new Date(d.getTime() + dias * 86_400_000);
const ultimoDia = (ano: number, mes: number) => new Date(Date.UTC(ano, mes, 0)).getUTCDate();

export function diaUtil(d: string, tipo: "nacional" | "salario", feriados: Feriados): boolean {
  const semana = new Date(`${d}T00:00:00Z`).getUTCDay(); // 0 = domingo, 6 = sábado
  if (feriados.has(d) || semana === 0) return false;
  return tipo === "salario" || semana !== 6;
}

function ajustar(d: Date, r: Regra, feriados: Feriados): Date {
  if (r.ajuste === "nenhum") return d;
  const passo = r.ajuste === "antecipa" ? -1 : 1;
  while (!diaUtil(iso(d), r.dias_uteis, feriados)) d = somar(d, passo);
  return d;
}

function noMes(r: Regra, ano: number, mes: number, feriados: Feriados): Date | null {
  const ultimo = ultimoDia(ano, mes);
  const p = r.parametros as Record<string, number>;
  if (r.tipo === "mensal_dia") return ajustar(data(ano, mes, Math.min(p.dia, ultimo)), r, feriados);
  if (r.tipo === "mensal_n_dia_util") {
    let contagem = 0;
    for (let dia = 1; dia <= ultimo; dia++) {
      const d = data(ano, mes, dia);
      if (diaUtil(iso(d), r.dias_uteis, feriados) && ++contagem === p.n) return d;
    }
    return null;
  }
  if (r.tipo === "mensal_ultimo_dia_util") {
    let d = data(ano, mes, ultimo);
    while (!diaUtil(iso(d), r.dias_uteis, feriados)) d = somar(d, -1);
    return d;
  }
  if (r.tipo === "anual") {
    if (mes !== p.mes) return null;
    return ajustar(data(ano, mes, Math.min(p.dia, ultimo)), r, feriados);
  }
  return null;
}

/** Os primeiros `n` vencimentos (já ajustados) a partir de `aPartir` (AAAA-MM-DD), inclusive. */
export function proximosVencimentos(r: Regra, aPartir: string, n: number, feriados: Feriados): string[] {
  if (n <= 0 || r.tipo === "informativo") return [];
  if (r.tipo === "datas") {
    const datas = [...new Set((r.parametros.datas as string[]) ?? [])].sort();
    return datas.filter((d) => d >= aPartir).slice(0, n);
  }
  // Começa um mês antes: um vencimento do mês anterior pode ter sido prorrogado para dentro deste.
  let [ano, mes] = aPartir.split("-").map(Number);
  [ano, mes] = mes === 1 ? [ano - 1, 12] : [ano, mes - 1];
  const vencimentos: string[] = [];
  for (let i = 0; i <= MESES_A_FRENTE; i++) {
    const d = noMes(r, ano, mes, feriados);
    if (d) {
      const s = iso(d);
      if (s >= aPartir && !vencimentos.includes(s)) {
        vencimentos.push(s);
        if (vencimentos.length === n) break;
      }
    }
    [ano, mes] = mes === 12 ? [ano + 1, 1] : [ano, mes + 1];
  }
  return vencimentos.sort();
}
