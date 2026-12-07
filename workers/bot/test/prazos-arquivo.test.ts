import { readFileSync, writeFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { criarNoTexto, ErroRegra, lerRegras, removerNoTexto, substituirNoTexto, validarNoTexto } from "../src/prazos/arquivo";
import type { Regra } from "../src/prazos/regras";

// No Windows o checkout vem com CRLF; o GitHub entrega LF. Os testes usam LF; o CRLF tem teste próprio.
const lf = (t: string) => t.replace(/\r\n/g, "\n");
const ENTRADA = lf(readFileSync("test/fixtures/prazos-entrada.yaml", "utf-8"));
const SAIDA = lf(readFileSync("test/fixtures/prazos-saida.yaml", "utf-8"));

const linhas = (t: string) => t.split("\n");
function diferencas(a: string, b: string): string[] {
  const la = linhas(a);
  const lb = linhas(b);
  return lb.filter((l, i) => la[i] !== l).concat(la.filter((l) => !lb.includes(l)).map((l) => `-${l}`));
}

const vale: Regra = {
  id: "vale-transporte-entrega", obrigacao: "Vale-transporte: entrega", esfera: "empregador", tipo: "mensal_n_dia_util",
  parametros: { n: 5 }, ajuste: "nenhum", dias_uteis: "salario", base_legal: "Lei 7.418/1985, art. 4º",
  link: "https://www.planalto.gov.br/ccivil_03/leis/l7418.htm", validado: true,
};

describe("edição do prazos.yaml", () => {
  it("lerRegras: lê as 9 regras atuais", () => {
    const regras = lerRegras(ENTRADA);
    expect(regras.map((r) => r.id)).toContain("fgts-digital");
    expect(regras.length).toBe(9);
  });

  it("arquivo: validar só muda a linha validado e preserva comentários", () => {
    const saida = validarNoTexto(ENTRADA, "fgts-digital", { apagarObservacao: false });
    expect(linhas(saida).length).toBe(linhas(ENTRADA).length);
    expect(diferencas(ENTRADA, saida)).toEqual(["  validado: true"]);
    expect(lerRegras(saida).find((r) => r.id === "fgts-digital")!.validado).toBe(true);
    expect(lerRegras(saida).find((r) => r.id === "esocial-periodicos")!.validado).toBe(false);
    for (const l of linhas(ENTRADA).filter((l) => l.startsWith("#"))) expect(saida).toContain(l);
  });

  it("arquivo: validar com apagarObservacao remove só a observação daquela regra", () => {
    const saida = validarNoTexto(ENTRADA, "fgts-digital", { apagarObservacao: true });
    const regras = lerRegras(saida);
    expect(regras.find((r) => r.id === "fgts-digital")!.observacao).toBeUndefined();
    expect(regras.find((r) => r.id === "dctfweb")!.observacao).toBeTruthy();
    expect(linhas(saida).length).toBe(linhas(ENTRADA).length - 1);
  });

  it("arquivo: criar, substituir e remover mantêm as outras regras idênticas", () => {
    const antes = lerRegras(ENTRADA);
    const criado = lerRegras(criarNoTexto(ENTRADA, vale));
    expect(criado.slice(0, 9)).toEqual(antes);
    expect(criado[9]).toEqual(vale);

    const novoSalario = { ...antes.find((r) => r.id === "salario")!, parametros: { n: 6 }, validado: true };
    const substituido = lerRegras(substituirNoTexto(ENTRADA, "salario", novoSalario));
    expect(substituido.map((r) => r.id)).toEqual(antes.map((r) => r.id));
    expect(substituido.find((r) => r.id === "salario")).toEqual(novoSalario);
    expect(substituido.filter((r) => r.id !== "salario")).toEqual(antes.filter((r) => r.id !== "salario"));

    const removido = lerRegras(removerNoTexto(ENTRADA, "ferias"));
    expect(removido).toEqual(antes.filter((r) => r.id !== "ferias"));
  });

  it("arquivo: id inexistente lança ErroRegra", () => {
    expect(() => validarNoTexto(ENTRADA, "nao-existe", { apagarObservacao: false })).toThrow(ErroRegra);
    expect(() => removerNoTexto(ENTRADA, "nao-existe")).toThrow(ErroRegra);
  });

  it("arquivo: texto com aspas e dois-pontos sobrevive", () => {
    const r = { ...vale, id: "x", obrigacao: 'Entrega: "guia" #1', observacao: "a: b" };
    expect(lerRegras(criarNoTexto(ENTRADA, r)).find((x) => x.id === "x")).toEqual(r);
  });

  it("arquivo: preserva quebras de linha CRLF", () => {
    const crlf = ENTRADA.replace(/\n/g, "\r\n");
    const saida = removerNoTexto(validarNoTexto(crlf, "fgts-digital", { apagarObservacao: false }), "ferias");
    expect(saida.replace(/\r\n/g, "").includes("\n")).toBe(false);
    expect(lerRegras(saida).length).toBe(8);
  });

  it("arquivo: saída igual ao fixture", () => {
    let t = validarNoTexto(ENTRADA, "fgts-digital", { apagarObservacao: true });
    t = criarNoTexto(t, vale);
    const salario = lerRegras(t).find((r) => r.id === "salario")!;
    t = substituirNoTexto(t, "salario", { ...salario, parametros: { n: 6 }, validado: true });
    t = removerNoTexto(t, "ferias");
    // Casos que o PyYAML (YAML 1.1) lê diferente: id "no" viraria False; U+0085/U+0090/U+007F são recusados.
    t = criarNoTexto(t, { ...vale, id: "no", obrigacao: "No  colado de PDF", observacao: "Off" });
    if (process.env.GRAVAR_FIXTURE) writeFileSync("test/fixtures/prazos-saida.yaml", t); // regenerar e revisar o diff
    expect(t).toBe(SAIDA);
  });
});
