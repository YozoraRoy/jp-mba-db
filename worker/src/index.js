/**
 * index.js — Issue #19 v2.1 Worker 進入點（Cloudflare Workers + D1 + Resend + Google OAuth）。
 *
 * 規格：Issue #19 comment #7577850705 §五、§六
 * 純邏輯（篩選、JST、事件、JWT、JWKS 驗證、信件組裝）見 core.js，本檔只做 I/O：
 * D1 讀寫、Resend 寄信、Google token 交換、Cookie / CORS / CSRF。
 *
 * 密鑰一律來自環境變數（wrangler secret），本檔與 repo 內絕無真實密鑰：
 * RESEND_API_KEY、GOOGLE_CLIENT_ID、GOOGLE_CLIENT_SECRET、
 * SESSION_SECRET、SESSION_SECRET_PREV。
 */

import {
  ALERT_ACTIVE_SUBSCRIBERS,
  ALERT_DAILY_SENT,
  ALERT_TO_DEFAULT,
  API_ORIGIN_DEFAULT,
  DAILY_SEND_CAP,
  FETCH_RETRY_DELAYS_MS,
  FETCH_TIMEOUT_MS,
  MAIL_FROM_DEFAULT,
  MAIL_REPLY_TO_DEFAULT,
  PREP_PROGRESS_MAX_ITEMS,
  EVENTS_JSON_URL_DEFAULT,
  SCHOLARSHIPS_JSON_URL_DEFAULT,
  SCHOOLS_JSON_URL_DEFAULT,
  SCHOOLS_MIN_COUNT,
  SITE_ORIGIN_DEFAULT,
  applyDailyCap,
  b64urlDecodeJson,
  b64urlEncode,
  buildAlertEmail,
  buildDigestEmail,
  buildEvents,
  buildProfessorMatchPrompt,
  buildWelcomeEmail,
  dedupeEvents,
  defaultFilters,
  FACULTY_PAPERS_CACHE_TTL_MS,
  FACULTY_PAPERS_URL_DEFAULT,
  GEMINI_MODEL,
  GEMINI_TIMEOUT_MS,
  groundProfessorMatches,
  isSafeReturnTo,
  isSessionRevoked,
  logKey,
  newUuid,
  parseGeminiMatchResponse,
  pkceChallenge,
  PROFESSOR_DISCLAIMER_EN,
  PROFESSOR_DISCLAIMER_ZH,
  PROFESSOR_MATCH_DAILY_LIMIT,
  randomToken,
  selectProfessorCandidates,
  signSessionJwt,
  sortDigestEvents,
  todayJst,
  validateFilters,
  validatePrepProgress,
  validateProfessorMatchRequest,
  verifyGoogleIdToken,
  verifySessionJwt,
} from './core.js';
import { handleMockInterview, handleMockInterviewUsage } from './mock.js';
import {
  cleanupExpiredAiReports,
  countTodayReportEmails,
  createAiReport,
  handleDeleteAiReport,
  handleGetAiReport,
  handleListAiReports,
} from './reports.js';
import { handleResearchTopics } from './research.js';
import { handlePrepExamples } from './examples.js';
import { callLlmJsonWithFallback } from './llm.js';
import {
  handleCreateInterviewSubmission,
  handleListApprovedSubmissions,
  handleListMySubmissions,
  handleReviewInterviewSubmission,
} from './submissions.js';

const SESSION_COOKIE = 'mba_session';
const OAUTH_COOKIE = 'mba_oauth';
const GOOGLE_AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth';
const GOOGLE_TOKEN_URL = 'https://oauth2.googleapis.com/token';
const GOOGLE_JWKS_URL = 'https://www.googleapis.com/oauth2/v3/certs';

// JWKS 快取（Worker 全域存活期間重用，減少每次 callback 都抓一次；key 很少輪換）。
let jwksCache = null;
let jwksCacheAt = 0;
const JWKS_TTL_MS = 60 * 60 * 1000;

// ---------------------------------------------------------------------------
// HTTP / Cookie / CORS / CSRF 小工具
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

function corsHeaders(origin) {
  return {
    'Access-Control-Allow-Origin': origin,
    'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Methods': 'GET, PUT, POST, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type',
    Vary: 'Origin',
  };
}

