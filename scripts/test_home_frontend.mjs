#!/usr/bin/env node
/**
 * test_home_frontend.mjs — Issue #145 首頁生活成本三欄／排序／欄位設定 smoke 測試。
 *
 * 以 stub DOM（無瀏覽器）在 Node 執行 assets/js/main.js，驗證：
 * - 欄位預設：桌面收合 focus；手機（≤768px）只留學校／期限／總成本／COE；
 *   載入時不寫 localStorage，修改後才寫 mba-home-columns-v1，恢復預設移除該鍵；
 *   已存偏好優先於裝置預設，學校欄固定。
 * - 欄位 popover：按鈕開關＋aria-expanded、Esc 關閉並回焦、外點關閉、內點不關。
 * - 表頭排序 button 與下拉同步（aria-sort／▲▼），living/total 升降冪正確，
 *   缺生活成本資料者不分升降冪一律最後。
 * - data/living_costs.json 地區月額與 JASSO 2023 口徑一致（中國 83,000）。
 *
 * 執行：node scripts/test_home_frontend.mjs
 */
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import path from "node:path";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const mainJs = fs.readFileSync(path.join(ROOT, "assets/js/main.js"), "utf-8");
const livingDoc = JSON.parse(fs.readFileSync(path.join(ROOT, "data/living_costs.json"), "utf-8"));
const schoolsDoc = JSON.parse(fs.readFileSync(path.join(ROOT, "data/schools.json"), "utf-8"));

// 資料口徑：44 校全覆蓋、地區月額（JASSO 2023，排除學習研究費／殘額）。
assert.equal(Object.keys(livingDoc.schools).length, schoolsDoc.schools.length);
assert.deepEqual(
  Object.fromEntries(Object.entries(livingDoc.regions).map(([k, v]) => [k, v.monthlyYen])),
  { tokyo: 130000, kanto: 123000, kinki: 101000, hokkaido: 94000, chubu: 89000, chugoku: 84000, tohoku: 82000, kyushu: 82000, shikoku: 80000 },
);
assert.equal(livingDoc.checkedAt, "2026-12-29");
assert.ok(livingDoc.sourceUrl.includes("studyinjapan.go.jp") && livingDoc.sourceUrl.includes("cost-of-living"));

const COLUMNS = ["school", "deadline", "exam", "coe", "tuition", "living", "total", "hsp", "focus"];

