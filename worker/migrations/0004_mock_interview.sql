-- Issue #25 Phase 3（3A）：AI 模擬口試 — 會話制 quota、會話狀態、站內 token 計數器。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 識別鍵用 google_sub（對齊 #19，見 0003 範本）；日期皆為 JST（Worker todayJst() 算出）。
-- quota：每人每日 1 場 AND 每月 3 場同時成立（AND 解讀，待 Roy 複核）；
-- 會話本身在 start 時計次（start 不呼叫 Gemini，第一題取自題庫）；Gemini 失敗不扣輪次、不計 token。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

-- 會話計數：每人每天一列；月用量以 month_jst 加總（SUM(count)）。
CREATE TABLE IF NOT EXISTS mock_interview_usage (
  google_sub TEXT NOT NULL,             -- Google 不可變使用者唯一 ID (OIDC sub)
  date_jst   TEXT NOT NULL,             -- JST 日期 YYYY-MM-DD
  month_jst  TEXT NOT NULL,             -- JST 月份 YYYY-MM（月用量加總鍵）
  count      INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0),
  PRIMARY KEY (google_sub, date_jst)
);
CREATE INDEX IF NOT EXISTS idx_mock_usage_month ON mock_interview_usage(google_sub, month_jst);

-- 會話狀態：rounds 為已出題輪數（1–6），status active/done；
-- history_json 存對話歷程 [{ q, a, f }]，最後一筆 a 為 null 時代表待回答的當輪題目。
CREATE TABLE IF NOT EXISTS mock_interview_sessions (
  id           TEXT NOT NULL PRIMARY KEY, -- crypto.randomUUID()
  google_sub   TEXT NOT NULL,
  school_id    TEXT NOT NULL,
  topic        TEXT NOT NULL DEFAULT '',
  rounds       INTEGER NOT NULL DEFAULT 1 CHECK (rounds >= 1 AND rounds <= 6),
  status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'done')),
  history_json TEXT NOT NULL DEFAULT '[]',
  created_at   TEXT NOT NULL             -- ISO 8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_mock_sessions_sub ON mock_interview_sessions(google_sub, created_at);

-- 站內每日 token 總量上限計數器（env MOCK_DAILY_TOKEN_CAP，預設 200,000 token/天）：
-- 每次 Gemini 成功呼叫後累加 usageMetadata.totalTokenCount；超限回 429。
CREATE TABLE IF NOT EXISTS mock_interview_token_usage (
  date_jst     TEXT NOT NULL PRIMARY KEY, -- JST 日期 YYYY-MM-DD
  total_tokens INTEGER NOT NULL DEFAULT 0 CHECK (total_tokens >= 0)
);
