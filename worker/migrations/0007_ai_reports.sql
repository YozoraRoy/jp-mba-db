-- Issue #103：AI 報告保存＋完成寄信通知。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 3 種報告（mock_summary / research_topics / professor_match）都存 ai_reports
-- 供站內「我的報告」回看；自動寄信只開 mock_summary（Roy 2026-12-16 定案）。
-- 隱私紅線：只存 AI 產出結果，履歷／經歷原文絕不寫入（research_topics payload
-- 不含 resumeText）；識別鍵用 google_sub（對齊 mock_interview_sessions 等表）。
-- 保留 90 天：expires_at = created_at + 90 天，由 runScheduled 每日清除到期列；
-- 使用者亦可手動 DELETE /api/prep/reports/:id。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

CREATE TABLE IF NOT EXISTS ai_reports (
  id           TEXT NOT NULL PRIMARY KEY, -- crypto.randomUUID()
  google_sub   TEXT NOT NULL,
  type         TEXT NOT NULL CHECK (type IN ('mock_summary', 'research_topics', 'professor_match')),
  school_id    TEXT,                      -- nullable（教授配對跨校時為 NULL）
  locale       TEXT NOT NULL DEFAULT 'zh-Hant' CHECK (locale IN ('zh-Hant', 'en')),
  payload_json TEXT NOT NULL,             -- AI 產出結果 JSON（不含履歷原文）
  created_at   TEXT NOT NULL,             -- ISO 8601 UTC
  expires_at   TEXT NOT NULL,             -- ISO 8601 UTC（created_at + 90 天）
  emailed_at   TEXT                       -- ISO 8601 UTC；NULL = 未寄／寄信失敗
);
CREATE INDEX IF NOT EXISTS idx_ai_reports_sub_created ON ai_reports(google_sub, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_reports_expires ON ai_reports(expires_at);
