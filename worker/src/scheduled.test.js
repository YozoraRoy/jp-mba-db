/**
 * scheduled.test.js — Issue #19 v2.1 排程流程測試（node:test，無外部套件）。
 * 以記憶體 fake D1 + mock fetch 驗證 runScheduled 的端到端行為：
 * 首次快照不群發、同日重跑不重寄、異動偵測、抓取失敗／筆數不足告警中止、
 * fetch 重試次數。真實 D1 / Resend / Google 呼叫無法本地驗證，見 TESTS.md。
 * 執行：node --test src/scheduled.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { fetchSchoolsJson, runScheduled } from './index.js';
import { defaultFilters, todayJst } from './core.js';

const NOW = new Date('2026-12-10T00:00:00Z'); // JST 2026-12-10 09:00 → todayJst = 2026-12-10
const TODAY = todayJst(NOW);

// ---------------------------------------------------------------------------
// 記憶體 fake D1：只實作 index.js 實際下發的 SQL 形狀
// （prepare → bind → all / first / run；以 SQL 子字串分派）。
// ---------------------------------------------------------------------------

function makeFakeDb() {
  const state = { subscriptions: [], snapshots: [], logs: [] };
  const db = {
    state,
    prepare(sql) {
      const stmt = {
        _args: [],
        bind(...args) { stmt._args = args; return stmt; },
        async all() {
          if (sql.includes("FROM subscriptions WHERE status = 'active'")) {
            return { results: state.subscriptions.filter((r) => r.status === 'active') };
          }
          if (sql.includes('FROM school_snapshots') && sql.trimStart().startsWith('SELECT')) {
            return { results: state.snapshots };
          }
          if (sql.includes('FROM notification_logs') && sql.includes('SELECT subscription_id')) {
            return { results: state.logs.filter((r) => r.status === 'sent') };
          }
          throw new Error(`fakeDb.all: unsupported SQL: ${sql}`);
        },
        async first() {
          if (sql.includes('COUNT(*)')) {
            const [today] = stmt._args;
            const n = state.logs.filter((r) => {
              if (r.status !== 'sent') return false;
              const jst = new Date(new Date(r.sent_at).getTime() + 9 * 3600 * 1000)
                .toISOString().slice(0, 10);
              return jst === today;
            }).length;
            return { n };
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('INSERT INTO notification_logs')) {
            const [id, subscription_id, school_id, event_type, target_date, status, provider_msg_id, error_message, sent_at] = stmt._args;
            const key = `${subscription_id}|${school_id}|${event_type}|${target_date}`;
            const i = state.logs.findIndex((r) => `${r.subscription_id}|${r.school_id}|${r.event_type}|${r.target_date}` === key);
            const row = { id, subscription_id, school_id, event_type, target_date, status, provider_msg_id, error_message, sent_at };
            if (i >= 0) state.logs[i] = row; else state.logs.push(row);
            return {};
          }
          if (sql.includes('INSERT INTO school_snapshots')) {
            const [school_id, deadline_dates, status, last_seen_at] = stmt._args;
            const i = state.snapshots.findIndex((r) => r.school_id === school_id);
            const row = { school_id, deadline_dates, status, last_seen_at };
            if (i >= 0) state.snapshots[i] = row; else state.snapshots.push(row);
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
    SITE_ORIGIN: 'https://mba.vestential.com',
    API_ORIGIN: 'https://mba-api.vestential.com',
    SCHOOLS_JSON_URL: 'https://mba.vestential.com/data/schools.json',
    MAIL_FROM: 'Japan MBA DB <notify@mba.vestential.com>',
    MAIL_REPLY_TO: 'mba@vestential.com',
    ALERT_TO: 'mba@vestential.com',
  };
}

function fillerSchools(n, deadlineDates = ['2027-06-01']) {
  return Array.from({ length: n }, (_, i) => ({
    id: `filler-${i}`,
    name: `填充校 ${i}`,
    lang: '日語',
    status: 'open_spring',
    exam: 'no',
    examText: '免筆試',
    coe: 'confirmed',
    designated: 'yes',
    applicantTrack: 'both',
    examWorking: 'no',
    examGeneral: 'no',
    deadlineDates,
    sourceUrl: 'https://example.ac.jp/',
    lastUpdated: '2026-12-07',
  }));
}

function activeSub() {
  return {
    id: 'sub-1',
    google_sub: 'google-1',
    email: 'a@example.com',
    display_name: 'A',
    locale: 'zh-Hant',
    status: 'active',
    filters_json: JSON.stringify(defaultFilters()),
    unsubscribe_token: 'tok-1',
  };
}

// ---------------------------------------------------------------------------
// fetchSchoolsJson 重試
// ---------------------------------------------------------------------------

test('fetchSchoolsJson：失敗重試共 4 次（初次 + 3 次重試），成功即停', async () => {
  let calls = 0;
  const flaky = async () => {
    calls++;
    if (calls < 3) throw new Error('boom');
    return { ok: true, json: async () => ({ schools: [] }) };
  };
  const data = await fetchSchoolsJson(flaky, 'https://example.invalid/schools.json', [0, 0, 0]);
  assert.deepEqual(data, { schools: [] });
  assert.equal(calls, 3);

  let failCalls = 0;
  const alwaysFail = async () => { failCalls++; throw new Error('boom'); };
  await assert.rejects(fetchSchoolsJson(alwaysFail, 'https://example.invalid/schools.json', [0, 0, 0]));
  assert.equal(failCalls, 4);
});

// ---------------------------------------------------------------------------
// runScheduled 端到端（fake D1 + mock fetch）
// ---------------------------------------------------------------------------

test('排程：首次快照不群發但 T 事件照寄；同日重跑不重寄；異動次輪寄 NEW_SCHOOL / DEADLINE_CHANGED', async () => {
  const db = makeFakeDb();
  db.state.subscriptions.push(activeSub());
  const env = makeEnv(db);
  const resendCalls = [];

  let payload = {
    lastUpdated: '2026-12-07',
    schools: [
      {
        id: 'school-a', name: 'A 大', lang: '日語', status: 'open_spring',
        exam: 'no', examText: '免筆試', coe: 'confirmed', designated: 'yes',
        applicantTrack: 'both', examWorking: 'no', examGeneral: 'no',
        deadlineDates: ['2026-12-11'], // T1（today 2026-12-10）
        sourceUrl: 'https://a.example/', lastUpdated: '2026-12-07',
      },
      {
        id: 'school-b', name: 'B 大', lang: '日語', status: 'open_spring',
        exam: 'no', examText: '免筆試', coe: 'confirmed', designated: 'yes',
        applicantTrack: 'both', examWorking: 'no', examGeneral: 'no',
        deadlineDates: ['2026-12-17'], // T7
        sourceUrl: 'https://b.example/', lastUpdated: '2026-12-07',
      },
      ...fillerSchools(14),
    ],
  };
  const mockFetch = async (url) => {
    if (String(url).includes('schools.json')) return { ok: true, json: async () => payload };
    if (String(url).includes('api.resend.com')) {
      resendCalls.push(url);
      return { ok: true, json: async () => ({ id: 're_1' }) };
    }
    throw new Error(`unexpected fetch: ${url}`);
  };

  // 第 1 輪：首次快照（isFirstRun），只有 T1+T7 一封 Digest，無 NEW_SCHOOL。
  const r1 = await runScheduled(env, { fetchImpl: mockFetch, now: NOW });
  assert.equal(r1.aborted, undefined);
  assert.equal(r1.isFirstRun, true);
  assert.equal(r1.digestsSent, 1);
  assert.equal(r1.eventsSent, 2);
  assert.equal(resendCalls.length, 1);
  assert.equal(db.state.snapshots.length, 16);
  assert.equal(db.state.logs.filter((l) => l.status === 'sent').length, 2);

  // 第 2 輪（同日、資料不變）：備援班重跑，sent 紀錄去重 → 0 封。
  const r2 = await runScheduled(env, { fetchImpl: mockFetch, now: NOW });
  assert.equal(r2.digestsSent, 0);
  assert.equal(resendCalls.length, 1);
  assert.equal(db.state.logs.filter((l) => l.status === 'sent').length, 2);

  // 第 3 輪：新增一校 + A 校新增未來截止日 → NEW_SCHOOL + DEADLINE_CHANGED 各 1。
  payload = {
    ...payload,
    lastUpdated: '2026-12-10',
    schools: [
      { ...payload.schools[0], deadlineDates: ['2026-12-11', '2026-12-20'] },
      payload.schools[1],
      {
        id: 'school-c', name: 'C 大', lang: '全英語', status: 'open_spring',
        exam: 'no', examText: '免筆試', coe: 'confirmed', designated: 'yes',
        applicantTrack: 'both', examWorking: 'no', examGeneral: 'no',
        deadlineDates: ['2027-05-01'], sourceUrl: 'https://c.example/', lastUpdated: '2026-12-10',
      },
      ...fillerSchools(14),
    ],
  };
  const r3 = await runScheduled(env, { fetchImpl: mockFetch, now: NOW });
  assert.equal(r3.digestsSent, 1);
  assert.equal(r3.eventsSent, 2);
  assert.equal(resendCalls.length, 2);
  const newLogs = db.state.logs.filter((l) => l.status === 'sent' && !['school-a', 'school-b'].includes(l.school_id) || (l.school_id === 'school-a' && l.event_type === 'DEADLINE_CHANGED'));
  assert.ok(newLogs.some((l) => l.school_id === 'school-c' && l.event_type === 'NEW_SCHOOL' && l.target_date === '2026-12-10'));
  assert.ok(newLogs.some((l) => l.school_id === 'school-a' && l.event_type === 'DEADLINE_CHANGED' && l.target_date === '2026-12-20'));
});

test('排程：抓取失敗或筆數 <15 則告警並中止，不寫快照', async () => {
  // 抓取失敗。
  const db = makeFakeDb();
  db.state.subscriptions.push(activeSub());
  const env = makeEnv(db);
  const resendTo = [];
  const failingFetch = async (url) => {
    if (String(url).includes('api.resend.com')) {
      resendTo.push('alert');
      return { ok: true, json: async () => ({ id: 're_alert' }) };
    }
    throw new Error('network down');
  };
  const r1 = await runScheduled(env, { fetchImpl: failingFetch, now: NOW });
  assert.equal(r1.aborted, true);
  assert.equal(r1.reason, 'fetch_failed');
  assert.equal(resendTo.length, 1); // 1 封系統告警至 mba@vestential.com
  assert.equal(db.state.snapshots.length, 0);

  // 筆數不足（3 筆）。
  const fewFetch = async (url) => {
    if (String(url).includes('schools.json')) {
      return { ok: true, json: async () => ({ lastUpdated: '2026-12-07', schools: fillerSchools(3) }) };
    }
    resendTo.push('alert');
    return { ok: true, json: async () => ({ id: 're_alert' }) };
  };
  const r2 = await runScheduled(env, { fetchImpl: fewFetch, now: NOW });
  assert.equal(r2.aborted, true);
  assert.equal(r2.reason, 'too_few_schools');
  assert.equal(resendTo.length, 2);
  assert.equal(db.state.snapshots.length, 0);
});

test('排程：未訂閱者（status != active）絕對不會收到信', async () => {
  const db = makeFakeDb();
  db.state.subscriptions.push({ ...activeSub(), id: 'sub-2', status: 'unsubscribed', email: 'b@example.com' });
  const env = makeEnv(db);
  let sentTo = null;
  const mockFetch = async (url, opts) => {
    if (String(url).includes('schools.json')) {
      return {
        ok: true,
        json: async () => ({
          lastUpdated: '2026-12-07',
          schools: [
            {
              id: 'school-a', name: 'A 大', lang: '日語', status: 'open_spring',
              exam: 'no', examText: '免筆試', coe: 'confirmed', designated: 'yes',
              applicantTrack: 'both', examWorking: 'no', examGeneral: 'no',
              deadlineDates: ['2026-12-11'], sourceUrl: 'https://a.example/', lastUpdated: '2026-12-07',
            },
            ...fillerSchools(15),
          ],
        }),
      };
    }
    sentTo = JSON.parse(opts.body).to;
    return { ok: true, json: async () => ({ id: 're_1' }) };
  };
  // 先以有快照的狀態跑（避免 isFirstRun 干擾）：手動種快照。
  db.state.snapshots.push(
    { school_id: 'school-a', deadline_dates: '["2026-12-11"]', status: 'open_spring', last_seen_at: new Date().toISOString() },
  );
  const r = await runScheduled(env, { fetchImpl: mockFetch, now: NOW });
  assert.equal(r.digestsSent, 0);
  assert.equal(sentTo, null);
});
