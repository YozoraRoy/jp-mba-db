#!/usr/bin/env node
/**
 * test_prep_frontend.mjs — Issue #40 學校選擇器＋單校分頁（方案 A）前端 smoke 測試。
 * （前身為 Issue #24 Phase 2 測試；#40 將 29 張學校卡改為總表＋單校四分頁。）
 *
 * 以 stub DOM（無瀏覽器）在 Node 執行 build 產出的 zh-tw/prep/index.html 內
 * 的 PREP_JS，驗證：
 * - 學校總表：一行一間（校名、倒數、進度），無材料學校顯示「資料整理中」
 *   （真實資料：9 校不在 prep.json＋tus-mot 無材料＝10 間）；預設選中最近
 *   截止的學校，詳細內容直接可見。
 * - 單校分頁：點總表列切換學校；四分頁（待辦清單／教授一覽／書類題目／面試）
 *   只顯示該校內容；再點已選學校收起詳細內容。
 * - 待辦清單：材料三態切換發 PUT /api/prep/progress，進度即時更新。
 * - 教授區：研究型教員列出代表作品＋「CiNii 收錄作品」標示；實務家只顯示
 *   經歷／專長，其 CiNii 作品不被列為論文；固定免責聲明與資料基準日皆出現。
 * - 面試分頁：接 interview.json——校屬題（schoolQuestions）優先顯示，否則
 *   顯示面試形式摘要＋通用題目；status pending 且無實質欄位時顯示整理中。
 *   （fetch 以合成 interview.json 覆蓋：真實通用題＋3 間合成校屬資料，
 *   不綁死 data/interview.json.schools 是否為空。）
 * - 研究主題配對：點按鈕發 POST /api/prep/professors/match，結果顯示
 *   教授姓名、相關度、切入角度、論文依據與剩餘次數。
 * - Issue #25 Phase 3：面試分頁內的 AI 模擬口試（開始／回答／每輪回饋／
 *   輪次指示／第 6 輪總結／429 額度訊息／空回答不送出）與題目投稿
 *   （欄位、CC BY-NC consent 門檻、pending 說明、社群投稿與我的投稿狀態；
 *   語音按鈕在無 Web Speech API 環境隱藏）。
 *
 * 前置：先跑 `python3 scripts/build_site.py`（測的是產出頁內的實際 JS）。
 * 執行：node scripts/test_prep_frontend.mjs
 */
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { PROFESSOR_DISCLAIMER_EN, PROFESSOR_DISCLAIMER_ZH } from '../worker/src/core.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const html = fs.readFileSync(path.join(ROOT, 'zh-tw/prep/index.html'), 'utf-8');
const scripts = [...html.matchAll(/<script>\r?\n([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const prepJs = scripts.find((s) => s.includes('FACULTY_URL'));
assert.ok(prepJs, 'PREP_JS found in zh-tw/prep/index.html');

const schoolsDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/schools.json'), 'utf-8'));
const prepDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/prep.json'), 'utf-8'));
const facultyDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/faculty_papers.json'), 'utf-8'));
// 免責聲明單一來源（Issue #34 第 1 項）：測試內的 stub 回應與斷言皆讀此檔，不再硬編碼。
const disclaimerDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'shared/professor_disclaimer.json'), 'utf-8'));
const interviewDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/interview.json'), 'utf-8'));
const curriculumDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/curriculum.json'), 'utf-8'));

// Issue #40 fix：面試分頁合成測試資料——真實通用題＋3 間合成校屬條目。
// kyushu-qbs：verified、有校屬題、形式有 mode＋language、duration／participants／keyPoints 為 null。
// chuo-cbs：verified、無校屬題、形式有 mode＋duration＋participants、language 為 null、keyPoints 有值。
// kyoto-gsm：pending、形式無實質欄位（mode unknown、其餘皆 null）。
const interviewTestDoc = {
  version: 1,
  genericQuestions: interviewDoc.genericQuestions,
  schools: [
    {
      schoolId: 'kyushu-qbs',
      format: { status: 'verified', mode: 'both', durationMinutes: null, language: '日本語', participants: null, participantsEn: null, notes: '', notesEn: '' },
      schoolQuestions: [{ id: 'qbs_school_q1', category: 'school', question: '校屬題測試：請說明你的研究計畫。', questionEn: 'School question test: describe your research plan.', followUps: ['校屬追問測試'], followUpsEn: ['School follow-up test'] }],
      keyPoints: null, keyPointsEn: null,
    },
    {
      schoolId: 'chuo-cbs',
      format: { status: 'verified', mode: 'both', durationMinutes: 20, language: null, participants: '複数人の教員', participantsEn: 'Multiple faculty interviewers', notes: '', notesEn: '' },
      schoolQuestions: [],
      keyPoints: '考點摘要測試文字', keyPointsEn: 'Key points test text',
    },
    {
      schoolId: 'kyoto-gsm',
      format: { status: 'pending', mode: 'unknown', durationMinutes: null, language: null, participants: null, participantsEn: null, notes: '', notesEn: '' },
      schoolQuestions: [],
      keyPoints: null, keyPointsEn: null,
    },
  ],
};

const listeners = {};
function makeEl(id) {
  return {
    id, hidden: false, innerHTML: '', textContent: '', className: '', value: 'all', disabled: false,
    addEventListener(type, fn) { (listeners[`${id}:${type}`] ||= []).push(fn); },
    scrollIntoView() {}, closest() { return null; },
  };
}
const els = {};
const documentStub = { getElementById(id) { return (els[id] ||= makeEl(id)); } };
const fetchCalls = [];
const fetchOpts = [];
const putCalls = [];
const postCalls = [];
async function fetchStub(url, opts = {}) {
  fetchCalls.push(String(url));
  fetchOpts.push({ url: String(url), opts });
  if (opts.method === 'PUT') putCalls.push({ url: String(url), body: JSON.parse(opts.body) });
  if (opts.method === 'POST') postCalls.push({ url: String(url), body: JSON.parse(opts.body) });
  const ok = (data) => ({ ok: true, status: 200, json: async () => data });
  // Issue #25 Phase 3：模擬口試／投稿端點 stub（Worker 端由另外兩路實作，
  // 此處按契約回固定資料，只驗前端行為）。
  if (String(url).includes('/api/prep/interview/usage')) {
    return ok({ remainingToday: 1, remainingMonth: 3, bonusMonth: 0, dailyLimit: 1, monthlyLimit: 3 });
  }
  if (String(url).includes('/api/prep/interview/mock')) {
    const body = JSON.parse(opts.body);
    if (body.action === 'start') {
      if (String(body.researchTopic || '').length > 500) {
        return { ok: false, status: 400, json: async () => ({ error: 'topic_too_long' }) };
      }
      if (body.researchTopic === 'TRIGGER_429') {
        return { ok: false, status: 429, json: async () => ({ remainingToday: 0, remainingMonth: 0 }) };
      }
      if (body.researchTopic === 'TRIGGER_401') {
        return { ok: false, status: 401, json: async () => ({ error: 'unauthorized' }) };
      }
      return ok({ sessionId: 'mock-1', question: '模擬提問：請自我介紹。', round: 1, maxRounds: 6, remainingToday: 0, remainingMonth: 2 });
    }
    if (body.action === 'answer') {
      if (String(body.answer).includes('TRIGGER_TOOLONG')) {
        return { ok: false, status: 400, json: async () => ({ error: 'answer_too_long' }) };
      }
      if (String(body.answer).includes('TRIGGER_401')) {
        return { ok: false, status: 401, json: async () => ({ error: 'unauthorized' }) };
      }
      if (String(body.answer).includes('TRIGGER_404')) {
        return { ok: false, status: 404, json: async () => ({ error: 'session_not_found' }) };
      }
      if (String(body.answer).includes('TRIGGER_500')) {
        return { ok: false, status: 500, json: async () => ({ error: 'internal' }) };
      }
      if (body.sessionId !== 'mock-1') return { ok: false, status: 404, json: async () => ({ error: 'session_not_found' }) };
      if (String(body.answer).includes('結束')) {
        return ok({ question: null, feedback: '回饋：結尾回答完整。', round: 6, maxRounds: 6, done: true, summary: '總結建議測試：多舉具體例子。' });
      }
      return ok({ question: '模擬提問二：你的研究計畫是？', feedback: '回饋：回答具體。', round: 2, maxRounds: 6, done: false });
    }
    throw new Error(`unexpected mock action ${body.action}`);
  }
  if (String(url).includes('/api/prep/interview/submissions/mine')) {
    return ok({ submissions: [{ id: 'm1', schoolId: 'kyushu-qbs', year: 2025, round: '第1回', category: 'general', question: '我的投稿題測試', questionEn: '', status: 'pending' }] });
  }
  if (String(url).includes('/api/prep/interview/submissions?schoolId=kyushu-qbs')) {
    return ok({ submissions: [{ id: 's1', schoolId: 'kyushu-qbs', year: 2025, round: '第1回', category: 'school', question: '社群投稿題測試', questionEn: 'Community question test' }] });
  }
  if (String(url).includes('/api/prep/interview/submissions?schoolId=')) {
    return ok({ submissions: [] });
  }
  if (String(url).includes('/api/prep/interview/submissions') && opts.method === 'POST') {
    const body = JSON.parse(opts.body);
    if (body.question === 'TRIGGER_401') {
      return { ok: false, status: 401, json: async () => ({ error: 'unauthorized' }) };
    }
    if (body.question === 'TRIGGER_DAILY_LIMIT') {
      return { ok: false, status: 429, json: async () => ({ error: 'submission_daily_limit', dailyLimit: 10 }) };
    }
    if (String(body.question).length > 500 || String(body.questionEn || '').length > 500) {
      return { ok: false, status: 400, json: async () => ({ error: 'question_too_long' }) };
    }
    return ok({ id: 's-new', status: 'pending' });
  }
  if (String(url).includes('/api/prep/research-topics')) {
    const body = JSON.parse(opts.body);
    if (body.keywords === 'TRIGGER_429') {
      return { ok: false, status: 429, json: async () => ({ error: 'daily_limit', remainingToday: 0, remainingMonth: 9 }) };
    }
    return ok({
      topics: [{
        title: '半導體供應鏈韌性研究',
        background: '八年供應鏈經驗可直接延伸。',
        researchQuestion: '雙源化如何影響缺料風險？',
        professors: [{
          schoolId: 'kyushu-qbs', nameJa: '目代武史', nameEn: 'Takefumi Mokudai', title: '教授',
          field: '企業戰略', practitioner: false, reason: '生產管理專長相符', researchmapUrl: null,
          papers: [{ title: 'オープン&クローズ戦略の有効性検証', year: 2022, doi: null, url: 'https://cir.nii.ac.jp/crid/1390011959360205824', source: 'cinii' }],
        }],
        courses: [{ name: 'オペレーションズ・マネジメント', nameZh: '營運管理', nameEn: 'Operations Management', category: 'required' }],
        interviewFollowUps: ['雙源化最大的阻力是什麼？'],
      }],
      schoolId: body.schoolId || null,
      remainingToday: 2, remainingMonth: 9, dailyLimit: 3, monthlyLimit: 10,
      disclaimer: 'AI 產生的研究方向僅供構思參考，請以個人真實經歷與各校最新招生簡章為準；教授與課程引用以本站資料為準，申請前請再向學校官方頁面確認。',
    });
  }
  if (String(url).includes('/api/prep/professors/match')) {
    return ok({
      matches: [{
        schoolId: 'kyushu-qbs', nameJa: '目代武史', nameEn: 'Takefumi Mokudai', title: '教授',
        field: '企業戰略', relevance: 'high', angle: '從供應鏈切入',
        researchmapUrl: 'https://researchmap.jp/mokudai',
        papers: [{ title: 'オープン&クローズ戦略の有効性検証', year: 2022, doi: null, url: 'https://cir.nii.ac.jp/crid/1390011959360205824', source: 'cinii' }],
      }, {
        schoolId: 'yamaguchi-mot', nameJa: '山口研究', nameEn: 'Kenkyu Yamaguchi', title: '教授',
        field: '創新管理', relevance: 'medium', angle: '創新角度',
        researchmapUrl: 'https://researchmap.jp/yamaguchi',
        papers: [
          { title: '地域イノベーションの研究', year: 2023, doi: '10.1234/abc', url: 'javascript:alert(1)', source: 'cinii' },
          { title: 'data 連結論文', year: 2023, doi: null, url: 'data:text/html,hi', source: 'cinii' },
        ],
      }],
      remainingToday: 4,
      disclaimer: disclaimerDoc.zh,
    });
  }
  if (String(url).includes('/data/schools.json')) return ok(schoolsDoc);
  if (String(url).includes('/data/prep.json')) return ok(prepDoc);
  if (String(url).includes('/data/faculty_papers.json')) return ok(facultyDoc);
  if (String(url).includes('/data/interview.json')) return ok(interviewTestDoc);
  if (String(url).includes('/data/curriculum.json')) {
    // 44/44 全覆蓋後仍需測缺資料 fallback：以合成 fixture 省略 fukui-gcm，不綁死真實缺校。
    return ok({ ...curriculumDoc, schools: curriculumDoc.schools.filter((s) => s.schoolId !== 'fukui-gcm') });
  }
  if (String(url).includes('/api/prep/progress')) return ok({ todayJst: '2026-12-11', items: [] });
  // Issue #103：我的 AI 報告列表 stub。
  if (String(url).includes('/api/prep/reports')) {
    return ok({ reports: [{ id: 'report-1', type: 'mock_summary', schoolId: 'kyushu-qbs', locale: 'zh-Hant', createdAt: '2026-12-11T02:00:00Z', expiresAt: '2027-03-11T02:00:00Z', emailedAt: null }] });
  }
  throw new Error(`unexpected fetch ${url}`);
}
const sandbox = {
  window: { mbaInitialMe: () => Promise.resolve({ loggedIn: true, data: { subscription: { status: 'active', filters: { mode: 'filters' } } } }) },
  document: documentStub, fetch: fetchStub, console,
};
vm.createContext(sandbox);
vm.runInContext(prepJs, sandbox);
await new Promise((r) => setTimeout(r, 50));

// 委派點擊模擬：host 上的 click listener 收到假 event，target.closest 按 selector 回傳假元素。
function fakeEl(attrs) {
  return { getAttribute: (name) => (name in attrs ? attrs[name] : null) };
}
function clickOn(hostId, selectorMap) {
  const fn = (listeners[`${hostId}:click`] || [])[0];
  assert.ok(fn, `${hostId} click listener wired`);
  fn({ target: { closest: (sel) => selectorMap[sel] || null }, preventDefault() {} });
}
// Issue #125：字數計數 input 委派模擬。
function inputOn(fieldId) {
  const fn = (listeners['prep-detail:input'] || [])[0];
  assert.ok(fn, 'prep-detail input listener wired');
  fn({ target: { id: fieldId } });
}
const tableHtml = () => els['prep-cards'].innerHTML;
const detailHtml = () => els['prep-detail'].innerHTML;

// ---- Issue #40：學校總表 ----
const TODAY = '2026-12-11';
function nearestDays(school) {
  const ds = (school.deadlineDates || [])
    .map((d) => Math.round((new Date(d + 'T00:00:00Z') - new Date(TODAY + 'T00:00:00Z')) / 86400000))
    .filter((n) => n >= 0);
  return ds.length ? Math.min(...ds) : 99999;
}
const sortedSchools = [...schoolsDoc.schools].sort((a, b) => nearestDays(a) - nearestDays(b) || (a.id < b.id ? -1 : 1));
const firstSchool = sortedSchools[0];
assert.equal((tableHtml().match(/data-select-school="([^"]+)"/g) || []).length, schoolsDoc.schools.length, 'table has one row per target school');
assert.equal(tableHtml().match(/data-select-school="([^"]+)"/)[1], firstSchool.id, 'first table row is the nearest-deadline school');
assert.ok(tableHtml().includes(firstSchool.name), 'first school name in table');
const firstDeadline = (firstSchool.deadlineDates || []).filter((d) => d >= TODAY).sort()[0];
assert.ok((firstDeadline && tableHtml().includes(firstDeadline)) || /剩 \d+ 天/.test(tableHtml()), 'countdown/deadline shown in table');
const pendingZh = '資料整理中，待下次爬蟲更新後再回來看。';
const pendingCount = schoolsDoc.schools.filter((s) => {
  const e = prepDoc.schools.find((x) => x.schoolId === s.id);
  return !e || (e.materials || []).length === 0;
}).length;
assert.equal(tableHtml().split(pendingZh).length - 1, pendingCount, `pending rows in table: ${pendingCount}`);
const totalMaterials = prepDoc.schools.reduce((n, s) => n + (s.materials || []).length, 0);
assert.ok(els['prep-overview'].innerHTML.includes(`0/${totalMaterials}`), `overview materials 0/${totalMaterials}`);
assert.ok(els['prep-overview'].innerHTML.includes('0%'), 'overview 0%');
// 預設選中最近截止學校，詳細內容直接可見（待辦清單分頁）。
assert.ok(detailHtml().includes(firstSchool.name), 'detail defaults to nearest-deadline school');
for (const tab of ['待辦清單', '教授一覽', '書類題目', '面試']) {
  assert.ok(detailHtml().includes(tab), `tab label present: ${tab}`);
}
// 再點已選中學校收起 detail（刻意 toggle 行為，#178）；再點一次重新選中。
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': firstSchool.id }) });
assert.equal(detailHtml(), '', 're-clicking selected school collapses detail');
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': firstSchool.id }) });
assert.ok(detailHtml().includes(firstSchool.name), 're-clicking collapsed school re-selects it');

// ---- Issue #40：點總表列切換學校（無 prep 資料的學校：材料 pending、無題目）----
// 2026-12-13 抽取後 tus-mot 已有材料，改動態挑一間 prep.json 缺席的學校。
const prepIds = new Set(prepDoc.schools.map((s) => s.schoolId || s.id));
// 排除預設選中的 firstSchool，否則點擊觸發 toggle 收起而非切換（#178）。
const emptySchool = schoolsDoc.schools.find((s) => !prepIds.has(s.id) && s.id !== firstSchool.id);
assert.ok(emptySchool, 'a school without prep data exists for pending-state test');
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': emptySchool.id }) });
assert.ok(detailHtml().includes(emptySchool.name.split(' ')[0]), 'detail switched to empty-prep school');
assert.ok(detailHtml().includes(pendingZh), 'empty-prep materials tab shows pending');
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'topics' }) });
assert.ok(detailHtml().includes('此篩選條件下尚無題目。') || detailHtml().includes(pendingZh), 'empty-prep topics tab shows no-topics or pending');
// 切回 tus-mot 供後續教授分頁測試（抽取後已有材料）。
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'tus-mot' }) });
assert.ok(detailHtml().includes('東京理科大學'), 'detail switched back to tus-mot');

