-- Issue #25 Phase 3B：匿名面試題投稿＋人工審核＋核准獎勵。
-- 套用方式（Roy 部署時）：wrangler d1 migrations apply mba-db
-- 投稿閉環：匿名投稿表單（需 Google 登入防垃圾投稿，前台匿名顯示）
-- → D1 審核狀態 pending → 人工審核通過後才公開；每篇核准投稿，
-- 投稿者獲額外 5 場免費 AI 模擬口試（只加每月額度，每日 1 場不變）。
-- 版權與個資（Roy review #25 comment 7579893476 §2、§3）：
-- 投稿表單明示 CC BY-NC 站內非商業展示授權；人工審核時強制去識別化，
-- D1 僅保存去識別化後的內容；嚴禁自動爬取補習班／部落格／社群原文。
-- 識別鍵用 google_sub（對齊 #19 / #23 / #24 命名，subscriptions 表無 user_id）。
-- month_jst 為 JST 年月 YYYY-MM（Worker todayJst() 算出，與提醒信同一基準）。
-- CREATE TABLE IF NOT EXISTS 確保可重複執行。

CREATE TABLE IF NOT EXISTS interview_submissions (
  id          TEXT NOT NULL PRIMARY KEY,  -- crypto.randomUUID()
  google_sub  TEXT NOT NULL,              -- Google 不可變使用者唯一 ID (OIDC sub)；僅審核與 mine 端點使用，公開讀絕不回傳
  school_id   TEXT NOT NULL,              -- schools.json 的學校 id（格式驗證，不做存在性驗證，同 #23 prep_progress）
  year        INTEGER NOT NULL,           -- 投稿題目所屬年度（例如 2026）
  round       TEXT NOT NULL,              -- 梯次（例如「前期」「第1回」）
  category    TEXT NOT NULL CHECK (category IN ('general', 'school', 'followup')),
                                           -- 對齊 data/interview.json 通用題分類
  question    TEXT NOT NULL,              -- 題目本文（1–500 字，去識別化後內容）
  question_en TEXT,                       -- 英文版題目（可選）
  status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
  created_at  TEXT NOT NULL,              -- ISO 8601 UTC
  reviewed_at TEXT                        -- 審核時間 ISO 8601 UTC；pending 時為 NULL
);

-- 公開讀：只查 approved，依 school_id 篩選、新到舊排序。
CREATE INDEX IF NOT EXISTS idx_interview_submissions_public
  ON interview_submissions (school_id, status, created_at);
-- mine 端點：依投稿者查全部狀態。
CREATE INDEX IF NOT EXISTS idx_interview_submissions_mine
  ON interview_submissions (google_sub, created_at);

CREATE TABLE IF NOT EXISTS mock_interview_grants (
  google_sub     TEXT NOT NULL,           -- 獎勵歸屬的 Google sub
  month_jst      TEXT NOT NULL,           -- 獎勵月份 YYYY-MM（核准當下的 JST 年月）
  bonus_sessions INTEGER NOT NULL DEFAULT 5 CHECK (bonus_sessions > 0),
                                           -- 每篇核准投稿 +5 場（只加每月額度）
  submission_id  TEXT NOT NULL UNIQUE,    -- 來源投稿 id；UNIQUE 防重複核准重複發獎
  granted_at     TEXT NOT NULL,           -- ISO 8601 UTC
  PRIMARY KEY (google_sub, month_jst, submission_id)
);

-- 模擬口試 quota 讀取：依 (google_sub, month_jst) 加總當月獎勵場次。
CREATE INDEX IF NOT EXISTS idx_mock_interview_grants_month
  ON mock_interview_grants (google_sub, month_jst);
