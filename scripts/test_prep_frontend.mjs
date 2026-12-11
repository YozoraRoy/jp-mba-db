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
const putCalls = [];
async function fetchStub(url, opts = {}) {
  fetchCalls.push(String(url));
  if (opts.method === 'PUT') putCalls.push({ url: String(url), body: JSON.parse(opts.body) });
  const ok = (data) => ({ ok: true, status: 200, json: async () => data });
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
  if (String(url).includes('/api/prep/progress')) return ok({ todayJst: '2026-12-11', items: [] });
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
assert.ok(tableHtml().includes('剩 24 天') || tableHtml().includes('2027-01-04'), 'countdown shown in table');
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

// ---- Issue #40：點總表列切換學校（tus-mot：無材料、無題目）----
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'tus-mot' }) });
assert.ok(detailHtml().includes('東京理科大學'), 'detail switched to tus-mot');
assert.ok(detailHtml().includes(pendingZh), 'tus-mot materials tab shows pending');
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'topics' }) });
assert.ok(detailHtml().includes('此篩選條件下尚無題目。'), 'tus-mot topics tab shows no-topics');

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
// tus-mot：interview.json 無該校條目 → 通用題
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'tus-mot' }) });
clickOn('prep-detail', { '[data-tab]': fakeEl({ 'data-tab': 'interview' }) });
assert.ok(detailHtml().includes('通用面試題目'), 'no-entry school shows generic questions heading');
assert.ok(detailHtml().includes(interviewDoc.genericQuestions[0].followUps[0]), 'generic interview follow-up shown');
// 後續待辦清單段落以 kyushu-qbs 為對象：切回 kyushu-qbs
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyushu-qbs' }) });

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

// ---- Issue #40：再點已選學校收起詳細內容 ----
clickOn('prep-cards', { '[data-select-school]': fakeEl({ 'data-select-school': 'kyushu-qbs' }) });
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
console.log(`PREP_FRONTEND_SMOKE_OK: table_rows=${schoolsDoc.schools.length}, pending_rows=${pendingCount}, put_calls=${putCalls.length}, results=${results.length} bytes`);
