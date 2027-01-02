# TESTS — Issue #19 訂閱通知服務測試說明

本文件說明 Issue #19（Cloudflare Workers + D1 + Resend + Google OAuth）、
Issue #23 Phase 1（prep 進度 API 與抽取腳本）、Issue #24 Phase 2
（教授配對端點與 /prep/ 教授區）及 Issue #25 Phase 3
（AI 模擬口試端點、面試投稿審核與 /prep/ 面試分頁）的測試如何跑、覆蓋了什麼、
最近一次結果，以及哪些事尚未驗證。
規格來源：Issue #19 comment #7577850705 v2.1；Issue #24 review
comment #7579888073（PoC 報告見 `~/workspace/jp-mba-prep-poc/COVERAGE_REPORT.md`，
Go 門檻 40%，合併覆蓋率 55.6%）。

## 如何跑測試

### Worker（`worker/`，不需 wrangler、D1、Resend 或 Google 帳號）

```bash
cd worker
node --check src/index.js src/core.js src/research.js src/api.test.js src/auth.test.js src/core.test.js src/scheduled.test.js src/prep.test.js src/professors.test.js src/mock.test.js src/submissions.test.js src/research.test.js
node --test src/core.test.js src/auth.test.js src/scheduled.test.js src/api.test.js src/prep.test.js src/professors.test.js src/mock.test.js src/submissions.test.js src/research.test.js src/reports.test.js src/examples.test.js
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
| `worker/src/professors.test.js` | Issue #24 Phase 2：POST `/api/prep/professors/match`（請求校驗 400、未登入／撤銷後 401、缺 Origin 403、每日 5 次超限 429 且不呼叫 Gemini、Gemini 失敗／未設 Key 回 502 且不計用量、grounded 驗證過濾捏造教授／捏造論文／實務家、schoolIds 範圍限定、Cache API 快取與記憶體備援快取、雙語免責聲明） |
| `worker/src/mock.test.js` | Issue #25 Phase 3A：POST `/api/prep/interview/mock`（start／answer）與 GET `/api/prep/interview/usage`（請求校驗 400、未登入／撤銷後 401、缺 Origin 403、每日 1 場與每月 3 場超限 429、站內每日 token 上限 429、完整 6 輪流程與第 7 次回答 400、Gemini 失敗回 502 且不扣輪次／不計用量、第一題取自題庫、金鑰走 x-goog-api-key header、payload 含 thinkingBudget: 0、核准投稿獎勵計入每月額度、control center 上報 agent 為 mock-interview） |
| `worker/src/submissions.test.js` | Issue #25 Phase 3B：面試投稿＋審核（未登入 401、欄位驗證 400、consent 缺失 400、個資欄位傳入即整筆拒絕、公開讀只見 approved 且不含投稿者識別、mine 只見自己的、審核非管理員 403、未設 `ADMIN_GOOGLE_SUBS` 時拒絕、已審核再審 409 防重複發獎、核准寫入獎勵列） |
| `worker/src/research.test.js` | Issue #76：POST `/api/prep/research-topics`（請求校驗 400、未登入／撤銷後 401、缺 Origin 403、每日 3／每月 10 超限 429 且不呼叫 Gemini、站內 token 上限 429＋ctx.waitUntil 非阻塞告警、Gemini 失敗／壞 JSON／主題不足回 502 且不計用量、grounded allowlist 丟棄捏造教授／論文／課程、實務家保留無論文、成功計次、履歷原文不進 D1、control center 上報 agent 為 research-topics） |
| `worker/src/reports.test.js` | Issue #103：AI 報告（列表只回自己未到期、單筆他人／不存在／到期一律 404、未登入 401、DELETE 缺 Origin 403 與本人刪除、expires_at +90 天、寄信成功寫 emailed_at／失敗不拋錯維持 NULL、今日 digest＋報告信達 95 上限跳過寄信、到期清除、信件回站連結與 HTML 跳脫） |
| `worker/src/examples.test.js` | Issue #183：POST `/api/prep/examples`（四類分項 schema、每日 8 次與 EXAMPLES_DAILY_TOKEN_CAP 站內上限 429、超長輸入 400、prompt injection 邊界包裝、JSON 驗證失敗重試 1 次後 502 不計次、DeepSeek fallback、原文不落地（D1 寫入與 log 無特徵字串）、40+ 追問門檻、學校數據僅後端注入、thinkingBudget 0、usage 上報 agent 為 prep-examples） |

### 爬蟲端測試（私有 jp-mba-crawler）

| 測試 | 覆蓋內容 |
|---|---|
| 爬蟲注入測試 | `select_guideline_pdf_urls`：去重、穩定排序、關鍵字優先（檔名段比對）、`https://`／`http://` 檢查、ftp/javascript/data/相對路徑跳過；`inject_guideline_pdf_urls`：errors 學校不注入、無 PDF 學校不注入、每校最多 2 筆 |
| `tests/test_extract_prep_with_llm.py` | Issue #23 Phase 1 抽取測試（FakeClient 模擬 Gemini）：canonical slug 對映、同校去重、(year, round, category) upsert 保留舊年度、失敗記入 `prep_errors.json` |

