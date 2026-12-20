-- Issue #110 第二期：說明會 digest（EVENT_T7 / EVENT_T1）。
-- notification_logs.event_type CHECK 擴充；一併補上 OPEN_T3（#73 已上線
-- 使用但 0001 的 CHECK 未含，insert 會被 D1 擋下）。
-- SQLite 無法 ALTER CHECK，採官方建議的 table rebuild。
-- target_date 對說明會事件編碼為 'YYYY-MM-DD#eventId'（同日多場各自去重）。

CREATE TABLE notification_logs_new (
  id                TEXT PRIMARY KEY,
  subscription_id   TEXT NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
  school_id         TEXT NOT NULL,
  event_type        TEXT NOT NULL CHECK (event_type IN ('T30', 'T7', 'T1', 'OPEN_T3', 'NEW_SCHOOL', 'DEADLINE_CHANGED', 'EVENT_T7', 'EVENT_T1')),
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