// ---- Issue #24：教授分頁（tus-mot：研究型＋實務家雙軌）----
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'professors' }) });
const detail = detailHtml();
assert.ok(detail.includes('加藤晃'), 'research faculty shown');
assert.ok(detail.includes('CiNii 收錄作品'), 'cinii badge shown');
assert.ok(detail.includes('サステナブルファイナンス'), 'research paper title shown');
// 實務家 fixture：動態選取第一位有作品、且首篇標題不與其他教員重複的實務家
// （藤野英人在 PR #17 真實抓取後已無作品，硬編碼 fixture 會拋 TypeError；見 PR #39 說明）。
const tusFaculty = facultyDoc.schools.find((s) => s.schoolId === 'tus-mot').faculty;
const allTitles = new Map();
tusFaculty.forEach((f) => (f.papers || []).forEach((p) => allTitles.set(p.title, (allTitles.get(p.title) || 0) + 1)));
const practitioner = tusFaculty.find((f) => f.practitioner && (f.papers || []).length > 0 && allTitles.get(f.papers[0].title) === 1);
assert.ok(practitioner, 'fixture: practitioner with unique first paper');
assert.ok(detail.includes(practitioner.nameJa), 'practitioner name shown');
assert.ok(!detail.includes(practitioner.papers[0].title), `practitioner paper title NOT shown as paper: ${practitioner.papers[0].title}`);
assert.ok(detail.includes(disclaimerDoc.zh), 'disclaimer in professors tab');
assert.ok(detail.includes('教授一覽'), 'professor section title');
assert.ok(detail.includes(`教員資料基準日 ${facultyDoc.dataAsOf}`), 'dataAsOf shown');

