/**
 * mock.js — Issue #25 Phase 3（3A）模擬口試端點（Worker 側）。
 *
 * 規格：Issue #25 ＋ Roy 審查留言 7579893476。
 * - Google 登入限定；D1 mock_interview_usage 會話制 quota：每日 1 場 AND 每月 3 場
 *   同時成立（AND 解讀，待 Roy 複核）；每場上限 6 輪；文字優先，MVP 不用付費 STT。
 * - 模型鐵律：gemini-3.8-flash＋thinkingBudget: 0（gemini-2.5-flash 在此專案跑不動，
 *   #35 已證實）；逾時 25 秒；金鑰走 x-goog-api-key header，絕不在 URL query；
 *   Gemini 失敗回 502 且不計用量、不扣輪次；每 call 經 reportUsageToControlCenter
 *   上報（agent 'mock-interview'，見接線規格）。
 * - 第一題必從 data/interview.json 題庫出（該校 schoolQuestions 有題先用，否則通用題），
 *   不憑空編題；之後每輪由 Gemini 依學校面試形式＋研究主題＋對話歷程生成追問＋簡短回饋，
 *   第 6 輪結束給總結建議。
 * - 站內每日 token 總量上限：D1 mock_interview_token_usage 計數器＋env MOCK_DAILY_TOKEN_CAP。
 *
 * 注意：本檔刻意不改 index.js（與另一路併行，總協調員統一接線），因此 envOr /
 * jsonResponse / parseCookies / checkOrigin / getSession 這幾個小工具是 index.js
 * 同名函式的複製品（行為一致）。接線後若要統一，請把共用工具抽到 core.js 再由兩邊引用，
 * 勿在 mock.js 內改行為。
 *
 * 路由（由總協調員在 index.js 接線，本檔不含路由）：
 * - POST /api/prep/interview/mock → handleMockInterview
 * - GET  /api/prep/interview/usage → handleMockInterviewUsage
 */
import {
  FETCH_TIMEOUT_MS,
  GEMINI_MODEL,
  GEMINI_TIMEOUT_MS,
  SITE_ORIGIN_DEFAULT,
  isSessionRevoked,
  newUuid,
  todayJst,
  verifySessionJwt,
} from './core.js';
import { getMonthlyBonus } from './submissions.js';

/** 會話制 quota：每日 1 場 AND 每月 3 場（AND 解讀，待 Roy 複核）。 */
export const MOCK_DAILY_LIMIT = 1;
export const MOCK_MONTHLY_LIMIT = 3;
/** 每場上限輪數（伺服器端以會話列強制，超了回 400）。 */
export const MOCK_MAX_ROUNDS = 6;
/** 研究主題長度上限（字元數，trim 後計算；同教授配對 500 字）。 */
export const MOCK_MAX_TOPIC_LEN = 500;
/** 單輪回答長度上限（字元數；口頭回答約 1–2 分鐘約 300–400 字，1,000 字已寬鬆）。 */
export const MOCK_MAX_ANSWER_LEN = 1000;
/** 歷程截斷：prompt 只帶最近 3 輪，且每輪回答截短至 300 字（控成本用，見回報成本估算）。 */
export const MOCK_HISTORY_ROUNDS_KEPT = 3;
export const MOCK_HISTORY_ANSWER_CHARS = 300;
/** 單次 Gemini 輸出上限 token（回饋 80 字＋追問／總結 300 字內，400 token 有餘裕）。 */
export const MOCK_MAX_OUTPUT_TOKENS = 400;
/** 追問溫度：面試追問需依考生回答變化，0.7（教授配對用 0.2 求穩定，此處不適用）。 */
export const MOCK_TEMPERATURE = 0.7;
/** 站內每日 token 總量上限預設值（見下方說明）。 */
export const MOCK_DAILY_TOKEN_CAP_DEFAULT = 200000;
/**
 * 預設 200,000 token／天 ≈ 62 場完整 6 輪口試（實測 prompt：每場 input 約 2,500 token、
 * output 約 800 token，合計約 3,200 token，見回報成本估算），以現行費率約 NT$9.3／天
 * 最大曝險。現有訂閱者僅 2 人（每日最多 2 場），此上限遠高於合理用量，純為防失控的
 * 安全閥；訂閱量成長後以 env MOCK_DAILY_TOKEN_CAP 調高。
 */
