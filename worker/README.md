# Worker — Japan MBA DB 訂閱通知 API（Issue #19）

Cloudflare Workers + D1 + Resend + Google OAuth 2.0 實作的訂閱通知服務：
使用者以 Google 帳號登入後，可依學校／篩選條件訂閱截止期限提醒與異動通知，
每日合併為一封 Daily Digest 寄出。

本服務是 Issue #19（規格見 Issue #19 comment #7577850705 v2.1，Phase 1–4）
的實作，已於 2026-12-10 合併至 main（PR #20）並部署上線；Issue #23
Phase 1（PR #30）另新增 `/api/prep/progress`（申請準備進度讀寫）與
`prep_progress` 表；Issue #24 Phase 2 另新增
`POST /api/prep/professors/match`（教授論文相關度配對，Gemini 3.8 Flash
關鍵字轉換＋排序，grounded 驗證防幻覺）與 `professor_match_usage` 表，
前端 `/prep/` 教授區直讀 `data/faculty_papers.json`（種子檔來自 2026-12-10
PoC 驗證資料：81 名教員、115 篇 CiNii 確認作品、13 個 KEEP 的 OpenAlex 綁定）。
`/api/health` 上線實測回 200；首次排程執行已於 2026-12-11 08:30 JST
跑過，真實 Google 登入端到端流程與 SPF/DKIM 測試信等仍待驗證，見 `TESTS.md`。

## 架構圖

```mermaid
flowchart LR
    User["使用者瀏覽器"]
    Site["mba.vestential.com<br/>GitHub Pages 靜態站"]
    Manage["/manage/・/zh-tw/manage/<br/>訂閱管理頁（noindex）"]
    Worker["Cloudflare Worker<br/>mba-api.vestential.com"]
    Google["Google OAuth 2.0<br/>PKCE・id_token 驗證"]
    D1["Cloudflare D1<br/>subscriptions / notification_logs / school_snapshots / prep_progress / professor_match_usage"]
    Schools["data/schools.json<br/>公開最新資料"]
    Faculty["data/faculty_papers.json<br/>教授＋近 5 年論文（離線週更）"]
    Gemini["Gemini 3.8 Flash<br/>關鍵字轉換＋排序"]
    Cron["Cron Trigger<br/>08:30・12:30 JST"]
    Resend["Resend<br/>免費 100 封/天・3,000 封/月"]
    Inbox["使用者信箱"]

    User -->|"1. Google 登入訂閱"| Site
    Site --> Manage
    Site -->|"首頁訂閱 API"| Worker
    Manage -->|"2. 訂閱 API"| Worker
    Worker <-->|"3. PKCE・id_token"| Google
    Worker <-->|"4. 讀寫訂閱與寄信紀錄"| D1
    Worker -->|"4b. 配對：讀 faculty_papers.json（Cache API 10 分鐘）＋呼叫 Gemini"| Faculty
    Worker <-->|"4c. Gemini 排序"| Gemini
    Cron -->|"5. 每日兩班觸發"| Worker
    Worker -->|"6. 讀取最新截止日"| Schools
    Worker -->|"7. Daily Digest"| Resend
    Resend -->|"8. 提醒信"| Inbox
```

資料流要點：Worker 每次排程直接讀取公開站上的最新 `data/schools.json`，
不動爬蟲同步流程；訂閱者資料與寄信紀錄只存在 D1，不寫回靜態站；
教授配對端點讀公開站上的 `data/faculty_papers.json`（Cache API 快取 10 分鐘，
由爬蟲端每週離線更新，種子檔為 PoC 驗證資料）；寄件者為
`Vestential Japan MBA <notify@mba.vestential.com>`（Reply-To: `mba@vestential.com`）。
首頁／`zh-tw/` 篩選列的訂閱按鈕與 Modal 會直接呼叫 Worker API，不需經過 `/manage/`。

## 專案變更摘要（相對 Issue #19 合併前）

- **新增 `worker/` 目錄**：整個訂閱通知後端（見下方檔案結構），靜態站本身
  仍是 GitHub Pages，不需常駐伺服器。
