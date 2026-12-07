// Leitura e gravação de data/prazos.yaml pela API de conteúdo do GitHub.
// O token nunca entra em mensagens de erro nem em logs.
import type { Env } from "./tipos";

const CAMINHO = "data/prazos.yaml";
const RAMO = "main";
const TIMEOUT_MS = 10_000;

export class ErroGitHub extends Error {}

function base(env: Env): { url: string; token: string } {
  const token = (env.GH_TOKEN ?? "").trim();
  if (!token) throw new ErroGitHub("GH_TOKEN não configurado");
  return { url: `https://api.github.com/repos/${env.GH_REPO}/contents/${CAMINHO}`, token };
}

async function chamar(url: string, token: string, init: RequestInit = {}): Promise<Response> {
  try {
    return await fetch(url, {
      ...init,
      headers: {
        authorization: `Bearer ${token}`,
        accept: "application/vnd.github+json",
        "user-agent": "radar-dp-bot",
        ...(init.body ? { "content-type": "application/json" } : {}),
      },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (e) {
    const nome = e instanceof Error ? e.name : "erro";
    throw new ErroGitHub(`falha de rede ao falar com o GitHub (${nome})`);
  }
}

function deBase64(b64: string): string {
  const bin = atob(b64.replace(/\s/g, ""));
  return new TextDecoder().decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
}

function paraBase64(texto: string): string {
  const bytes = new TextEncoder().encode(texto);
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(bin);
}

export async function lerPrazos(env: Env): Promise<{ texto: string; sha: string }> {
  const { url, token } = base(env);
  const r = await chamar(`${url}?ref=${RAMO}`, token);
  if (!r.ok) throw new ErroGitHub(`GitHub respondeu HTTP ${r.status} ao ler ${CAMINHO}`);
  const dados = (await r.json()) as { content?: string; sha?: string };
  if (typeof dados.content !== "string" || typeof dados.sha !== "string") {
    throw new ErroGitHub(`resposta inesperada do GitHub ao ler ${CAMINHO}`);
  }
  return { texto: deBase64(dados.content), sha: dados.sha };
}

/** Lê, aplica `alterar` e grava; em conflito (409/422) relê e tenta mais uma vez. */
export async function alterarPrazos(env: Env, mensagem: string, alterar: (texto: string) => string): Promise<void> {
  const { url, token } = base(env);
  for (let tentativa = 1; tentativa <= 2; tentativa++) {
    const { texto, sha } = await lerPrazos(env);
    const novo = alterar(texto);
    const r = await chamar(url, token, {
      method: "PUT",
      body: JSON.stringify({ message: mensagem, content: paraBase64(novo), sha, branch: RAMO }),
    });
    if (r.ok) return;
    if ((r.status === 409 || r.status === 422) && tentativa === 1) continue;
    throw new ErroGitHub(`GitHub respondeu HTTP ${r.status} ao gravar ${CAMINHO}`);
  }
}
