import type { Env } from "./tipos";

export class ErroIA extends Error {}

const TIMEOUT = 25_000;

async function gemini(env: Env, prompt: string, json: boolean): Promise<string> {
  const r = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${env.GEMINI_MODELO}:generateContent`,
    {
      method: "POST",
      headers: { "content-type": "application/json", "x-goog-api-key": env.GEMINI_API_KEY! },
      body: JSON.stringify({
        contents: [{ role: "user", parts: [{ text: prompt }] }],
        generationConfig: { temperature: 0.2, ...(json ? { responseMimeType: "application/json" } : {}) },
      }),
      signal: AbortSignal.timeout(TIMEOUT),
    },
  );
  if (!r.ok) throw new Error(`Gemini HTTP ${r.status}`);
  const dados = (await r.json()) as { candidates?: { content?: { parts?: { text?: string }[] } }[] };
  const texto = dados.candidates?.[0]?.content?.parts?.map((p) => p.text ?? "").join("") ?? "";
  if (!texto.trim()) throw new Error("Gemini sem texto");
  return texto;
}

async function groq(env: Env, prompt: string, json: boolean): Promise<string> {
  const r = await fetch("https://api.groq.com/openai/v1/chat/completions", {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${env.GROQ_API_KEY}` },
    body: JSON.stringify({
      model: env.GROQ_MODELO,
      temperature: 0.2,
      messages: [{ role: "user", content: prompt }],
      ...(json ? { response_format: { type: "json_object" } } : {}),
    }),
    signal: AbortSignal.timeout(TIMEOUT),
  });
  if (!r.ok) throw new Error(`Groq HTTP ${r.status}`);
  const dados = (await r.json()) as { choices?: { message?: { content?: string } }[] };
  const texto = dados.choices?.[0]?.message?.content ?? "";
  if (!texto.trim()) throw new Error("Groq sem texto");
  return texto;
}

/** Gemini primeiro; Groq de reserva. Nunca inclui chaves nas mensagens de erro. */
export async function gerarIA(env: Env, prompt: string, json: boolean): Promise<string> {
  const provedores: [string, (e: Env, p: string, j: boolean) => Promise<string>][] = [];
  if (env.GEMINI_API_KEY) provedores.push(["gemini", gemini]);
  if (env.GROQ_API_KEY) provedores.push(["groq", groq]);
  for (const [nome, chamar] of provedores) {
    try {
      return await chamar(env, prompt, json);
    } catch (erro) {
      console.error(`IA ${nome} falhou:`, erro instanceof Error ? erro.message.slice(0, 80) : "erro");
    }
  }
  throw new ErroIA("Nenhum provedor de IA respondeu");
}