- **新增 D1 資料庫 `mba-db`**：三張表（見下方），訂閱以 Google OIDC `sub`
  為主識別，email 一律小寫且須經 Google 驗證（`email_verified = true`），
  因此不需要 double opt-in 驗證信。
- **新增前端訂閱入口**：首頁篩選列「訂閱此篩選的截止提醒」按鈕與雙語
  `/manage/`、`/zh-tw/manage/` 訂閱管理頁（`noindex, nofollow`，不列入
  `sitemap.xml`；未登入暫存篩選於 `sessionStorage`）。
- **爬蟲端（私有 jp-mba-crawler）**：`analyze_with_llm.py` 產出 `schools.json`
  時，從 `data/crawl_manifest.json` 注入 `guidelinePdfUrls`（每校最多 2 筆，
  errors 學校不注入）；同步腳本的 `git add` 補上頂層 `manage/`。
  注入效果需等下一次爬蟲執行才會出現在公開 `schools.json`。
- **排程改為雙班制**：主班 08:30 JST、備援補寄班 12:30 JST（Cron 以 UTC
  書寫：`30 23 * * *`、`30 3 * * *`），備援班只補寄 `failed`，正常時不重寄。

## 檔案結構

| 檔案 | 說明 |
|---|---|
| `wrangler.toml` | Worker 設定：`name = "mba-api"`、自訂網域 `mba-api.vestential.com`、D1 binding `DB`、Cron 兩班（UTC 書寫） |
| `migrations/0001_init.sql` | D1 遷移：`subscriptions` / `notification_logs` / `school_snapshots`（照規格 §三） |
| `migrations/0002_prep_progress.sql` | Issue #23 Phase 1：`prep_progress`（主鍵 `google_sub + school_id + item_id`，`CREATE TABLE IF NOT EXISTS`） |
| `migrations/0003_professor_match_usage.sql` | Issue #24 Phase 2：`professor_match_usage`（主鍵 `google_sub + date_jst`，每人每日配對 5 次，`CREATE TABLE IF NOT EXISTS`） |
| `migrations/0004_mock_interview.sql` | Issue #25 Phase 3A：`mock_interview_usage`（會話制 quota：`google_sub + date_jst` 計次、另有 `month_jst`）、`mock_interview_sessions`（會話列：id、`google_sub`、school_id、topic、rounds、status、`history_json`）、`mock_interview_token_usage`（站內每日 token 計數器，`CREATE TABLE IF NOT EXISTS`） |
| `migrations/0005_interview_submissions.sql` | Issue #25 Phase 3B：`interview_submissions`（投稿：`google_sub`、school_id、year、round、category、question、question_en、status `pending`／`approved`／`rejected`）、`mock_interview_grants`（核准投稿獎勵：`google_sub + month_jst + submission_id`，每篇＋5 場每月額度，`CREATE TABLE IF NOT EXISTS`） |
| `src/mock.js` | Issue #25 Phase 3A：`POST /api/prep/interview/mock`（start／answer）、`GET /api/prep/interview/usage`（會話制 quota：每日 1 場 AND 每月 3 場、每場 6 輪、Gemini 3.8 Flash＋thinkingBudget: 0、站內每日 token 上限 `MOCK_DAILY_TOKEN_CAP`） |
| `src/submissions.js` | Issue #25 Phase 3B：面試投稿＋審核（`POST /api/prep/interview/submissions`、`GET` 公開已核准／`mine`、`POST /:id/review`，管理員 allowlist `ADMIN_GOOGLE_SUBS`，核准寫入獎勵列；`getMonthlyBonus` 供 mock.js 讀取當月獎勵場次） |
| `migrations/0006_research_topics_usage.sql` | Issue #76：`research_topic_usage`（每日 3 次 AND 每月 10 次計次）、`research_topic_token_usage`（站內每日 token 計數器）；只存計數器，履歷原文絕不進 D1 |
| `src/research.js` | Issue #76：`POST /api/prep/research-topics`（履歷／經歷文字 → 3–5 個研究主題方向；教授僅引用 `faculty_papers.json`、課程僅引用 `curriculum.json`，allowlist grounded 校驗；Gemini 3.8 Flash＋thinkingBudget: 0、站內每日 token 上限 `RESEARCH_DAILY_TOKEN_CAP`） |
| `src/reports.js` | Issue #103：AI 報告保存＋完成寄信（`ai_reports` 表，3 種報告皆存、自動寄信只開 mock_summary、90 天保留＋手動刪除；`GET/DELETE /api/prep/reports[/:id]`，他人報告一律 404） |
| `src/research.test.js` | Issue #76：研究主題方向測試（401／403／400／429 日／月／站內 token＋非阻塞告警／502 不計用量／捏造教授・論文・課程丟棄／履歷不進 D1） |
| `src/mock.test.js` | Issue #25 Phase 3A：模擬口試測試（401／400／429 日／月／站內 token／6 輪上限／502 不計用量／金鑰走 header／thinkingBudget 0／獎勵計入每月額度） |
| `src/submissions.test.js` | Issue #25 Phase 3B：投稿＋審核測試（401／400 驗證／consent 門檻／個資欄位拒絕／公開讀只見 approved／mine 只見自己的／審核 403／409 防重複發獎） |
| `src/index.js` | 進入點：HTTP 路由、Google OAuth、訂閱 API、排程 `scheduled`、D1 / Resend I/O |
| `src/core.js` | 純邏輯層（無 I/O）：JST、篩選、事件產生、JWT、JWKS 驗證、信件組裝、prep 進度格式驗證、教授配對請求校驗／提示詞／grounded 驗證 |
| `src/professors.test.js` | Issue #24 Phase 2：`POST /api/prep/professors/match` 測試（401／400／429／502、grounded 過濾捏造、撤銷拒絕、Cache API 快取） |
| `src/prep.test.js` | Issue #23 Phase 1：GET / PUT `/api/prep/progress` 測試（格式驗證、500 筆上限、撤銷拒絕） |
| `src/core.test.js` | 篩選 / JST / 事件 / 額度 / 信件測試 |
| `src/auth.test.js` | JWT 雙密鑰輪換、撤銷、Google id_token 驗證測試 |
| `src/scheduled.test.js` | 排程端到端測試（記憶體 fake D1 + mock fetch） |
| `src/api.test.js` | 訂閱 API 測試（真實 fetch handler + fake D1 + 簽發 JWT） |
| `TESTS.md` | 測試如何跑、覆蓋範圍、最近一次結果、未驗證清單與已知限制 |

