# TESTS — Issue #19 訂閱通知服務測試說明

本文件說明 Issue #19（Cloudflare Workers + D1 + Resend + Google OAuth）及
Issue #23 Phase 1（prep 進度 API 與抽取腳本）的測試如何跑、覆蓋了什麼、
最近一次結果，以及哪些事尚未驗證。
規格來源：Issue #19 comment #7577850705 v2.1。

## 如何跑測試

### Worker（`worker/`，不需 wrangler、D1、Resend 或 Google 帳號）

```bash
cd worker
node --check src/index.js src/core.js src/api.test.js src/auth.test.js src/core.test.js src/scheduled.test.js src/prep.test.js
node --test src/core.test.js src/auth.test.js src/scheduled.test.js src/api.test.js src/prep.test.js
```

### 爬蟲端注入（私有 jp-mba-crawler，`scripts/analyze_with_llm.py`）

```bash
python3 -m py_compile scripts/analyze_with_llm.py
```

注入邏輯的單元測試（`select_guideline_pdf_urls`／`inject_guideline_pdf_urls`）
以真實 `data/crawl_manifest.json`+`data/schools.json` 驗證；測試腳本未隨
PR 交付至 repo，rerun 方式與結果見下方「最近一次結果」。

### 前端（`scripts/build_site.py`+`scripts/verify_seo.py`）

```bash
python3 scripts/build_site.py && python3 scripts/verify_seo.py
```

## 覆蓋範圍

### Worker 測試（`worker/src/`）

| 測試檔 | 覆蓋內容 |
|---|---|
| `worker/src/core.test.js` | 篩選比對（Unknown ≠ No、applicantTrack × examWorking/examGeneral 聯動）、JST 跨日邊界、T-30/T-7/T-1 事件產生、多輪截止日各自獨立 `target_date`、額度控管、信件組裝（含語系管理連結、`isSafeHttpUrl` 協議白名單） |
| `worker/src/auth.test.js` | JWT 雙密鑰輪換（`SESSION_SECRET`／`SESSION_SECRET_PREV`）、`session_version` 撤銷、Google id_token 驗證、JWKS 找不到 kid 時強制重抓 |
| `worker/src/scheduled.test.js` | 排程端到端（記憶體 fake D1+mock fetch）：首次快照不群發、失敗備援班補寄、同日重跑不重寄、多事件合併 Digest、今日已寄數以實際 Digest 封數計、主班已寄後備援班剩餘額度、跨 80 封門檻補告警 |
| `worker/src/api.test.js` | 訂閱 API（真實 fetch handler+fake D1+簽發 JWT）：首次儲存、暫停、取消、恢復、非法 `status` 回 400、已 active 不重寄歡迎信 |
| `worker/src/prep.test.js` | Issue #23 Phase 1：GET／PUT `/api/prep/progress`（格式驗證、500 筆上限、撤銷後 401、todayJst 回傳、put/get 往返、缺 Origin 403） |

### 爬蟲端測試（私有 jp-mba-crawler）

| 測試 | 覆蓋內容 |
|---|---|
| 爬蟲注入測試 | `select_guideline_pdf_urls`：去重、穩定排序、關鍵字優先（檔名段比對）、`https://`／`http://` 檢查、ftp/javascript/data/相對路徑跳過；`inject_guideline_pdf_urls`：errors 學校不注入、無 PDF 學校不注入、每校最多 2 筆 |
| `tests/test_extract_prep_with_llm.py` | Issue #23 Phase 1 抽取測試（FakeClient 模擬 Gemini）：canonical slug 對映、同校去重、(year, round, category) upsert 保留舊年度、失敗記入 `prep_errors.json` |

### 前端測試（`scripts/`）

| 測試 | 覆蓋內容 |
|---|---|
| `scripts/build_site.py`+`scripts/verify_seo.py` | SSG 重建與 SEO 檢查：68 頁、29 校、noindex 頁（管理頁+prep 頁）、全站 HTML 無 `localStorage`／`Date.now()` |

## 最近一次結果（2026-12-11，PR #21 rebase 後重跑）

- Worker：`node --check` 7 檔全過；`node --test` **43 項全過、0 失敗**
  （原 36 項+Issue #23 Phase 1 新增 prep 7 項）。
- 爬蟲：`py_compile` 全過；注入測試 **20 項全過**（2026-12-10 紀錄，測試腳本未隨
  PR 交付至 repo，本次未重跑）；prep 抽取測試 `tests/test_extract_prep_with_llm.py`
  **26 項全過**；真實 manifest+schools.json：22 校注入、6 校 errors 未注入、每校 ≤2 筆。
- 前端：`build_site.py`+`verify_seo.py` 全過（**68 頁、29 校、4 個 noindex 頁**）；
  四個 noindex 頁為兩管理頁與兩 prep 頁，均不在 sitemap；全站 HTML 無 `localStorage`／`Date.now()`。

## 上線後實測（2026-12-10 首次上線；2026-12-11 更新）

- `GET https://mba-api.vestential.com/api/health` 回 200：
  `{"ok":true,"lastRunAt":"2026-12-10T23:30:43Z","activeSubscribers":1}`（首次排程已於 2026-12-11 08:30 JST 執行）。
- `/manage/` 與 `/zh-tw/manage/` 皆回 200（2026-12-11 實測）。

## 未驗證清單

- **[Worker] 真實 Google OAuth 登入端到端**：PKCE、跨網域 Cookie 與登入後訂閱流程
  尚未在正式環境走通（單元測試只覆蓋驗證邏輯）。
- **[Worker] prep 進度 API 真實登入端到端**：GET／PUT `/api/prep/progress` 尚未以真實
  Google 帳號在正式環境走通（單元測試只覆蓋驗證邏輯）；另需確認 D1 已套用
  `0002_prep_progress.sql`。
- **[Worker] SPF/DKIM 測試信**：測試信尚未寄出，未確認是否進收件匣而非垃圾匣。
- **[Worker] Resend 告警實寄**：80 封告警與 95 封降級保護尚未在正式環境觸發過。
- **[爬蟲] schools.json 真正出現 `guidelinePdfUrls`**：注入程式碼與測試已通過，
  但公開 `schools.json` 需等下一次爬蟲執行（每週一 10:00）才會帶入。

## 已知限制

- **[Worker] 歡迎信不計入今日已寄數**：PUT 首次轉 `active` 寄的歡迎信不寫
  `notification_logs`，`countTodaySent` 計不到；今日實際寄信數可能比計數
  高，上限誤差等於當日新訂閱者數。
- **[前端] 退訂訊息可見性僅靜態驗證**：`#sub-msg` 已移出隱藏的 `#sub-manage-wrap`
  並以靜態檢查確認位置正確，但未在瀏覽器實際操作驗證。
- **[Worker] D1 不強制外鍵**：見 `worker/README.md`「設計決策」第 7 點。
- **[Worker] 告警去重**：寄完跨 80 封門檻的補告警僅在寄信前未告警過時寄，避免雙班制
  同一天重複告警；降級保護（>95 封）告警與額度告警為不同事件，可能同日各寄 1 封。
- **[爬蟲] tuat-mot 無簡章來源**：29 校中唯一無 PDF 也無 errors 紀錄的學校，
  爬蟲端對該校簡章來源是空白，需另查 `crawl_pdfs.py`。