// ---- Issue #40：書類題目分頁（只顯示該校題目）＋面試分頁（通用題）----
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyushu-qbs' }) });
assert.ok(detailHtml().includes('九州大學'), 'detail switched to kyushu-qbs');
const qbsEntry = prepDoc.schools.find((s) => s.schoolId === 'kyushu-qbs');
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'topics' }) });
assert.ok(detailHtml().includes(qbsEntry.essayTopics[0].prompt.slice(0, 20)), 'qbs topic prompt shown in topics tab');
assert.ok(!detailHtml().includes('東京理科大學'), 'topics tab shows only the selected school');
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'interview' }) });
assert.ok(Array.isArray(interviewDoc.schools), 'fixture: real interview.json has schools array');
// kyushu-qbs：有校屬題 → 顯示校屬題（不顯示通用題標題）；形式摘要顯示線上或到校＋日本語，隱藏 null 欄位
assert.ok(detailHtml().includes('校屬題測試：請說明你的研究計畫。'), 'interview tab shows school question');
assert.ok(detailHtml().includes('校屬追問測試'), 'school question follow-up shown');
assert.ok(!detailHtml().includes('通用面試題目'), 'school question replaces generic heading');
assert.ok(detailHtml().includes('面試形式'), 'interview format heading shown');
assert.ok(detailHtml().includes('線上或到校'), 'format mode both shown');
assert.ok(detailHtml().includes('日本語'), 'format language shown');
assert.ok(!detailHtml().includes('面試時間'), 'null duration hidden');
assert.ok(!detailHtml().includes('面試官'), 'null participants hidden');
assert.ok(!detailHtml().includes('考點摘要'), 'null keyPoints hidden');
// chuo-cbs：無校屬題 → 形式摘要＋通用題；考點摘要有值顯示，語言 null 隱藏
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'chuo-cbs' }) });
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'interview' }) });
assert.ok(detailHtml().includes('20 分鐘'), 'format duration shown');
assert.ok(detailHtml().includes('複数人の教員'), 'format participants shown');
assert.ok(!detailHtml().includes('語言'), 'null language hidden');
assert.ok(detailHtml().includes('考點摘要測試文字'), 'keyPoints shown when present');
assert.ok(detailHtml().includes('通用面試題目'), 'generic questions shown below format summary');
assert.ok(detailHtml().includes(interviewDoc.genericQuestions[0].question), 'first generic interview question shown');
// kyoto-gsm：pending 且無實質欄位 → 顯示整理中，不顯示通用題
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyoto-gsm' }) });
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'interview' }) });
assert.ok(detailHtml().includes('面試題目整理中，待下次更新後再回來看。'), 'pending school shows pending');
assert.ok(!detailHtml().includes('通用面試題目'), 'pending school does not show generic questions');
assert.ok(!detailHtml().includes('面試形式'), 'pending school has no format summary');
// tus-mot：interview.json 無該校條目 → 通用題；模擬口試不顯示開始按鈕
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'tus-mot' }) });
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'interview' }) });
assert.ok(detailHtml().includes('通用面試題目'), 'no-entry school shows generic questions heading');
assert.ok(detailHtml().includes(interviewDoc.genericQuestions[0].followUps[0]), 'generic interview follow-up shown');
assert.ok(detailHtml().includes('該校尚無面試資料'), 'no-entry school shows mock unavailable note');
assert.ok(!detailHtml().includes('開始模擬口試'), 'no-entry school has no mock start button');
// 後續待辦清單段落以 kyushu-qbs 為對象：切回 kyushu-qbs
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyushu-qbs' }) });