### 前端測試（`scripts/`）

| 測試 | 覆蓋內容 |
|---|---|
| `scripts/build_site.py`+`scripts/verify_seo.py` | SSG 重建與 SEO 檢查：68 頁、29 校、noindex 頁（管理頁+prep 頁）、全站 HTML 無 `localStorage`／`Date.now()` |
| `scripts/test_prep_frontend.mjs` | Issue #24 Phase 2 前端 smoke 測試（stub DOM，無瀏覽器）：/prep/ 教授區（研究型作品＋CiNii 標示、實務家不列論文、免責聲明與資料基準日）與研究主題配對按鈕流程（POST、結果、剩餘次數）；另含 javascript:/data: 連結不渲染、DOI 連結、researchmap 連結，以及建置頁免責聲明與 Worker 常數皆與單一來源 `shared/professor_disclaimer.json` 逐字一致的漂移防護（Issue #34 第 1 項）。Issue #25 Phase 3 延伸：面試分頁模擬口試入口與額度顯示、對話流程（開始／回答／回饋／第 6 輪總結／429 額度歸零）、Web Speech 按鈕在不支援環境隱藏、投稿表單欄位與 consent 門檻（未勾不發 POST）、核准投稿＋社群徽章、我的投稿狀態 |

## 最近一次結果（2026-12-11，Issue #25 Phase 3）

- Worker：`node --test` **98 項全過、0 失敗**（基線 62＋模擬口試 21＋投稿審核 14＋整合 bonus 測試 1）。Migration 0004 以本機 sqlite3 驗證：語法 OK、同一 DB 重複套用 OK、upsert 實測正確。
- 前端：`build_site.py`+`verify_seo.py` 全過（**68 頁、29 校、4 個 noindex 頁**）；smoke `node scripts/test_prep_frontend.mjs` 全過（table_rows=29、pending_rows=10、put_calls=2、post_calls=6）。
- 成本估算（gemini-3.8-flash，Google 定價頁交叉確認）：現行優惠價 input $0.75／1M、output $3.75／1M（至 2026-12-31；2027-01-01 起翻倍為 $1.50／$7.50）；每場約 2,460 input＋770 output token，典型場約 NT$0.15（達 <NT$0.2 目標），長回答場約 NT$0.19～0.22（邊緣），2027 年費率翻倍後典型場約 NT$0.30（超標，詳見 PR 內文）。

## 最近一次結果（2026-12-11，Issue #24 Phase 2 PR #33 審查修復輪重跑）

- Worker：`node --check` 8 檔全過；`node --test` **60 項全過、0 失敗**
  （原 43 項+Issue #24 Phase 2 新增 professors 14 項+審查修復輪新增 3 項：
  grounded 不安全協議連結過濾／researchmapUrl／去重、Gemini 金鑰走
  x-goog-api-key header、記憶體快取以 url 為 key）。
- 爬蟲：`py_compile` 全過；注入測試 **20 項全過**（2026-12-10 紀錄，測試腳本未隨
  PR 交付至 repo，本次未重跑）；prep 抽取測試 `tests/test_extract_prep_with_llm.py`
  **26 項全過**；真實 manifest+schools.json：22 校注入、6 校 errors 未注入、每校 ≤2 筆。
- 前端：`build_site.py`+`verify_seo.py` 全過（**68 頁、29 校、4 個 noindex 頁**）；
  四個 noindex 頁為兩管理頁與兩 prep 頁，均不在 sitemap；全站 HTML 無 `localStorage`／`Date.now()`。
  前端 smoke 測試 `node scripts/test_prep_frontend.mjs` 全過
  （教授區雙軌顯示、實務家不列論文、配對結果與剩餘次數）。