export const INTERVIEW_JSON_URL_DEFAULT = 'https://mba.vestential.com/data/interview.json';
export const INTERVIEW_JSON_CACHE_TTL_MS = 10 * 60 * 1000;

const SESSION_COOKIE = 'mba_session';
const MOCK_ID_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;

// ---------------------------------------------------------------------------
// 小工具（複製自 index.js，見檔頭說明）
// ---------------------------------------------------------------------------

function envOr(env, key, fallback) {
  return env[key] ?? fallback;
}

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', ...extraHeaders },
  });
}

function parseCookies(request) {
  const out = {};
  const header = request.headers.get('Cookie') || '';
  for (const part of header.split(';')) {
    const i = part.indexOf('=');
    if (i > 0) {
      try {
        out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
      } catch { /* 畸形 cookie 值跳過該項，不拋錯 */ }
    }
  }
  return out;
}

/** CSRF：寫入端點檢查 Origin === https://mba.vestential.com（同 index.js checkOrigin）。 */
function checkOrigin(request, siteOrigin) {
  return request.headers.get('Origin') === siteOrigin;
}

async function getSession(env, request) {
  const cookies = parseCookies(request);
  const token = cookies[SESSION_COOKIE];
  if (!token) return null;
  let payload;
  try {
    payload = await verifySessionJwt(token, [env.SESSION_SECRET, env.SESSION_SECRET_PREV]);
  } catch {
    return null;
  }
  const row = await env.DB.prepare(
    'SELECT * FROM subscriptions WHERE google_sub = ?',
  ).bind(payload.sub).first();
  if (!row || isSessionRevoked(payload, row)) return null;
  return { payload, row };
}

async function requireSession(env, request) {
  const session = await getSession(env, request);
  if (!session) return { error: jsonResponse({ error: 'unauthorized' }, 401) };
  return { session };
}

// ---------------------------------------------------------------------------
// interview.json 抓取（比照 index.js fetchFacultyPapersJson：Cache API 10 分鐘＋
// 記憶體備援；須為合法 JSON 且含 schools 與 genericQuestions 陣列）
// ---------------------------------------------------------------------------

let interviewMemoryCache = new Map(); // url → { at, data }

export async function fetchInterviewJson(fetchImpl, url, opts = {}) {
  const cache = opts.cache === undefined
    ? (typeof caches !== 'undefined' ? caches.default : null)
    : opts.cache;
  const fetchFresh = async () => {
    const res = await fetchImpl(url, { signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
    if (!res.ok) throw new Error(`interview_json_http_${res.status}`);
    const data = await res.json();
    if (!data || !Array.isArray(data.schools) || !Array.isArray(data.genericQuestions)) {
      throw new Error('interview_json_bad_shape');
    }
    return data;
  };
  if (cache) {
    const cached = await cache.match(url).catch(() => null);
    if (cached) {
      const data = await cached.json().catch(() => null);
      if (data && Array.isArray(data.schools) && Array.isArray(data.genericQuestions)) return data;
    }
    const data = await fetchFresh();
    try {
      const headers = new Headers({ 'Cache-Control': `public, max-age=${INTERVIEW_JSON_CACHE_TTL_MS / 1000}` });
      await cache.put(url, new Response(JSON.stringify(data), { headers }));
    } catch { /* 快取寫入失敗不視為錯誤 */ }
    return data;
  }
  const now = Date.now();
  const hit = interviewMemoryCache.get(url);
  if (hit && now - hit.at < INTERVIEW_JSON_CACHE_TTL_MS) return hit.data;
  const data = await fetchFresh();
  interviewMemoryCache.set(url, { at: now, data });
  return data;
}

// ---------------------------------------------------------------------------
// 請求校驗（純函式，可單元測試）
// ---------------------------------------------------------------------------

export function validateMockStartRequest(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    return { ok: false, error: 'invalid_body' };
  }
  if (typeof input.schoolId !== 'string' || !MOCK_ID_RE.test(input.schoolId)) {
    return { ok: false, error: 'invalid_school_id' };
  }
  let researchTopic = '';
  if (input.researchTopic !== undefined && input.researchTopic !== null) {
    if (typeof input.researchTopic !== 'string') return { ok: false, error: 'invalid_topic' };
    researchTopic = input.researchTopic.trim();
    if (researchTopic.length > MOCK_MAX_TOPIC_LEN) return { ok: false, error: 'topic_too_long' };
  }
  return { ok: true, value: { schoolId: input.schoolId, researchTopic } };
}

export function validateMockAnswerRequest(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    return { ok: false, error: 'invalid_body' };
  }
  if (typeof input.sessionId !== 'string' || input.sessionId.length === 0) {
    return { ok: false, error: 'invalid_session_id' };
  }
  if (typeof input.answer !== 'string' || input.answer.trim().length === 0) {
    return { ok: false, error: 'invalid_answer' };
  }
  const answer = input.answer.trim();
  if (answer.length > MOCK_MAX_ANSWER_LEN) return { ok: false, error: 'answer_too_long' };
  return { ok: true, value: { sessionId: input.sessionId, answer } };
}