// ---- Issue #25 Phase 3：AI 模擬口試＋面試題目投稿（面試分頁內）----
// 此時停在 kyushu-qbs 面試分頁；附加資料（用量／社群投稿／我的投稿）已由
// loadInterviewExtras 抓回並重繪。
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('今日剩餘 1 場'), 'mock quota today shown');
assert.ok(detailHtml().includes('本月剩餘 3 場'), 'mock quota month shown');
assert.ok(detailHtml().includes('開始模擬口試'), 'mock start button present');
assert.ok(detailHtml().includes('id="mock-topic"'), 'mock topic input present');
assert.ok(detailHtml().includes('maxlength="500"'), 'mock topic 500 char limit');
assert.ok(detailHtml().includes('社群投稿題測試'), 'approved community submission shown');
assert.ok(detailHtml().includes('社群投稿'), 'community badge shown');
assert.ok(detailHtml().includes('我的投稿題測試'), 'my submission shown');
assert.ok(detailHtml().includes('待審核'), 'my submission pending status shown');
// 投稿表單欄位與 consent 門檻（不含姓名／公司／職歷等個資欄位）。
for (const id of ['sub-year', 'sub-round', 'sub-category', 'sub-question', 'sub-question-en', 'sub-consent']) {
  assert.ok(detailHtml().includes(`id="${id}"`), `submission field present: ${id}`);
}
assert.ok(!detailHtml().includes('姓名'), 'no personal-info field: name');
// Issue #42 (c)2：投稿分類以後端三值為準（general／school／followup），舊值不得出現；
// 字數上限對齊後端（題目 500 字）；後端回來的分類須正確顯示（非「其他」）。
const subCatSelect = detailHtml().match(/<select id="sub-category"[^>]*>([\s\S]*?)<\/select>/);
assert.ok(subCatSelect, 'sub-category select present');
for (const v of ['general', 'school', 'followup']) {
  assert.ok(subCatSelect[1].includes(`value="${v}"`), `category option present: ${v}`);
}
for (const v of ['motivation', 'research', 'career', 'other']) {
  assert.ok(!subCatSelect[1].includes(`value="${v}"`), `stale category option absent: ${v}`);
}
assert.ok(subCatSelect[1].includes('一般'), 'general label shown');
assert.ok(subCatSelect[1].includes('學校相關'), 'school label shown');
assert.ok(subCatSelect[1].includes('追問'), 'followup label shown');
assert.ok(/id="sub-question"[^>]*maxlength="500"/.test(detailHtml()), 'sub-question 500 char limit');
assert.ok(/id="sub-question-en"[^>]*maxlength="500"/.test(detailHtml()), 'sub-question-en 500 char limit');
assert.ok(detailHtml().includes('2025 · 第1回 · 學校相關'), 'community submission category school shown');
assert.ok(detailHtml().includes('2025 · 第1回 · 一般 · 待審核'), 'my submission category general shown (not 其他)');
const subPosts = () => postCalls.filter((c) => c.url.includes('/api/prep/interview/submissions'));
documentStub.getElementById('sub-year').value = '2025';
documentStub.getElementById('sub-round').value = '第1回';
documentStub.getElementById('sub-category').value = 'school';
documentStub.getElementById('sub-question').value = '投稿題目測試';
documentStub.getElementById('sub-question-en').value = 'Submission question test';
clickOn('prep-detail', { '[data-sub-action]': fakeEl({ 'data-sub-action': 'submit' }) });
assert.equal(subPosts().length, 0, 'no POST without CC BY-NC consent');
assert.ok(els['sub-msg'].textContent.includes('送出前請先勾選同意'), 'consent-required message shown');
documentStub.getElementById('sub-consent').checked = true;
clickOn('prep-detail', { '[data-sub-action]': fakeEl({ 'data-sub-action': 'submit' }) });
await new Promise((r) => setTimeout(r, 50));
assert.equal(subPosts().length, 1, 'one submission POST issued');
assert.deepEqual(subPosts()[0].body, { schoolId: 'kyushu-qbs', year: 2025, round: '第1回', category: 'school', question: '投稿題目測試', questionEn: 'Submission question test', consent: true }, 'submission POST body');
assert.ok(detailHtml().includes('投稿待審核中'), 'submission pending message shown');
assert.ok(detailHtml().includes('投稿題目測試'), 'new submission appears in my submissions');
// Issue #42 (c)2：followup 是後端合法值（舊前端無此選項、一送必 400），須正常送出。
documentStub.getElementById('sub-year').value = '2025';
documentStub.getElementById('sub-round').value = '第1回';
documentStub.getElementById('sub-category').value = 'followup';
documentStub.getElementById('sub-question').value = '追問投稿題測試';
documentStub.getElementById('sub-question-en').value = '';
documentStub.getElementById('sub-consent').checked = true;
clickOn('prep-detail', { '[data-sub-action]': fakeEl({ 'data-sub-action': 'submit' }) });
await new Promise((r) => setTimeout(r, 50));
assert.equal(subPosts().length, 2, 'second submission POST issued');
assert.equal(subPosts()[1].body.category, 'followup', 'followup category posts without 400');
assert.ok(detailHtml().includes('追問投稿題測試'), 'followup submission appears in my submissions');
// Issue #42 (c)3：投稿超字 400——顯示提示、保留已填表單、按鈕恢復可用（不重繪清空）。
const subBtn = { disabled: false, textContent: '送出審核', getAttribute: (n) => (n === 'data-sub-action' ? 'submit' : null) };
documentStub.getElementById('sub-year').value = '2025';
documentStub.getElementById('sub-round').value = '第1回';
documentStub.getElementById('sub-category').value = 'general';
documentStub.getElementById('sub-question').value = '超'.repeat(501);
documentStub.getElementById('sub-question-en').value = '';
documentStub.getElementById('sub-consent').checked = true;
clickOn('prep-detail', { '[data-sub-action]': subBtn });
await new Promise((r) => setTimeout(r, 50));
assert.equal(subPosts().length, 3, 'overlong submission POST issued');
assert.ok(els['sub-msg'].textContent.includes('超過 500 字'), 'question-too-long message shown');
assert.equal(documentStub.getElementById('sub-question').value.length, 501, 'overlong question text kept after 400');
assert.equal(subBtn.disabled, false, 'submit button re-enabled after 400');
assert.equal(subBtn.textContent, '送出審核', 'submit button label restored after 400');
// Issue #42 (c)6：投稿 401——按鈕恢復可用。
const subBtn401 = { disabled: false, textContent: '送出審核', getAttribute: (n) => (n === 'data-sub-action' ? 'submit' : null) };
documentStub.getElementById('sub-question').value = 'TRIGGER_401';
clickOn('prep-detail', { '[data-sub-action]': subBtn401 });
await new Promise((r) => setTimeout(r, 50));
assert.equal(subPosts().length, 4, '401 submission POST issued');
assert.ok(els['sub-msg'].textContent.includes('登入後即可分享'), 'submission 401 login message shown');
assert.equal(subBtn401.disabled, false, 'submit button re-enabled after 401');
assert.equal(subBtn401.textContent, '送出審核', 'submit button label restored after 401');
// Issue #125：字數提示／即時計數（mock 主題、投稿題目／英文題目）。
assert.ok(detailHtml().includes('id="mock-topic-count"'), 'mock topic count element present');
assert.ok(detailHtml().includes('上限 500 字'), 'mock topic limit hint shown');
assert.ok(detailHtml().includes('0 / 500 字'), 'mock topic initial count shown');
assert.ok(detailHtml().includes('id="sub-question-count"'), 'sub question count element present');
assert.ok(detailHtml().includes('id="sub-question-en-count"'), 'sub question-en count element present');
assert.ok(detailHtml().includes('內容經人工審核後公開，請勿填個人資料／廣告／程式碼'), 'sub review/PII hint shown');
assert.ok(detailHtml().includes('aria-live="polite"'), 'char count aria-live present');
// 投稿計數：達上限紅字（已達…），超過上限文案區分（已超過…）。
documentStub.getElementById('sub-question').value = '題'.repeat(500);
inputOn('sub-question');
assert.equal(els['sub-question-count'].textContent, '500 / 500 字');
assert.ok(els['sub-question-count'].className.includes('prep-char-over'), 'sub count red at limit');
assert.ok(els['sub-question-count-warn'].textContent.includes('已達 500 字上限'), 'sub at-limit warning shown');
documentStub.getElementById('sub-question').value = '題'.repeat(501);
inputOn('sub-question');
assert.ok(els['sub-question-count-warn'].textContent.includes('已超過 500 字上限'), 'sub over-limit warning shown');
// 投稿每日上限 429：紅字提示、表單保留、按鈕恢復。
const subBtn429 = { disabled: false, textContent: '送出審核', getAttribute: (n) => (n === 'data-sub-action' ? 'submit' : null) };
documentStub.getElementById('sub-question').value = 'TRIGGER_DAILY_LIMIT';
documentStub.getElementById('sub-question-en').value = '';
documentStub.getElementById('sub-consent').checked = true;
clickOn('prep-detail', { '[data-sub-action]': subBtn429 });
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['sub-msg'].textContent.includes('每日上限 10 篇'), 'submission daily-limit message shown');
assert.equal(documentStub.getElementById('sub-question').value, 'TRIGGER_DAILY_LIMIT', 'form kept after submission 429');
assert.equal(subBtn429.disabled, false, 'submit button re-enabled after 429');
assert.equal(subBtn429.textContent, '送出審核', 'submit button label restored after 429');
// mock 主題計數：450 警示色、500 已達紅字、501 已超過紅字。
documentStub.getElementById('mock-topic').value = '主'.repeat(450);
inputOn('mock-topic');
assert.equal(els['mock-topic-count'].textContent, '450 / 500 字');
assert.ok(els['mock-topic-count'].className.includes('prep-char-warn-state'), 'mock topic warn color at 450');
documentStub.getElementById('mock-topic').value = '主'.repeat(500);
inputOn('mock-topic');
assert.ok(els['mock-topic-count'].className.includes('prep-char-over'), 'mock topic red at 500');
assert.ok(els['mock-topic-count-warn'].textContent.includes('已達 500 字上限，超出部分不會送出'), 'mock topic at-limit warning');
documentStub.getElementById('mock-topic').value = '主'.repeat(501);
inputOn('mock-topic');
assert.ok(els['mock-topic-count-warn'].textContent.includes('已超過 500 字上限'), 'mock topic over-limit warning');
// topic_too_long：後端 400 紅字含 500 上限、主題保留、按鈕恢復（不靜默截斷）。
const startBtnLong = { disabled: false, textContent: '開始模擬口試', getAttribute: (n) => (n === 'data-mock-action' ? 'start' : null) };
clickOn('prep-detail', { '[data-mock-action]': startBtnLong });
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['mock-msg'].textContent.includes('研究主題超過 500 字'), 'topic-too-long message shown');
assert.equal(documentStub.getElementById('mock-topic').value.length, 501, 'overlong topic kept after 400');
assert.equal(startBtnLong.disabled, false, 'start button re-enabled after topic_too_long');
assert.equal(startBtnLong.textContent, '開始模擬口試', 'start button label restored after topic_too_long');

