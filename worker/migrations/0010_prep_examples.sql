-- Issue #183：個人化範例產生 — 用量計數器＋ai_reports 新類型。
-- 套用方式（部署時）：wrangler d1 migrations apply mba-db
-- 隱私紅線：履歷原文絕不寫入 D1；本 migration 只建計數器兩表，
-- ai_reports 只存 AI 產出。識別鍵 google_sub，日期 JST。
-- 配額：每人每日 8 次（分項每項 1 次）；站內每日 token 上限
-- env EXAMPLES_DAILY_TOKEN_CAP（預設 120,000，獨立於 research/mock）。

CREATE TABLE IF NOT EXISTS prep_example_usage (
  google_sub TEXT NOT NULL,
  date_jst   TEXT NOT NULL,
  count      INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0),
  PRIMARY KEY (google_sub, date_jst)
);

CREATE TABLE IF NOT EXISTS prep_example_token_usage (
  date_jst     TEXT NOT NULL PRIMARY KEY,
  total_tokens INTEGER NOT NULL DEFAULT 0 CHECK (total_tokens >= 0)
);

-- ai_reports.type CHECK 擴充 'prep_example'（SQLite 需重建表；保留既有列）。
CREATE TABLE IF NOT EXISTS ai_reports_new (
  id           TEXT NOT NULL PRIMARY KEY,
  google_sub   TEXT NOT NULL,
  type         TEXT NOT NULL CHECK (type IN ('mock_summary', 'research_topics', 'professor_match', 'prep_example')),
  school_id    TEXT,
  locale       TEXT NOT NULL DEFAULT 'zh-Hant' CHECK (locale IN ('zh-Hant', 'en')),
  payload_json TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  expires_at   TEXT NOT NULL,
  emailed_at   TEXT
);
INSERT OR IGNORE INTO ai_reports_new
  (id, google_sub, type, school_id, locale, payload_json, created_at, expires_at, emailed_at)
  SELECT id, google_sub, type, school_id, locale, payload_json, created_at, expires_at, emailed_at
  FROM ai_reports;
DROP TABLE ai_reports;
ALTER TABLE ai_reports_new RENAME TO ai_reports;
CREATE INDEX IF NOT EXISTS idx_ai_reports_sub_created ON ai_reports(google_sub, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_reports_expires ON ai_reports(expires_at);
