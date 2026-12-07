// Estado da conversa do /gerenciar, um por chat, guardado no D1.
export type Rascunho = {
  fluxo: "menu" | "novo" | "corrigir" | "validar" | "remover";
  passo: string;
  dados: Record<string, unknown>;
};

export const VALIDADE_MS = 30 * 60_000;

export async function lerRascunho(db: D1Database, chat: string, agora = Date.now()): Promise<Rascunho | null> {
  const linha = await db.prepare("SELECT estado, ts FROM rascunhos WHERE chat = ?").bind(chat).first<{ estado: string; ts: number }>();
  if (!linha) return null;
  if (agora - linha.ts > VALIDADE_MS) {
    await apagarRascunho(db, chat);
    return null;
  }
  try {
    return JSON.parse(linha.estado) as Rascunho;
  } catch {
    await apagarRascunho(db, chat);
    return null;
  }
}

export async function gravarRascunho(db: D1Database, chat: string, r: Rascunho, agora = Date.now()): Promise<void> {
  await db
    .prepare("INSERT INTO rascunhos (chat, estado, ts) VALUES (?, ?, ?) ON CONFLICT(chat) DO UPDATE SET estado = excluded.estado, ts = excluded.ts")
    .bind(chat, JSON.stringify(r), agora)
    .run();
}

export async function apagarRascunho(db: D1Database, chat: string): Promise<void> {
  await db.prepare("DELETE FROM rascunhos WHERE chat = ?").bind(chat).run();
}