純 JavaScript，無 TypeScript、無外部 npm 套件，只用 Workers 標準 Web API
（WebCrypto、fetch、`crypto.getRandomValues` / `randomUUID`）。

## 資料庫 Schema（D1 / SQLite，`migrations/0001_init.sql`～`0006_research_topics_usage.sql`）

| 表 | 用途 |
|---|---|
| `subscriptions` | 訂閱主表：`google_sub`（UNIQUE）、`email`（UNIQUE）、`locale`（`zh-Hant`／`en`）、`status`（`active`／`paused`／`unsubscribed`）、`session_version`（JWT 撤銷用）、`filters_json`、`unsubscribe_token`（RFC 8058 一鍵退訂）、`unsubscribed_at` |
| `notification_logs` | 寄信紀錄與冪等去重：`(subscription_id, school_id, event_type, target_date)` 唯一鍵；`event_type` 為 `T30`／`T7`／`T1`／`NEW_SCHOOL`／`DEADLINE_CHANGED`；`status` 為 `sent`／`failed` |
| `school_snapshots` | 學校資料快照：每校排序後的 `deadline_dates` JSON 與 `status`，用於偵測新學校與截止日異動 |
| `prep_progress` | Issue #23 Phase 1：使用者材料進度，主鍵（`google_sub`、`school_id`、`item_id`）；`status` 為 `todo`／`doing`／`done`，每帳號最多 500 筆 |
| `professor_match_usage` | Issue #24 Phase 2：教授配對用量，主鍵（`google_sub`、`date_jst`）；`count` 為當日已用次數，上限 5 次／人／天，只有 Gemini 成功呼叫才計次 |
| `mock_interview_usage` | Issue #25 Phase 3A：模擬口試會話計次，主鍵（`google_sub`、`date_jst`）；`month_jst` 供月用量加總；上限每日 1 場 AND 每月 3 場（每月上限另加核准投稿獎勵場次），開場即計次 |
| `mock_interview_sessions` | Issue #25 Phase 3A：模擬口試會話列：id、`google_sub`、school_id、topic、rounds（已出題數）、status（`active`／`done`）、`history_json`（最近對話歷程）、created_at；每場上限 6 輪 |
| `mock_interview_token_usage` | Issue #25 Phase 3A：站內每日 token 計數器，主鍵 `date_jst`；超 `MOCK_DAILY_TOKEN_CAP`（預設 200,000 token／天）時模擬口試回 429 |
| `interview_submissions` | Issue #25 Phase 3B：面試投稿，`google_sub`、school_id、year、round、category（`general`／`school`／`followup`）、question、question_en、status（`pending`／`approved`／`rejected`，預設 `pending`）、created_at、reviewed_at；只保存去識別化內容，不收姓名／公司等個資欄位 |
| `mock_interview_grants` | Issue #25 Phase 3B：核准投稿獎勵，主鍵（`google_sub`、`month_jst`、`submission_id`）；`bonus_sessions` 預設 5，歸屬核准當下的 JST 年月 |

