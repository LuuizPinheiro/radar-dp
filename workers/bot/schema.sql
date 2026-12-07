-- Tabelas do bot (rodar uma vez): npx wrangler d1 execute radar-dp --remote --file schema.sql
-- A tabela "trechos" (índice FTS5 do acervo) é criada pelo workflow "Acervo".
CREATE TABLE IF NOT EXISTS updates (update_id INTEGER PRIMARY KEY, ts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS conversas (chat TEXT NOT NULL, ts INTEGER NOT NULL, pergunta TEXT NOT NULL, resposta TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS conversas_chat_ts ON conversas (chat, ts);
-- Conversa em andamento do /gerenciar (uma por chat; expira em 30 minutos).
CREATE TABLE IF NOT EXISTS rascunhos (chat TEXT PRIMARY KEY, estado TEXT NOT NULL, ts INTEGER NOT NULL);