function withCors(request, response, siteOrigin) {
  const origin = request.headers.get('Origin');
  if (origin === siteOrigin) {
    for (const [k, v] of Object.entries(corsHeaders(siteOrigin))) response.headers.set(k, v);
  }
  return response;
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

function sessionCookie(value, maxAgeSec) {
  // First-Party HttpOnly Cookie，Domain=.vestential.com（規格 §五）。
  return `${SESSION_COOKIE}=${encodeURIComponent(value)}; HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com; Path=/; Max-Age=${maxAgeSec}`;
}

function clearSessionCookie() {
  return `${SESSION_COOKIE}=; HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com; Path=/; Max-Age=0`;
}

function oauthCookie(value) {
  return `${OAUTH_COOKIE}=${encodeURIComponent(value)}; HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com; Path=/api/auth; Max-Age=600`;
}

function clearOauthCookie() {
  return `${OAUTH_COOKIE}=; HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com; Path=/api/auth; Max-Age=0`;
}

/**
 * CSRF：所有寫入端點（除 RFC 8058 退訂外）檢查 Origin === https://mba.vestential.com。
 * 瀏覽器跨站表單不會帶正確 Origin；同站 fetch 一律帶 Origin。
 */
function checkOrigin(request, siteOrigin) {
  return request.headers.get('Origin') === siteOrigin;
}

function publicSubscription(row) {
  if (!row) return null;
  let filters = null;
  try { filters = JSON.parse(row.filters_json); } catch { filters = defaultFilters(); }
  return {
    id: row.id,
    email: row.email,
    displayName: row.display_name,
    locale: row.locale,
    status: row.status,
    filters,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

// ---------------------------------------------------------------------------
// Session 驗票：JWT 簽章（雙密鑰）+ jwt.sv === db.session_version
// ---------------------------------------------------------------------------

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
// Resend
// ---------------------------------------------------------------------------

async function sendResend(env, fetchImpl, { to, subject, html, text, headers = {} }) {
  if (!env.RESEND_API_KEY) throw new Error('RESEND_API_KEY is not configured');
  const res = await fetchImpl('https://api.resend.com/emails', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${env.RESEND_API_KEY}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      from: envOr(env, 'MAIL_FROM', MAIL_FROM_DEFAULT),
      reply_to: envOr(env, 'MAIL_REPLY_TO', MAIL_REPLY_TO_DEFAULT),
      to: [to],
      subject,
      html,
      text,
      headers,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`resend_error_${res.status}: ${data.message || JSON.stringify(data)}`);
  return data.id || null;
}

async function sendAlert(env, fetchImpl, title, body) {
  const mail = buildAlertEmail({ title, body });
  try {
    await sendResend(env, fetchImpl, {
      to: envOr(env, 'ALERT_TO', ALERT_TO_DEFAULT),
      subject: mail.subject,
      html: mail.html,
      text: mail.text,
      headers: mail.headers,
    });
    console.log(`[alert] sent: ${title}`);
  } catch (e) {
    // 告警本身失敗不可拖垮主流程，只記 log（排程下一次備援班仍會再試）。
    console.error(`[alert] failed: ${title}: ${e.message}`);
  }
}

// ---------------------------------------------------------------------------
// schools.json 抓取（逾時 10 秒、指數退避重試：初次 + 3 次重試，間隔 0s/5s/15s）
// ---------------------------------------------------------------------------

export async function fetchSchoolsJson(fetchImpl, url, delays = FETCH_RETRY_DELAYS_MS) {
  let lastError = null;
  for (let attempt = 0; attempt < delays.length + 1; attempt++) {
    if (attempt > 0) {
      const waitMs = delays[attempt - 1] ?? 0;
      if (waitMs > 0) await new Promise((r) => setTimeout(r, waitMs));
    }
    try {
      const res = await fetchImpl(url, { signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
      if (!res.ok) throw new Error(`schools_json_http_${res.status}`);
      const data = await res.json();
      return data;
    } catch (e) {
      lastError = e;
      console.error(`[scheduled] fetch schools.json attempt ${attempt + 1} failed: ${e.message}`);
    }
  }
  throw lastError || new Error('schools_json_fetch_failed');
}

// ---------------------------------------------------------------------------
// D1 存取（SQL 字串刻意保持簡單穩定，見 src/scheduled.test.js 的 fake D1）
// ---------------------------------------------------------------------------

async function loadActiveSubscriptions(db) {
  const { results } = await db.prepare(
    "SELECT id, google_sub, email, display_name, locale, status, filters_json, unsubscribe_token FROM subscriptions WHERE status = 'active'",
  ).all();
  return (results || []).map((row) => {
    let filters = defaultFilters();
    try { filters = JSON.parse(row.filters_json); } catch { /* 用預設值 */ }
    return { ...row, filters };
  });
}

async function loadSnapshots(db) {
  const { results } = await db.prepare(
    'SELECT school_id, deadline_dates, status FROM school_snapshots',
  ).all();
  const map = new Map();
  for (const row of results || []) {
    let dates = [];
    try { dates = JSON.parse(row.deadline_dates); } catch { dates = []; }
    map.set(row.school_id, { deadline_dates: dates, status: row.status });
  }
  return map;
}

async function loadSentKeys(db) {
  const { results } = await db.prepare(
    "SELECT subscription_id, school_id, event_type, target_date FROM notification_logs WHERE status = 'sent'",
  ).all();
  return new Set((results || []).map((r) => logKey(r.subscription_id, r.school_id, r.event_type, r.target_date)));
}

async function countTodaySent(db, today) {
  // 計「實際寄出的 Digest 封數」，而非 notification_logs 事件列數：
  // 同一封 Digest 含多個事件、共用同一個 provider_msg_id，以 DISTINCT 計 1 封。
  // 歡迎信（PUT /me 首次轉 active）不寫 notification_logs，故不在此計數內，
  // 今日實際寄信數可能比此值略高（上限誤差 = 當日新訂閱者數）。
  // sent_at 以 ISO UTC 存；以 SQLite date(..., '+9 hours') 換算 JST 日期比對。
  const row = await db.prepare(
    "SELECT COUNT(DISTINCT provider_msg_id) AS n FROM notification_logs WHERE status = 'sent' AND provider_msg_id IS NOT NULL AND date(sent_at, '+9 hours') = ?",
  ).bind(today).first();
  const digest = row ? Number(row.n) : 0;
  // Issue #103：報告通知信與 digest 共用 Resend 每日額度，一併計入
  // （ai_reports.emailed_at 今日寄出數；表未建時 countTodayReportEmails 回 0）。
  return digest + await countTodayReportEmails(db, today);
}

async function insertLog(db, { id, subscriptionId, schoolId, eventType, targetDate, status, providerMsgId, errorMessage, sentAt }) {
  await db.prepare(
    `INSERT INTO notification_logs (id, subscription_id, school_id, event_type, target_date, status, provider_msg_id, error_message, sent_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
     ON CONFLICT(subscription_id, school_id, event_type, target_date) DO UPDATE SET
       status = excluded.status, provider_msg_id = excluded.provider_msg_id,
       error_message = excluded.error_message, sent_at = excluded.sent_at`,
  ).bind(id, subscriptionId, schoolId, eventType, targetDate, status, providerMsgId, errorMessage, sentAt).run();
}

async function upsertSnapshot(db, snap) {
  await db.prepare(
    `INSERT INTO school_snapshots (school_id, deadline_dates, status, last_seen_at)
     VALUES (?, ?, ?, ?)
     ON CONFLICT(school_id) DO UPDATE SET
       deadline_dates = excluded.deadline_dates, status = excluded.status, last_seen_at = excluded.last_seen_at`,
  ).bind(snap.school_id, JSON.stringify(snap.deadline_dates), snap.status, snap.last_seen_at).run();
}

// ---------------------------------------------------------------------------
// 排程主流程（規格 §六）
// ---------------------------------------------------------------------------

/**
 * @param {Object} env Worker env（DB、RESEND_API_KEY、各 *_ORIGIN / URL vars）
 * @param {Object} opts { fetchImpl = fetch, now = new Date() }（測試注入用）
 * @returns 執行摘要；抓取失敗或筆數不足時回傳 { aborted: true, reason }（已寄告警）。
 */
export async function runScheduled(env, opts = {}) {
  const fetchImpl = opts.fetchImpl || fetch;
  const now = opts.now || new Date();
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  const apiOrigin = envOr(env, 'API_ORIGIN', API_ORIGIN_DEFAULT);
  const schoolsUrl = envOr(env, 'SCHOOLS_JSON_URL', SCHOOLS_JSON_URL_DEFAULT);
  const eventsUrl = envOr(env, 'EVENTS_JSON_URL', EVENTS_JSON_URL_DEFAULT);
  const scholarshipsUrl = envOr(env, 'SCHOLARSHIPS_JSON_URL', SCHOLARSHIPS_JSON_URL_DEFAULT);
  const today = todayJst(now);

  // Issue #103：順手清除到期 AI 報告（90 天保留；表未建時靜默跳過，不擋 digest）。
  await cleanupExpiredAiReports(env.DB, now);

  // 1. 抓取與重試；仍失敗或筆數 < 15 則寄系統告警並中止，交由備援班重跑。
  let data;
  try {
    data = await fetchSchoolsJson(fetchImpl, schoolsUrl);
  } catch (e) {
    await sendAlert(env, fetchImpl, 'schools.json 抓取失敗', `排程 ${today} 抓取 ${schoolsUrl} 在重試後仍失敗：${e.message}。已中止本輪，備援班將重跑。`);
    return { aborted: true, reason: 'fetch_failed', today };
  }
  const schools = Array.isArray(data?.schools) ? data.schools : [];
  if (schools.length < SCHOOLS_MIN_COUNT) {
    await sendAlert(env, fetchImpl, 'schools.json 筆數異常', `排程 ${today} 抓到 schools.json 僅 ${schools.length} 筆（下限 ${SCHOOLS_MIN_COUNT} 筆），疑似資料不完整，已中止本輪，備援班將重跑。`);
    return { aborted: true, reason: 'too_few_schools', today, count: schools.length };
  }
  const lastUpdated = typeof data.lastUpdated === 'string' ? data.lastUpdated : today;

  // 2–3. 基準日、事件產生、冪等去重。
  const subscriptions = await loadActiveSubscriptions(env.DB);
  const snapshots = await loadSnapshots(env.DB);
  const sentKeys = await loadSentKeys(env.DB);
  // Issue #110 第二期：說明會資料 best-effort 抓取；失敗只略過說明會區塊，
  // 不中止截止提醒 digest（events.json 為輔助資料，性質不同於 schools.json）。
  let admissionEvents = null;
  try {
    admissionEvents = await fetchSchoolsJson(fetchImpl, eventsUrl, [0]);
  } catch (e) {
    console.error(`[scheduled] fetch events.json failed, skipping admission events: ${e.message}`);
  }
  // Issue #127 Phase 2：獎學金資料 best-effort 抓取（fetchSchoolsJson 含
  // 10 秒 timeout）；失敗只略過獎學金區塊，不中止 digest。
  let scholarships = null;
  try {
    scholarships = await fetchSchoolsJson(fetchImpl, scholarshipsUrl, [0]);
  } catch (e) {
    console.error(`[scheduled] fetch scholarships.json failed, skipping scholarships: ${e.message}`);
  }
  const { perSubscription, isFirstRun, newSnapshots } = buildEvents({
    schools, lastUpdated, subscriptions, snapshots, today, admissionEvents, scholarships,
  });
  const schoolsById = new Map(schools.map((s) => [s.id, s]));
  let digests = perSubscription.map(({ subscription, events }) => ({
    subscription,
    events: sortDigestEvents(dedupeEvents(
      events.map((e) => ({ ...e, subscriptionId: subscription.id })),
      sentKeys,
    )),
  })).filter((d) => d.events.length > 0);

  // 4. 額度控管（todaySent 為今日已寄 Digest 封數，見 countTodaySent）。
  const activeCount = subscriptions.length;
  const todaySent = await countTodaySent(env.DB, today);
  let preAlertSent = false;
  if (activeCount >= ALERT_ACTIVE_SUBSCRIBERS || todaySent >= ALERT_DAILY_SENT) {
    await sendAlert(env, fetchImpl, 'Resend 額度告警',
      `active 訂閱者 ${activeCount} 人（門檻 ${ALERT_ACTIVE_SUBSCRIBERS}）、今日已寄 ${todaySent} 封（門檻 ${ALERT_DAILY_SENT}）。免費額度為 100 封/天、3,000 封/月，請評估升級 Resend Pro（US$20/月）或切換 Brevo Free（300 封/天）。`);
    preAlertSent = true;
  }
  // 剩餘額度 = 每日上限 − 今日已寄（主班已寄 60 封時，備援班上限只剩 35 封，
  // 避免兩班各以 95 封為上限合計爆掉 Resend 100 封/天限制）。
  const remainingCap = Math.max(0, DAILY_SEND_CAP - todaySent);
  const { toSend, deferred } = applyDailyCap(digests, remainingCap);
  if (deferred.length > 0) {
    await sendAlert(env, fetchImpl, '單日寄信超過 95 封降級保護',
      `排程 ${today} 待發 ${digests.length} 封，今日已寄 ${todaySent} 封，剩餘額度 ${remainingCap} 封，已依 T1 優先寄出前 ${toSend.length} 封，其餘 ${deferred.length} 封記為 failed（備援班不會自動補寄超量部分，需升級額度後處理）。`);
    for (const d of deferred) {
      for (const e of d.events) {
        await insertLog(env.DB, {
          id: newUuid(), subscriptionId: d.subscription.id, schoolId: e.schoolId,
          eventType: e.eventType, targetDate: e.targetDate, status: 'failed',
          providerMsgId: null, errorMessage: 'daily_cap_95_deferred', sentAt: new Date().toISOString(),
        });
      }
    }
  }
  digests = toSend;

  // 寄送每封 Daily Digest；成功記 sent、失敗記 failed（備援班可重試）。
  let sentDigests = 0;
  let sentEvents = 0;
  let failedDigests = 0;
  for (const d of digests) {
    const mail = buildDigestEmail({
      subscription: d.subscription, events: d.events, schoolsById, siteOrigin, apiOrigin,
    });
    try {
      const msgId = await sendResend(env, fetchImpl, {
        to: d.subscription.email, subject: mail.subject, html: mail.html, text: mail.text, headers: mail.headers,
      });
      for (const e of d.events) {
        await insertLog(env.DB, {
          id: newUuid(), subscriptionId: d.subscription.id, schoolId: e.schoolId,
          eventType: e.eventType, targetDate: e.targetDate, status: 'sent',
          providerMsgId: msgId, errorMessage: null, sentAt: new Date().toISOString(),
        });
      }
      sentDigests++;
      sentEvents += d.events.length;
    } catch (e) {
      failedDigests++;
      console.error(`[scheduled] digest to ${d.subscription.id} failed: ${e.message}`);
      for (const ev of d.events) {
        await insertLog(env.DB, {
          id: newUuid(), subscriptionId: d.subscription.id, schoolId: ev.schoolId,
          eventType: ev.eventType, targetDate: ev.targetDate, status: 'failed',
          providerMsgId: null, errorMessage: String(e.message).slice(0, 500), sentAt: new Date().toISOString(),
        });
      }
    }
  }

  // 寄完後再檢查一次：本輪寄送使今日已寄跨過 80 封告警門檻，且寄信前尚未告警時補寄。
  // （寄信前已達門檻者已在步驟 4 告警過，不重複寄。）
  if (!preAlertSent && todaySent < ALERT_DAILY_SENT && todaySent + sentDigests >= ALERT_DAILY_SENT) {
    await sendAlert(env, fetchImpl, 'Resend 額度告警',
      `active 訂閱者 ${activeCount} 人（門檻 ${ALERT_ACTIVE_SUBSCRIBERS}）、今日已寄 ${todaySent + sentDigests} 封（門檻 ${ALERT_DAILY_SENT}，本輪新寄 ${sentDigests} 封）。免費額度為 100 封/天、3,000 封/月，請評估升級 Resend Pro（US$20/月）或切換 Brevo Free（300 封/天）。`);
  }

  // 5. 全部處理完成後更新快照。
  for (const snap of newSnapshots) await upsertSnapshot(env.DB, snap);

  const summary = {
    today, isFirstRun, schools: schools.length, activeSubscribers: activeCount,
    digestsSent: sentDigests, eventsSent: sentEvents, digestsFailed: failedDigests,
    deferredDigests: deferred.length, todaySentBefore: todaySent,
    todaySentAfter: todaySent + sentDigests,
  };
  console.log(`[scheduled] done ${JSON.stringify(summary)}`);
  return summary;
}

// ---------------------------------------------------------------------------
// Google OAuth
// ---------------------------------------------------------------------------

async function fetchJwks(force = false) {
  const now = Date.now();
  if (!force && jwksCache && now - jwksCacheAt < JWKS_TTL_MS) return jwksCache;
  const res = await fetch(GOOGLE_JWKS_URL);
  if (!res.ok) throw new Error('jwks_fetch_failed');
  jwksCache = await res.json();
  jwksCacheAt = now;
  return jwksCache;
}

async function handleGoogleStart(request, env, url) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  const apiOrigin = envOr(env, 'API_ORIGIN', API_ORIGIN_DEFAULT);
  const returnTo = url.searchParams.get('returnTo') || '/manage/';
  if (!isSafeReturnTo(returnTo)) {
    return jsonResponse({ error: 'invalid_returnTo' }, 400);
  }
  const state = randomToken(16);
  const verifier = b64urlEncode(randomToken(32));
  const challenge = await pkceChallenge(verifier);
  const oauthState = b64urlEncode(JSON.stringify({ state, verifier, returnTo }));
  const authUrl = new URL(GOOGLE_AUTH_URL);
  authUrl.searchParams.set('client_id', env.GOOGLE_CLIENT_ID || '');
  authUrl.searchParams.set('redirect_uri', `${apiOrigin}/api/auth/google/callback`);
  authUrl.searchParams.set('response_type', 'code');
  authUrl.searchParams.set('scope', 'openid email profile');
  authUrl.searchParams.set('state', state);
  authUrl.searchParams.set('code_challenge', challenge);
  authUrl.searchParams.set('code_challenge_method', 'S256');
  return new Response(null, {
    status: 302,
    headers: { Location: authUrl.toString(), 'Set-Cookie': oauthCookie(oauthState) },
  });
}

async function handleGoogleCallback(request, env, url) {
  const apiOrigin = envOr(env, 'API_ORIGIN', API_ORIGIN_DEFAULT);
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  const code = url.searchParams.get('code');
  const state = url.searchParams.get('state');
  const cookies = parseCookies(request);
  let saved = null;
  try {
    saved = b64urlDecodeJson(cookies[OAUTH_COOKIE] || '');
  } catch { saved = null; }
  if (!code || !state || !saved || saved.state !== state || !saved.verifier) {
    return jsonResponse({ error: 'invalid_oauth_state' }, 400);
  }
  if (!isSafeReturnTo(saved.returnTo)) {
    return jsonResponse({ error: 'invalid_returnTo' }, 400);
  }

  // 交換 code → tokens。
  const tokenRes = await fetch(GOOGLE_TOKEN_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      code,
      client_id: env.GOOGLE_CLIENT_ID || '',
      client_secret: env.GOOGLE_CLIENT_SECRET || '',
      redirect_uri: `${apiOrigin}/api/auth/google/callback`,
      grant_type: 'authorization_code',
      code_verifier: saved.verifier,
    }),
  });
  const tokenData = await tokenRes.json().catch(() => ({}));
  if (!tokenRes.ok || !tokenData.id_token) {
    console.error(`[auth] token exchange failed: ${tokenRes.status}`);
    return jsonResponse({ error: 'token_exchange_failed' }, 502);
  }

  // 驗證 id_token 簽章（WebCrypto + Google JWKS）與 email_verified。
  let claims;
  try {
    claims = await verifyGoogleIdToken(tokenData.id_token, {
      audience: env.GOOGLE_CLIENT_ID,
      fetchJwks,
    });
  } catch (e) {
    console.error(`[auth] id_token verification failed: ${e.message}`);
    return jsonResponse({ error: 'invalid_id_token' }, 401);
  }

  // 已知邊緣問題採納方案：callback 時即 upsert 一列 subscriptions
  //（status='unsubscribed'、filters_json 為預設值、session_version=1），
  //PUT /me 再將其轉為 active；登出／撤銷在訂閱建立前也能生效，
  //且未訂閱者（status != 'active'）絕對不會收到信。
  const nowIso = new Date().toISOString();
  const existing = await env.DB.prepare(
    'SELECT * FROM subscriptions WHERE google_sub = ?',
  ).bind(claims.sub).first();
  let row = existing;
  if (!existing) {
    const id = newUuid();
    await env.DB.prepare(
      `INSERT INTO subscriptions (id, google_sub, email, display_name, locale, status, session_version, filters_json, unsubscribe_token, unsubscribed_at, created_at, updated_at)
       VALUES (?, ?, ?, ?, 'zh-Hant', 'unsubscribed', 1, ?, ?, NULL, ?, ?)`,
    ).bind(id, claims.sub, claims.email, claims.name, JSON.stringify(defaultFilters()), randomToken(32), nowIso, nowIso).run();
    row = await env.DB.prepare('SELECT * FROM subscriptions WHERE google_sub = ?').bind(claims.sub).first();
  } else if (existing.email !== claims.email || existing.display_name !== claims.name) {
    await env.DB.prepare(
      'UPDATE subscriptions SET email = ?, display_name = ?, updated_at = ? WHERE google_sub = ?',
    ).bind(claims.email, claims.name, nowIso, claims.sub).run();
    row = { ...existing, email: claims.email, display_name: claims.name };
  }

  const sessionJwt = await signSessionJwt({
    googleSub: claims.sub,
    sessionVersion: row.session_version,
    email: claims.email,
    displayName: claims.name,
    secret: env.SESSION_SECRET,
  });
  const redirectTo = `${siteOrigin}${saved.returnTo}`;
  // 注意：Set-Cookie 不可用逗號合併成一條 header，必須分兩次 append。
  const headers = new Headers({ Location: redirectTo });
  headers.append('Set-Cookie', sessionCookie(sessionJwt, 30 * 24 * 3600));
  headers.append('Set-Cookie', clearOauthCookie());
  return new Response(null, { status: 302, headers });
}

// ---------------------------------------------------------------------------
// 訂閱 API
// ---------------------------------------------------------------------------

async function handleGetMe(env, request) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  return jsonResponse({
    user: { email: session.row.email, displayName: session.row.display_name },
    subscription: publicSubscription(session.row),
  });
}