## API 一覽（Base URL `https://mba-api.vestential.com`）

| Method & Path | 說明 |
|---|---|
| `GET /api/health` | `{ ok, lastRunAt, activeSubscribers }`，不含個資 |
| `GET /api/auth/google/start?returnTo=...` | OAuth 起點：state + PKCE，僅允許相對路徑 `returnTo` |
| `GET /api/auth/google/callback` | 驗 state / PKCE / id_token（WebCrypto 驗 Google JWKS RS256 簽章），簽發 30 天 HS256 Session JWT（HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com） |
| `POST /api/auth/logout` | `session_version + 1` 作廢舊票，清除 Cookie |
| `GET /api/subscriptions/me` | 讀取登入狀態與訂閱（每次驗票核對 `jwt.sv === db.session_version`） |
| `PUT /api/subscriptions/me` | 建立或更新訂閱；`body.status` 為 `active`／`paused`／`unsubscribed`（未傳預設 `active`，非法值回 400）；首次轉為 `active` 寄 1 封啟用確認信 |
| `GET /api/prep/progress` | Issue #23 Phase 1：讀取自己的材料進度，`{ todayJst, items: [{ schoolId, itemId, status, updatedAt }] }`（todayJst 為 JST 今日，供前端算倒數） |
| `PUT /api/prep/progress` | Issue #23 Phase 1：單項 upsert `{ schoolId, itemId, status }`；只做格式驗證（id 須合 `/^[a-z0-9][a-z0-9_-]{0,63}$/`、`status ∈ {todo, doing, done}`，不合法回 400），每帳號最多 500 筆（新增超過回 409 `prep_progress_limit`，更新既有項目不受限） |
| `POST /api/prep/professors/match` | Issue #24 Phase 2：教授論文相關度配對，body `{ topic, schoolIds? }`（`topic` 必填、非空、上限 500 字；`schoolIds` 省略代表全部 4 校）。流程：驗 Session（未登入 401）→ 校驗 body（400）→ 查 D1 用量，達每日 5 次回 429（body 含 `remainingToday: 0`）→ Cache API 取 `faculty_papers.json`（10 分鐘快取）→ 呼叫 Gemini 3.8 Flash 做關鍵字轉換＋排序＋研究計畫切入角度（失敗回 502 且不計用量）→ grounded 驗證（LLM 回傳的教授與論文必須能在 `faculty_papers.json` 找到，捏造者與實務家一律丟棄）→ 回傳 `{ matches: [{ schoolId, nameJa, nameEn, title, field, relevance, angle, papers: [{ title, year, doi, url, source }] }], remainingToday, disclaimer }`；`disclaimer` 依訂閱者語系取繁中或英文固定文字 |
| `POST /api/prep/research-topics` | Issue #76：履歷／經歷 → AI 研究主題方向，body `{ resumeText, schoolId?, keywords?, locale? }`（`resumeText` 必填、20–5,000 字；PDF／TXT 抽字在瀏覽器端完成，伺服器只收編輯確認後的純文字，原文不落盤、不進 D1）。流程：驗 Origin＋Session（403／401）→ 校驗 body（400，未知 `schoolId` 亦 400）→ 日 3 次／月 10 次額度與站內 token 上限（429，token 告警非阻塞）→ 抓 `schools.json`＋`faculty_papers.json`＋`curriculum.json`（Cache API 10 分鐘，失敗降級）→ Gemini 3.8 Flash＋thinkingBudget: 0 產出 3–5 主題（失敗／格式不符回 502 且不計用量）→ 結構校驗＋allowlist grounded（捏造教授／論文／課程丟棄）→ 成功才計次，回傳 `{ topics: [{ title, background, researchQuestion, professors, courses, interviewFollowUps }], remainingToday, remainingMonth, disclaimer }`；用量上報 agent `research-topics` |
| `POST /api/prep/interview/mock` | Issue #25 Phase 3A：AI 模擬口試。`{ action:'start', schoolId, researchTopic? }` 開場（第一題取自 `interview.json` 題庫：該校 `schoolQuestions` 有題先用，否則通用題；開場即消耗 1 場額度）→ 回 `{ sessionId, question, round:1, maxRounds:6, remainingToday, remainingMonth }`；`{ action:'answer', sessionId, answer }` 續輪（伺服器端以會話列強制上限 6 輪，超了回 400；每輪 Gemini 依學校面試形式＋研究主題＋最近 3 輪歷程生成一道追問＋簡短回饋，第 6 輪給總結）→ 回 `{ question\|null, feedback, round, maxRounds, done, summary? }`。額度每日 1 場 AND 每月 3 場同時成立（每月上限另加核准投稿獎勵，每篇＋5 場），超了回 429；站內每日 token 超 `MOCK_DAILY_TOKEN_CAP`（預設 200,000）回 429；Gemini 失敗回 502 且不扣輪次、不計用量；模型 gemini-3.8-flash＋thinkingBudget: 0；用量經 `reportUsageToControlCenter` 上報（agent `mock-interview`） |
| `GET /api/prep/interview/usage` | Issue #25 Phase 3A：讀取模擬口試剩餘額度 `{ remainingToday, remainingMonth, bonusMonth, dailyLimit:1, monthlyLimit:3 }`（未登入 401） |
| `POST /api/prep/interview/submissions` | Issue #25 Phase 3B：匿名面試投稿（需 Google 登入；未登入 401）。body `{ schoolId, year, round, category, question, questionEn?, consent }`（category 為 `general`／`school`／`followup`；question 1–500 字；`consent` 必須為 `true`，代表同意 CC BY-NC 站內非商業展示）；姓名／公司等個資欄位傳入即整筆回 400，不寫入 D1；成功回 201，status 一律 `pending` |
| `GET /api/prep/interview/submissions?schoolId=` | Issue #25 Phase 3B：公開讀已核准投稿（免登入），只回 `approved`，欄位 id／schoolId／year／round／category／question／questionEn／createdAt，不含投稿者識別；單次上限 100 筆 |
| `GET /api/prep/interview/submissions/mine` | Issue #25 Phase 3B：讀取自己的投稿含 status（`pending`／`approved`／`rejected`）與 reviewedAt（未登入 401） |
| `POST /api/prep/interview/submissions/:id/review` | Issue #25 Phase 3B：人工審核。Session 認證＋管理員 allowlist（env `ADMIN_GOOGLE_SUBS`，逗號分隔的 google_sub；未設定時一律 403）；body `{ status:'approved'\|'rejected' }`；核准時寫入獎勵列（當月＋5 場），回 `{ id, status, bonusGranted: 5, monthJst }`；已審核過再審回 409 |
| `POST /api/subscriptions/unsubscribe?token=...` | RFC 8058 一鍵退訂（免登入、免 Origin） |
| `GET /api/subscriptions/unsubscribe?token=...` | 302 導向靜態確認頁（防郵件掃描器預載誤觸） |

