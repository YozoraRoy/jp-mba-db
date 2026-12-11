#!/usr/bin/env node
/**
 * test_prep_frontend.mjs — Issue #24 Phase 2 /prep/ 前端 smoke 測試。
 *
 * 以 stub DOM（無瀏覽器）在 Node 執行 build 產出的 zh-tw/prep/index.html 內
 * 的 PREP_JS，驗證：
 * - 教授區：研究型教員列出代表作品＋「CiNii 收錄作品」標示；實務家只顯示
 *   經歷／專長，其 CiNii 作品不被列為論文；固定免責聲明與資料基準日皆出現。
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

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const html = fs.readFileSync(path.join(ROOT, 'zh-tw/prep/index.html'), 'utf-8');
const scripts = [...html.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const prepJs = scripts.find((s) => s.includes('FACULTY_URL'));
assert.ok(prepJs, 'PREP_JS found in zh-tw/prep/index.html');

const schoolsDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/schools.json'), 'utf-8'));
const facultyDoc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/faculty_papers.json'), 'utf-8'));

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
async function fetchStub(url) {
  fetchCalls.push(String(url));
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
      disclaimer: '教員名單與研究方向依資料基準日整理，報名前請務必確認該教授當年度是否招收指導生（留意退官／異動）。',
    });
  }
  if (String(url).includes('/data/schools.json')) return ok(schoolsDoc);
  if (String(url).includes('/data/prep.json')) return ok({ version: 1, schools: [] });
  if (String(url).includes('/data/faculty_papers.json')) return ok(facultyDoc);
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

const cards = els['prep-cards'].innerHTML;
assert.ok(cards.includes('加藤晃'), 'research faculty shown');
assert.ok(cards.includes('CiNii 收錄作品'), 'cinii badge shown');
assert.ok(cards.includes('サステナブルファイナンス'), 'research paper title shown');
const fujino = facultyDoc.schools.flatMap((s) => s.faculty).find((f) => f.nameJa === '藤野英人');
assert.ok(fujino.practitioner, 'fixture: Fujino is practitioner');
assert.ok(cards.includes('藤野英人'), 'practitioner name shown');
assert.ok(!cards.includes(fujino.papers[0].title), `practitioner paper title NOT shown as paper: ${fujino.papers[0].title}`);
assert.ok(cards.includes('教員名單與研究方向依資料基準日整理'), 'disclaimer in cards');
assert.ok(cards.includes('教授一覽'), 'professor section title');
assert.ok(cards.includes(`教員資料基準日 ${facultyDoc.dataAsOf}`), 'dataAsOf shown');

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

// 免責聲明漂移防護：建置頁 STR.disclaimer 須與 Worker core.js 雙語常數逐字一致
// （兩處硬編碼的結構性共用因靜態建置期／Worker 執行期分離而延期，見 PR #33 修復說明）。
const coreJs = fs.readFileSync(path.join(ROOT, 'worker/src/core.js'), 'utf-8');
const zhDisc = /PROFESSOR_DISCLAIMER_ZH = '([^']+)'/.exec(coreJs)[1];
const enDisc = /PROFESSOR_DISCLAIMER_EN = '([^']+)'/.exec(coreJs)[1];
const zhM = /"disclaimer":\s*"((?:[^"\\]|\\.)*)"/.exec(prepJs);
assert.ok(zhM, 'STR.disclaimer present in zh-tw built page');
assert.equal(JSON.parse(`"${zhM[1]}"`), zhDisc, 'zh page disclaimer matches Worker PROFESSOR_DISCLAIMER_ZH');
const enHtml = fs.readFileSync(path.join(ROOT, 'prep/index.html'), 'utf-8');
const enPrepJs = [...enHtml.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map((m) => m[1]).find((s) => s.includes('FACULTY_URL'));
assert.ok(enPrepJs, 'PREP_JS found in prep/index.html');
const enM = /"disclaimer":\s*"((?:[^"\\]|\\.)*)"/.exec(enPrepJs);
assert.ok(enM, 'STR.disclaimer present in EN built page');
assert.equal(JSON.parse(`"${enM[1]}"`), enDisc, 'EN page disclaimer matches Worker PROFESSOR_DISCLAIMER_EN');
console.log(`PREP_FRONTEND_SMOKE_OK: cards=${cards.length} bytes, results=${results.length} bytes`);