async function handlePutMe(env, request) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  const apiOrigin = envOr(env, 'API_ORIGIN', API_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  const locale = body.locale ?? session.row.locale;
  if (locale !== 'zh-Hant' && locale !== 'en') {
    return jsonResponse({ error: 'invalid_locale' }, 400);
  }
  const validated = validateFilters(body.filters ?? JSON.parse(session.row.filters_json || '{}'));
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  // status 由前端傳入（儲存 'active'、暫停 'paused'、取消 'unsubscribed'）；
  // 未傳預設 'active'；非法值直接 400，絕不寫死 'active'。
  const nextStatus = body.status === undefined ? 'active' : body.status;
  if (nextStatus !== 'active' && nextStatus !== 'paused' && nextStatus !== 'unsubscribed') {
    return jsonResponse({ error: 'invalid_status' }, 400);
  }

  const nowIso = new Date().toISOString();
  const wasActive = session.row.status === 'active';
  const becameActive = nextStatus === 'active' && !wasActive;
  let row = session.row;
  if (row) {
    await env.DB.prepare(
      'UPDATE subscriptions SET locale = ?, status = ?, filters_json = ?, unsubscribed_at = ?, updated_at = ? WHERE google_sub = ?',
    ).bind(locale, nextStatus, JSON.stringify(validated.filters), nextStatus === 'unsubscribed' ? nowIso : null, nowIso, session.payload.sub).run();
    row = { ...row, locale, status: nextStatus, filters_json: JSON.stringify(validated.filters), unsubscribed_at: nextStatus === 'unsubscribed' ? nowIso : null };
  }
  // 首次轉為 active（新建或自 unsubscribed/paused 恢復）寄 1 封訂閱啟用確認信；
  // 轉為 paused / unsubscribed 時不寄。
  // 寄信失敗不影響訂閱建立本身（前端仍回 200；失敗記 log，Roy 可由 Resend 後台查核）。
  if (becameActive) {
    try {
      const mail = buildWelcomeEmail({ subscription: row, siteOrigin, apiOrigin });
      await sendResend(env, fetch, {
        to: row.email, subject: mail.subject, html: mail.html, text: mail.text, headers: mail.headers,
      });
    } catch (e) {
      console.error(`[subscriptions] welcome email failed for ${row.id}: ${e.message}`);
    }
  }
  return jsonResponse({
    user: { email: row.email, displayName: row.display_name },
    subscription: publicSubscription(row),
  });
}