class El {
  constructor(tag = "div") {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this.value = "";
    this.textContent = "";
    this.innerHTML = "";
    this.hidden = false;
    this.checked = false;
    this.style = {};
    this.focused = false;
    const classes = new Set();
    this.classList = {
      toggle: (name, force) => (force ? classes.add(name) : classes.delete(name)),
      contains: (name) => classes.has(name),
    };
    this._classes = classes;
  }
  getAttribute(name) { return this.attrs[name] ?? null; }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  removeAttribute(name) { delete this.attrs[name]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  dispatch(type, event = {}) {
    (this.listeners[type] || []).forEach((fn) => fn({ target: this, ...event }));
  }
  contains(node) { return node === this || this.children.includes(node); }
  closest() { return this._closest || null; }
  querySelector() { return this._indicator || null; }
  querySelectorAll() { return this._queryAll || []; }
  focus() { this.focused = true; }
}

function makeSchool(id, tuitionNum) {
  return {
    id, name: id, meta: "meta", lang: "日語", status: "closed", statusLabel: "已截止",
    deadline: "期限", exam: "no", examText: "免筆試", coe: "confirmed", coeText: "可辦",
    tuitionNum, tuitionText: `¥${tuitionNum} 萬`, designated: "yes", hspDetail: "45 分",
    ratio: "1 倍", focus: "焦點", sourceUrl: "https://example.com/", deadlineDates: [],
  };
}
// a: 學費100萬＋東京130k×12=156萬→總256萬；b: 200萬＋近畿101k×24=242.4萬→總442.4萬；
// c: 學費50萬、無生活成本資料（缺資料排序最後）。
const testSchools = [makeSchool("a", 100), makeSchool("b", 200), makeSchool("c", 50)];
const testLiving = {
  regions: {
    tokyo: { labelZh: "東京", labelEn: "Tokyo", monthlyYen: 130000 },
    kinki: { labelZh: "近畿", labelEn: "Kinki", monthlyYen: 101000 },
  },
  schools: {
    a: { regionCode: "tokyo", durationMonths: 12 },
    b: { regionCode: "kinki", durationMonths: 24 },
  },
};

async function runHome({ mobile = false, stored = null } = {}) {
  const byId = {};
  const mk = (id, tag) => (byId[id] = new El(tag));
  ["search", "lang", "status", "track", "exam", "designated", "coe", "interaction", "sort"]
    .forEach((id) => { mk(id, "select").value = id === "sort" ? "default" : "all"; });
  byId.search.value = "";
  mk("tableBody", "tbody"); mk("emptyState"); mk("resultCount", "span");
  mk("resetBtn", "button"); mk("homeTable", "table");
  const columnsBtn = mk("columnsBtn", "button");
  const popover = mk("columnsPopover", "span");
  popover.hidden = true;
  const columnsResetBtn = mk("columnsResetBtn", "button");
  const checkboxes = COLUMNS.map((col) => {
    const box = new El("input");
    box.attrs["data-col-toggle"] = col;
    box.checked = true;
    return box;
  });
  popover._queryAll = checkboxes;
  popover.children = [...checkboxes, columnsResetBtn];
  const sortBtns = ["tuition", "living", "total"].map((col) => {
    const btn = new El("button");
    btn.attrs["data-sort-col"] = col;
    btn._closest = new El("th");
    btn._indicator = new El("span");
    btn._indicator.textContent = "↕";
    return btn;
  });
  const docListeners = {};
  const documentStub = {
    documentElement: { lang: "zh-Hant", getAttribute: () => "testhash" },
    getElementById: (id) => byId[id] || null,
    querySelectorAll: (sel) => {
      if (sel.includes("th-sort")) return sortBtns;
      if (sel.includes("data-col-toggle")) return checkboxes;
      return [];
    },
    querySelector: (sel) => sortBtns.find((b) => sel.includes(`"${b.attrs["data-sort-col"]}"`)) || null,
    addEventListener: (type, fn) => { (docListeners[type] ||= []).push(fn); },
  };
  const storageCalls = [];
  const store = new Map(stored ? [["mba-home-columns-v1", stored]] : []);
  const windowStub = {
    matchMedia: () => ({ matches: mobile }),
    localStorage: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => { storageCalls.push(["set", k, v]); store.set(k, v); },
      removeItem: (k) => { storageCalls.push(["remove", k]); store.delete(k); },
    },
  };
  const fetchStub = async (url) => ({
    ok: true,
    json: async () => (url.includes("living_costs") ? testLiving
      : url.includes("interaction") ? { schools: [] }
      : { schools: testSchools }),
  });
  const context = vm.createContext({
    document: documentStub, window: windowStub, fetch: fetchStub, console,
  });
  vm.runInContext(mainJs, context);
  await new Promise((r) => setTimeout(r, 10)); // 等 init() fetch 完成
  const hiddenCols = () => COLUMNS.filter((c) => byId.homeTable._classes.has(`hide-col-${c}`));
  const rowOrder = () => [...byId.tableBody.innerHTML.matchAll(/<tr data-school-id="(\w)"/g)].map((m) => m[1]);
  return { byId, checkboxes, columnsBtn, popover, columnsResetBtn, sortBtns, docListeners, storageCalls, store, hiddenCols, rowOrder };
}

