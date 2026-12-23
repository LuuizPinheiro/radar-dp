/**
 * Despertador do Radar DP: o cron da Cloudflare (pontual e gratuito) dispara o
 * workflow do boletim no GitHub Actions, cujo próprio cron costuma atrasar horas.
 * Roda mais de uma vez por manhã; se o boletim do dia já saiu, não faz nada.
 */
export interface Env {
  GH_REPO: string; // "usuario/repositorio"
  GH_TOKEN: string; // PAT fine-grained com Actions: write só neste repositório
}

const API = "https://api.github.com/repos";

/** Tira do token o que o terminal do Windows gruda ao colar (marcas de colagem, espaços, controles). */
export function limparToken(token: string): string {
  return token.replace(/\u001b?\[\d+~/g, "").replace(/[^\x21-\x7e]/g, "");
}

function chamar(env: Env, caminho: string, init: RequestInit = {}): Promise<Response> {
  return fetch(`${API}/${env.GH_REPO}${caminho}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${limparToken(env.GH_TOKEN)}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "radar-dp-despertador",
      "Content-Type": "application/json",
      ...(init.headers as Record<string, string> | undefined),
    },
    signal: AbortSignal.timeout(15_000),
  });
}

export async function dispararWorkflow(env: Env): Promise<void> {
  const resposta = await chamar(env, "/actions/workflows/boletim.yml/dispatches", {
    method: "POST",
    body: JSON.stringify({ ref: "main" }),
  });
  if (resposta.status !== 204) {
    throw new Error(`GitHub respondeu ${resposta.status} ao disparar o workflow`);
  }
}

/** true só quando dá para ter certeza de que o boletim do dia já saiu; na dúvida, dispara. */
export async function jaEnviado(env: Env, agora: Date): Promise<boolean> {
  const dia = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(agora);
  try {
    const r = await chamar(env, `/contents/data/boletins/${dia}.json?ref=main`, {
      headers: { Accept: "application/vnd.github.raw+json" },
    });
    if (!r.ok) return false;
    const b = (await r.json()) as { enviado_telegram?: boolean; enviado_email?: boolean };
    return b.enviado_telegram === true && b.enviado_email === true;
  } catch {
    return false;
  }
}

export default {
  async scheduled(evento: { scheduledTime?: number }, env: Env, _ctx: unknown): Promise<void> {
    if (await jaEnviado(env, new Date(evento.scheduledTime ?? Date.now()))) {
      console.log("boletim de hoje já enviado");
      return;
    }
    await dispararWorkflow(env);
    console.log("boletim disparado");
  },
};
