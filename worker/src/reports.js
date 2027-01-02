/**
 * reports.js — Issue #103 AI 報告保存＋完成寄信通知（Worker 側）。
 *
 * Roy 2026-12-16 定案：
 * - 3 種報告（mock_summary / research_topics / professor_match）都存 ai_reports，
 *   供站內「我的報告」回看（/zh-tw/prep/?report=<id>、英文 /prep/?report=<id>）。
 * - 自動寄信只開 mock_summary；模擬口試預設勾選「完成後寄送報告連結到信箱」，
 *   使用者可取消（前端 checkbox，隨最後一輪 answer 送 emailReport 布林）。
 * - 保留 90 天（expires_at），runScheduled 每日清除；使用者可手動刪除單筆。
 * - 履歷原文不落 DB；信件只放標題＋前 1–2 句＋回站按鈕，不塞整份報告。
 * - 寄信 ctx.waitUntil 背景執行，失敗只 log、emailed_at 維持 NULL，
 *   不影響報告回傳；寄信前查今日總寄信數（digest＋報告信），達
 *   DAILY_SEND_CAP（95）即跳過，優先保留 digest 額度。
 * - 單筆查詢 WHERE id = ? AND google_sub = ?，查不到一律 404
 *   （不洩漏他人的 report ID 是否存在）。
 *
 * 本檔刻意不 import index.js（避免循環）：session 小工具為 index.js 複製品
 * （同 mock.js 模式）；寄信函式 sendResend 由 index.js 以 opts.sendEmail 注入。
 *
 * 路由（index.js 接線）：
 * - GET    /api/prep/reports       → handleListAiReports
 * - GET    /api/prep/reports/:id   → handleGetAiReport
 * - DELETE /api/prep/reports/:id   → handleDeleteAiReport
 */
import {
  DAILY_SEND_CAP,
  SITE_ORIGIN_DEFAULT,
  escapeHtml,
  isSessionRevoked,
  newUuid,
  todayJst,
  verifySessionJwt,
} from './core.js';

export const AI_REPORT_TYPES = ['mock_summary', 'research_topics', 'professor_match', 'prep_example'];
/** 報告保留天數（Roy 定案 90 天）。 */
export const AI_REPORT_RETENTION_DAYS = 90;
/** 「我的報告」列表上限（新到舊）。 */
export const AI_REPORT_LIST_LIMIT = 50;

const SESSION_COOKIE = 'mba_session';

// ---------------------------------------------------------------------------
// 小工具（複製自 index.js，見檔頭說明）
// ---------------------------------------------------------------------------

function envOr(env, key, fallback) {
  return env[key] ?? fallback;
}

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    // Issue #159：個人報告清單禁止快取，避免完成 AI 功能後重抓拿到舊清單、需 reload 才刷新。
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...extraHeaders },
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
// 報告建立（3 種 AI 完成時呼叫；失敗只 log，不擋主回傳）
// ---------------------------------------------------------------------------

/**
 * 存一筆 AI 報告。payload 只放 AI 產出（呼叫端保證不含履歷原文）。
 * @returns report id；寫入失敗（如 migration 尚未套用）回 null。
 */
export async function createAiReport(db, { googleSub, type, schoolId = null, locale = 'zh-Hant', payload, now = new Date() }) {
  if (!AI_REPORT_TYPES.includes(type)) return null;
  const id = newUuid();
  const createdAt = now.toISOString();
  const expiresAt = new Date(now.getTime() + AI_REPORT_RETENTION_DAYS * 86400000).toISOString();
  try {
    await db.prepare(
      `INSERT INTO ai_reports (id, google_sub, type, school_id, locale, payload_json, created_at, expires_at, emailed_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)`,
    ).bind(id, googleSub, type, schoolId, locale === 'en' ? 'en' : 'zh-Hant',
      JSON.stringify(payload ?? {}), createdAt, expiresAt).run();
    return id;
  } catch (e) {
    console.error(`[reports] create ${type} failed: ${e.message}`);
    return null;
  }
}