async function handleLogout(env, request) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const session = await getSession(env, request);
  if (session) {
    // session_version + 1，立即作廢舊 JWT。
    await env.DB.prepare(
      'UPDATE subscriptions SET session_version = session_version + 1, updated_at = ? WHERE google_sub = ?',
    ).bind(new Date().toISOString(), session.payload.sub).run();
  }
  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Set-Cookie': clearSessionCookie() },
  });
}

async function handleUnsubscribe(env, request, url) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  const token = url.searchParams.get('token');
  if (!token) return jsonResponse({ error: 'missing_token' }, 400);
  const row = await env.DB.prepare(
    'SELECT * FROM subscriptions WHERE unsubscribe_token = ?',
  ).bind(token).first();
  if (!row) return jsonResponse({ error: 'invalid_token' }, 404);
  if (row.status !== 'unsubscribed') {
    await env.DB.prepare(
      "UPDATE subscriptions SET status = 'unsubscribed', unsubscribed_at = ?, session_version = session_version + 1, updated_at = ? WHERE id = ?",
    ).bind(new Date().toISOString(), new Date().toISOString(), row.id).run();
  }
  return jsonResponse({ ok: true });
}

// ---------------------------------------------------------------------------
// Issue #23 Phase 1：申請準備工作台進度 API（沿用 #19 Session 與 session_version 撤銷）
// ---------------------------------------------------------------------------

