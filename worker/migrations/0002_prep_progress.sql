-- Issue #23 Phase 1：申請準備工作台 — 使用者逐項材料進度。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 主鍵 (google_sub, school_id, item_id) 對齊 #19 命名（Roy review #23 缺口 3：
-- subscriptions 表無 user_id，Google 識別鍵為 google_sub，對應 Session JWT payload.sub）。
-- item_id 為 canonical slug（application_form、statement_of_purpose 等，
-- 見 review 缺口 1），同校不得重複，下次爬蟲重跑保留既有 item_id 不洗掉進度。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

CREATE TABLE IF NOT EXISTS prep_progress (
  google_sub TEXT NOT NULL,             -- Google 不可變使用者唯一 ID (OIDC sub)
  school_id  TEXT NOT NULL,             -- schools.json 的學校 id
  item_id    TEXT NOT NULL,             -- 材料 canonical slug
  status     TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'doing', 'done')),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (google_sub, school_id, item_id)
);