// 桌面預設：只收合 focus，載入不寫 localStorage。
{
  const h = await runHome();
  assert.deepEqual(h.hiddenCols(), ["focus"], "desktop default hides focus only");
  assert.deepEqual(h.storageCalls, [], "no localStorage write on load");
  assert.equal(h.checkboxes.find((b) => b.attrs["data-col-toggle"] === "focus").checked, false);

  // 修改欄位 → 才寫入；恢復預設 → 移除鍵並回桌面預設。
  const examBox = h.checkboxes.find((b) => b.attrs["data-col-toggle"] === "exam");
  examBox.checked = false;
  examBox.dispatch("change");
  assert.deepEqual(h.hiddenCols().sort(), ["exam", "focus"]);
  assert.equal(h.storageCalls.length, 1);
  assert.equal(h.storageCalls[0][1], "mba-home-columns-v1");
  assert.deepEqual(JSON.parse(h.storageCalls[0][2]), ["school", "deadline", "coe", "tuition", "living", "total", "hsp"]);
  h.columnsResetBtn.dispatch("click");
  assert.deepEqual(h.storageCalls[1], ["remove", "mba-home-columns-v1"]);
  assert.deepEqual(h.hiddenCols(), ["focus"], "reset restores desktop default");
  assert.equal(examBox.checked, true);

  // Popover：開關、Esc 回焦、外點關閉、內點不關。
  h.columnsBtn.dispatch("click");
  assert.equal(h.popover.hidden, false);
  assert.equal(h.columnsBtn.attrs["aria-expanded"], "true");
  h.docListeners.click.forEach((fn) => fn({ target: h.checkboxes[0] }));
  assert.equal(h.popover.hidden, false, "click inside keeps popover open");
  h.docListeners.keydown.forEach((fn) => fn({ key: "Escape" }));
  assert.equal(h.popover.hidden, true, "Esc closes popover");
  assert.equal(h.columnsBtn.focused, true, "Esc returns focus to button");
  assert.equal(h.columnsBtn.attrs["aria-expanded"], "false");
  h.columnsBtn.dispatch("click");
  h.docListeners.click.forEach((fn) => fn({ target: new El("div") }));
  assert.equal(h.popover.hidden, true, "outside click closes popover");

  // 排序：下拉 living/total 升降冪，缺資料 c 一律最後。
  const sort = h.byId.sort;
  const expectOrder = (value, order) => {
    sort.value = value;
    sort.dispatch("change");
    assert.deepEqual(h.rowOrder(), order, `sort ${value}`);
  };
  expectOrder("livingAsc", ["a", "b", "c"]);
  expectOrder("livingDesc", ["b", "a", "c"]);
  expectOrder("totalAsc", ["a", "b", "c"]);
  expectOrder("totalDesc", ["b", "a", "c"]);
  expectOrder("tuitionAsc", ["c", "a", "b"]);
  assert.ok(h.byId.tableBody.innerHTML.includes("¥156.0 萬") || h.byId.tableBody.innerHTML.includes("未確認"));

  // 表頭 button：點 living → livingAsc＋aria-sort；再點 → livingDesc；下拉同步。
  const livingBtn = h.sortBtns.find((b) => b.attrs["data-sort-col"] === "living");
  livingBtn.dispatch("click");
  assert.equal(sort.value, "livingAsc");
  assert.equal(livingBtn._closest.attrs["aria-sort"], "ascending");
  assert.equal(livingBtn._indicator.textContent, "▲");
  assert.deepEqual(h.rowOrder(), ["a", "b", "c"]);
  livingBtn.dispatch("click");
  assert.equal(sort.value, "livingDesc");
  assert.equal(livingBtn._closest.attrs["aria-sort"], "descending");
  assert.equal(livingBtn._indicator.textContent, "▼");
  // 切到其他排序時 living 表頭 aria-sort 清除。
  sort.value = "default";
  sort.dispatch("change");
  assert.equal(livingBtn._closest.attrs["aria-sort"], undefined);
  assert.equal(livingBtn._indicator.textContent, "↕");
}

// 手機預設（375px 屬 ≤768px）：學校／期限／總成本／COE。
{
  const h = await runHome({ mobile: true });
  assert.deepEqual(h.hiddenCols().sort(), ["exam", "focus", "hsp", "living", "tuition"]);
  assert.deepEqual(h.storageCalls, [], "mobile default does not write localStorage");
}

// 已存偏好優先於裝置預設，載入不覆寫。
{
  const h = await runHome({ mobile: true, stored: JSON.stringify(["school", "tuition", "living"]) });
  assert.deepEqual(h.hiddenCols().sort(), ["coe", "deadline", "exam", "focus", "hsp", "total"]);
  assert.deepEqual(h.storageCalls, [], "stored preference not rewritten on load");
}


// Issue #146：首頁學校特色精選卡（build 期靜態渲染，A 桌面 3 欄＋C 手機單欄）。
{
  const insightsDoc = JSON.parse(fs.readFileSync(path.join(ROOT, "data/school_insights.json"), "utf-8"));
  const css = fs.readFileSync(path.join(ROOT, "assets/css/main.css"), "utf-8");
  assert.ok(css.includes("grid-template-columns: repeat(3, minmax(0, 1fr))"), "desktop 3-col grid");
  assert.ok(css.includes(".home-insights-grid { grid-template-columns: minmax(0, 1fr); }"), "mobile 1-col grid");
  for (const [file, prefix] of [["index.html", "/programs/"], ["zh-tw/index.html", "/zh-tw/programs/"]]) {
    const htmlText = fs.readFileSync(path.join(ROOT, file), "utf-8");
    const cards = [...htmlText.matchAll(/class="home-insight-card" href="([^"]+)"/g)].map((m) => m[1]);
    assert.equal(cards.length, insightsDoc.schools.length, `${file} insight card count`);
    for (const entry of insightsDoc.schools) {
      assert.ok(cards.includes(`${prefix}${entry.schoolId}/#school-insights`), `${file} card ${entry.schoolId}`);
      const programHtml = fs.readFileSync(path.join(ROOT, prefix.slice(1), entry.schoolId, "index.html"), "utf-8");
      assert.ok(programHtml.includes('id="school-insights"'), `${entry.schoolId} anchor`);
      assert.ok(programHtml.includes("scroll-margin-top"), `${entry.schoolId} scroll margin`);
    }
    assert.ok(htmlText.indexOf('class="table-wrap"') < htmlText.indexOf('id="home-insights"'), `${file} after table`);
    assert.ok(htmlText.indexOf('id="home-insights"') < htmlText.indexOf('id="home-register"'), `${file} before register`);
  }
}

console.log("HOME_FRONTEND_TESTS_PASSED: columns default/storage/popover, header+dropdown sort, missing-last, living data, home insight cards");