CORS 只允許 `https://mba.vestential.com`（`Allow-Credentials: true`）；
所有寫入端點（除 RFC 8058 退訂外）檢查 `Origin === https://mba.vestential.com`。

### 已採納的邊緣方案（callback 即 upsert）

`callback` 時即 upsert 一列 `subscriptions`（`status='unsubscribed'`、
`filters_json` 為 §四預設值、`session_version=1`），`PUT /me` 再將其轉為
`active`。如此登出／撤銷在訂閱建立前也能生效，且 `status != 'active'` 的
使用者絕對不會收到信（排程只讀 `status='active'`）。

### 排程（Cron，UTC 書寫）

- 主班 `30 23 * * *`（08:30 JST）、備援班 `30 3 * * *`（12:30 JST）。
- 抓 `https://mba.vestential.com/data/schools.json`，逾時 10 秒、重試 3 次
  （間隔 0s / 5s / 15s）；仍失敗或筆數 `< 15` 則寄告警至 `mba@vestential.com` 並中止。
- T-30 / T-7 / T-1 逐校遍歷 `deadlineDates` 每一個日期，各自獨立 `target_date`；
  首次快照不群發；同訂閱者同日合併為 1 封 Daily Digest
  （排序 T1 → T7 → T30 → DEADLINE_CHANGED → NEW_SCHOOL）。