// 模擬口試：開始 → 回答 → 回饋 → 第 2 輪
documentStub.getElementById('mock-topic').value = '供應鏈風險管理';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'start' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('模擬提問：請自我介紹。'), 'mock first question shown');
assert.ok(detailHtml().includes('第 1／6 輪'), 'round indicator 1/6 shown');
assert.ok(detailHtml().includes('id="mock-answer"'), 'mock answer box present');
// Issue #42 (c)3：回答字數上限對齊後端（1000 字）。
assert.ok(/id="mock-answer"[^>]*maxlength="1000"/.test(detailHtml()), 'mock answer 1000 char limit');
// 語音按鈕：無瀏覽器環境不支援 Web Speech API，應隱藏而不報錯。
assert.ok(detailHtml().includes('data-mock-action="voice"'), 'voice button rendered');
assert.ok(/data-mock-action="voice"[^>]*hidden/.test(detailHtml()), 'voice button hidden when SpeechRecognition unsupported');
assert.ok(/data-mock-action="speak"[^>]*hidden/.test(detailHtml()), 'speak button hidden when speechSynthesis unsupported');
assert.ok(detailHtml().includes('今日剩餘 0 場'), 'quota updated after start');
// Issue #125：回答框提示（上限＋無關指令忽略）與計數；900 警示、1000 已達、1001 已超過。
assert.ok(detailHtml().includes('id="mock-answer-count"'), 'mock answer count element present');
assert.ok(detailHtml().includes('每輪回答上限 1,000 字'), 'mock answer limit hint shown');
assert.ok(detailHtml().includes('與面試無關的指令將被忽略'), 'mock answer instruction-boundary hint shown');
assert.ok(detailHtml().includes('0 / 1,000 字'), 'mock answer initial count shown');
documentStub.getElementById('mock-answer').value = '答'.repeat(900);
inputOn('mock-answer');
assert.equal(els['mock-answer-count'].textContent, '900 / 1,000 字');
assert.ok(els['mock-answer-count'].className.includes('prep-char-warn-state'), 'mock answer warn color at 900');
documentStub.getElementById('mock-answer').value = '答'.repeat(1000);
inputOn('mock-answer');
assert.ok(els['mock-answer-count'].className.includes('prep-char-over'), 'mock answer red at 1000');
assert.ok(els['mock-answer-count-warn'].textContent.includes('已達 1,000 字上限，超出部分不會送出'), 'mock answer at-limit warning');
documentStub.getElementById('mock-answer').value = '答'.repeat(1001);
inputOn('mock-answer');
assert.ok(els['mock-answer-count-warn'].textContent.includes('已超過 1,000 字上限'), 'mock answer over-limit warning');
// Issue #125：語音寫入（JS 設 value，不觸發 input）後計數主動同步，超限紅字。
documentStub.getElementById('mock-answer').value = '';
sandbox.window.SpeechRecognition = class {
  start() {
    this.onresult({ results: [[{ transcript: '語'.repeat(1001) }]] });
    this.onend();
  }
};
const voiceBtn = { disabled: false, textContent: '語音回答', getAttribute: (n) => (n === 'data-mock-action' ? 'voice' : null) };
clickOn('prep-detail', { '[data-mock-action]': voiceBtn });
assert.equal(documentStub.getElementById('mock-answer').value.length, 1001, 'voice transcript written');
assert.equal(els['mock-answer-count'].textContent, '1001 / 1,000 字', 'voice input count synced');
assert.ok(els['mock-answer-count-warn'].textContent.includes('已超過 1,000 字上限'), 'voice over-limit warning shown');
delete sandbox.window.SpeechRecognition;
const mockPosts = () => postCalls.filter((c) => c.url.includes('/api/prep/interview/mock'));
assert.equal(mockPosts().length, 2, 'mock start POST issued (incl. #125 topic_too_long attempt)');
assert.deepEqual(mockPosts()[1].body, { action: 'start', schoolId: 'kyushu-qbs', researchTopic: '供應鏈風險管理' }, 'mock start POST body');
// 空回答不送出
documentStub.getElementById('mock-answer').value = '   ';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'send' }) });
assert.equal(mockPosts().length, 2, 'no POST for empty answer');
assert.ok(els['mock-msg'].textContent.includes('請先輸入你的回答'), 'empty answer message shown');
documentStub.getElementById('mock-answer').value = '我的回答測試';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'send' }) });
await new Promise((r) => setTimeout(r, 50));
assert.equal(mockPosts().length, 3, 'mock answer POST issued');
assert.deepEqual(mockPosts()[2].body, { action: 'answer', sessionId: 'mock-1', answer: '我的回答測試', emailReport: true }, 'mock answer POST body（#103 預設勾選寄信）');
assert.ok(detailHtml().includes('回饋：回答具體。'), 'round feedback shown');
assert.ok(detailHtml().includes('模擬提問二：你的研究計畫是？'), 'round 2 question shown');
assert.ok(detailHtml().includes('第 2／6 輪'), 'round indicator 2/6 shown');
// Issue #42 (c)3：回答超字 400——顯示提示、會話與已輸入文字保留、按鈕恢復可用。
const sendBtn = { disabled: false, textContent: '送出回答', getAttribute: (n) => (n === 'data-mock-action' ? 'send' : null) };
documentStub.getElementById('mock-answer').value = `TRIGGER_TOOLONG${'超'.repeat(1000)}`;
clickOn('prep-detail', { '[data-mock-action]': sendBtn });
await new Promise((r) => setTimeout(r, 50));
assert.equal(mockPosts().length, 4, 'overlong mock answer POST issued');
assert.ok(els['mock-msg'].textContent.includes('超過 1000 字'), 'answer-too-long message shown');
assert.ok(detailHtml().includes('模擬提問二：你的研究計畫是？'), 'session kept after answer_too_long');
assert.ok(documentStub.getElementById('mock-answer').value.includes('TRIGGER_TOOLONG'), 'typed answer kept after answer_too_long');
assert.equal(sendBtn.disabled, false, 'send button re-enabled after answer_too_long');
assert.equal(sendBtn.textContent, '送出回答', 'send button label restored after answer_too_long');
// Issue #42 (c)6：回答 401——按鈕恢復可用、會話保留。
const sendBtn401 = { disabled: false, textContent: '送出回答', getAttribute: (n) => (n === 'data-mock-action' ? 'send' : null) };
documentStub.getElementById('mock-answer').value = 'TRIGGER_401';
clickOn('prep-detail', { '[data-mock-action]': sendBtn401 });
await new Promise((r) => setTimeout(r, 50));
assert.equal(mockPosts().length, 5, '401 mock answer POST issued');
assert.ok(els['mock-msg'].textContent.includes('登入已過期'), 'mock answer 401 session-expired message shown');
assert.equal(sendBtn401.disabled, false, 'send button re-enabled after 401');
assert.equal(sendBtn401.textContent, '送出回答', 'send button label restored after 401');
assert.ok(detailHtml().includes('模擬提問二：你的研究計畫是？'), 'session kept after mock 401');
// Issue #42 尾巴：回答 500——不重繪，會話與已輸入文字保留、按鈕恢復可用。
const sendBtn500 = { disabled: false, textContent: '送出回答', getAttribute: (n) => (n === 'data-mock-action' ? 'send' : null) };
documentStub.getElementById('mock-answer').value = 'TRIGGER_500 我的回答';
clickOn('prep-detail', { '[data-mock-action]': sendBtn500 });
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['mock-msg'].textContent.includes('暫時無法使用'), 'mock 500 service-error message shown');
assert.ok(detailHtml().includes('模擬提問二：你的研究計畫是？'), 'session kept after mock 500');
assert.ok(documentStub.getElementById('mock-answer').value.includes('TRIGGER_500'), 'typed answer kept after mock 500');
assert.equal(sendBtn500.disabled, false, 'send button re-enabled after 500');
assert.equal(sendBtn500.textContent, '送出回答', 'send button label restored after 500');
// 第 6 輪結束顯示總結建議
documentStub.getElementById('mock-answer').value = '結束回答';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'send' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('模擬口試已完成。'), 'mock done shown');
assert.ok(detailHtml().includes('總結建議測試：多舉具體例子。'), 'mock summary shown');
assert.ok(detailHtml().includes('開始新的一場'), 'mock new-session button shown');
// Issue #42 尾巴：回答 404 session_not_found——會話清空、顯示失效提示、回到開始畫面。
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'new' }) });
documentStub.getElementById('mock-topic').value = '';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'start' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('模擬提問：請自我介紹。'), 'new session started before 404 test');
documentStub.getElementById('mock-answer').value = 'TRIGGER_404';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'send' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['mock-msg'].textContent.includes('已失效'), 'session_not_found invalid message shown');
assert.ok(!detailHtml().includes('模擬提問：請自我介紹。'), 'session cleared after session_not_found');
assert.ok(detailHtml().includes('開始模擬口試'), 'back to start UI after session_not_found');
// 429：額度用完顯示剩餘歸零與恢復說明
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'new' }) });
documentStub.getElementById('mock-topic').value = 'TRIGGER_429';
clickOn('prep-detail', { '[data-mock-action]': fakeEl({ 'data-mock-action': 'start' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('模擬口試額度已用完'), 'mock 429 limit message shown');
assert.ok(detailHtml().includes('今日剩餘 0 場'), 'quota zero after 429');
// Issue #42 (c)6：開始 401——按鈕恢復可用。
const startBtn401 = { disabled: false, textContent: '開始模擬口試', getAttribute: (n) => (n === 'data-mock-action' ? 'start' : null) };
documentStub.getElementById('mock-topic').value = 'TRIGGER_401';
clickOn('prep-detail', { '[data-mock-action]': startBtn401 });
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['mock-msg'].textContent.includes('登入已過期'), 'mock start 401 session-expired message shown');
assert.equal(startBtn401.disabled, false, 'start button re-enabled after 401');
assert.equal(startBtn401.textContent, '開始模擬口試', 'start button label restored after 401');

// ---- Issue #40：待辦清單三態切換＋PUT 持久化 ----
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'materials' }) });
assert.ok(detailHtml().includes(qbsEntry.materials[0].name), 'qbs first material shown');
assert.ok(detailHtml().includes('已完成 0/9'), 'qbs progress 0/9 before toggle');
const firstItem = qbsEntry.materials[0].itemId;
clickOn('prep-detail', { '.prep-status': fakeEl({ 'data-school': 'kyushu-qbs', 'data-item': firstItem, 'data-status': 'todo' }) });
await new Promise((r) => setTimeout(r, 50));
assert.ok(detailHtml().includes('進行中'), 'status cycled to doing');
assert.equal(putCalls.length, 1, 'one PUT issued');
assert.deepEqual(putCalls[0].body, { schoolId: 'kyushu-qbs', itemId: firstItem, status: 'doing' }, 'PUT body');
clickOn('prep-detail', { '.prep-status': fakeEl({ 'data-school': 'kyushu-qbs', 'data-item': firstItem, 'data-status': 'doing' }) });
await new Promise((r) => setTimeout(r, 50));
assert.equal(putCalls.length, 2, 'second PUT issued');
assert.deepEqual(putCalls[1].body, { schoolId: 'kyushu-qbs', itemId: firstItem, status: 'done' }, 'PUT body 2');
assert.ok(detailHtml().includes('已完成 1/9'), 'qbs progress 1/9 after done');
assert.ok(els['prep-overview'].innerHTML.includes(`1/${totalMaterials}`), `overview materials 1/${totalMaterials}`);
assert.ok(tableHtml().includes('已完成 1/9'), 'table row progress updated');