/**
 * GET /api/prep/progress → { todayJst, items: [{ schoolId, itemId, status, updatedAt }] }。
 * todayJst 由 Worker 既有的 todayJst() 算出 JST 日期，前端以它減 deadlineDates
 * 算倒數（Roy review #23 缺口 4：與提醒信 T-30/T-7/T-1 零時差，不碰 Date.now()）。
 */
async function handleGetPrepProgress(env, request) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const { results } = await env.DB.prepare(
    'SELECT school_id, item_id, status, updated_at FROM prep_progress WHERE google_sub = ? ORDER BY school_id, item_id',
  ).bind(session.payload.sub).all();
  return jsonResponse({
    todayJst: todayJst(),
    items: (results || []).map((r) => ({
      schoolId: r.school_id,
      itemId: r.item_id,
      status: r.status,
      updatedAt: r.updated_at,
    })),
  });
}

/**
 * PUT /api/prep/progress，body { schoolId, itemId, status } 單項 upsert。
 * 只做格式驗證（Roy review #23 缺口 2：不每次抓 prep.json 做存在性驗證）：
 * schoolId / itemId 須合 /^[a-z0-9][a-z0-9_-]{0,63}$/，status ∈ {todo, doing, done}，
 * 不合法回 400；每帳號最多 500 筆，新增超過上限回 409（更新既有項目不計入上限）。
 */