- 冪等只排除 `status='sent'`，`failed` 可由備援班重試。
- 今日已寄數以 `COUNT(DISTINCT provider_msg_id)` 計算（實際 Digest 封數，
  非事件筆數）；剩餘額度為 `max(0, 95 - 今日已寄)`。
- Resend 免費額度 100 封/天、3,000 封/月；`active ≥ 80` 人或當日 `≥ 80` 封即告警；
  單日待發超過 95 封時按 T1 優先寄前 95 封，其餘記 `failed` 並告警。

## 部署 Secret 清單（只列名稱與取得途徑，不寫值）

**絕對不要把以下任何值寫進 repo、issue 留言或對話紀錄。**

| Secret 名稱 | 取得途徑 | 用途 |
|---|---|---|
| `RESEND_API_KEY` | Resend 後台：先驗證網域 `mba.vestential.com`，再建立 API Key | 經 Resend 寄信 |
| `GOOGLE_CLIENT_ID` | Google Cloud Console → APIs & Services → Credentials → 建立 OAuth 2.0 Web Client | Google 登入 |
| `GOOGLE_CLIENT_SECRET` | 同上（與 Client ID 同一組憑證） | 交換 authorization code |
| `SESSION_SECRET` | 本機產生 64 bytes 隨機 hex（例如 `openssl rand -hex 64`），`wrangler secret put SESSION_SECRET` | 簽發／驗證 Session JWT |
| `SESSION_SECRET_PREV` | 輪換時才需要：把舊 `SESSION_SECRET` 移過來，僅供驗證舊票 | 無停機輪換（30 天後移除） |
| `GEMINI_API_KEY` | Google AI Studio（aistudio.google.com）建立 API Key，`wrangler secret put GEMINI_API_KEY` | 教授配對與模擬口試端點呼叫 Gemini 3.8 Flash（關鍵字轉換＋排序／模擬追問＋回饋）；未設定時配對與模擬端點回 502 |
| `ADMIN_GOOGLE_SUBS` | 部署方填入 Roy 的 google_sub（多人時逗號分隔），`wrangler secret put ADMIN_GOOGLE_SUBS` | Issue #25 Phase 3B：面試投稿人工審核 allowlist；未設定時審核端點一律 403（投稿與公開讀不受影響） |
| `AI_CONTROL_INTERNAL_API_KEY` | 選填；取自 Azure Key Vault `kv-aicontrol-roy`（`AI-CONTROL-INTERNAL-API-KEY`），`wrangler secret put AI_CONTROL_INTERNAL_API_KEY` | 背景上報教授配對與模擬口試的 Gemini Token 用量至 `AI_CONTROL_USAGE_URL`（`project: "jpmba"`、`agent: "professor-match"`／`"mock-interview"`）；未設定時自動略過，不影響配對與模擬 |

Google OAuth Client 設定：Authorized redirect URI 填
`https://mba-api.vestential.com/api/auth/google/callback`。

## 部署步驟

