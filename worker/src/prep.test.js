/**
 * prep.test.js — Issue #23 Phase 1 GET / PUT /api/prep/progress 測試（node:test）。
 * 以真實 Worker fetch handler + 記憶體 fake D1 + 簽發的 Session JWT 驗證：
 * 格式驗證（壞 id／壞 status → 400）、500 筆上限（新增 → 409、更新既有 → 200）、
 * GET 回傳 todayJst、session_version 撤銷後拒絕（401）、put/get 往返。
 * 執行：node --test src/prep.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './index.js';
import { todayJst, validatePrepProgress } from './core.js';

const SECRET = 'test-session-secret-' + 's'.repeat(40);
const SITE_ORIGIN = 'https://mba.vestential.com';
const API_ORIGIN = 'https://mba-api.vestential.com';

function makeRow(overrides = {}) {
  return {
    id: 'sub-1',
    google_sub: 'google-1',
    email: 'a@example.com',
    display_name: 'A',
    locale: 'zh-Hant',
    status: 'active',
    session_version: 1,
    filters_json: '{}',
    unsubscribe_token: 'tok-1',
    unsubscribed_at: null,
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-10T00:00:00Z',
    ...overrides,
  };
}

// 記憶體 fake D1：subscriptions 單列 + prep_progress Map（key: sub|school|item）。
function makeFakeDb(row, seedItems = []) {
  const state = {
    row,
    progress: new Map(seedItems.map((it) => [`${it.google_sub}|${it.school_id}|${it.item_id}`, { ...it }])),
  };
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
          if (sql.includes('FROM prep_progress WHERE google_sub = ? AND school_id')) {
            const [sub, schoolId, itemId] = stmt._args;
            return state.progress.get(`${sub}|${schoolId}|${itemId}`) || null;
          }
          if (sql.includes('SELECT COUNT(*) AS n FROM prep_progress')) {
            const [sub] = stmt._args;
            let n = 0;
            for (const key of state.progress.keys()) {
              if (key.startsWith(`${sub}|`)) n++;
            }
            return { n };
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async all() {
          if (sql.includes('FROM prep_progress WHERE google_sub')) {
            const [sub] = stmt._args;
            const results = [...state.progress.values()]
              .filter((it) => it.google_sub === sub)
              .sort((a, b) => (a.school_id + a.item_id < b.school_id + b.item_id ? -1 : 1));
            return { results };
          }
          throw new Error(`fakeDb.all: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('INSERT INTO prep_progress')) {
            const [google_sub, school_id, item_id, status, updated_at] = stmt._args;
            state.progress.set(`${google_sub}|${school_id}|${item_id}`, {
              google_sub, school_id, item_id, status, updated_at,
            });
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
    SESSION_SECRET: SECRET,
    SITE_ORIGIN,
    API_ORIGIN,
    MAIL_FROM: 'Vestential Japan MBA <notify@mba.vestential.com>',
    MAIL_REPLY_TO: 'mba@vestential.com',
    ALERT_TO: 'mba@vestential.com',
  };
}

async function prepFetch(env, method, token, body) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Cookie = `mba_session=${token}`;
  if (method === 'PUT') headers.Origin = SITE_ORIGIN;
  const res = await worker.fetch(new Request(`${API_ORIGIN}/api/prep/progress`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  }), env);
  return { status: res.status, json: await res.json() };
}

async function sessionToken(sv = 1) {
  const { signSessionJwt } = await import('./core.js');
  return signSessionJwt({
    googleSub: 'google-1', sessionVersion: sv,
    email: 'a@example.com', displayName: 'A', secret: SECRET,
  });
}

test('validatePrepProgress：合法與非法輸入', () => {
  assert.equal(validatePrepProgress({ schoolId: 'tus-mot', itemId: 'application_form', status: 'doing' }).ok, true);
  assert.equal(validatePrepProgress({ schoolId: 'Bad ID!', itemId: 'application_form', status: 'todo' }).error, 'invalid_school_id');
  assert.equal(validatePrepProgress({ schoolId: 'tus-mot', itemId: 'Application Form', status: 'todo' }).error, 'invalid_item_id');
  assert.equal(validatePrepProgress({ schoolId: 'tus-mot', itemId: 'application_form', status: 'finished' }).error, 'invalid_status');
  assert.equal(validatePrepProgress(null).error, 'invalid_body');
  assert.equal(validatePrepProgress({ schoolId: '', itemId: 'x', status: 'todo' }).error, 'invalid_school_id');
});

test('GET：新用戶回傳 todayJst 與空 items', async () => {
  const db = makeFakeDb(makeRow());
  const token = await sessionToken();
  const { status, json } = await prepFetch(makeEnv(db), 'GET', token);
  assert.equal(status, 200);
  assert.equal(json.todayJst, todayJst());
  assert.deepEqual(json.items, []);
});

test('PUT/GET 往返：單項 upsert、再次 PUT 更新狀態', async () => {
  const db = makeFakeDb(makeRow());
  const env = makeEnv(db);
  const token = await sessionToken();
  let r = await prepFetch(env, 'PUT', token, { schoolId: 'tus-mot', itemId: 'application_form', status: 'doing' });
  assert.equal(r.status, 200);
  assert.equal(r.json.status, 'doing');
  assert.equal(r.json.schoolId, 'tus-mot');
  assert.equal(r.json.itemId, 'application_form');
  assert.ok(r.json.updatedAt);

  r = await prepFetch(env, 'PUT', token, { schoolId: 'tus-mot', itemId: 'application_form', status: 'done' });
  assert.equal(r.status, 200);
  assert.equal(r.json.status, 'done');

  const g = await prepFetch(env, 'GET', token);
  assert.equal(g.status, 200);
  assert.equal(g.json.items.length, 1);
  assert.equal(g.json.items[0].status, 'done');
});

test('PUT：壞 schoolId / itemId / status 回 400，DB 不變', async () => {
  const db = makeFakeDb(makeRow());
  const env = makeEnv(db);
  const token = await sessionToken();
  for (const [body, error] of [
    [{ schoolId: 'TUS-MOT', itemId: 'application_form', status: 'todo' }, 'invalid_school_id'],
    [{ schoolId: 'tus-mot', itemId: 'Application Form', status: 'todo' }, 'invalid_item_id'],
    [{ schoolId: 'tus-mot', itemId: 'application_form', status: 'finished' }, 'invalid_status'],
    [{ schoolId: 'tus-mot', itemId: 'a'.repeat(65), status: 'todo' }, 'invalid_item_id'],
  ]) {
    const r = await prepFetch(env, 'PUT', token, body);
    assert.equal(r.status, 400, JSON.stringify(body));
    assert.equal(r.json.error, error);
  }
  assert.equal(db.state.progress.size, 0);
});

test('PUT：500 筆上限 — 新增第 501 筆回 409，更新既有項目仍可寫入', async () => {
  const seed = Array.from({ length: 500 }, (_, i) => ({
    google_sub: 'google-1',
    school_id: 'tus-mot',
    item_id: `item_${String(i).padStart(3, '0')}`,
    status: 'todo',
    updated_at: '2026-12-10T00:00:00Z',
  }));
  const db = makeFakeDb(makeRow(), seed);
  const env = makeEnv(db);
  const token = await sessionToken();
  let r = await prepFetch(env, 'PUT', token, { schoolId: 'tus-mot', itemId: 'other_extra', status: 'done' });
  assert.equal(r.status, 409);
  assert.equal(r.json.error, 'prep_progress_limit');
  assert.equal(db.state.progress.size, 500);

  r = await prepFetch(env, 'PUT', token, { schoolId: 'tus-mot', itemId: 'item_000', status: 'done' });
  assert.equal(r.status, 200);
  assert.equal(db.state.progress.get('google-1|tus-mot|item_000').status, 'done');
});

test('PUT：未帶本站 Origin 回 403', async () => {
  const db = makeFakeDb(makeRow());
  const token = await sessionToken();
  const res = await worker.fetch(new Request(`${API_ORIGIN}/api/prep/progress`, {
    method: 'PUT',
    headers: { Cookie: `mba_session=${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ schoolId: 'tus-mot', itemId: 'application_form', status: 'todo' }),
  }), makeEnv(db));
  assert.equal(res.status, 403);
  assert.equal((await res.json()).error, 'bad_origin');
});

test('GET/PUT：未登入回 401；session_version 撤銷後回 401', async () => {
  const db = makeFakeDb(makeRow());
  const env = makeEnv(db);
  let r = await prepFetch(env, 'GET', null);
  assert.equal(r.status, 401);
  r = await prepFetch(env, 'PUT', null, { schoolId: 'tus-mot', itemId: 'application_form', status: 'todo' });
  assert.equal(r.status, 401);

  // JWT sv=2，但 DB session_version 仍為 1 → 已撤銷。
  const revoked = await sessionToken(2);
  r = await prepFetch(env, 'GET', revoked);
  assert.equal(r.status, 401);
  r = await prepFetch(env, 'PUT', revoked, { schoolId: 'tus-mot', itemId: 'application_form', status: 'todo' });
  assert.equal(r.status, 401);
  assert.equal(db.state.progress.size, 0);
});
