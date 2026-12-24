/**
 * submissions.js — Issue #25 Phase 3B：匿名面試題投稿＋人工審核＋核准獎勵（db 側）。
 *
 * 規格：Issue #25＋Roy review #25 comment 7579893476 §2、§3。
 * 投稿閉環：匿名投稿表單（需 Google 登入防垃圾投稿，前台匿名顯示）
 * → D1 審核狀態 pending → 人工審核通過後才公開；每篇核准投稿，
 * 投稿者獲額外 5 場免費 AI 模擬口試（只加「每月」額度，每日 1 場不變）。
 * 版權與個資：投稿表單須明示 CC BY-NC 站內非商業展示授權（consent 欄位）；
 * 人工審核時強制去識別化，D1 僅保存去識別化後的內容；嚴禁自動爬取
 * 補習班／部落格／社群原文。本檔絕對不接受姓名、公司、職歷等個資欄位
 * （見 PII_FIELD_NAMES：傳入即 400 拒絕，不寫入 D1）。
 *
 * 本檔自含 Session 驗票（與 index.js getSession 同語義：mba_session
 * Cookie＋雙密鑰 JWT＋session_version 撤銷）與 Origin 檢查，
 * 因此接線時 index.js 只需 import＋路由，不需傳入內部 helper。
 * 本檔不改 index.js、不改 data/interview.json。
 *
 * --- 接線規格（由總協調員寫入 worker/src/index.js）-------------------------
 * import {
 *   handleCreateInterviewSubmission,
 *   handleListApprovedSubmissions,
 *   handleListMySubmissions,
 *   handleReviewInterviewSubmission,
 * } from './submissions.js';
 *
 * // 注意順序：/mine 必須在 /:id/review 之前比對，否則 "mine" 會被當成 :id。
 * } else if (request.method === 'POST' && url.pathname === '/api/prep/interview/submissions') {
 *   response = await handleCreateInterviewSubmission(env, request);
 * } else if (request.method === 'GET' && url.pathname === '/api/prep/interview/submissions') {
 *   response = await handleListApprovedSubmissions(env, request);
 * } else if (request.method === 'GET' && url.pathname === '/api/prep/interview/submissions/mine') {
 *   response = await handleListMySubmissions(env, request);
 * } else if (request.method === 'POST' && url.pathname.startsWith('/api/prep/interview/submissions/')) {
 *   // 嚴格比對：必須恰為 /api/prep/interview/submissions/:id/review（7 段、:id 非空），
 *   // startsWith＋endsWith 會誤配 /submissions//review、/submissions/a/b/review；
 *   // decodeURIComponent 包 try/catch，畸形編碼回 400。
 *   const parts = url.pathname.split('/');
 *   if (parts.length === 7 && parts[6] === 'review' && parts[5].length > 0) {
 *     let submissionId;
 *     try {
 *       submissionId = decodeURIComponent(parts[5]);
 *     } catch {
 *       response = jsonResponse({ error: 'invalid_submission_id' }, 400);
 *     }
 *     if (response === undefined) {
 *       response = await handleReviewInterviewSubmission(env, request, submissionId);
 *     }
 *   } else {
 *     response = jsonResponse({ error: 'not_found' }, 404);
 *   }
 * }
 * ---------------------------------------------------------------------------
 * D1 migration：worker/migrations/0005_interview_submissions.sql
 * （interview_submissions＋mock_interview_grants，wrangler d1 migrations apply mba-db）。
 * 審核部署：設定 wrangler secret ADMIN_GOOGLE_SUBS 為 Roy 的 google_sub
 * （逗號分隔可填多人）；未設定時審核端點一律 403（fail closed）。
 * 模擬口試 quota 端（worker/src/mock.js，另一路實作）以
 * getMonthlyBonus(env, googleSub, monthJst) 讀取當月獎勵場次：
 * 每月上限 = 3（免費）＋ 當月核准投稿獎勵；每日上限 1 場不變。
 */

import {
  isSessionRevoked,
  newUuid,
  SITE_ORIGIN_DEFAULT,
  todayJst,
  verifySessionJwt,
} from './core.js';

const SESSION_COOKIE = 'mba_session';

