import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { proximosVencimentos } from "../src/prazos/calculo";
import { descrever, novoId, validarRegra, type Regra } from "../src/prazos/regras";

// Mesmo arquivo usado por tests/test_vencimentos_compartilhados.py: os dois cálculos têm de bater.
const FIXTURE = JSON.parse(readFileSync("../../tests/fixtures/vencimentos.json", "utf-8")) as {
  feriados: string[];
  casos: { regra: unknown; a_partir: string; n: number; esperado: string[] }[];
};
const FERIADOS = new Set(FIXTURE.feriados);

const valida = {
  id: "x", obrigacao: "Teste", esfera: "governo", tipo: "mensal_dia", parametros: { dia: 20 },
  ajuste: "antecipa", dias_uteis: "nacional", base_legal: "Lei 1", link: "https://x.gov.br", validado: true,
};

describe("cálculo de vencimentos", () => {
  it("calculo: casos compartilhados com o Python", () => {
    expect(FIXTURE.casos.length).toBeGreaterThanOrEqual(20);
    for (const caso of FIXTURE.casos) {
      const v = validarRegra(caso.regra);
      if ("erro" in v) throw new Error(v.erro);
      expect(proximosVencimentos(v.regra, caso.a_partir, caso.n, FERIADOS), (caso.regra as Regra).id).toEqual(caso.esperado);
    }
  });
});

describe("validação de regras", () => {
  it("validarRegra: aceita regra válida com padrões", () => {
    const { ajuste, dias_uteis, ...semPadroes } = valida;
    const v = validarRegra(semPadroes);
    expect("regra" in v && v.regra.ajuste).toBe("nenhum");
    expect("regra" in v && v.regra.dias_uteis).toBe("nacional");
  });

  it("validarRegra: recusa o que o Python recusa", () => {
    const ruins: Record<string, unknown>[] = [
      { tipo: "semanal" },
      { parametros: { dia: 0 } },
      { parametros: { dia: 32 } },
      { parametros: { dia: 2.5 } },
      { tipo: "mensal_n_dia_util", parametros: { n: 23 } },
      { tipo: "anual", parametros: { mes: 2, dia: 31 } },
      { tipo: "datas", parametros: { datas: ["2027-13-01"] } },
      { base_legal: "  " },
      { link: "www.x.com" },
      { esfera: "outro" },
      { validado: "sim" },
      { ajuste: "talvez" },
      { dias_uteis: "local" },
      { obrigacao: "" },
      { id: "" },
    ];
    for (const ruim of ruins) {
      const v = validarRegra({ ...valida, ...ruim });
      expect("erro" in v, JSON.stringify(ruim)).toBe(true);
    }
  });

  it("novoId: gera slug único", () => {
    expect(novoId("Vale-Transporte: entrega", [])).toBe("vale-transporte-entrega");
    expect(novoId("Vale-Transporte: entrega", ["vale-transporte-entrega"])).toBe("vale-transporte-entrega-2");
    expect(novoId("Férias — aviso", [])).toBe("ferias-aviso");
    expect(novoId("x".repeat(80), []).length).toBeLessThanOrEqual(40);
  });

  it("descrever: frase do quando", () => {
    const v = validarRegra(valida);
    expect("regra" in v && descrever(v.regra)).toBe("todo dia 20; se cair em fim de semana ou feriado, antecipa");
  });
});