async function handlePutPrepProgress(env, request) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  const validated = validatePrepProgress(body);
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  const { schoolId, itemId, status } = validated.value;

  const existing = await env.DB.prepare(
    'SELECT status FROM prep_progress WHERE google_sub = ? AND school_id = ? AND item_id = ?',
  ).bind(session.payload.sub, schoolId, itemId).first();
  if (!existing) {
    const countRow = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM prep_progress WHERE google_sub = ?',
    ).bind(session.payload.sub).first();
    if (Number(countRow?.n || 0) >= PREP_PROGRESS_MAX_ITEMS) {
      return jsonResponse({ error: 'prep_progress_limit' }, 409);
    }
  }

  const nowIso = new Date().toISOString();
  await env.DB.prepare(
    `INSERT INTO prep_progress (google_sub, school_id, item_id, status, updated_at)
     VALUES (?, ?, ?, ?, ?)
     ON CONFLICT(google_sub, school_id, item_id) DO UPDATE SET
       status = excluded.status, updated_at = excluded.updated_at`,
  ).bind(session.payload.sub, schoolId, itemId, status, nowIso).run();
  return jsonResponse({ schoolId, itemId, status, updatedAt: nowIso });
}

// ---------------------------------------------------------------------------
// Issue #24 Phase 2：教授論文相關度分析（POST /api/prep/professors/match）
// ---------------------------------------------------------------------------

// faculty_papers.json 記憶體快取（Cache API 不可用時的備援，例如單元測試環境；
// Worker 正式環境優先走 caches.default。兩者 TTL 皆為 10 分鐘，
// 禁止每次配對請求都重新抓取外部靜態檔）。以 url 為 key（目前雖只有單一固定
// URL，keyed 寫法可避免未來多來源時誤用舊快取）。
let facultyPapersMemoryCache = new Map(); // url → { at, data }

/**
 * 取 faculty_papers.json（Cache API 10 分鐘快取，沿用 #23 靜態 JSON 前端直讀
 * 的同一資料來源；Worker 端不直接信任每次外部抓取結果，須為合法 JSON 且含 schools 陣列）。
 * @param {Function} fetchImpl fetch（測試注入用）
 * @param {string} url 公開 faculty_papers.json URL
 * @param {Object} opts { cache }：Cache API 物件（測試可傳 mock；正式環境為 caches.default）
 */
export async function fetchFacultyPapersJson(fetchImpl, url, opts = {}) {
  // cache 未指定時走正式環境的 caches.default；測試可傳 mock cache，
  // 或傳 null 強制走記憶體備援路徑。
  const cache = opts.cache === undefined
    ? (typeof caches !== 'undefined' ? caches.default : null)
    : opts.cache;
  // 抓取＋校驗共用路徑：Cache API 未命中與記憶體備援皆走此處，避免兩份重複邏輯。
  const fetchFresh = async () => {
    const res = await fetchImpl(url, { signal: AbortSignal.timeout(FETCH_TIMEOUT_MS) });
    if (!res.ok) throw new Error(`faculty_papers_http_${res.status}`);
    const data = await res.json();
    if (!data || !Array.isArray(data.schools)) throw new Error('faculty_papers_bad_shape');
    return data;
  };
  if (cache) {
    const cached = await cache.match(url).catch(() => null);
    if (cached) {
      const data = await cached.json().catch(() => null);
      if (data && Array.isArray(data.schools)) return data;
    }
    const data = await fetchFresh();
    // 存入快取供下次請求用；寫入失敗（例如快取空間）不影響本次回傳。
    try {
      const headers = new Headers({ 'Cache-Control': `public, max-age=${FACULTY_PAPERS_CACHE_TTL_MS / 1000}` });
      await cache.put(url, new Response(JSON.stringify(data), { headers }));
    } catch { /* 快取寫入失敗不視為錯誤 */ }
    return data;
  }
  // 無 Cache API 時的備援：模組級記憶體快取（同樣 10 分鐘 TTL，以 url 為 key）。
  const now = Date.now();
  const hit = facultyPapersMemoryCache.get(url);
  if (hit && now - hit.at < FACULTY_PAPERS_CACHE_TTL_MS) return hit.data;
  const data = await fetchFresh();
  facultyPapersMemoryCache.set(url, { at: now, data });
  return data;
}

/**
 * 呼叫 Gemini 2.5 Flash 做關鍵字轉換＋候選教授排序＋研究計畫切入角度。
 * 金鑰取自 Cloudflare Secret GEMINI_API_KEY（本檔與 repo 內絕無真實金鑰值），
 * 以 x-goog-api-key header 傳送，不放 URL query string（避免金鑰進 log／URL）；
 * 錯誤訊息僅含 HTTP 狀態碼，不外洩金鑰。
 * 逾時 20 秒；金鑰未設或呼叫失敗時 throw（呼叫端回 502 且不計用量）。
 * @returns Gemini 回傳的原始 matches 陣列（尚未 grounded 驗證）。
 */
export const AI_CONTROL_USAGE_URL_DEFAULT = 'https://ai.vestential.com/api/usage/report';
const USAGE_REPORT_TIMEOUT_MS = 5000;

/**
 * 背景上報 Gemini Token 用量至 AI Control Center（依 ai-control-center/AGENTS.md 紅線）。
 * 未設定 AI_CONTROL_INTERNAL_API_KEY 時略過；任何網路或 HTTP 錯誤僅記錄狀態碼，
 * 絕不外洩金鑰，亦不中斷或拖慢使用者配對回應。
 */
export async function reportUsageToControlCenter(env, fetchImpl, usage) {
  const apiKey = typeof env?.AI_CONTROL_INTERNAL_API_KEY === 'string'
    ? env.AI_CONTROL_INTERNAL_API_KEY.trim()
    : '';
  if (!apiKey) return false;
  const url = envOr(env, 'AI_CONTROL_USAGE_URL', AI_CONTROL_USAGE_URL_DEFAULT);
  try {
    const res = await fetchImpl(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        project: 'jpmba',
        agent: usage.agent || 'professor-match',
        model: usage.model,
        usedFallback: usage.usedFallback ? 1 : 0,
        promptTokens: Number(usage.promptTokens) || 0,
        completionTokens: Number(usage.completionTokens) || 0,
        totalTokens: Number(usage.totalTokens) || 0,
        execution_ms: Math.max(0, Math.round(Number(usage.executionMs) || 0)),
      }),
      signal: AbortSignal.timeout(USAGE_REPORT_TIMEOUT_MS),
    });
    if (!res.ok) {
      console.error(`[usage] report failed: http_${res.status}`);
      return false;
    }
    return true;
  } catch (e) {
    console.error(`[usage] report error: ${e?.name || 'Error'}`);
    return false;
  }
}