function publicReport(row, { withPayload = false } = {}) {
  const out = {
    id: row.id,
    type: row.type,
    schoolId: row.school_id,
    locale: row.locale,
    createdAt: row.created_at,
    expiresAt: row.expires_at,
    emailedAt: row.emailed_at,
  };
  if (withPayload) {
    try { out.payload = JSON.parse(row.payload_json); } catch { out.payload = {}; }
  }
  return out;
}

// ---------------------------------------------------------------------------
// GET /api/prep/reports — 我的報告列表（新到舊，不含 payload）
// ---------------------------------------------------------------------------

export async function handleListAiReports(env, request) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const { results } = await env.DB.prepare(
    `SELECT id, type, school_id, locale, created_at, expires_at, emailed_at
     FROM ai_reports WHERE google_sub = ? AND expires_at > ?
     ORDER BY created_at DESC LIMIT ?`,
  ).bind(session.payload.sub, new Date().toISOString(), AI_REPORT_LIST_LIMIT).all();
  return jsonResponse({ reports: (results || []).map((r) => publicReport(r)) });
}

// ---------------------------------------------------------------------------
// GET /api/prep/reports/:id — 單筆（含 payload）；非本人／不存在一律 404
// ---------------------------------------------------------------------------

export async function handleGetAiReport(env, request, reportId) {
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const row = await env.DB.prepare(
    'SELECT * FROM ai_reports WHERE id = ? AND google_sub = ? AND expires_at > ?',
  ).bind(reportId, session.payload.sub, new Date().toISOString()).first();
  if (!row) return jsonResponse({ error: 'report_not_found' }, 404);
  return jsonResponse({ report: publicReport(row, { withPayload: true }) });
}

// ---------------------------------------------------------------------------
// DELETE /api/prep/reports/:id — 手動刪除單筆；非本人／不存在一律 404
// ---------------------------------------------------------------------------

export async function handleDeleteAiReport(env, request, reportId) {
  const siteOrigin = envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT);
  if (!checkOrigin(request, siteOrigin)) {
    return jsonResponse({ error: 'bad_origin' }, 403);
  }
  const { session, error } = await requireSession(env, request);
  if (error) return error;
  const row = await env.DB.prepare(
    'SELECT id FROM ai_reports WHERE id = ? AND google_sub = ?',
  ).bind(reportId, session.payload.sub).first();
  if (!row) return jsonResponse({ error: 'report_not_found' }, 404);
  await env.DB.prepare(
    'DELETE FROM ai_reports WHERE id = ? AND google_sub = ?',
  ).bind(reportId, session.payload.sub).run();
  return jsonResponse({ ok: true, id: reportId });
}

// ---------------------------------------------------------------------------
// Resend 每日額度：digest（notification_logs）＋報告信（ai_reports.emailed_at）
// ---------------------------------------------------------------------------

/** 今日（JST）已寄報告信封數；ai_reports 表未建（migration 未套用）時回 0。 */
export async function countTodayReportEmails(db, today) {
  try {
    const row = await db.prepare(
      "SELECT COUNT(*) AS n FROM ai_reports WHERE emailed_at IS NOT NULL AND date(emailed_at, '+9 hours') = ?",
    ).bind(today).first();
    return row ? Number(row.n) : 0;
  } catch {
    return 0;
  }
}

/** 今日總寄信數（digest DISTINCT provider_msg_id ＋報告信）。 */
export async function countTodayAllSent(db, today) {
  const row = await db.prepare(
    "SELECT COUNT(DISTINCT provider_msg_id) AS n FROM notification_logs WHERE status = 'sent' AND provider_msg_id IS NOT NULL AND date(sent_at, '+9 hours') = ?",
  ).bind(today).first();
  const digest = row ? Number(row.n) : 0;
  return digest + await countTodayReportEmails(db, today);
}

// ---------------------------------------------------------------------------
// 模擬口試完成寄信（背景執行；失敗只 log）
// ---------------------------------------------------------------------------