```bash
cd worker
wrangler d1 migrations apply mba-db --remote   # 正式環境 D1（不加 --remote 只套用到本地模擬）；首次建庫才需先跑 wrangler d1 create mba-db，再把 database_id 填入 wrangler.toml
wrangler secret put RESEND_API_KEY
wrangler secret put GOOGLE_CLIENT_ID
wrangler secret put GOOGLE_CLIENT_SECRET
wrangler secret put SESSION_SECRET
wrangler secret put GEMINI_API_KEY   # Issue #24 Phase 2：教授配對端點用；未設定時 POST /api/prep/professors/match 回 502
wrangler deploy
```

`wrangler d1 migrations apply mba-db --remote` 會依序套用 `0001`–`0006`；
`0003_professor_match_usage.sql` 為 Issue #24 Phase 2 新增，套用前配對端點
查用量會失敗（D1 缺表）；`0004_mock_interview.sql` 與
`0005_interview_submissions.sql` 為 Issue #25 Phase 3 新增，套用前模擬口試與
投稿端點查用量／寫入會失敗（D1 缺表）。

另需一次性外部前置（規格 §八）：Cloudflare 綁定 `mba-api.vestential.com`
Worker Route；設定 `mba.vestential.com` 的 SPF / DKIM / DMARC；
Resend 驗證網域。測試細節與未驗證清單見 `TESTS.md`。

## 本地驗證

測試指令見 `TESTS.md`「如何跑測試」（Worker、爬蟲端注入、前端三組，單一來源）。

不需 wrangler、D1、Resend 或 Google 帳號。測試細節與未驗證清單見 `TESTS.md`。

## 設計決策（規格未明說、此處定案的部分）

1. **Session JWT payload**除規格要求的 `sub`、`sv` 外，另附 `email` / `name`
   （規格寫「含」，非「僅含」），供 `PUT /me` 在訂閱列遺失時可重建；驗票邏輯不變。
2. **退訂時同時 `session_version + 1`**，立即作廢該帳號的登入票。
3. **GET 退訂導向**：`${SITE_ORIGIN}/manage/?unsubscribe=confirm&token=...`，
   由 Phase 4 前端在 `/manage/` 提供確認頁並以 POST 完成退訂。
4. **Welcome 信寄送失敗不影響訂閱建立**（PUT 仍回 200，只記 log），避免
   Resend 瞬斷擋住使用者訂閱。
5. **抓取重試語意**：初次 + 3 次重試共 4 次嘗試，重試間隔 0s / 5s / 15s。
6. **`GET /me` 回傳的 `subscription`**：含 `unsubscribed` 狀態的列（前端據此
   顯示「已退訂，可重新訂閱」）；`unsubscribe_token`、`session_version`
   絕不經 API 回傳。
7. **D1 外鍵**：D1 預設不強制執行外鍵，`ON DELETE CASCADE` 僅作語意宣告；
   刪除訂閱時應由程式面處理關聯紀錄（目前無刪除訂閱的 API，只有退訂改狀態）。
8. **教授配對 grounded 驗證**（Issue #24 Phase 2，Roy review #24 建議 4）：
   LLM 回傳的教授與論文一律以 `(schoolId, nameJa)` 與論文標題精確比對
   `faculty_papers.json`，找不到就丟棄；實務家（`practitioner=true`）連
   提示詞都不列入，絕不出現在論文推薦中；`relevance` 非
   `high`／`medium`／`low` 時降級為 `low`；`schoolId` 缺失時只接受
   `nameJa` 全域唯一的比對，同名多人不採認。回傳的論文欄位（標題、年份、
   DOI、連結、來源）全部取自資料檔，LLM 只提供排序與 `angle` 文字。
9. **教授配對用量只在 Gemini 成功時計次**：`faculty_papers.json` 抓取失敗
   或 Gemini 失敗（回 502）都不寫 `professor_match_usage`；超限檢查在
   Gemini 呼叫之前，避免超限請求燒掉 LLM 額度。
10. **教授配對快取**：`faculty_papers.json` 優先走 Cache API（`caches.default`，
    10 分鐘）；Cache API 不可用時走模組級記憶體快取（同樣 10 分鐘 TTL），
    兩者皆保證不每次請求都抓外部檔。
