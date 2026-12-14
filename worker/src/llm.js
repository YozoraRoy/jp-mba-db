/**
 * llm.js — Worker 共用 LLM JSON 呼叫層（Gemini 為主、DeepSeek 為備援）。
 *
 * - 主模型：Google Gemini（`env.GEMINI_MODEL` 預設 `GEMINI_MODEL`，金鑰 `env.GEMINI_API_KEY`）。
 * - 備援模型：DeepSeek OpenAI-compatible `/chat/completions`（`env.DEEPSEEK_MODEL` 預設
 *   `deepseek-chat`，端點 `env.DEEPSEEK_API_BASE` 預設 `https://api.deepseek.com/v1`，
 *   金鑰 `env.DEEPSEEK_API_KEY`）。
 * - 觸發條件：當 Gemini 未設金鑰、HTTP 非 2xx、逾時／網路異常或回傳無法通過 `parse` 時，
 *   若已設定 `env.DEEPSEEK_API_KEY` 則自動切換 DeepSeek 備援；否則原樣拋出主模型錯誤。
 * - 用量回報：主模型回報 `usedFallback: 0`、備援模型回報 `usedFallback: 1`，
 *   皆透過 `onUsage` 統一計入站內每日 token 上限並上報 AI Control Center。
 * - 隱私紅線：錯誤訊息絕不包含 prompt／履歷原文或 API key。
 */

import { GEMINI_MODEL, GEMINI_TIMEOUT_MS } from './core.js';

export const DEEPSEEK_MODEL_DEFAULT = 'deepseek-flash';
export const DEEPSEEK_API_BASE_DEFAULT = 'https://api.deepseek.com/v1';

async function callGeminiOnce(env, fetchImpl, prompt, { temperature, maxOutputTokens, onUsage }) {
  if (!env.GEMINI_API_KEY) throw new Error('gemini_api_key_not_configured');
  const model = (typeof env.GEMINI_MODEL === 'string' && env.GEMINI_MODEL.trim())
    ? env.GEMINI_MODEL.trim()
    : GEMINI_MODEL;
  const startedAt = Date.now();
  const generationConfig = {
    responseMimeType: 'application/json',
    temperature,
    // 關閉深度思考（實測開 thinking 易撞 25 秒逾時且多耗 ~1,500 thinking tokens）。
    thinkingConfig: { thinkingBudget: 0 },
  };
  if (typeof maxOutputTokens === 'number' && maxOutputTokens > 0) {
    generationConfig.maxOutputTokens = maxOutputTokens;
  }
  const res = await fetchImpl(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY },
      body: JSON.stringify({
        contents: [{ parts: [{ text: prompt }] }],
        generationConfig,
      }),
      signal: AbortSignal.timeout(GEMINI_TIMEOUT_MS),
    },
  );
  if (!res.ok) throw new Error(`gemini_http_${res.status}`);
  const data = await res.json().catch(() => null);
  if (typeof onUsage === 'function') {
    const meta = data?.usageMetadata || {};
    const promptTokens = Number(meta.promptTokenCount) || 0;
    const completionTokens = Number(meta.candidatesTokenCount) || 0;
    const totalTokens = Number(meta.totalTokenCount) || (promptTokens + completionTokens);
    onUsage({
      model,
      usedFallback: 0,
      promptTokens,
      completionTokens,
      totalTokens,
      executionMs: Date.now() - startedAt,
    });
  }
  return data?.candidates?.[0]?.content?.parts?.map((p) => p.text || '').join('') || '';
}

async function callDeepSeekOnce(env, fetchImpl, prompt, { temperature, maxOutputTokens, onUsage }) {
  const apiKey = typeof env.DEEPSEEK_API_KEY === 'string' ? env.DEEPSEEK_API_KEY.trim() : '';
  if (!apiKey) throw new Error('deepseek_api_key_not_configured');
  const model = (typeof env.DEEPSEEK_MODEL === 'string' && env.DEEPSEEK_MODEL.trim())
    ? env.DEEPSEEK_MODEL.trim()
    : DEEPSEEK_MODEL_DEFAULT;
  const base = ((typeof env.DEEPSEEK_API_BASE === 'string' && env.DEEPSEEK_API_BASE.trim())
    ? env.DEEPSEEK_API_BASE.trim()
    : DEEPSEEK_API_BASE_DEFAULT).replace(/\/+$/, '');
  const startedAt = Date.now();
  const payload = {
    model,
    messages: [{ role: 'user', content: prompt }],
    temperature,
    response_format: { type: 'json_object' },
  };
  if (typeof maxOutputTokens === 'number' && maxOutputTokens > 0) {
    payload.max_tokens = maxOutputTokens;
  }
  const res = await fetchImpl(`${base}/chat/completions`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(GEMINI_TIMEOUT_MS),
  });
  if (!res.ok) throw new Error(`deepseek_http_${res.status}`);
  const data = await res.json().catch(() => null);
  if (typeof onUsage === 'function') {
    const usage = data?.usage || {};
    const promptTokens = Number(usage.prompt_tokens) || 0;
    const completionTokens = Number(usage.completion_tokens) || 0;
    const totalTokens = Number(usage.total_tokens) || (promptTokens + completionTokens);
    onUsage({
      model,
      usedFallback: 1,
      promptTokens,
      completionTokens,
      totalTokens,
      executionMs: Date.now() - startedAt,
    });
  }
  const content = data?.choices?.[0]?.message?.content;
  return typeof content === 'string' ? content : '';
}

/**
 * 執行主模型（Gemini），失敗且已設定 `env.DEEPSEEK_API_KEY` 時自動切換 DeepSeek 備援。
 * `parse(text)` 須回傳 `{ ok: true, ... }` 或 `{ ok: false, error: string }`。
 */
export async function callLlmJsonWithFallback(
  env,
  fetchImpl,
  prompt,
  { temperature = 0.2, maxOutputTokens, onUsage, parse },
) {
  let primaryErr = null;
  try {
    const text = await callGeminiOnce(env, fetchImpl, prompt, { temperature, maxOutputTokens, onUsage });
    const parsed = parse(text);
    if (parsed && parsed.ok) return parsed;
    primaryErr = new Error(parsed?.error || 'gemini_bad_shape');
  } catch (err) {
    primaryErr = err;
  }

  const hasDeepSeek = typeof env?.DEEPSEEK_API_KEY === 'string' && env.DEEPSEEK_API_KEY.trim().length > 0;
  if (!hasDeepSeek) {
    throw primaryErr;
  }

  const fbText = await callDeepSeekOnce(env, fetchImpl, prompt, { temperature, maxOutputTokens, onUsage });
  const fbParsed = parse(fbText);
  if (!fbParsed || !fbParsed.ok) {
    throw new Error(fbParsed?.error || 'deepseek_bad_shape');
  }
  return fbParsed;
}
