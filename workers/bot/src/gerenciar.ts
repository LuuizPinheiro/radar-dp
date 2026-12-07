// Fluxo /gerenciar (Task 6). Por enquanto só confirma o toque no botão.
import { responderBotao } from "./telegram";
import type { Env } from "./tipos";

export async function tratarBotao(env: Env, _chatId: number, callbackId: string, _dados: string): Promise<void> {
  await responderBotao(env, callbackId);
}