// ---- Issue #75：課程講義分頁（published 校顯示代表性科目；缺資料校顯示整理中） ----
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'yamaguchi-mot' }) });
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'curriculum' }) });
assert.ok(detailHtml().includes('創新管理'), 'yamaguchi-mot curriculum course rendered');
assert.ok(detailHtml().includes('イノベーション・マネジメント'), 'yamaguchi-mot original JP course name rendered');
assert.ok(detailHtml().includes('必修'), 'yamaguchi-mot required category badge rendered');
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyushu-qbs' }) });
assert.ok(detailHtml().includes('組織マネジメント'), 'kyushu-qbs curriculum course rendered (batch 2)');
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyoto-gsm' }) });
assert.ok(detailHtml().includes('ミクロ経済'), 'kyoto-gsm curriculum course rendered (44/44 full coverage)');
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'fukui-gcm' }) });
assert.ok(detailHtml().includes('課程內容整理中'), 'school without curriculum shows pending fallback');

// ---- Issue #40：再點已選學校收起詳細內容 ----
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'fukui-gcm' }) });
assert.equal(detailHtml(), '', 'detail collapses on second click of selected row');

documentStub.getElementById('prof-match-topic').value = '供應鏈風險管理';
const click = listeners['prof-match-btn:click'][0];
assert.ok(click, 'match button listener wired');
click();
await new Promise((r) => setTimeout(r, 50));
const results = els['prof-match-results'].innerHTML;
assert.ok(results.includes('目代武史'), 'match result name');
assert.ok(results.includes('高度相關'), 'relevance label');
assert.ok(results.includes('從供應鏈切入'), 'angle shown');
assert.ok(results.includes('オープン&amp;クローズ戦略の有効性検証'), 'match paper shown (HTML-escaped)');
assert.ok(results.includes('山口研究'), 'second match result name');
assert.ok(results.includes('https://doi.org/10.1234/abc'), 'DOI link rendered for bare DOI');
assert.ok(results.includes('https://researchmap.jp/yamaguchi'), 'researchmap link rendered in match result');
assert.ok(results.includes('researchmap 個人頁'), 'researchmap label (zh)');
assert.ok(!results.includes('javascript:'), 'javascript: URL never rendered as href');
assert.ok(!results.includes('data:text/html'), 'data: URL never rendered as href');
assert.equal(els['prof-match-remaining'].textContent, '今日剩餘 4 次（每日 5 次）');
assert.equal(els['prof-match-remaining'].hidden, false);
assert.ok(fetchCalls.some((u) => u.includes('/api/prep/professors/match')), 'match POST issued');

