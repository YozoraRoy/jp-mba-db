-- Issue #24 Phase 2：教授論文相關度分析 — 每人每日配對用量。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 主鍵 (google_sub, date_jst) 對齊 #19 命名（Roy review #23 缺口 3：
-- subscriptions 表無 user_id，Google 識別鍵為 google_sub，對應 Session JWT payload.sub）。
-- date_jst 為 JST 日期 YYYY-MM-DD（Worker todayJst() 算出，與提醒信同一基準）。
-- 每人每日上限 5 次（Roy review #24 comment 7579888073 建議 2），超限回 429；
-- 只有 Gemini 成功呼叫才計次（失敗回 502 不計）。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

CREATE TABLE IF NOT EXISTS professor_match_usage (
  google_sub TEXT NOT NULL,             -- Google 不可變使用者唯一 ID (OIDC sub)
  date_jst   TEXT NOT NULL,             -- JST 日期 YYYY-MM-DD
  count      INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0),
  PRIMARY KEY (google_sub, date_jst)
);
