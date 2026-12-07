import type { Env } from "./tipos";

export const AVISO_DADOS =
  "🔒 Não envie dados pessoais de funcionários (CPF, PIS etc.) para o bot. Reformule a pergunta sem esses dados.";

const CPF = /(?<![\d.])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d])/;
const PIS = /(?<![\d.])\d{3}\.?\d{5}\.?\d{2}-?\d(?![\d])/;

export function autorizado(chatId: number, env: Env): boolean {
  return env.TELEGRAM_CHAT_IDS.split(",")
    .map((s) => s.trim())
    .filter(Boolean)
    .includes(String(chatId));
}

export async function hashChat(chatId: number): Promise<string> {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(String(chatId)));
  return [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 16);
}

export function temDadoPessoal(texto: string): boolean {
  return CPF.test(texto) || PIS.test(texto);
}