/** 每篇核准投稿授予的額外模擬口試場次（只加每月額度）。 */
export const SUBMISSION_BONUS_SESSIONS = 5;
/** 題目分類，對齊 data/interview.json 通用題 category。 */
export const SUBMISSION_CATEGORIES = ['general', 'school', 'followup'];
/** 投稿狀態機：pending → approved / rejected；審核後不可再審（409）。 */
export const SUBMISSION_STATUSES = ['pending', 'approved', 'rejected'];
/** 題目本文長度上限（字元數，trim 後計算）。 */
export const SUBMISSION_QUESTION_MAX_LEN = 500;
/** 投稿年度允許範圍。 */
export const SUBMISSION_YEAR_MIN = 2000;
export const SUBMISSION_YEAR_MAX = 2100;
/** 公開讀／mine 單次回傳上限（防單一請求掃全表）。 */
export const SUBMISSION_LIST_LIMIT = 100;
/**
 * 每人每日投稿上限（Issue #125，AGY 定案 10/日）：防灌爆 pending 人工審核
 * 佇列。依 interview_submissions 既有 google_sub＋created_at 以 JST 當日
 * 計數（免 migration）；超限回 429 submission_daily_limit。
 */
export const SUBMISSION_DAILY_LIMIT = 10;

/**
 * 絕對不接受的個資欄位（比對時不分大小寫）：
 * 姓名、公司名稱、具體可識別之職歷細節、聯絡方式。
 * 傳入任一欄位即整筆 400 拒絕（error: pii_field_rejected），不寫入 D1；
 * 前端也不提供這些欄位。未知非個資欄位則忽略（向前相容）。
 */
export const PII_FIELD_NAMES = new Set([
  'name', 'realname', 'fullname', 'nameja', 'nameen',
  'company', 'companyname', 'employer', 'jobtitle',
  'workhistory', 'careerhistory', 'career', 'resume',
  'email', 'phone', 'phonenumber', 'address', 'workplace',
]);

const SCHOOL_ID_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;

// ---------------------------------------------------------------------------
// HTTP / Cookie / Session 小工具（與 index.js 同語義，見檔頭說明）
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

/** CSRF：所有寫入端點檢查 Origin === https://mba.vestential.com（同 index.js）。 */
function checkOrigin(request, siteOrigin) {
  return request.headers.get('Origin') === siteOrigin;
}

/**
 * Session 驗票：mba_session Cookie 的 JWT（雙密鑰）＋ jwt.sv === db.session_version。
 * 語義與 index.js getSession 完全一致；失敗回 null（呼叫端回 401，不細分原因）。
 */