// 免責聲明漂移防護（Issue #34 第 1 項）：單一來源 shared/professor_disclaimer.json。
// 建置頁 STR.disclaimer 與 Worker 匯出常數皆須與單一來源逐字一致（中／英頁皆驗），
// 兩兩比對同一來源即保證建置頁與 Worker 彼此一致。
assert.equal(PROFESSOR_DISCLAIMER_ZH, disclaimerDoc.zh, 'Worker PROFESSOR_DISCLAIMER_ZH matches single source');
assert.equal(PROFESSOR_DISCLAIMER_EN, disclaimerDoc.en, 'Worker PROFESSOR_DISCLAIMER_EN matches single source');
const zhM = /"disclaimer":\s*"((?:[^"\\]|\\.)*)"/.exec(prepJs);
assert.ok(zhM, 'STR.disclaimer present in zh-tw built page');
assert.equal(JSON.parse(`"${zhM[1]}"`), disclaimerDoc.zh, 'zh page disclaimer matches single source');
const enHtml = fs.readFileSync(path.join(ROOT, 'prep/index.html'), 'utf-8');
const enPrepJs = [...enHtml.matchAll(/<script>\r?\n([\s\S]*?)<\/script>/g)].map((m) => m[1]).find((s) => s.includes('FACULTY_URL'));
assert.ok(enPrepJs, 'PREP_JS found in prep/index.html');
const enM = /"disclaimer":\s*"((?:[^"\\]|\\.)*)"/.exec(enPrepJs);
assert.ok(enM, 'STR.disclaimer present in EN built page');
assert.equal(JSON.parse(`"${enM[1]}"`), disclaimerDoc.en, 'EN page disclaimer matches single source');
// ---- Issue #76：履歷／經歷匯入 → AI 研究主題方向 ----
// 靜態區塊：隱私提醒（不填個資、瀏覽器端抽字、不儲存）、檔案欄位、字數上限、免責。
assert.ok(html.includes('id="research-file"'), 'research file input present');
assert.ok(html.includes('accept=".pdf,.txt,application/pdf,text/plain"'), 'research file accept pdf/txt');
assert.ok(html.includes('請勿填寫姓名'), 'no-PII reminder present (zh)');
assert.ok(html.includes('檔案僅在你的瀏覽器內讀取'), 'browser-side extraction notice (zh)');
assert.ok(/id="research-resume"[^>]*maxlength="5000"/.test(html), 'research resume 5000 char limit');
assert.ok(html.includes('AI 產生的研究方向僅供構思參考'), 'research disclaimer present (zh)');
assert.ok(enHtml.includes('Do not include personal information'), 'no-PII reminder present (en)');
assert.ok(enHtml.includes('brainstorming only'), 'research disclaimer present (en)');
assert.ok(prepJs.includes('pdf.min.js'), 'pdf.js loaded for browser-side PDF extraction');
assert.ok(els['research-school'].innerHTML.includes('value="kyushu-qbs"'), 'research school select filled with all schools');
const researchPosts = () => postCalls.filter((c) => c.url.includes('/api/prep/research-topics'));
// TXT 上傳：瀏覽器端抽字進可編輯預覽，抽字本身不發 POST（檔案不上傳）。
documentStub.getElementById('research-file').files = [{
  name: 'resume.txt', type: 'text/plain', size: 200,
  text: async () => '抽取測試經歷文字，負責供應鏈管理與產能規劃。'.repeat(3),
}];
const fileChange = listeners['research-file:change'][0];
assert.ok(fileChange, 'research file change listener wired');
fileChange();
await new Promise((r) => setTimeout(r, 50));
assert.ok(documentStub.getElementById('research-resume').value.includes('抽取測試經歷文字'), 'TXT extracted into editable preview');
assert.ok(els['research-msg'].textContent.includes('已抽取'), 'extraction notice shown');
assert.equal(researchPosts().length, 0, 'no POST on file extraction (file never uploaded)');
// 太短不送出。
documentStub.getElementById('research-resume').value = '太短';
const researchClick = listeners['research-btn:click'][0];
assert.ok(researchClick, 'research button listener wired');
researchClick();
await new Promise((r) => setTimeout(r, 50));
assert.equal(researchPosts().length, 0, 'no POST for too-short resume');
assert.ok(els['research-msg'].textContent.includes('至少輸入 20 字'), 'too-short message shown');
// 正常送出：結果含主題／教授／課程／追問／帶入按鈕與剩餘額度。
documentStub.getElementById('research-resume').value = '我在半導體設備廠擔任供應鏈管理師八年，負責原物料採購與產能規劃，曾主導供應商雙源化專案。';
documentStub.getElementById('research-school').value = 'kyushu-qbs';
documentStub.getElementById('research-keywords').value = '供應鏈、半導體';
researchClick();
await new Promise((r) => setTimeout(r, 50));
assert.equal(researchPosts().length, 1, 'one research-topics POST issued');
assert.equal(researchPosts()[0].body.schoolId, 'kyushu-qbs', 'research POST schoolId');
assert.equal(researchPosts()[0].body.locale, 'zh-Hant', 'research POST locale');
assert.ok(!('file' in researchPosts()[0].body), 'research POST carries text only, no file');
const researchHtml = els['research-results'].innerHTML;
assert.ok(researchHtml.includes('半導體供應鏈韌性研究'), 'research topic title shown');
assert.ok(researchHtml.includes('目代武史'), 'research professor shown');
assert.ok(researchHtml.includes('營運管理'), 'research course shown');
assert.ok(researchHtml.includes('雙源化最大的阻力是什麼？'), 'interview follow-up shown');
assert.ok(researchHtml.includes('帶入模擬口試練習'), 'bring-to-mock button shown');
assert.equal(els['research-remaining'].textContent, '今日剩餘 2 次 · 本月剩餘 9 次（每日 3 次、每月 10 次）');
// 一鍵帶入模擬口試：切到該校面試分頁，mock-topic 預填主題。
clickOn('research-results', { '[data-research-mock]': fakeEl({ 'data-research-mock': '0' }) });
assert.ok(detailHtml().includes('id="mock-topic"'), 'mock topic field rendered after bring-to-mock');
assert.ok(detailHtml().includes('半導體供應鏈韌性研究'), 'topic carried into mock interview field');
assert.ok(documentStub.getElementById('mock-topic').value.includes('半導體供應鏈韌性研究'), 'mock-topic value set');
// Issue #125：自動帶入後計數同步（JS 寫 value 不觸發 input）。
assert.equal(
  els['mock-topic-count'].textContent,
  `${documentStub.getElementById('mock-topic').value.length} / 500 字`,
  'bring-to-mock count synced',
);
assert.ok(els['research-msg'].textContent.includes('已帶入'), 'brought message shown');
// 429：額度訊息＋剩餘歸零。
documentStub.getElementById('research-keywords').value = 'TRIGGER_429';
researchClick();
await new Promise((r) => setTimeout(r, 50));
assert.ok(els['research-msg'].textContent.includes('額度已用完'), 'research 429 limit message shown');
assert.ok(els['research-remaining'].textContent.includes('今日剩餘 0 次'), 'research quota zero after 429');

// Issue #103：我的 AI 報告列表已載入渲染；mock 開始表單含預設勾選寄信 checkbox。
assert.ok(fetchCalls.some((u) => u.includes('/api/prep/reports')), 'reports list fetched');
// Issue #159：報告清單 fetch 必須 no-store，完成 AI 功能後重抓不可拿到快取舊清單。
assert.ok(fetchOpts.some((c) => c.url.endsWith('/api/prep/reports') && c.opts.cache === 'no-store'), 'reports list fetch uses cache no-store');
assert.ok(els['prep-reports-list'].innerHTML.includes('模擬口試'), 'report type label shown');
assert.ok(els['prep-reports-list'].innerHTML.includes('data-report-view="report-1"'), 'report view button shown');
assert.ok(els['prep-reports-list'].innerHTML.includes('data-report-delete="report-1"'), 'report delete button shown');


// ---- Issue #130：行事曆倒推節點＋寄送指南 ----
const cal = sandbox.__prepCalendar;
assert.ok(cal, 'calendar helpers exposed');
// 同梯次線上 1/4 + 正本必着 1/8：準備節點只算一次，寄送節點對必着日。
const kyushu = schoolsDoc.schools.find((x) => x.id === 'kyushu-qbs');
const kn = cal.buildCalendarNodes(kyushu);
const byType = (nodes, t) => nodes.filter((n) => n.type === t);
assert.equal(byType(kn, 'recommendInvite').length, 1, 'same-round invite deduped');
assert.equal(byType(kn, 'recommendInvite')[0].date, '2026-12-05', 'invite = base 2027-01-04 -30d');
assert.equal(byType(kn, 'recommendRemind')[0].date, '2026-12-21', 'remind -14d');
assert.equal(byType(kn, 'transcript')[0].date, '2026-12-14', 'transcript -21d');
assert.equal(byType(kn, 'draft')[0].date, '2026-12-14', 'draft -21d');
assert.equal(byType(kn, 'shipSafe')[0].date, '2027-01-01', 'shipSafe = must-arrive 2027-01-08 -7d');
assert.equal(byType(kn, 'docCheck')[0].date, '2026-12-29', 'docCheck = shipSafe -3d');
assert.equal(byType(kn, 'uploadCheck')[0].date, '2027-01-02', 'uploadCheck = online -2d');
assert.equal(byType(kn, 'applicationStart')[0].date, '2026-12-21', 'application start from data');
assert.equal(byType(kn, 'deadline').map((n) => n.kind).join(','), 'application,documents-arrive', 'deadline kinds distinguished');
// 純線上截止：無寄送節點，有上傳檢查。
const onlineOnly = cal.buildCalendarNodes({ id: 'x', deadlineDates: ['2027-02-16'] });
assert.equal(byType(onlineOnly, 'shipSafe').length, 0, 'online-only has no ship node');
assert.equal(byType(onlineOnly, 'uploadCheck')[0].date, '2027-02-14', 'online upload check -2d');
// 國外必着 kind + 非法 kind 視為申請截止。
assert.equal(cal.deadlineKindOf({ deadlineKinds: { '2027-01-18': 'overseas-arrive' } }, '2027-01-18'), 'overseas-arrive');
assert.equal(cal.deadlineKindOf({ deadlineKinds: { '2027-01-18': 'bogus' } }, '2027-01-18'), 'application');
assert.equal(cal.addDaysYmd('2027-03-01', -7), '2027-02-22', 'addDays across month');
// Issue #143 渲染：預設月曆格（todayJst stub = 2026-12-11）＋工具列＋圖例＋當日清單。
let timelineHtml = els['prep-timeline'].innerHTML;
assert.ok(timelineHtml.includes('prep-cal-grid'), 'month grid rendered by default');
assert.ok(timelineHtml.includes('data-cal-view="month"') && timelineHtml.includes('data-cal-view="week"')
  && timelineHtml.includes('data-cal-view="list"'), 'month/week/list switcher');
