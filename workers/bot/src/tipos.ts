export interface Env {
  DB: D1Database;
  SITE_URL: string;
  ASSISTENTE: string;
  GEMINI_MODELO: string;
  GROQ_MODELO: string;
  TELEGRAM_TOKEN: string;
  TELEGRAM_CHAT_IDS: string;
  WEBHOOK_SECRET: string;
  GEMINI_API_KEY?: string;
  GROQ_API_KEY?: string;
  GH_TOKEN?: string; // fine-grained, Contents: Read and write, só o repositório do projeto
  GH_REPO: string;
}

export const RODAPE = "Informativo, não substitui a publicação oficial nem orientação jurídica.";