// ---------------------------------------------------------------------------
// 題庫挑選與面試形式
// ---------------------------------------------------------------------------

/** 該校 schoolQuestions 有題先用，否則從通用題隨機挑一題（不憑空編題）。 */
export function pickFirstQuestion(interviewData, schoolId) {
  const school = (interviewData.schools || []).find((s) => s.schoolId === schoolId);
  const schoolQuestions = school && Array.isArray(school.schoolQuestions) ? school.schoolQuestions : [];
  if (schoolQuestions.length > 0) {
    return { question: schoolQuestions[0], source: 'school' };
  }
  const generic = interviewData.genericQuestions || [];
  if (generic.length === 0) throw new Error('interview_no_questions');
  const rand = crypto.getRandomValues(new Uint32Array(1))[0] / 2 ** 32;
  return { question: generic[Math.floor(rand * generic.length)], source: 'generic' };
}

/** 依學校面試語言決定出題語言：日本語／英語／預設繁體中文。回傳 { lang, label }。 */
export function selectInterviewLanguage(format) {
  const language = (format && typeof format.language === 'string' ? format.language : '');
  if (/English|英語/i.test(language)) return { lang: 'en', label: 'English' };
  if (/日本語|日文|Japanese/i.test(language)) return { lang: 'ja', label: '日本語' };
  return { lang: 'zh', label: '繁體中文' };
}

/** 從題庫取該校 question 文字（英文面試用 questionEn，否則 question）。 */
export function questionText(question, lang) {
  if (!question || typeof question !== 'object') return '';
  if (lang === 'en' && typeof question.questionEn === 'string' && question.questionEn.trim()) {
    return question.questionEn.trim();
  }
  return typeof question.question === 'string' ? question.question.trim() : '';
}

/** 面試形式摘要（mode／duration／language／participants；缺漏者寫「未註明」，不編造）。 */
export function describeInterviewFormat(format) {
  if (!format || typeof format !== 'object') return '未註明（依一般 MBA 面試進行）';
  const parts = [];
  const modeMap = { onsite: '實體面試', online: '線上面試', both: '實體或線上面試', unknown: '未註明' };
  if (typeof format.mode === 'string' && format.mode) {
    parts.push(`形式：${modeMap[format.mode] || format.mode}`);
  }
  if (typeof format.language === 'string' && format.language) parts.push(`語言：${format.language}`);
  if (typeof format.durationMinutes === 'number') parts.push(`時間：約 ${format.durationMinutes} 分鐘`);
  if (typeof format.participants === 'string' && format.participants) {
    parts.push(`面試官：${format.participants}`);
  }
  return parts.length > 0 ? parts.join('；') : '未註明（依一般 MBA 面試進行）';
}

// ---------------------------------------------------------------------------
// Gemini prompt 與回應解析
// ---------------------------------------------------------------------------

/**
 * 組裝追問／總結 prompt。turns 為已完成輪次（最近 MOCK_HISTORY_ROUNDS_KEPT 輪，
 * 每輪回答截短至 MOCK_HISTORY_ANSWER_CHARS 字）；final=true 時要求總結而非追問。
 */
