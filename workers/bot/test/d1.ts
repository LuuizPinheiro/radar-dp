// D1 mínimo sobre node:sqlite (só para testes). O SQLite do Node 24 tem FTS5, como o D1.
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";

type Valor = string | number | null;

class Stmt {
  constructor(private db: DatabaseSync, private sql: string, private valores: Valor[] = []) {}
  bind(...valores: Valor[]) {
    return new Stmt(this.db, this.sql, valores);
  }
  async all<T = Record<string, unknown>>() {
    const results = this.db.prepare(this.sql).all(...this.valores) as T[];
    return { results: results.map((r) => ({ ...(r as object) }) as T), success: true, meta: {} };
  }
  async first<T = Record<string, unknown>>(coluna?: string) {
    const row = this.db.prepare(this.sql).get(...this.valores) as Record<string, unknown> | undefined;
    if (!row) return null;
    return (coluna ? row[coluna] : { ...row }) as T;
  }
  async run() {
    const r = this.db.prepare(this.sql).run(...this.valores);
    return { success: true, meta: { changes: Number(r.changes) } };
  }
}

export function criarD1(sqlInicial = ""): D1Database {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync("schema.sql", "utf-8")); // vitest roda em workers/bot
  if (sqlInicial) db.exec(sqlInicial);
  const d1 = {
    prepare: (sql: string) => new Stmt(db, sql),
    batch: async (stmts: Stmt[]) => Promise.all(stmts.map((s) => s.run())),
    exec: async (sql: string) => {
      db.exec(sql);
      return { count: 0, duration: 0 };
    },
    _raw: db,
  };
  return d1 as unknown as D1Database;
}

export const SQL_TRECHOS = `
CREATE VIRTUAL TABLE trechos USING fts5(apelido, norma, rotulo, texto, link UNINDEXED, data_texto UNINDEXED,
  tokenize='unicode61 remove_diacritics 2');
INSERT INTO trechos VALUES ('CLT', 'Decreto-Lei nº 5.452 de 01/05/1943', 'Art. 130',
  'Art. 130. Após cada período de 12 (doze) meses de vigência do contrato de trabalho, o empregado terá direito a férias, na seguinte proporção: I - 30 (trinta) dias corridos, quando não houver faltado ao serviço mais de 5 (cinco) vezes; II - 24 (vinte e quatro) dias corridos, quando houver tido de 6 (seis) a 14 (quatorze) faltas;',
  'https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452', '2026-10-13');
INSERT INTO trechos VALUES ('CLT', 'Decreto-Lei nº 5.452 de 01/05/1943', 'Art. 130-A',
  'Art. 130-A. Na modalidade do regime de tempo parcial... férias proporcionais',
  'https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452', '2026-10-13');
INSERT INTO trechos VALUES ('CLT', 'Decreto-Lei nº 5.452 de 01/05/1943', 'Art. 487',
  'Art. 487. Não havendo prazo estipulado, a parte que, sem justo motivo, quiser rescindir o contrato deverá avisar a outra da sua resolução com a antecedência mínima de trinta dias.',
  'https://normas.leg.br/?urn=urn:lex:br:federal:decreto.lei:1943-05-01;5452', '2026-10-13');
INSERT INTO trechos VALUES ('CF', 'Constituição Federal de 1988', 'Art. 7º (parte 1)',
  'Art. 7º São direitos dos trabalhadores urbanos e rurais: XVII - gozo de férias anuais remuneradas com, pelo menos, um terço a mais do que o salário normal;',
  'https://www.planalto.gov.br/ccivil_03/constituicao/constituicaocompilado.htm', '2026-10-20');
`;
