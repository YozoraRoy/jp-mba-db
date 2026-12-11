/**
 * professors.test.js — Issue #24 Phase 2 POST /api/prep/professors/match 測試（node:test）。
 * 以真實 Worker fetch handler + 記憶體 fake D1 + 簽發的 Session JWT + mock fetch
 * （faculty_papers.json 與 Gemini）驗證：
 * 未登入 401、body 校驗 400、每日 5 次上限 429（且超限不呼叫 Gemini）、
 * grounded 驗證（mock Gemini 回傳含捏造教授／捏造論文／實務家時一律被過濾，
 * 推薦只引用資料內論文）、Gemini 失敗回 502 且不計用量、session_version 撤銷後 401、
 * Cache API 快取行為（第二次請求不重抓 faculty_papers.json）、記憶體備援快取
 * （以 url 為 key）、grounded 去重與不安全協議連結過濾、researchmapUrl 回傳、
 * Gemini 金鑰走 x-goog-api-key header。
 * 執行：node --test src/professors.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { callGeminiProfessorMatch, fetchFacultyPapersJson, reportUsageToControlCenter } from './index.js';
import {
  groundProfessorMatches,
  parseGeminiMatchResponse,
  PROFESSOR_DISCLAIMER_EN,
  PROFESSOR_DISCLAIMER_ZH,
  selectProfessorCandidates,
  todayJst,
  validateProfessorMatchRequest,
} from './core.js';

const SECRET = 'test-session-secret-' + 's'.repeat(40);
const SITE_ORIGIN = 'https://mba.vestential.com';
const API_ORIGIN = 'https://mba-api.vestential.com';
const FACULTY_URL = 'https://mba.vestential.com/data/faculty_papers.json';

// 迷你 faculty_papers.json：2 校、研究型 3 名（2 名有論文、1 名無論文）、實務家 1 名。
const FACULTY = {
  version: 1,
  generatedAt: '2026-12-11T03:00:00Z',
  dataAsOf: '2026-12-10',
  seededFromPoc: true,
  seedNote: 'test fixture',
  schools: [
    {
      schoolId: 'kyushu-qbs',
      faculty: [
        {
          nameJa: '目代武史', nameEn: 'Takefumi Mokudai', title: '教授', field: '企業戰略、生產管理',
          fieldTags: ['企業戰略', '生產管理'], subjects: ['企業戰略'], practitioner: false,
          notes: '', sourceUrl: 'https://example.com/mokudai', openalexAuthorId: 'A5029024651',
          ciniiResearcherId: '1', researchmapUrl: 'https://researchmap.jp/mokudai',
          papers: [
            { title: 'オープン&クローズ戦略の有効性検証', titleEn: null, year: 2022, venue: 'AAOS', doi: null, url: 'https://cir.nii.ac.jp/crid/1390011959360205824', source: 'cinii', sourceId: '1390011959360205824', abstract: null, keywords: [] },
          ],
          paperCount5y: 1,
        },
        {
          nameJa: '佐藤實務', nameEn: 'Jitsumu Sato', title: '特任教授', field: '經營實務',
          fieldTags: ['經營實務'], subjects: ['實務演習'], practitioner: true,
          notes: '前 CEO', sourceUrl: 'https://example.com/sato', openalexAuthorId: null,
          ciniiResearcherId: null, researchmapUrl: null,
          papers: [
            { title: '實務家專欄：經營現場', titleEn: null, year: 2024, venue: '雜誌', doi: null, url: 'https://cir.nii.ac.jp/crid/999', source: 'cinii', sourceId: '999', abstract: null, keywords: [] },
          ],
          paperCount5y: 1,
        },
        {
          nameJa: '無論文教授', nameEn: 'No Paper', title: '准教授', field: '行銷',
          fieldTags: ['行銷'], subjects: ['行銷'], practitioner: false,
          notes: '', sourceUrl: 'https://example.com/nopaper', openalexAuthorId: null,
          ciniiResearcherId: null, researchmapUrl: null, papers: [], paperCount5y: 0,
        },
      ],
    },
    {
      schoolId: 'yamaguchi-mot',
      faculty: [
        {
          nameJa: '山口研究', nameEn: 'Kenkyu Yamaguchi', title: '教授', field: '創新管理',
          fieldTags: ['創新管理'], subjects: ['創新管理'], practitioner: false,
          notes: '', sourceUrl: 'https://example.com/yamaguchi', openalexAuthorId: null,
          ciniiResearcherId: '2', researchmapUrl: null,
          papers: [
            { title: '地域イノベーションの研究', titleEn: null, year: 2023, venue: '学会誌', doi: 'https://doi.org/10.1234/abc', url: 'https://cir.nii.ac.jp/crid/888', source: 'cinii', sourceId: '888', abstract: null, keywords: [] },
          ],
          paperCount5y: 1,
        },
      ],
    },
  ],
};

// mock Gemini 回傳：1 位真實（目代＋真論文＋1 篇捏造論文）、1 位捏造教授、1 位實務家。
const GEMINI_FABRICATED = {
  matches: [
    {
      schoolId: 'kyushu-qbs', nameJa: '目代武史', relevance: 'high', angle: '從供應鏈切入',
      papers: [{ title: 'オープン&クローズ戦略の有効性検証' }, { title: '不存在的論文：捏造研究' }],
    },
    {
      schoolId: 'kyushu-qbs', nameJa: '不存在教授', relevance: 'high', angle: '捏造角度',
      papers: [{ title: '捏造論文標題' }],
    },
    {
      schoolId: 'kyushu-qbs', nameJa: '佐藤實務', relevance: 'medium', angle: '實務角度',
      papers: [{ title: '實務家專欄：經營現場' }],
    },
    {
      schoolId: 'yamaguchi-mot', nameJa: '山口研究', relevance: 'weird', angle: '創新角度',
      papers: [{ title: '地域イノベーションの研究' }],
    },
  ],
};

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

// 記憶體 fake D1：subscriptions 單列 + professor_match_usage Map（key: sub|date）。
function makeFakeDb(row, seedUsage = {}) {
  const state = { row, usage: new Map(Object.entries(seedUsage)) };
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
          if (sql.includes('FROM professor_match_usage')) {
            const [sub, date] = stmt._args;
            const n = state.usage.get(`${sub}|${date}`);
            return n === undefined ? null : { count: n };
          }
          throw new Error(`fakeDb.first: unsupported SQL: ${sql}`);
        },
        async all() {
          throw new Error(`fakeDb.all: unsupported SQL: ${sql}`);
        },
        async run() {
          if (sql.includes('INSERT INTO professor_match_usage')) {
            const [sub, date] = stmt._args;
            const key = `${sub}|${date}`;
            state.usage.set(key, (state.usage.get(key) || 0) + 1);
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
    GEMINI_API_KEY: 'test-gemini-key',
  };
}

// mock Cache API：match 回傳全新 Response（body 可重複讀），put 存下 JSON 字串。
function makeFakeCache() {
  const store = new Map();
  return {
    store,
    async match(url) {
      const body = store.get(url);
      return body === undefined
        ? undefined
        : new Response(body, { headers: { 'Content-Type': 'application/json' } });
    },
    async put(url, response) {
      store.set(url, await response.text());
    },
  };
}

// mock fetch：faculty_papers.json 與 Gemini 兩路；counts 供快取／超限斷言用。
function makeMockFetch({ geminiMode = 'fabricated', facultyData = FACULTY } = {}) {
  const counts = { faculty: 0, gemini: 0 };
  const fn = async (url, init) => {
    if (String(url).includes('faculty_papers.json')) {
      counts.faculty++;
      return new Response(JSON.stringify(facultyData), {
        status: 200, headers: { 'Content-Type': 'application/json' },
      });
    }
    if (String(url).includes('generativelanguage.googleapis.com')) {
      counts.gemini++;
      if (geminiMode === 'fail') {
        return new Response(JSON.stringify({ error: { message: 'boom' } }), { status: 500 });
      }
      if (geminiMode === 'badjson') {
        return new Response(JSON.stringify({
          candidates: [{ content: { parts: [{ text: 'not json at all' }] } }],
        }), { status: 200 });
      }
      const payload = geminiMode === 'fabricated'
        ? GEMINI_FABRICATED
        : { matches: [{ schoolId: 'kyushu-qbs', nameJa: '目代武史', relevance: 'high', angle: '切入', papers: [{ title: 'オープン&クローズ戦略の有効性検証' }] }] };
      return new Response(JSON.stringify({
        candidates: [{ content: { parts: [{ text: JSON.stringify(payload) }] } }],
      }), { status: 200 });
    }
    throw new Error(`mockFetch: unexpected URL ${url}`);
  };
  fn.counts = counts;
  return fn;
}

async function sessionToken(sv = 1) {
  const { signSessionJwt } = await import('./core.js');
  return signSessionJwt({
    googleSub: 'google-1', sessionVersion: sv,
    email: 'a@example.com', displayName: 'A', secret: SECRET,
  });
}

async function matchFetch(env, token, body, { origin = SITE_ORIGIN } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Cookie = `mba_session=${token}`;
  if (origin) headers.Origin = origin;
  const res = await worker.fetch(new Request(`${API_ORIGIN}/api/prep/professors/match`, {
    method: 'POST',
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  }), env);
  return { status: res.status, json: await res.json() };
}

test('validateProfessorMatchRequest：合法與非法輸入', () => {
  assert.deepEqual(
    validateProfessorMatchRequest({ topic: '  供應鏈風險  ' }).value,
    { topic: '供應鏈風險', schoolIds: null },
  );
  assert.deepEqual(
    validateProfessorMatchRequest({ topic: 'x', schoolIds: ['kyushu-qbs', 'kyushu-qbs'] }).value,
    { topic: 'x', schoolIds: ['kyushu-qbs'] },
  );
  assert.equal(validateProfessorMatchRequest({ topic: '' }).error, 'invalid_topic');
  assert.equal(validateProfessorMatchRequest({ topic: '   ' }).error, 'invalid_topic');
  assert.equal(validateProfessorMatchRequest({ topic: 'a'.repeat(501) }).error, 'topic_too_long');
  assert.equal(validateProfessorMatchRequest({ topic: 'x', schoolIds: ['BAD ID'] }).error, 'invalid_school_ids');
  assert.equal(validateProfessorMatchRequest({ topic: 'x', schoolIds: 'kyushu-qbs' }).error, 'invalid_school_ids');
  assert.equal(validateProfessorMatchRequest(null).error, 'invalid_body');
  assert.equal(validateProfessorMatchRequest({}).error, 'invalid_topic');
});

test('selectProfessorCandidates：排除實務家、schoolIds 篩選', () => {
  const all = selectProfessorCandidates(FACULTY);
  assert.equal(all.length, 3);
  assert.ok(all.every((c) => c.nameJa !== '佐藤實務'));
  const qbs = selectProfessorCandidates(FACULTY, ['kyushu-qbs']);
  assert.equal(qbs.length, 2);
  assert.deepEqual(qbs.map((c) => c.nameJa).sort(), ['無論文教授', '目代武史']);
});

test('parseGeminiMatchResponse：圍欄 JSON 與壞輸入', () => {
  const ok = parseGeminiMatchResponse('```json\n{"matches": [{"schoolId": "kyushu-qbs", "nameJa": "目代武史", "relevance": "high", "angle": "a", "papers": [{"title": "t"}]}]}\n```');
  assert.equal(ok.ok, true);
  assert.equal(ok.matches[0].nameJa, '目代武史');
  assert.equal(parseGeminiMatchResponse('not json').ok, false);
  assert.equal(parseGeminiMatchResponse('{"nope": []}').ok, false);
  assert.equal(parseGeminiMatchResponse('').ok, false);
});

test('groundProfessorMatches：捏造教授／捏造論文／實務家一律丟棄，只留資料內論文', () => {
  const out = groundProfessorMatches(GEMINI_FABRICATED.matches, FACULTY);
  assert.equal(out.length, 2);
  const [mokudai, yamaguchi] = out;
  assert.equal(mokudai.nameJa, '目代武史');
  assert.equal(mokudai.schoolId, 'kyushu-qbs');
  assert.equal(mokudai.relevance, 'high');
  assert.equal(mokudai.angle, '從供應鏈切入');
  // 捏造論文被丟棄，只剩資料內那一篇，且附真實連結與來源。
  assert.deepEqual(mokudai.papers, [{
    title: 'オープン&クローズ戦略の有効性検証', year: 2022, doi: null,
    url: 'https://cir.nii.ac.jp/crid/1390011959360205824', source: 'cinii',
  }]);
  // relevance 非法值降級為 low，不整位丟棄。
  assert.equal(yamaguchi.nameJa, '山口研究');
  assert.equal(yamaguchi.relevance, 'low');
  assert.equal(yamaguchi.papers[0].doi, 'https://doi.org/10.1234/abc');
  // 捏造教授與實務家皆不在結果內。
  assert.ok(!out.some((m) => m.nameJa === '不存在教授' || m.nameJa === '佐藤實務'));
});

test('groundProfessorMatches：不安全協議連結被擋、researchmapUrl 回傳、重複教授／論文去重', () => {
  const data = {
    version: 1,
    schools: [{
      schoolId: 'kyushu-qbs',
      faculty: [
        {
          nameJa: '安全教授', nameEn: 'Anzen', title: '教授', field: '經營', fieldTags: [],
          practitioner: false, researchmapUrl: 'https://researchmap.jp/anzen',
          papers: [
            { title: '好論文', year: 2024, doi: '10.1234/abc', url: 'https://cir.nii.ac.jp/crid/1', source: 'cinii' },
            { title: '壞連結論文', year: 2024, doi: null, url: 'javascript:alert(1)', source: 'cinii' },
            { title: 'data 連結論文', year: 2023, doi: null, url: 'data:text/html,hi', source: 'cinii' },
          ],
        },
        {
          nameJa: '壞連結教授', nameEn: null, title: '教授', field: '經營', fieldTags: [],
          practitioner: false, researchmapUrl: 'javascript:alert(1)', papers: [],
        },
      ],
    }],
  };
  const out = groundProfessorMatches([
    {
      schoolId: 'kyushu-qbs', nameJa: '安全教授', relevance: 'high', angle: '',
      papers: [{ title: '好論文' }, { title: '好論文' }, { title: '壞連結論文' }, { title: 'data 連結論文' }],
    },
    // 同一位教授重複回傳：只保留第一次。
    { schoolId: 'kyushu-qbs', nameJa: '安全教授', relevance: 'high', angle: '重複', papers: [{ title: '好論文' }] },
    { schoolId: 'kyushu-qbs', nameJa: '壞連結教授', relevance: 'high', angle: '', papers: [] },
  ], data);
  assert.equal(out.length, 2);
  // 同一篇論文重複回傳只留一次；javascript: / data: 連結一律回 null，不進 href。
  assert.equal(out[0].papers.length, 3);
  assert.equal(out[0].papers[0].title, '好論文');
  assert.equal(out[0].papers[0].doi, '10.1234/abc');
  assert.equal(out[0].papers[0].url, 'https://cir.nii.ac.jp/crid/1');
  assert.equal(out[0].papers[1].url, null);
  assert.equal(out[0].papers[2].url, null);
  assert.equal(out[0].researchmapUrl, 'https://researchmap.jp/anzen');
  assert.equal(out[1].researchmapUrl, null);
});

test('callGeminiProfessorMatch：金鑰走 x-goog-api-key header，不在 URL query；錯誤不外洩金鑰', async () => {
  let seenUrl;
  let seenHeaders;
  let seenBody;
  const fetchImpl = async (url, init) => {
    seenUrl = String(url);
    seenHeaders = init.headers;
    seenBody = JSON.parse(init.body);
    return new Response(JSON.stringify({
      candidates: [{ content: { parts: [{ text: JSON.stringify({ matches: [] }) }] } }],
    }), { status: 200 });
  };
  const matches = await callGeminiProfessorMatch({ GEMINI_API_KEY: 'secret-key-123' }, fetchImpl, 'topic');
  assert.deepEqual(matches, []);
  assert.ok(seenUrl.includes('/models/gemini-3.8-flash:generateContent'), 'defaults to gemini-3.8-flash');
  assert.equal(seenBody.generationConfig.thinkingConfig.thinkingBudget, 0, 'disables thinking budget to prevent 20s timeout');
  assert.ok(!seenUrl.includes('secret-key-123'), 'key must not appear in URL');
  assert.ok(!seenUrl.includes('key='), 'no key query param');
  assert.equal(seenHeaders['x-goog-api-key'], 'secret-key-123');
  await callGeminiProfessorMatch({ GEMINI_API_KEY: 'secret-key-123', GEMINI_MODEL: 'gemini-3.5-flash-lite' }, fetchImpl, 'topic');
  assert.ok(seenUrl.includes('/models/gemini-3.5-flash-lite:generateContent'), 'env.GEMINI_MODEL overrides default');
  const failingFetch = async () => new Response('{}', { status: 500 });
  await assert.rejects(
    () => callGeminiProfessorMatch({ GEMINI_API_KEY: 'secret-key-123' }, failingFetch, 'topic'),
    (e) => {
      assert.ok(!e.message.includes('secret-key-123'), 'error must not leak the key');
      return true;
    },
  );
});

test('groundProfessorMatches：schoolId 缺失時以 nameJa 全域唯一比對；同名多人不採認', () => {
  const dup = JSON.parse(JSON.stringify(FACULTY));
  dup.schools[1].faculty.push({
    nameJa: '目代武史', nameEn: null, title: '教授', field: '其他', fieldTags: [],
    subjects: [], practitioner: false, notes: '', sourceUrl: '', openalexAuthorId: null,
    ciniiResearcherId: null, researchmapUrl: null, papers: [], paperCount5y: 0,
  });
  const out = groundProfessorMatches(
    [{ schoolId: null, nameJa: '目代武史', relevance: 'high', angle: '', papers: [] }],
    dup,
  );
  assert.equal(out.length, 0);
  const out2 = groundProfessorMatches(
    [{ schoolId: null, nameJa: '山口研究', relevance: 'high', angle: '', papers: [] }],
    FACULTY,
  );
  assert.equal(out2.length, 1);
});

test('POST：未登入 401；session_version 撤銷後 401；缺 Origin 403', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  globalThis.fetch = makeMockFetch();
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow());
    const env = makeEnv(db);
    let r = await matchFetch(env, null, { topic: '供應鏈' });
    assert.equal(r.status, 401);
    assert.equal(r.json.error, 'unauthorized');

    const revoked = await sessionToken(2);
    r = await matchFetch(env, revoked, { topic: '供應鏈' });
    assert.equal(r.status, 401);

    const token = await sessionToken();
    r = await matchFetch(env, token, { topic: '供應鏈' }, { origin: null });
    assert.equal(r.status, 403);
    assert.equal(r.json.error, 'bad_origin');
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('POST：body 校驗 400（空主題／過長／未知學校），且不計用量', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  const mockFetch = makeMockFetch();
  globalThis.fetch = mockFetch;
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow());
    const env = makeEnv(db);
    const token = await sessionToken();
    for (const [body, error] of [
      [{ topic: '' }, 'invalid_topic'],
      [{ topic: 'a'.repeat(501) }, 'topic_too_long'],
      [{ topic: 'x', schoolIds: ['no-such-school'] }, 'unknown_school_id'],
    ]) {
      const r = await matchFetch(env, token, body);
      assert.equal(r.status, 400, JSON.stringify(body));
      assert.equal(r.json.error, error);
    }
    assert.equal(mockFetch.counts.gemini, 0);
    assert.equal(db.state.usage.size, 0);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('POST：成功回傳 grounded 推薦＋remainingToday＋繁中免責聲明，並計次 1', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  globalThis.fetch = makeMockFetch();
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow());
    const env = makeEnv(db);
    const token = await sessionToken();
    const r = await matchFetch(env, token, { topic: '供應鏈風險管理' });
    assert.equal(r.status, 200);
    assert.equal(r.json.remainingToday, 4);
    assert.equal(r.json.disclaimer, PROFESSOR_DISCLAIMER_ZH);
    assert.equal(r.json.matches.length, 2);
    assert.equal(r.json.matches[0].nameJa, '目代武史');
    assert.equal(r.json.matches[0].papers.length, 1);
    assert.equal(r.json.matches[0].researchmapUrl, 'https://researchmap.jp/mokudai');
    assert.equal(db.state.usage.get(`google-1|${todayJst()}`), 1);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('POST：英文訂閱者回傳英文免責聲明；schoolIds 篩選只對指定學校排序', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  globalThis.fetch = makeMockFetch();
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow({ locale: 'en' }));
    const env = makeEnv(db);
    const token = await sessionToken();
    const r = await matchFetch(env, token, { topic: 'innovation', schoolIds: ['yamaguchi-mot'] });
    assert.equal(r.status, 200);
    assert.equal(r.json.disclaimer, PROFESSOR_DISCLAIMER_EN);
    // schoolIds 限定山口：Gemini 回傳的目代武史不在候選校內，grounded 後只剩山口研究。
    assert.equal(r.json.matches.length, 1);
    assert.equal(r.json.matches[0].schoolId, 'yamaguchi-mot');
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('POST：每日 5 次超限回 429（remainingToday: 0），且不呼叫 Gemini', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  const mockFetch = makeMockFetch();
  globalThis.fetch = mockFetch;
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow(), { [`google-1|${todayJst()}`]: 5 });
    const env = makeEnv(db);
    const token = await sessionToken();
    const r = await matchFetch(env, token, { topic: '供應鏈' });
    assert.equal(r.status, 429);
    assert.equal(r.json.error, 'daily_limit');
    assert.equal(r.json.remainingToday, 0);
    assert.equal(mockFetch.counts.gemini, 0);
    assert.equal(db.state.usage.get(`google-1|${todayJst()}`), 5);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('POST：Gemini 失敗（HTTP 500／壞 JSON）回 502，且不計用量', async () => {
  for (const mode of ['fail', 'badjson']) {
    const cache = makeFakeCache();
    const prevFetch = globalThis.fetch;
    const prevCaches = globalThis.caches;
    globalThis.fetch = makeMockFetch({ geminiMode: mode });
    globalThis.caches = { default: cache };
    try {
      const db = makeFakeDb(makeRow());
      const env = makeEnv(db);
      const token = await sessionToken();
      const r = await matchFetch(env, token, { topic: '供應鏈' });
      assert.equal(r.status, 502, mode);
      assert.equal(r.json.error, 'match_service_unavailable');
      assert.equal(db.state.usage.size, 0, mode);
    } finally {
      globalThis.fetch = prevFetch;
      globalThis.caches = prevCaches;
    }
  }
});

test('POST：未設定 GEMINI_API_KEY 回 502，且不計用量', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  globalThis.fetch = makeMockFetch();
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow());
    const env = makeEnv(db);
    delete env.GEMINI_API_KEY;
    const token = await sessionToken();
    const r = await matchFetch(env, token, { topic: '供應鏈' });
    assert.equal(r.status, 502);
    assert.equal(db.state.usage.size, 0);
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('Cache API：同一快取內第二次請求不重抓 faculty_papers.json', async () => {
  const cache = makeFakeCache();
  const prevFetch = globalThis.fetch;
  const prevCaches = globalThis.caches;
  const mockFetch = makeMockFetch({ geminiMode: 'ok' });
  globalThis.fetch = mockFetch;
  globalThis.caches = { default: cache };
  try {
    const db = makeFakeDb(makeRow());
    const env = makeEnv(db);
    const token = await sessionToken();
    let r = await matchFetch(env, token, { topic: '供應鏈' });
    assert.equal(r.status, 200);
    assert.equal(mockFetch.counts.faculty, 1);
    r = await matchFetch(env, token, { topic: '行銷' });
    assert.equal(r.status, 200);
    assert.equal(mockFetch.counts.faculty, 1);
    assert.equal(mockFetch.counts.gemini, 2);
    assert.equal(db.state.usage.get(`google-1|${todayJst()}`), 2);
    assert.ok(cache.store.has(FACULTY_URL));
  } finally {
    globalThis.fetch = prevFetch;
    globalThis.caches = prevCaches;
  }
});

test('fetchFacultyPapersJson：無 Cache API 時走記憶體快取（10 分鐘內不重抓）', async () => {
  let calls = 0;
  const countingFetch = async () => {
    calls++;
    return new Response(JSON.stringify(FACULTY), {
      status: 200, headers: { 'Content-Type': 'application/json' },
    });
  };
  const url = 'https://mba.vestential.com/data/faculty_papers.json?memory-test=1';
  const first = await fetchFacultyPapersJson(countingFetch, url, { cache: null });
  assert.equal(first.schools.length, 2);
  const second = await fetchFacultyPapersJson(countingFetch, url, { cache: null });
  assert.equal(second.schools.length, 2);
  assert.equal(calls, 1);
});

test('fetchFacultyPapersJson：記憶體快取以 url 為 key，不同 URL 各抓一次', async () => {
  let calls = 0;
  const countingFetch = async () => {
    calls++;
    return new Response(JSON.stringify(FACULTY), {
      status: 200, headers: { 'Content-Type': 'application/json' },
    });
  };
  const a = 'https://mba.vestential.com/data/faculty_papers.json?memory-key-a=1';
  const b = 'https://mba.vestential.com/data/faculty_papers.json?memory-key-b=1';
  await fetchFacultyPapersJson(countingFetch, a, { cache: null });
  await fetchFacultyPapersJson(countingFetch, b, { cache: null });
  assert.equal(calls, 2);
  await fetchFacultyPapersJson(countingFetch, a, { cache: null });
  assert.equal(calls, 2);
});

test('reportUsageToControlCenter：上報 jpmba / professor-match 用量；未設金鑰略過；失敗不拋錯', async () => {
  const sent = [];
  const okFetch = async (url, init) => {
    sent.push({ url: String(url), headers: init.headers, body: JSON.parse(init.body) });
    return new Response(JSON.stringify({ success: true }), { status: 200 });
  };
  const skipped = await reportUsageToControlCenter({}, okFetch, {
    model: 'gemini-3.8-flash', promptTokens: 100, completionTokens: 50, totalTokens: 150, executionMs: 320,
  });
  assert.equal(skipped, false);
  assert.equal(sent.length, 0);

  const ok = await reportUsageToControlCenter(
    { AI_CONTROL_INTERNAL_API_KEY: 'ctrl-secret', AI_CONTROL_USAGE_URL: 'https://ai.vestential.com/api/usage/report' },
    okFetch,
    { model: 'gemini-3.8-flash', promptTokens: 1200, completionTokens: 300, totalTokens: 1500, executionMs: 842.6 },
  );
  assert.equal(ok, true);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].url, 'https://ai.vestential.com/api/usage/report');
  assert.equal(sent[0].headers.Authorization, 'Bearer ctrl-secret');
  assert.deepEqual(sent[0].body, {
    project: 'jpmba',
    agent: 'professor-match',
    model: 'gemini-3.8-flash',
    usedFallback: 0,
    promptTokens: 1200,
    completionTokens: 300,
    totalTokens: 1500,
    execution_ms: 843,
  });

  const failingFetch = async () => new Response('down', { status: 500 });
  const failed = await reportUsageToControlCenter(
    { AI_CONTROL_INTERNAL_API_KEY: 'ctrl-secret' },
    failingFetch,
    { model: 'gemini-3.8-flash', promptTokens: 10, completionTokens: 5, totalTokens: 15, executionMs: 10 },
  );
  assert.equal(failed, false);
});

test('callGeminiProfessorMatch：透過 onUsage 回傳 usageMetadata token 數', async () => {
  let captured = null;
  const fetchImpl = async () => new Response(JSON.stringify({
    candidates: [{ content: { parts: [{ text: JSON.stringify({ matches: [] }) }] } }],
    usageMetadata: { promptTokenCount: 410, candidatesTokenCount: 90, totalTokenCount: 500 },
  }), { status: 200 });
  const matches = await callGeminiProfessorMatch(
    { GEMINI_API_KEY: 'k' },
    fetchImpl,
    'topic',
    { onUsage: (u) => { captured = u; } },
  );
  assert.deepEqual(matches, []);
  assert.equal(captured.model, 'gemini-3.8-flash');
  assert.equal(captured.promptTokens, 410);
  assert.equal(captured.completionTokens, 90);
  assert.equal(captured.totalTokens, 500);
});