export function buildMockInterviewPrompt({ schoolId, format, topic, turns, round, maxRounds, final, langLabel }) {
  const historyText = (turns || []).length === 0
    ? '（尚無對話歷程）'
    : turns.map((t) => {
      const a = typeof t.a === 'string' && t.a.length > MOCK_HISTORY_ANSWER_CHARS
        ? t.a.slice(0, MOCK_HISTORY_ANSWER_CHARS) + '（已截短）'
        : t.a;
      return `第${t.round}輪\nQ：${t.q}\nA：${a}\n回饋：${t.f || '—'}`;
    }).join('\n');
  const topicLine = topic ? `研究主題：${topic}` : '研究主題：未提供';
  const taskLine = final
    ? '這是最後一輪。請先給本輪回答的簡短回饋，再給整場模擬口試的總結建議（優勢、待加強之處、具體改進建議，300 字以內），不要再出新題目。'
    : '請先給本輪回答的簡短回饋（80 字以內，具體指出好與待改進之處），再依考生回答的具體內容出一道追問（面試官口吻，一題就好，不可與先前問題重複，不可編造考生沒提過的經歷）。';
  return [
    `你是一位日本 MBA／MOT 入學面試的模擬面試官，正在為考生進行 ${schoolId} 的模擬口試。`,
    `面試形式：${describeInterviewFormat(format)}`,
    topicLine,
    `目前是第 ${round} 輪，共 ${maxRounds} 輪。`,
    '對話歷程：',
    historyText,
    taskLine,
    `請以${langLabel}出題與回饋，並只回傳 JSON，不要有其他文字。`,
    final
      ? '格式：{"feedback": "本輪回饋", "summary": "整場總結建議"}'
      : '格式：{"feedback": "本輪回饋", "question": "下一道追問"}',
  ].join('\n');
}

/**
 * 解析 Gemini 回傳的 JSON（圍欄容忍）。final=false 要求 feedback＋question；
 * final=true 要求 feedback＋summary。格式不符回 { ok:false, error }（呼叫端回 502）。
 */
export function parseGeminiMockResponse(text, { final = false } = {}) {
  if (typeof text !== 'string' || text.trim().length === 0) {
    return { ok: false, error: 'gemini_empty_response' };
  }
  let raw = text.trim();
  const fenced = /^```(?:json)?\s*([\s\S]*?)\s*```$/m.exec(raw);
  if (fenced) raw = fenced[1];
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { ok: false, error: 'gemini_bad_json' };
  }
  if (!parsed || typeof parsed !== 'object' || typeof parsed.feedback !== 'string' || !parsed.feedback.trim()) {
    return { ok: false, error: 'gemini_bad_shape' };
  }
  const feedback = parsed.feedback.trim();
  if (final) {
    if (typeof parsed.summary !== 'string' || !parsed.summary.trim()) {
      return { ok: false, error: 'gemini_bad_shape' };
    }
    return { ok: true, feedback, summary: parsed.summary.trim() };
  }
  if (typeof parsed.question !== 'string' || !parsed.question.trim()) {
    return { ok: false, error: 'gemini_bad_shape' };
  }
  return { ok: true, feedback, question: parsed.question.trim() };
}

/**
 * 呼叫 Gemini 生成追問＋回饋（或總結）。金鑰走 x-goog-api-key header，絕不在 URL query；
 * thinkingBudget: 0（#35 教訓：開 thinking 易撞 25 秒逾時）；逾時 25 秒；
 * 金鑰未設或呼叫失敗時 throw（呼叫端回 502 且不計用量、不扣輪次）。
 * opts.onUsage 收到 usageMetadata token 數（呼叫端用於站內 token 上限與 control center 上報）。
 */
