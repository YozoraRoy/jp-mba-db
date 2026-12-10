-- Issue #19 v2.1 §三：Cloudflare D1 / SQLite，極簡 3 表設計。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 注意：D1 不強制執行外鍵（需 PRAGMA foreign_keys = ON 才生效），
-- ON DELETE CASCADE 僅作語意宣告，刪除訂閱時仍應由程式面處理關聯紀錄。

-- 1. 訂閱主表（以 Google OIDC sub 為主識別）
CREATE TABLE subscriptions (
  id                TEXT PRIMARY KEY,              -- UUID v4
  google_sub        TEXT NOT NULL UNIQUE,          -- Google 不可變使用者唯一 ID (OIDC sub)
  email             TEXT NOT NULL UNIQUE,          -- Google 已驗證信箱（一律小寫）
  display_name      TEXT DEFAULT NULL,             -- Google 顯示名稱
  locale            TEXT NOT NULL DEFAULT 'zh-Hant' CHECK (locale IN ('zh-Hant', 'en')),
  status            TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'unsubscribed')),
  session_version   INTEGER NOT NULL DEFAULT 1,    -- 供登出與緊急撤銷 Session JWT 使用
  filters_json      TEXT NOT NULL,                 -- 篩選條件 JSON
  unsubscribe_token TEXT NOT NULL UNIQUE,          -- 長效高熵隨機 token（供 RFC 8058 一鍵退訂）
  unsubscribed_at   TEXT DEFAULT NULL,
  created_at        TEXT NOT NULL,
  updated_at        TEXT NOT NULL
);

CREATE INDEX idx_subscriptions_status ON subscriptions(status);

-- 2. 寄信紀錄與冪等去重表
CREATE TABLE notification_logs (
  id                TEXT PRIMARY KEY,
  subscription_id   TEXT NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
  school_id         TEXT NOT NULL,
  event_type        TEXT NOT NULL CHECK (event_type IN ('T30', 'T7', 'T1', 'NEW_SCHOOL', 'DEADLINE_CHANGED')),
  target_date       TEXT NOT NULL,                 -- 該具體輪次截止日 YYYY-MM-DD；NEW_SCHOOL 填 lastUpdated
  status            TEXT NOT NULL CHECK (status IN ('sent', 'failed')),
  provider_msg_id   TEXT DEFAULT NULL,             -- Resend 回傳 ID
  error_message     TEXT DEFAULT NULL,
  sent_at           TEXT NOT NULL,
  UNIQUE (subscription_id, school_id, event_type, target_date)
);

-- 3. 學校資料快照表（用於偵測新學校與截止日異動）
CREATE TABLE school_snapshots (
  school_id         TEXT PRIMARY KEY,
  deadline_dates    TEXT NOT NULL,                 -- JSON array 排序後字串，如 '["2026-12-14","2027-02-10"]'
  status            TEXT NOT NULL,
  last_seen_at      TEXT NOT NULL
);
