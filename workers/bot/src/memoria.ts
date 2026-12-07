export type Troca = { pergunta: string; resposta: string };

/** true só na primeira vez que o update chega (o Telegram reenvia em caso de timeout). */
export async function primeiraVez(db: D1Database, updateId: number, agora = Date.now()): Promise<boolean> {
  const r = await db
    .prepare("INSERT OR IGNORE INTO updates (update_id, ts) VALUES (?, ?)")
    .bind(updateId, agora)
    .run();
  // limpeza ocasional: updates com mais de 7 dias
  if (updateId % 50 === 0) {
    await db.prepare("DELETE FROM updates WHERE ts < ?").bind(agora - 7 * 86400_000).run();
  }
  return (r.meta.changes ?? 0) > 0;
}

export async function ultimasTrocas(db: D1Database, chat: string, n = 3): Promise<Troca[]> {
  const { results } = await db
    .prepare("SELECT pergunta, resposta FROM conversas WHERE chat = ? ORDER BY ts DESC, rowid DESC LIMIT ?")
    .bind(chat, n)
    .all<Troca>();
  return [...results].reverse();
}

export async function guardarTroca(
  db: D1Database, chat: string, pergunta: string, resposta: string, agora = Date.now(),
): Promise<void> {
  await db.prepare("INSERT INTO conversas (chat, ts, pergunta, resposta) VALUES (?, ?, ?, ?)")
    .bind(chat, agora, pergunta.slice(0, 2000), resposta.slice(0, 4000)).run();
  await db
    .prepare(
      "DELETE FROM conversas WHERE chat = ? AND rowid NOT IN " +
        "(SELECT rowid FROM conversas WHERE chat = ? ORDER BY ts DESC, rowid DESC LIMIT 3)",
    )
    .bind(chat, chat)
    .run();
}
