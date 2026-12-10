# Worker — Japan MBA DB 訂閱通知 API（Issue #19 v2.1，Phase 1–3）

Cloudflare Workers + D1 + Resend + Google OAuth 2.0。規格見
Issue #19 comment #7577850705（§二、§三、§五、§六、§八）。
本目錄即 repo 內 `worker/` 的樣子：交由協調者統一開分支 / PR，**不要**自行寫入 GitHub。

## 檔案結構

| 檔案 | 說明 |
|---|---|
| `wrangler.toml` | Worker 設定：`name = "mba-api"`、D1 binding `DB`、Cron 兩班（UTC 書寫） |
| `migrations/0001_init.sql` | D1 遷移：`subscriptions` / `notification_logs` / `school_snapshots`（照規格 §三原樣） |
| `migrations/0002_prep_progress.sql` | Issue #23 Phase 1：`prep_progress`（主鍵 `google_sub + school_id + item_id`，`CREATE TABLE IF NOT EXISTS`） |
| `src/index.js` | 進入點：HTTP 路由、Google OAuth、訂閱 API、排程 `scheduled`、D1 / Resend I/O |
| `src/core.js` | 純邏輯層（無 I/O）：JST、篩選、事件產生、JWT、JWKS 驗證、信件組裝、prep 進度格式驗證 |
| `src/prep.test.js` | Issue #23 Phase 1：GET / PUT `/api/prep/progress` 測試（格式驗證、500 筆上限、撤銷拒絕） |
| `src/core.test.js` | 篩選 / JST / 事件 / 額度 / 信件測試 |
| `src/auth.test.js` | JWT 雙密鑰輪換、撤銷、Google id_token 驗證測試 |
| `src/scheduled.test.js` | 排程端到端測試（記憶體 fake D1 + mock fetch） |
| `test-run.log` | 最近一次 `node --test` 完整輸出 |
| `TESTS.md` | 改動摘要、測試結果、未驗證事項、部署前置 |

純 JavaScript，無 TypeScript、無外部 npm 套件，只用 Workers 標準 Web API
（WebCrypto、fetch、`crypto.getRandomValues` / `randomUUID`）。

## API 一覽（Base URL `https://mba-api.vestential.com`）

| Method & Path | 說明 |
|---|---|
| `GET /api/health` | `{ ok, lastRunAt, activeSubscribers }`，不含個資 |
| `GET /api/auth/google/start?returnTo=...` | OAuth 起點：state + PKCE，僅允許相對路徑 `returnTo` |
| `GET /api/auth/google/callback` | 驗 state / PKCE / id_token（WebCrypto 驗 Google JWKS RS256 簽章），簽發 30 天 HS256 Session JWT（HttpOnly; Secure; SameSite=Lax; Domain=.vestential.com） |
| `POST /api/auth/logout` | `session_version + 1` 作廢舊票，清除 Cookie |
| `GET /api/subscriptions/me` | 讀取登入狀態與訂閱（每次驗票核對 `jwt.sv === db.session_version`） |
| `PUT /api/subscriptions/me` | 建立或更新訂閱；首次轉為 `active` 寄 1 封啟用確認信 |
| `GET /api/prep/progress` | Issue #23 Phase 1：讀取自己的材料進度，`{ todayJst, items: [{ schoolId, itemId, status, updatedAt }] }`（todayJst 為 JST 今日，供前端算倒數） |
| `PUT /api/prep/progress` | Issue #23 Phase 1：單項 upsert `{ schoolId, itemId, status }`；只做格式驗證（id 須合 `/^[a-z0-9][a-z0-9_-]{0,63}$/`、`status ∈ {todo, doing, done}`，不合法回 400），每帳號最多 500 筆（新增超過回 409 `prep_progress_limit`，更新既有項目不受限） |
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
- Resend 免費額度 100 封/天、3,000 封/月；`active ≥ 80` 人或當日 `≥ 80` 封即告警；
  單日待發超過 95 封時按 T1 優先寄前 95 封，其餘記 `failed` 並告警。

## 部署前 Roy 要注入的 Secret（只列名稱與取得途徑，不寫值）

**絕對不要把以下任何值寫進 repo、issue 留言或對話紀錄。**

| Secret 名稱 | 取得途徑 | 用途 |
|---|---|---|
| `RESEND_API_KEY` | Resend 後台：先驗證網域 `mba.vestential.com`，再建立 API Key | 經 Resend 寄信 |
| `GOOGLE_CLIENT_ID` | Google Cloud Console → APIs & Services → Credentials → 建立 OAuth 2.0 Web Client | Google 登入 |
| `GOOGLE_CLIENT_SECRET` | 同上（與 Client ID 同一組憑證） | 交換 authorization code |
| `SESSION_SECRET` | 本機產生 64 bytes 隨機 hex（例如 `openssl rand -hex 64`），`wrangler secret put SESSION_SECRET` | 簽發／驗證 Session JWT |
| `SESSION_SECRET_PREV` | 輪換時才需要：把舊 `SESSION_SECRET` 移過來，僅供驗證舊票 | 無停機輪換（30 天後移除） |

Google OAuth Client 設定：Authorized redirect URI 填
`https://mba-api.vestential.com/api/auth/google/callback`。

## 部署步驟（Roy / 協調者執行，本 Worker 不代勞）

```bash
cd worker
wrangler d1 create mba-db          # 取得 database_id，填入 wrangler.toml（取代佔位符）
wrangler d1 migrations apply mba-db
wrangler secret put RESEND_API_KEY
wrangler secret put GOOGLE_CLIENT_ID
wrangler secret put GOOGLE_CLIENT_SECRET
wrangler secret put SESSION_SECRET
wrangler deploy
```

另需一次性外部前置（規格 §八）：Cloudflare 綁定 `mba-api.vestential.com`
Worker Route；設定 `mba.vestential.com` 的 SPF / DKIM / DMARC；
Resend 驗證網域。詳見 `TESTS.md`。

## 本地驗證

```bash
node --check src/index.js src/core.js
node --test src/core.test.js src/auth.test.js src/scheduled.test.js
```

不需 wrangler、D1、Resend 或 Google 帳號。測試細節與未驗證清單見 `TESTS.md`。

## 設計決策（規格未明說、此處定案的部分）

1. **Session JWT payload**除規格要求的 `sub`、`sv` 外，另附 `email` / `name`
   （規格寫「含」，非「僅含」），供 `PUT /me` 在訂閱列遺失時可重建；驗票邏輯不變。
2. **退訂時同時 `session_version + 1`**，立即作廢該帳號的登入票。
3. **GET 退訂導向**：`${SITE_ORIGIN}/manage/?unsubscribe=confirm&token=...`，
   由 Phase 4 前端在 `/manage/` 提供確認頁並以 POST 完成退訂（跨組介面，見 TESTS.md）。
4. **Welcome 信寄送失敗不影響訂閱建立**（PUT 仍回 200，只記 log），避免
   Resend 瞬斷擋住使用者訂閱。
5. **抓取重試語意**：初次 + 3 次重試共 4 次嘗試，重試間隔 0s / 5s / 15s。
6. **`GET /me` 回傳的 `subscription`**：含 `unsubscribed` 狀態的列（前端據此
   顯示「已退訂，可重新訂閱」）；`unsubscribe_token`、`session_version`
   絕不經 API 回傳。
7. **D1 外鍵**：D1 預設不強制執行外鍵，`ON DELETE CASCADE` 僅作語意宣告；
   刪除訂閱時應由程式面處理關聯紀錄（目前無刪除訂閱的 API，只有退訂改狀態）。