- 種子資料：`data/faculty_papers.json` 與 PoC 種子檔 byte-identical
  （sha256 `80983862f266af93793a10411a3fbe45e0ef61bd19ea7777b8b88e1798b7982e`）：
  81 名教員、115 篇 CiNii 確認作品、42 人有作品、13 個 KEEP 的 OpenAlex 綁定、
  0 個 REJECT 的 OpenAlex ID（`MATCH_AUDIT.md` 17 個 REJECT ID 皆未採用）。

## 上線後實測（2026-12-10 首次上線；2026-12-11 更新）

- `GET https://mba-api.vestential.com/api/health` 回 200：
  `{"ok":true,"lastRunAt":"2026-12-10T23:30:43Z","activeSubscribers":1}`（首次排程已於 2026-12-11 08:30 JST 執行）。
- `/manage/` 與 `/zh-tw/manage/` 皆回 200（2026-12-11 實測）。

## 未驗證清單

- **[Worker] D1 0004／0005 套用待確認**：`mock_interview_usage`／`mock_interview_sessions`／`mock_interview_token_usage`／`interview_submissions`／`mock_interview_grants` 五表需 `wrangler d1 migrations apply mba-db --remote` 套用後才生效，外部無法驗證是否已套用；套用前模擬口試與投稿端點查用量／寫入會失敗。另需設定 secret `ADMIN_GOOGLE_SUBS`（Roy 的 google_sub）審核端點才可用。
- **[Worker] 真實 Gemini 模擬口試端到端**：`POST /api/prep/interview/mock` 尚未以真實 Gemini 3.8 Flash 在正式環境走通（單元測試以 mock Gemini 覆蓋邏輯；token 數為 prompt 實測字元數 × 換算率，上線後應以 `usageMetadata` 實測校正成本）。
- **[前端] /prep/ 模擬口試與投稿表單未經真實瀏覽器驗證**：對話流程、sessionStorage 續答、Web Speech 錄音／朗讀、投稿送出與 375px 排版僅以 stub DOM smoke 測試覆蓋，尚未在瀏覽器以真實登入帳號走通（桌面＋手機）。
- **[Worker] 真實 Gemini 端到端**：`POST /api/prep/professors/match` 尚未以真實
  Gemini 2.5 Flash 在正式環境走通（單元測試以 mock Gemini 覆蓋邏輯；
  需先設 Cloudflare Secret `GEMINI_API_KEY`，未設時端點回 502）。
- **[Worker] D1 0003 套用待確認**：`professor_match_usage` 表需
  `wrangler d1 migrations apply mba-db --remote` 套用後才生效，外部無法驗證
  是否已套用；套用前配對端點查用量會失敗。
- **[Worker] 真實 Google OAuth 登入端到端**：PKCE、跨網域 Cookie 與登入後訂閱流程
  尚未在正式環境走通（單元測試只覆蓋驗證邏輯）。
- **[Worker] prep 進度 API 真實登入端到端**：GET／PUT `/api/prep/progress` 尚未以真實
  Google 帳號在正式環境走通（單元測試只覆蓋驗證邏輯）；另需確認 D1 已套用
  `0002_prep_progress.sql`。
- **[Worker] SPF/DKIM 測試信**：測試信尚未寄出，未確認是否進收件匣而非垃圾匣。
- **[Worker] Resend 告警實寄**：80 封告警與 95 封降級保護尚未在正式環境觸發過。
- **[爬蟲] schools.json 真正出現 `guidelinePdfUrls`**：注入程式碼與測試已通過，
  但公開 `schools.json` 需等下一次爬蟲執行（每週一 10:00）才會帶入。
- **[前端] /prep/ 教授區與配對工具未經真實瀏覽器驗證**：教授區雙軌顯示、
  CiNii 標示、配對按鈕流程與登入提示僅以 stub DOM smoke 測試覆蓋，
  尚未在瀏覽器以真實登入帳號走通（桌面＋手機）。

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
- **[教授配對] 種子檔只有 CiNii 作品、無 OpenAlex 論文**：`data/faculty_papers.json`
  目前為 PoC 種子（115 篇全為 CiNii 收錄作品，OpenAlex 論文 0 篇，因 PoC 無逐篇
  標題）；13 名實務家在種子檔中有 CiNii 作品（多為專欄／訪談），但依雙軌設計，
  前端教授區與配對推薦皆不把實務家的作品列為論文。正式週更管線（爬蟲端）
  需補 OpenAlex 逐篇標題後才會出現 `source: "openalex"` 的論文。
- **[教授配對] 並行請求可能各通過一次用量檢查**：用量檢查與計次之間無交易鎖，
  同一帳號同一秒並行送出多個請求時可能多計 1 次；上限 5 次為防濫用而非嚴格
  配額，誤差可接受。
