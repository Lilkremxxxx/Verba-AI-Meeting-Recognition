/** The user's own AI account. It lives in this browser only and goes along with each request that needs it. */
export type LlmProvider = "gemini" | "openai" | "deepseek" | "openrouter";

export interface LlmAccount {
  provider: LlmProvider;
  api_key: string;
  model: string;
}

export const LLM_PROVIDERS: Record<LlmProvider, { name: string; keyPage: string }> = {
  gemini: { name: "Google Gemini", keyPage: "https://aistudio.google.com/apikey" },
  openai: { name: "OpenAI", keyPage: "https://platform.openai.com/api-keys" },
  deepseek: { name: "DeepSeek", keyPage: "https://platform.deepseek.com/api_keys" },
  openrouter: { name: "OpenRouter", keyPage: "https://openrouter.ai/settings/keys" },
};

/** One per Verba user, so that the next person on a shared browser does not spend someone else's credit. */
function storageKey(): string {
  const user = JSON.parse(localStorage.getItem("verba_user") ?? "null");
  return `verba_llm:${user?.id ?? ""}`;
}

export function readLlmAccount(): LlmAccount | null {
  try {
    const account = JSON.parse(localStorage.getItem(storageKey()) ?? "null");
    return account?.provider in LLM_PROVIDERS && account.api_key && account.model ? account : null;
  } catch {
    return null;
  }
}

export function saveLlmAccount(account: LlmAccount) {
  localStorage.setItem(storageKey(), JSON.stringify(account));
}

export function forgetLlmAccount() {
  localStorage.removeItem(storageKey());
}
