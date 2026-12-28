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
          if (sql.includes('COUNT(DISTINCT provider_msg_id)')) {
            const [today] = stmt._args;
            // 與 production SQL 同義：只計 status='sent'、provider_msg_id 非 NULL、
            // JST 日期為 today 的「相異 provider_msg_id」數（即實際寄出的 Digest 封數）。
            const ids = new Set();
            for (const r of state.logs) {
              if (r.status !== 'sent' || !r.provider_msg_id) continue;
              const jst = new Date(new Date(r.sent_at).getTime() + 9 * 3600 * 1000)
                .toISOString().slice(0, 10);
              if (jst === today) ids.add(r.provider_msg_id);
            }
            return { n: ids.size };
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
    MAIL_FROM: 'Vestential Japan MBA <notify@mba.vestential.com>',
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

// ---------------------------------------------------------------------------
// Blocking 3：countTodaySent 計 Digest 封數、備援班上限扣除已寄數、寄完跨門檻補告警
// ---------------------------------------------------------------------------

// 記錄每次 Resend 呼叫（digest 與告警分開計）；每封回唯一 msg id。
function makeResendRecorder(payload) {
  const calls = [];
  let n = 0;
  const fetchImpl = async (url, opts) => {
    if (String(url).includes('schools.json')) {
      return { ok: true, json: async () => payload };
    }
    if (String(url).includes('api.resend.com')) {
      const body = JSON.parse(opts.body);
      calls.push({ to: Array.isArray(body.to) ? body.to[0] : body.to, subject: body.subject });
      n++;
      return { ok: true, json: async () => ({ id: `re_${n}` }) };
    }
    throw new Error(`unexpected fetch: ${url}`);
  };
  return { calls, fetchImpl };
}

function t1Payload() {
  return {
    lastUpdated: '2026-12-07',
    schools: [
      {
        id: 'school-a', name: 'A 大', lang: '日語', status: 'open_spring',
        exam: 'no', examText: '免筆試', coe: 'confirmed', designated: 'yes',
        applicantTrack: 'both', examWorking: 'no', examGeneral: 'no',
        deadlineDates: ['2026-12-11'], // T1（today 2026-12-10）
        sourceUrl: 'https://a.example/', lastUpdated: '2026-12-07',
      },
      ...fillerSchools(15),
    ],
  };
}

function seedSentLogs(db, count, { msgPerDigest = 1, subPrefix = 'seed', eventType = 'T7', targetDate = '2026-12-17' } = {}) {
  // 每位訂閱者 1 封 Digest 可含多個事件（共用同一個 provider_msg_id）。
  // msgPerDigest=1 時每位 1 個事件；>1 時同一封 Digest 含多個事件列。
  for (let i = 0; i < count; i++) {
    for (let k = 0; k < msgPerDigest; k++) {
      db.state.logs.push({
        id: `seed-${subPrefix}-${i}-${k}`, subscription_id: `${subPrefix}-${i}`,
        school_id: 'school-seed', event_type: eventType, target_date: targetDate,
        status: 'sent', provider_msg_id: `re_${subPrefix}_${i}`,
        error_message: null, sent_at: '2026-12-10T00:00:00Z', // JST 2026-12-10 09:00
      });
    }
  }
}

test('Blocking 3：多事件同一封 Digest 只計 1 封——16 位訂閱者各 5 事件 = 16 封，不誤觸 80 封告警', async () => {
  const db = makeFakeDb();
  const subs = Array.from({ length: 16 }, (_, i) => ({
    ...activeSub(), id: `sub-${i}`, google_sub: `google-${i}`, email: `u${i}@example.com`,
  }));
  db.state.subscriptions.push(...subs);
  seedSentLogs(db, 16, { msgPerDigest: 5, subPrefix: 'sub' });

  const { calls, fetchImpl } = makeResendRecorder(t1Payload());
  const r = await runScheduled(makeEnv(db), { fetchImpl, now: NOW });
  // 今日已寄 16 封（不是 80 列事件），再寄 16 封後 32 封，皆未達 80 門檻 → 0 告警。
  assert.equal(r.todaySentBefore, 16);
  assert.equal(r.digestsSent, 16);
  assert.equal(r.todaySentAfter, 32);
  assert.equal(r.deferredDigests, 0);
  const alerts = calls.filter((c) => c.to === 'mba@vestential.com');
  assert.equal(alerts.length, 0);
  assert.equal(calls.length, 16);
});

test('Blocking 3：備援班上限扣除主班已寄數——主班已寄 60 封，備援班只剩 35 封', async () => {
  const db = makeFakeDb();
  seedSentLogs(db, 60, { subPrefix: 'main' });
  const subs = Array.from({ length: 50 }, (_, i) => ({
    ...activeSub(), id: `sub-new-${i}`, google_sub: `google-new-${i}`, email: `n${i}@example.com`,
  }));
  db.state.subscriptions.push(...subs);

  const { calls, fetchImpl } = makeResendRecorder(t1Payload());
  const r = await runScheduled(makeEnv(db), { fetchImpl, now: NOW });
  assert.equal(r.todaySentBefore, 60);
  assert.equal(r.digestsSent, 35);
  assert.equal(r.deferredDigests, 15);
  assert.equal(r.todaySentAfter, 95);
  const digests = calls.filter((c) => c.to !== 'mba@vestential.com');
  const alerts = calls.filter((c) => c.to === 'mba@vestential.com');
  assert.equal(digests.length, 35);
  // 降級保護告警（超 95 封）+ 寄完跨 80 封門檻補告警，各 1 封。
  assert.equal(alerts.length, 2);
  assert.ok(alerts.some((a) => a.subject.includes('95')));
  assert.ok(alerts.some((a) => a.subject.includes('額度告警')));
});

test('Blocking 3：寄完跨過 80 封門檻時補寄告警，且寄信前未達門檻時不重複告警', async () => {
  const db = makeFakeDb();
  seedSentLogs(db, 70, { subPrefix: 'main' });
  const subs = Array.from({ length: 20 }, (_, i) => ({
    ...activeSub(), id: `sub-new-${i}`, google_sub: `google-new-${i}`, email: `n${i}@example.com`,
  }));
  db.state.subscriptions.push(...subs);

  const { calls, fetchImpl } = makeResendRecorder(t1Payload());
  const r = await runScheduled(makeEnv(db), { fetchImpl, now: NOW });
  assert.equal(r.todaySentBefore, 70);
  assert.equal(r.digestsSent, 20);
  assert.equal(r.deferredDigests, 0);
  assert.equal(r.todaySentAfter, 90);
  const alerts = calls.filter((c) => c.to === 'mba@vestential.com');
  assert.equal(alerts.length, 1); // 僅寄完後的補告警；寄信前 70 < 80 未告警
  assert.ok(alerts[0].subject.includes('額度告警'));
});

test('#110 排程：events.json 說明會 T-7 併入 digest 並寫 log；抓取失敗不擋截止 digest', async () => {
  const schoolsPayload = {
    lastUpdated: '2026-12-07',
    schools: [
      { id: 'school-a', name: 'A 大', lang: '日語', status: 'open_spring', exam: 'no',
        examText: '免筆試', coe: 'confirmed', designated: 'yes', applicantTrack: 'both',
        examWorking: 'no', examGeneral: 'no', deadlineDates: ['2026-12-11'],
        sourceUrl: 'https://a.example/', lastUpdated: '2026-12-07' },
      ...fillerSchools(14),
    ],
  };
  const eventsPayload = { updatedAt: '2026-12-09', schools: [{
    schoolId: 'school-a', checkedAt: '2026-12-09', noEventsFound: false,
    events: [{ eventId: 'a-ev1', title: 'A 大入試說明會', startAt: '2026-12-17T10:00:00+09:00',
      timeKnown: true, format: 'online', status: 'scheduled', sourceUrl: 'https://a.example/events' }],
  }] };
  // today = 2026-12-10 → 說明會 T-7、截止 T-1 同封
  const db = makeFakeDb();
  db.state.subscriptions.push(activeSub());
  db.state.snapshots.push({ school_id: 'school-a', deadline_dates: '["2026-12-11"]', status: 'open_spring' });
  const sentBodies = [];
  const mockFetch = async (url, opts) => {
    if (String(url).includes('events.json')) return { ok: true, json: async () => eventsPayload };
    if (String(url).includes('schools.json')) return { ok: true, json: async () => schoolsPayload };
    if (String(url).includes('api.resend.com')) {
      sentBodies.push(JSON.parse(opts.body));
      return { ok: true, json: async () => ({ id: 're_ev' }) };
    }
    throw new Error(`unexpected fetch: ${url}`);
  };
  const r = await runScheduled(makeEnv(db), { fetchImpl: mockFetch, now: NOW });
  assert.equal(r.digestsSent, 1);
  assert.ok(sentBodies[0].html.includes('近期說明會'));
  assert.ok(sentBodies[0].html.includes('A 大入試說明會'));
  assert.ok(db.state.logs.some((l) => l.event_type === 'EVENT_T7' && l.target_date === '2026-12-17#a-ev1' && l.status === 'sent'));
  // 同日重跑去重
  const r2 = await runScheduled(makeEnv(db), { fetchImpl: mockFetch, now: NOW });
  assert.equal(r2.digestsSent, 0);

  // events.json 抓取失敗：截止 digest 照寄、無說明會區塊
  const db2 = makeFakeDb();
  db2.state.subscriptions.push(activeSub());
  db2.state.snapshots.push({ school_id: 'school-a', deadline_dates: '["2026-12-11"]', status: 'open_spring' });
  const bodies2 = [];
  const failEventsFetch = async (url, opts) => {
    if (String(url).includes('events.json')) throw new Error('network down');
    if (String(url).includes('schools.json')) return { ok: true, json: async () => schoolsPayload };
    if (String(url).includes('api.resend.com')) {
      bodies2.push(JSON.parse(opts.body));
      return { ok: true, json: async () => ({ id: 're_2' }) };
    }
    throw new Error(`unexpected fetch: ${url}`);
  };
  const r3 = await runScheduled(makeEnv(db2), { fetchImpl: failEventsFetch, now: NOW });
  assert.equal(r3.aborted, undefined);
  assert.equal(r3.digestsSent, 1);
  assert.ok(!bodies2[0].html.includes('近期說明會'));
});

test('#127 排程：每月 1 日獎學金月度獨立成信寫 log、備援班不重寄；抓取失敗不擋 digest', async () => {
  const schoolsPayload = {
    lastUpdated: '2026-12-25',
    schools: fillerSchools(16),
  };
  const scholarshipsPayload = { updatedAt: '2026-12-25', scholarships: [{
    id: 'jasso-shoreihi', applicabilityTier: 'general-mba', eligibleSchoolIds: [],
    name: 'JASSO 學習獎勵費', amount: '48,000 日圓/月', restrictions: '私費留學生',
    cadenceText: '透過學校申請', nextDeadlineDate: null, deadlineEstimated: true,
    status: 'annual', officialUrl: 'https://www.jasso.go.jp/example', lastVerified: '2026-12-25',
  }] };
  const db = makeFakeDb();
  db.state.subscriptions.push(activeSub());
  for (const x of schoolsPayload.schools) {
    db.state.snapshots.push({ school_id: x.id, deadline_dates: '["2027-06-01"]', status: 'open_spring' });
  }
  const bodies = [];
  const mockFetch = async (url, opts) => {
    if (String(url).includes('scholarships.json')) return { ok: true, json: async () => scholarshipsPayload };
    if (String(url).includes('events.json')) return { ok: true, json: async () => ({ schools: [] }) };
    if (String(url).includes('schools.json')) return { ok: true, json: async () => schoolsPayload };
    if (String(url).includes('api.resend.com')) {
      bodies.push(JSON.parse(opts.body));
      return { ok: true, json: async () => ({ id: 're_sch' }) };
    }
    throw new Error(`unexpected fetch: ${url}`);
  };
  // 2027-01-01 00:00 UTC = JST 09:00 → today 2027-01-01（月度觸發日）
  const jan1 = new Date('2027-01-01T00:00:00Z');
  const r = await runScheduled(makeEnv(db), { fetchImpl: mockFetch, now: jan1 });
  assert.equal(r.digestsSent, 1);
  assert.ok(bodies[0].subject.includes('獎學金提示'));
  assert.ok(bodies[0].html.includes('可能適用的獎學金'));
  assert.ok(db.state.logs.some((l) => l.event_type === 'SCHOLARSHIP_MONTHLY'
    && l.school_id === 'scholarship:monthly' && l.target_date === '2027-01-01' && l.status === 'sent'));
  // 備援班同日重跑去重不重寄
  const r2 = await runScheduled(makeEnv(db), { fetchImpl: mockFetch, now: jan1 });
  assert.equal(r2.digestsSent, 0);

  // scholarships.json 抓取失敗：月度不寄但流程不中止
  const db2 = makeFakeDb();
  db2.state.subscriptions.push(activeSub());
  for (const x of schoolsPayload.schools) {
    db2.state.snapshots.push({ school_id: x.id, deadline_dates: '["2027-06-01"]', status: 'open_spring' });
  }
  const failFetch = async (url, opts) => {
    if (String(url).includes('scholarships.json')) throw new Error('network down');
    if (String(url).includes('events.json')) return { ok: true, json: async () => ({ schools: [] }) };
    if (String(url).includes('schools.json')) return { ok: true, json: async () => schoolsPayload };
    if (String(url).includes('api.resend.com')) return { ok: true, json: async () => ({ id: 're_x' }) };
    throw new Error(`unexpected fetch: ${url}`);
  };
  const r3 = await runScheduled(makeEnv(db2), { fetchImpl: failFetch, now: jan1 });
  assert.equal(r3.aborted, undefined);
  assert.equal(r3.digestsSent, 0);
});