export async function callGeminiProfessorMatch(env, fetchImpl, prompt, opts = {}) {
  const parsed = await callLlmJsonWithFallback(env, fetchImpl, prompt, {
    temperature: 0.2,
    onUsage: opts.onUsage,
    parse: (text) => parseGeminiMatchResponse(text),
  });
  return parsed.matches;
}

async function getProfessorMatchUsage(db, googleSub, today) {
  const row = await db.prepare(
    'SELECT count FROM professor_match_usage WHERE google_sub = ? AND date_jst = ?',
  ).bind(googleSub, today).first();
  return row ? Number(row.count) : 0;
}

async function incrementProfessorMatchUsage(db, googleSub, today) {
  await db.prepare(
    `INSERT INTO professor_match_usage (google_sub, date_jst, count)
     VALUES (?, ?, 1)
     ON CONFLICT(google_sub, date_jst) DO UPDATE SET count = count + 1`,
  ).bind(googleSub, today).run();
}

/**
 * POST /api/prep/professors/match，body { topic, schoolIds? }。
 * 流程：驗證登入（沿用 #19 Session 與 session_version 撤銷，未登入 401）
 * → 校驗 body（400）→ 查 D1 用量，達每日 5 次回 429（body 含 remainingToday: 0）
 * → Cache API 取 faculty_papers.json（10 分鐘快取）
 * → 呼叫 Gemini 2.5 Flash（失敗回 502 且不計用量）
 * → grounded 驗證（捏造教授／論文、實務家一律丟棄）
 * → 成功呼叫才計次，回傳 { matches, remainingToday, disclaimer }。
 * disclaimer 依登入者 locale（subscriptions.locale）取繁中或英文。
 * opts（測試注入用）：{ fetchImpl, cache }。
 */
async function handleProfessorMatch(env, request, opts = {}) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;

  let body = {};
  try { body = await request.json(); } catch { return jsonResponse({ error: 'invalid_json' }, 400); }
  const validated = validateProfessorMatchRequest(body);
  if (!validated.ok) return jsonResponse({ error: validated.error }, 400);
  const { topic, schoolIds } = validated.value;

  const today = todayJst();
  const used = await getProfessorMatchUsage(env.DB, session.payload.sub, today);
  if (used >= PROFESSOR_MATCH_DAILY_LIMIT) {
    return jsonResponse({ error: 'daily_limit', remainingToday: 0 }, 429);
  }

  const fetchImpl = opts.fetchImpl || fetch;
  const facultyUrl = envOr(env, 'FACULTY_PAPERS_JSON_URL', FACULTY_PAPERS_URL_DEFAULT);
  let facultyData;
  try {
    facultyData = await fetchFacultyPapersJson(fetchImpl, facultyUrl, { cache: opts.cache });
  } catch (e) {
    console.error(`[professors] faculty_papers fetch failed: ${e.message}`);
    return jsonResponse({ error: 'faculty_data_unavailable' }, 502);
  }
  if (schoolIds) {
    const known = new Set((facultyData.schools || []).map((s) => s.schoolId));
    if (schoolIds.some((id) => !known.has(id))) {
      return jsonResponse({ error: 'unknown_school_id' }, 400);
    }
  }

  let rawMatches;
  let capturedUsage = null;
  const dispatchUsage = () => {
    if (!capturedUsage) return;
    const p = reportUsageToControlCenter(env, fetchImpl, capturedUsage);
    if (opts.ctx && typeof opts.ctx.waitUntil === 'function') opts.ctx.waitUntil(p);
    else p.catch(() => {});
  };
  try {
    const candidates = selectProfessorCandidates(facultyData, schoolIds);
    rawMatches = await callGeminiProfessorMatch(
      env,
      fetchImpl,
      buildProfessorMatchPrompt(topic, candidates),
      { onUsage: (u) => { capturedUsage = u; } },
    );
  } catch (e) {
    console.error(`[professors] gemini match failed: ${e?.name || 'Error'}: ${e?.message || e}`);
    dispatchUsage();
    return jsonResponse({ error: 'match_service_unavailable' }, 502);
  }
  dispatchUsage();

  const matches = groundProfessorMatches(
    rawMatches,
    // schoolIds 有值時，grounded 驗證只對限定範圍內的學校做：
    // 候選清單外的教授即使在 faculty_papers.json 找得到，也不得回傳。
    schoolIds
      ? { ...facultyData, schools: (facultyData.schools || []).filter((s) => schoolIds.includes(s.schoolId)) }
      : facultyData,
  );
  await incrementProfessorMatchUsage(env.DB, session.payload.sub, today);
  const remainingToday = Math.max(0, PROFESSOR_MATCH_DAILY_LIMIT - used - 1);
  const locale = session.row.locale === 'en' ? 'en' : 'zh-Hant';
  // Issue #103：保存 professor_match 報告供站內回看（不自動寄信，跨校 school_id 為 NULL）。
  const reportId = await createAiReport(env.DB, {
    googleSub: session.payload.sub,
    type: 'professor_match',
    schoolId: null,
    locale,
    payload: {
      topic,
      matches,
      disclaimer: locale === 'en' ? PROFESSOR_DISCLAIMER_EN : PROFESSOR_DISCLAIMER_ZH,
    },
  });
  return jsonResponse({
    ...(reportId ? { reportId } : {}),
    matches,
    remainingToday,
    disclaimer: locale === 'en' ? PROFESSOR_DISCLAIMER_EN : PROFESSOR_DISCLAIMER_ZH,
  });
}

async function handleHealth(env) {
  const activeRow = await env.DB.prepare(
    "SELECT COUNT(*) AS n FROM subscriptions WHERE status = 'active'",
  ).bind().first().catch(() => null);
  const lastRunRow = await env.DB.prepare(
    'SELECT MAX(sent_at) AS t FROM notification_logs',
  ).bind().first().catch(() => null);
  const lastSeenRow = !lastRunRow?.t
    ? await env.DB.prepare('SELECT MAX(last_seen_at) AS t FROM school_snapshots').bind().first().catch(() => null)
    : null;
  return jsonResponse({
    ok: true,
    lastRunAt: lastRunRow?.t || lastSeenRow?.t || null,
    activeSubscribers: activeRow ? Number(activeRow.n) : 0,
  });
}

// ---------------------------------------------------------------------------
// 路由
// ---------------------------------------------------------------------------

