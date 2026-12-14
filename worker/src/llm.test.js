import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEEPSEEK_API_BASE_DEFAULT,
  DEEPSEEK_MODEL_DEFAULT,
  callLlmJsonWithFallback,
} from './llm.js';

const simpleParse = (text) => {
  try {
    const obj = JSON.parse(text);
    if (obj && obj.ok) return { ok: true, value: obj.value };
    return { ok: false, error: 'bad_shape' };
  } catch {
    return { ok: false, error: 'bad_json' };
  }
};

test('callLlmJsonWithFallback：Gemini 成功時不觸發 DeepSeek，onUsage usedFallback=0', async () => {
  const calls = [];
  const usages = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    return new Response(JSON.stringify({
      candidates: [{ content: { parts: [{ text: '{"ok":true,"value":"from_gemini"}' }] } }],
      usageMetadata: { promptTokenCount: 100, candidatesTokenCount: 40, totalTokenCount: 140 },
    }), { status: 200 });
  };

  const out = await callLlmJsonWithFallback(
    { GEMINI_API_KEY: 'g-key', DEEPSEEK_API_KEY: 'ds-key' },
    fetchImpl,
    'hello',
    { temperature: 0.3, maxOutputTokens: 300, onUsage: (u) => usages.push(u), parse: simpleParse },
  );

  assert.equal(out.value, 'from_gemini');
  assert.equal(calls.length, 1);
  assert.ok(calls[0].url.includes('generativelanguage.googleapis.com'));
  assert.equal(usages.length, 1);
  assert.equal(usages[0].usedFallback, 0);
  assert.equal(usages[0].totalTokens, 140);
});

test('callLlmJsonWithFallback：Gemini 503 時自動切換 DeepSeek 備援並回報 usedFallback=1', async () => {
  const calls = [];
  const usages = [];
  const fetchImpl = async (url, init) => {
    calls.push({ url, init });
    if (url.includes('generativelanguage.googleapis.com')) {
      return new Response('unavailable', { status: 503 });
    }
    return new Response(JSON.stringify({
      choices: [{ message: { content: '{"ok":true,"value":"from_deepseek"}' } }],
      usage: { prompt_tokens: 120, completion_tokens: 55, total_tokens: 175 },
    }), { status: 200 });
  };

  const out = await callLlmJsonWithFallback(
    { GEMINI_API_KEY: 'g-key', DEEPSEEK_API_KEY: 'ds-key' },
    fetchImpl,
    'test prompt',
    { temperature: 0.5, maxOutputTokens: 500, onUsage: (u) => usages.push(u), parse: simpleParse },
  );

  assert.equal(out.value, 'from_deepseek');
  assert.equal(calls.length, 2);
  assert.equal(calls[1].url, `${DEEPSEEK_API_BASE_DEFAULT}/chat/completions`);
  assert.equal(calls[1].init.headers.Authorization, 'Bearer ds-key');
  const dsBody = JSON.parse(calls[1].init.body);
  assert.equal(dsBody.model, DEEPSEEK_MODEL_DEFAULT);
  assert.equal(dsBody.max_tokens, 500);
  assert.deepEqual(dsBody.response_format, { type: 'json_object' });
  assert.equal(usages.length, 1);
  assert.equal(usages[0].usedFallback, 1);
  assert.equal(usages[0].model, DEEPSEEK_MODEL_DEFAULT);
  assert.equal(usages[0].totalTokens, 175);
});

test('callLlmJsonWithFallback：Gemini 回壞 JSON 時自動切換 DeepSeek', async () => {
  let n = 0;
  const fetchImpl = async (url) => {
    n += 1;
    if (url.includes('generativelanguage.googleapis.com')) {
      return new Response(JSON.stringify({
        candidates: [{ content: { parts: [{ text: 'not json' }] } }],
      }), { status: 200 });
    }
    return new Response(JSON.stringify({
      choices: [{ message: { content: '{"ok":true,"value":"recovered"}' } }],
      usage: { prompt_tokens: 10, completion_tokens: 5, total_tokens: 15 },
    }), { status: 200 });
  };

  const out = await callLlmJsonWithFallback(
    { GEMINI_API_KEY: 'g-key', DEEPSEEK_API_KEY: 'ds-key' },
    fetchImpl,
    'prompt',
    { parse: simpleParse },
  );
  assert.equal(n, 2);
  assert.equal(out.value, 'recovered');
});

test('callLlmJsonWithFallback：未設 DEEPSEEK_API_KEY 時原樣拋出 Gemini 錯誤', async () => {
  const fetchImpl = async () => new Response('rate limited', { status: 429 });
  await assert.rejects(
    () => callLlmJsonWithFallback({ GEMINI_API_KEY: 'g-key' }, fetchImpl, 'p', { parse: simpleParse }),
    /gemini_http_429/,
  );
});

test('callLlmJsonWithFallback：未設 GEMINI_API_KEY 但有 DEEPSEEK_API_KEY 時直接走備援', async () => {
  const fetchImpl = async (url) => {
    assert.ok(url.includes('/chat/completions'));
    return new Response(JSON.stringify({
      choices: [{ message: { content: '{"ok":true,"value":"ds_only"}' } }],
      usage: { prompt_tokens: 20, completion_tokens: 10, total_tokens: 30 },
    }), { status: 200 });
  };
  const out = await callLlmJsonWithFallback(
    { DEEPSEEK_API_KEY: 'ds-key', DEEPSEEK_MODEL: 'deepseek-reasoner' },
    fetchImpl,
    'p',
    { parse: simpleParse },
  );
  assert.equal(out.value, 'ds_only');
});