export async function getSession(env, request) {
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

/**
 * 管理員 allowlist：env.ADMIN_GOOGLE_SUBS（逗號分隔的 google_sub 清單）。
 * 未設定或為空時一律回 false（fail closed：審核端點全部 403）。
 */
export function isAdmin(env, googleSub) {
  const raw = env.ADMIN_GOOGLE_SUBS;
  if (typeof raw !== 'string' || raw.trim() === '') return false;
  const allow = new Set(raw.split(',').map((s) => s.trim()).filter(Boolean));
  return allow.has(googleSub);
}

// ---------------------------------------------------------------------------
// 投稿 body 校驗（純邏輯，可單元測試）
// ---------------------------------------------------------------------------

/**
 * 校驗 POST /api/prep/interview/submissions 的 body；回傳 { ok, value, error }。
 * 不合法時 ok=false（呼叫端回 400），error 為：
 * invalid_body / invalid_school_id / invalid_year / invalid_round /
 * invalid_category / invalid_question / question_too_long /
 * invalid_question_en / question_en_too_long / consent_required /
 * pii_field_rejected。
 * schoolId 只驗格式（同 #23 prep_progress：不向外部抓 schools.json 做存在性驗證）。
 * consent 必須為 true（同意 CC BY-NC 站內非商業展示），否則拒絕。
 */
export function validateInterviewSubmission(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    return { ok: false, error: 'invalid_body' };
  }
  for (const key of Object.keys(input)) {
    if (PII_FIELD_NAMES.has(key.toLowerCase())) {
      return { ok: false, error: 'pii_field_rejected' };
    }
  }
  if (typeof input.schoolId !== 'string' || !SCHOOL_ID_RE.test(input.schoolId)) {
    return { ok: false, error: 'invalid_school_id' };
  }
  if (!Number.isInteger(input.year)
    || input.year < SUBMISSION_YEAR_MIN || input.year > SUBMISSION_YEAR_MAX) {
    return { ok: false, error: 'invalid_year' };
  }
  if (typeof input.round !== 'string' || input.round.trim().length === 0
    || input.round.trim().length > 30) {
    return { ok: false, error: 'invalid_round' };
  }
  if (!SUBMISSION_CATEGORIES.includes(input.category)) {
    return { ok: false, error: 'invalid_category' };
  }
  if (typeof input.question !== 'string' || input.question.trim().length === 0) {
    return { ok: false, error: 'invalid_question' };
  }
  const question = input.question.trim();
  if (question.length > SUBMISSION_QUESTION_MAX_LEN) {
    return { ok: false, error: 'question_too_long' };
  }
  let questionEn = null;
  if (input.questionEn !== undefined && input.questionEn !== null && input.questionEn !== '') {
    if (typeof input.questionEn !== 'string') {
      return { ok: false, error: 'invalid_question_en' };
    }
    questionEn = input.questionEn.trim() || null;
    if (questionEn !== null && questionEn.length > SUBMISSION_QUESTION_MAX_LEN) {
      return { ok: false, error: 'question_en_too_long' };
    }
  }
  if (input.consent !== true) {
    return { ok: false, error: 'consent_required' };
  }
  return {
    ok: true,
    value: {
      schoolId: input.schoolId,
      year: input.year,
      round: input.round.trim(),
      category: input.category,
      question,
      questionEn,
    },
  };
}

/**
 * 校驗 POST /:id/review 的 body：status 必填（approved／rejected）；
 * question／questionEn 選填，僅核准時寫入，沿用投稿同一 500 字上限
 *（SUBMISSION_QUESTION_MAX_LEN）；拒絕時不寫入。
 * 回傳 { ok, value: { status, question, questionEn }, error }，
 * error 為 invalid_status / invalid_question / question_too_long /
 * invalid_question_en / question_en_too_long。
 */
export function validateReviewBody(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    return { ok: false, error: 'invalid_status' };
  }
  if (body.status !== 'approved' && body.status !== 'rejected') {
    return { ok: false, error: 'invalid_status' };
  }
  let question = null;
  if (body.question !== undefined && body.question !== null && body.question !== '') {
    if (typeof body.question !== 'string') return { ok: false, error: 'invalid_question' };
    question = body.question.trim() || null;
    if (question !== null && question.length > SUBMISSION_QUESTION_MAX_LEN) {
      return { ok: false, error: 'question_too_long' };
    }
  }
  let questionEn = null;
  if (body.questionEn !== undefined && body.questionEn !== null && body.questionEn !== '') {
    if (typeof body.questionEn !== 'string') return { ok: false, error: 'invalid_question_en' };
    questionEn = body.questionEn.trim() || null;
    if (questionEn !== null && questionEn.length > SUBMISSION_QUESTION_MAX_LEN) {
      return { ok: false, error: 'question_en_too_long' };
    }
  }
  return { ok: true, value: { status: body.status, question, questionEn } };
}

// ---------------------------------------------------------------------------
// 模擬口試獎勵額度（供 worker/src/mock.js import）
// ---------------------------------------------------------------------------

/**
 * 當月核准投稿帶來的額外模擬口試場次。
 * mock.js 的 quota 計算：每月上限 = 3（免費）＋ getMonthlyBonus(...)；
 * 每日上限 1 場不變，獎勵不加到每日額度。
 *
 * @param {Object} env Worker env（含 D1 binding DB）
 * @param {string} googleSub 投稿者 Google sub
 * @param {string} monthJst JST 年月 `YYYY-MM`（例如 todayJst().slice(0, 7)）
 * @returns {Promise<number>} 當月獎勵場次總和（無核准投稿時 0）
 * @throws {TypeError} googleSub 非空字串、或 monthJst 非 YYYY-MM 時
 */