export default {
  async fetch(request, env, ctx) {
    const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
    const url = new URL(request.url);

    // CORS preflight（僅允許本站 Origin）。
    if (request.method === 'OPTIONS') {
      const res = new Response(null, { status: 204 });
      return withCors(request, res, siteOrigin);
    }

    let response;
    try {
      if (request.method === 'GET' && url.pathname === '/api/health') {
        response = await handleHealth(env);
      } else if (request.method === 'GET' && url.pathname === '/api/auth/google/start') {
        response = await handleGoogleStart(request, env, url);
      } else if (request.method === 'GET' && url.pathname === '/api/auth/google/callback') {
        response = await handleGoogleCallback(request, env, url);
      } else if (request.method === 'POST' && url.pathname === '/api/auth/logout') {
        response = await handleLogout(env, request);
      } else if (request.method === 'GET' && url.pathname === '/api/prep/progress') {
        response = await handleGetPrepProgress(env, request);
      } else if (request.method === 'PUT' && url.pathname === '/api/prep/progress') {
        response = await handlePutPrepProgress(env, request);
      } else if (request.method === 'POST' && url.pathname === '/api/prep/professors/match') {
        response = await handleProfessorMatch(env, request, { ctx });
      } else if (request.method === 'POST' && url.pathname === '/api/prep/research-topics') {
        // Issue #76：履歷／經歷 → AI 研究主題方向（見 worker/src/research.js）。
        // 履歷原文不落盤、不進 D1；sendAlert／reportUsage 注入同 mock 模式。
        response = await handleResearchTopics(env, request, {
          ctx,
          reportUsage: (e, f, u) => reportUsageToControlCenter(e, f, u),
          sendAlert,
        });
      } else if (request.method === 'POST' && url.pathname === '/api/prep/examples') {
        // Issue #183：個人化範例產生（見 worker/src/examples.js）。原文不落地。
        response = await handlePrepExamples(env, request, {
          ctx,
          reportUsage: (e, f, u) => reportUsageToControlCenter(e, f, u),
          sendAlert,
        });
      } else if (request.method === 'POST' && url.pathname === '/api/prep/interview/mock') {
        // Issue #25 Phase 3A：AI 模擬口試（見 worker/src/mock.js）。
        // sendAlert 注入 mock.js 供站內 token 上限告警用（與 reportUsage 同一注入模式，
        // 避免 mock.js↔index.js 循環 import）。
        response = await handleMockInterview(env, request, {
          ctx,
          reportUsage: (e, f, u) => reportUsageToControlCenter(e, f, u),
          sendAlert,
          // Issue #103：模擬口試完成報告通知信（背景寄送，見 reports.js）。
          sendEmail: (e, f, mail) => sendResend(e, f, mail),
        });
      } else if (request.method === 'GET' && url.pathname === '/api/prep/reports') {
        // Issue #103：我的 AI 報告列表／單筆／刪除（見 worker/src/reports.js）。
        response = await handleListAiReports(env, request);
      } else if ((request.method === 'GET' || request.method === 'DELETE')
        && url.pathname.startsWith('/api/prep/reports/')) {
        const parts = url.pathname.split('/');
        if (parts.length === 5 && parts[4].length > 0) {
          let reportId;
          try {
            reportId = decodeURIComponent(parts[4]);
          } catch {
            response = jsonResponse({ error: 'invalid_report_id' }, 400);
          }
          if (response === undefined) {
            response = request.method === 'GET'
              ? await handleGetAiReport(env, request, reportId)
              : await handleDeleteAiReport(env, request, reportId);
          }
        } else {
          response = jsonResponse({ error: 'not_found' }, 404);
        }
      } else if (request.method === 'GET' && url.pathname === '/api/prep/interview/usage') {
        response = await handleMockInterviewUsage(env, request, { ctx });
      } else if (request.method === 'POST' && url.pathname === '/api/prep/interview/submissions') {
        // Issue #25 Phase 3B：面試投稿（見 worker/src/submissions.js）。
        response = await handleCreateInterviewSubmission(env, request);
      } else if (request.method === 'GET' && url.pathname === '/api/prep/interview/submissions') {
        response = await handleListApprovedSubmissions(env, request);
      } else if (request.method === 'GET' && url.pathname === '/api/prep/interview/submissions/mine') {
        // 注意順序：/mine 必須在 /:id/review 之前比對，否則 "mine" 會被當成 :id。
        response = await handleListMySubmissions(env, request);
      } else if (request.method === 'POST' && url.pathname.startsWith('/api/prep/interview/submissions/')) {
        // 嚴格比對：必須恰為 /api/prep/interview/submissions/:id/review（7 段、:id 非空），
        // startsWith＋endsWith 會誤配 /submissions//review、/submissions/a/b/review；
        // decodeURIComponent 包 try/catch，畸形編碼回 400。
        const parts = url.pathname.split('/');
        if (parts.length === 7 && parts[6] === 'review' && parts[5].length > 0) {
          let submissionId;
          try {
            submissionId = decodeURIComponent(parts[5]);
          } catch {
            response = jsonResponse({ error: 'invalid_submission_id' }, 400);
          }
          if (response === undefined) {
            response = await handleReviewInterviewSubmission(env, request, submissionId);
          }
        } else {
          response = jsonResponse({ error: 'not_found' }, 404);
        }
      } else if (request.method === 'GET' && url.pathname === '/api/subscriptions/me') {
        response = await handleGetMe(env, request);
      } else if (request.method === 'PUT' && url.pathname === '/api/subscriptions/me') {
        response = await handlePutMe(env, request);
      } else if (url.pathname === '/api/subscriptions/unsubscribe') {
        // RFC 8058：一鍵退訂免登入、免 Origin。
        // POST 立即退訂；GET 導向靜態確認頁（防郵件掃描器預載誤觸）。
        if (request.method === 'POST') {
          response = await handleUnsubscribe(env, request, url);
        } else if (request.method === 'GET') {
          const token = url.searchParams.get('token') || '';
          response = new Response(null, {
            status: 302,
            headers: { Location: `${siteOrigin}/manage/?unsubscribe=confirm&token=${encodeURIComponent(token)}` },
          });
        } else {
          response = jsonResponse({ error: 'method_not_allowed' }, 405);
        }
      } else {
        response = jsonResponse({ error: 'not_found' }, 404);
      }
    } catch (e) {
      console.error(`[fetch] ${request.method} ${url.pathname}: ${e.stack || e.message}`);
      response = jsonResponse({ error: 'internal_error' }, 500);
    }
    return withCors(request, response, siteOrigin);
  },

  async scheduled(event, env, ctx) {
    ctx.waitUntil(runScheduled(env).catch((e) => {
      console.error(`[scheduled] fatal: ${e.stack || e.message}`);
    }));
  },
};