export async function callGeminiMockInterview(env, fetchImpl, prompt, opts = {}) {
  if (!env.GEMINI_API_KEY) throw new Error('gemini_api_key_not_configured');
  const model = (typeof env.GEMINI_MODEL === 'string' && env.GEMINI_MODEL.trim())
    ? env.GEMINI_MODEL.trim()
    : GEMINI_MODEL;
  const startedAt = Date.now();
  const res = await fetchImpl(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY },
      body: JSON.stringify({
        contents: [{ parts: [{ text: prompt }] }],
        generationConfig: {
          responseMimeType: 'application/json',
          temperature: MOCK_TEMPERATURE,
          maxOutputTokens: MOCK_MAX_OUTPUT_TOKENS,
          // 關閉深度思考（#35：35 教授 prompt 開 thinking 需 18.7s 易撞逾時，
          // thinkingBudget=0 降至 ~9s 且省 ~1,500 thinking tokens）。
          thinkingConfig: { thinkingBudget: 0 },
        },
      }),
      signal: AbortSignal.timeout(GEMINI_TIMEOUT_MS),
    },
  );
  if (!res.ok) throw new Error(`gemini_http_${res.status}`);
  const data = await res.json().catch(() => null);
  if (typeof opts.onUsage === 'function') {
    const meta = data?.usageMetadata || {};
    const promptTokens = Number(meta.promptTokenCount) || 0;
    const completionTokens = Number(meta.candidatesTokenCount) || 0;
    const totalTokens = Number(meta.totalTokenCount) || (promptTokens + completionTokens);
    opts.onUsage({
      model,
      usedFallback: 0,
      promptTokens,
      completionTokens,
      totalTokens,
      executionMs: Date.now() - startedAt,
    });
  }
  const text = data?.candidates?.[0]?.content?.parts?.map((p) => p.text || '').join('') || '';
  const parsed = parseGeminiMockResponse(text, { final: !!opts.final });
  if (!parsed.ok) throw new Error(parsed.error);
  return parsed;
}

// ---------------------------------------------------------------------------
// D1 用量／會話／token 計數器
// ---------------------------------------------------------------------------

async function getDailyUsage(db, googleSub, today) {
  const row = await db.prepare(
    'SELECT count FROM mock_interview_usage WHERE google_sub = ? AND date_jst = ?',
  ).bind(googleSub, today).first();
  return row ? Number(row.count) : 0;
}

async function getMonthlyUsage(db, googleSub, month) {
  const row = await db.prepare(
    'SELECT COALESCE(SUM(count), 0) AS n FROM mock_interview_usage WHERE google_sub = ? AND month_jst = ?',
  ).bind(googleSub, month).first();
  return row ? Number(row.n) : 0;
}

/**
 * 用量＋1 的預備陳述（不執行，供 start 以 db.batch 與會話 INSERT 包成原子操作；
 * D1 batch 全成功或全失敗，INSERT 失敗時額度不被誤扣）。
 */
function usageIncrementStatement(db, googleSub, today, month) {
  return db.prepare(
    `INSERT INTO mock_interview_usage (google_sub, date_jst, month_jst, count)
     VALUES (?, ?, ?, 1)
     ON CONFLICT(google_sub, date_jst) DO UPDATE SET count = count + 1`,
  ).bind(googleSub, today, month);
}

async function getTodayTokens(db, today) {
  const row = await db.prepare(
    'SELECT total_tokens FROM mock_interview_token_usage WHERE date_jst = ?',
  ).bind(today).first();
  return row ? Number(row.total_tokens) : 0;
}

async function addTodayTokens(db, today, tokens) {
  if (!tokens || tokens <= 0) return;
  await db.prepare(
    `INSERT INTO mock_interview_token_usage (date_jst, total_tokens)
     VALUES (?, ?)
     ON CONFLICT(date_jst) DO UPDATE SET total_tokens = total_tokens + excluded.total_tokens`,
  ).bind(today, tokens).run();
}

function dailyTokenCap(env) {
  const raw = Number(envOr(env, 'MOCK_DAILY_TOKEN_CAP', MOCK_DAILY_TOKEN_CAP_DEFAULT));
  return Number.isFinite(raw) && raw > 0 ? Math.floor(raw) : MOCK_DAILY_TOKEN_CAP_DEFAULT;
}

// 站內每日 token 上限告警去重：同一 JST 日期只寄一次（模組級記憶體快取，
// 與既有 jwksCache／interviewMemoryCache 同一做法；Worker 實例重啟後
// 最多重寄一次，換取不新增 D1 表）。
let tokenCapAlertSentDates = new Set();