export async function getMonthlyBonus(env, googleSub, monthJst) {
  if (typeof googleSub !== 'string' || googleSub.length === 0) {
    throw new TypeError('googleSub must be a non-empty string');
  }
  if (typeof monthJst !== 'string' || !/^\d{4}-(0[1-9]|1[0-2])$/.test(monthJst)) {
    throw new TypeError('monthJst must be YYYY-MM');
  }
  const row = await env.DB.prepare(
    'SELECT COALESCE(SUM(bonus_sessions), 0) AS total FROM mock_interview_grants WHERE google_sub = ? AND month_jst = ?',
  ).bind(googleSub, monthJst).first();
  return Number(row?.total || 0);
}

// ---------------------------------------------------------------------------
// 公開回傳形狀：絕不含 google_sub、不含任何投稿者識別
// ---------------------------------------------------------------------------

function publicSubmission(row) {
  return {
    id: row.id,
    schoolId: row.school_id,
    year: row.year,
    round: row.round,
    category: row.category,
    question: row.question,
    questionEn: row.question_en || null,
    createdAt: row.created_at,
  };
}

function ownSubmission(row) {
  return {
    ...publicSubmission(row),
    status: row.status,
    reviewedAt: row.reviewed_at || null,
  };
}

// ---------------------------------------------------------------------------
// POST /api/prep/interview/submissions — 匿名投稿（需登入，未登入 401）
// ---------------------------------------------------------------------------

