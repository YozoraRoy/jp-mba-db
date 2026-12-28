-- Issue #127 Phase 2：獎學金 digest（SCHOLARSHIP_T30 / SCHOLARSHIP_T7 /
-- SCHOLARSHIP_MONTHLY）。
-- notification_logs.event_type CHECK 擴充；SQLite 無法 ALTER CHECK，
-- 採官方建議的 table rebuild（比照 0008）。
-- school_id 對獎學金事件為 sentinel 'scholarship:<id>'（月度整批
-- 'scholarship:monthly'），非真校 id；notification_logs 無指向 schools
-- 表的外鍵（school_id 為一般 TEXT），無需額外處理。
-- 驗收（deploy 時執行）：migration 前後 SELECT COUNT(*) FROM
-- notification_logs 筆數一致；UNIQUE(subscription_id, school_id,
-- event_type, target_date) 保留；既有索引（如有）重建。

CREATE TABLE notification_logs_new (
  id                TEXT PRIMARY KEY,
  subscription_id   TEXT NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
  school_id         TEXT NOT NULL,
  event_type        TEXT NOT NULL CHECK (event_type IN ('T30', 'T7', 'T1', 'OPEN_T3', 'NEW_SCHOOL', 'DEADLINE_CHANGED', 'EVENT_T7', 'EVENT_T1', 'SCHOLARSHIP_T30', 'SCHOLARSHIP_T7', 'SCHOLARSHIP_MONTHLY')),
  target_date       TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('sent', 'failed')),
  provider_msg_id   TEXT DEFAULT NULL,
  error_message     TEXT DEFAULT NULL,
  sent_at           TEXT NOT NULL,
  UNIQUE (subscription_id, school_id, event_type, target_date)
);

INSERT INTO notification_logs_new
  (id, subscription_id, school_id, event_type, target_date, status, provider_msg_id, error_message, sent_at)
  SELECT id, subscription_id, school_id, event_type, target_date, status, provider_msg_id, error_message, sent_at
  FROM notification_logs;

DROP TABLE notification_logs;
ALTER TABLE notification_logs_new RENAME TO notification_logs;