assert.ok(timelineHtml.includes('prep-cal-legend'), 'school legend filter rendered');
assert.ok(timelineHtml.includes('data-cal-event="kyushu-qbs|'), 'event chips with keys');
assert.ok(timelineHtml.includes('2026-12-11 的節點'), 'selected day list (mobile C)');
const calUi = sandbox.__prepCalendarUi;
assert.ok(calUi, 'calendar UI helpers exposed');
assert.equal(calUi.monthGridDates('2026-12-11').length, 42, 'month grid 42 cells');
assert.equal(calUi.monthGridDates('2026-12-11')[0], '2026-11-30', 'month grid starts Monday');
assert.equal(calUi.weekDates('2026-12-11').join(','), '2026-12-07,2026-12-08,2026-12-09,2026-12-10,2026-12-11,2026-12-12,2026-12-13', 'week Mon-Sun');
assert.equal(calUi.schoolColorIndex('kyushu-qbs'), calUi.schoolColorIndex('kyushu-qbs'), 'school color stable by id');
assert.equal(Object.keys(calUi.icons).length, 10, '10 node type icons');
// 週視圖切換。
clickOn('prep-timeline', { '[data-cal-view]': fakeEl({ 'data-cal-view': 'week' }) });
assert.ok(els['prep-timeline'].innerHTML.includes('prep-cal-week'), 'week view rendered');
// 事件詳情抽屜＋另開新分頁連結。
const shipKey = 'kyushu-qbs|shipSafe|2027-01-01|2027-01-08|';
clickOn('prep-timeline', { '[data-cal-event]': fakeEl({ 'data-cal-event': shipKey }) });
timelineHtml = els['prep-timeline'].innerHTML;
assert.ok(timelineHtml.includes('prep-cal-drawer'), 'event detail drawer');
assert.ok(timelineHtml.includes('寄出保險日'), 'ship-safe node in drawer');
assert.ok(timelineHtml.includes('?event=' + encodeURIComponent(shipKey)), 'open-in-new-tab event link');
assert.ok(timelineHtml.includes('#prep-shipping-guide'), 'shipping guide anchor from ship node');
// 清單視圖：未來優先、已過分組收合、節點連結齊全。
clickOn('prep-timeline', { '[data-cal-view]': fakeEl({ 'data-cal-view': 'list' }) });
timelineHtml = els['prep-timeline'].innerHTML;
assert.ok(timelineHtml.includes('正本必着'), 'documents-arrive label rendered');
assert.ok(timelineHtml.includes('申請截止（線上）'), 'application kind label rendered');
assert.ok(timelineHtml.includes('已過節點（'), 'past nodes grouped in details');
assert.ok(timelineHtml.indexOf('已過節點（') > timelineHtml.indexOf('寄出保險日'), 'upcoming before past group');
assert.ok(timelineHtml.includes('/zh-tw/programs/kyushu-qbs/'), 'school page link');
assert.ok(timelineHtml.includes('招生簡章 PDF'), 'guideline PDF link');
assert.ok(timelineHtml.includes('data-cal-school="kyushu-qbs"'), 'prep checklist anchor link');
// 空狀態：無截止日學校不產生假節點。
assert.equal(cal.buildCalendarNodes({ id: 'y', deadlineDates: [] }).length, 0, 'no deadlines -> no fake nodes');
// 寄送指南靜態區塊在 dashboard 外（未登入也可見）：查產出 HTML 本體。
assert.ok(html.includes('id="prep-shipping-guide"'), 'shipping guide section present');
assert.ok(html.indexOf('id="prep-shipping-guide"') > html.indexOf('id="prep-wrap"'), 'shipping guide outside prep-wrap/dashboard');
assert.ok(html.includes('依招生簡章確認'), 'address confirm-from-guidelines wording');
assert.ok(html.includes('EMS（中華郵政國際快捷）') && html.includes('DHL Express') && html.includes('FedEx') && html.includes('順豐速運（台灣）'), 'courier rows present');
assert.ok(html.includes('查證日 2026-12-28'), 'courier checked date shown');
const enPrepHtml130 = fs.readFileSync(path.join(ROOT, "prep/index.html"), "utf-8");
assert.ok(enPrepHtml130.includes("Shipping guide") && enPrepHtml130.includes('safe ship-by date'), 'en shipping guide + calendar labels');

// Issue #141：documentPolicies 三情境（期限/明文不限/未明文）＋行事曆效期窗。
const pol = prepDoc.documentPolicies || {};
assert.equal(Object.keys(pol).length, 44, 'documentPolicies all 44 schools (#141 pilot 24 + #152 rest 20)');
assert.equal(pol['nagano-si'].sealed, 'required', 'nagano sealed required');
assert.equal(pol['nagano-si'].transcriptValidityMonths, 3, 'nagano 3 months');
assert.equal(pol['kagawa-gsm'].sealed, 'required', 'kagawa transcript sealed');
assert.equal(pol['kwansei-iba-imc'].transcriptValidityMonths, 0, 'kwansei explicit no limit');
assert.equal(pol['shizenkan-mba'].transcriptValidityMonths, 12, 'shizenkan 12 months');
assert.equal(pol['tsukuba-mba'].sealed, 'not_required', 'tsukuba do not seal');
assert.equal(pol['isct-mot'].electronicAccepted, 'rejected', 'isct download/print rejected');
for (const s of schoolsDoc.schools) { assert.ok(pol[s.id], 'policy for ' + s.id); }
assert.equal(pol['chuo-cbs'].transcriptValidityMonths, 3, 'chuo 3 months');
assert.equal(pol['meiji-mbs'].transcriptValidityMonths, 0, 'meiji explicit no limit');
assert.equal(pol['keio-kbs'].transcriptValidityMonths, null, 'keio unspecified null');
assert.equal(pol['keio-kbs'].electronicAccepted, 'rejected', 'keio electronic rejected');
assert.equal(pol['yamaguchi-mot'].sealed, 'required', 'yamaguchi sealed required');
assert.equal(pol['kobe-mba'].sealed, 'not_required', 'kobe do not seal');
for (const v of Object.values(pol)) { assert.ok(v.sourceUrl && v.checkedAt, 'policy source+checkedAt'); }
for (const v of Object.values(pol)) {
  assert.ok(['original','original_after_upload','unspecified'].includes(v.originalRequirement), 'originalRequirement enum');
  assert.ok(['required','not_required','unspecified'].includes(v.sealed), 'sealed enum');
  assert.ok(['accepted','rejected','unspecified'].includes(v.electronicAccepted), 'electronicAccepted enum');
  assert.ok(v.sourceUrl.startsWith('http'), 'policy sourceUrl http');
}
assert.ok(pol['isct-mot'] && pol['waseda-imba'] && pol['tuat-mot'], 'no-materials schools have policies (#152)');
assert.ok(html.includes('docPolicyHtml'), 'policy box renderer present for no-materials branch');
const calPol = (policy) => byType(cal.buildCalendarNodes({ id: 'x', deadlineDates: ['2027-04-01'] }, policy), 'transcript')[0];
assert.ok(calPol({ transcriptValidityMonths: 3, graduationCertValidityMonths: 3 }).note.includes('2027-01-01'), 'window start base-3mo');
assert.ok(calPol({ transcriptValidityMonths: 0, graduationCertValidityMonths: 0 }).note.includes('明文不限'), 'no-limit note');
assert.ok(calPol({ transcriptValidityMonths: null, graduationCertValidityMonths: null }).note.includes('官方未明文'), 'unspecified note');
assert.ok(html.includes('嚴封例外但書') && html.includes('山口 MOT'), 'shipping sealed exception zh');
assert.ok(enPrepHtml130.includes('Sealing exception'), 'shipping sealed exception en');

console.log(`PREP_FRONTEND_SMOKE_OK: table_rows=${schoolsDoc.schools.length}, pending_rows=${pendingCount}, put_calls=${putCalls.length}, post_calls=${postCalls.length}, results=${results.length} bytes`);
