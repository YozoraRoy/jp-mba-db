/**
 * reports.test.js — Issue #103 AI 報告保存＋寄信通知測試（node:test）。
 * 以真實 Worker fetch handler + 記憶體 fake D1 + 簽發 Session JWT 驗證：
 * 列表／單筆／刪除的存取控制（他人報告一律 404）、未登入 401、DELETE 缺
 * Origin 403、到期報告不可見、90 天清除、寄信成功寫 emailed_at、寄信失敗
 * 不拋錯且 emailed_at 維持 NULL、今日總寄信達 95 上限跳過寄信。
 * 執行：node --test src/reports.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './index.js';
import { signSessionJwt, todayJst } from './core.js';
import {
  buildMockReportEmail,
  cleanupExpiredAiReports,
  countTodayAllSent,
  createAiReport,
  sendMockReportEmail,
} from './reports.js';

const SECRET = 'test-session-secret-' + 's'.repeat(40);
const SITE_ORIGIN = 'https://mba.vestential.com';
const API_ORIGIN = 'https://mba-api.vestential.com';
const NOW = new Date('2026-12-16T03:00:00Z'); // JST 2026-12-16 12:00

function makeRow(googleSub = 'google-1') {
  return {
    id: `sub-${googleSub}`,
    google_sub: googleSub,
    email: `${googleSub}@example.com`,
    display_name: 'A',
    locale: 'zh-Hant',
    status: 'active',
    session_version: 1,
    filters_json: '{}',
    unsubscribe_token: 'tok',
    unsubscribed_at: null,
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-10T00:00:00Z',
  };
}

function reportRow(overrides = {}) {
  return {
    id: 'report-1',
    google_sub: 'google-1',
    type: 'mock_summary',
    school_id: 'kyushu-qbs',
    locale: 'zh-Hant',
    payload_json: JSON.stringify({ summary: '總結內容', feedback: '回饋', history: [] }),
    created_at: '2026-12-16T02:00:00Z',
    expires_at: '2027-03-16T02:00:00Z',
    emailed_at: null,
    ...overrides,
  };
}

// 記憶體 fake D1：subscriptions 多列 + ai_reports 陣列 + notification_logs 計數。
function makeFakeDb({ subs = [makeRow()], reports = [], logs = [] } = {}) {
  const state = { subs, reports: [...reports], logs };
  const db = {
    state,
    prepare(sql) {
      const stmt = {
        _args: [],
        bind(...args) { stmt._args = args; return stmt; },
        async first() {
          if (sql.includes('FROM subscriptions WHERE google_sub')) {
            const [sub] = stmt._args;
            return state.subs.find((r) => r.google_sub === sub) || null;
          }
          if (sql.includes('COUNT(DISTINCT provider_msg_id)')) {
            const [today] = stmt._args;
            const ids = new Set();
            for (const r of state.logs) {
              if (r.status !== 'sent' || !r.provider_msg_id) continue;
              const jst = new Date(new Date(r.sent_at).getTime() + 9 * 3600 * 1000)
                .toISOString().slice(0, 10);
              if (jst === today) ids.add(r.provider_msg_id);
            }
            return { n: ids.size };
          }
          if (sql.includes('COUNT(*) AS n FROM ai_reports')) {
            const [today] = stmt._args;
            let n = 0;
            for (const r of state.reports) {
              if (!r.emailed_at) continue;
              const jst = new Date(new Date(r.emailed_at).getTime() + 9 * 3600 * 1000)
                .toISOString().slice(0, 10);
              if (jst === today) n++;
            }
            return { n };
          }
          if (sql.includes('FROM ai_reports WHERE id = ? AND google_sub = ?')) {
            const [id, sub, nowIso] = stmt._args;
            return state.reports.find((r) => r.id === id && r.google_sub === sub
              && (nowIso === undefined || r.expires_at > nowIso)) || null;
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async all() {
          if (sql.includes('FROM ai_reports WHERE google_sub = ?')) {
            const [sub, nowIso, limit] = stmt._args;
            const results = state.reports
              .filter((r) => r.google_sub === sub && r.expires_at > nowIso)
              .sort((a, b) => (a.created_at < b.created_at ? 1 : -1))
              .slice(0, limit);
            return { results };
          }
          throw new Error(`fakeDb.all: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('INSERT INTO ai_reports')) {
            const [id, google_sub, type, school_id, locale, payload_json, created_at, expires_at] = stmt._args;
            state.reports.push({
              id, google_sub, type, school_id, locale, payload_json,
              created_at, expires_at, emailed_at: null,
            });
            return { meta: { changes: 1 } };
          }
          if (sql.includes('UPDATE ai_reports SET emailed_at')) {
            const [emailed_at, id] = stmt._args;
            const r = state.reports.find((x) => x.id === id);
            if (r) r.emailed_at = emailed_at;
            return { meta: { changes: r ? 1 : 0 } };
          }
          if (sql.includes('DELETE FROM ai_reports WHERE id = ?')) {
            const [id, sub] = stmt._args;
            const before = state.reports.length;
            state.reports = state.reports.filter((r) => !(r.id === id && r.google_sub === sub));
            return { meta: { changes: before - state.reports.length } };
          }
          if (sql.includes('DELETE FROM ai_reports WHERE expires_at < ?')) {
            const [nowIso] = stmt._args;
            const before = state.reports.length;
            state.reports = state.reports.filter((r) => r.expires_at >= nowIso);
            return { meta: { changes: before - state.reports.length } };
          }
          throw new Error(`fakeDb.run: unsupported SQL: ${sql}`);
        },
      };
      return stmt;
    },
  };
  return db;
}

function makeEnv(db) {
  return { DB: db, SESSION_SECRET: SECRET, SITE_ORIGIN, API_ORIGIN };
}

async function tokenFor(googleSub = 'google-1') {
  return signSessionJwt({
    googleSub, sessionVersion: 1,
    email: `${googleSub}@example.com`, displayName: 'A', secret: SECRET,
  });
}

async function reportsFetch(env, method, path, token, { origin = true } = {}) {
  const headers = {};
  if (token) headers.Cookie = `mba_session=${token}`;
  if (origin && method === 'DELETE') headers.Origin = SITE_ORIGIN;
  const res = await worker.fetch(new Request(`${API_ORIGIN}${path}`, { method, headers }), env);
  return { status: res.status, headers: res.headers, json: await res.json().catch(() => ({})) };
}

test('列表：只回自己的未到期報告，新到舊，不含 payload', async () => {
  const db = makeFakeDb({
    reports: [
      reportRow({ id: 'r-old', created_at: '2026-12-15T02:00:00Z' }),
      reportRow({ id: 'r-new', created_at: '2026-12-16T02:00:00Z', type: 'research_topics' }),
      reportRow({ id: 'r-other', google_sub: 'google-2' }),
      reportRow({ id: 'r-expired', expires_at: '2026-12-01T00:00:00Z' }),
    ],
  });
  const { status, headers, json } = await reportsFetch(makeEnv(db), 'GET', '/api/prep/reports', await tokenFor());
  assert.equal(status, 200);
  // Issue #159：清單禁止快取，完成 AI 功能後重抓不可拿到舊清單。
  assert.equal(headers.get('Cache-Control'), 'no-store');
  assert.deepEqual(json.reports.map((r) => r.id), ['r-new', 'r-old']);
  assert.equal(json.reports[0].payload, undefined);
  assert.equal(json.reports[0].schoolId, 'kyushu-qbs');
});

test('單筆：本人可看含 payload；他人／不存在／到期一律 404；未登入 401', async () => {
  const db = makeFakeDb({
    subs: [makeRow(), makeRow('google-2')],
    reports: [
      reportRow(),
      reportRow({ id: 'r-expired', expires_at: '2026-12-01T00:00:00Z' }),
    ],
  });
  const env = makeEnv(db);
  const mine = await reportsFetch(env, 'GET', '/api/prep/reports/report-1', await tokenFor());
  assert.equal(mine.status, 200);
  assert.equal(mine.json.report.payload.summary, '總結內容');
  assert.equal(mine.headers.get('Cache-Control'), 'no-store');

  const other = await reportsFetch(env, 'GET', '/api/prep/reports/report-1', await tokenFor('google-2'));
  assert.equal(other.status, 404);
  const missing = await reportsFetch(env, 'GET', '/api/prep/reports/nope', await tokenFor());
  assert.equal(missing.status, 404);
  const expired = await reportsFetch(env, 'GET', '/api/prep/reports/r-expired', await tokenFor());
  assert.equal(expired.status, 404);
  const anon = await reportsFetch(env, 'GET', '/api/prep/reports/report-1', null);
  assert.equal(anon.status, 401);
});

test('刪除：本人可刪；他人 404 不刪；缺 Origin 403', async () => {
  const db = makeFakeDb({ subs: [makeRow(), makeRow('google-2')], reports: [reportRow()] });
  const env = makeEnv(db);
  const noOrigin = await reportsFetch(env, 'DELETE', '/api/prep/reports/report-1', await tokenFor(), { origin: false });
  assert.equal(noOrigin.status, 403);
  const other = await reportsFetch(env, 'DELETE', '/api/prep/reports/report-1', await tokenFor('google-2'));
  assert.equal(other.status, 404);
  assert.equal(db.state.reports.length, 1);
  const mine = await reportsFetch(env, 'DELETE', '/api/prep/reports/report-1', await tokenFor());
  assert.equal(mine.status, 200);
  assert.equal(mine.headers.get('Cache-Control'), 'no-store');
  assert.equal(db.state.reports.length, 0);
});

test('createAiReport：expires_at 為 +90 天；壞 type 回 null 不寫入', async () => {
  const db = makeFakeDb();
  const id = await createAiReport(db, {
    googleSub: 'google-1', type: 'professor_match', schoolId: null,
    locale: 'en', payload: { matches: [] }, now: NOW,
  });
  assert.ok(id);
  const row = db.state.reports[0];
  assert.equal(row.created_at, NOW.toISOString());
  assert.equal(row.expires_at, new Date(NOW.getTime() + 90 * 86400000).toISOString());
  assert.equal(row.emailed_at, null);
  const bad = await createAiReport(db, { googleSub: 'google-1', type: 'nope', payload: {}, now: NOW });
  assert.equal(bad, null);
  assert.equal(db.state.reports.length, 1);
});

test('寄信：成功寫 emailed_at，信件含回站連結與摘要開頭、不含整份報告', async () => {
  const db = makeFakeDb({ reports: [reportRow()] });
  const sent = [];
  const ok = await sendMockReportEmail(makeEnv(db), {
    now: NOW,
    sendEmail: async (env, fetchImpl, mail) => { sent.push(mail); return 'msg-1'; },
  }, { reportId: 'report-1', to: 'a@example.com', summary: '總結第一句。後續內容很長'.repeat(50), locale: 'zh-Hant' });
  assert.equal(ok, true);
  assert.equal(sent.length, 1);
  assert.ok(sent[0].text.includes('/zh-tw/prep/?report=report-1'));
  assert.ok(sent[0].text.includes('總結第一句'));
  assert.ok(db.state.reports[0].emailed_at);
});

test('寄信失敗：不拋錯、emailed_at 維持 NULL', async () => {
  const db = makeFakeDb({ reports: [reportRow()] });
  const ok = await sendMockReportEmail(makeEnv(db), {
    now: NOW,
    sendEmail: async () => { throw new Error('resend_error_500'); },
  }, { reportId: 'report-1', to: 'a@example.com', summary: 'x', locale: 'zh-Hant' });
  assert.equal(ok, false);
  assert.equal(db.state.reports[0].emailed_at, null);
});

test('額度：今日 digest＋報告信達 95 上限時跳過寄信；countTodayAllSent 合計兩者', async () => {
  const today = todayJst(NOW);
  const logs = Array.from({ length: 94 }, (_, i) => ({
    status: 'sent', provider_msg_id: `msg-${i}`, sent_at: NOW.toISOString(),
  }));
  const db = makeFakeDb({
    reports: [reportRow(), reportRow({ id: 'r-sent', emailed_at: NOW.toISOString() })],
    logs,
  });
  assert.equal(await countTodayAllSent(db, today), 95);
  let called = false;
  const ok = await sendMockReportEmail(makeEnv(db), {
    now: NOW,
    sendEmail: async () => { called = true; return 'msg-x'; },
  }, { reportId: 'report-1', to: 'a@example.com', summary: 'x', locale: 'zh-Hant' });
  assert.equal(ok, false);
  assert.equal(called, false);
  assert.equal(db.state.reports[0].emailed_at, null);
});

test('到期清除：只刪 expires_at 已過的列', async () => {
  const db = makeFakeDb({
    reports: [
      reportRow({ id: 'r-expired', expires_at: '2026-12-15T00:00:00Z' }),
      reportRow({ id: 'r-live' }),
    ],
  });
  const removed = await cleanupExpiredAiReports(db, NOW);
  assert.equal(removed, 1);
  assert.deepEqual(db.state.reports.map((r) => r.id), ['r-live']);
});

test('buildMockReportEmail：英文版走 /prep/ 路徑，摘要 HTML 跳脫', () => {
  const mail = buildMockReportEmail({
    reportId: 'abc', summary: '<script>alert(1)</script>', locale: 'en',
  });
  assert.ok(mail.text.includes('/prep/?report=abc'));
  assert.ok(!mail.html.includes('<script>'));
  assert.ok(mail.html.includes('&lt;script&gt;'));
});

test('buildMockReportEmail：摘要不足 160 字不加刪節號，超過才加', () => {
  const short = buildMockReportEmail({ reportId: 'abc', summary: '短摘要', locale: 'zh-Hant' });
  assert.ok(short.text.includes('短摘要'));
  assert.ok(!short.text.includes('短摘要…'));
  assert.ok(!short.html.includes('短摘要…'));
  const long = buildMockReportEmail({ reportId: 'abc', summary: 'あ'.repeat(200), locale: 'zh-Hant' });
  assert.ok(long.text.includes('あ'.repeat(160) + '…'));
  assert.ok(!long.text.includes('あ'.repeat(161)));
});