const REPORT_EMAIL_I18N = {
  'zh-Hant': {
    subject: '你的 AI 模擬口試報告已完成 — Japan MBA DB',
    greeting: '你好，',
    intro: '你的 AI 模擬口試已完成，總結建議已保存到「我的報告」，90 天內可回站回看。',
    button: '回站看完整報告',
    footer: 'Japan MBA DB · 日本 MBA/MOT 選校資料庫',
  },
  en: {
    subject: 'Your AI mock interview report is ready — Japan MBA DB',
    greeting: 'Hello,',
    intro: 'Your AI mock interview is complete. The summary & advice has been saved to "My reports" and stays available for 90 days.',
    button: 'View the full report',
    footer: 'Japan MBA DB · Japanese MBA/MOT programme database',
  },
};

/** 信件組裝（純函式）：只放標題＋總結前 1–2 句＋回站按鈕，不塞整份報告。 */
export function buildMockReportEmail({ reportId, summary, locale = 'zh-Hant', siteOrigin = SITE_ORIGIN_DEFAULT }) {
  const loc = locale === 'en' ? 'en' : 'zh-Hant';
  const t = REPORT_EMAIL_I18N[loc];
  const path = loc === 'en' ? '/prep/' : '/zh-tw/prep/';
  const reportUrl = `${siteOrigin}${path}?report=${encodeURIComponent(reportId)}`;
  const summaryText = String(summary || '').trim();
  const excerpt = summaryText.slice(0, 160) + (summaryText.length > 160 ? '…' : '');
  const html = `<p>${t.greeting}</p><p>${t.intro}</p>`
    + (excerpt ? `<p style="color:#444;">${escapeHtml(excerpt)}</p>` : '')
    + `<p><a href="${reportUrl}">${t.button}</a></p>`
    + `<p style="color:#888;font-size:12px;">${t.footer}</p>`;
  const text = `${t.greeting}\n\n${t.intro}\n`
    + (excerpt ? `\n${excerpt}\n` : '')
    + `\n${t.button}: ${reportUrl}\n\n${t.footer}`;
  return { subject: t.subject, html, text, headers: {} };
}

/**
 * 背景寄送模擬口試報告通知信。opts.sendEmail(env, fetchImpl, mail) 由
 * index.js 注入（sendResend）；未注入或額度已達 DAILY_SEND_CAP 時跳過。
 * 成功才寫 emailed_at；失敗只 log（emailed_at 維持 NULL）。
 */
export async function sendMockReportEmail(env, opts, { reportId, to, summary, locale }) {
  if (!reportId || !to || typeof opts?.sendEmail !== 'function') return false;
  try {
    const today = todayJst(opts.now || new Date());
    const sentToday = await countTodayAllSent(env.DB, today);
    if (sentToday >= DAILY_SEND_CAP) {
      console.log(`[reports] skip report email ${reportId}: daily cap ${sentToday}/${DAILY_SEND_CAP}`);
      return false;
    }
    const mail = buildMockReportEmail({
      reportId,
      summary,
      locale,
      siteOrigin: envOr(env, 'SITE_ORIGIN', SITE_ORIGIN_DEFAULT),
    });
    await opts.sendEmail(env, opts.fetchImpl || fetch, {
      to, subject: mail.subject, html: mail.html, text: mail.text, headers: mail.headers,
    });
    await env.DB.prepare(
      'UPDATE ai_reports SET emailed_at = ? WHERE id = ?',
    ).bind(new Date().toISOString(), reportId).run();
    return true;
  } catch (e) {
    console.error(`[reports] report email ${reportId} failed: ${e.message}`);
    return false;
  }
}

/** 以 ctx.waitUntil 背景寄信（無 ctx 時 fire-and-forget），不擋主回傳。 */
export function scheduleMockReportEmail(env, opts, args) {
  const p = sendMockReportEmail(env, opts, args);
  if (opts?.ctx && typeof opts.ctx.waitUntil === 'function') opts.ctx.waitUntil(p);
  else p.catch(() => {});
}

// ---------------------------------------------------------------------------
// 90 天到期清除（掛 runScheduled 每日執行；表未建時靜默跳過）
// ---------------------------------------------------------------------------

export async function cleanupExpiredAiReports(db, now = new Date()) {
  try {
    const res = await db.prepare(
      'DELETE FROM ai_reports WHERE expires_at < ?',
    ).bind(now.toISOString()).run();
    return Number(res?.meta?.changes || 0);
  } catch (e) {
    console.error(`[reports] cleanup failed: ${e.message}`);
    return 0;
  }
}
