/**
 * Despertador do Radar DP: o cron da Cloudflare (pontual e gratuito) dispara o
 * workflow do boletim no GitHub Actions, cujo próprio cron costuma atrasar.
 */
export interface Env {
  GH_REPO: string; // "usuario/repositorio"
  GH_TOKEN: string; // PAT fine-grained com Actions: write só neste repositório
}

export async function dispararWorkflow(env: Env): Promise<void> {
  const url = `https://api.github.com/repos/${env.GH_REPO}/actions/workflows/boletim.yml/dispatches`;
  const resposta = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "radar-dp-despertador",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (resposta.status !== 204) {
    throw new Error(`GitHub respondeu ${resposta.status} ao disparar o workflow`);
  }
}

export default {
  async scheduled(_evento: unknown, env: Env, _ctx: unknown): Promise<void> {
    await dispararWorkflow(env);
  },
};
