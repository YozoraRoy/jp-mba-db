/**
 * submissions.test.js — Issue #25 Phase 3B 投稿＋審核測試（node:test）。
 * 直接呼叫 worker/src/submissions.js 的 handlers（index.js 接線由總協調員統一做，
 * 故此檔不走 worker.fetch），以記憶體 fake D1＋簽發的 Session JWT 驗證：
 * 未登入 401、欄位驗證 400、consent 缺失 400、個資欄位傳入即 400 拒絕且不寫入、
 * 公開讀只見 approved 且不含 google_sub、mine 只見自己的投稿、
 * 審核非管理員 403、未設 ADMIN_GOOGLE_SUBS 時一律拒絕、
 * 核准寫入獎勵列（getMonthlyBonus 讀得到）、重複審核 409 防重複發獎。
 * 執行：node --test src/submissions.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  getMonthlyBonus,
  handleCreateInterviewSubmission,
  handleListApprovedSubmissions,
  handleListMySubmissions,
  handleReviewInterviewSubmission,
  isAdmin,
  SUBMISSION_BONUS_SESSIONS,
  SUBMISSION_DAILY_LIMIT,
  validateInterviewSubmission,
  validateReviewBody,
} from './submissions.js';
import { signSessionJwt, todayJst } from './core.js';

const SECRET = 'test-session-secret-' + 's'.repeat(40);
const SITE_ORIGIN = 'https://mba.vestential.com';
const API_ORIGIN = 'https://mba-api.vestential.com';
const USER_SUB = 'google-1';
const ADMIN_SUB = 'google-admin';
const OTHER_SUB = 'google-2';

function makeRow(overrides = {}) {
  return {
    id: 'sub-1',
    google_sub: USER_SUB,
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

// 記憶體 fake D1：subscriptions（依 google_sub）＋ interview_submissions 陣列
// ＋ mock_interview_grants 陣列（含 submission_id UNIQUE 強制）。
function makeFakeDb(subRows) {
  const state = {
    subs: new Map(subRows.map((r) => [r.google_sub, r])),
    submissions: [],
    grants: [],
    seq: 0,
  };
  const db = {
    state,
    prepare(sql) {
      const stmt = {
        _args: [],
        bind(...args) { stmt._args = args; return stmt; },
        async first() {
          if (sql.includes('FROM subscriptions WHERE google_sub')) {
            return state.subs.get(stmt._args[0]) || null;
          }
          if (sql.includes('COUNT(*)') && sql.includes('FROM interview_submissions')) {
            const [sub, from, to] = stmt._args;
            const n = state.submissions.filter(
              (r) => r.google_sub === sub && r.created_at >= from && r.created_at < to,
            ).length;
            return { n };
          }
          if (sql.includes('FROM interview_submissions WHERE id')) {
            // 讓出一個 macrotask 再讀：兩個併發審核的 SELECT 都必須在任一 UPDATE
            // 之前完成（否則單執行緒 fake 會把兩請求序列化，競態測不到）。
            // 回傳快照（淺拷貝），與真實 D1 語義一致。
            await new Promise((r) => setTimeout(r, 0));
            const found = state.submissions.find((r) => r.id === stmt._args[0]);
            return found ? { ...found } : null;
          }
          if (sql.includes('FROM mock_interview_grants')) {
            const [sub, month] = stmt._args;
            const total = state.grants
              .filter((g) => g.google_sub === sub && g.month_jst === month)
              .reduce((n, g) => n + g.bonus_sessions, 0);
            return { total };
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async all() {
          const sortedDesc = (rows) => [...rows].sort((a, b) => {
            if (a.created_at !== b.created_at) return a.created_at < b.created_at ? 1 : -1;
            return a._seq < b._seq ? 1 : -1;
          }).slice(0, 100);
          if (sql.includes("FROM interview_submissions WHERE status = 'approved'")) {
            let rows = state.submissions.filter((r) => r.status === 'approved');
            if (stmt._args.length === 1) rows = rows.filter((r) => r.school_id === stmt._args[0]);
            return { results: sortedDesc(rows) };
          }
          if (sql.includes('FROM interview_submissions WHERE google_sub')) {
            const rows = state.submissions.filter((r) => r.google_sub === stmt._args[0]);
            return { results: sortedDesc(rows) };
          }
          throw new Error(`fakeDb.all: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('INSERT INTO interview_submissions')) {
            const [id, google_sub, school_id, year, round, category, question, question_en, status, created_at] = stmt._args;
            state.submissions.push({
              id, google_sub, school_id, year, round, category, question,
              question_en, status, created_at, reviewed_at: null, _seq: state.seq++,
            });
            return {};
          }
          if (sql.includes('UPDATE interview_submissions SET status')) {
            // WHERE status='pending' 語義：已審核者命中 0 列，回 meta.changes 供
            // handler 判斷競態；核准＋帶 question 欄位時為 5 個 bind 參數。
            // 寫入前同樣讓出一個 macrotask，與 SELECT 的讓出配合，併發雙核准的
            // UPDATE 才會交錯（否則第二個 UPDATE 排在第一個完成之後，測不到競態）。
            await new Promise((r) => setTimeout(r, 0));
            const hasQuestion = stmt._args.length === 5;
            const [status, reviewed_at, ...rest] = stmt._args;
            const id = rest[rest.length - 1];
            const row = state.submissions.find((r) => r.id === id);
            if (!row || row.status !== 'pending') return { meta: { changes: 0 } };
            row.status = status;
            row.reviewed_at = reviewed_at;
            if (hasQuestion) {
              const [question, question_en] = rest;
              row.question = question;
              row.question_en = question_en;
            }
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

function makeEnv(db, extra = {}) {
  return {
    DB: db,
    SESSION_SECRET: SECRET,
    SITE_ORIGIN,
    API_ORIGIN,
    ADMIN_GOOGLE_SUBS: ADMIN_SUB,
    ...extra,
  };
}

function seedSubmission(db, overrides = {}) {
  const row = {
    id: `seed-${db.state.seq}`,
    google_sub: USER_SUB,
    school_id: 'kyushu-qbs',
    year: 2026,
    round: '前期',
    category: 'general',
    question: '為什麼想讀 MBA？',
    question_en: null,
    status: 'pending',
    created_at: '2026-12-11T10:00:00Z',
    reviewed_at: null,
    _seq: db.state.seq++,
    ...overrides,
  };
  db.state.submissions.push(row);
  return row;
}

async function sessionToken(sub, sv = 1) {
  return signSessionJwt({
    googleSub: sub, sessionVersion: sv,
    email: `${sub}@example.com`, displayName: sub, secret: SECRET,
  });
}

function authHeaders(token, origin = SITE_ORIGIN) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Cookie = `mba_session=${token}`;
  if (origin) headers.Origin = origin;
  return headers;
}

async function createReq(env, token, body, opts = {}) {
  const res = await handleCreateInterviewSubmission(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions`, {
    method: 'POST',
    headers: authHeaders(token, opts.origin === undefined ? SITE_ORIGIN : opts.origin),
    body: body === undefined ? undefined : JSON.stringify(body),
  }), { now: opts.now });
  return { status: res.status, json: await res.json() };
}

async function listReq(env, query = '') {
  const res = await handleListApprovedSubmissions(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions${query}`, {
    method: 'GET',
  }));
  return { status: res.status, json: await res.json() };
}

async function mineReq(env, token) {
  const res = await handleListMySubmissions(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions/mine`, {
    method: 'GET',
    headers: authHeaders(token),
  }));
  return { status: res.status, json: await res.json() };
}

async function reviewReq(env, token, id, body, opts = {}) {
  const res = await handleReviewInterviewSubmission(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions/${id}/review`, {
    method: 'POST',
    headers: authHeaders(token, opts.origin === undefined ? SITE_ORIGIN : opts.origin),
    body: body === undefined ? undefined : JSON.stringify(body),
  }), id);
  return { status: res.status, json: await res.json() };
}

const VALID_BODY = {
  schoolId: 'kyushu-qbs',
  year: 2026,
  round: '前期',
  category: 'general',
  question: '為什麼想攻讀 MBA？',
  consent: true,
};

test('validateInterviewSubmission：合法與非法輸入', () => {
  assert.deepEqual(
    validateInterviewSubmission({ ...VALID_BODY, questionEn: 'Why MBA?' }).value,
    {
      schoolId: 'kyushu-qbs', year: 2026, round: '前期', category: 'general',
      question: '為什麼想攻讀 MBA？', questionEn: 'Why MBA?',
    },
  );
  // questionEn 省略／空字串皆為 null；round 前後空白會 trim。
  assert.equal(validateInterviewSubmission(VALID_BODY).value.questionEn, null);
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, questionEn: '' }).value.questionEn, null);
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, round: '  第1回 ' }).value.round, '第1回');
  // followup 分類合法（對齊 interview.json 通用題三類）。
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, category: 'followup' }).ok, true);
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, category: 'school' }).ok, true);
  assert.equal(validateInterviewSubmission(null).error, 'invalid_body');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, schoolId: 'BAD ID' }).error, 'invalid_school_id');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, schoolId: '' }).error, 'invalid_school_id');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, year: 1999 }).error, 'invalid_year');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, year: '2026' }).error, 'invalid_year');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, round: '   ' }).error, 'invalid_round');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, round: 'x'.repeat(31) }).error, 'invalid_round');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, category: 'essay' }).error, 'invalid_category');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, question: '   ' }).error, 'invalid_question');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, question: 'a'.repeat(501) }).error, 'question_too_long');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, questionEn: 'b'.repeat(501) }).error, 'question_en_too_long');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, questionEn: 123 }).error, 'invalid_question_en');
  // consent 缺失／false 一律拒絕（CC BY-NC 授權未同意）。
  const { consent, ...noConsent } = VALID_BODY;
  assert.equal(validateInterviewSubmission(noConsent).error, 'consent_required');
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, consent: false }).error, 'consent_required');
});

test('validateInterviewSubmission：個資欄位傳入即拒絕，未知非個資欄位忽略', () => {
  for (const field of ['name', 'realName', 'fullName', 'Company', 'companyName', 'employer', 'jobTitle', 'workHistory', 'career', 'email', 'phone', 'address']) {
    assert.equal(
      validateInterviewSubmission({ ...VALID_BODY, [field]: 'x' }).error,
      'pii_field_rejected',
      field,
    );
  }
  // 未知非個資欄位不影響投稿（向前相容）。
  assert.equal(validateInterviewSubmission({ ...VALID_BODY, note: 'hi' }).ok, true);
});

test('POST create：未登入 401；session_version 撤銷後 401；缺 Origin 403', async () => {
  const db = makeFakeDb([makeRow(), makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  let r = await createReq(env, null, VALID_BODY);
  assert.equal(r.status, 401);
  assert.equal(r.json.error, 'unauthorized');

  const revoked = await sessionToken(USER_SUB, 2);
  r = await createReq(env, revoked, VALID_BODY);
  assert.equal(r.status, 401);

  const token = await sessionToken(USER_SUB);
  r = await createReq(env, token, VALID_BODY, { origin: null });
  assert.equal(r.status, 403);
  assert.equal(r.json.error, 'bad_origin');
  assert.equal(db.state.submissions.length, 0);
});

test('POST create：body 校驗 400（壞 schoolId／年份／分類／空題／過長／consent 缺失），且不寫入', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  const token = await sessionToken(USER_SUB);
  const { consent, ...noConsent } = VALID_BODY;
  for (const [body, error] of [
    [{ ...VALID_BODY, schoolId: 'BAD' }, 'invalid_school_id'],
    [{ ...VALID_BODY, year: 1999 }, 'invalid_year'],
    [{ ...VALID_BODY, category: 'other' }, 'invalid_category'],
    [{ ...VALID_BODY, question: '' }, 'invalid_question'],
    [{ ...VALID_BODY, question: 'a'.repeat(501) }, 'question_too_long'],
    [noConsent, 'consent_required'],
    [{ ...VALID_BODY, consent: false }, 'consent_required'],
  ]) {
    const r = await createReq(env, token, body);
    assert.equal(r.status, 400, JSON.stringify(body));
    assert.equal(r.json.error, error);
  }
  // 非 JSON body 回 invalid_json。
  const badJson = await handleCreateInterviewSubmission(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions`, {
    method: 'POST', headers: authHeaders(token), body: '{not json',
  }));
  assert.equal(badJson.status, 400);
  assert.equal((await badJson.json()).error, 'invalid_json');
  assert.equal(db.state.submissions.length, 0);
});

test('POST create：個資欄位傳入即 400 拒絕，且不寫入 D1', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  const token = await sessionToken(USER_SUB);
  for (const field of ['name', 'company', 'workHistory', 'email']) {
    const r = await createReq(env, token, { ...VALID_BODY, [field]: '王小明／XX 公司' });
    assert.equal(r.status, 400, field);
    assert.equal(r.json.error, 'pii_field_rejected');
  }
  assert.equal(db.state.submissions.length, 0);
});

test('POST create：成功 201，status 一律 pending，寫入列含 google_sub 且 questionEn 預設 null', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  const token = await sessionToken(USER_SUB);
  const r = await createReq(env, token, { ...VALID_BODY, questionEn: 'Why MBA?' });
  assert.equal(r.status, 201);
  assert.equal(r.json.status, 'pending');
  assert.equal(r.json.schoolId, 'kyushu-qbs');
  assert.equal(r.json.questionEn, 'Why MBA?');
  assert.ok(!('googleSub' in r.json) && !('google_sub' in r.json), '回傳不得含投稿者識別');
  assert.equal(db.state.submissions.length, 1);
  assert.equal(db.state.submissions[0].google_sub, USER_SUB);
  assert.equal(db.state.submissions[0].status, 'pending');

  const r2 = await createReq(env, token, { ...VALID_BODY, schoolId: 'yamaguchi-mot' });
  assert.equal(r2.status, 201);
  assert.equal(r2.json.questionEn, null);
  assert.equal(db.state.submissions.length, 2);
});

test('GET 公開讀：不需登入，只見 approved；schoolId 篩選；不含 google_sub；新到舊排序', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  seedSubmission(db, { id: 's-approved-old', status: 'approved', created_at: '2026-12-11T10:00:00Z' });
  seedSubmission(db, { id: 's-pending', status: 'pending', created_at: '2026-12-11T11:00:00Z' });
  seedSubmission(db, { id: 's-rejected', status: 'rejected', created_at: '2026-12-11T12:00:00Z' });
  seedSubmission(db, {
    id: 's-approved-new', status: 'approved', school_id: 'yamaguchi-mot',
    question: '山口的題目', created_at: '2026-12-11T13:00:00Z',
  });

  let r = await listReq(env);
  assert.equal(r.status, 200);
  assert.deepEqual(r.json.submissions.map((s) => s.id), ['s-approved-new', 's-approved-old']);
  for (const s of r.json.submissions) {
    assert.ok(!('googleSub' in s) && !('google_sub' in s), '公開讀不得含投稿者識別');
    assert.ok(!('status' in s), '公開讀不回傳審核狀態');
  }

  r = await listReq(env, '?schoolId=kyushu-qbs');
  assert.deepEqual(r.json.submissions.map((s) => s.id), ['s-approved-old']);
  r = await listReq(env, '?schoolId=yamaguchi-mot');
  assert.deepEqual(r.json.submissions.map((s) => s.id), ['s-approved-new']);
  r = await listReq(env, '?schoolId=tus-mot');
  assert.deepEqual(r.json.submissions, []);
  r = await listReq(env, '?schoolId=BAD');
  assert.equal(r.status, 400);
  assert.equal(r.json.error, 'invalid_school_id');
});

test('GET mine：未登入 401；只見自己的投稿，含 status 與 reviewedAt', async () => {
  const db = makeFakeDb([
    makeRow(),
    makeRow({ id: 'sub-2', google_sub: OTHER_SUB, email: 'b@example.com' }),
  ]);
  const env = makeEnv(db);
  seedSubmission(db, { id: 'mine-pending', google_sub: USER_SUB, status: 'pending' });
  seedSubmission(db, {
    id: 'mine-approved', google_sub: USER_SUB, status: 'approved',
    reviewed_at: '2026-12-11T12:00:00Z', created_at: '2026-12-11T09:00:00Z',
  });
  seedSubmission(db, { id: 'other-one', google_sub: OTHER_SUB, status: 'approved' });

  let r = await mineReq(env, null);
  assert.equal(r.status, 401);
  assert.equal(r.json.error, 'unauthorized');

  const token = await sessionToken(USER_SUB);
  r = await mineReq(env, token);
  assert.equal(r.status, 200);
  assert.deepEqual(r.json.submissions.map((s) => s.id), ['mine-pending', 'mine-approved']);
  assert.equal(r.json.submissions[0].status, 'pending');
  assert.equal(r.json.submissions[0].reviewedAt, null);
  assert.equal(r.json.submissions[1].status, 'approved');
  assert.equal(r.json.submissions[1].reviewedAt, '2026-12-11T12:00:00Z');
  assert.ok(r.json.submissions.every((s) => !('googleSub' in s) && !('google_sub' in s)));
});

test('isAdmin：未設 ADMIN_GOOGLE_SUBS 時一律 false（fail closed）；清單支援逗號＋空白', () => {
  assert.equal(isAdmin({}, ADMIN_SUB), false);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: '' }, ADMIN_SUB), false);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: '   ' }, ADMIN_SUB), false);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: ADMIN_SUB }, ADMIN_SUB), true);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: ` ${ADMIN_SUB} , other-admin ` }, ADMIN_SUB), true);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: ` ${ADMIN_SUB} , other-admin ` }, 'other-admin'), true);
  assert.equal(isAdmin({ ADMIN_GOOGLE_SUBS: ADMIN_SUB }, USER_SUB), false);
});

test('POST review：未登入 401；非管理員 403；未設 env 時連管理員也 403', async () => {
  const db = makeFakeDb([
    makeRow(),
    makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' }),
  ]);
  const seed = seedSubmission(db, { id: 's-1' });

  let r = await reviewReq(makeEnv(db), null, seed.id, { status: 'approved' });
  assert.equal(r.status, 401);

  const userToken = await sessionToken(USER_SUB);
  r = await reviewReq(makeEnv(db), userToken, seed.id, { status: 'approved' });
  assert.equal(r.status, 403);
  assert.equal(r.json.error, 'forbidden');

  // 未設 ADMIN_GOOGLE_SUBS：即使是管理員帳號也拒絕（fail closed）。
  const adminToken = await sessionToken(ADMIN_SUB);
  const noEnv = makeEnv(db, { ADMIN_GOOGLE_SUBS: undefined });
  delete noEnv.ADMIN_GOOGLE_SUBS;
  r = await reviewReq(noEnv, adminToken, seed.id, { status: 'approved' });
  assert.equal(r.status, 403);
  assert.equal(db.state.submissions[0].status, 'pending');
  assert.equal(db.state.grants.length, 0);
});

test('POST review：缺 Origin 403；body 非法 400；未知投稿 404', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const seed = seedSubmission(db, { id: 's-1' });

  let r = await reviewReq(env, adminToken, seed.id, { status: 'approved' }, { origin: null });
  assert.equal(r.status, 403);
  assert.equal(r.json.error, 'bad_origin');

  for (const [body, error] of [
    [{ status: 'maybe' }, 'invalid_status'],
    [{}, 'invalid_status'],
    [{ status: 'pending' }, 'invalid_status'],
  ]) {
    r = await reviewReq(env, adminToken, seed.id, body);
    assert.equal(r.status, 400, JSON.stringify(body));
    assert.equal(r.json.error, error);
  }
  r = await reviewReq(env, adminToken, 'no-such-id', { status: 'approved' });
  assert.equal(r.status, 404);
  assert.equal(r.json.error, 'submission_not_found');
  assert.equal(db.state.submissions[0].status, 'pending');
});

test('POST review：核准回 bonusGranted 5＋當月 monthJst，寫入獎勵列；重複審核 409 且不重複發獎', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const seed = seedSubmission(db, { id: 's-1' });
  const month = todayJst().slice(0, 7);

  assert.equal(await getMonthlyBonus(env, USER_SUB, month), 0);
  const r = await reviewReq(env, adminToken, seed.id, { status: 'approved' });
  assert.equal(r.status, 200);
  assert.deepEqual(r.json, { id: 's-1', status: 'approved', bonusGranted: 5, monthJst: month });
  assert.equal(db.state.submissions[0].status, 'approved');
  assert.ok(db.state.submissions[0].reviewed_at);
  assert.equal(db.state.grants.length, 1);
  assert.deepEqual(
    (({ google_sub, month_jst, bonus_sessions, submission_id }) => ({ google_sub, month_jst, bonus_sessions, submission_id }))(db.state.grants[0]),
    { google_sub: USER_SUB, month_jst: month, bonus_sessions: 5, submission_id: 's-1' },
  );
  assert.equal(await getMonthlyBonus(env, USER_SUB, month), 5);

  // 已審核過再審：409，且獎勵列仍只有 1 筆（不重複發獎）。
  const r2 = await reviewReq(env, adminToken, seed.id, { status: 'approved' });
  assert.equal(r2.status, 409);
  assert.equal(r2.json.error, 'already_reviewed');
  assert.equal(r2.json.status, 'approved');
  assert.equal(db.state.grants.length, 1);
  assert.equal(await getMonthlyBonus(env, USER_SUB, month), 5);
});

test('POST review：拒絕不發獎勵；兩篇核准同月累計 10 場', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const month = todayJst().slice(0, 7);
  const s1 = seedSubmission(db, { id: 's-1' });
  const s2 = seedSubmission(db, { id: 's-2' });
  const s3 = seedSubmission(db, { id: 's-3' });

  const rej = await reviewReq(env, adminToken, s1.id, { status: 'rejected' });
  assert.equal(rej.status, 200);
  assert.deepEqual(rej.json, { id: 's-1', status: 'rejected', bonusGranted: 0, monthJst: null });
  assert.equal(db.state.grants.length, 0);
  assert.equal(await getMonthlyBonus(env, USER_SUB, month), 0);

  await reviewReq(env, adminToken, s2.id, { status: 'approved' });
  await reviewReq(env, adminToken, s3.id, { status: 'approved' });
  assert.equal(db.state.grants.length, 2);
  assert.equal(await getMonthlyBonus(env, USER_SUB, month), 10);
  // 其他月份／其他人皆為 0。
  assert.equal(await getMonthlyBonus(env, USER_SUB, '2026-11'), 0);
  assert.equal(await getMonthlyBonus(env, OTHER_SUB, month), 0);
});

test('getMonthlyBonus：參數非法時拋 TypeError', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  await assert.rejects(() => getMonthlyBonus(env, USER_SUB, '2026-13'), TypeError);
  await assert.rejects(() => getMonthlyBonus(env, USER_SUB, '2026/12'), TypeError);
  await assert.rejects(() => getMonthlyBonus(env, USER_SUB, '202612'), TypeError);
  await assert.rejects(() => getMonthlyBonus(env, '', '2026-12'), TypeError);
  await assert.rejects(() => getMonthlyBonus(env, USER_SUB, null), TypeError);
  assert.equal(SUBMISSION_BONUS_SESSIONS, 5);
});

test('validateReviewBody：status 必填；question／questionEn 選填且共用 500 字上限', () => {
  assert.deepEqual(validateReviewBody({ status: 'approved' }).value, { status: 'approved', question: null, questionEn: null });
  assert.equal(validateReviewBody({ status: 'approved', question: '  新題目  ' }).value.question, '新題目');
  assert.equal(validateReviewBody({ status: 'approved', questionEn: 'Why?' }).value.questionEn, 'Why?');
  assert.equal(validateReviewBody({ status: 'approved', question: '' }).value.question, null);
  assert.equal(validateReviewBody({ status: 'approved', question: 'a'.repeat(501) }).error, 'question_too_long');
  assert.equal(validateReviewBody({ status: 'approved', questionEn: 'b'.repeat(501) }).error, 'question_en_too_long');
  assert.equal(validateReviewBody({ status: 'approved', question: 123 }).error, 'invalid_question');
  assert.equal(validateReviewBody({ status: 'approved', questionEn: 123 }).error, 'invalid_question_en');
  assert.equal(validateReviewBody({ status: 'maybe' }).error, 'invalid_status');
  assert.equal(validateReviewBody({}).error, 'invalid_status');
  assert.equal(validateReviewBody(null).error, 'invalid_status');
});

test('POST review (a)1：核准時寫入選填 question／questionEn；超 500 字拒絕；拒絕時不寫入', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const s1 = seedSubmission(db, { id: 's-1' });
  const r = await reviewReq(env, adminToken, s1.id, { status: 'approved', question: '修正後的題目？', questionEn: 'Revised question?' });
  assert.equal(r.status, 200);
  assert.equal(db.state.submissions[0].question, '修正後的題目？');
  assert.equal(db.state.submissions[0].question_en, 'Revised question?');

  // 超 500 字拒絕，且不寫入。
  const s2 = seedSubmission(db, { id: 's-2' });
  const r2 = await reviewReq(env, adminToken, s2.id, { status: 'approved', question: 'a'.repeat(501) });
  assert.equal(r2.status, 400);
  assert.equal(r2.json.error, 'question_too_long');
  assert.equal(db.state.submissions.find((s) => s.id === 's-2').question, '為什麼想讀 MBA？');
  const r3 = await reviewReq(env, adminToken, s2.id, { status: 'approved', questionEn: 'b'.repeat(501) });
  assert.equal(r3.status, 400);
  assert.equal(r3.json.error, 'question_en_too_long');
  assert.equal(db.state.submissions.find((s) => s.id === 's-2').question_en, null);

  // 拒絕時不寫入 question 欄位。
  const r4 = await reviewReq(env, adminToken, s2.id, { status: 'rejected', question: '不應寫入的題目' });
  assert.equal(r4.status, 200);
  assert.equal(db.state.submissions.find((s) => s.id === 's-2').question, '為什麼想讀 MBA？');
  assert.equal(db.state.submissions.find((s) => s.id === 's-2').status, 'rejected');
});

test('POST review (c)5：併發雙核准只有一個成功，另一個回 409 不報 500、只發一次獎', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const seed = seedSubmission(db, { id: 's-1' });
  const settled = await Promise.allSettled([
    reviewReq(env, adminToken, seed.id, { status: 'approved' }),
    reviewReq(env, adminToken, seed.id, { status: 'approved' }),
  ]);
  const results = settled.map((s) => (s.status === 'fulfilled'
    ? s.value
    : { status: 500, json: { error: String(s.reason?.message || s.reason) } }));
  assert.deepEqual(results.map((r) => r.status).sort(), [200, 409]);
  assert.equal(db.state.grants.length, 1, 'only one grant despite concurrent approvals');
  assert.equal(db.state.submissions[0].status, 'approved');
});

test('parseCookies：畸形 cookie 值跳過該項、不拋錯（未登入回 401 而非 500）', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  const res = await handleListMySubmissions(env, new Request(`${API_ORIGIN}/api/prep/interview/submissions/mine`, {
    method: 'GET',
    headers: { Cookie: 'mba_session=%ZZ' },
  }));
  assert.equal(res.status, 401);
  assert.equal((await res.json()).error, 'unauthorized');
});

test('POST review：僅修訂 questionEn 或僅修訂 question 時保留另一欄既有值（不覆寫 null）', async () => {
  const db = makeFakeDb([makeRow({ id: 'sub-2', google_sub: ADMIN_SUB, email: 'admin@example.com' })]);
  const env = makeEnv(db);
  const adminToken = await sessionToken(ADMIN_SUB);
  const s1 = seedSubmission(db, { id: 's-only-en', question: '原始日文題', question_en: null });
  const r1 = await reviewReq(env, adminToken, s1.id, { status: 'approved', questionEn: 'Translated EN' });
  assert.equal(r1.status, 200);
  const saved1 = db.state.submissions.find((s) => s.id === 's-only-en');
  assert.equal(saved1.question, '原始日文題');
  assert.equal(saved1.question_en, 'Translated EN');

  const s2 = seedSubmission(db, { id: 's-only-ja', question: '含公司名原題', question_en: 'Original EN' });
  const r2 = await reviewReq(env, adminToken, s2.id, { status: 'approved', question: '去識別化後題目' });
  assert.equal(r2.status, 200);
  const saved2 = db.state.submissions.find((s) => s.id === 's-only-ja');
  assert.equal(saved2.question, '去識別化後題目');
  assert.equal(saved2.question_en, 'Original EN');
});

test('#125 POST create：每日 10 篇上限（JST 當日計數），第 11 篇 429 且不寫入', async () => {
  const db = makeFakeDb([makeRow()]);
  const env = makeEnv(db);
  const token = await sessionToken(USER_SUB);
  // now = JST 2026-12-24 13:00；JST 當日起點 = UTC 2026-12-23T15:00:00Z。
  const now = new Date('2026-12-24T04:00:00Z');
  assert.equal(SUBMISSION_DAILY_LIMIT, 10);
  // 昨日 JST 的投稿不計入今日（UTC 12-23 14:59 = JST 12-23 23:59）。
  seedSubmission(db, { created_at: '2026-12-23T14:59:00Z' });
  // 今日 JST 已 9 篇（UTC 12-23 15:00 起 = JST 12-24 00:00 起）。
  for (let i = 0; i < 9; i++) {
    seedSubmission(db, { created_at: '2026-12-23T15:00:00Z' });
  }
  // 他人今日投稿不計入本人。
  seedSubmission(db, { google_sub: OTHER_SUB, created_at: '2026-12-24T00:00:00Z' });
  const tenth = await createReq(env, token, VALID_BODY, { now });
  assert.equal(tenth.status, 201, '10th submission of the JST day allowed');
  const before = db.state.submissions.length;
  const eleventh = await createReq(env, token, VALID_BODY, { now });
  assert.equal(eleventh.status, 429);
  assert.equal(eleventh.json.error, 'submission_daily_limit');
  assert.equal(eleventh.json.dailyLimit, 10);
  assert.equal(db.state.submissions.length, before, 'over-limit submission not written');
  // 次日 JST 額度重置。
  const nextDay = await createReq(env, token, VALID_BODY, { now: new Date('2026-12-24T15:00:00Z') });
  assert.equal(nextDay.status, 201, 'next JST day allowed again');
});
