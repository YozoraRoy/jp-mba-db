/**
 * api.test.js — Issue #19 v2.1 PUT /api/subscriptions/me 狀態處理測試（node:test）。
 * 以真實 Worker fetch handler + 記憶體 fake D1 + 簽發的 Session JWT 驗證：
 * 暫停／取消訂閱確實寫入 DB、首次啟用寄歡迎信、非法 status 拒絕。
 * 執行：node --test src/api.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './index.js';
import { defaultFilters, signSessionJwt } from './core.js';

const SECRET = 'test-session-secret-' + 's'.repeat(40);
const NOW_MS = Date.parse('2026-12-10T00:00:00Z');

// 歡迎信走全域 fetch（handlePutMe 用 sendResend(env, fetch, ...)）：
// 測試內 stub 掉，記錄寄信次數，不真的打 Resend。
const resendCalls = [];
globalThis.fetch = async (url, opts) => {
  resendCalls.push({ url: String(url), body: opts?.body ? JSON.parse(opts.body) : null });
  return { ok: true, json: async () => ({ id: 're_welcome_1' }) };
};

function makeRow(overrides = {}) {
  return {
    id: 'sub-1',
    google_sub: 'google-1',
    email: 'a@example.com',
    display_name: 'A',
    locale: 'zh-Hant',
    status: 'unsubscribed', // OAuth callback 先建的列
    session_version: 1,
    filters_json: JSON.stringify(defaultFilters()),
    unsubscribe_token: 'tok-1',
    unsubscribed_at: null,
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-10T00:00:00Z',
    ...overrides,
  };
}

function makeFakeDb(row) {
  const state = { row, submissions: [], grants: [] };
  const db = {
    state,
    prepare(sql) {
      const stmt = {
        _args: [],
        bind(...args) { stmt._args = args; return stmt; },
        async first() {
          if (sql.includes('FROM subscriptions WHERE google_sub')) {
            const [sub] = stmt._args;
            return state.row && state.row.google_sub === sub ? state.row : null;
          }
          if (sql.includes('FROM interview_submissions WHERE id')) {
            const found = state.submissions.find((r) => r.id === stmt._args[0]);
            return found ? { ...found } : null;
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('UPDATE subscriptions SET locale')) {
            const [locale, status, filters_json, unsubscribed_at, updated_at, google_sub] = stmt._args;
            if (state.row && state.row.google_sub === google_sub) {
              Object.assign(state.row, { locale, status, filters_json, unsubscribed_at, updated_at });
            }
            return {};
          }
          if (sql.includes('UPDATE interview_submissions SET status')) {
            const [status, reviewed_at, id] = stmt._args;
            const row = state.submissions.find((r) => r.id === id);
            if (!row || row.status !== 'pending') return { meta: { changes: 0 } };
            row.status = status;
            row.reviewed_at = reviewed_at;
            return { meta: { changes: 1 } };
          }
          if (sql.includes('INSERT INTO mock_interview_grants')) {
            const [google_sub, month_jst, bonus_sessions, submission_id, granted_at] = stmt._args;
            if (state.grants.some((g) => g.submission_id === submission_id)) {
              throw new Error('UNIQUE constraint failed: mock_interview_grants.submission_id');
            }
            state.grants.push({ google_sub, month_jst, bonus_sessions, submission_id, granted_at });
            return {};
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
  return {
    DB: db,
    RESEND_API_KEY: 're_test_key',
    SESSION_SECRET: SECRET,
    SITE_ORIGIN: 'https://mba.vestential.com',
    API_ORIGIN: 'https://mba-api.vestential.com',
    MAIL_FROM: 'Vestential Japan MBA <notify@mba.vestential.com>',
    MAIL_REPLY_TO: 'mba@vestential.com',
    ALERT_TO: 'mba@vestential.com',
  };
}

async function putMe(env, token, body) {
  const res = await worker.fetch(new Request('https://mba-api.vestential.com/api/subscriptions/me', {
    method: 'PUT',
    headers: {
      Origin: 'https://mba.vestential.com',
      Cookie: `mba_session=${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  }), env);
  return { status: res.status, json: await res.json() };
}

async function sessionToken(sv = 1, sub = 'google-1') {
  return signSessionJwt({
    googleSub: sub, sessionVersion: sv,
    email: 'a@example.com', displayName: 'A', secret: SECRET, nowMs: NOW_MS,
  });
}

async function reviewPost(env, token, path, body) {
  const res = await worker.fetch(new Request(`https://mba-api.vestential.com${path}`, {
    method: 'POST',
    headers: {
      Origin: 'https://mba.vestential.com',
      Cookie: `mba_session=${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  }), env);
  return { status: res.status, json: await res.json() };
}

function makeReviewEnv() {
  const db = makeFakeDb(makeRow({ google_sub: 'google-admin', email: 'admin@example.com' }));
  db.state.submissions.push({
    id: 's-1', google_sub: 'google-1', school_id: 'kyushu-qbs', year: 2026, round: '前期',
    category: 'general', question: '為什麼想讀 MBA？', question_en: null,
    status: 'pending', created_at: '2026-12-11T10:00:00Z', reviewed_at: null,
  });
  const env = makeEnv(db);
  env.ADMIN_GOOGLE_SUBS = 'google-admin';
  return { db, env };
}

test('Blocking 1：首次儲存（未傳 status）轉為 active 並寄 1 封歡迎信', async () => {
  const db = makeFakeDb(makeRow({ status: 'unsubscribed' }));
  const env = makeEnv(db);
  resendCalls.length = 0;
  const token = await sessionToken();
  const { status, json } = await putMe(env, token, { filters: defaultFilters() });
  assert.equal(status, 200);
  assert.equal(json.subscription.status, 'active');
  assert.equal(db.state.row.status, 'active');
  assert.equal(db.state.row.unsubscribed_at, null);
  assert.equal(resendCalls.length, 1); // 首次轉 active 寄歡迎信
});

test('Blocking 1：暫停與取消確實寫入 DB，且不寄歡迎信', async () => {
  // 暫停。
  const db = makeFakeDb(makeRow({ status: 'active' }));
  const env = makeEnv(db);
  resendCalls.length = 0;
  const token = await sessionToken();
  let r = await putMe(env, token, { status: 'paused', filters: defaultFilters() });
  assert.equal(r.status, 200);
  assert.equal(r.json.subscription.status, 'paused');
  assert.equal(db.state.row.status, 'paused');
  assert.equal(db.state.row.unsubscribed_at, null);
  assert.equal(resendCalls.length, 0);

  // 取消。
  r = await putMe(env, token, { status: 'unsubscribed', filters: defaultFilters() });
  assert.equal(r.status, 200);
  assert.equal(r.json.subscription.status, 'unsubscribed');
  assert.equal(db.state.row.status, 'unsubscribed');
  assert.ok(db.state.row.unsubscribed_at); // 轉 unsubscribed 寫入當下時間
  assert.equal(resendCalls.length, 0);

  // 自 paused 恢復為 active：狀態回 active 且寄歡迎信。
  const db2 = makeFakeDb(makeRow({ status: 'paused' }));
  const env2 = makeEnv(db2);
  resendCalls.length = 0;
  r = await putMe(env2, token, { status: 'active', filters: defaultFilters() });
  assert.equal(r.status, 200);
  assert.equal(db2.state.row.status, 'active');
  assert.equal(db2.state.row.unsubscribed_at, null);
  assert.equal(resendCalls.length, 1);
});

test('Blocking 1：非法 status 回 400，DB 不變', async () => {
  const db = makeFakeDb(makeRow({ status: 'active' }));
  const env = makeEnv(db);
  const token = await sessionToken();
  const r = await putMe(env, token, { status: 'deleted', filters: defaultFilters() });
  assert.equal(r.status, 400);
  assert.equal(r.json.error, 'invalid_status');
  assert.equal(db.state.row.status, 'active');
});

test('Blocking 1：未傳 status 且已是 active 時不重寄歡迎信', async () => {
  const db = makeFakeDb(makeRow({ status: 'active' }));
  const env = makeEnv(db);
  resendCalls.length = 0;
  const token = await sessionToken();
  const r = await putMe(env, token, { filters: defaultFilters() });
  assert.equal(r.status, 200);
  assert.equal(r.json.subscription.status, 'active');
  assert.equal(resendCalls.length, 0);
});

test('POST /:id/review (c)4：嚴格路由比對——畸形編碼回 400；雙斜線／多段路徑不進 review handler', async () => {
  const { db, env } = makeReviewEnv();
  const token = await sessionToken(1, 'google-admin');
  // 正常路徑進 handler：核准成功。
  let r = await reviewPost(env, token, '/api/prep/interview/submissions/s-1/review', { status: 'approved' });
  assert.equal(r.status, 200);
  assert.equal(r.json.status, 'approved');
  assert.equal(db.state.submissions[0].status, 'approved');
  assert.equal(db.state.grants.length, 1);

  // 畸形編碼 %ZZ：decodeURIComponent 拋錯 → 400 而非 500。
  r = await reviewPost(env, token, '/api/prep/interview/submissions/%ZZ/review', { status: 'approved' });
  assert.equal(r.status, 400);
  assert.equal(r.json.error, 'invalid_submission_id');

  // /submissions//review：空 :id，不進 review handler → 404 not_found。
  r = await reviewPost(env, token, '/api/prep/interview/submissions//review', { status: 'approved' });
  assert.equal(r.status, 404);
  assert.equal(r.json.error, 'not_found');

  // /submissions/a/b/review：多一段，不進 review handler → 404 not_found。
  r = await reviewPost(env, token, '/api/prep/interview/submissions/a/b/review', { status: 'approved' });
  assert.equal(r.status, 404);
  assert.equal(r.json.error, 'not_found');
});

test('parseCookies：畸形 cookie 值跳過該項、不拋錯（回 401 而非 500）', async () => {
  const db = makeFakeDb(makeRow({ status: 'active' }));
  const env = makeEnv(db);
  const res = await worker.fetch(new Request('https://mba-api.vestential.com/api/subscriptions/me', {
    method: 'GET',
    headers: { Cookie: 'mba_session=%ZZ; other=ok' },
  }), env);
  assert.equal(res.status, 401);
  assert.equal((await res.json()).error, 'unauthorized');
});