/**
 * 站內 token 上限觸發時寄告警：沿用 #19 機制（buildAlertEmail＋index.js sendAlert，
 * 經 opts.sendAlert 注入，與 reportUsage 同一注入模式，避免 mock.js↔index.js
 * 循環 import；寄到 ALERT_TO／預設 mba@vestential.com）。
 * 同一日第二次觸發不重寄；未注入 sendAlert 時不做事（回 false）。
 */
export async function maybeSendTokenCapAlert(env, fetchImpl, today, opts = {}) {
  if (tokenCapAlertSentDates.has(today)) return false;
  const sendAlert = opts.sendAlert;
  if (typeof sendAlert !== 'function') return false;
  tokenCapAlertSentDates.add(today);
  try {
    await sendAlert(env, fetchImpl, '模擬口試站內每日 token 上限',
      `模擬口試站內每日 token 用量已達上限（MOCK_DAILY_TOKEN_CAP=${dailyTokenCap(env)}），${today} 起的新開場與回答將回 429 site_daily_token_limit，直到明日 JST 0 時重置。`);
  } catch (e) {
    console.error(`[mock] token cap alert failed: ${e.message}`);
  }
  return true;
}

/**
 * 非阻塞排程 token 上限告警：429 回應不等待寄信完成。
 * 有 ctx.waitUntil 時交給 Worker 生命週期保活；沒有時 fire-and-forget
 * （maybeSendTokenCapAlert 內部已 catch，Promise 不會 unhandled reject）。
 */
function scheduleTokenCapAlert(env, fetchImpl, today, opts = {}) {
  const p = maybeSendTokenCapAlert(env, fetchImpl, today, { sendAlert: opts.sendAlert });
  if (opts.ctx && typeof opts.ctx.waitUntil === 'function') opts.ctx.waitUntil(p);
  return p;
}

// 每月獎勵場次來自 3B 投稿審核（核准投稿每篇＋5 場，見 submissions.js）。
async function getUsageCounts(env, googleSub, now) {
  const today = todayJst(now);
  const month = today.slice(0, 7);
  const dailyUsed = await getDailyUsage(env.DB, googleSub, today);
  const monthlyUsed = await getMonthlyUsage(env.DB, googleSub, month);
  const bonusMonth = await getMonthlyBonus(env, googleSub, month);
  return {
    today,
    month,
    dailyUsed,
    monthlyUsed,
    bonusMonth,
    remainingToday: Math.max(0, MOCK_DAILY_LIMIT - dailyUsed),
    remainingMonth: Math.max(0, MOCK_MONTHLY_LIMIT + bonusMonth - monthlyUsed),
  };
}

// ---------------------------------------------------------------------------
// POST /api/prep/interview/mock — { action:'start' | 'answer' }
// ---------------------------------------------------------------------------