export async function handleCreateInterviewSubmission(env, request, opts = {}) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  const validated = validateInterviewSubmission(body);
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  const { schoolId, year, round, category, question, questionEn } = validated.value;

  // Issue #125：每日投稿上限。JST 當日起訖換算 UTC ISO，與 created_at
  // （toISOString）同口徑字串比較；達上限回 429 且不寫入。
  const now = opts.now || new Date();
  const dayStartUtc = new Date(`${todayJst(now)}T00:00:00+09:00`);
  const dayEndUtc = new Date(dayStartUtc.getTime() + 24 * 3600 * 1000);
  const countRow = await env.DB.prepare(
    'SELECT COUNT(*) AS n FROM interview_submissions WHERE google_sub = ? AND created_at >= ? AND created_at < ?',
  ).bind(session.payload.sub, dayStartUtc.toISOString(), dayEndUtc.toISOString()).first();
  if (Number(countRow?.n || 0) >= SUBMISSION_DAILY_LIMIT) {
    return jsonResponse(
      { error: 'submission_daily_limit', dailyLimit: SUBMISSION_DAILY_LIMIT },
      429,
    );
  }

  const id = newUuid();
  const createdAt = now.toISOString();
  await env.DB.prepare(
    `INSERT INTO interview_submissions
       (id, google_sub, school_id, year, round, category, question, question_en, status, created_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
  ).bind(id, session.payload.sub, schoolId, year, round, category, question, questionEn, 'pending', createdAt).run();

  return jsonResponse({
    id,
    schoolId,
    year,
    round,
    category,
    question,
    questionEn,
    status: 'pending',
    createdAt,
  }, 201);
}

// ---------------------------------------------------------------------------
// GET /api/prep/interview/submissions?schoolId= — 公開讀（不需登入）
// ---------------------------------------------------------------------------

export async function handleListApprovedSubmissions(env, request) {
  const url = new URL(request.url);
  const schoolId = url.searchParams.get('schoolId') || null;
  if (schoolId !== null && !SCHOOL_ID_RE.test(schoolId)) {
    return jsonResponse({ error: 'invalid_school_id' }, 400);
  }

  let rows;
  if (schoolId) {
    ({ results: rows } = await env.DB.prepare(
      `SELECT id, school_id, year, round, category, question, question_en, created_at
       FROM interview_submissions WHERE status = 'approved' AND school_id = ?
       ORDER BY created_at DESC, id DESC LIMIT ${SUBMISSION_LIST_LIMIT}`,
    ).bind(schoolId).all());
  } else {
    ({ results: rows } = await env.DB.prepare(
      `SELECT id, school_id, year, round, category, question, question_en, created_at
       FROM interview_submissions WHERE status = 'approved'
       ORDER BY created_at DESC, id DESC LIMIT ${SUBMISSION_LIST_LIMIT}`,
    ).bind().all());
  }
  return jsonResponse({ submissions: (rows || []).map(publicSubmission) });
}

// ---------------------------------------------------------------------------
// GET /api/prep/interview/submissions/mine — 自己的投稿含 status（需登入）
// ---------------------------------------------------------------------------

export async function handleListMySubmissions(env, request) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const { results } = await env.DB.prepare(
    `SELECT id, school_id, year, round, category, question, question_en, status, created_at, reviewed_at
     FROM interview_submissions WHERE google_sub = ?
     ORDER BY created_at DESC, id DESC LIMIT ${SUBMISSION_LIST_LIMIT}`,
  ).bind(session.payload.sub).all();
  return jsonResponse({ submissions: (results || []).map(ownSubmission) });
}

// ---------------------------------------------------------------------------
// POST /api/prep/interview/submissions/:id/review — 人工審核（管理員 allowlist）
// ---------------------------------------------------------------------------

export async function handleReviewInterviewSubmission(env, request, submissionId) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  // 管理員 allowlist：不在清單內 403；未設定 ADMIN_GOOGLE_SUBS 時一律拒絕（fail closed）。
  if (!isAdmin(env, session.payload.sub)) {
    return jsonResponse({ error: 'forbidden' }, 403);
  }

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  const validated = validateReviewBody(body);
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  const nextStatus = validated.value.status;
  const { question, questionEn } = validated.value;

  const row = await env.DB.prepare(
    'SELECT * FROM interview_submissions WHERE id = ?',
  ).bind(submissionId).first();
  if (!row) return jsonResponse({ error: 'submission_not_found' }, 404);
  // 已審核過的投稿不可再審：防重複核准重複發獎（grants 表 submission_id UNIQUE 為第二道防線）。
  if (row.status !== 'pending') {
    return jsonResponse({ error: 'already_reviewed', status: row.status }, 409);
  }

  const reviewedAt = new Date().toISOString();
  // UPDATE 加 WHERE status='pending' 並驗 meta.changes：SELECT→UPDATE 有競態，
  // 併發雙核准會雙雙通過上方的 pending 檢查，第二個 UPDATE 命中 0 列即回 409，
  // 不走到 grant INSERT（防 UNIQUE 撞 500）。核准＋有帶 question 欄位時同步寫入；
  // 拒絕時不寫入 question 欄位。
  let updateResult;
  if (nextStatus === 'approved' && (question !== null || questionEn !== null)) {
    const nextQuestion = question !== null ? question : row.question;
    const nextQuestionEn = questionEn !== null ? questionEn : row.question_en;
    updateResult = await env.DB.prepare(
      "UPDATE interview_submissions SET status = ?, reviewed_at = ?, question = ?, question_en = ? WHERE id = ? AND status = 'pending'",
    ).bind(nextStatus, reviewedAt, nextQuestion, nextQuestionEn, submissionId).run();
  } else {
    updateResult = await env.DB.prepare(
      "UPDATE interview_submissions SET status = ?, reviewed_at = ? WHERE id = ? AND status = 'pending'",
    ).bind(nextStatus, reviewedAt, submissionId).run();
  }
  if (updateResult?.meta?.changes === 0) {
    const current = await env.DB.prepare(
      'SELECT status FROM interview_submissions WHERE id = ?',
    ).bind(submissionId).first();
    return jsonResponse({ error: 'already_reviewed', status: current?.status || nextStatus }, 409);
  }

  let bonusGranted = 0;
  let monthJst = null;
  if (nextStatus === 'approved') {
    // 獎勵歸屬核准當下的 JST 年月；每篇核准投稿 +5 場每月額度。
    monthJst = todayJst().slice(0, 7);
    bonusGranted = SUBMISSION_BONUS_SESSIONS;
    await env.DB.prepare(
      `INSERT INTO mock_interview_grants
         (google_sub, month_jst, bonus_sessions, submission_id, granted_at)
       VALUES (?, ?, ?, ?, ?)`,
    ).bind(row.google_sub, monthJst, bonusGranted, submissionId, reviewedAt).run();
  }
  return jsonResponse({ id: submissionId, status: nextStatus, bonusGranted, monthJst });
}
