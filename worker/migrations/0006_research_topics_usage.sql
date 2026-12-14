-- Issue #76：履歷／經歷匯入 → AI 研究主題方向建議 — 用量計數器。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 隱私紅線：履歷／經歷原文絕不寫入 D1（只在請求記憶體內組 prompt 送 Gemini），
-- 本 migration 只建計數器兩表，不存任何使用者內容。
-- 識別鍵用 google_sub（對齊 #19，見 0003 範本）；日期皆為 JST（Worker todayJst()）。
-- quota：每人每日 3 次 AND 每月 10 次同時成立；只有成功回傳才計次（失敗 502 不計）。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

-- 會話計數：每人每天一列；月用量以 month_jst 加總（SUM(count)）。
CREATE TABLE IF NOT EXISTS research_topic_usage (
  google_sub TEXT NOT NULL,             -- Google 不可變使用者唯一 ID (OIDC sub)
  date_jst   TEXT NOT NULL,             -- JST 日期 YYYY-MM-DD
  month_jst  TEXT NOT NULL,             -- JST 月份 YYYY-MM（月用量加總鍵）
  count      INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0),
  PRIMARY KEY (google_sub, date_jst)
);
CREATE INDEX IF NOT EXISTS idx_research_usage_month ON research_topic_usage(google_sub, month_jst);

-- 站內每日 token 總量上限計數器（env RESEARCH_DAILY_TOKEN_CAP，預設 150,000 token/天）：
-- 每次 Gemini 呼叫後累加 usageMetadata.totalTokenCount；超限回 429。
CREATE TABLE IF NOT EXISTS research_topic_token_usage (
  date_jst     TEXT NOT NULL PRIMARY KEY, -- JST 日期 YYYY-MM-DD
  total_tokens INTEGER NOT NULL DEFAULT 0 CHECK (total_tokens >= 0)
);