export async function handleMockInterview(env, request, opts = {}) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const googleSub = session.payload.sub;

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  if (body.action !== 'start' && body.action !== 'answer') {
    return jsonResponse({ error: 'invalid_action' }, 400);
  }
  const now = opts.now || new Date();
  const fetchImpl = opts.fetchImpl || fetch;
  const interviewUrl = envOr(env, 'INTERVIEW_JSON_URL', INTERVIEW_JSON_URL_DEFAULT);

  if (body.action === 'start') {
    const validated = validateMockStartRequest(body);
    if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
    const { schoolId, researchTopic } = validated.value;

    let interviewData;
    try {
      interviewData = await fetchInterviewJson(fetchImpl, interviewUrl, { cache: opts.cache });
    } catch (e) {
      console.error(`[mock] interview.json fetch failed: ${e.message}`);
      return jsonResponse({ error: 'interview_data_unavailable' }, 502);
    }
    const school = (interviewData.schools || []).find((s) => s.schoolId === schoolId);
    if (!school) return jsonResponse({ error: 'unknown_school_id' }, 400);

    const counts = await getUsageCounts(env, googleSub, now);
    if (counts.dailyUsed >= MOCK_DAILY_LIMIT) {
      return jsonResponse({ error: 'daily_limit', remainingToday: 0, remainingMonth: counts.remainingMonth }, 429);
    }
    if (counts.monthlyUsed >= MOCK_MONTHLY_LIMIT + counts.bonusMonth) {
      return jsonResponse({ error: 'monthly_limit', remainingToday: counts.remainingToday, remainingMonth: 0 }, 429);
    }
    const todayTokens = await getTodayTokens(env.DB, counts.today);
    if (todayTokens >= dailyTokenCap(env)) {
      // 站內 token 上限告警（同一 JST 日期只寄一次，見 maybeSendTokenCapAlert）。
      scheduleTokenCapAlert(env, fetchImpl, counts.today, opts);
      return jsonResponse({
        error: 'site_daily_token_limit',
        remainingToday: counts.remainingToday,
        remainingMonth: counts.remainingMonth,
      }, 429);
    }

    let picked;
    try {
      picked = pickFirstQuestion(interviewData, schoolId);
    } catch (e) {
      console.error(`[mock] no questions in interview data: ${e.message}`);
      return jsonResponse({ error: 'interview_data_unavailable' }, 502);
    }
    const lang = selectInterviewLanguage(school.format);
    const firstQuestion = questionText(picked.question, lang.lang);
    const sessionId = newUuid();
    const history = [{ q: firstQuestion, a: null, f: null }];
    try {
      // 計次＋建會話以 db.batch 包成原子操作：INSERT 失敗時額度不被誤扣。
      await env.DB.batch([
        usageIncrementStatement(env.DB, googleSub, counts.today, counts.month),
        env.DB.prepare(
          `INSERT INTO mock_interview_sessions (id, google_sub, school_id, topic, rounds, status, history_json, created_at)
           VALUES (?, ?, ?, ?, 1, 'active', ?, ?)`,
        ).bind(sessionId, googleSub, schoolId, researchTopic, JSON.stringify(history), now.toISOString()),
      ]);
    } catch (e) {
      console.error(`[mock] start session insert failed: ${e.message}`);
      return jsonResponse({ error: 'internal_error' }, 500);
    }
    return jsonResponse({
      sessionId,
      question: firstQuestion,
      round: 1,
      maxRounds: MOCK_MAX_ROUNDS,
      remainingToday: Math.max(0, MOCK_DAILY_LIMIT - counts.dailyUsed - 1),
      remainingMonth: Math.max(0, MOCK_MONTHLY_LIMIT + counts.bonusMonth - counts.monthlyUsed - 1),
    });
  }

  // action === 'answer'
  const validated = validateMockAnswerRequest(body);
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  const { sessionId, answer } = validated.value;

  const row = await env.DB.prepare(
    'SELECT * FROM mock_interview_sessions WHERE id = ?',
  ).bind(sessionId).first();
  if (!row || row.google_sub !== googleSub) {
    return jsonResponse({ error: 'session_not_found' }, 404);
  }
  // rounds 是「已出題數」：答完第 5 輪後 rounds 已是 6，但第 6 題尚未回答；
  // 結束與否只看 status（第 6 輪回答處理完才改 done），不可用 rounds >= 6 擋。
  if (row.status === 'done') {
    return jsonResponse({ error: 'session_finished' }, 400);
  }
  let history;
  try {
    history = JSON.parse(row.history_json || '[]');
    if (!Array.isArray(history) || history.length === 0) throw new Error('bad_history');
  } catch {
    return jsonResponse({ error: 'internal_error' }, 500);
  }
  const currentRound = Number(row.rounds);
  const isFinal = currentRound >= MOCK_MAX_ROUNDS;

  // 作用中會話的最後一筆歷程必為待回答的當輪題目；否則為 D1 狀態不一致。
  // 先寫入當輪回答再組 prompt：prompt 須含當輪題目＋回答（舊程式先組 prompt、
  // Gemini 回傳後才寫 pending.a，導致 prompt 只有舊輪次）。
  // 此處只改記憶體內的 history；Gemini 失敗／token 上限時不寫 D1，故不誤計用量。
  const pending = history[history.length - 1];
  if (!pending || (pending.a !== null && pending.a !== undefined)) {
    return jsonResponse({ error: 'internal_error' }, 500);
  }
  pending.a = answer;

  const counts = await getUsageCounts(env, googleSub, now);
  const todayTokens = await getTodayTokens(env.DB, counts.today);
  if (todayTokens >= dailyTokenCap(env)) {
    scheduleTokenCapAlert(env, fetchImpl, counts.today, opts);
    return jsonResponse({
      error: 'site_daily_token_limit',
      remainingToday: counts.remainingToday,
      remainingMonth: counts.remainingMonth,
    }, 429);
  }

  let interviewData;
  try {
    interviewData = await fetchInterviewJson(fetchImpl, interviewUrl, { cache: opts.cache });
  } catch (e) {
    console.error(`[mock] interview.json fetch failed: ${e.message}`);
    return jsonResponse({ error: 'interview_data_unavailable' }, 502);
  }
  const school = (interviewData.schools || []).find((s) => s.schoolId === row.school_id);
  const format = school ? school.format : null;
  const lang = selectInterviewLanguage(format);
  const completed = history.filter((h) => h && h.a !== null && h.a !== undefined);
  const turns = completed
    .slice(-MOCK_HISTORY_ROUNDS_KEPT)
    .map((h, i, arr) => ({
      round: completed.length - arr.length + i + 1,
      q: h.q,
      a: h.a,
      f: h.f || null,
    }));
  const prompt = buildMockInterviewPrompt({
    schoolId: row.school_id,
    format,
    topic: row.topic || '',
    turns,
    round: currentRound,
    maxRounds: MOCK_MAX_ROUNDS,
    final: isFinal,
    langLabel: lang.label,
  });

  let result;
  let capturedUsage = null;
  const dispatchUsage = () => {
    if (!capturedUsage || typeof opts.reportUsage !== 'function') return;
    const p = opts.reportUsage(env, fetchImpl, { ...capturedUsage, agent: 'mock-interview' });
    if (opts.ctx && typeof opts.ctx.waitUntil === 'function') opts.ctx.waitUntil(p);
    else if (p && typeof p.catch === 'function') p.catch(() => {});
  };
  try {
    result = await callGeminiMockInterview(
      env,
      fetchImpl,
      prompt,
      { final: isFinal, onUsage: (u) => { capturedUsage = u; } },
    );
  } catch (e) {
    console.error(`[mock] gemini failed: ${e?.name || 'Error'}: ${e?.message || e}`);
    dispatchUsage();
    return jsonResponse({ error: 'mock_service_unavailable' }, 502);
  }
  dispatchUsage();
  if (capturedUsage && capturedUsage.totalTokens > 0) {
    await addTodayTokens(env.DB, counts.today, capturedUsage.totalTokens);
  }

  pending.f = result.feedback;
  let nextQuestion = null;
  let nextRounds = currentRound;
  let nextStatus = 'active';
  if (isFinal) {
    nextStatus = 'done';
  } else {
    nextQuestion = result.question;
    history.push({ q: nextQuestion, a: null, f: null });
    nextRounds = currentRound + 1;
  }
  try {
    await env.DB.prepare(
      'UPDATE mock_interview_sessions SET rounds = ?, status = ?, history_json = ? WHERE id = ?',
    ).bind(nextRounds, nextStatus, JSON.stringify(history), sessionId).run();
  } catch (e) {
    console.error(`[mock] session update failed: ${e.message}`);
    return jsonResponse({ error: 'internal_error' }, 500);
  }
  const response = {
    question: nextQuestion,
    feedback: result.feedback,
    round: nextRounds,
    maxRounds: MOCK_MAX_ROUNDS,
    done: isFinal,
  };
  if (isFinal) response.summary = result.summary;
  return jsonResponse(response);
}

// ---------------------------------------------------------------------------
// GET /api/prep/interview/usage
// ---------------------------------------------------------------------------

export async function handleMockInterviewUsage(env, request, opts = {}) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const counts = await getUsageCounts(env, session.payload.sub, opts.now || new Date());
  return jsonResponse({
    remainingToday: counts.remainingToday,
    remainingMonth: counts.remainingMonth,
    bonusMonth: counts.bonusMonth,
    dailyLimit: MOCK_DAILY_LIMIT,
    monthlyLimit: MOCK_MONTHLY_LIMIT,
  });
}
