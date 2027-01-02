#!/usr/bin/env python3
"""
Vestential MBA 靜態網站產生器 (SSG)
- 讀取 data/schools.json 與 data/excluded_schools.json
- 產生獨立語系頁面：/index.html (en) 與 /zh-tw/index.html (zh-Hant)
- 產出包含真實 lastmod 之 sitemap.xml（不每次無關 Build 改寫為當天）
- 嚴格遵守 Unknown ≠ No、HSP/永住 2026-10-01 規則版本與 CNAME 保護
- Issue #19 Phase 4：首頁訂閱按鈕 + 確認 Modal、雙語 /manage/ 訂閱管理頁
  （noindex、不列入 sitemap.xml）；全站產出 HTML 嚴禁 localStorage / Date.now()
- Issue #145：首頁學費／生活成本（JASSO 2023 地區月額×修業月數，data/living_costs.json）
  ／總成本三欄＋表頭排序＋欄位設定 popover；欄位偏好是全站唯一 localStorage 例外
  （key mba-home-columns-v1，僅使用者修改後寫入，見 assets/js/main.js）
- Issue #23 Phase 1：雙語 /prep/ 申請準備工作台（noindex、不列入 sitemap.xml；
  倒數用 Worker 回傳的 todayJst 計算，嚴禁 localStorage / Date.now()）
- Issue #49：首頁新功能公告條＋雙語 /updates/ 更新日誌（公開可索引、列入 sitemap.xml；
  內容單一來源 data/updates.json，highlight.enabled=false 或檔案缺失時公告條不渲染）
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from content_pages import (
    PROGRAM_PAGE_IDS,
    REASON_LABELS,
    build_about_page,
    build_coe_guide,
    build_coe_student_visa_guide,
    build_english_mba_guide,
    build_excluded_programs_page,
    build_events_page,
    build_example_journey_guide,
    build_hsp_calculator_page,
    build_hsp_points_guide,
    build_mot_vs_mba_guide,
    build_no_exam_guide,
    build_program_page,
    build_pro_page,
    build_scholarships_page,
    build_timeline_guide,
    build_tokyo_mba_guide,
    build_tuition_ranking_guide,
    build_updates_page,
    is_program_complete,
    safe_relative_href,
)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SCHOOLS_PATH = DATA_DIR / "schools.json"
EXCLUDED_PATH = DATA_DIR / "excluded_schools.json"
# Issue #49：更新日誌與首頁公告條單一來源；檔案缺失時公告條不渲染、/updates/ 仍生成。
UPDATES_PATH = DATA_DIR / "updates.json"

# Issue #34 第 1 項：教授免責聲明單一來源（與 worker/src/core.js 共用）。
# 改字串只改 shared/professor_disclaimer.json；Worker 端以 JSON import 讀同一檔。
PROFESSOR_DISCLAIMER_PATH = ROOT / "shared" / "professor_disclaimer.json"
with PROFESSOR_DISCLAIMER_PATH.open(encoding="utf-8") as _disclaimer_file:
    PROFESSOR_DISCLAIMER = json.load(_disclaimer_file)
BASE_URL = "https://mba.vestential.com"

# Issue #19 Phase 4：訂閱 API（Cloudflare Worker）Base URL。
# 前端只透過 fetch（credentials: "include"）呼叫 Worker，不直接碰 D1 / Resend。
API_BASE = "https://mba-api.vestential.com"
# 未登入時暫存待訂閱篩選條件的 sessionStorage key（絕不用 localStorage）。
PENDING_SUB_KEY = "mba_pending_subscription_v1"

I18N_UI: dict[str, dict[str, Any]] = {
    "en": {
        "htmlLang": "en",
        "canonical": f"{BASE_URL}/",
        "title": "Japan MBA & MOT Programs | COE, Tuition & Admissions",
        "description": "Compare Japanese MBA and MOT programs for international students. Explore student visa COE eligibility, tuition, admission requirements and application deadlines.",
        "h1": "All-in-One Japan MBA & MOT Admissions Hub (COE Status Checked Per Program)",
        "desc": "Compare {total} programs — COE sponsorship officially confirmed for {coe_confirmed}, the rest flagged for advance confirmation — set deadline alerts, and calculate HSP points in one place.",
        "heroCtaMain": "Start comparing schools \u2193",
        "heroSubscribe": "Get free deadline alerts",
        "exampleJourneyCta": "See a 1-minute example journey",
        "prepExampleJourney": "Not ready to sign in? See the 1-minute example journey first \u2192",
        "heroBadgeUpdated": "Last updated",
        "trustBar": "{total} programs \u00b7 COE confirmed for {coe_confirmed} \u00b7 {open_noexam} no written exam \u00b7 {desig} designated schools \u00b7 HSP up to 45 pts",
        "hspSummary": "HSP academic points & PR rules",
        "regTitle": "Sign in free \u2014 your alerts follow your account",
        "regDesc": "Deadline alerts land in your inbox, and your subscription stays with your Google account on any device.",
        "regNote": "Coming soon: application material checklists & essay topic bank.",
        "lastUpdatedPrefix": "Last Updated: ",
        "hspBoxHtml": (
            '<strong>HSP (1-b) Academic Points vs. Permanent Residency (PR) Rules:</strong> '
            'Professional degrees from MEXT-accredited MBA/MOT schools count for <strong>25 pts</strong> (general Master\'s: <strong>20 pts</strong>), '
            'plus <em>Japanese Graduate Completion (+10)</em> and <em>MOJ Designated University (+10)</em> — up to <strong>45 academic points</strong> '
            '(note: this is the <em>academic category cap</em>, not the 70/80-pt HSP total score threshold which also includes age, work experience, and salary). '
            '<div class="hsp-meta">'
            '<strong>2026/10/01 PR Guideline Revision:</strong> Under Japan\'s Immigration Services Agency (ISA) revised PR guidelines '
            '(effective Oct 1, 2026): filings up to 2026/03/31 follow prior rules; 2026/04/01–2027/03/31 follow the 2026/02/24 guidelines '
            '(with revised income rules from 2026/10/01); filings from 2027/04/01 onward apply the full 2026/10/01 guidelines. '
            'An MBA or 80 HSP points does not guarantee PR approval. '
            'Official ISA sources: '
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_index.html" target="_blank" rel="noopener noreferrer">HSP System</a> · '
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">ISA Q&amp;A (Apr 2026)</a> · '
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">Points Table</a> · '
            '<a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">PR Revision (Oct 2026)</a>.'
            '</div>'
        ),
        "lblSearch": "Keyword Search (School / City / Focus)",
        "searchPlaceholder": "e.g. Tokyo, National, MOT, 1-yr...",
        "lblLang": "Teaching Language",
        "langOpts": [("all", "All Languages"), ("日語", "Japanese-taught"), ("全英語", "English-taught")],
        "lblStatus": "Admission Status",
        "statusOpts": [
            ("all", "All Statuses"),
            ("open_spring", "Spring (Apr) Intake Open"),
            ("open_fall", "Fall (Sep–Oct) / Rolling Open"),
            ("closed", "Closed (Reference for Next Cycle)"),
        ],
        "lblTrack": "Applicant Track",
        "trackOpts": [
            ("all", "All Tracks"),
            ("working", "Working Professionals (2+ yrs exp.)"),
            ("general", "General / Fresh Graduates"),
        ],
        "lblExam": "Written Exam Requirement",
        "examOpts": [("all", "All"), ("no", "No On-Campus Written Exam"), ("yes", "Written Exam / Essay Required")],
        "lblDesig": "MOJ Designated School (+10)",
        "desigOpts": [("all", "All"), ("yes", "Designated (+10 pts)"), ("no", "Non-designated (0 pts)")],
        "lblCoe": "Student Visa (COE) Status",
        "coeOpts": [("all", "All"), ("confirmed", "Official COE Confirmed"), ("check", "Confirm COE in Advance")],
        "lblInteraction": "Class Interaction",
        "interactionOpts": [("all", "All"), ("high", "High (discussion/case)"), ("medium", "Medium (mixed)"), ("low", "Low (lecture)"), ("unknown", "Not checked yet")],
        "badgeInteractionHigh": "Interaction: High",
        "badgeInteractionMedium": "Interaction: Medium",
        "badgeInteractionLow": "Interaction: Low",
        "lblSchedule": "Class Schedule",
        "scheduleOpts": [("all", "All"), ("daytime", "Weekday Daytime"), ("evening_weekend", "Evenings / Weekends"), ("mixed", "Daytime + Evenings/Weekends"), ("online", "Mostly Online"), ("unknown", "Not stated officially")],
        "badgeScheduleDaytime": "Weekday Daytime",
        "badgeScheduleEveningWeekend": "Evenings / Weekends",
        "badgeScheduleMixed": "Daytime + Evenings/Weekends",
        "badgeScheduleOnline": "Mostly Online",
        "badgeScheduleUnknown": "Schedule Not Stated",
        "scheduleSourceLabel": "Official schedule source ↗",
        "scheduleCheckedLabel": lambda d: f"Checked {d}",
        "lblSort": "Sort By",
        "sortOpts": [
            ("default", "Default Order"),
            ("deadlineAsc", "Deadline: Soonest First"),
            ("tuitionAsc", "Tuition: Low to High"),
            ("tuitionDesc", "Tuition: High to Low"),
            ("livingAsc", "Living Cost: Low to High"),
            ("livingDesc", "Living Cost: High to Low"),
            ("totalAsc", "Total Cost: Low to High"),
            ("totalDesc", "Total Cost: High to Low"),
            ("hspDesc", "HSP Points: High to Low"),
        ],
        "resetBtn": "Reset Filters",
        # Issue #19 Phase 4：訂閱（Modal / 管理頁）文案
        "subscribeBtn": "Subscribe to alerts",
        "subscribeBtnLogin": "Sign in to subscribe",
        "manageLink": "Manage my subscription",
        "subModalTitle": "Deadline alert subscription",
        "subModalDesc": "Get email reminders 30 / 7 / 1 day(s) before the deadlines of programs matching these filters, plus alerts for new programs and deadline changes. One subscription per Google account.",
        "subModalDescExisting": "Edit the filters or notification settings for your current subscription.",
        "subLblMode": "Match scope",
        "subModeFilters": "Programs matching these filters",
        "subModeSchools": "Only specific schools",
        "subLblSchools": "Schools",
        "subLblEvents": "Notify me about",
        "subEvT30": "30 days before a deadline",
        "subEvT7": "7 days before a deadline",
        "subEvT1": "1 day before a deadline",
        "subEvNew": "New programs added",
        "subEvChanged": "Deadline changes",
        "subEvOpenT3": "3 days before applications open",
        "subEvEvents": "Admission events (7 / 1 days before)",
        "subEvScholarships": "Scholarship hints (monthly + 30 / 7 days before a verified deadline)",
        "subSave": "Save subscription",
        "subSaving": "Saving…",
        "subSaved": "Subscription saved.",
        "subClose": "Close",
        "subPause": "Pause alerts",
        "subResume": "Resume alerts",
        "subUnsub": "Cancel subscription",
        "subUnsubConfirm": "Cancel this subscription? You will stop receiving all deadline alerts.",
        "subPickSchool": "Please select at least one school.",
        "subError": "Something went wrong. Please try again.",
        "subLoginFailed": "Google sign-in did not complete. Please try again.",
        "subSignedInAs": "Signed in as ",
        "subStatusPrefix": "Status: ",
        "subStatusActive": "Active",
        "subStatusPaused": "Paused",
        "subStatusUnsub": "Cancelled",
        "subManageTitle": "Manage Deadline Alerts",
        "subManageDesc": "View or change your deadline alert subscription, or cancel it. Sign in with Google to continue.",
        "subNotLoggedIn": "You are not signed in.",
        "subLoginBtn": "Sign in with Google",
        "headerSignIn": "Sign in",
        "headerMySub": "My subscription",
        "subLogoutBtn": "Sign out",
        "subLoading": "Loading…",
        "subNoSub": "You don't have an active subscription yet. Choose your filters below and save to start receiving alerts.",
        "subNote": "Alerts are sent from Vestential Japan MBA (notify@mba.vestential.com). You can unsubscribe anytime from any alert email or from this page.",
        # Issue #23 Phase 1：申請準備工作台 /prep/
        "prepNav": "Prep",
        "prepTitle": "Application Prep Dashboard",
        "prepDesc": "Track your target schools' deadlines, application materials and essay topics in one place. Sign in with Google to continue.",
        "prepNotLoggedIn": "You are not signed in.",
        "prepLoginPrompt": "Sign in to see your prep dashboard.",
        "prepEmptyTitle": "No target schools yet",
        "prepEmptyDesc": "Your prep dashboard follows your deadline-alert subscription. Pick your target schools first, then come back to track materials and essay topics.",
        "prepBrowseSchools": "Browse schools",
        "prepTimelineTitle": "Application calendar (countdown plan)",
        "prepTimelineDesc": "Suggested preparation milestones counted back from each target school's deadlines. These are planning suggestions, not official dates — always follow the school's admission guidelines.",
        "prepNoDeadlines": "No deadlines on record for your target schools yet, so no calendar milestones can be shown. Pick schools with published deadlines, or use the general shipping guide below.",
        "prepMaterialsTitle": "Application materials",
        "prepPendingData": "Materials being compiled — check back after the next crawl.",
        "prepTopicsTitle": "Essay topic bank",
        "prepFilterSchool": "School",
        "prepFilterYear": "Year",
        "prepFilterRound": "Round",
        "prepAll": "All",
        "prepTodo": "Not started",
        "prepDoing": "In progress",
        "prepDone": "Done",
        "prepNextTodo": "Next up",
        "prepRequired": "Required",
        "prepOptional": "Optional",
        "prepOriginal": "Original required",
        "prepTranslation": "Translation required",
        "prepCopies": lambda n: "1 copy" if n == 1 else f"{n} copies",
        "prepProgress": lambda d, t: f"{d}/{t} done",
        "prepDaysLeft": lambda d: "Due today" if d == 0 else f"{d} days left",
        "prepClosed": "This round has closed",
        "prepSaveFailed": "Save failed — reverted. Please try again.",
        "prepNoTopics": "No topics for this filter yet.",
        "prepWordLimit": lambda n: f"Word limit: {n}",
        "prepCatStatement": "Statement of Purpose",
        "prepCatResearch": "Research Plan",
        "prepCatEssay": "Essay",
        "prepCatOther": "Other",
        "prepPausedBadge": "Paused",
        "prepSchoolsTitle": "Target schools",
        "prepRemoveSchool": "Remove subscription",
        "prepRemoveSchoolConfirm": "Remove {name} from your subscription? You will no longer receive deadline alerts for this school.",
        "prepRemoveLastConfirm": "{name} is your last subscribed school. Removing it will cancel your whole subscription and stop all deadline alerts. Continue?",
        "prepRemoved": "Removed {name} from your subscription.",
        "prepUnsubscribed": "Subscription cancelled. You will no longer receive deadline alerts.",
        "prepFiltersModeNote": "Your subscription uses filter conditions, so schools cannot be removed one by one here.",
        "prepManageFilters": "Adjust filters in subscription management",
        "prepCancelAll": "Cancel entire subscription",
        "prepCancelAllConfirm": "Cancel your entire subscription? You will stop receiving all deadline alerts.",
        "prepCommonTitle": "Common materials",
        "prepCommonDesc": "Materials needed by two or more of your target schools, grouped in one place. Changing a status here updates every school that needs it; check each school's own checklist for format differences.",
        "prepCommonSchools": "Needed by {n} schools",
        "prepCommonRequiredAll": "Required by all",
        "prepCommonRequiredSome": "Required by some schools",
        "prepCommonMaxCopies": "Up to {n} copies",
        "prepOverviewTitle": "Overview",
        "prepOverallLabel": "Overall progress",
        "prepNextDeadlineLabel": "Next deadline",
        "prepMaterialsLabel": "Materials done",
        # Issue #40：學校選擇器＋單校分頁（方案 A）
        "prepTabMaterials": "Checklist",
        "prepTabCurriculum": "Curriculum",
        "prepTabProfessors": "Professors",
        "prepTabTopics": "Essay topics",
        "prepTabInterview": "Interview",
        # Issue #75：課程講義分頁
        "prepCurrPending": "Curriculum summary in preparation — please refer to the official program page.",
        "prepCurrStale": "Source year is older; update in progress.",
        "prepCurrReqLabel": "Graduation requirements",
        "prepCurrAreasLabel": "Core areas",
        "prepCurrSourceLabel": "Official curriculum / pamphlet",
        "prepCurrCatRequired": "Required",
        "prepCurrCatReqElective": "Required Elective",
        "prepCurrCatElective": "Elective",
        "prepCurrCatCore": "Core / Foundational",
        "prepCurrCatSeminar": "Seminar / Project",
        "prepCurrCatUnspecified": "Category unspecified",
        "prepSelectHint": "Select a school below to view its checklist, professors, essay topics and interview questions.",
        "prepInterviewGenericTitle": "General interview questions",
        "prepInterviewPending": "Interview questions being compiled — check back after the next update.",
        "prepInterviewFollowUps": "Follow-ups",
        # Issue #40 fix：面試分頁讀 schoolQuestions（契約欄位）並顯示面試形式摘要
        "prepInterviewFormat": "Interview format",
        "prepInterviewMode": "Format",
        "prepInterviewModeOnsite": "On-site",
        "prepInterviewModeOnline": "Online",
        "prepInterviewModeBoth": "Online or on-site",
        "prepInterviewDuration": "Duration",
        "prepInterviewDurationTemplate": "{d} min",
        "prepInterviewLanguage": "Language",
        "prepInterviewParticipants": "Interviewers",
        "prepInterviewKeyPoints": "Key points",
        # Issue #25 Phase 3：AI 模擬口試＋面試題目投稿（/prep/ 面試分頁）
        "mockTitle": "AI mock interview",
        "mockDesc": "Practice with an AI interviewer: 6 rounds per session, 1 session per day and up to 3 per month. Each approved question submission earns +5 sessions per month.",
        "mockNoData": "No interview data for this school yet, so the mock interview is not available.",
        "mockLogin": "Sign in to use the AI mock interview.",
        "mockQuotaTemplate": lambda t, m: f"{t} left today · {m} left this month",
        "mockBonusTemplate": lambda n: f"Including +{n} bonus sessions from approved submissions.",
        "mockTopicLabel": "Research topic (optional)",
        "mockTopicPlaceholder": "e.g. supply chain risk management (max 500 characters)",
        "mockStart": "Start mock interview",
        "mockStarting": "Starting…",
        "mockRoundTemplate": lambda n, m: f"Round {n} of {m}",
        "mockQuestionLabel": "Question",
        "mockAnswerLabel": "Your answer",
        "mockAnswerPlaceholder": "Type your answer…",
        "mockSend": "Send answer",
        "mockSending": "Sending…",
        "mockFeedbackLabel": "Feedback",
        "mockSummaryTitle": "Summary & advice",
        "mockDone": "Mock interview complete.",
        "mockNew": "Start a new session",
        "mockSpeak": "Read question aloud",
        "mockVoice": "Answer by voice",
        "mockVoiceListening": "Listening…",
        "mockEmptyAnswer": "Please type your answer first.",
        "mockLimit": "You have used up your mock interview sessions. Your daily quota resets tomorrow; your monthly quota resets next month.",
        "mockServiceError": "The mock interview is temporarily unavailable. Please try again later.",
        "mockSessionExpired": "Your session has expired. Please sign in again.",
        "mockSessionInvalid": "This mock session is no longer valid. Please start a new one.",
        "mockAnswerTooLong": "Your answer is over 1,000 characters. Please shorten it and send again.",
        # Issue #125：輸入框字數提示／即時計數／達上限與超上限紅字（zh 同步）
        "mockTopicHint": "Max 500 characters",
        "mockAnswerHint": "Max 1,000 characters per answer. Please answer as in an interview; instructions unrelated to the interview will be ignored.",
        "mockTopicTooLong": "Your research topic is over 500 characters. Please shorten it and try again.",
        "charCountTemplate": lambda n, m: f"{n} / {m} characters",
        "charAtLimitTemplate": lambda m: f"You have reached the {m}-character limit; anything beyond it will not be sent.",
        "charOverLimitTemplate": lambda m: f"You are over the {m}-character limit. Please shorten it before sending.",
        # Issue #103: AI report saving + completion email
        "mockEmailReport": "Email me the report link when finished",
        "reportsTitle": "My AI reports",
        "reportsDesc": "AI mock interview summaries, research-topic suggestions, professor matches and personalised examples are saved here for 90 days.",
        "reportsEmpty": "No saved reports yet. Finish a mock interview, research-topic run or professor match and it will appear here.",
        "reportsLoading": "Loading reports…",
        "reportsError": "Could not load reports. Please try again later.",
        "reportTypeMock": "Mock interview",
        "reportTypeResearch": "Research topics",
        "reportTypeProfessor": "Professor match",
        "reportView": "View",
        "reportDelete": "Delete",
        "reportDeleting": "Deleting…",
        "reportDeleted": "Report deleted.",
        "reportNotFound": "This report was not found. It may have expired or been deleted.",
        "reportBack": "Back to my reports",
        "subTitle": "Share an interview question",
        "subDesc": "Share a real question you were asked. Submissions are reviewed before publication; no personal information is collected.",
        "subLogin": "Sign in to share an interview question.",
        "subSchoolLabel": "School",
        "subYearLabel": "Year",
        "subRoundLabel": "Round",
        "subRoundPlaceholder": "e.g. 1st round",
        "subCategoryLabel": "Category",
        "subCatGeneral": "General",
        "subCatSchool": "School-specific",
        "subCatFollowup": "Follow-up",
        "subQuestionLabel": "Question",
        "subQuestionEnLabel": "Question (English, optional)",
        "subConsent": "I agree to share this question under a CC BY-NC licence, and confirm it contains no personal information.",
        "subConsentRequired": "Please agree to the CC BY-NC licence before submitting.",
        "subSubmit": "Submit for review",
        "subSubmitting": "Submitting…",
        "subPending": "Thank you! Your submission is pending review and will appear after approval.",
        "mockSubError": "Submission failed. Please try again.",
        "subQuestionTooLong": "The question is over 500 characters. Please shorten it and submit again.",
        "subQuestionHint": "Max 500 characters. Submissions are published after manual review; please do not include personal information, advertising, or code.",
        "subQuestionEnHint": "Max 500 characters",
        "subDailyLimit": "You have reached today's limit of 10 submissions. Please try again tomorrow.",
        "subMissing": "Please fill in the year, round, category and question.",
        "subCommunityTitle": "Community-submitted questions",
        "subCommunityBadge": "Community submission",
        "subMineTitle": "My submissions",
        "subStatusPending": "Pending review",
        "subStatusApproved": "Approved",
        "subStatusRejected": "Not approved",
        # Issue #24 Phase 2：教授論文相關度分析（/prep/ 教授區＋研究主題配對）
        "profTitle": "Professors",
        "profResearch": "Research faculty",
        "profPractitioner": "Practitioner faculty",
        "profPapers": "Recent works (last 5 years)",
        "profCinii": "CiNii-indexed work",
        "profNoPapers": "No works recorded in the last 5 years.",
        "profPendingData": "Faculty data being compiled — check back after the next crawl.",
        "profSubjects": "Courses",
        "profDataAsOf": lambda d: f"Faculty data as of {d}",
        "profDisclaimer": PROFESSOR_DISCLAIMER["en"],
        "profResearchmap": "researchmap profile",
        "profMatchTitle": "Research topic matching",
        "profMatchDesc": "Enter your research topic and we will rank matching professors with their real papers as evidence.",
        "profMatchPlaceholder": "e.g. supply chain risk management in the semiconductor industry",
        "profMatchScopeAll": "All 4 schools",
        "profMatchScopeTargets": "My target schools only",
        "profMatchBtn": "Find matching professors",
        "profMatchRunning": "Matching…",
        "profMatchRemaining": lambda n: f"{n} matches left today (5 per day)",
        "profMatchLimit": "You have used today's 5 matches. Please try again tomorrow.",
        "profMatchLogin": "Sign in to use research topic matching.",
        "profMatchNoResult": "No matching professor found for this topic. Try broader keywords.",
        "profMatchServiceError": "Matching is temporarily unavailable. Please try again later.",
        "profMatchAngle": "Research-plan angle",
        "profRelevanceHigh": "High relevance",
        "profRelevanceMedium": "Medium relevance",
        "profRelevanceLow": "Low relevance",
        # Issue #76：履歷／經歷匯入 → AI 研究主題方向建議
        "researchTitle": "Research topic directions from your experience",
        "researchDesc": "Paste a career summary or upload a resume (PDF/TXT) and AI will suggest 3–5 research topic directions linked to real professors and courses. Up to 3 per day, 10 per month.",
        "researchPrivacy": "Do not include personal information such as your name, contact details, or ID numbers. Files are read only in your browser — the file itself is never uploaded, and the text is not stored on our server. Review and edit the text below to remove anything personal before sending.",
        "researchResumeLabel": "Experience summary (editable preview, max 5,000 characters)",
        "researchResumePlaceholder": "e.g. Eight years in supply-chain management at a semiconductor equipment maker; led a dual-sourcing project that cut line stoppages by 60%…",
        "researchFileLabel": "Upload resume (PDF/TXT, text extracted in your browser)",
        "researchSchoolLabel": "Target school (optional)",
        "researchSchoolCross": "No specific school (cross-school directions)",
        "researchKeywordsLabel": "Industry / function keywords (optional)",
        "researchKeywordsPlaceholder": "e.g. supply chain, semiconductors, DX",
        "researchBtn": "Suggest research topics",
        "researchRunning": "Thinking…",
        "researchRemaining": lambda t, m: f"{t} left today · {m} left this month (3/day, 10/month)",
        "researchLimit": "You have used up your research-topic suggestions for now. The daily quota resets tomorrow; the monthly quota resets next month.",
        "researchLogin": "Sign in to use research topic suggestions.",
        "researchTooShort": "Please enter at least 20 characters of experience summary.",
        "researchTooLong": "Your text is over 5,000 characters. Please shorten it and try again.",
        "researchServiceError": "Research topic suggestions are temporarily unavailable. Please try again later.",
        "researchSessionExpired": "Your session has expired. Please sign in again.",
        "researchExtracting": "Extracting text in your browser…",
        "researchExtracted": lambda n: f"Extracted {n} characters. Please review and remove personal information before sending.",
        "researchExtractTruncated": "The extracted text was truncated to 5,000 characters. Please review and remove personal information before sending.",
        "researchFileError": "Could not read this file. Please upload a text-based PDF or TXT, or paste your summary instead.",
        "researchFileTooLarge": "File is over 5 MB. Please upload a smaller file or paste your summary instead.",
        "researchCharCount": lambda n: f"{n} / 5,000 characters",
        "researchBackground": "Link to your experience",
        "researchQuestionLabel": "Research question",
        "researchProfessors": "Matching professors",
        "researchCourses": "Related courses",
        "researchFollowUps": "Likely interview follow-ups",
        "researchPractitioner": "Practitioner faculty",
        "researchBringMock": "Practice in mock interview",
        "researchBrought": "Brought into the mock interview topic field below.",
        "researchDisclaimer": "AI-generated research directions are for brainstorming only. Base your plan on your real experience and each school's latest admissions guidelines; verify professors and courses on the official school pages before applying.",
        # Issue #183: personalised examples
        "examplesTitle": "Personalised application examples",
        "examplesDesc": "Upload a resume (PDF/TXT) or paste your experience, optionally pick a target school and keywords, then generate each example separately: interview self-introduction, written-exam question types, statement-of-purpose paragraph, and research-plan example. Up to 8 generations per day (each item counts as one).",
        "examplesResumeLabel": "Experience summary (editable preview, max 12,000 characters)",
        "examplesBtnSelfIntro": "Self-introduction script",
        "examplesBtnWrittenExam": "Written-exam question types",
        "examplesBtnMotivation": "Statement-of-purpose paragraph",
        "examplesBtnResearchPlan": "Research-plan example",
        "examplesRunning": "Generating…",
        "examplesRemaining": lambda n: f"{n} generations left today (8 per day)",
        "examplesLimit": "You have reached today's limit for personalised examples. Your form is kept — please try again tomorrow.",
        "examplesLogin": "Sign in to use personalised examples.",
        "examplesTooShort": "Please enter at least 20 characters of experience summary.",
        "examplesTooLong": "Your text is over 12,000 characters. Please shorten it and try again.",
        "examplesServiceError": "Example generation is temporarily unavailable. Your form is kept — please try again later.",
        "examplesExtractTruncated": "The extracted text was truncated to 12,000 characters. Please review and remove personal information before sending.",
        "examplesCharCount": lambda n: f"{n} / 12,000 characters",
        "examplesDisclaimer": "AI-generated reference only — not a guarantee of admission. Rewrite it from your real experience and follow each school's latest admissions guidelines.",
        "examplesWrittenNote": "These are common question types, not any school's official questions. Follow the admissions guidelines for the actual prompts and format.",
        "examplesSchoolFacts": "School facts (from this site's database)",
        "examplesTuition": "Tuition",
        "examplesDeadline": "Deadline",
        "examplesScript": "60–90 second script",
        "examplesStructureTips": "Structure tips",
        "examplesFollowUps": "Likely follow-ups & answer points",
        "examplesCautions": "Cautions",
        "examplesBefore": "Before matching (vague direction)",
        "examplesMain": "Main direction",
        "examplesAlternative": "Alternative",
        "examplesReason": "Why",
        "examplesTradeoff": "Trade-off",
        "examplesOutline": "Outline",
        "examplesSample": "Sample paragraph",
        "reportTypeExample": "Personalised example",
        "coeNotice": "※ Winter rounds announced in Feb have a tight 1.5–3 month COE timeline; verify enrollment timing with admissions before applying.",
        "thSchool": "University & Program",
        "thDeadline": "Deadlines & Status",
        "thSchedule": "Class Schedule",
        "thExam": "Screening & Exams",
        "thCoe": "Student Visa (COE)",
        "thTuition": "Est. Total Tuition",
        "thLiving": "Living Cost (Program)",
        "thTotal": "Total Cost",
        "thHsp": "HSP Academic Pts<br>(incl. Designated)",
        "thFocus": "Competition & Core Focus",
        "dlSchool": "University & Program",
        "dlDeadline": "Deadlines & Status",
        "dlSchedule": "Class Schedule",
        "dlExam": "Screening & Exams",
        "dlCoe": "Student Visa (COE)",
        "dlTuition": "Est. Total Tuition",
        "dlLiving": "Living Cost (Program)",
        "dlTotal": "Total Cost",
        "dlHsp": "HSP Academic Pts",
        # Issue #145：欄位設定 popover＋生活成本口徑
        "columnsBtn": "Columns",
        "columnsReset": "Reset to default",
        "columnsAlwaysShown": "always shown",
        "sortByLabel": lambda label: f"Sort by {label}",
        "livingSub": lambda region, monthly, months: f"{region} · ¥{monthly:,}/mo × {months} mo",
        "totalSub": "Tuition + living cost",
        "livingNoteTitle": "Living-cost basis (JASSO 2023) & regional breakdown",
        "livingBreakdownHeaders": ["Region", "Monthly", "Housing", "Food", "Commuting", "Utilities", "Insurance/medical", "Hobbies", "Other"],
        "livingSourceLabel": "Source: Study in Japan (JASSO) — Living Costs and Expenses ↗",
        "livingCheckedLabel": lambda d: f"Checked {d}",
        "dlFocus": "Competition & Core Focus",
        "unknown": "Not confirmed",
        "officialLink": "Official Admissions ↗",
        "applicationLink": "Apply online ↗",
        "badgeTrackWorkingOnly": "Working Only",
        "badgeWorkingNoExam": "Working: No Exam",
        "badgeWorkingYesExam": "Working: Exam",
        "badgeGeneralNoExam": "General: No Exam",
        "badgeGeneralYesExam": "General: Exam",
        "badgeWorkingUnknownExam": "Working: Exam TBC",
        "badgeGeneralUnknownExam": "General: Exam TBC",
        "badgeCoeOk": "Official COE Confirmed",
        "badgeCoeCheck": "Confirm COE in Advance",
        "badgeCoeUnknown": "Not confirmed",
        "badgeDesigYes": "Designated +10",
        "badgeDesigNo": "Non-designated",
        "badgeDesigUnknown": "Not confirmed",
        "ratioPrefix": "Ratio: ",
        "urgencyUrgent": lambda d: "🔴 Due Today!" if d == 0 else f"🔴 Urgent · {d}d left",
        "urgencyTight": lambda d: f"🟠 Tight · {d}d left",
        "urgencyPlenty": lambda d: f"🟢 Plenty · {d}d left",
        "urgencyRolling": "⚪ Rolling / Check Site",
        "deadlineKindDocuments": "documents must arrive",
        "deadlineKindOverseas": "overseas arrive / Japan postmark",
        "calKindApplication": "application deadline (online)",
        "calApplicationStart": "application opens",
        "calPrepStart": "suggested start preparing documents (-30d)",
        "calRecommendInvite": "invite recommenders (-30d)",
        "calRecommendRemind": "remind recommenders (-14d)",
        "calTranscript": "request transcripts / graduation certificate (-21d)",
        "calDraft": "first draft of statements (-21d)",
        "calDocCheck": "final document check (3 days before safe ship date)",
        "calShipSafe": "safe ship-by date (must-arrive -7d)",
        "calUploadCheck": "online upload check (-2d)",
        "calPast": "passed",
        "calPastGroup": "Past milestones ({n}) — expand",
        "calSchoolPage": "School page",
        "calOfficial": "Official application page",
        "calGuidelinePdf": "Guideline PDF",
        "calChecklist": "Prep checklist",
        "calShippingGuide": "Shipping guide",
        "docPolicyTitle": "Transcript / graduation certificate policy",
        "docValidityMonths": "issued within {n} months",
        "docValidityNone": "no issue-date limit (explicit)",
        "docValidityUnspecified": "officially unspecified — confirm before applying",
        "docTranscript": "Transcript", "docGradCert": "Graduation certificate",
        "docOriginal": "original required", "docOriginalAfter": "scan upload, original after admission",
        "docSealedRequired": "must be sealed", "docSealedNot": "do not seal / unseal",
        "docElectronicAccepted": "electronic accepted (see note)", "docElectronicRejected": "electronic/printouts rejected",
        "docUnspecified": "unspecified", "docSource": "Official source", "docChecked": "checked",
        "calTranscriptWindow": "validity {n} months — do not request before {d}",
        "calTranscriptNoLimit": "no issue-date limit",
        # Issue #143: graphical calendar UI
        "calViewMonth": "Month", "calViewWeek": "Week", "calViewList": "List",
        "calPrev": "Previous", "calNext": "Next", "calToday": "Today",
        "calJumpNext": "Next milestone", "calMore": "+{n} more",
        "calDayEvents": "Milestones on {d}", "calNoDayEvents": "No milestones this day.",
        "calClose": "Close", "calOpenNewTab": "Open in new tab",
        "calEventDetail": "Milestone detail", "calLegend": "Schools (tap to filter)",
        "calOverdue": "overdue",
        "emptyState": "No matching programs found. Please broaden your filters or click Reset Filters.",
        "excludeTitle": "Excluded Programs (Do Not Sponsor Japanese Student Visa COE)",
        "resultCount": lambda n: f"Showing {n} / {n} programs",
        "footerHtml": lambda updated: (
            f'<strong>[Data Baseline &amp; Disclaimer]</strong><br />'
            f'1. <strong>Data Freshness</strong>: Admission guidelines, deadlines, exam formats, tuition estimates, and MOJ designated university listings are compiled as of <strong>{html.escape(updated)}</strong>. Universities and the Immigration Services Agency of Japan (ISA) may revise policies at any time; always verify with the latest official guidelines before applying.<br />'
            f'2. <strong>Competition &amp; Unconfirmed Fields</strong>: Competition ratios marked as estimates are for reference only. Any unverified or unavailable field is explicitly displayed as "Not confirmed" and never assumed to mean "No" or "Ineligible".<br />'
            f'3. <strong>Visa &amp; Legal Compliance</strong>: HSP academic point caps (max 45 pts) and PR guidelines (revised Oct 1, 2026) follow current ISA public rules; final assessment rests solely with the Immigration Services Agency of Japan. This site is a third-party aggregation and does not constitute legal advice. Consult a licensed Japanese <strong>Gyoseishoshi (Administrative Scrivener)</strong> for individual visa filings.<br />'
            f'4. <strong>Feedback &amp; Contact</strong>: If you have any questions, corrections, or suggestions, please email <a href="mailto:mba@vestential.com">mba@vestential.com</a>. This site uses Google Analytics for anonymous traffic statistics only.<br />'
            f'5. <strong>What\'s New</strong>: See <a href="/updates/">Updates &amp; New Features</a> for the latest feature launches and data changes.'
        ),
    },
    "zh-Hant": {
        "htmlLang": "zh-Hant",
        "canonical": f"{BASE_URL}/zh-tw/",
        "title": "日本 MBA／MOT 學校比較｜COE 留學簽證、學費與入學條件",
        "description": "比較日本 MBA／MOT 大學院的留學簽證 COE、入學條件、筆試面試、學費與招生期限，附大學官方資料來源。",
        "h1": "日本留學 MBA／MOT 申請準備平台（COE 狀態逐校標示）",
        "desc": "從 {total} 所官方簡章選校（{coe_confirmed} 校 COE 代辦已確認，其餘逐校標示需事前確認）、免費截止提醒到 HSP 積分試算，一站完成赴日商學院申請。",
        "heroCtaMain": "開始篩選學校 ↓",
        "heroSubscribe": "免費開啟截止提醒",
        "exampleJourneyCta": "先看 1 分鐘範例旅程",
        "prepExampleJourney": "不想先登入？先看 1 分鐘完整範例旅程 \u2192",
        "heroBadgeUpdated": "最後更新",
        "trustBar": "{total} 個課程 · {coe_confirmed} 校 COE 代辦已確認 · {open_noexam} 所免筆試 · {desig} 所指定校 · HSP 最高 45 分",
        "hspSummary": "HSP 學歷加分與永住規則說明",
        "regTitle": "免費登入，訂閱跟著帳號走",
        "regDesc": "截止提醒寄到你的信箱，換手機、換電腦都能繼續管理訂閱。",
        "regNote": "即將推出：申請材料清單與書類題目庫，敬請期待。",
        "lastUpdatedPrefix": "最後更新日期：",
        "hspBoxHtml": (
            '<strong>高度人才（1 號ロ）學歷加分與永住許可規則（含 2026/10/01 改定）：</strong>'
            '依入管廳 2026 年 4 月版 Q&amp;A，須由經營管理相關「專門職大學院」修了並取得專門職學位者方計 <strong>25 分</strong>（一般修士 <strong>20 分</strong>），'
            '可疊加「日本大學院修了（+10）」與「法務大臣指定校（+10）」，<strong>學歷單項上限為 45 分</strong>（請勿與 70／80 分之 HSP 總積分門檻混淆）。'
            '<div class="hsp-meta">'
            '<strong>永住許可指引改定（2026 年 10 月 1 日生效）：</strong>2026/03/31 前申請適用舊制；2026/04/01–2027/03/31 原則適用 2026/02/24 指引（收入要件適用 2026/10/01 改定指引）；'
            '2027/04/01 起申請全面適用 2026/10/01 新版指引。取得 MBA 或 HSP 80 分並不保證永住核准。'
            '官方來源：'
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_index.html" target="_blank" rel="noopener noreferrer">高度人材ポイント制</a> · '
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">官方 Q&amp;A（2026/04）</a> · '
            '<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">積分計算表</a> · '
            '<a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">2026/10 永住指引改定</a>。'
            '</div>'
        ),
        "lblSearch": "關鍵字搜尋（校名／地區／課程）",
        "searchPlaceholder": "例如：東京、國立、MOT、1年...",
        "lblLang": "授課語言",
        "langOpts": [("all", "全部語言"), ("日語", "日語授課"), ("全英語", "全英語授課")],
        "lblStatus": "當期申請狀態",
        "statusOpts": [
            ("all", "全部狀態"),
            ("open_spring", "春季（4 月）入學尚可申請"),
            ("open_fall", "秋季（9–10 月）／多梯次受理中"),
            ("closed", "本期已截止（供下年度參考）"),
        ],
        "lblTrack": "報考身分",
        "trackOpts": [
            ("all", "全部身分"),
            ("working", "社會人（具工作經驗）"),
            ("general", "一般／進學者（無須多年職歷）"),
        ],
        "lblExam": "現場筆試要求",
        "examOpts": [("all", "全部"), ("no", "免現場筆試"), ("yes", "須現場筆試／小論文")],
        "lblDesig": "法務大臣指定校 (+10)",
        "desigOpts": [("all", "全部"), ("yes", "有指定校 (+10)"), ("no", "無指定校 (0)")],
        "lblCoe": "學生簽證 COE 狀態",
        "coeOpts": [("all", "全部"), ("confirmed", "官方確認可辦 COE"), ("check", "需事前確認 COE")],
        "lblInteraction": "課堂互動強度",
        "interactionOpts": [("all", "全部"), ("high", "高（討論/個案）"), ("medium", "中（混合）"), ("low", "低（講義）"), ("unknown", "尚未查證")],
        "badgeInteractionHigh": "互動：高",
        "badgeInteractionMedium": "互動：中",
        "badgeInteractionLow": "互動：低",
        "lblSchedule": "上課時段",
        "scheduleOpts": [("all", "全部"), ("daytime", "平日白天"), ("evening_weekend", "夜間／週末"), ("mixed", "白天＋夜間週末"), ("online", "線上為主"), ("unknown", "官方未明文")],
        "badgeScheduleDaytime": "平日白天",
        "badgeScheduleEveningWeekend": "夜間／週末",
        "badgeScheduleMixed": "白天＋夜間週末",
        "badgeScheduleOnline": "線上為主",
        "badgeScheduleUnknown": "時段未明文",
        "scheduleSourceLabel": "官方時段來源 ↗",
        "scheduleCheckedLabel": lambda d: f"查證日期 {d}",
        "lblSort": "排序方式",
        "sortOpts": [
            ("default", "預設分類排序"),
            ("deadlineAsc", "截止時間：最近優先"),
            ("tuitionAsc", "學費：由低到高"),
            ("tuitionDesc", "學費：由高到低"),
            ("livingAsc", "生活成本：由低到高"),
            ("livingDesc", "生活成本：由高到低"),
            ("totalAsc", "總成本：由低到高"),
            ("totalDesc", "總成本：由高到低"),
            ("hspDesc", "學歷加分：由高到低"),
        ],
        "resetBtn": "重設篩選",
        # Issue #19 Phase 4：訂閱（Modal / 管理頁）文案
        "subscribeBtn": "訂閱此篩選的截止提醒",
        "subscribeBtnLogin": "登入以訂閱",
        "manageLink": "管理我的訂閱",
        "subModalTitle": "截止提醒訂閱",
        "subModalDesc": "當符合以下篩選條件的課程截止日剩下 30／7／1 天時寄信提醒，也會通知新課程上架與截止日異動。每個 Google 帳號限一筆訂閱。",
        "subModalDescExisting": "修改目前訂閱的篩選條件或通知設定。",
        "subLblMode": "比對範圍",
        "subModeFilters": "符合以下篩選條件的課程",
        "subModeSchools": "僅指定學校",
        "subLblSchools": "學校",
        "subLblEvents": "提醒項目",
        "subEvT30": "截止前 30 天",
        "subEvT7": "截止前 7 天",
        "subEvT1": "截止前 1 天",
        "subEvNew": "新課程上架",
        "subEvChanged": "截止日異動",
        "subEvOpenT3": "出願開始前 3 天",
        "subEvEvents": "說明會（前 7 / 1 天）",
        "subEvScholarships": "獎學金提示（每月一次＋查證截止前 30 / 7 天）",
        "subSave": "儲存訂閱",
        "subSaving": "儲存中…",
        "subSaved": "訂閱已儲存。",
        "subClose": "關閉",
        "subPause": "暫停提醒",
        "subResume": "恢復提醒",
        "subUnsub": "取消訂閱",
        "subUnsubConfirm": "確定取消訂閱嗎？取消後將不再收到任何截止提醒。",
        "subPickSchool": "請至少選擇一所學校。",
        "subError": "發生錯誤，請再試一次。",
        "subLoginFailed": "Google 登入未完成，請再試一次。",
        "subSignedInAs": "登入帳號：",
        "subStatusPrefix": "狀態：",
        "subStatusActive": "啟用中",
        "subStatusPaused": "已暫停",
        "subStatusUnsub": "已取消",
        "subManageTitle": "管理截止提醒",
        "subManageDesc": "查看或修改你的截止提醒訂閱，或取消訂閱。請先使用 Google 登入。",
        "subNotLoggedIn": "尚未登入。",
        "subLoginBtn": "使用 Google 登入",
        "headerSignIn": "登入",
        "headerMySub": "我的訂閱",
        "subLogoutBtn": "登出",
        "subLoading": "載入中…",
        "subNoSub": "你目前沒有啟用的訂閱。請在下方選擇篩選條件並儲存，即可開始收到提醒。",
        "subNote": "提醒信由 Vestential Japan MBA（notify@mba.vestential.com）寄出。你可以隨時從提醒信或本頁取消訂閱。",
        # Issue #23 Phase 1：申請準備工作台 /prep/
        "prepNav": "準備工作台",
        "prepTitle": "申請準備工作台",
        "prepDesc": "一次追蹤目標學校的截止倒數、申請材料與書類題目。請先使用 Google 登入。",
        "prepNotLoggedIn": "尚未登入。",
        "prepLoginPrompt": "登入後即可查看你的申請準備工作台。",
        "prepEmptyTitle": "尚未設定目標學校",
        "prepEmptyDesc": "準備工作台會跟著你的截止提醒訂閱走。請先選好目標學校並儲存訂閱，再回來看材料清單與題目庫。",
        "prepBrowseSchools": "去選校比較",
        "prepTimelineTitle": "申請行事曆（倒推準備節點）",
        "prepNoDeadlines": "目標學校目前沒有已登錄的截止日，無法顯示行事曆節點。請先選有公布截止日的學校，或參考下方通用寄送指南。",
        "prepTimelineDesc": "依目標學校截止日倒推的準備節點，僅為規劃建議、非官方日期；實際申請期間與寄送要求以各校招生簡章為準。",
        "prepMaterialsTitle": "申請材料",
        "prepPendingData": "資料整理中，待下次爬蟲更新後再回來看。",
        "prepTopicsTitle": "書類題目庫",
        "prepFilterSchool": "學校",
        "prepFilterYear": "年度",
        "prepFilterRound": "輪次",
        "prepAll": "全部",
        "prepTodo": "未開始",
        "prepDoing": "進行中",
        "prepDone": "已完成",
        "prepNextTodo": "下一件待辦",
        "prepRequired": "必要",
        "prepOptional": "選備",
        "prepOriginal": "需正本",
        "prepTranslation": "需翻譯",
        "prepCopies": lambda n: f"{n} 份",
        "prepProgress": lambda d, t: f"已完成 {d}/{t}",
        "prepDaysLeft": lambda d: "今天截止" if d == 0 else f"剩 {d} 天",
        "prepClosed": "本期已截止",
        "prepSaveFailed": "儲存失敗，已恢復原狀態，請再試一次。",
        "prepNoTopics": "此篩選條件下尚無題目。",
        "prepWordLimit": lambda n: f"字數上限 {n}",
        "prepCatStatement": "志望理由書",
        "prepCatResearch": "研究計畫書",
        "prepCatEssay": "小論文",
        "prepCatOther": "其他",
        "prepPausedBadge": "已暫停",
        "prepSchoolsTitle": "目標學校",
        "prepRemoveSchool": "移除此校訂閱",
        "prepRemoveSchoolConfirm": "確定移除 {name} 的訂閱嗎？之後將不再收到此校的截止提醒。",
        "prepRemoveLastConfirm": "{name} 是你最後一間訂閱學校，移除後將取消整個訂閱並停止所有截止提醒。確定繼續嗎？",
        "prepRemoved": "已移除 {name} 的訂閱。",
        "prepUnsubscribed": "已取消訂閱，之後將不再收到截止提醒。",
        "prepFiltersModeNote": "目前為條件篩選訂閱，無法在此逐校移除。",
        "prepManageFilters": "前往訂閱管理調整篩選條件",
        "prepCancelAll": "取消全部訂閱",
        "prepCancelAllConfirm": "確定取消全部訂閱嗎？之後將不再收到任何截止提醒。",
        "prepCommonTitle": "共通準備資料",
        "prepCommonDesc": "兩間以上目標學校都需要準備的材料，集中在這裡一次追蹤。在此切換狀態會同步更新所有需要此項的學校；格式差異請再看各校待辦清單。",
        "prepCommonSchools": "{n} 間學校需要",
        "prepCommonRequiredAll": "各校皆必要",
        "prepCommonRequiredSome": "部分學校必要",
        "prepCommonMaxCopies": "最多 {n} 份",
        "prepOverviewTitle": "總覽",
        "prepOverallLabel": "整體完成率",
        "prepNextDeadlineLabel": "下一截止日",
        "prepMaterialsLabel": "已完成材料",
        # Issue #40：學校選擇器＋單校分頁（方案 A）
        "prepTabMaterials": "待辦清單",
        "prepTabCurriculum": "課程講義",
        "prepTabProfessors": "教授一覽",
        "prepTabTopics": "書類題目",
        "prepTabInterview": "面試",
        # Issue #75：課程講義分頁
        "prepCurrPending": "課程內容整理中，請先參考官方招生／課程頁。",
        "prepCurrStale": "來源年度較舊，整理更新中。",
        "prepCurrReqLabel": "修課／畢業要件",
        "prepCurrAreasLabel": "核心學習領域",
        "prepCurrSourceLabel": "官方手冊／課程頁",
        "prepCurrCatRequired": "必修",
        "prepCurrCatReqElective": "選擇必修",
        "prepCurrCatElective": "選修",
        "prepCurrCatCore": "核心／基盤",
        "prepCurrCatSeminar": "演習／專題",
        "prepCurrCatUnspecified": "分類未明載",
        "prepSelectHint": "點選下方一間學校，查看該校的待辦清單、教授、書類題目與面試題目。",
        "prepInterviewGenericTitle": "通用面試題目",
        "prepInterviewPending": "面試題目整理中，待下次更新後再回來看。",
        "prepInterviewFollowUps": "追問",
        # Issue #40 fix：面試分頁讀 schoolQuestions（契約欄位）並顯示面試形式摘要
        "prepInterviewFormat": "面試形式",
        "prepInterviewMode": "形式",
        "prepInterviewModeOnsite": "到校",
        "prepInterviewModeOnline": "線上",
        "prepInterviewModeBoth": "線上或到校",
        "prepInterviewDuration": "面試時間",
        "prepInterviewDurationTemplate": "{d} 分鐘",
        "prepInterviewLanguage": "語言",
        "prepInterviewParticipants": "面試官",
        "prepInterviewKeyPoints": "考點摘要",
        # Issue #25 Phase 3：AI 模擬口試＋面試題目投稿（/prep/ 面試分頁）
        "mockTitle": "AI 模擬口試",
        "mockDesc": "與 AI 進行模擬口試練習：每場 6 輪，每日 1 場、每月最多 3 場。每篇核准投稿加贈每月 5 場。",
        "mockNoData": "該校尚無面試資料，模擬口試暫不支援。",
        "mockLogin": "登入後即可使用 AI 模擬口試。",
        "mockQuotaTemplate": lambda t, m: f"今日剩餘 {t} 場 · 本月剩餘 {m} 場",
        "mockBonusTemplate": lambda n: f"含核准投稿加贈的 {n} 場。",
        "mockTopicLabel": "研究主題（可選）",
        "mockTopicPlaceholder": "例如：半導體產業的供應鏈風險管理（500 字以內）",
        "mockStart": "開始模擬口試",
        "mockStarting": "開始中…",
        "mockRoundTemplate": lambda n, m: f"第 {n}／{m} 輪",
        "mockQuestionLabel": "提問",
        "mockAnswerLabel": "你的回答",
        "mockAnswerPlaceholder": "請輸入你的回答…",
        "mockSend": "送出回答",
        "mockSending": "送出中…",
        "mockFeedbackLabel": "回饋",
        "mockSummaryTitle": "總結建議",
        "mockDone": "模擬口試已完成。",
        "mockNew": "開始新的一場",
        "mockSpeak": "朗讀提問",
        "mockVoice": "語音回答",
        "mockVoiceListening": "聆聽中…",
        "mockEmptyAnswer": "請先輸入你的回答。",
        "mockLimit": "模擬口試額度已用完。每日額度明日恢復，每月額度下月恢復。",
        "mockServiceError": "模擬口試暫時無法使用，請稍後再試。",
        "mockSessionExpired": "登入已過期，請重新登入。",
        "mockSessionInvalid": "這場模擬口試已失效，請重新開始。",
        "mockAnswerTooLong": "回答超過 1000 字，請縮短後再送出。",
        # Issue #125：輸入框字數提示／即時計數／達上限與超上限紅字（en 同步）
        "mockTopicHint": "上限 500 字",
        "mockAnswerHint": "每輪回答上限 1,000 字。請以面試回答方式輸入；與面試無關的指令將被忽略。",
        "mockTopicTooLong": "研究主題超過 500 字，請縮短後再送出。",
        "charCountTemplate": lambda n, m: f"{n} / {m} 字",
        "charAtLimitTemplate": lambda m: f"已達 {m} 字上限，超出部分不會送出。",
        "charOverLimitTemplate": lambda m: f"已超過 {m} 字上限，請縮短後再送出。",
        # Issue #103：AI 報告保存＋完成寄信
        "mockEmailReport": "完成後寄送報告連結到信箱",
        "reportsTitle": "我的 AI 報告",
        "reportsDesc": "AI 模擬口試總結、研究主題方向、教授配對與個人化範例結果會保存在這裡 90 天，可隨時回看。",
        "reportsEmpty": "尚無保存的報告。完成一場模擬口試、研究主題發想或教授配對後，報告會出現在這裡。",
        "reportsLoading": "報告載入中…",
        "reportsError": "報告載入失敗，請稍後再試。",
        "reportTypeMock": "模擬口試",
        "reportTypeResearch": "研究主題方向",
        "reportTypeProfessor": "教授配對",
        "reportView": "查看",
        "reportDelete": "刪除",
        "reportDeleting": "刪除中…",
        "reportDeleted": "報告已刪除。",
        "reportNotFound": "找不到這份報告，可能已到期或已被刪除。",
        "reportBack": "回到我的報告",
        "subTitle": "分享面試題目",
        "subDesc": "分享你實際被問到的面試題目，審核通過後才會公開；不收集任何個人資料。",
        "subLogin": "登入後即可分享面試題目。",
        "subSchoolLabel": "學校",
        "subYearLabel": "年度",
        "subRoundLabel": "輪次",
        "subRoundPlaceholder": "例如：第 1 回",
        "subCategoryLabel": "分類",
        "subCatGeneral": "一般",
        "subCatSchool": "學校相關",
        "subCatFollowup": "追問",
        "subQuestionLabel": "題目",
        "subQuestionEnLabel": "題目英文（可選）",
        "subConsent": "我同意以 CC BY-NC 授權分享此題目，並確認內容不含個人資料。",
        "subConsentRequired": "送出前請先勾選同意以 CC BY-NC 授權分享。",
        "subSubmit": "送出審核",
        "subSubmitting": "送出中…",
        "subPending": "謝謝分享！投稿待審核中，通過後才會公開顯示。",
        "mockSubError": "投稿失敗，請再試一次。",
        "subQuestionTooLong": "題目超過 500 字，請縮短後再送出。",
        "subQuestionHint": "上限 500 字，內容經人工審核後公開，請勿填個人資料／廣告／程式碼。",
        "subQuestionEnHint": "上限 500 字",
        "subDailyLimit": "今日投稿已達每日上限 10 篇，請明天再試。",
        "subMissing": "請填寫年度、輪次、分類與題目。",
        "subCommunityTitle": "社群投稿題目",
        "subCommunityBadge": "社群投稿",
        "subMineTitle": "我的投稿",
        "subStatusPending": "待審核",
        "subStatusApproved": "已核准",
        "subStatusRejected": "未通過",
        # Issue #24 Phase 2：教授論文相關度分析（/prep/ 教授區＋研究主題配對）
        "profTitle": "教授一覽",
        "profResearch": "研究型教員",
        "profPractitioner": "實務家教員",
        "profPapers": "近 5 年代表作品",
        "profCinii": "CiNii 收錄作品",
        "profNoPapers": "近 5 年尚無收錄作品。",
        "profPendingData": "教員資料整理中，待下次爬蟲更新後再回來看。",
        "profSubjects": "擔任科目",
        "profDataAsOf": lambda d: f"教員資料基準日 {d}",
        "profDisclaimer": PROFESSOR_DISCLAIMER["zh"],
        "profResearchmap": "researchmap 個人頁",
        "profMatchTitle": "研究主題配對",
        "profMatchDesc": "輸入你的研究主題，系統會依教授論文與研究領域排序推薦，並附真實論文依據。",
        "profMatchPlaceholder": "例如：半導體產業的供應鏈風險管理",
        "profMatchScopeAll": "全部 4 校",
        "profMatchScopeTargets": "僅我的目標學校",
        "profMatchBtn": "開始配對",
        "profMatchRunning": "配對中…",
        "profMatchRemaining": lambda n: f"今日剩餘 {n} 次（每日 5 次）",
        "profMatchLimit": "今日 5 次配對已用完，請明天再試。",
        "profMatchLogin": "登入後即可使用研究主題配對。",
        "profMatchNoResult": "此主題沒有找到相符的教授，請試試更寬泛的關鍵字。",
        "profMatchServiceError": "配對服務暫時無法使用，請稍後再試。",
        "profMatchAngle": "研究計畫切入角度",
        "profRelevanceHigh": "高度相關",
        "profRelevanceMedium": "中度相關",
        "profRelevanceLow": "低度相關",
        # Issue #76：履歷／經歷匯入 → AI 研究主題方向建議
        "researchTitle": "從經歷發想研究主題方向",
        "researchDesc": "貼上職涯摘要或上傳履歷（PDF／TXT），AI 將結合真實教授與課程，給出 3–5 個研究主題方向。每日最多 3 次、每月最多 10 次。",
        "researchPrivacy": "請勿填寫姓名、聯絡方式、證件號碼等個人資料。檔案僅在你的瀏覽器內讀取，檔案本身不會上傳，文字也不會儲存在伺服器；送出前請先檢查並編輯下方文字，刪去個人資料。",
        "researchResumeLabel": "經歷摘要（可編輯預覽，上限 5,000 字）",
        "researchResumePlaceholder": "例如：在半導體設備廠擔任供應鏈管理師八年，主導供應商雙源化專案，將缺料停線次數降低六成…",
        "researchFileLabel": "上傳履歷（PDF／TXT，於瀏覽器端抽取文字）",
        "researchSchoolLabel": "目標學校（可選）",
        "researchSchoolCross": "不指定學校（跨校方向）",
        "researchKeywordsLabel": "想發展的產業／職能關鍵字（可選）",
        "researchKeywordsPlaceholder": "例如：供應鏈、半導體、DX",
        "researchBtn": "產生研究主題方向",
        "researchRunning": "思考中…",
        "researchRemaining": lambda t, m: f"今日剩餘 {t} 次 · 本月剩餘 {m} 次（每日 3 次、每月 10 次）",
        "researchLimit": "研究主題方向建議額度已用完。每日額度明日恢復，每月額度下月恢復。",
        "researchLogin": "登入後即可使用研究主題方向建議。",
        "researchTooShort": "請至少輸入 20 字的經歷摘要。",
        "researchTooLong": "文字超過 5,000 字，請縮短後再試一次。",
        "researchServiceError": "研究主題方向建議暫時無法使用，請稍後再試。",
        "researchSessionExpired": "登入已過期，請重新登入。",
        "researchExtracting": "正在瀏覽器端抽取文字…",
        "researchExtracted": lambda n: f"已抽取 {n} 字。送出前請檢查並刪去個人資料。",
        "researchExtractTruncated": "抽取文字已截斷為 5,000 字。送出前請檢查並刪去個人資料。",
        "researchFileError": "無法讀取此檔案。請上傳含文字層的 PDF 或 TXT，或改為直接貼上摘要。",
        "researchFileTooLarge": "檔案超過 5 MB，請上傳較小的檔案或改為直接貼上摘要。",
        "researchCharCount": lambda n: f"{n} / 5,000 字",
        "researchBackground": "與你的經歷連結",
        "researchQuestionLabel": "研究問題",
        "researchProfessors": "可對接的教授",
        "researchCourses": "相關課程",
        "researchFollowUps": "面試可能追問",
        "researchPractitioner": "實務家教員",
        "researchBringMock": "帶入模擬口試練習",
        "researchBrought": "已帶入下方模擬口試的研究主題欄位。",
        "researchDisclaimer": "AI 產生的研究方向僅供構思參考，請以個人真實經歷與各校最新招生簡章為準；教授與課程引用以本站資料為準，申請前請再向學校官方頁面確認。",
        # Issue #183：個人化範例產生
        "examplesTitle": "個人化範例產生",
        "examplesDesc": "上傳履歷（PDF／TXT）或貼上經歷文字，可選目標學校與關鍵字，分項產生：口試自我介紹、書審題目範例、志望理由範例段、研究計畫範例。每日最多 8 次（分項產生每項算 1 次）。",
        "examplesResumeLabel": "經歷摘要（可編輯預覽，上限 12,000 字）",
        "examplesBtnSelfIntro": "口試自我介紹稿",
        "examplesBtnWrittenExam": "書審題目範例",
        "examplesBtnMotivation": "志望理由範例段",
        "examplesBtnResearchPlan": "研究計畫範例",
        "examplesRunning": "產生中…",
        "examplesRemaining": lambda n: f"今日剩餘 {n} 次（每日 8 次）",
        "examplesLimit": "今日個人化範例產生次數已達上限，表單內容已保留，請明天再試。",
        "examplesLogin": "登入後即可使用個人化範例產生。",
        "examplesTooShort": "請至少輸入 20 字的經歷摘要。",
        "examplesTooLong": "文字超過 12,000 字，請縮短後再試一次。",
        "examplesServiceError": "範例產生暫時無法使用，表單內容已保留，請稍後再試。",
        "examplesExtractTruncated": "抽取文字已截斷為 12,000 字。送出前請檢查並刪去個人資料。",
        "examplesCharCount": lambda n: f"{n} / 12,000 字",
        "examplesDisclaimer": "AI 產生參考，非保證錄取。請以個人真實經歷改寫，並以各校最新募集要項為準。",
        "examplesWrittenNote": "以下為常見題型說明，非各校官方題目；實際題目與格式請以募集要項為準。",
        "examplesSchoolFacts": "學校資料（本站資料庫注入）",
        "examplesTuition": "學費",
        "examplesDeadline": "截止日",
        "examplesScript": "60–90 秒範例稿",
        "examplesStructureTips": "結構提示",
        "examplesFollowUps": "常見追問與回答要點",
        "examplesCautions": "注意事項",
        "examplesBefore": "配對前（模糊方向）",
        "examplesMain": "配對後主線",
        "examplesAlternative": "備選方向",
        "examplesReason": "推薦原因",
        "examplesTradeoff": "取捨",
        "examplesOutline": "大綱",
        "examplesSample": "範例段",
        "reportTypeExample": "個人化範例",
        "coeNotice": "※ 冬季 2 月放榜梯次辦理 COE 約需 1.5～3 個月，報考前務必向事務局確認入學時程。",
        "thSchool": "學校與專攻",
        "thDeadline": "出願期限與狀態",
        "thSchedule": "上課時段",
        "thExam": "選考方式與筆試",
        "thCoe": "COE 簽證狀態",
        "thTuition": "預估總學費",
        "thLiving": "生活成本（修業期間）",
        "thTotal": "總成本",
        "thHsp": "HSP 學歷分<br>(含指定校)",
        "thFocus": "估計倍率與核心課程",
        "dlSchool": "學校與專攻",
        "dlDeadline": "出願期限與狀態",
        "dlSchedule": "上課時段",
        "dlExam": "選考方式與筆試",
        "dlCoe": "COE 簽證狀態",
        "dlTuition": "預估總學費",
        "dlLiving": "生活成本（修業期間）",
        "dlTotal": "總成本",
        "dlHsp": "HSP 學歷分 (含指定校)",
        # Issue #145：欄位設定 popover＋生活成本口徑
        "columnsBtn": "欄位設定",
        "columnsReset": "恢復預設",
        "columnsAlwaysShown": "固定顯示",
        "sortByLabel": lambda label: f"依{label}排序",
        "livingSub": lambda region, monthly, months: f"{region} · 月額 ¥{monthly:,} × {months} 個月",
        "totalSub": "學費＋生活成本",
        "livingNoteTitle": "生活成本口徑（JASSO 2023）與地區明細",
        "livingBreakdownHeaders": ["地區", "月額", "住居", "食費", "通學", "光熱水道", "保險醫療", "趣味娛樂", "其他"],
        "livingSourceLabel": "來源：Study in Japan（JASSO）生活費頁 ↗",
        "livingCheckedLabel": lambda d: f"查證日期 {d}",
        "dlFocus": "估計倍率與核心課程",
        "unknown": "未確認",
        "officialLink": "官方招生頁 ↗",
        "applicationLink": "出願網址 ↗",
        "badgeTrackWorkingOnly": "僅限社會人",
        "badgeWorkingNoExam": "社會人免筆試",
        "badgeWorkingYesExam": "社會人須筆試",
        "badgeGeneralNoExam": "進學者免筆試",
        "badgeGeneralYesExam": "進學者須筆試",
        "badgeWorkingUnknownExam": "社會人筆試未確認",
        "badgeGeneralUnknownExam": "進學者筆試未確認",
        "badgeCoeOk": "官方確認可辦 COE",
        "badgeCoeCheck": "需事前確認 COE",
        "badgeCoeUnknown": "未確認",
        "badgeDesigYes": "指定校 +10",
        "badgeDesigNo": "無指定校",
        "badgeDesigUnknown": "未確認",
        "ratioPrefix": "倍率：",
        "urgencyUrgent": lambda d: "🔴 今天截止" if d == 0 else f"🔴 緊急 · 剩 {d} 天",
        "urgencyTight": lambda d: f"🟠 有點趕 · 剩 {d} 天",
        "urgencyPlenty": lambda d: f"🟢 充裕 · 剩 {d} 天",
        "urgencyRolling": "⚪ 滾動／依官網梯次",
        "deadlineKindDocuments": "正本必着",
        "deadlineKindOverseas": "國外必着／國內消印",
        "calKindApplication": "申請截止（線上）",
        "calApplicationStart": "申請開始",
        "calPrepStart": "準備資料建議日（截止-30 天）",
        "calRecommendInvite": "推薦信邀請（截止-30 天）",
        "calRecommendRemind": "推薦信提醒（截止-14 天）",
        "calTranscript": "成績單／畢業證明申請（截止-21 天）",
        "calDraft": "書類初稿（截止-21 天）",
        "calDocCheck": "文件齊備檢查（寄出保險日前 3 天）",
        "calShipSafe": "寄出保險日（必着-7 天）",
        "calUploadCheck": "線上上傳檢查（截止-2 天）",
        "calPast": "已過／逾期",
        "calPastGroup": "已過節點（{n}）— 點此展開",
        "calSchoolPage": "學校頁",
        "calOfficial": "官方申請連結",
        "calGuidelinePdf": "招生簡章 PDF",
        "calChecklist": "prep 清單",
        "calShippingGuide": "寄送指南",
        "docPolicyTitle": "成績單／畢業證明文件政策",
        "docValidityMonths": "{n} 個月內發行",
        "docValidityNone": "明文不限發行日",
        "docValidityUnspecified": "官方未明文，出願前確認",
        "docTranscript": "成績單", "docGradCert": "畢業證明",
        "docOriginal": "須原本", "docOriginalAfter": "上傳掃描、合格後交原本",
        "docSealedRequired": "必須密封", "docSealedNot": "嚴封不要／須拆封",
        "docElectronicAccepted": "電子版可（見註）", "docElectronicRejected": "電子版／列印拒絕",
        "docUnspecified": "未明文", "docSource": "官方來源", "docChecked": "查證日",
        "calTranscriptWindow": "效期 {n} 個月，勿早於 {d} 申請",
        "calTranscriptNoLimit": "明文不限發行日",
        # Issue #143：圖形化行事曆 UI
        "calViewMonth": "月", "calViewWeek": "週", "calViewList": "清單",
        "calPrev": "上一個", "calNext": "下一個", "calToday": "回今天",
        "calJumpNext": "跳至下一個節點", "calMore": "+{n} 件",
        "calDayEvents": "{d} 的節點", "calNoDayEvents": "這天沒有節點。",
        "calClose": "關閉", "calOpenNewTab": "另開新分頁檢視",
        "calEventDetail": "節點詳情", "calLegend": "學校（點選篩選）",
        "calOverdue": "逾期",
        "emptyState": "沒有符合篩選條件的學校，請放寬條件或點選「重設篩選」。",
        "excludeTitle": "本資料庫「未收錄」之常見排除課程（不核發日本留學簽證 COE）",
        "resultCount": lambda n: f"顯示 {n} / {n} 筆課程",
        "footerHtml": lambda updated: (
            f'<strong>【資料基準與免責聲明】</strong><br />'
            f'1. <strong>資料時效性</strong>：本網站所載各校招生簡章、出願期限、選考方式、學費標準及日本法務大臣指定大學名單，最新更新基準日為 <strong>{html.escape(updated)}</strong>。各大學院之招生要項與日本出入國在留管理廳之指定校清單可能隨時修訂，報考前請務必以各校最新官方募集要項及官網公告為準。<br />'
            f'2. <strong>推估數據與未確認欄位原則</strong>：表內所列之「估計倍率」若標註推估或參考，僅供選校參考；任何無官方來源或尚未確認之欄位一律標示為「未確認」，絕不會自動視為「否」或「不適用」。<br />'
            f'3. <strong>簽證與法規合規提示</strong>：高度人才（HSP）學歷積分上限（45 分）及永住許可指引（含 2026/10/01 改定）均依現行公開法規彙整，最終點數採認與簽證核發以日本出入國在留管理廳實務審查為準。本網站為第三方資訊整理，不代表任何大學或官方背書；涉及具體簽證申請或法律文書代理，請務必委任日本持牌<strong>「行政書士」</strong>辦理。<br />'
            f'4. <strong>問題回報與聯絡方式</strong>：如有任何資料勘誤、問題或建議，歡迎來信至 <a href="mailto:mba@vestential.com">mba@vestential.com</a>。本網站僅使用 Google Analytics 進行匿名瀏覽流量統計。<br />'
            f'5. <strong>更新紀錄</strong>：本站最新功能與資料異動請見<a href="/zh-tw/updates/">更新紀錄與新功能</a>。'
        ),
    },
}


def get_field(school: dict[str, Any], key: str, lang: str, unknown_text: str) -> str:
    if lang == "en" and isinstance(school.get("en"), dict) and key in school["en"]:
        val = school["en"][key]
    else:
        val = school.get(key)
    if val is None or str(val).strip() == "":
        return unknown_text
    return str(val)


def deadline_kind(school: dict[str, Any], date_str: str) -> str:
    """Issue #108：deadlineKinds 平行 map 查性質；未標籤／非法值視為 application。"""
    kinds = school.get("deadlineKinds")
    kind = kinds.get(date_str) if isinstance(kinds, dict) else None
    return kind if kind in ("documents-arrive", "overseas-arrive") else "application"


def deadline_kind_label(school: dict[str, Any], date_str: str, ui: dict[str, Any]) -> str:
    kind = deadline_kind(school, date_str)
    if kind == "documents-arrive":
        return str(ui["deadlineKindDocuments"])
    if kind == "overseas-arrive":
        return str(ui["deadlineKindOverseas"])
    return ""


def compute_urgency(school: dict[str, Any], today: date) -> tuple[str, int, str]:
    dates = school.get("deadlineDates") or []
    min_days: int | None = None
    nearest: str = ""
    for d_str in dates:
        try:
            parts = [int(x) for x in str(d_str).split("-")]
            if len(parts) != 3:
                continue
            target = date(parts[0], parts[1], parts[2])
            diff = (target - today).days
            if diff >= 0 and (min_days is None or diff < min_days):
                min_days = diff
                nearest = str(d_str)
        except Exception:
            continue
    if min_days is not None:
        kind = deadline_kind(school, nearest)
        if min_days <= 14:
            return "urgent", min_days, kind
        if min_days <= 45:
            return "tight", min_days, kind
        return "plenty", min_days, kind
    if school.get("status") != "closed":
        return "rolling", 9998, "application"
    return "closed", 9999, "application"


# ---------------------------------------------------------------------------
# Issue #145：生活成本（data/living_costs.json，JASSO 2023 地區月額）
# - 每校 regionCode + durationMonths（與 tuitionNum 學制對齊）；生活成本＝月額×月數，
#   總成本＝tuitionNum（萬日圓）＋生活成本。缺資料回 None，排序時一律最後。
# - 欄位 key 與 assets/js/main.js 的 HOME_COLUMNS 必須一致（學校欄固定顯示）。
# ---------------------------------------------------------------------------
HOME_COLUMNS: list[tuple[str, str]] = [
    ("school", "dlSchool"),
    ("deadline", "dlDeadline"),
    ("schedule", "dlSchedule"),
    ("exam", "dlExam"),
    ("coe", "dlCoe"),
    ("tuition", "dlTuition"),
    ("living", "dlLiving"),
    ("total", "dlTotal"),
    ("hsp", "dlHsp"),
    ("focus", "dlFocus"),
]

LIVING_BREAKDOWN_KEYS = ["housing", "food", "commuting", "utilities", "insuranceMedical", "hobbies", "other"]


def living_cost_yen(school: dict[str, Any], living_doc: dict[str, Any] | None) -> int | None:
    """修業期間生活成本（日圓）；缺地區／月數資料回 None（Unknown，不估算）。"""
    if not isinstance(living_doc, dict):
        return None
    entry = (living_doc.get("schools") or {}).get(school.get("id"))
    if not isinstance(entry, dict):
        return None
    region = (living_doc.get("regions") or {}).get(entry.get("regionCode"))
    months = entry.get("durationMonths")
    if not isinstance(region, dict) or not isinstance(months, (int, float)) or months <= 0:
        return None
    monthly = region.get("monthlyYen")
    if not isinstance(monthly, (int, float)) or monthly <= 0:
        return None
    return int(monthly * months)


def total_cost_yen(school: dict[str, Any], living_doc: dict[str, Any] | None) -> int | None:
    living = living_cost_yen(school, living_doc)
    tuition_num = school.get("tuitionNum")
    if living is None or not isinstance(tuition_num, (int, float)):
        return None
    return int(round(tuition_num * 10000)) + living


def format_yen_amount(yen: int | None, lang: str, unknown_text: str) -> str:
    """zh：¥123.4 萬；en：¥1.234M（與 assets/js/main.js formatYenAmount 同步）。"""
    if yen is None:
        return unknown_text
    if lang == "en":
        text = f"{yen / 1_000_000:.3f}".rstrip("0").rstrip(".")
        return f"¥{text}M"
    return f"¥{yen / 10000:.1f} 萬"


def render_living_cells(
    school: dict[str, Any], lang: str, ui: dict[str, Any], living_doc: dict[str, Any] | None
) -> tuple[str, str]:
    """回傳 (living_td, total_td)；缺資料顯示未確認，不捏造數字。"""
    living = living_cost_yen(school, living_doc)
    total = total_cost_yen(school, living_doc)
    living_html = f"<strong>{html.escape(format_yen_amount(living, lang, ui['unknown']))}</strong>"
    if living is not None and isinstance(living_doc, dict):
        entry = (living_doc.get("schools") or {}).get(school.get("id")) or {}
        region = (living_doc.get("regions") or {}).get(entry.get("regionCode")) or {}
        region_label = region.get("labelEn") if lang == "en" else region.get("labelZh")
        sub = ui["livingSub"](region_label or "", int(region.get("monthlyYen") or 0), int(entry.get("durationMonths") or 0))
        living_html += f'<div style="margin-top:4px;font-size:0.8rem;color:#475569;">{html.escape(sub)}</div>'
        note = entry.get("regionNoteEn") if lang == "en" else entry.get("regionNoteZh")
        if note:
            living_html += f'<div style="margin-top:2px;font-size:0.8rem;color:#475569;">{html.escape(note)}</div>'
    total_html = f"<strong>{html.escape(format_yen_amount(total, lang, ui['unknown']))}</strong>"
    if total is not None:
        total_html += f'<div style="margin-top:4px;font-size:0.8rem;color:#475569;">{html.escape(ui["totalSub"])}</div>'
    return (
        f'<td data-col="living" data-label="{html.escape(ui["dlLiving"])}">{living_html}</td>',
        f'<td data-col="total" data-label="{html.escape(ui["dlTotal"])}">{total_html}</td>',
    )


def render_living_note(lang: str, ui: dict[str, Any], living_doc: dict[str, Any] | None) -> str:
    """生活成本口徑＋各地區月額明細（details 收合，SSG 靜態輸出供 SEO／無 JS 閱讀）。"""
    if not isinstance(living_doc, dict) or not living_doc.get("regions"):
        return ""
    methodology = (living_doc.get("methodology") or {}).get("en" if lang == "en" else "zh") or ""
    headers = "".join(f"<th>{html.escape(h)}</th>" for h in ui["livingBreakdownHeaders"])
    rows = []
    for region in living_doc["regions"].values():
        label = region.get("labelEn") if lang == "en" else region.get("labelZh")
        breakdown = region.get("breakdownYen") or {}
        cells = [f"<td>{html.escape(str(label or ''))}</td>", f"<td>¥{int(region.get('monthlyYen') or 0):,}</td>"]
        cells += [f"<td>¥{int(breakdown.get(k) or 0):,}</td>" for k in LIVING_BREAKDOWN_KEYS]
        rows.append(f"<tr>{''.join(cells)}</tr>")
    source_url = str(living_doc.get("sourceUrl") or "")
    source_html = (
        f'<a href="{html.escape(source_url)}" target="_blank" rel="noopener noreferrer">{html.escape(ui["livingSourceLabel"])}</a>'
        if source_url.startswith("https://")
        else ""
    )
    checked = living_doc.get("checkedAt") or ""
    checked_html = html.escape(ui["livingCheckedLabel"](checked)) if checked else ""
    meta = " · ".join(x for x in [source_html, checked_html] if x)
    return f"""  <details class="living-note">
    <summary>{html.escape(ui['livingNoteTitle'])}</summary>
    <p>{html.escape(methodology)}</p>
    <div class="living-note-table-wrap"><table class="living-note-table"><thead><tr>{headers}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
    <p class="living-note-meta">{meta}</p>
  </details>
"""


def render_columns_popover(ui: dict[str, Any]) -> str:
    """欄位設定 popover（checkbox 由 SSG 輸出，JS 只負責開關／套用／localStorage）。"""
    items = []
    for key, label_key in HOME_COLUMNS:
        fixed = key == "school"
        suffix = f' <span class="col-fixed-note">({html.escape(ui["columnsAlwaysShown"])})</span>' if fixed else ""
        items.append(
            f'<label class="col-toggle"><input type="checkbox" data-col-toggle="{key}"'
            f'{" checked disabled" if fixed else " checked"} /> {html.escape(ui[label_key])}{suffix}</label>'
        )
    return f"""      <span class="columns-control">
        <button type="button" class="btn-ghost" id="columnsBtn" aria-haspopup="true" aria-expanded="false" aria-controls="columnsPopover">{html.escape(ui['columnsBtn'])}</button>
        <span class="columns-popover" id="columnsPopover" role="group" aria-label="{html.escape(ui['columnsBtn'])}" hidden>
          {''.join(items)}
          <button type="button" class="btn-ghost columns-reset" id="columnsResetBtn">{html.escape(ui['columnsReset'])}</button>
        </span>
      </span>"""



# Issue #149：上課時段結構化欄位（方案 A 互斥主值）。schedule 值域固定，
# scheduleNote / en.scheduleNote 為簡短事實型說明，scheduleSourceUrl 為官方
# 來源（非 unknown 必有），scheduleCheckedAt 為查證日；不撞 sourceUrl/lastVerified。
SCHEDULE_BADGE_KEYS = {
    "daytime": "badgeScheduleDaytime",
    "evening_weekend": "badgeScheduleEveningWeekend",
    "mixed": "badgeScheduleMixed",
    "online": "badgeScheduleOnline",
    "unknown": "badgeScheduleUnknown",
}


def schedule_value(school: dict[str, Any]) -> str:
    val = school.get("schedule")
    return val if val in SCHEDULE_BADGE_KEYS else "unknown"


def render_schedule_cell(school: dict[str, Any], lang: str, ui: dict[str, Any]) -> str:
    val = schedule_value(school)
    cls = {"daytime": "b-blue", "evening_weekend": "b-amber", "mixed": "b-green", "online": "b-green"}.get(val, "b-gray")
    badge = f'<span class="badge {cls}">{html.escape(ui[SCHEDULE_BADGE_KEYS[val]])}</span>'
    note = html.escape(get_field(school, "scheduleNote", lang, ui["unknown"]))
    src = str(school.get("scheduleSourceUrl") or "")
    link = (
        f'<div style="margin-top:4px;"><a class="source-link" href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(ui["scheduleSourceLabel"])}</a></div>'
        if src.startswith(("https://", "http://")) else ""
    )
    return f'<td data-col="schedule" data-label="{html.escape(ui["dlSchedule"])}">{badge}<div style="margin-top:4px;">{note}</div>{link}</td>'


def render_school_row(school: dict[str, Any], lang: str, ui: dict[str, Any], today: date, interaction_entry: dict[str, Any] | None = None, living_doc: dict[str, Any] | None = None) -> str:
    sid = html.escape(str(school.get("id") or ""))
    status = school.get("status")
    status_label = html.escape(get_field(school, "statusLabel", lang, ui["unknown"]))
    status_cls = "b-green" if status == "open_spring" else ("b-blue" if status == "open_fall" else "b-gray")
    status_badge = f'<span class="badge {status_cls}">{status_label}</span>'

    urg_level, urg_days, urg_kind = compute_urgency(school, today)
    # Issue #108：最近未來日非出願截止時 badge 加註性質，避免誤讀為出願截止。
    kind_suffix = ""
    if urg_kind == "documents-arrive":
        kind_suffix = f' · {ui["deadlineKindDocuments"]}'
    elif urg_kind == "overseas-arrive":
        kind_suffix = f' · {ui["deadlineKindOverseas"]}' 
    if urg_level == "urgent":
        urg_html = f'<span class="badge b-red">{html.escape(ui["urgencyUrgent"](urg_days) + kind_suffix)}</span>'
    elif urg_level == "tight":
        urg_html = f'<span class="badge b-amber">{html.escape(ui["urgencyTight"](urg_days) + kind_suffix)}</span>'
    elif urg_level == "plenty":
        urg_html = f'<span class="badge b-green">{html.escape(ui["urgencyPlenty"](urg_days) + kind_suffix)}</span>'
    elif urg_level == "rolling":
        urg_html = f'<span class="badge b-gray">{html.escape(ui["urgencyRolling"])}</span>'
    else:
        urg_html = ""
    urgency_slot = f'<span class="urgency-slot">{urg_html}</span>'

    ex_w = school.get("examWorking") or school.get("exam")
    track = school.get("applicantTrack")
    ex_g = school.get("examGeneral") or ("na" if track == "working_only" else school.get("exam"))
    # Issue #47：exam=unknown（stub 資料整理中）顯示未確認，不得誤標須筆試（Unknown ≠ Yes）。
    if ex_w == "no":
        working_badge = f'<span class="badge b-green">{ui["badgeWorkingNoExam"]}</span>'
    elif ex_w == "yes":
        working_badge = f'<span class="badge b-amber">{ui["badgeWorkingYesExam"]}</span>'
    else:
        working_badge = f'<span class="badge b-gray">{ui["badgeWorkingUnknownExam"]}</span>'
    if track == "working_only" or ex_g == "na":
        general_badge = f'<span class="badge b-gray">{ui["badgeTrackWorkingOnly"]}</span>'
    elif ex_g == "no":
        general_badge = f'<span class="badge b-blue">{ui["badgeGeneralNoExam"]}</span>'
    elif ex_g == "yes":
        general_badge = f'<span class="badge b-amber">{ui["badgeGeneralYesExam"]}</span>'
    else:
        general_badge = f'<span class="badge b-gray">{ui["badgeGeneralUnknownExam"]}</span>'

    coe_val = school.get("coe")
    if coe_val == "confirmed":
        coe_badge = f'<span class="badge b-green">{ui["badgeCoeOk"]}</span>'
    elif coe_val == "check":
        coe_badge = f'<span class="badge b-amber">{ui["badgeCoeCheck"]}</span>'
    else:
        coe_badge = f'<span class="badge b-gray">{ui["badgeCoeUnknown"]}</span>'

    desig_val = school.get("designated")
    if desig_val == "yes":
        desig_badge = f'<span class="badge b-blue">{ui["badgeDesigYes"]}</span>'
    elif desig_val == "no":
        desig_badge = f'<span class="badge b-gray">{ui["badgeDesigNo"]}</span>'
    else:
        desig_badge = f'<span class="badge b-gray">{ui["badgeDesigUnknown"]}</span>'

    source_url = school.get("sourceUrl") or ""
    source_link = (
        f'<a class="source-link" data-school-id="{sid}" href="{html.escape(source_url)}" target="_blank" rel="noopener noreferrer">{ui["officialLink"]}</a>'
        if source_url
        else ""
    )
    app_url = school.get("applicationUrl") or ""
    if app_url.startswith(("https://", "http://")):
        source_link += (
            f' <a class="source-link" data-school-id="{sid}" href="{html.escape(app_url)}" target="_blank" rel="noopener noreferrer">{ui["applicationLink"]}</a>'
        )

    name = html.escape(get_field(school, "name", lang, ui["unknown"]))
    if school.get("id") in PROGRAM_PAGE_IDS:
        prog_href = f'/programs/{sid}/' if lang == "en" else f'/zh-tw/programs/{sid}/'
        name_html = f'<a href="{prog_href}" style="color:inherit;text-decoration:none;">{name}</a>'
    else:
        name_html = name
    meta = html.escape(get_field(school, "meta", lang, ui["unknown"]))
    deadline = html.escape(get_field(school, "deadline", lang, ui["unknown"]))
    exam_text = html.escape(get_field(school, "examText", lang, ui["unknown"]))
    coe_text = html.escape(get_field(school, "coeText", lang, ui["unknown"]))
    tuition_text = html.escape(get_field(school, "tuitionText", lang, ui["unknown"]))
    hsp_detail = html.escape(get_field(school, "hspDetail", lang, ui["unknown"]))
    ratio = html.escape(get_field(school, "ratio", lang, ui["unknown"]))
    focus = html.escape(get_field(school, "focus", lang, ui["unknown"]))
    # Issue #113：課堂互動強度徽章（unknown 不顯示，避免誤讀為低互動）。
    int_level = (interaction_entry or {}).get("interactionLevel") or "unknown"
    int_badge = ""
    if int_level in ("high", "medium", "low"):
        int_cls = "b-amber" if int_level == "high" else ("b-blue" if int_level == "medium" else "b-green")
        int_badge = f'<div style="margin-top:4px;"><span class="badge {int_cls}">{html.escape(ui["badgeInteraction" + int_level.capitalize()])}</span></div>'

    living_td, total_td = render_living_cells(school, lang, ui, living_doc)
    return f"""        <tr data-school-id="{sid}" data-interaction="{html.escape(int_level)}" data-schedule="{schedule_value(school)}">
          <td data-col="school" data-label="{html.escape(ui['dlSchool'])}">
            <div class="school-name">{name_html}</div>
            <div class="school-meta">{meta}</div>
            {source_link}
          </td>
          <td data-col="deadline" data-label="{html.escape(ui['dlDeadline'])}">{status_badge}{urgency_slot}<div style="margin-top:4px;">{deadline}</div></td>
          {render_schedule_cell(school, lang, ui)}
          <td data-col="exam" data-label="{html.escape(ui['dlExam'])}">{working_badge}{general_badge}<div style="margin-top:4px;">{exam_text}</div></td>
          <td data-col="coe" data-label="{html.escape(ui['dlCoe'])}">{coe_badge}<div style="margin-top:4px;">{coe_text}</div></td>
          <td data-col="tuition" data-label="{html.escape(ui['dlTuition'])}"><strong>{tuition_text}</strong></td>
          {living_td}
          {total_td}
          <td data-col="hsp" data-label="{html.escape(ui['dlHsp'])}">{desig_badge}<div style="margin-top:4px;font-size:0.8rem;">{hsp_detail}</div></td>
          <td data-col="focus" data-label="{html.escape(ui['dlFocus'])}">
            <div style="font-weight:600;color:#334155;">{html.escape(ui['ratioPrefix'])}{ratio}</div>
            <div style="margin-top:4px;font-size:0.8rem;color:#475569;">{focus}</div>{int_badge}
          </td>
        </tr>"""


def render_options(opts: list[tuple[str, str]]) -> str:
    return "\n".join(f'        <option value="{html.escape(v)}">{html.escape(t)}</option>' for v, t in opts)


# ---------------------------------------------------------------------------
# Issue #19 Phase 4：訂閱前端（首頁 Modal + /manage/ 管理頁共用）
#
# 設計要點（對照規格 §四、§五、§七）：
# - 篩選維度與值與站上現有篩選器完全一致：lang（all/日語/全英語）、
#   applicantTrack（all/working/general）、exam（all/no/yes）、coe
#   （all/confirmed/check）、designated（all/yes/no），另加 mode / schoolIds
#   （mode=schools 時僅比對勾選學校，上限 30 校由 Worker 端 enforced）。
# - 未登入：當下篩選條件暫存於 sessionStorage（PENDING_SUB_KEY），再導向
#   Worker Google OAuth start（returnTo 僅允許相對路徑）；登入回來後自動
#   彈出確認 Modal。已登入：直接開編輯 Modal。
# - 讀寫訂閱一律呼叫 Worker API（GET/PUT /api/subscriptions/me，帶
#   credentials: "include"）；登出呼叫 POST /api/auth/logout。
# - 全站產出 HTML 嚴禁 localStorage / Date.now()：以下 JS 只用 sessionStorage，
#   且不取用目前時間（截止天數由後端 JST 計算，前端不算）。
# ---------------------------------------------------------------------------

# Issue #31：訂閱／登入狀態腳本已抽成共用靜態檔 assets/js/subscription.js
# （原內聯 SUBSCRIPTION_JS；逐頁參數改由 render_subscription_script 輸出的
# window.MBA_SUB_CONFIG 傳入）。assets_hash 已納入該檔，改動即換版號。


# ---------------------------------------------------------------------------
# Issue #23 Phase 1：申請準備工作台 /prep/ 前端
#
# 設計要點（對照 Roy review #23 comment 7579887520）：
# - 登入狀態沿用同一份 initialMe()（assets/js/subscription.js 以 window.mbaInitialMe 掛出，
#   快取的 Promise），不增加 /api/subscriptions/me 請求；未登入只顯示登入提示，
#   不直接跳轉。登入後再讀 GET /api/prep/progress（取 todayJst + 進度）、
#   /data/schools.json 與 /data/prep.json（靜態 JSON 前端直讀）。
# - 目標學校：訂閱 status 為 active 或 paused 都顯示，以 matchesFilters
#   （與 Worker core.js 同一套邏輯的 JS 鏡像）算出，依最近截止日排序；
#   unsubscribed 或 0 間符合顯示引導卡片（連到選校／訂閱管理）。
# - 倒數一律用 GET 回傳的 todayJst 減 deadlineDates（缺口 4），不碰 Date.now()；
#   全站嚴禁 localStorage（本段 JS 完全不用）。
# - 材料三態 todo/doing/done 經 PUT /api/prep/progress 持久化，樂觀更新＋失敗回滾提示。
# - 某校在 prep.json 無資料時顯示「資料整理中」，不擋其他學校。
# Issue #40 方案 A：學校總表（一行一間）＋單校四分頁（待辦／教授／書類／面試；
# 面試分頁直讀 /data/interview.json，schools 仍空時顯示通用題目）。
# Issue #24 Phase 2：每校卡片加教授區（前端直讀 /data/faculty_papers.json，
# 研究型列 fieldTags＋近 5 年代表作品最多 3 篇，實務家顯示經歷／專長不顯示論文區）
# 與「研究主題配對」工具（POST /api/prep/professors/match，每人每日 5 次）；
# 固定免責聲明雙語寫死於字串與頁面 HTML（review #24 建議 4）。
# ---------------------------------------------------------------------------

PREP_JS = r"""
(function () {
  "use strict";
  var API_BASE = "__API_BASE__";
  var PAGE_LANG = "__LANG__";
  var STR = __STRINGS__;
  var SCHOOLS_URL = "/data/schools.json";
  var PREP_URL = "/data/prep.json";
  var FACULTY_URL = "/data/faculty_papers.json";
  var INTERVIEW_URL = "/data/interview.json";
  var CURRICULUM_URL = "/data/curriculum.json";
  var STATUS_ORDER = ["todo", "doing", "done"];
  // Issue #40 方案 A + Issue #75：單校分頁狀態（純記憶體變數）。
  var TABS = ["materials", "curriculum", "professors", "topics", "interview"];
  var selectedSchoolId = null;
  var activeTab = "materials";

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  // URL 協議白名單（與 Worker core.js isSafeHttpUrl 同規則）：只有 http(s) 才可
  // 放進 <a href>；javascript: / data: 等一律不輸出連結（esc() 擋不住協議型 XSS）。
  function isSafeHttpUrl(u) {
    return typeof u === "string" && /^https?:\/\//i.test(u.trim());
  }
  // DOI 連結：完整 https doi.org URL 直接用；裸 DOI（10.xxxx/...）組
  // https://doi.org/ 連結；其他格式不輸出連結。
  function doiHref(doi) {
    if (typeof doi !== "string") return null;
    var d = doi.trim();
    if (!d) return null;
    if (isSafeHttpUrl(d)) return d;
    if (/^10\.\d{4,9}\/\S+$/.test(d)) return "https://doi.org/" + encodeURI(d);
    return null;
  }
  // 教授姓名顯示：nameJa (nameEn)，renderProfessor 與 renderMatchResults 共用。
  function professorName(f) {
    return esc(f.nameJa || "") + (f.nameEn ? " (" + esc(f.nameEn) + ")" : "");
  }
  function fmt(tpl, map) {
    var out = tpl;
    for (var k in map) { out = out.split("{" + k + "}").join(String(map[k])); }
    return out;
  }

  // YYYY-MM-DD → UTC 毫秒（嚴格校驗真實日期）；倒數以它相減，不取本機時間。
  function parseYmd(s) {
    if (typeof s !== "string") return null;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m) return null;
    var y = Number(m[1]), mo = Number(m[2]), d = Number(m[3]);
    var ms = Date.UTC(y, mo - 1, d);
    var dt = new Date(ms);
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
    return ms;
  }
  function diffDays(a, b) {
    var pa = parseYmd(a), pb = parseYmd(b);
    if (pa === null || pb === null) return null;
    return Math.round((pa - pb) / 86400000);
  }

  // 與 Worker core.js matchesFilters 同一套邏輯（JS 鏡像）：mode=schools 只比
  // 勾選學校；mode=filters 時 lang / coe / designated / applicantTrack×exam
  // 採 AND，unknown 絕不被當成 yes 或 no。
  function matchesFilters(school, filters) {
    if (!school || !filters) return false;
    if (filters.mode === "schools") {
      return Array.isArray(filters.schoolIds) && filters.schoolIds.indexOf(school.id) !== -1;
    }
    // #134 雙語／多梯次語言：有 langs 以包含比對，未設 fallback lang 精確比對。
    if (filters.lang && filters.lang !== "all" && !(Array.isArray(school.langs) && school.langs.length ? school.langs.indexOf(filters.lang) !== -1 : school.lang === filters.lang)) return false;
    if (filters.coe && filters.coe !== "all" && school.coe !== filters.coe) return false;
    if (filters.designated && filters.designated !== "all" && school.designated !== filters.designated) return false;
    var track = filters.applicantTrack || "all";
    var exam = filters.exam || "all";
    if (track === "working") {
      if (school.applicantTrack !== "working_only" && school.applicantTrack !== "both") return false;
      if (exam !== "all" && school.examWorking !== exam) return false;
    } else if (track === "general") {
      if (school.applicantTrack !== "both") return false;
      if (exam !== "all" && school.examGeneral !== exam) return false;
    } else {
      if (exam !== "all" && school.exam !== exam) return false;
    }
    return true;
  }

  var wrap = $("prep-wrap");
  if (!wrap) return;
  var todayJst = null;
  var progress = {}; // "schoolId|itemId" -> status
  var schoolsById = {};
  var targetSchools = [];
  var prepBySchool = {};
  var documentPolicies = {}; // Issue #141
  var facultyBySchool = {};
  var facultyDataAsOf = null;
  // Issue #40：面試題目（Phase 3 interview.json 直讀，與 prep.json 同模式；
  // 抓取失敗時面試分頁顯示整理中、不擋整頁）。schools 仍空時以通用題目呈現。
  var interviewGeneric = [];
  var interviewBySchool = {};
  var curriculumBySchool = {};
  // Issue #25 Phase 3：AI 模擬口試＋題目投稿（面試分頁內）。
  // 模擬會話與用量存於記憶體；進行中的會話另以 sessionStorage 暫存
  // （#19 前例：只用分頁暫存），重整頁面後可續答；結束或失效即清除。
  var loggedIn = false;
  var mockUsage = null;
  var mockUsageLoaded = false;
  var mockUsageLoading = false;
  var mockSession = null; // {sessionId, schoolId, round, maxRounds, currentQuestion, history:[{question, answer, feedback}], done, summary}
  var communityBySchool = {};
  var communityLoaded = {};
  var communityLoading = {};
  var mySubmissions = null;
  var myLoaded = false;
  var myLoading = false;
  var allTopics = [];
  var subscription = null;
  // Issue #76：研究主題方向結果（純記憶體；履歷原文不存任何 storage）與
  // 「帶入模擬口試」暫存主題（renderMockSection 據此預填 mock-topic）。
  var researchResults = [];
  var researchSchoolId = null;
  var pendingMockTopic = "";
  var pendingMockSchoolId = null;

  function setMsg(text, isError) {
    var m = $("prep-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  function schoolName(s) {
    if (PAGE_LANG === "en" && s.en && s.en.name) return s.en.name;
    return s.name || s.id;
  }
  function pickLang(zh, en) {
    if (PAGE_LANG === "en") return en || zh || "";
    return zh || en || "";
  }
  function daysLabel(days) {
    if (days === 0) return STR.daysLeftToday;
    return fmt(STR.daysLeftTemplate, { d: days });
  }
  // Issue #108：deadlineKinds 性質標籤（未標籤 = 出願截止，不加註）。
  function kindLabel(school, dateStr) {
    var k = school && school.deadlineKinds ? school.deadlineKinds[dateStr] : null;
    if (k === "documents-arrive") return STR.deadlineKindDocuments;
    if (k === "overseas-arrive") return STR.deadlineKindOverseas;
    return "";
  }
  // Issue #130：行事曆倒推節點。deadlineKinds 未標示/非法值 = 申請截止（線上）；
  // documents-arrive / overseas-arrive 為紙本必着，寄送節點只對必着日產生。
  var CAL_OFFSETS = { prepStart: -30, recommendInvite: -30, recommendRemind: -14,
    transcript: -21, draft: -21, shipSafe: -7, docCheckFromShip: -3, uploadCheck: -2 };
  function deadlineKindOf(school, dateStr) {
    var k = school && school.deadlineKinds ? school.deadlineKinds[dateStr] : null;
    return (k === "documents-arrive" || k === "overseas-arrive") ? k : "application";
  }
  function addDaysYmd(dateStr, delta) {
    var ms = parseYmd(dateStr);
    if (ms === null) return null;
    var dt = new Date(ms + delta * 86400000);
    function pad(n) { return (n < 10 ? "0" : "") + n; }
    return dt.getUTCFullYear() + "-" + pad(dt.getUTCMonth() + 1) + "-" + pad(dt.getUTCDate());
  }
  // 同梯次去重：線上截止後 14 天內緊接必着日視為同一梯次（例：線上 1/4、
  // 正本必着 1/8），準備節點以梯次最早截止日倒推一次，不重複產生。
  function buildCalendarNodes(school, policy) {
    var dates = (school.deadlineDates || []).filter(function (d) { return parseYmd(d) !== null; }).slice().sort();
    var groups = [];
    dates.forEach(function (d) {
      var prev = groups[groups.length - 1];
      var prevLast = prev ? prev[prev.length - 1] : null;
      if (prev && deadlineKindOf(school, prevLast) === "application"
          && deadlineKindOf(school, d) !== "application"
          && diffDays(d, prevLast) >= 0 && diffDays(d, prevLast) <= 14) {
        prev.push(d);
      } else { groups.push([d]); }
    });
    var starts = (school.applicationStartDates || []).filter(function (d) { return parseYmd(d) !== null; }).slice().sort();
    var nodes = [];
    groups.forEach(function (group) {
      var base = group[0];
      var arriveDates = group.filter(function (d) { return deadlineKindOf(school, d) !== "application"; });
      var onlineDates = group.filter(function (d) { return deadlineKindOf(school, d) === "application"; });
      // 申請開始：取不晚於梯次首個截止日、且未被前一梯次用掉的最近一個開始日。
      var start = null;
      starts.forEach(function (st) { if (diffDays(base, st) >= 0) start = st; });
      if (start) { nodes.push({ date: start, type: "applicationStart", base: base }); starts = starts.filter(function (x) { return x !== start; }); }
      [["prepStart", CAL_OFFSETS.prepStart], ["recommendInvite", CAL_OFFSETS.recommendInvite],
       ["transcript", CAL_OFFSETS.transcript], ["draft", CAL_OFFSETS.draft],
       ["recommendRemind", CAL_OFFSETS.recommendRemind]].forEach(function (pair) {
        var node = { date: addDaysYmd(base, pair[1]), type: pair[0], base: base };
        if (pair[0] === "transcript" && policy) {
          // Issue #141：效期窗倒推（null=未明文、0=明文不限、正整數=月數）。
          var months = [policy.transcriptValidityMonths, policy.graduationCertValidityMonths]
            .filter(function (v) { return typeof v === "number" && v > 0; });
          if (months.length) {
            var m = Math.min.apply(null, months);
            var dt = new Date(parseYmd(base)); dt.setUTCMonth(dt.getUTCMonth() - m);
            function pad2(n) { return (n < 10 ? "0" : "") + n; }
            node.note = fmt(STR.calTranscriptWindow, { n: m,
              d: dt.getUTCFullYear() + "-" + pad2(dt.getUTCMonth() + 1) + "-" + pad2(dt.getUTCDate()) });
          } else if (policy.transcriptValidityMonths === 0 && policy.graduationCertValidityMonths === 0) {
            node.note = STR.calTranscriptNoLimit;
          } else { node.note = STR.docValidityUnspecified; }
        }
        nodes.push(node);
      });
      arriveDates.forEach(function (d) {
        var ship = addDaysYmd(d, CAL_OFFSETS.shipSafe);
        nodes.push({ date: addDaysYmd(ship, CAL_OFFSETS.docCheckFromShip), type: "docCheck", base: d });
        nodes.push({ date: ship, type: "shipSafe", base: d });
      });
      onlineDates.forEach(function (d) {
        nodes.push({ date: addDaysYmd(d, CAL_OFFSETS.uploadCheck), type: "uploadCheck", base: d });
      });
      group.forEach(function (d) {
        nodes.push({ date: d, type: "deadline", kind: deadlineKindOf(school, d), base: d });
      });
    });
    return nodes.filter(function (n) { return n.date; })
      .sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
  }
  if (typeof globalThis !== "undefined") {
    globalThis.__prepCalendar = { buildCalendarNodes: buildCalendarNodes, addDaysYmd: addDaysYmd, deadlineKindOf: deadlineKindOf };
  }
  function nextDeadline(school) {
    if (!todayJst) return null;
    var best = null;
    (school.deadlineDates || []).forEach(function (d) {
      var days = diffDays(d, todayJst);
      if (days === null || days < 0) return;
      if (!best || days < best.days) best = { date: d, days: days, kind: kindLabel(school, d) };
    });
    return best;
  }
  function statusOf(schoolId, itemId) {
    return progress[schoolId + "|" + itemId] || "todo";
  }
  function cycleStatus(st) {
    var i = STATUS_ORDER.indexOf(st);
    return STATUS_ORDER[(i + 1) % STATUS_ORDER.length];
  }

  function materialMeta(m) {
    var bits = [];
    bits.push(m.required ? STR.required : STR.optional);
    if (m.copies) bits.push(fmt(STR.copiesTemplate, { n: m.copies }));
    var f = pickLang(m.format, m.formatEn);
    if (f) bits.push(esc(f));
    if (m.original) bits.push(STR.original);
    if (m.translation) bits.push(STR.translation);
    return bits.join(" · ");
  }

  // Issue #40 方案 A：學校總表（一行一間：校名、倒數、進度條；點一行選校）。
  // 單次遍歷同時彙總總覽所需數字，傳給 renderOverview()，避免重算。
  function renderSchoolTable() {
    var host = $("prep-cards");
    if (!host) return;
    var summary = { total: 0, done: 0, nearest: null };
    host.innerHTML = targetSchools.map(function (school) {
      var entry = prepBySchool[school.id];
      var mats = entry ? (entry.materials || []) : null;
      var nd = nextDeadline(school);
      if (nd && (!summary.nearest || nd.days < summary.nearest.days)) summary.nearest = nd;
      var deadlineHtml = nd
        ? '<span class="badge b-blue">' + esc(daysLabel(nd.days)) + " · " + esc(nd.date) + (nd.kind ? " · " + esc(nd.kind) : "") + "</span>"
        : '<span class="badge b-gray">' + esc(STR.closed) + "</span>";
      var progressHtml = "";
      if (!mats || mats.length === 0) {
        // prep.json 無此校資料：總表只顯示「資料整理中」，不擋其他學校。
        progressHtml = '<span class="prep-row-pending">' + esc(STR.pendingData) + "</span>";
      } else {
        var done = mats.filter(function (m) { return statusOf(school.id, m.itemId) === "done"; }).length;
        summary.total += mats.length;
        summary.done += done;
        var pct = Math.round((done / mats.length) * 100);
        progressHtml = '<span class="prep-row-progress"><span class="prep-bar"><span class="prep-bar-fill" style="width:' + pct + '%"></span></span>'
          + '<span class="prep-progress-text">' + esc(fmt(STR.progressTemplate, { d: done, t: mats.length })) + "</span></span>";
      }
      var paused = subscription && subscription.status === "paused"
        ? ' <span class="badge b-gray">' + esc(STR.pausedBadge) + "</span>" : "";
      var expanded = selectedSchoolId === school.id ? "true" : "false";
      return '<button type="button" class="prep-school-row" data-select-school="' + esc(school.id) + '" aria-expanded="' + expanded + '">'
        + '<span class="prep-school-row-name">' + esc(schoolName(school)) + paused + "</span>"
        + '<span class="prep-school-row-deadline">' + deadlineHtml + "</span>"
        + progressHtml + "</button>";
    }).join("");
    renderOverview(summary);
    renderDetail();
    renderCommon();
    renderSubActions();
  }

  // Issue #40 方案 A：單校詳細內容（分頁切換，只顯示該校內容）。
  function renderDetail() {
    var host = $("prep-detail");
    if (!host) return;
    var school = selectedSchoolId ? schoolsById[selectedSchoolId] : null;
    if (!school) { host.innerHTML = ""; return; }
    var nd = nextDeadline(school);
    var deadlineHtml = nd
      ? '<span class="badge b-blue">' + esc(daysLabel(nd.days)) + " · " + esc(nd.date) + (nd.kind ? " · " + esc(nd.kind) : "") + "</span>"
      : '<span class="badge b-gray">' + esc(STR.closed) + "</span>";
    var paused = subscription && subscription.status === "paused"
      ? ' <span class="badge b-gray">' + esc(STR.pausedBadge) + "</span>" : "";
    var meta = pickLang(school.meta, school.en && school.en.meta);
    var tabsHtml = TABS.map(function (t) {
      var labelKey = "tab" + t.charAt(0).toUpperCase() + t.slice(1);
      return '<button type="button" role="tab" class="prep-tab" data-tab="' + t + '" aria-selected="' + (activeTab === t ? "true" : "false") + '">' + esc(STR[labelKey] || t) + "</button>";
    }).join("");
    var removeBtn = (subscription && subscription.filters && subscription.filters.mode === "schools")
      ? '<div class="prep-detail-remove"><button type="button" class="btn-secondary prep-remove-btn" data-remove-school="' + esc(school.id) + '" aria-label="' + esc(STR.removeSchool + "：" + schoolName(school)) + '">' + esc(STR.removeSchool) + "</button></div>" : "";
    host.innerHTML = '<div class="prep-detail">'
      + '<h2 class="prep-detail-title">' + esc(schoolName(school)) + paused + "</h2>" + removeBtn
      + (meta ? '<p class="prep-card-meta">' + esc(meta) + "</p>" : "")
      + "<p>" + deadlineHtml + "</p>"
      + '<div class="prep-tabs" role="tablist">' + tabsHtml + "</div>"
      + '<div class="prep-tab-panel">' + renderTabBody(school) + "</div></div>";
  }

  function renderTabBody(school) {
    if (activeTab === "curriculum") return renderCurriculum(school);
    if (activeTab === "professors") {
      var profHtml = renderProfessors(school);
      return profHtml || '<p class="sub-desc">' + esc(STR.profPendingData) + "</p>";
    }
    if (activeTab === "topics") return renderSchoolTopics(school);
    if (activeTab === "interview") return renderInterview(school);
    return renderMaterials(school);
  }

  // Issue #75：單校課程講義分頁（直讀 /data/curriculum.json，缺資料採 graceful fallback）。
  function curriculumCatInfo(cat) {
    if (cat === "required") return { label: STR.currCatRequired, cls: "b-blue" };
    if (cat === "required_elective") return { label: STR.currCatReqElective, cls: "b-blue" };
    if (cat === "elective") return { label: STR.currCatElective, cls: "b-gray" };
    if (cat === "core") return { label: STR.currCatCore, cls: "b-green" };
    if (cat === "seminar_project") return { label: STR.currCatSeminar, cls: "b-amber" };
    return { label: STR.currCatUnspecified, cls: "b-gray" };
  }

  function renderCurriculum(school) {
    var entry = curriculumBySchool[school.id] || null;
    if (!entry || entry.status === "in_preparation" || !entry.courses || entry.courses.length === 0) {
      var fallbackUrl = (entry && entry.curriculumUrl) || school.sourceUrl || "";
      var linkHtml = isSafeHttpUrl(fallbackUrl)
        ? ' <a href="' + esc(fallbackUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(STR.currSourceLabel) + " ↗</a>"
        : "";
      return '<p class="sub-desc">' + esc(STR.currPending) + linkHtml + "</p>";
    }
    var staleHtml = entry.status === "stale" ? '<p><span class="badge b-amber">' + esc(STR.currStale) + "</span></p>" : "";
    var overview = pickLang(entry.overview, entry.overviewEn);
    var req = pickLang(entry.completionRequirements, entry.completionRequirementsEn);
    var tracks = (entry.tracks || []).map(function (t) {
      var lbl = pickLang(t.nameZh || t.nameOriginal, t.nameEn || t.nameOriginal);
      return '<span class="badge b-gray">' + esc(lbl) + "</span>";
    }).join(" ");
    var coursesHtml = (entry.courses || []).map(function (c) {
      var orig = c.nameOriginal || c.nameJa || c.nameEn || "";
      var disp = pickLang(c.nameZh || orig, c.nameEn || orig);
      var title = "<strong>" + esc(disp) + "</strong>" + (orig && orig.toLowerCase() !== disp.toLowerCase() ? " <span>(" + esc(orig) + ")</span>" : "");
      var ci = curriculumCatInfo(c.category);
      var summ = pickLang(c.summary, c.summaryEn);
      return '<li class="prep-topic"><div class="prep-topic-head">' + title
        + ' <span class="badge ' + ci.cls + '">' + esc(ci.label) + "</span></div>"
        + (summ ? '<div class="prep-item-notes">' + esc(summ) + "</div>" : "") + "</li>";
    }).join("");
    var srcHtml = isSafeHttpUrl(entry.sourceUrl)
      ? '<p class="prep-item-notes"><a href="' + esc(entry.sourceUrl) + '" target="_blank" rel="noopener noreferrer">'
        + esc(STR.currSourceLabel) + (entry.sourceYear ? " (" + esc(String(entry.sourceYear)) + ")" : "") + " ↗</a>"
        + (entry.lastVerified ? " · " + esc(entry.lastVerified) : "") + "</p>"
      : "";
    return staleHtml
      + (overview ? "<p>" + esc(overview) + "</p>" : "")
      + (req ? '<p class="prep-item-notes"><strong>' + esc(STR.currReqLabel) + "：</strong>" + esc(req) + "</p>" : "")
      + (tracks ? '<p class="prep-item-notes"><strong>' + esc(STR.currAreasLabel) + "：</strong>" + tracks + "</p>" : "")
      + '<ul class="prep-topics">' + coursesHtml + "</ul>" + srcHtml;
  }

  // Issue #141：成績單/畢業證明政策框（期限 null=未明文、0=明文不限）。
  function docPolicyHtml(school) {
    var pol = documentPolicies[school.id];
    if (!pol) return "";
    function validity(v) {
      if (v === null || v === undefined) return STR.docValidityUnspecified;
      if (v === 0) return STR.docValidityNone;
      return fmt(STR.docValidityMonths, { n: v });
    }
    var bits = [STR.docTranscript + ": " + validity(pol.transcriptValidityMonths),
      STR.docGradCert + ": " + validity(pol.graduationCertValidityMonths)];
    if (pol.originalRequirement === "original") bits.push(STR.docOriginal);
    else if (pol.originalRequirement === "original_after_upload") bits.push(STR.docOriginalAfter);
    if (pol.sealed === "required") bits.push(STR.docSealedRequired);
    else if (pol.sealed === "not_required") bits.push(STR.docSealedNot);
    if (pol.electronicAccepted === "accepted") bits.push(STR.docElectronicAccepted);
    else if (pol.electronicAccepted === "rejected") bits.push(STR.docElectronicRejected);
    var note = pickLang(pol.validityNote, pol.validityNoteEn);
    var trans = pickLang(pol.translationNote, pol.translationNoteEn);
    var src = isSafeHttpUrl(pol.sourceUrl)
      ? ' <a href="' + esc(pol.sourceUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(STR.docSource) + " ↗</a>" : "";
    return '<div class="prep-doc-policy"><strong>' + esc(STR.docPolicyTitle) + "</strong><br />"
      + esc(bits.join(" · "))
      + (note ? "<br />" + esc(note) : "") + (trans ? "<br />" + esc(trans) : "")
      + src + (pol.checkedAt ? " · " + esc(STR.docChecked) + " " + esc(pol.checkedAt) : "") + "</div>";
  }

  // 單校待辦清單分頁：材料三態按鈕（PUT /api/prep/progress 持久化，行為不變）。
  function renderMaterials(school) {
    var entry = prepBySchool[school.id];
    var mats = entry ? (entry.materials || []) : null;
    if (!mats || mats.length === 0) {
      // prep.json 無此校資料：顯示「資料整理中」，不擋其他學校（政策框仍顯示）。
      return docPolicyHtml(school) + '<p class="sub-desc">' + esc(STR.pendingData) + "</p>";
    }
    var done = mats.filter(function (m) { return statusOf(school.id, m.itemId) === "done"; }).length;
    var pct = Math.round((done / mats.length) * 100);
    var next = mats.filter(function (m) { return statusOf(school.id, m.itemId) !== "done"; })[0];
    var items = mats.map(function (m) {
      var st = statusOf(school.id, m.itemId);
      var notes = pickLang(m.notes, m.notesEn);
      return '<li class="prep-item">'
        + '<button type="button" class="prep-status prep-st-' + st + '" data-school="' + esc(school.id) + '" data-item="' + esc(m.itemId) + '" data-status="' + st + '">' + esc(STR["status_" + st]) + "</button>"
        + '<div class="prep-item-body"><div class="prep-item-name">' + esc(pickLang(m.name, m.nameEn)) + "</div>"
        + '<div class="prep-item-meta">' + materialMeta(m) + "</div>"
        + (notes ? '<div class="prep-item-notes">' + esc(notes) + "</div>" : "")
        + "</div></li>";
    }).join("");
    return docPolicyHtml(school) + '<div class="prep-progress"><div class="prep-bar"><div class="prep-bar-fill" style="width:' + pct + '%"></div></div>'
      + '<span class="prep-progress-text">' + esc(fmt(STR.progressTemplate, { d: done, t: mats.length })) + "</span></div>"
      + (next ? '<p class="prep-next">' + esc(STR.nextTodo) + "： " + esc(pickLang(next.name, next.nameEn)) + "</p>" : "")
      + '<ul class="prep-materials">' + items + "</ul>";
  }

  // 單校書類題目分頁：只顯示該校題目（跨校瀏覽仍在頁面下方題目庫）。
  function renderSchoolTopics(school) {
    var entry = prepBySchool[school.id];
    if (!entry) return '<p class="sub-desc">' + esc(STR.pendingData) + "</p>";
    var topics = entry.essayTopics || [];
    if (topics.length === 0) return '<p class="sub-desc">' + esc(STR.noTopics) + "</p>";
    return '<ul class="prep-topics">' + topics.map(function (t) {
      var word = t.wordLimit ? '<span class="prep-topic-word">' + esc(fmt(STR.wordLimitTemplate, { n: t.wordLimit })) + "</span>" : "";
      var notes = pickLang(t.notes, t.notesEn);
      return '<li class="prep-topic"><div class="prep-topic-head"><strong>' + esc(String(t.year)) + " · " + esc(t.round) + " · " + esc(topicCategoryLabel(t.category)) + "</strong> " + word + "</div>"
        + '<div class="prep-topic-prompt">' + esc(pickLang(t.prompt, t.promptEn)) + "</div>"
        + (notes ? '<div class="prep-item-notes">' + esc(notes) + "</div>" : "") + "</li>";
    }).join("") + "</ul>";
  }

  // 單校面試分頁：先接 Phase 3 interview.json。該校有專屬題目時顯示專屬題目
  // （entry.schoolQuestions，與通用題同形）；schools 仍空時顯示通用題目；
  // 皆無時顯示整理中，不編造。面試形式摘要（mode／時間／語言／面試官）與
  // 考點摘要（keyPoints）有值才顯示，null 欄位隱藏；status 為 pending 且
  // 無實質欄位時顯示整理中。
  // Issue #25 Phase 3：題目區下方接 AI 模擬口試、已核准社群投稿、我的投稿＋
  // 投稿表單；模擬口試不依賴 interview.json 內容，pending 校也可使用，
  // 但 interview.json 完全無該校條目時不顯示開始按鈕（見 renderMockSection）。
  function renderInterview(school) {
    var entry = interviewBySchool[school.id] || null;
    var format = entry && entry.format ? entry.format : null;
    var summaryHtml = renderInterviewFormat(entry);
    var keyPointsHtml = renderInterviewKeyPoints(entry);
    var questions = entry && entry.schoolQuestions ? entry.schoolQuestions : null;
    var body = "";
    if (questions && questions.length > 0) {
      body = summaryHtml + keyPointsHtml + renderInterviewList(questions, null);
    } else if (entry && format && format.status === "pending" && !summaryHtml && !keyPointsHtml) {
      body = '<p class="sub-desc">' + esc(STR.interviewPending) + "</p>";
    } else if (interviewGeneric.length > 0) {
      body = summaryHtml + keyPointsHtml + renderInterviewList(interviewGeneric, STR.interviewGenericTitle);
    } else {
      body = summaryHtml + keyPointsHtml + '<p class="sub-desc">' + esc(STR.interviewPending) + "</p>";
    }
    loadInterviewExtras(school);
    return body + renderMockSection(school) + renderCommunitySection(school) + renderSubmissionSection(school);
  }
  // Issue #25 Phase 3：面試分頁附加資料（用量、已核准投稿、我的投稿）。
  // 進分頁時才抓；失敗不擋題目區，只是不顯示對應區塊；各以旗標防重複抓取。
  // 抓回後若仍停在同一校面試分頁才重繪，避免切走後亂刷畫面。
  function refreshInterviewIfCurrent(schoolId) {
    if (selectedSchoolId === schoolId && activeTab === "interview") renderDetail();
  }
  function loadInterviewExtras(school) {
    if (!loggedIn) return;
    if (!mockUsageLoaded && !mockUsageLoading) {
      mockUsageLoading = true;
      fetch(API_BASE + "/api/prep/interview/usage", { credentials: "include" })
        .then(function (res) { if (!res.ok) throw new Error("usage:" + res.status); return res.json(); })
        .then(function (json) { mockUsage = json; mockUsageLoaded = true; refreshInterviewIfCurrent(school.id); })
        .catch(function () { mockUsageLoaded = true; })
        .then(function () { mockUsageLoading = false; });
    }
    if (!communityLoaded[school.id] && !communityLoading[school.id]) {
      communityLoading[school.id] = true;
      fetch(API_BASE + "/api/prep/interview/submissions?schoolId=" + encodeURIComponent(school.id), { credentials: "include" })
        .then(function (res) { if (!res.ok) throw new Error("subs:" + res.status); return res.json(); })
        .then(function (json) { communityBySchool[school.id] = json.submissions || []; communityLoaded[school.id] = true; refreshInterviewIfCurrent(school.id); })
        .catch(function () { communityLoaded[school.id] = true; communityBySchool[school.id] = []; })
        .then(function () { communityLoading[school.id] = false; });
    }
    if (!myLoaded && !myLoading) {
      myLoading = true;
      fetch(API_BASE + "/api/prep/interview/submissions/mine", { credentials: "include" })
        .then(function (res) { if (!res.ok) throw new Error("mine:" + res.status); return res.json(); })
        .then(function (json) { mySubmissions = json.submissions || []; myLoaded = true; refreshInterviewIfCurrent(school.id); })
        .catch(function () { myLoaded = true; mySubmissions = []; })
        .then(function () { myLoading = false; });
    }
  }
  // 模擬口試／投稿訊息以狀態變數保存，跨重繪不消失（重繪會重建訊息元素）。
  var mockMsgState = null;
  var subMsgState = null;
  function setMockMsg(text, isError) {
    mockMsgState = text ? { text: text, isError: !!isError } : null;
    var m = $("mock-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  function setSubMsg(text, isError) {
    subMsgState = text ? { text: text, isError: !!isError } : null;
    var m = $("sub-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  // Issue #125：輸入框字數提示＋即時計數（mock 主題 500／回答 1,000／投稿
  // 題目與英文題目各 500）。計數以 value.length 計算（與 maxlength 行為一致）；
  // 達警示門檻（上限九成）轉警示色，達上限與超過上限皆紅字但文案區分
  // （語音／自動帶入以 JS 寫 value 不受 maxlength 限制，可能真的超限，
  // 寫入後須主動呼叫 updateCharCount 同步，見 startVoiceInput／
  // bringResearchToMock）。一般輸入／貼上由 prep-detail 的 input 委派更新。
  var CHAR_COUNT_FIELDS = {
    "mock-topic": { countId: "mock-topic-count", max: 500, warnAt: 450 },
    "mock-answer": { countId: "mock-answer-count", max: 1000, warnAt: 900 },
    "sub-question": { countId: "sub-question-count", max: 500, warnAt: 450 },
    "sub-question-en": { countId: "sub-question-en-count", max: 500, warnAt: 450 }
  };
  function charMaxLabel(max) { return max === 1000 ? "1,000" : String(max); }
  function charCountState(len, cfg) {
    if (len > cfg.max) return { cls: " prep-char-over", warn: fmt(STR.charOverLimitTemplate, { m: charMaxLabel(cfg.max) }) };
    if (len === cfg.max) return { cls: " prep-char-over", warn: fmt(STR.charAtLimitTemplate, { m: charMaxLabel(cfg.max) }) };
    if (len >= cfg.warnAt) return { cls: " prep-char-warn-state", warn: "" };
    return { cls: "", warn: "" };
  }
  function charCountHtml(fieldId, hint, initialValue) {
    var cfg = CHAR_COUNT_FIELDS[fieldId];
    var len = (initialValue || "").length;
    var st = charCountState(len, cfg);
    return '<span class="prep-char-count"><span class="prep-char-hint">' + esc(hint) + "</span>"
      + ' <span id="' + cfg.countId + '" class="prep-char-count-num' + st.cls + '" aria-live="polite">'
      + esc(fmt(STR.charCountTemplate, { n: len, m: charMaxLabel(cfg.max) })) + "</span>"
      + ' <span id="' + cfg.countId + '-warn" class="prep-char-warn" aria-live="polite">' + esc(st.warn) + "</span></span>";
  }
  function updateCharCount(fieldId) {
    var cfg = CHAR_COUNT_FIELDS[fieldId];
    if (!cfg) return;
    var el = $(fieldId);
    var countEl = $(cfg.countId);
    if (!el || !countEl) return;
    var len = (el.value || "").length;
    var st = charCountState(len, cfg);
    countEl.textContent = fmt(STR.charCountTemplate, { n: len, m: charMaxLabel(cfg.max) });
    countEl.className = "prep-char-count-num" + st.cls;
    var warnEl = $(cfg.countId + "-warn");
    if (warnEl) warnEl.textContent = st.warn;
  }
  // 進行中的模擬會話暫存（#19 前例：只用 sessionStorage）：重整頁面後可續答；
  // 完成、重開或失效即清除。存取失敗不擋口試。
  function saveMockSession() {
    try {
      if (typeof window === "undefined" || !window.sessionStorage) return;
      if (mockSession && !mockSession.done) window.sessionStorage.setItem("mockInterviewSession", JSON.stringify(mockSession));
      else window.sessionStorage.removeItem("mockInterviewSession");
    } catch (e) { /* 暫存失敗不擋口試 */ }
  }
  function restoreMockSession() {
    try {
      if (typeof window === "undefined" || !window.sessionStorage) return;
      var raw = window.sessionStorage.getItem("mockInterviewSession");
      if (!raw) return;
      var s = JSON.parse(raw);
      if (s && s.sessionId && s.schoolId && schoolsById[s.schoolId]) mockSession = s;
    } catch (e) { mockSession = null; }
  }
  // 語音用免費 Web Speech API：功能偵測，不支援時按鈕隱藏、不報錯；MVP 不接付費 STT。
  function speechSupported() {
    try {
      return typeof window !== "undefined" && !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    } catch (e) { return false; }
  }
  function ttsSupported() {
    try {
      return typeof window !== "undefined" && !!window.speechSynthesis && typeof SpeechSynthesisUtterance === "function";
    } catch (e) { return false; }
  }
  function mockQuotaHtml() {
    if (!mockUsage) return "";
    var text = fmt(STR.mockQuotaTemplate, { t: mockUsage.remainingToday, m: mockUsage.remainingMonth });
    if (mockUsage.bonusMonth) text += " " + fmt(STR.mockBonusTemplate, { n: mockUsage.bonusMonth });
    return '<p id="mock-quota" class="sub-desc">' + esc(text) + "</p>";
  }
  // Issue #25 Phase 3：AI 模擬口試區（面試分頁內，每校一個入口）。
  // 未開始：研究主題（可選，500 字上限）＋開始按鈕；進行中：歷程（提問＋
  // 回答＋每輪回饋）、輪次指示、目前提問、回答框、語音輸入／朗讀按鈕；
  // 第 6 輪結束：顯示總結建議。未登入只顯示登入提示。
  function renderMockSection(school) {
    var html = '<div class="prep-mock"><h3 class="prep-prof-title">' + esc(STR.mockTitle) + "</h3>"
      + '<p class="sub-desc">' + esc(STR.mockDesc) + "</p>";
    if (!loggedIn) {
      return html + '<p class="sub-desc">' + esc(STR.mockLogin) + "</p></div>";
    }
    // 該校在 interview.json 無條目時 Worker 端 start 回 400 unknown_school_id：
    // 按鈕不顯示，改為說明，避免使用者點了開始卻收到「暫時無法使用」。
    if (!interviewBySchool[school.id]) {
      return html + '<p class="sub-desc">' + esc(STR.mockNoData) + '</p></div>';
    }
    html += mockQuotaHtml();
    html += '<p id="mock-msg" class="sub-msg' + (mockMsgState && mockMsgState.isError ? " sub-msg-error" : "") + '" role="status" aria-live="polite">' + (mockMsgState ? esc(mockMsgState.text) : "") + "</p>";
    var session = mockSession && mockSession.schoolId === school.id ? mockSession : null;
    if (!session) {
      // Issue #76：「帶入模擬口試練習」預填主題（僅該校或未指定學校時）。
      var pendingTopic = pendingMockTopic && (!pendingMockSchoolId || pendingMockSchoolId === school.id)
        ? pendingMockTopic : "";
      html += '<div class="prep-mock-start"><label>' + esc(STR.mockTopicLabel)
        + ' <textarea id="mock-topic" rows="2" maxlength="500" placeholder="' + esc(STR.mockTopicPlaceholder) + '" aria-label="' + esc(STR.mockTopicLabel) + '">' + esc(pendingTopic) + "</textarea>"
        + charCountHtml("mock-topic", STR.mockTopicHint, pendingTopic) + "</label>"
        + '<label class="prep-mock-email"><input type="checkbox" id="mock-email-report" checked> ' + esc(STR.mockEmailReport) + "</label>"
        + '<div class="prep-match-controls"><button type="button" class="btn-primary" data-mock-action="start">' + esc(STR.mockStart) + "</button></div></div>";
      return html + "</div>";
    }
    var historyHtml = session.history.map(function (h) {
      return '<div class="prep-mock-turn"><div class="prep-mock-q"><strong>' + esc(STR.mockQuestionLabel) + "：</strong>" + esc(h.question) + "</div>"
        + (h.answer ? '<div class="prep-mock-a"><strong>' + esc(STR.mockAnswerLabel) + "：</strong>" + esc(h.answer) + "</div>" : "")
        + (h.feedback ? '<div class="prep-mock-feedback"><strong>' + esc(STR.mockFeedbackLabel) + "：</strong>" + esc(h.feedback) + "</div>" : "")
        + "</div>";
    }).join("");
    html += '<div class="prep-mock-chat">' + historyHtml;
    if (session.done) {
      html += "<p><strong>" + esc(STR.mockDone) + "</strong></p>";
      if (session.summary) {
        html += '<h4 class="prep-prof-group">' + esc(STR.mockSummaryTitle) + '</h4><p class="sub-desc">' + esc(session.summary) + "</p>";
      }
      html += '<div class="prep-match-controls"><button type="button" class="btn-primary" data-mock-action="new">' + esc(STR.mockNew) + "</button></div>";
    } else {
      html += '<p><span class="badge b-blue">' + esc(fmt(STR.mockRoundTemplate, { n: session.round, m: session.maxRounds })) + "</span></p>"
        + '<div class="prep-mock-q"><strong>' + esc(STR.mockQuestionLabel) + "：</strong>" + esc(session.currentQuestion || "") + "</div>"
        + '<div class="prep-match-controls">'
        + '<button type="button" class="btn-secondary" data-mock-action="speak"' + (ttsSupported() ? "" : " hidden") + ">" + esc(STR.mockSpeak) + "</button>"
        + '<button type="button" class="btn-secondary" data-mock-action="voice"' + (speechSupported() ? "" : " hidden") + ">" + esc(STR.mockVoice) + "</button></div>"
        + '<label>' + esc(STR.mockAnswerLabel)
        + ' <textarea id="mock-answer" rows="4" maxlength="1000" placeholder="' + esc(STR.mockAnswerPlaceholder) + '" aria-label="' + esc(STR.mockAnswerLabel) + '"></textarea>'
        + charCountHtml("mock-answer", STR.mockAnswerHint, "") + "</label>"
        + '<div class="prep-match-controls"><button type="button" class="btn-primary" data-mock-action="send">' + esc(STR.mockSend) + "</button></div>";
    }
    return html + "</div></div>";
  }
  function speakQuestion() {
    try {
      if (!ttsSupported() || !mockSession) return;
      var synth = window.speechSynthesis;
      synth.cancel();
      var u = new SpeechSynthesisUtterance(mockSession.currentQuestion || "");
      u.lang = PAGE_LANG === "en" ? "en-US" : "ja-JP";
      synth.speak(u);
    } catch (e) { /* 朗讀失敗不報錯 */ }
  }
  function startVoiceInput(btn) {
    try {
      if (!speechSupported()) return;
      var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      var rec = new SR();
      rec.lang = PAGE_LANG === "en" ? "en-US" : "ja-JP";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      var origText = btn ? btn.textContent : "";
      if (btn) { btn.disabled = true; btn.textContent = STR.mockVoiceListening; }
      rec.onresult = function (ev) {
        var transcript = "";
        try {
          var res = ev.results[0];
          if (res && res[0]) transcript = res[0].transcript || "";
        } catch (e) { transcript = ""; }
        var ansEl = $("mock-answer");
        if (ansEl && transcript) {
          ansEl.value = (ansEl.value ? ansEl.value + " " : "") + transcript;
          // Issue #125：JS 寫 value 不觸發 input 也不受 maxlength 限制，主動同步計數。
          updateCharCount("mock-answer");
        }
      };
      rec.onend = function () { if (btn) { btn.disabled = false; btn.textContent = origText || STR.mockVoice; } };
      rec.onerror = function () { if (btn) { btn.disabled = false; btn.textContent = origText || STR.mockVoice; } };
      rec.start();
    } catch (e) { if (btn) { btn.disabled = false; btn.textContent = STR.mockVoice; } }
  }
  // Issue #25 Phase 3：模擬口試操作（委派自 onPrepClick）。
  // 401 登入過期、429 額度用完（剩餘歸零，提示明日／下月恢復）、502 服務暫時不可用。
  function handleMockAction(action, btn) {
    if (!loggedIn) { setMockMsg(STR.mockLogin, true); return; }
    if (action === "new") {
      mockSession = null;
      saveMockSession();
      setMockMsg("", false);
      renderDetail();
      return;
    }
    if (action === "speak") { speakQuestion(); return; }
    if (action === "voice") { startVoiceInput(btn); return; }
    var schoolId = selectedSchoolId;
    if (!schoolId) return;
    if (action === "start") {
      var topicEl = $("mock-topic");
      // Issue #125：不靜默 slice 截斷；超限由後端 topic_too_long 回紅字提示。
      var topic = topicEl ? topicEl.value.trim() : "";
      if (btn) { btn.disabled = true; btn.textContent = STR.mockStarting; }
      setMockMsg("", false);
      var body = { action: "start", schoolId: schoolId };
      if (topic) body.researchTopic = topic;
      var emailEl = $("mock-email-report");
      var emailReport = !emailEl || emailEl.checked;
      fetch(API_BASE + "/api/prep/interview/mock", {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      }).then(function (res) {
        if (res.status === 401) { if (btn) { btn.disabled = false; btn.textContent = STR.mockStart; } setMockMsg(STR.mockSessionExpired, true); throw new Error("mock:401"); }
        if (res.status === 429) {
          return res.json().catch(function () { return {}; }).then(function (json) {
            if (mockUsage) {
              if (json && typeof json.remainingToday === "number") mockUsage.remainingToday = json.remainingToday;
              if (json && typeof json.remainingMonth === "number") mockUsage.remainingMonth = json.remainingMonth;
            }
            if (btn) { btn.disabled = false; btn.textContent = STR.mockStart; }
            setMockMsg(STR.mockLimit, true);
            renderDetail();
            throw new Error("mock:429");
          });
        }
        if (res.status === 400) {
          // Issue #125：topic_too_long 顯示含 500 字上限的紅字（比照
          // answer_too_long），不重繪，保留已輸入主題。
          return res.json().catch(function () { return {}; }).then(function (json) {
            var err = (json && json.error) || "";
            if (btn) { btn.disabled = false; btn.textContent = STR.mockStart; }
            setMockMsg(err === "topic_too_long" ? STR.mockTopicTooLong : STR.mockServiceError, true);
            throw new Error("mock:400:kept");
          });
        }
        if (!res.ok) throw new Error("mock:" + res.status);
        return res.json();
      }).then(function (json) {
        mockSession = {
          sessionId: json.sessionId, schoolId: schoolId,
          round: json.round || 1, maxRounds: json.maxRounds || 6,
          currentQuestion: json.question || "", history: [], done: false, summary: null,
          emailReport: emailReport
        };
        if (mockUsage) {
          if (typeof json.remainingToday === "number") mockUsage.remainingToday = json.remainingToday;
          if (typeof json.remainingMonth === "number") mockUsage.remainingMonth = json.remainingMonth;
        }
        saveMockSession();
        setMockMsg("", false);
        renderDetail();
      }).catch(function (e) {
        if (String(e.message).indexOf("mock:401") === 0 || String(e.message).indexOf("mock:429") === 0) return;
        if (String(e.message).indexOf("mock:400") === 0) return;
        // 其他錯誤（5xx／網路）：不重繪，保留已輸入的研究主題，只提示並恢復按鈕。
        if (btn) { btn.disabled = false; btn.textContent = STR.mockStart; }
        setMockMsg(STR.mockServiceError, true);
      });
      return;
    }
    if (action === "send") {
      if (!mockSession || mockSession.schoolId !== schoolId) return;
      var answerEl = $("mock-answer");
      var answer = answerEl ? answerEl.value.trim() : "";
      if (!answer) { setMockMsg(STR.mockEmptyAnswer, true); return; }
      if (btn) { btn.disabled = true; btn.textContent = STR.mockSending; }
      setMockMsg("", false);
      fetch(API_BASE + "/api/prep/interview/mock", {
        method: "POST", credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "answer", sessionId: mockSession.sessionId, answer: answer, emailReport: mockSession.emailReport !== false })
      }).then(function (res) {
        if (res.status === 401) { if (btn) { btn.disabled = false; btn.textContent = STR.mockSend; } setMockMsg(STR.mockSessionExpired, true); throw new Error("mock:401"); }
        if (res.status === 400 || res.status === 404) {
          // 後端錯誤碼（worker/src/mock.js）：只有會話失效才清空——
          // session_finished／invalid_session_id（400）、session_not_found（404）；
          // answer_too_long 與其他 400 會話仍有效，只提示、不重繪，保留進度與已輸入文字。
          return res.json().catch(function () { return {}; }).then(function (json) {
            var err = (json && json.error) || "";
            if (err === "answer_too_long") {
              if (btn) { btn.disabled = false; btn.textContent = STR.mockSend; }
              setMockMsg(STR.mockAnswerTooLong, true);
              throw new Error("mock:400:kept");
            }
            if (err === "session_finished" || err === "invalid_session_id" || err === "session_not_found") {
              mockSession = null; saveMockSession();
              setMockMsg(STR.mockSessionInvalid, true); renderDetail();
              throw new Error("mock:400");
            }
            if (btn) { btn.disabled = false; btn.textContent = STR.mockSend; }
            setMockMsg(STR.mockServiceError, true);
            throw new Error("mock:400:kept");
          });
        }
        if (!res.ok) throw new Error("mock:" + res.status);
        return res.json();
      }).then(function (json) {
        mockSession.history.push({ question: mockSession.currentQuestion, answer: answer, feedback: json.feedback || "" });
        if (json.done) {
          mockSession.done = true;
          mockSession.summary = json.summary || null;
          mockSession.currentQuestion = "";
        } else {
          mockSession.currentQuestion = json.question || "";
          mockSession.round = json.round || mockSession.round;
          mockSession.maxRounds = json.maxRounds || mockSession.maxRounds;
        }
        saveMockSession();
        setMockMsg("", false);
        renderDetail();
        if (json.done) loadReports();
      }).catch(function (e) {
        if (String(e.message).indexOf("mock:401") === 0 || String(e.message).indexOf("mock:400") === 0) return;
        // 其他錯誤（5xx／網路）：不重繪，保留會話進度與已輸入回答，只提示並恢復按鈕。
        if (btn) { btn.disabled = false; btn.textContent = STR.mockSend; }
        setMockMsg(STR.mockServiceError, true);
      });
      return;
    }
  }
  function subCategoryLabel(c) {
    // 後端 SUBMISSION_CATEGORIES 三值（worker/src/submissions.js:61），與
    // data/interview.json 通用題 category 一致；未知值視為一般題。
    if (c === "general") return STR.subCatGeneral;
    if (c === "school") return STR.subCatSchool;
    if (c === "followup") return STR.subCatFollowup;
    return STR.subCatGeneral;
  }
  // Issue #25 Phase 3：已核准社群投稿（GET submissions，只含已核准，公開讀）。
  function renderCommunitySection(school) {
    var list = communityBySchool[school.id] || [];
    if (list.length === 0) return "";
    var items = list.map(function (s) {
      return '<li class="prep-interview-q"><div class="prep-topic-prompt">' + esc(pickLang(s.question, s.questionEn)) + "</div>"
        + '<div class="prep-item-meta">' + esc(String(s.year)) + " · " + esc(s.round || "") + " · " + esc(subCategoryLabel(s.category))
        + ' <span class="prep-source-badge">' + esc(STR.subCommunityBadge) + "</span></div></li>";
    }).join("");
    return '<h3 class="prep-prof-title">' + esc(STR.subCommunityTitle) + "</h3>"
      + '<ul class="prep-topics">' + items + "</ul>";
  }
  function subStatusLabel(status) {
    if (status === "approved") return STR.subStatusApproved;
    if (status === "rejected") return STR.subStatusRejected;
    return STR.subStatusPending;
  }
  // Issue #25 Phase 3：我的投稿（小字狀態）＋投稿表單（登入才顯示）。
  // 欄位只有學校（預設當前校，不可改）、年度、輪次、分類、題目、題目英文
  // （可選）、CC BY-NC 授權同意；不提供姓名、公司、職歷等個資欄位。
  function renderSubmissionSection(school) {
    var html = '<div class="prep-sub"><h3 class="prep-prof-title">' + esc(STR.subTitle) + "</h3>"
      + '<p class="sub-desc">' + esc(STR.subDesc) + "</p>";
    if (!loggedIn) {
      return html + '<p class="sub-desc">' + esc(STR.subLogin) + "</p></div>";
    }
    var mine = (mySubmissions || []).filter(function (s) { return s.schoolId === school.id; });
    if (mine.length > 0) {
      html += '<h4 class="prep-prof-group">' + esc(STR.subMineTitle) + "</h4><ul class=\"prep-topics\">" + mine.map(function (s) {
        return '<li class="prep-interview-q"><div class="prep-topic-prompt">' + esc(pickLang(s.question, s.questionEn)) + "</div>"
          + '<div class="prep-item-meta">' + esc(String(s.year)) + " · " + esc(s.round || "") + " · " + esc(subCategoryLabel(s.category))
          + " · " + esc(subStatusLabel(s.status)) + "</div></li>";
      }).join("") + "</ul>";
    }
    html += '<p id="sub-msg" class="sub-msg' + (subMsgState && subMsgState.isError ? " sub-msg-error" : "") + '" role="status" aria-live="polite">' + (subMsgState ? esc(subMsgState.text) : "") + "</p>"
      + '<div class="prep-sub-form">'
      + "<p><strong>" + esc(STR.subSchoolLabel) + "：</strong>" + esc(schoolName(school)) + "</p>"
      + "<label>" + esc(STR.subYearLabel) + ' <input id="sub-year" type="text" inputmode="numeric" maxlength="4" placeholder="2025" aria-label="' + esc(STR.subYearLabel) + '"></label>'
      + "<label>" + esc(STR.subRoundLabel) + ' <input id="sub-round" type="text" maxlength="20" placeholder="' + esc(STR.subRoundPlaceholder) + '" aria-label="' + esc(STR.subRoundLabel) + '"></label>'
      + "<label>" + esc(STR.subCategoryLabel) + ' <select id="sub-category" aria-label="' + esc(STR.subCategoryLabel) + '">'
      + '<option value="general">' + esc(STR.subCatGeneral) + "</option>"
      + '<option value="school">' + esc(STR.subCatSchool) + "</option>"
      + '<option value="followup">' + esc(STR.subCatFollowup) + "</option>"
      + "</select></label>"
      + "<label>" + esc(STR.subQuestionLabel) + ' <textarea id="sub-question" rows="3" maxlength="500" aria-label="' + esc(STR.subQuestionLabel) + '"></textarea>'
      + charCountHtml("sub-question", STR.subQuestionHint, "") + "</label>"
      + "<label>" + esc(STR.subQuestionEnLabel) + ' <textarea id="sub-question-en" rows="2" maxlength="500" aria-label="' + esc(STR.subQuestionEnLabel) + '"></textarea>'
      + charCountHtml("sub-question-en", STR.subQuestionEnHint, "") + "</label>"
      + '<label class="prep-sub-consent"><input id="sub-consent" type="checkbox"> ' + esc(STR.subConsent) + "</label>"
      + '<div class="prep-match-controls"><button type="button" class="btn-primary" data-sub-action="submit">' + esc(STR.subSubmit) + "</button></div>"
      + "</div></div>";
    return html;
  }
  // Issue #25 Phase 3：投稿送出（委派自 onPrepClick）。未勾 CC BY-NC 同意不送出；
  // 401 顯示登入提示；成功顯示 pending 待審核說明，並把該篇加入我的投稿。
  function handleSubAction(action, btn) {
    if (action !== "submit") return;
    if (!loggedIn) { setSubMsg(STR.subLogin, true); return; }
    var consentEl = $("sub-consent");
    if (!consentEl || !consentEl.checked) { setSubMsg(STR.subConsentRequired, true); return; }
    var yearEl = $("sub-year"), roundEl = $("sub-round"), catEl = $("sub-category"),
      qEl = $("sub-question"), qEnEl = $("sub-question-en");
    var year = yearEl ? yearEl.value.trim() : "";
    var round = roundEl ? roundEl.value.trim() : "";
    var category = catEl ? catEl.value : "general";
    var question = qEl ? qEl.value.trim() : "";
    var questionEn = qEnEl ? qEnEl.value.trim() : "";
    if (!/^\d{4}$/.test(year) || !round || !question) { setSubMsg(STR.subMissing, true); return; }
    if (btn) { btn.disabled = true; btn.textContent = STR.subSubmitting; }
    setSubMsg("", false);
    var body = { schoolId: selectedSchoolId, year: Number(year), round: round, category: category, question: question, consent: true };
    if (questionEn) body.questionEn = questionEn;
    fetch(API_BASE + "/api/prep/interview/submissions", {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (res) {
      if (res.status === 401) { if (btn) { btn.disabled = false; btn.textContent = STR.subSubmit; } setSubMsg(STR.subLogin, true); throw new Error("sub:401"); }
      if (res.status === 429) {
        // Issue #125：每日投稿上限 10 篇（submission_daily_limit）紅字提示，
        // 不重繪，保留已填表單。
        return res.json().catch(function () { return {}; }).then(function (json) {
          var err = (json && json.error) || "";
          if (btn) { btn.disabled = false; btn.textContent = STR.subSubmit; }
          setSubMsg(err === "submission_daily_limit" ? STR.subDailyLimit : STR.mockSubError, true);
          throw new Error("sub:429");
        });
      }
      if (res.status === 400) {
        // 後端錯誤碼（worker/src/submissions.js）：400 不重繪，保留已填表單；
        // 超字（question_too_long／question_en_too_long）顯示專屬提示。
        return res.json().catch(function () { return {}; }).then(function (json) {
          var err = (json && json.error) || "";
          if (btn) { btn.disabled = false; btn.textContent = STR.subSubmit; }
          if (err === "question_too_long" || err === "question_en_too_long") setSubMsg(STR.subQuestionTooLong, true);
          else setSubMsg(STR.mockSubError, true);
          throw new Error("sub:400");
        });
      }
      if (!res.ok) throw new Error("sub:" + res.status);
      return res.json();
    }).then(function (json) {
      if (mySubmissions) {
        mySubmissions.unshift({ id: json.id || "", schoolId: selectedSchoolId, year: Number(year), round: round, category: category, question: question, questionEn: questionEn, status: "pending" });
      }
      setSubMsg(STR.subPending, false);
      renderDetail();
    }).catch(function (e) {
      if (String(e.message).indexOf("sub:401") === 0 || String(e.message).indexOf("sub:400") === 0 || String(e.message).indexOf("sub:429") === 0) return;
      setSubMsg(STR.mockSubError, true);
      renderDetail();
    });
  }
  // 面試形式摘要：只顯示有值的欄位；mode 為 unknown 視為缺值不顯示。
  function renderInterviewFormat(entry) {
    if (!entry || !entry.format) return "";
    var f = entry.format;
    var rows = [];
    var modeLabel = null;
    if (f.mode === "onsite") modeLabel = STR.interviewModeOnsite;
    else if (f.mode === "online") modeLabel = STR.interviewModeOnline;
    else if (f.mode === "both") modeLabel = STR.interviewModeBoth;
    if (modeLabel) rows.push({ label: STR.interviewMode, value: modeLabel });
    if (typeof f.durationMinutes === "number") {
      rows.push({ label: STR.interviewDuration, value: fmt(STR.interviewDurationTemplate, { d: f.durationMinutes }) });
    }
    if (f.language) rows.push({ label: STR.interviewLanguage, value: f.language });
    var part = pickLang(f.participants, f.participantsEn);
    if (part) rows.push({ label: STR.interviewParticipants, value: part });
    if (rows.length === 0) return "";
    return '<h3 class="prep-prof-title">' + esc(STR.interviewFormat) + "</h3>"
      + '<dl class="prep-interview-format">' + rows.map(function (r) {
        return "<dt>" + esc(r.label) + "</dt><dd>" + esc(r.value) + "</dd>";
      }).join("") + "</dl>";
  }
  // 考點摘要（keyPoints／keyPointsEn，契約為字串或 null）：有值才渲染。
  function renderInterviewKeyPoints(entry) {
    if (!entry) return "";
    var kp = pickLang(entry.keyPoints, entry.keyPointsEn);
    if (typeof kp !== "string" || !kp) return "";
    return '<h3 class="prep-prof-title">' + esc(STR.interviewKeyPoints) + "</h3>"
      + '<p class="sub-desc">' + esc(kp) + "</p>";
  }
  function renderInterviewList(questions, heading) {
    var items = questions.map(function (q) {
      var fus = PAGE_LANG === "en" ? (q.followUpsEn || q.followUps || []) : (q.followUps || q.followUpsEn || []);
      var fuHtml = fus.length > 0
        ? '<div class="prep-prof-notes">' + esc(STR.interviewFollowUps) + "：</div><ul class=\"prep-interview-followups\">"
          + fus.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>"
        : "";
      return '<li class="prep-interview-q"><div class="prep-topic-prompt">' + esc(pickLang(q.question, q.questionEn)) + "</div>" + fuHtml + "</li>";
    }).join("");
    return (heading ? '<h3 class="prep-prof-title">' + esc(heading) + "</h3>" : "")
      + '<ul class="prep-topics">' + items + "</ul>";
  }

  // Dashboard 總覽：整體完成率、下一截止日、已完成材料、目標學校數。
  // prep.json 為空（total === 0）時不報錯：完成率與材料數顯示「—」，並附資料整理中提示。
  // 匯總由 renderSchoolTable() 在同一遍遍歷中算出並傳入，避免重算 nextDeadline 與材料進度。
  function renderOverview(summary) {
    var host = $("prep-overview");
    if (!host) return;
    var total = summary.total, done = summary.done, nearest = summary.nearest;
    var pct = total > 0 ? Math.round((done / total) * 100) : null;
    function stat(label, value, sub) {
      return '<div class="prep-stat"><div class="prep-stat-value">' + value + "</div>"
        + (sub ? '<div class="prep-stat-sub">' + esc(sub) + "</div>" : "")
        + '<div class="prep-stat-label">' + esc(label) + "</div></div>";
    }
    host.innerHTML = stat(STR.overallLabel, pct === null ? "—" : pct + "%")
      + stat(STR.nextDeadlineLabel,
          nearest ? esc(nearest.date) + " · " + esc(daysLabel(nearest.days)) + (nearest.kind ? " · " + esc(nearest.kind) : "") : "—",
          nearest ? "" : STR.noDeadlines)
      + stat(STR.materialsLabel, total > 0 ? done + "/" + total : "—")
      + stat(STR.targetSchoolsLabel, String(targetSchools.length));
    var note = $("prep-overview-note");
    if (note) {
      if (total === 0) { note.textContent = STR.pendingData; note.hidden = false; }
      else { note.hidden = true; }
    }
  }


  // Issue #121：共通材料 canonical itemId 統一雙語名稱（各校原始名稱寫法不一，
  // 共通區塊不可直接取第一間學校的 name；未知 itemId fallback 該校名稱）。
  var commonBusy = {}; // Issue #121：共通進度送出中旗標（防連點競態）
  var COMMON_NAMES = {
    graduation_certificate: ["畢業（見込）證明書", "Certificate of (Expected) Graduation"],
    transcript: ["成績證明書", "Academic Transcript"],
    application_form: ["入學願書／申請表", "Application Form"],
    passport_copy: ["護照影本", "Copy of Passport"],
    jlpt_score: ["日語能力證明（JLPT 等）", "Japanese Language Proficiency Certificate"],
    statement_of_purpose: ["志望理由書", "Statement of Purpose"],
    recommendation_letter: ["推薦書", "Letter of Recommendation"],
    english_score: ["英語能力證明", "English Proficiency Score Report"],
    cv_resume: ["履歷書／職務經歷書", "Curriculum Vitae / Resume"],
    work_certificate: ["在職證明書", "Certificate of Employment"],
    research_plan: ["研究計畫書", "Research Plan"],
    essay: ["小論文／課題論文", "Essay"],
    financial_proof: ["財力證明", "Proof of Financial Resources"],
    gmat_gre: ["GMAT／GRE 成績", "GMAT / GRE Score Report"]
  };
  function commonName(itemId, fallback) {
    var pair = COMMON_NAMES[itemId];
    if (pair) return PAGE_LANG === "en" ? pair[1] : pair[0];
    return fallback || itemId;
  }
  // Issue #121：共通材料彙整（itemId 出現在 ≥2 間目標學校、排除 other_* 校別專屬項）。
  function commonMaterials() {
    var byItem = {}, order = [];
    targetSchools.forEach(function (school) {
      var entry = prepBySchool[school.id];
      (entry ? (entry.materials || []) : []).forEach(function (m) {
        if (!m.itemId || m.itemId.indexOf("other_") === 0) return;
        if (!byItem[m.itemId]) { byItem[m.itemId] = []; order.push(m.itemId); }
        byItem[m.itemId].push({ school: school, material: m });
      });
    });
    return order.filter(function (id) { return byItem[id].length >= 2; })
      .map(function (id) { return { itemId: id, entries: byItem[id] }; })
      .sort(function (a, b) { return b.entries.length - a.entries.length; });
  }
  function commonStatus(entries, itemId) {
    var sts = entries.map(function (e) { return statusOf(e.school.id, itemId); });
    if (sts.every(function (s) { return s === "done"; })) return "done";
    if (sts.every(function (s) { return s === "todo"; })) return "todo";
    return "doing";
  }
  function renderCommon() {
    var section = $("prep-common-section"), host = $("prep-common");
    if (!section || !host) return;
    var list = targetSchools.length >= 2 ? commonMaterials() : [];
    if (list.length === 0) { section.hidden = true; host.innerHTML = ""; return; }
    section.hidden = false;
    host.innerHTML = '<ul class="prep-materials">' + list.map(function (g) {
      var st = commonStatus(g.entries, g.itemId);
      var maxCopies = 0, anyOriginal = false, anyTranslation = false, reqCount = 0;
      g.entries.forEach(function (e) {
        if (e.material.copies > maxCopies) maxCopies = e.material.copies;
        if (e.material.original) anyOriginal = true;
        if (e.material.translation) anyTranslation = true;
        if (e.material.required) reqCount++;
      });
      var bits = [fmt(STR.commonSchoolsTemplate, { n: g.entries.length }),
        reqCount === g.entries.length ? STR.commonRequiredAll : STR.commonRequiredSome];
      if (maxCopies) bits.push(fmt(STR.commonMaxCopiesTemplate, { n: maxCopies }));
      if (anyOriginal) bits.push(STR.original);
      if (anyTranslation) bits.push(STR.translation);
      var detail = g.entries.map(function (e) {
        var sep = PAGE_LANG === "en" ? ": " : "：", lp = PAGE_LANG === "en" ? " (" : "（", rp = PAGE_LANG === "en" ? ")" : "）";
        return '<li>' + esc(schoolName(e.school)) + sep + esc(pickLang(e.material.name, e.material.nameEn))
          + lp + materialMeta(e.material) + rp + "</li>";
      }).join("");
      return '<li class="prep-item">'
        + '<button type="button" class="prep-status prep-st-' + st + '" data-common-item="' + esc(g.itemId) + '" data-status="' + st + '"' + (commonBusy[g.itemId] ? " disabled" : "") + '>' + esc(STR["status_" + st]) + "</button>"
        + '<div class="prep-item-body"><div class="prep-item-name">' + esc(commonName(g.itemId, pickLang(g.entries[0].material.name, g.entries[0].material.nameEn))) + "</div>"
        + '<div class="prep-item-meta">' + esc(bits.join(" · ")) + "</div>"
        + '<details class="prep-common-detail"><summary>' + esc(g.entries.map(function (e) { return schoolName(e.school); }).join(PAGE_LANG === "en" ? ", " : "、")) + "</summary><ul>" + detail + "</ul></details>"
        + "</div></li>";
    }).join("") + "</ul>";
  }
  // Issue #121：訂閱操作區（mode=filters 說明＋管理連結＋取消全部；mode=schools 取消全部）。
  function renderSubActions() {
    var host = $("prep-sub-actions");
    if (!host || !subscription || subscription.status === "unsubscribed") { if (host) host.innerHTML = ""; return; }
    var filters = subscription.filters || {};
    var manageHref = PAGE_LANG === "en" ? "/manage/" : "/zh-tw/manage/";
    var html = "";
    if (filters.mode !== "schools") {
      html += '<p class="sub-desc">' + esc(STR.filtersModeNote)
        + ' <a href="' + manageHref + '">' + esc(STR.manageFilters) + "</a></p>";
    }
    html += '<button type="button" class="btn-secondary prep-remove-btn" data-remove-all="1">' + esc(STR.cancelAll) + "</button>";
    host.innerHTML = html;
  }
  function putSubscription(status, filters) {
    var body = { locale: PAGE_LANG, status: status };
    if (filters) body.filters = filters;
    return fetch(API_BASE + "/api/subscriptions/me", {
      method: "PUT", credentials: "include",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    }).then(function (res) {
      if (!res.ok) throw new Error("put-sub:" + res.status);
      return res.json();
    });
  }
  function refreshAfterRemoval(removedId) {
    targetSchools = targetSchools.filter(function (s) { return s.id !== removedId; });
    if (selectedSchoolId === removedId) selectedSchoolId = targetSchools.length ? targetSchools[0].id : null;
    allTopics = allTopics.filter(function (t) { return t.schoolId !== removedId; });
    var researchSel = $("research-school");
    if (researchSel && researchSel.value === removedId) researchSel.value = "";
    if (targetSchools.length === 0) { showEmptyGuide(); return; }
    renderSchoolTable(); renderTimeline(); renderCommon(); renderSubActions();
    fillTopicFilters(); renderTopics();
  }
  function showEmptyGuide() {
    var dashboard = $("prep-dashboard"); if (dashboard) dashboard.hidden = true;
    var guide = $("prep-empty-guide"); if (guide) guide.hidden = false;
    renderCommon();
  }
  function cancelEntireSubscription(btn) {
    // 不傳 filters：避免 mode=schools 空 schoolIds 被 Worker 驗證拒絕（400）。
    return putSubscription("unsubscribed", null).then(function (result) {
      if (result && result.subscription) subscription = result.subscription;
      else if (subscription) subscription.status = "unsubscribed";
      targetSchools = []; selectedSchoolId = null; allTopics = [];
      showEmptyGuide();
      setMsg(STR.unsubscribed, false);
    }).catch(function () { if (btn) btn.disabled = false; setMsg(STR.saveFailed, true); });
  }
  function removeSchoolSubscription(schoolId, btn) {
    var school = schoolsById[schoolId];
    if (!school || !subscription) return;
    var filters = subscription.filters || {};
    var ids = (filters.schoolIds || []).slice();
    var isLast = ids.length <= 1;
    var confirmText = fmt(isLast ? STR.removeLastConfirmTemplate : STR.removeSchoolConfirmTemplate, { name: schoolName(school) });
    if (!window.confirm(confirmText)) return;
    if (btn) btn.disabled = true;
    if (isLast) { cancelEntireSubscription(btn); return; }
    var nextFilters = {};
    Object.keys(filters).forEach(function (k) { nextFilters[k] = filters[k]; });
    nextFilters.schoolIds = ids.filter(function (id) { return id !== schoolId; });
    putSubscription(subscription.status === "paused" ? "paused" : "active", nextFilters)
      .then(function (result) {
        if (result && result.subscription) subscription = result.subscription;
        else subscription.filters = nextFilters;
        refreshAfterRemoval(schoolId);
        setMsg(fmt(STR.removedTemplate, { name: schoolName(school) }), false);
      })
      .catch(function () { if (btn) btn.disabled = false; setMsg(STR.saveFailed, true); });
  }
  function cycleCommonStatus(itemId, btn) {
    if (commonBusy[itemId]) return;
    var group = commonMaterials().filter(function (g) { return g.itemId === itemId; })[0];
    if (!group) return;
    var next = cycleStatus(commonStatus(group.entries, itemId));
    var todo = group.entries.filter(function (e) { return statusOf(e.school.id, itemId) !== next; });
    var prev = {};
    todo.forEach(function (e) { prev[e.school.id] = statusOf(e.school.id, itemId); progress[e.school.id + "|" + itemId] = next; });
    commonBusy[itemId] = true;
    renderSchoolTable();
    var failed = [];
    function batch(list) {
      if (list.length === 0) return Promise.resolve();
      return Promise.allSettled(list.slice(0, 5).map(function (e) {
        return fetch(API_BASE + "/api/prep/progress", {
          method: "PUT", credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ schoolId: e.school.id, itemId: itemId, status: next })
        }).then(function (res) { if (!res.ok) throw new Error("put:" + res.status); })
          .catch(function () { failed.push(e); });
      })).then(function () { return batch(list.slice(5)); });
    }
    batch(todo).then(function () {
      failed.forEach(function (e) { progress[e.school.id + "|" + itemId] = prev[e.school.id]; });
      delete commonBusy[itemId];
      renderSchoolTable();
      if (failed.length) setMsg(STR.saveFailed, true);
    });
  }

  // Issue #130/#143：跨校行事曆。同一份倒推節點三種呈現（Roy 選定三種都做）：
  // 月曆格（學校色膠囊＋工作圖示）／週視圖／清單；手機月曆縮略＋當日清單。
  // 點事件開 overlay 詳情抽屜，詳情可另開新分頁（?event=school|type|date|base）。
  var CAL_ICONS = { applicationStart: "▶", prepStart: "✎", recommendInvite: "✉",
    recommendRemind: "⏰", transcript: "🎓", draft: "✍", docCheck: "✓",
    shipSafe: "📦", uploadCheck: "⬆", deadline: "🏁" };
  // 學校固定色：school.id 穩定雜湊對應色盤，增減學校顏色不跳動（AGY #143 note）。
  var CAL_PALETTE = [
    ["#dbeafe", "#1e40af"], ["#dcfce7", "#166534"], ["#fef3c7", "#92400e"],
    ["#fce7f3", "#9d174d"], ["#e0e7ff", "#3730a3"], ["#ccfbf1", "#115e59"],
    ["#ffedd5", "#9a3412"], ["#f3e8ff", "#6b21a8"], ["#fee2e2", "#991b1b"],
    ["#ecfccb", "#3f6212"]
  ];
  function calSchoolColorIndex(schoolId) {
    var h = 0, s = String(schoolId || "");
    for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
    return h % CAL_PALETTE.length;
  }
  function calEventKey(n) {
    return [n.school.id, n.type, n.date, n.base || "", n.kind || ""].join("|");
  }
  var calView = "month"; // month | week | list
  var calCursor = null; // 顯示基準日 YYYY-MM-DD（月/週視圖）
  var calSelectedDate = null;
  var calHiddenSchools = {}; // schoolId -> true（圖例篩選）
  var calNodesCache = [];
  var calDetailKey = null;
  var calQueryChecked = false;

  function calNodeLabel(n) {
    if (n.type === "deadline") {
      if (n.kind === "documents-arrive") return STR.deadlineKindDocuments;
      if (n.kind === "overseas-arrive") return STR.deadlineKindOverseas;
      return STR.calKindApplication;
    }
    return STR["cal_" + n.type] || n.type;
  }
  function calNodeLinks(n) {
    var school = n.school;
    var prefix = PAGE_LANG === "en" ? "" : "/zh-tw";
    var links = ['<a href="' + prefix + "/programs/" + esc(school.id) + '/">' + esc(STR.calSchoolPage) + "</a>"];
    var official = school.applicationUrl || school.sourceUrl;
    if (isSafeHttpUrl(official)) links.push('<a href="' + esc(official) + '" target="_blank" rel="noopener noreferrer">' + esc(STR.calOfficial) + " ↗</a>");
    var pdfs = (school.guidelinePdfUrls || []).filter(isSafeHttpUrl);
    if (pdfs.length) links.push('<a href="' + esc(pdfs[0]) + '" target="_blank" rel="noopener noreferrer">' + esc(STR.calGuidelinePdf) + " ↗</a>");
    links.push('<a href="#prep-detail" data-cal-school="' + esc(school.id) + '">' + esc(STR.calChecklist) + "</a>");
    if (n.type === "shipSafe" || n.type === "docCheck") links.push('<a href="#prep-shipping-guide">' + esc(STR.calShippingGuide) + "</a>");
    return links;
  }
  function calWhenBadge(n) {
    if (n.days === null) return "";
    if (n.days < 0) return '<span class="badge b-gray">' + esc(STR.calPast) + "</span>";
    return '<span class="badge b-blue">' + esc(daysLabel(n.days)) + "</span>";
  }
  function calNodeHtml(n) {
    return '<li class="prep-cal-node' + (n.days !== null && n.days < 0 ? " prep-cal-past" : "") + '">'
      + "<strong>" + esc(n.date) + "</strong> " + calWhenBadge(n) + " · " + esc(schoolName(n.school))
      + " · " + esc(CAL_ICONS[n.type] || "") + " " + esc(calNodeLabel(n))
      + (n.note ? "（" + esc(n.note) + "）" : "")
      + '<div class="prep-cal-links">' + calNodeLinks(n).join(" · ") + "</div></li>";
  }
  function calVisibleNodes() {
    return calNodesCache.filter(function (n) { return !calHiddenSchools[n.school.id]; });
  }
  function calNodesOn(dateStr) {
    return calVisibleNodes().filter(function (n) { return n.date === dateStr; });
  }
  function calChipHtml(n) {
    var c = CAL_PALETTE[calSchoolColorIndex(n.school.id)];
    var label = schoolName(n.school) + " · " + calNodeLabel(n);
    return '<button type="button" class="prep-cal-chip' + (n.days !== null && n.days < 0 ? " prep-cal-chip-past" : "") + '"'
      + ' data-cal-event="' + esc(calEventKey(n)) + '" title="' + esc(label) + '" aria-label="' + esc(n.date + " " + label) + '"'
      + ' style="background:' + c[0] + ";color:" + c[1] + '">'
      + '<span class="prep-cal-chip-icon" aria-hidden="true">' + esc(CAL_ICONS[n.type] || "•") + "</span>"
      + '<span class="prep-cal-chip-text">' + esc(schoolName(n.school)) + "</span></button>";
  }
  function calFmtMonth(dateStr) {
    var ms = parseYmd(dateStr); if (ms === null) return dateStr;
    try {
      return new Intl.DateTimeFormat(PAGE_LANG === "en" ? "en-US" : "zh-TW",
        { year: "numeric", month: "long", timeZone: "UTC" }).format(new Date(ms));
    } catch (e) { return dateStr.slice(0, 7); }
  }
  function calWeekdayNames() {
    var out = [], base = Date.UTC(2026, 11, 28); // 2026-12-28 是週一
    for (var i = 0; i < 7; i++) {
      try {
        out.push(new Intl.DateTimeFormat(PAGE_LANG === "en" ? "en-US" : "zh-TW",
          { weekday: "short", timeZone: "UTC" }).format(new Date(base + i * 86400000)));
      } catch (e) { out.push(String(i + 1)); }
    }
    return out;
  }
  function calMonthGridDates(cursor) {
    var first = cursor.slice(0, 8) + "01";
    var dow = new Date(parseYmd(first)).getUTCDay(); // 0=Sun
    var start = addDaysYmd(first, -((dow + 6) % 7)); // 週一起
    var out = [];
    for (var i = 0; i < 42; i++) out.push(addDaysYmd(start, i));
    return out;
  }
  function calWeekDates(cursor) {
    var dow = new Date(parseYmd(cursor)).getUTCDay();
    var start = addDaysYmd(cursor, -((dow + 6) % 7));
    var out = [];
    for (var i = 0; i < 7; i++) out.push(addDaysYmd(start, i));
    return out;
  }
  function calToolbarHtml() {
    function viewBtn(v, label) {
      return '<button type="button" class="prep-cal-viewbtn" data-cal-view="' + v + '" aria-pressed="'
        + (calView === v ? "true" : "false") + '">' + esc(label) + "</button>";
    }
    var period = calView === "month" ? calFmtMonth(calCursor)
      : calView === "week" ? calWeekDates(calCursor)[0] + " – " + calWeekDates(calCursor)[6] : "";
    return '<div class="prep-cal-toolbar">'
      + '<div class="prep-cal-views" role="group" aria-label="calendar view">'
      + viewBtn("month", STR.calViewMonth) + viewBtn("week", STR.calViewWeek) + viewBtn("list", STR.calViewList)
      + "</div>"
      + (calView === "list" ? "" :
        '<div class="prep-cal-nav">'
        + '<button type="button" class="prep-cal-navbtn" data-cal-nav="-1" aria-label="' + esc(STR.calPrev) + '">‹</button>'
        + '<strong class="prep-cal-period">' + esc(period) + "</strong>"
        + '<button type="button" class="prep-cal-navbtn" data-cal-nav="1" aria-label="' + esc(STR.calNext) + '">›</button>'
        + '<button type="button" class="prep-cal-navbtn" data-cal-today="1">' + esc(STR.calToday) + "</button>"
        + '<button type="button" class="prep-cal-navbtn" data-cal-jump="1">' + esc(STR.calJumpNext) + "</button>"
        + "</div>")
      + "</div>";
  }
  function calLegendHtml() {
    var seen = {}, schools = [];
    calNodesCache.forEach(function (n) {
      if (!seen[n.school.id]) { seen[n.school.id] = true; schools.push(n.school); }
    });
    if (schools.length < 2) return "";
    return '<div class="prep-cal-legend" aria-label="' + esc(STR.calLegend) + '">'
      + schools.map(function (school) {
        var c = CAL_PALETTE[calSchoolColorIndex(school.id)];
        var off = !!calHiddenSchools[school.id];
        return '<button type="button" class="prep-cal-legend-chip' + (off ? " prep-cal-legend-off" : "") + '"'
          + ' data-cal-legend="' + esc(school.id) + '" aria-pressed="' + (off ? "false" : "true") + '">'
          + '<span class="prep-cal-dot" style="background:' + c[1] + '"></span>' + esc(schoolName(school)) + "</button>";
      }).join("") + "</div>";
  }
  function calDayCellHtml(dateStr, inMonth) {
    var nodes = calNodesOn(dateStr);
    var isToday = dateStr === todayJst;
    var isSel = dateStr === calSelectedDate;
    var chips = nodes.slice(0, 3).map(calChipHtml).join("");
    if (nodes.length > 3) {
      chips += '<button type="button" class="prep-cal-more" data-cal-day="' + esc(dateStr) + '">'
        + esc(fmt(STR.calMore, { n: nodes.length - 3 })) + "</button>";
    }
    return '<div class="prep-cal-cell' + (inMonth ? "" : " prep-cal-cell-out")
      + (isToday ? " prep-cal-cell-today" : "") + (isSel ? " prep-cal-cell-sel" : "") + '">'
      + '<button type="button" class="prep-cal-daynum" data-cal-day="' + esc(dateStr) + '"'
      + ' aria-label="' + esc(dateStr) + (isToday ? " (" + STR.calToday + ")" : "") + '">'
      + Number(dateStr.slice(8, 10)) + "</button>"
      + '<div class="prep-cal-chips">' + chips + "</div></div>";
  }
  function calMonthHtml() {
    var month = calCursor.slice(0, 7);
    var head = calWeekdayNames().map(function (w) {
      return '<div class="prep-cal-wd">' + esc(w) + "</div>";
    }).join("");
    var cells = calMonthGridDates(calCursor).map(function (d) {
      return calDayCellHtml(d, d.slice(0, 7) === month);
    }).join("");
    return '<div class="prep-cal-grid" role="grid">' + head + cells + "</div>" + calDayListHtml();
  }
  function calWeekHtml() {
    var names = calWeekdayNames();
    var cols = calWeekDates(calCursor).map(function (d, i) {
      var nodes = calNodesOn(d);
      return '<div class="prep-cal-weekcol' + (d === todayJst ? " prep-cal-cell-today" : "") + '">'
        + '<button type="button" class="prep-cal-daynum" data-cal-day="' + esc(d) + '">'
        + esc(names[i]) + " " + Number(d.slice(8, 10)) + "</button>"
        + '<div class="prep-cal-chips prep-cal-chips-week">'
        + (nodes.length ? nodes.map(calChipHtml).join("") : '<span class="sub-desc">—</span>')
        + "</div></div>";
    }).join("");
    return '<div class="prep-cal-week">' + cols + "</div>" + calDayListHtml();
  }
  function calDayListHtml() {
    if (!calSelectedDate) return "";
    var nodes = calNodesOn(calSelectedDate);
    return '<div class="prep-cal-daylist"><h3>' + esc(fmt(STR.calDayEvents, { d: calSelectedDate })) + "</h3>"
      + (nodes.length
        ? '<ul class="prep-timeline">' + nodes.map(calNodeHtml).join("") + "</ul>"
        : '<p class="sub-desc">' + esc(STR.calNoDayEvents) + "</p>")
      + "</div>";
  }
  function calListHtml() {
    var nodes = calVisibleNodes();
    var upcoming = nodes.filter(function (n) { return n.days === null || n.days >= 0; })
      .sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; });
    var past = nodes.filter(function (n) { return n.days !== null && n.days < 0; })
      .sort(function (a, b) { return a.date > b.date ? -1 : a.date < b.date ? 1 : 0; });
    var html = '<ul class="prep-timeline">' + upcoming.map(calNodeHtml).join("");
    if (past.length) {
      html += '<li class="prep-cal-past-group"><details><summary>'
        + esc(fmt(STR.calPastGroupTemplate, { n: past.length })) + '</summary><ul class="prep-timeline">'
        + past.map(calNodeHtml).join("") + "</ul></details></li>";
    }
    return html + "</ul>";
  }
  function calDetailHtml() {
    if (!calDetailKey) return "";
    var n = calNodesCache.filter(function (x) { return calEventKey(x) === calDetailKey; })[0];
    if (!n) return "";
    var c = CAL_PALETTE[calSchoolColorIndex(n.school.id)];
    var newTab = (PAGE_LANG === "en" ? "/prep/" : "/zh-tw/prep/")
      + "?event=" + encodeURIComponent(calEventKey(n));
    return '<div class="prep-cal-overlay" data-cal-overlay="1">'
      + '<div class="prep-cal-drawer" role="dialog" aria-modal="true" aria-label="' + esc(STR.calEventDetail) + '">'
      + '<button type="button" class="prep-cal-close" data-cal-close="1" aria-label="' + esc(STR.calClose) + '">×</button>'
      + '<p><span class="prep-cal-chip" style="background:' + c[0] + ";color:" + c[1] + '">'
      + esc(CAL_ICONS[n.type] || "") + " " + esc(schoolName(n.school)) + "</span></p>"
      + "<h3>" + esc(calNodeLabel(n)) + "</h3>"
      + '<p><strong>' + esc(n.date) + "</strong> " + calWhenBadge(n)
      + (n.days !== null && n.days < 0 ? " · " + esc(STR.calOverdue) : "") + "</p>"
      + (n.note ? '<p class="prep-item-notes">' + esc(n.note) + "</p>" : "")
      + '<div class="prep-cal-links">' + calNodeLinks(n).join(" · ") + "</div>"
      + '<p><a href="' + esc(newTab) + '" target="_blank" rel="noopener noreferrer">'
      + esc(STR.calOpenNewTab) + " ↗</a></p>"
      + "</div></div>";
  }
  function renderTimeline() {
    var host = $("prep-timeline");
    if (!host) return;
    var nodes = [];
    targetSchools.forEach(function (school) {
      buildCalendarNodes(school, documentPolicies[school.id]).forEach(function (n) {
        n.school = school;
        n.days = todayJst ? diffDays(n.date, todayJst) : null;
        nodes.push(n);
      });
    });
    calNodesCache = nodes;
    if (nodes.length === 0) {
      host.innerHTML = '<p class="sub-desc">' + esc(STR.noDeadlines) + "</p>";
      return;
    }
    if (!calCursor) calCursor = todayJst || nodes[0].date;
    if (!calSelectedDate) calSelectedDate = todayJst || nodes[0].date;
    // ?event= 另開新分頁：自動展開該事件詳情並定位月份。
    if (!calQueryChecked) {
      calQueryChecked = true;
      try {
        var q = new URLSearchParams(window.location.search).get("event");
        if (q) {
          var hit = nodes.filter(function (n) { return calEventKey(n) === q; })[0];
          if (hit) { calDetailKey = q; calCursor = hit.date; calSelectedDate = hit.date; }
        }
      } catch (e) { /* URLSearchParams 不可用時略過 */ }
    }
    var body = calView === "week" ? calWeekHtml()
      : calView === "list" ? calListHtml() : calMonthHtml();
    host.innerHTML = calToolbarHtml() + calLegendHtml() + body + calDetailHtml();
  }
  function calShiftCursor(dir) {
    if (calView === "week") { calCursor = addDaysYmd(calCursor, dir * 7); return; }
    var y = Number(calCursor.slice(0, 4)), m = Number(calCursor.slice(5, 7)) + dir;
    if (m < 1) { m = 12; y--; } if (m > 12) { m = 1; y++; }
    calCursor = y + "-" + (m < 10 ? "0" : "") + m + "-01";
  }
  function onCalendarClick(e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var schoolLink = t.closest("[data-cal-school]");
    if (schoolLink) {
      selectedSchoolId = schoolLink.getAttribute("data-cal-school");
      activeTab = "materials";
      calDetailKey = null;
      renderSchoolTable();
      renderTimeline();
      return;
    }
    var viewBtn = t.closest("[data-cal-view]");
    if (viewBtn) { calView = viewBtn.getAttribute("data-cal-view"); renderTimeline(); return; }
    var navBtn = t.closest("[data-cal-nav]");
    if (navBtn) { calShiftCursor(Number(navBtn.getAttribute("data-cal-nav"))); renderTimeline(); return; }
    if (t.closest("[data-cal-today]")) {
      if (todayJst) { calCursor = todayJst; calSelectedDate = todayJst; }
      renderTimeline(); return;
    }
    if (t.closest("[data-cal-jump]")) {
      var next = calVisibleNodes().filter(function (n) { return n.days !== null && n.days >= 0; })
        .sort(function (a, b) { return a.date < b.date ? -1 : 1; })[0];
      if (next) { calCursor = next.date; calSelectedDate = next.date; }
      renderTimeline(); return;
    }
    var legendBtn = t.closest("[data-cal-legend]");
    if (legendBtn) {
      var sid = legendBtn.getAttribute("data-cal-legend");
      if (calHiddenSchools[sid]) delete calHiddenSchools[sid]; else calHiddenSchools[sid] = true;
      renderTimeline(); return;
    }
    var eventBtn = t.closest("[data-cal-event]");
    if (eventBtn) { calDetailKey = eventBtn.getAttribute("data-cal-event"); renderTimeline(); return; }
    if (t.closest("[data-cal-close]")) { calDetailKey = null; renderTimeline(); return; }
    var overlay = t.closest("[data-cal-overlay]");
    if (overlay && t === overlay) { calDetailKey = null; renderTimeline(); return; }
    var dayBtn = t.closest("[data-cal-day]");
    if (dayBtn) {
      calSelectedDate = dayBtn.getAttribute("data-cal-day");
      calCursor = calSelectedDate;
      renderTimeline(); return;
    }
  }
  if (typeof globalThis !== "undefined") {
    globalThis.__prepCalendarUi = { schoolColorIndex: calSchoolColorIndex,
      eventKey: calEventKey, monthGridDates: calMonthGridDates, weekDates: calWeekDates,
      icons: CAL_ICONS };
  }

  function topicCategoryLabel(c) {
    if (c === "statement_of_purpose") return STR.catStatement;
    if (c === "research_plan") return STR.catResearch;
    if (c === "essay") return STR.catEssay;
    return STR.catOther;
  }

  function fillTopicFilters() {
    var schoolSel = $("prep-filter-school");
    var yearSel = $("prep-filter-year");
    var roundSel = $("prep-filter-round");
    if (schoolSel) {
      schoolSel.innerHTML = '<option value="all">' + esc(STR.all) + "</option>" + targetSchools.map(function (s) {
        return '<option value="' + esc(s.id) + '">' + esc(schoolName(s)) + "</option>";
      }).join("");
    }
    var years = [], rounds = [];
    allTopics.forEach(function (t) {
      if (years.indexOf(t.year) === -1) years.push(t.year);
      if (rounds.indexOf(t.round) === -1) rounds.push(t.round);
    });
    years.sort(function (a, b) { return b - a; });
    rounds.sort();
    if (yearSel) yearSel.innerHTML = '<option value="all">' + esc(STR.all) + "</option>" + years.map(function (y) { return '<option value="' + y + '">' + y + "</option>"; }).join("");
    if (roundSel) roundSel.innerHTML = '<option value="all">' + esc(STR.all) + "</option>" + rounds.map(function (r) { return '<option value="' + esc(r) + '">' + esc(r) + "</option>"; }).join("");
  }

  function renderTopics() {
    var host = $("prep-topics");
    if (!host) return;
    var fs = $("prep-filter-school") ? $("prep-filter-school").value : "all";
    var fy = $("prep-filter-year") ? $("prep-filter-year").value : "all";
    var fr = $("prep-filter-round") ? $("prep-filter-round").value : "all";
    var list = allTopics.filter(function (t) {
      if (fs !== "all" && t.schoolId !== fs) return false;
      if (fy !== "all" && String(t.year) !== fy) return false;
      if (fr !== "all" && t.round !== fr) return false;
      return true;
    });
    if (list.length === 0) {
      host.innerHTML = '<li class="sub-desc">' + esc(STR.noTopics) + "</li>";
      return;
    }
    host.innerHTML = list.map(function (t) {
      var school = schoolsById[t.schoolId] || { name: t.schoolId };
      var word = t.wordLimit ? '<span class="prep-topic-word">' + esc(fmt(STR.wordLimitTemplate, { n: t.wordLimit })) + "</span>" : "";
      var notes = pickLang(t.notes, t.notesEn);
      return '<li class="prep-topic"><div class="prep-topic-head"><strong>' + esc(schoolName(school)) + "</strong>"
        + " · " + esc(String(t.year)) + " · " + esc(t.round) + " · " + esc(topicCategoryLabel(t.category)) + " " + word + "</div>"
        + '<div class="prep-topic-prompt">' + esc(pickLang(t.prompt, t.promptEn)) + "</div>"
        + (notes ? '<div class="prep-item-notes">' + esc(notes) + "</div>" : "") + "</li>";
    }).join("");
  }

  // Issue #40 方案 A：總表選校／分頁切換／材料狀態切換（同一委派處理，
  // 總表 #prep-cards 與詳細內容 #prep-detail 共用）。
  // 材料狀態切換：樂觀更新＋重繪，PUT 失敗時回滾並提示（行為不變）。
  function onPrepClick(e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var removeBtn = t.closest("[data-remove-school]");
    if (removeBtn) { removeSchoolSubscription(removeBtn.getAttribute("data-remove-school"), removeBtn); return; }
    var removeAllBtn = t.closest("[data-remove-all]");
    if (removeAllBtn) {
      if (window.confirm(STR.cancelAllConfirm)) { removeAllBtn.disabled = true; cancelEntireSubscription(removeAllBtn); }
      return;
    }
    var commonBtn = t.closest("[data-common-item]");
    if (commonBtn) { cycleCommonStatus(commonBtn.getAttribute("data-common-item"), commonBtn); return; }
    var row = t.closest("[data-select-school]");
    if (row) {
      var sid = row.getAttribute("data-select-school");
      // 再點已選學校 → 收起詳細內容；點他校 → 切換學校（分頁維持）。
      selectedSchoolId = (sid === selectedSchoolId) ? null : sid;
      renderSchoolTable();
      return;
    }
    var tab = t.closest("[data-tab]");
    if (tab) {
      activeTab = tab.getAttribute("data-tab");
      renderDetail();
      return;
    }
    // Issue #25 Phase 3：面試分頁內的模擬口試／投稿按鈕（同一委派處理）。
    var mockBtn = t.closest("[data-mock-action]");
    if (mockBtn) { handleMockAction(mockBtn.getAttribute("data-mock-action"), mockBtn); return; }
    var subBtn = t.closest("[data-sub-action]");
    if (subBtn) { handleSubAction(subBtn.getAttribute("data-sub-action"), subBtn); return; }
    var btn = t.closest(".prep-status");
    if (!btn) return;
    var schoolId = btn.getAttribute("data-school");
    var itemId = btn.getAttribute("data-item");
    var prev = btn.getAttribute("data-status") || "todo";
    var next = cycleStatus(prev);
    progress[schoolId + "|" + itemId] = next;
    renderSchoolTable();
    fetch(API_BASE + "/api/prep/progress", {
      method: "PUT", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schoolId: schoolId, itemId: itemId, status: next })
    }).then(function (res) {
      if (!res.ok) throw new Error("put:" + res.status);
    }).catch(function () {
      progress[schoolId + "|" + itemId] = prev;
      renderSchoolTable();
      setMsg(STR.saveFailed, true);
    });
  }

  // Issue #24 Phase 2：每校卡片的教授區（前端直讀 /data/faculty_papers.json，
  // 與 prep.json 同模式；靜態檔抓取失敗時不擋整頁，只省略教授區）。
  // 雙軌：研究型列 fieldTags 與近 5 年代表作品（最多 3 篇，標題＋年份＋連結；
  // source=cinii 者標「CiNii 收錄作品」，非嚴格學術論文）；實務家顯示
  // 經歷／專長（notes、field、subjects），不顯示論文區。未列入 4 校 PoC
  // 的學校（faculty_papers.json 無此校）不顯示教授區。
  function paperLink(p) {
    var label = esc(p.title) + " (" + esc(String(p.year)) + ")";
    var badge = p.source === "cinii"
      ? ' <span class="prep-source-badge">' + esc(STR.ciniiLabel) + "</span>" : "";
    var out = isSafeHttpUrl(p.url)
      ? '<a href="' + esc(p.url) + '" target="_blank" rel="noopener">' + label + "</a>"
      : label;
    // DOI 有值才顯示 DOI 連結（目前資料 doi 全為空，此分支待爬蟲端補上 DOI 後才會出現）。
    var dh = doiHref(p.doi);
    if (dh) out += ' <a href="' + esc(dh) + '" target="_blank" rel="noopener">DOI</a>';
    return out + badge;
  }
  function renderProfessor(f, isResearch) {
    var name = professorName(f);
    var head = '<div class="prep-prof-name">' + name + "</div>"
      + (f.title ? '<div class="prep-prof-title-text">' + esc(f.title) + "</div>" : "")
      + (f.field ? '<div class="prep-prof-field">' + esc(f.field) + "</div>" : "")
      // researchmapUrl 有值才顯示外連（目前資料全為 null，待爬蟲端補上後才會出現）。
      + (isSafeHttpUrl(f.researchmapUrl) ? '<div class="prep-prof-notes"><a href="' + esc(f.researchmapUrl) + '" target="_blank" rel="noopener">' + esc(STR.researchmapLabel) + "</a></div>" : "");
    if (!isResearch) {
      var subs = (f.subjects || []).join("、");
      var bits = "";
      if (subs) bits += '<div class="prep-prof-notes">' + esc(STR.subjectsLabel) + "： " + esc(subs) + "</div>";
      if (f.notes) bits += '<div class="prep-prof-notes">' + esc(f.notes) + "</div>";
      return '<div class="prep-prof">' + head + bits + "</div>";
    }
    var tags = (f.fieldTags || []).map(function (t) { return "<li>" + esc(t) + "</li>"; }).join("");
    var papers = (f.papers || []).slice(0, 3);
    var papersHtml = papers.length > 0
      ? '<div class="prep-prof-papers-title">' + esc(STR.papersLabel) + "</div>"
        + '<ul class="prep-prof-papers">' + papers.map(function (p) {
          return "<li>" + paperLink(p) + "</li>";
        }).join("") + "</ul>"
      : '<div class="prep-prof-notes">' + esc(STR.noPapers) + "</div>";
    return '<div class="prep-prof">' + head
      + (tags ? '<ul class="prep-prof-tags">' + tags + "</ul>" : "")
      + papersHtml + "</div>";
  }
  function renderProfessors(school) {
    var entry = facultyBySchool[school.id];
    if (!entry) return "";
    var faculty = entry.faculty || [];
    if (faculty.length === 0) {
      return '<div class="prep-professors"><h3 class="prep-prof-title">' + esc(STR.profTitle) + "</h3>"
        + '<p class="sub-desc">' + esc(STR.profPendingData) + "</p></div>";
    }
    var research = faculty.filter(function (f) { return !f.practitioner; });
    var practitioners = faculty.filter(function (f) { return f.practitioner; });
    var html = '<div class="prep-professors"><h3 class="prep-prof-title">' + esc(STR.profTitle) + "</h3>";
    if (facultyDataAsOf) {
      html += '<p class="prep-card-meta">' + esc(fmt(STR.dataAsOfTemplate, { d: facultyDataAsOf })) + "</p>";
    }
    if (research.length > 0) {
      html += '<h4 class="prep-prof-group">' + esc(STR.researchLabel) + "</h4>"
        + research.map(function (f) { return renderProfessor(f, true); }).join("");
    }
    if (practitioners.length > 0) {
      html += '<h4 class="prep-prof-group">' + esc(STR.practitionerLabel) + "</h4>"
        + practitioners.map(function (f) { return renderProfessor(f, false); }).join("");
    }
    html += '<p class="prep-disclaimer">' + esc(STR.disclaimer) + "</p></div>";
    return html;
  }

  // Issue #24 Phase 2：研究主題配對工具（POST /api/prep/professors/match）。
  // 未登入時此區隨 dashboard 一起隱藏，改由既有的 prep-login-box 顯示登入提示
  // （登入按鈕走既有 Google 登入流程，returnTo 回 /prep/）；此處的 401 只處理
  // 使用中 session 過期的防禦分支。429 顯示額度用完，502 顯示服務暫時不可用。
  function setMatchMsg(text, isError) {
    var m = $("prof-match-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  function setMatchRemaining(n) {
    var el = $("prof-match-remaining");
    if (!el) return;
    if (n === null || n === undefined) { el.hidden = true; return; }
    el.textContent = fmt(STR.remainingTemplate, { n: n });
    el.hidden = false;
  }
  function relevanceLabel(r) {
    if (r === "high") return STR.relevanceHigh;
    if (r === "medium") return STR.relevanceMedium;
    return STR.relevanceLow;
  }
  function renderMatchResults(json) {
    var host = $("prof-match-results");
    if (!host) return;
    var matches = json.matches || [];
    if (matches.length === 0) {
      host.innerHTML = '<p class="sub-desc">' + esc(STR.matchNoResult) + "</p>";
      return;
    }
    host.innerHTML = matches.map(function (m) {
      var school = schoolsById[m.schoolId] || { name: m.schoolId };
      var papers = (m.papers || []).map(function (p) {
        return "<li>" + paperLink(p) + "</li>";
      }).join("");
      return '<div class="prep-match-result">'
        + '<div class="prep-prof-name">' + professorName(m) + "</div>"
        + '<div class="prep-prof-title-text">' + esc(schoolName(school))
        + (m.title ? " · " + esc(m.title) : "") + "</div>"
        + (isSafeHttpUrl(m.researchmapUrl) ? '<div class="prep-prof-notes"><a href="' + esc(m.researchmapUrl) + '" target="_blank" rel="noopener">' + esc(STR.researchmapLabel) + "</a></div>" : "")
        + '<p><span class="badge b-blue">' + esc(relevanceLabel(m.relevance)) + "</span></p>"
        + (m.angle ? '<p><strong>' + esc(STR.matchAngle) + "：</strong>" + esc(m.angle) + "</p>" : "")
        + (papers ? '<ul class="prep-prof-papers">' + papers + "</ul>" : "")
        + "</div>";
    }).join("");
  }
  function runProfessorMatch() {
    var topicEl = $("prof-match-topic");
    var btn = $("prof-match-btn");
    if (!topicEl || !btn) return;
    var topic = topicEl.value.trim();
    if (!topic) { setMatchMsg(STR.matchNoResult, true); return; }
    var scopeEl = $("prof-match-scope");
    var scope = scopeEl ? scopeEl.value : "all";
    var body = { topic: topic };
    if (scope === "targets") {
      var facultySchoolIds = Object.keys(facultyBySchool);
      var ids = targetSchools.map(function (s) { return s.id; })
        .filter(function (id) { return facultySchoolIds.indexOf(id) !== -1; });
      if (ids.length === 0) {
        setMatchMsg(STR.matchNoResult, true);
        return;
      }
      body.schoolIds = ids;
    }
    btn.disabled = true;
    btn.textContent = STR.matchRunning;
    setMatchMsg("", false);
    var loginNote = $("prof-match-login");
    if (loginNote) loginNote.hidden = true;
    fetch(API_BASE + "/api/prep/professors/match", {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (res) {
      if (res.status === 401) {
        if (loginNote) loginNote.hidden = false;
        throw new Error("match:401");
      }
      if (res.status === 429) {
        setMatchMsg(STR.matchLimit, true);
        setMatchRemaining(0);
        throw new Error("match:429");
      }
      if (!res.ok) throw new Error("match:" + res.status);
      return res.json();
    }).then(function (json) {
      renderMatchResults(json);
      loadReports();
      setMatchRemaining(json.remainingToday);
      setMatchMsg("", false);
    }).catch(function (e) {
      if (String(e.message).indexOf("match:401") === 0 || String(e.message).indexOf("match:429") === 0) return;
      setMatchMsg(STR.matchServiceError, true);
    }).then(function () {
      btn.disabled = false;
      btn.textContent = STR.matchBtn;
    });
  }

  // Issue #76：履歷／經歷匯入 → AI 研究主題方向（POST /api/prep/research-topics）。
  // 隱私：PDF／TXT 一律在瀏覽器端抽取純文字（pdf.js 於選到 PDF 時才由 CDN
  // 動態載入；TXT 用 FileReader／file.text()），檔案本身永不上傳；抽取結果
  // 放進可編輯 textarea 讓使用者刪去個資後才送出，原文不存任何 storage。
  var RESEARCH_MAX_CHARS = 5000;
  var RESEARCH_MIN_CHARS = 20;
  var RESEARCH_MAX_FILE_BYTES = 5 * 1024 * 1024;
  var PDFJS_URL = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js";
  var PDFJS_WORKER_URL = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
  function setResearchMsg(text, isError) {
    var m = $("research-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  function setResearchRemaining(today, month) {
    var el = $("research-remaining");
    if (!el) return;
    if (today === null || today === undefined || month === null || month === undefined) { el.hidden = true; return; }
    el.textContent = fmt(STR.researchRemainingTemplate, { t: today, m: month });
    el.hidden = false;
  }
  function updateResearchCharCount() {
    var el = $("research-char-count");
    var ta = $("research-resume");
    if (!el || !ta) return;
    el.textContent = fmt(STR.researchCharCountTemplate, { n: (ta.value || "").length });
  }
  function fillResearchSchools(schools) {
    var sel = $("research-school");
    if (!sel) return;
    sel.innerHTML = '<option value="">' + esc(STR.researchSchoolCross) + "</option>"
      + schools.map(function (s) {
        return '<option value="' + esc(s.id) + '">' + esc(schoolName(s)) + "</option>";
      }).join("");
  }
  function loadPdfJs() {
    if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
    return new Promise(function (resolve, reject) {
      if (!document.createElement || !document.head) { reject(new Error("pdfjs:unsupported")); return; }
      var script = document.createElement("script");
      script.src = PDFJS_URL;
      script.onload = function () {
        if (window.pdfjsLib) {
          window.pdfjsLib.GlobalWorkerOptions.workerSrc = PDFJS_WORKER_URL;
          resolve(window.pdfjsLib);
        } else { reject(new Error("pdfjs:load")); }
      };
      script.onerror = function () { reject(new Error("pdfjs:load")); };
      document.head.appendChild(script);
    });
  }
  function extractPdfText(file) {
    return loadPdfJs().then(function (pdfjsLib) {
      return file.arrayBuffer().then(function (buf) {
        return pdfjsLib.getDocument({ data: buf }).promise;
      }).then(function (pdf) {
        var pages = Math.min(pdf.numPages, 20);
        var chain = Promise.resolve([]);
        var collect = function (n) {
          return function (parts) {
            return pdf.getPage(n).then(function (page) { return page.getTextContent(); })
              .then(function (tc) {
                parts.push(tc.items.map(function (it) { return it.str || ""; }).join(" "));
                return parts;
              });
          };
        };
        for (var i = 1; i <= pages; i++) chain = chain.then(collect(i));
        return chain.then(function (parts) { return parts.join("\n"); });
      });
    });
  }
  function extractTxtText(file) {
    if (typeof file.text === "function") return file.text();
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result || "")); };
      reader.onerror = function () { reject(new Error("txt:read")); };
      reader.readAsText(file);
    });
  }
  function handleResearchFile() {
    var input = $("research-file");
    var ta = $("research-resume");
    if (!input || !ta || !input.files || input.files.length === 0) return;
    var file = input.files[0];
    if (file.size > RESEARCH_MAX_FILE_BYTES) { setResearchMsg(STR.researchFileTooLarge, true); return; }
    var name = String(file.name || "").toLowerCase();
    var isPdf = name.slice(-4) === ".pdf" || file.type === "application/pdf";
    var isTxt = name.slice(-4) === ".txt" || file.type === "text/plain";
    if (!isPdf && !isTxt) { setResearchMsg(STR.researchFileError, true); return; }
    setResearchMsg(STR.researchExtracting, false);
    (isPdf ? extractPdfText(file) : extractTxtText(file)).then(function (text) {
      var cleaned = String(text || "").replace(/[ \t]+\n/g, "\n").trim();
      if (!cleaned) { setResearchMsg(STR.researchFileError, true); return; }
      var truncated = cleaned.length > RESEARCH_MAX_CHARS;
      ta.value = cleaned.slice(0, RESEARCH_MAX_CHARS);
      updateResearchCharCount();
      setResearchMsg(truncated ? STR.researchExtractTruncated
        : fmt(STR.researchExtractedTemplate, { n: ta.value.length }), false);
    }).catch(function () {
      setResearchMsg(STR.researchFileError, true);
    });
  }
  function renderResearchResults(json) {
    var host = $("research-results");
    if (!host) return;
    researchResults = json.topics || [];
    researchSchoolId = json.schoolId || null;
    host.innerHTML = researchResults.map(function (t, idx) {
      var profs = (t.professors || []).map(function (p) {
        var school = schoolsById[p.schoolId] || { name: p.schoolId };
        var papers = (p.papers || []).map(function (paper) {
          return "<li>" + paperLink(paper) + "</li>";
        }).join("");
        return '<div class="prep-research-prof"><span class="prep-prof-name">' + professorName(p) + "</span>"
          + ' <span class="prep-prof-title-text">' + esc(schoolName(school))
          + (p.title ? " · " + esc(p.title) : "") + "</span>"
          + (p.practitioner ? ' <span class="badge b-gray">' + esc(STR.researchPractitioner) + "</span>" : "")
          + (p.reason ? '<div class="prep-item-notes">' + esc(p.reason) + "</div>" : "")
          + (papers ? '<ul class="prep-prof-papers">' + papers + "</ul>" : "")
          + "</div>";
      }).join("");
      var courses = (t.courses || []).map(function (c) {
        var disp = pickLang(c.nameZh || c.name, c.nameEn || c.name);
        var label = disp + (c.name && c.name !== disp ? " (" + c.name + ")" : "");
        return '<span class="badge b-blue">' + esc(label) + "</span>";
      }).join(" ");
      var followUps = (t.interviewFollowUps || []).map(function (q) {
        return "<li>" + esc(q) + "</li>";
      }).join("");
      return '<div class="prep-research-result">'
        + '<div class="prep-prof-name">' + esc(t.title) + "</div>"
        + "<p><strong>" + esc(STR.researchBackground) + "：</strong>" + esc(t.background) + "</p>"
        + "<p><strong>" + esc(STR.researchQuestionLabel) + "：</strong>" + esc(t.researchQuestion) + "</p>"
        + (profs ? '<h4 class="prep-prof-group">' + esc(STR.researchProfessors) + "</h4>" + profs : "")
        + (courses ? '<h4 class="prep-prof-group">' + esc(STR.researchCourses) + "</h4><p>" + courses + "</p>" : "")
        + (followUps ? '<h4 class="prep-prof-group">' + esc(STR.researchFollowUps) + '</h4><ul class="prep-research-followups">' + followUps + "</ul>" : "")
        + '<div class="prep-match-controls"><button type="button" class="btn-secondary" data-research-mock="' + idx + '">'
        + esc(STR.researchBringMock) + "</button></div>"
        + "</div>";
    }).join("")
      + '<p class="prep-disclaimer">' + esc(json.disclaimer || STR.researchDisclaimer) + "</p>";
  }
  function bringResearchToMock(idx) {
    var topic = researchResults[idx];
    if (!topic) return;
    pendingMockTopic = (topic.title + (topic.researchQuestion ? " — " + topic.researchQuestion : "")).slice(0, 500);
    var sid = researchSchoolId
      || (topic.professors && topic.professors[0] && topic.professors[0].schoolId)
      || selectedSchoolId;
    pendingMockSchoolId = sid || null;
    if (sid && schoolsById[sid]) {
      selectedSchoolId = sid;
      activeTab = "interview";
      var dash = $("prep-dashboard");
      if (dash) dash.hidden = false;
      renderSchoolTable();
      var topicEl = $("mock-topic");
      if (topicEl) {
        topicEl.value = pendingMockTopic;
        // Issue #125：自動帶入後主動同步計數（JS 寫 value 不觸發 input）。
        updateCharCount("mock-topic");
        if (topicEl.focus) topicEl.focus();
      }
      var detail = $("prep-detail");
      if (detail && detail.scrollIntoView) detail.scrollIntoView();
    }
    setResearchMsg(STR.researchBrought, false);
  }
  function runResearchTopics() {
    var ta = $("research-resume");
    var btn = $("research-btn");
    if (!ta || !btn) return;
    var resumeText = (ta.value || "").trim();
    if (resumeText.length < RESEARCH_MIN_CHARS) { setResearchMsg(STR.researchTooShort, true); return; }
    if (resumeText.length > RESEARCH_MAX_CHARS) { setResearchMsg(STR.researchTooLong, true); return; }
    var body = { resumeText: resumeText, locale: PAGE_LANG === "en" ? "en" : "zh-Hant" };
    var schoolEl = $("research-school");
    if (schoolEl && schoolEl.value) body.schoolId = schoolEl.value;
    var kwEl = $("research-keywords");
    if (kwEl && kwEl.value && kwEl.value.trim()) body.keywords = kwEl.value.trim().slice(0, 200);
    btn.disabled = true;
    btn.textContent = STR.researchRunning;
    setResearchMsg("", false);
    var loginNote = $("research-login");
    if (loginNote) loginNote.hidden = true;
    fetch(API_BASE + "/api/prep/research-topics", {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (json) {
        if (res.status === 401) {
          if (loginNote) loginNote.hidden = false;
          setResearchMsg(STR.researchSessionExpired, true);
          throw new Error("research:401");
        }
        if (res.status === 429) {
          setResearchMsg(STR.researchLimit, true);
          setResearchRemaining(json.remainingToday, json.remainingMonth);
          throw new Error("research:429");
        }
        if (!res.ok) {
          if (json.error === "resume_too_short") setResearchMsg(STR.researchTooShort, true);
          else if (json.error === "resume_too_long") setResearchMsg(STR.researchTooLong, true);
          else setResearchMsg(STR.researchServiceError, true);
          throw new Error("research:" + res.status);
        }
        return json;
      });
    }).then(function (json) {
      renderResearchResults(json);
      loadReports();
      setResearchRemaining(json.remainingToday, json.remainingMonth);
      setResearchMsg("", false);
    }).catch(function () {
      // 錯誤訊息已在上方依狀態設定，此處只負責恢復按鈕（下方 then）。
    }).then(function () {
      btn.disabled = false;
      btn.textContent = STR.researchBtn;
    });
  }


  // Issue #183：個人化範例產生（POST /api/prep/examples，分項各計 1 次）。
  // 沿用履歷匯入：瀏覽器抽文字、使用者自行移除個資、確認後才送出；
  // 超限/失敗時不清除表單。結果頁免責聲明前端寫死（STR.examplesDisclaimer）。
  var EXAMPLES_MAX_CHARS = 12000;
  var EXAMPLES_MIN_CHARS = 20;
  function setExamplesMsg(text, isError) {
    var m = $("examples-msg");
    if (!m) return;
    m.textContent = text || "";
    m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
  }
  function setExamplesRemaining(n) {
    var el = $("examples-remaining");
    if (!el) return;
    if (n === null || n === undefined) { el.hidden = true; return; }
    el.textContent = fmt(STR.examplesRemainingTemplate, { n: n });
    el.hidden = false;
  }
  function updateExamplesCharCount() {
    var el = $("examples-char-count");
    var ta = $("examples-resume");
    if (!el || !ta) return;
    el.textContent = fmt(STR.examplesCharCountTemplate, { n: (ta.value || "").length });
  }
  function fillExamplesSchools(schools) {
    var sel = $("examples-school");
    if (!sel) return;
    sel.innerHTML = '<option value="">' + esc(STR.researchSchoolCross) + "</option>"
      + schools.map(function (s) {
        return '<option value="' + esc(s.id) + '">' + esc(schoolName(s)) + "</option>";
      }).join("");
  }
  function handleExamplesFile() {
    var input = $("examples-file");
    var ta = $("examples-resume");
    if (!input || !ta || !input.files || input.files.length === 0) return;
    var file = input.files[0];
    if (file.size > RESEARCH_MAX_FILE_BYTES) { setExamplesMsg(STR.researchFileTooLarge, true); return; }
    var name = String(file.name || "").toLowerCase();
    var isPdf = name.slice(-4) === ".pdf" || file.type === "application/pdf";
    var isTxt = name.slice(-4) === ".txt" || file.type === "text/plain";
    if (!isPdf && !isTxt) { setExamplesMsg(STR.researchFileError, true); return; }
    setExamplesMsg(STR.researchExtracting, false);
    (isPdf ? extractPdfText(file) : extractTxtText(file)).then(function (text) {
      var cleaned = String(text || "").replace(/[ \t]+\n/g, "\n").trim();
      if (!cleaned) { setExamplesMsg(STR.researchFileError, true); return; }
      var truncated = cleaned.length > EXAMPLES_MAX_CHARS;
      ta.value = cleaned.slice(0, EXAMPLES_MAX_CHARS);
      updateExamplesCharCount();
      setExamplesMsg(truncated ? STR.examplesExtractTruncated
        : fmt(STR.researchExtractedTemplate, { n: ta.value.length }), false);
    }).catch(function () {
      setExamplesMsg(STR.researchFileError, true);
    });
  }
  function exampleListHtml(items) {
    if (!items || items.length === 0) return "";
    return '<ul class="prep-research-followups">' + items.map(function (x) {
      return "<li>" + esc(x) + "</li>";
    }).join("") + "</ul>";
  }
  function exampleResultHtml(json) {
    var r = json.result || {};
    var html = '<div class="prep-research-result">';
    if (json.kind === "self_intro") {
      html += "<h4>" + esc(STR.examplesScript) + "</h4><p>" + esc(r.script || "") + "</p>";
      if (r.structureTips && r.structureTips.length) {
        html += "<h4>" + esc(STR.examplesStructureTips) + "</h4>" + exampleListHtml(r.structureTips);
      }
      if (r.followUps && r.followUps.length) {
        html += "<h4>" + esc(STR.examplesFollowUps) + "</h4>"
          + r.followUps.map(function (f) {
            return "<p><strong>" + esc(f.question) + "</strong><br>" + esc(f.points) + "</p>";
          }).join("");
      }
    } else if (json.kind === "written_exam") {
      // 前端寫死：常見題型、非各校官方題目。
      html += '<p class="prep-research-privacy">' + esc(STR.examplesWrittenNote) + "</p>"
        + (r.commonTypes || []).map(function (c) {
          return "<h4>" + esc(c.type) + "</h4><p>" + esc(c.description) + "</p>"
            + exampleListHtml(c.outline);
        }).join("");
    } else if (json.kind === "motivation") {
      html += "<h4>" + esc(STR.examplesSample) + "</h4><p>" + esc(r.sampleParagraph || "") + "</p>";
      if (r.structureTips && r.structureTips.length) {
        html += "<h4>" + esc(STR.examplesStructureTips) + "</h4>" + exampleListHtml(r.structureTips);
      }
      if (r.cautions && r.cautions.length) {
        html += "<h4>" + esc(STR.examplesCautions) + "</h4>" + exampleListHtml(r.cautions);
      }
    } else if (json.kind === "research_plan") {
      // 配對前後只質性呈現，不給分數/百分比。
      html += "<h4>" + esc(STR.examplesBefore) + "</h4><p>" + esc(r.beforeDirection || "") + "</p>";
      [["mainDirection", STR.examplesMain], ["alternative", STR.examplesAlternative]].forEach(function (pair) {
        var d = r[pair[0]] || {};
        html += "<h4>" + esc(pair[1]) + "：" + esc(d.title || "") + "</h4>"
          + "<p><strong>" + esc(STR.examplesReason) + "：</strong>" + esc(d.reason || "") + "</p>"
          + (d.tradeoff ? "<p><strong>" + esc(STR.examplesTradeoff) + "：</strong>" + esc(d.tradeoff) + "</p>" : "");
      });
      if (r.outline && r.outline.length) {
        html += "<h4>" + esc(STR.examplesOutline) + "</h4>" + exampleListHtml(r.outline);
      }
      html += "<h4>" + esc(STR.examplesSample) + "</h4><p>" + esc(r.sampleParagraph || "") + "</p>";
    }
    var facts = json.schoolFacts;
    if (facts) {
      // 學校數據只顯示後端注入欄位，模型輸出無此欄位。
      html += "<h4>" + esc(STR.examplesSchoolFacts) + "：" + esc(facts.name || "") + "</h4>"
        + "<p>" + esc(STR.examplesTuition) + "：" + esc(facts.tuitionText || "") + "<br>"
        + esc(STR.examplesDeadline) + "：" + esc(facts.deadlineText || "") + "</p>";
    }
    // 前端寫死免責聲明（每結果頁）。
    html += '<p class="prep-disclaimer">' + esc(STR.examplesDisclaimer) + "</p></div>";
    return html;
  }
  function runExample(kind, btn) {
    var ta = $("examples-resume");
    if (!ta || !btn) return;
    var resumeText = (ta.value || "").trim();
    if (resumeText.length < EXAMPLES_MIN_CHARS) { setExamplesMsg(STR.examplesTooShort, true); return; }
    if (resumeText.length > EXAMPLES_MAX_CHARS) { setExamplesMsg(STR.examplesTooLong, true); return; }
    var body = { kind: kind, resumeText: resumeText, locale: PAGE_LANG === "en" ? "en" : "zh-Hant" };
    var schoolEl = $("examples-school");
    if (schoolEl && schoolEl.value) body.schoolId = schoolEl.value;
    var kwEl = $("examples-keywords");
    if (kwEl && kwEl.value && kwEl.value.trim()) body.keywords = kwEl.value.trim().slice(0, 200);
    var label = btn.textContent;
    btn.disabled = true;
    btn.textContent = STR.examplesRunning;
    setExamplesMsg("", false);
    var loginNote = $("examples-login");
    if (loginNote) loginNote.hidden = true;
    fetch(API_BASE + "/api/prep/examples", {
      method: "POST", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (json) {
        if (res.status === 401) {
          if (loginNote) loginNote.hidden = false;
          setExamplesMsg(STR.researchSessionExpired, true);
          throw new Error("examples:401");
        }
        if (res.status === 429) {
          // 超限保留表單（不清除 textarea/選單）。
          setExamplesMsg(json.message || STR.examplesLimit, true);
          setExamplesRemaining(json.remainingToday);
          throw new Error("examples:429");
        }
        if (!res.ok) {
          if (json.error === "resume_too_short") setExamplesMsg(STR.examplesTooShort, true);
          else if (json.error === "resume_too_long") setExamplesMsg(STR.examplesTooLong, true);
          else if (json.error === "keywords_too_long") setExamplesMsg(STR.examplesServiceError, true);
          else setExamplesMsg(json.message || STR.examplesServiceError, true);
          throw new Error("examples:" + res.status);
        }
        return json;
      });
    }).then(function (json) {
      var host = $("examples-results");
      if (host) host.innerHTML = exampleResultHtml(json);
      loadReports();
      setExamplesRemaining(json.remainingToday);
      setExamplesMsg("", false);
    }).catch(function () {
      // 錯誤訊息已設定、表單保留；下方恢復按鈕。
    }).then(function () {
      btn.disabled = false;
      btn.textContent = label;
    });
  }

  // Issue #103：我的 AI 報告（列表／?report=<id> 單筆檢視／手動刪除）。
  var myReports = null;
  function reportTypeLabel(type) {
    if (type === "mock_summary") return STR.reportTypeMock;
    if (type === "research_topics") return STR.reportTypeResearch;
    if (type === "professor_match") return STR.reportTypeProfessor;
    if (type === "prep_example") return STR.reportTypeExample;
    return type || "";
  }
  function reportSchoolLabel(r) {
    var school = r.schoolId ? schoolsById[r.schoolId] : null;
    return school ? schoolName(school) : (r.schoolId || "");
  }
  function renderReports() {
    var host = $("prep-reports-list");
    if (!host) return;
    if (!myReports) { host.innerHTML = '<p class="sub-desc">' + esc(STR.reportsLoading) + "</p>"; return; }
    if (myReports.length === 0) {
      host.innerHTML = '<p class="sub-desc">' + esc(STR.reportsEmpty) + "</p>";
      return;
    }
    host.innerHTML = '<ul class="prep-topics">' + myReports.map(function (r) {
      var date = String(r.createdAt || "").slice(0, 10);
      var school = reportSchoolLabel(r);
      return '<li class="prep-topic"><div class="prep-topic-head"><strong>'
        + esc(reportTypeLabel(r.type)) + "</strong>"
        + (school ? " · " + esc(school) : "") + " · " + esc(date) + "</div>"
        + '<div class="prep-match-controls">'
        + '<button type="button" class="btn-secondary" data-report-view="' + esc(r.id) + '">' + esc(STR.reportView) + "</button>"
        + '<button type="button" class="btn-secondary" data-report-delete="' + esc(r.id) + '">' + esc(STR.reportDelete) + "</button>"
        + "</div></li>";
    }).join("") + "</ul>";
  }
  function reportPayloadHtml(report) {
    var p = report.payload || {};
    var html = "";
    if (report.type === "mock_summary") {
      if (p.summary) html += '<h4 class="prep-prof-group">' + esc(STR.mockSummaryTitle) + '</h4><p class="sub-desc">' + esc(p.summary) + "</p>";
      (p.history || []).forEach(function (h) {
        html += '<div class="prep-mock-turn"><div class="prep-mock-q"><strong>' + esc(STR.mockQuestionLabel) + "：</strong>" + esc(h.q || "") + "</div>"
          + (h.a ? '<div class="prep-mock-a"><strong>' + esc(STR.mockAnswerLabel) + "：</strong>" + esc(h.a) + "</div>" : "")
          + (h.f ? '<div class="prep-mock-feedback"><strong>' + esc(STR.mockFeedbackLabel) + "：</strong>" + esc(h.f) + "</div>" : "")
          + "</div>";
      });
    } else if (report.type === "research_topics") {
      html += (p.topics || []).map(function (t) {
        var profs = (t.professors || []).map(function (prof) {
          var school = schoolsById[prof.schoolId] || { name: prof.schoolId };
          var papers = (prof.papers || []).map(function (paper) {
            return "<li>" + paperLink(paper) + "</li>";
          }).join("");
          return '<div class="prep-research-prof"><span class="prep-prof-name">' + professorName(prof) + "</span>"
            + ' <span class="prep-prof-title-text">' + esc(schoolName(school))
            + (prof.title ? " · " + esc(prof.title) : "") + "</span>"
            + (prof.practitioner ? ' <span class="badge b-gray">' + esc(STR.researchPractitioner) + "</span>" : "")
            + (prof.reason ? '<div class="prep-item-notes">' + esc(prof.reason) + "</div>" : "")
            + (papers ? '<ul class="prep-prof-papers">' + papers + "</ul>" : "")
            + "</div>";
        }).join("");
        var courses = (t.courses || []).map(function (c) {
          var disp = pickLang(c.nameZh || c.name, c.nameEn || c.name);
          var label = disp + (c.name && c.name !== disp ? " (" + c.name + ")" : "");
          return '<span class="badge b-blue">' + esc(label) + "</span>";
        }).join(" ");
        var followUps = (t.interviewFollowUps || []).map(function (q) {
          return "<li>" + esc(q) + "</li>";
        }).join("");
        return '<div class="prep-research-result">'
          + '<div class="prep-prof-name">' + esc(t.title || t.topic || t.name || "") + "</div>"
          + (t.background ? "<p><strong>" + esc(STR.researchBackground) + "：</strong>" + esc(t.background) + "</p>" : "")
          + (t.researchQuestion ? "<p><strong>" + esc(STR.researchQuestionLabel) + "：</strong>" + esc(t.researchQuestion) + "</p>" : "")
          + (profs ? '<h4 class="prep-prof-group">' + esc(STR.researchProfessors) + "</h4>" + profs : "")
          + (courses ? '<h4 class="prep-prof-group">' + esc(STR.researchCourses) + "</h4><p>" + courses + "</p>" : "")
          + (followUps ? '<h4 class="prep-prof-group">' + esc(STR.researchFollowUps) + '</h4><ul class="prep-research-followups">' + followUps + "</ul>" : "")
          + "</div>";
      }).join("");
      if (p.disclaimer) html += '<p class="prep-disclaimer">' + esc(p.disclaimer) + "</p>";
    } else if (report.type === "prep_example") {
      html += exampleResultHtml(p);
    } else if (report.type === "professor_match") {
      if (p.topic) html += '<p class="sub-desc">' + esc(p.topic) + "</p>";
      html += (p.matches || []).map(function (m) {
        var school = schoolsById[m.schoolId] || { name: m.schoolId };
        var papers = (m.papers || []).map(function (paper) {
          return "<li>" + paperLink(paper) + "</li>";
        }).join("");
        return '<div class="prep-match-result">'
          + '<div class="prep-prof-name">' + professorName(m) + "</div>"
          + '<div class="prep-prof-title-text">' + esc(schoolName(school))
          + (m.title ? " · " + esc(m.title) : "") + "</div>"
          + (isSafeHttpUrl(m.researchmapUrl) ? '<div class="prep-prof-notes"><a href="' + esc(m.researchmapUrl) + '" target="_blank" rel="noopener">' + esc(STR.researchmapLabel) + "</a></div>" : "")
          + (m.relevance ? '<p><span class="badge b-blue">' + esc(relevanceLabel(m.relevance)) + "</span></p>" : "")
          + (m.angle ? '<p><strong>' + esc(STR.matchAngle) + "：</strong>" + esc(m.angle) + "</p>" : "")
          + (papers ? '<ul class="prep-prof-papers">' + papers + "</ul>" : "")
          + "</div>";
      }).join("");
      if (p.disclaimer) html += '<p class="prep-disclaimer">' + esc(p.disclaimer) + "</p>";
    }
    return html;
  }
  function renderReportDetail(report) {
    var host = $("prep-report-detail");
    if (!host) return;
    var date = String(report.createdAt || "").slice(0, 10);
    var school = reportSchoolLabel(report);
    host.innerHTML = '<div class="prep-detail"><h3 class="prep-detail-title">'
      + esc(reportTypeLabel(report.type)) + (school ? " · " + esc(school) : "") + " · " + esc(date) + "</h3>"
      + reportPayloadHtml(report)
      + '<div class="prep-match-controls"><button type="button" class="btn-secondary" data-report-back="1">'
      + esc(STR.reportBack) + "</button></div></div>";
    host.hidden = false;
    if (host.scrollIntoView) host.scrollIntoView();
  }
  function loadReports() {
    if (!loggedIn) return;
    fetch(API_BASE + "/api/prep/reports", { credentials: "include", cache: "no-store" })
      .then(function (res) { if (!res.ok) throw new Error("reports:" + res.status); return res.json(); })
      .then(function (json) { myReports = json.reports || []; renderReports(); })
      .catch(function () {
        var host = $("prep-reports-list");
        if (host) host.innerHTML = '<p class="sub-desc">' + esc(STR.reportsError) + "</p>";
      });
  }
  function viewReport(id) {
    fetch(API_BASE + "/api/prep/reports/" + encodeURIComponent(id), { credentials: "include", cache: "no-store" })
      .then(function (res) {
        if (res.status === 404) { setMsg(STR.reportNotFound, true); throw new Error("report:404"); }
        if (!res.ok) throw new Error("report:" + res.status);
        return res.json();
      })
      .then(function (json) { if (json.report) renderReportDetail(json.report); })
      .catch(function (e) {
        if (String(e.message).indexOf("report:404") !== 0) setMsg(STR.reportsError, true);
      });
  }
  function deleteReport(id, btn) {
    if (btn) { btn.disabled = true; btn.textContent = STR.reportDeleting; }
    fetch(API_BASE + "/api/prep/reports/" + encodeURIComponent(id), {
      method: "DELETE", credentials: "include"
    }).then(function (res) {
      if (!res.ok) throw new Error("report-delete:" + res.status);
      myReports = (myReports || []).filter(function (r) { return r.id !== id; });
      renderReports();
      var detail = $("prep-report-detail");
      if (detail) { detail.hidden = true; detail.innerHTML = ""; }
      setMsg(STR.reportDeleted, false);
    }).catch(function () {
      if (btn) { btn.disabled = false; btn.textContent = STR.reportDelete; }
      setMsg(STR.reportsError, true);
    });
  }
  function initReportsFromQuery() {
    try {
      var params = new URLSearchParams(window.location.search);
      var reportId = params.get("report");
      if (reportId) viewReport(reportId);
    } catch (e) { /* query 解析失敗不擋整頁 */ }
  }

  function fetchJson(url) {
    return fetch(url, { credentials: "same-origin" }).then(function (res) {
      if (!res.ok) throw new Error("fetch:" + res.status);
      return res.json();
    });
  }

  function start() {
    var meFn = window.mbaInitialMe;
    if (typeof meFn !== "function") return;
    meFn().then(function (me) {
      var loadingEl = $("prep-loading");
      if (loadingEl) loadingEl.hidden = true;
      if (!me || !me.loggedIn) {
        // 未登入：顯示登入提示，不直接跳轉（由使用者點登入按鈕）。
        var loginBox = $("prep-login-box");
        if (loginBox) loginBox.hidden = false;
        return;
      }
      loggedIn = true;
      subscription = (me.data && me.data.subscription) || null;
      return Promise.all([
        fetchJson(SCHOOLS_URL).catch(function () { return { schools: [] }; }),
        fetchJson(PREP_URL).catch(function () { return { schools: [] }; }),
        fetch(API_BASE + "/api/prep/progress", { credentials: "include" })
          .then(function (res) { if (!res.ok) throw new Error("progress:" + res.status); return res.json(); })
          .catch(function () { setMsg(STR.error, true); return null; }),
        // Issue #24 Phase 2：教員資料靜態直讀（與 prep.json 同模式）；失敗時
        // 教授區省略、不擋整頁（配對工具仍可經 Worker 端資料運作）。
        fetchJson(FACULTY_URL).catch(function () { return { schools: [] }; }),
        // Issue #40：面試題目靜態直讀（與 prep.json 同模式）；失敗時面試分頁
        // 顯示整理中、不擋整頁。
        fetchJson(INTERVIEW_URL).catch(function () { return { genericQuestions: [], schools: [] }; }),
        // Issue #75：課程講義靜態直讀（失敗時分頁顯示整理中、不擋整頁）。
        fetchJson(CURRICULUM_URL).catch(function () { return { schools: [] }; })
      ]).then(function (results) {
        var schoolsDoc = results[0] || { schools: [] };
        var prepDoc = results[1] || { schools: [] };
        var prog = results[2];
        var facultyDoc = results[3] || { schools: [] };
        var interviewDoc = results[4] || { genericQuestions: [], schools: [] };
        var curriculumDoc = results[5] || { schools: [] };
        (facultyDoc.schools || []).forEach(function (entry) { facultyBySchool[entry.schoolId] = entry; });
        facultyDataAsOf = facultyDoc.dataAsOf || null;
        interviewGeneric = interviewDoc.genericQuestions || [];
        (interviewDoc.schools || []).forEach(function (entry) { interviewBySchool[entry.schoolId] = entry; });
        (curriculumDoc.schools || []).forEach(function (entry) { curriculumBySchool[entry.schoolId] = entry; });
        var schools = schoolsDoc.schools || [];
        schools.forEach(function (s) { schoolsById[s.id] = s; });
        // Issue #76：研究主題方向的目標學校選單（全部學校，可選）。
        fillResearchSchools(schools);
        updateResearchCharCount();
        fillExamplesSchools(schools);
        updateExamplesCharCount();
        (prepDoc.schools || []).forEach(function (entry) { prepBySchool[entry.schoolId] = entry; });
        documentPolicies = prepDoc.documentPolicies || {};
        if (prog) {
          todayJst = prog.todayJst || null;
          (prog.items || []).forEach(function (it) { progress[it.schoolId + "|" + it.itemId] = it.status; });
        }
        // unsubscribed 或 0 間符合：顯示引導卡片（連到選校／訂閱管理）。
        var filters = (subscription && subscription.filters) || null;
        if (!filters || typeof filters !== "object") filters = { mode: "filters" };
        targetSchools = (!subscription || subscription.status === "unsubscribed")
          ? []
          : schools.filter(function (s) { return matchesFilters(s, filters); });
        // 依最近截止日排序（無未來截止日者排最後，再按 id）。
        targetSchools.sort(function (a, b) {
          var na = nextDeadline(a), nb = nextDeadline(b);
          var da = na ? na.days : 99999, db = nb ? nb.days : 99999;
          if (da !== db) return da - db;
          return a.id < b.id ? -1 : 1;
        });
        if (targetSchools.length === 0) {
          var guide = $("prep-empty-guide");
          if (guide) guide.hidden = false;
          wrap.hidden = false;
          loadReports();
          initReportsFromQuery();
          return;
        }
        // 題目庫：只收目標學校的題目（歷年題目皆保留，由 prep.json upsert 保證）。
        targetSchools.forEach(function (s) {
          var entry = prepBySchool[s.id];
          (entry ? (entry.essayTopics || []) : []).forEach(function (t) {
            allTopics.push({
              schoolId: s.id, year: t.year, round: t.round, category: t.category,
              prompt: t.prompt, promptEn: t.promptEn, wordLimit: t.wordLimit,
              notes: t.notes, notesEn: t.notesEn
            });
          });
        });
        // 預設選中最近截止的目標學校（總表第一列），單校詳細內容直接可見。
        selectedSchoolId = targetSchools[0].id;
        // Issue #25 Phase 3：重整頁面後恢復進行中的模擬口試會話（可續答）。
        restoreMockSession();
        renderSchoolTable();
        renderTimeline();
        fillTopicFilters();
        renderTopics();
        var dashboard = $("prep-dashboard");
        if (dashboard) dashboard.hidden = false;
        wrap.hidden = false;
        loadReports();
        initReportsFromQuery();
      });
    }).catch(function () {
      var loadingEl2 = $("prep-loading");
      if (loadingEl2) loadingEl2.hidden = true;
      setMsg(STR.error, true);
    });
  }

  var cardsHost = $("prep-cards");
  if (cardsHost) cardsHost.addEventListener("click", onPrepClick);
  var detailHost = $("prep-detail");
  if (detailHost) detailHost.addEventListener("click", onPrepClick);
  // Issue #125：字數計數 input 委派（涵蓋打字與貼上；欄位由 renderDetail 重建）。
  if (detailHost) detailHost.addEventListener("input", function (e) {
    if (e.target && CHAR_COUNT_FIELDS[e.target.id]) updateCharCount(e.target.id);
  });
  var timelineHost = $("prep-timeline");
  if (timelineHost) timelineHost.addEventListener("click", onCalendarClick);
  if (document.addEventListener) document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && calDetailKey) { calDetailKey = null; renderTimeline(); }
  });
  var commonHost = $("prep-common");
  if (commonHost) commonHost.addEventListener("click", onPrepClick);
  var subActionsHost = $("prep-sub-actions");
  if (subActionsHost) subActionsHost.addEventListener("click", onPrepClick);
  var reportsHost = $("prep-reports-section");
  if (reportsHost) reportsHost.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var viewBtn = t.closest("[data-report-view]");
    if (viewBtn) { viewReport(viewBtn.getAttribute("data-report-view")); return; }
    var delBtn = t.closest("[data-report-delete]");
    if (delBtn) { deleteReport(delBtn.getAttribute("data-report-delete"), delBtn); return; }
    var backBtn = t.closest("[data-report-back]");
    if (backBtn) {
      var detail = $("prep-report-detail");
      if (detail) { detail.hidden = true; detail.innerHTML = ""; }
    }
  });
  var matchBtn = $("prof-match-btn");
  if (matchBtn) matchBtn.addEventListener("click", runProfessorMatch);
  // Issue #76：研究主題方向（產生按鈕、檔案抽字、字數計數、帶入模擬口試）。
  var researchBtn = $("research-btn");
  if (researchBtn) researchBtn.addEventListener("click", runResearchTopics);
  var researchFile = $("research-file");
  if (researchFile) researchFile.addEventListener("change", handleResearchFile);
  var researchResume = $("research-resume");
  if (researchResume) researchResume.addEventListener("input", updateResearchCharCount);
  // Issue #183：個人化範例（四分項按鈕、檔案抽字、字數計數）。
  var examplesHost = $("prep-examples-section");
  if (examplesHost) examplesHost.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var kindBtn = t.closest("[data-example-kind]");
    if (kindBtn) runExample(kindBtn.getAttribute("data-example-kind"), kindBtn);
  });
  var examplesFile = $("examples-file");
  if (examplesFile) examplesFile.addEventListener("change", handleExamplesFile);
  var examplesResume = $("examples-resume");
  if (examplesResume) examplesResume.addEventListener("input", updateExamplesCharCount);
  var researchResultsHost = $("research-results");
  if (researchResultsHost) researchResultsHost.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var bringBtn = t.closest("[data-research-mock]");
    if (bringBtn) bringResearchToMock(Number(bringBtn.getAttribute("data-research-mock")));
  });
  ["prep-filter-school", "prep-filter-year", "prep-filter-round"].forEach(function (id) {
    var el = $(id);
    if (el) el.addEventListener("change", renderTopics);
  });
  start();
})();
"""


def render_prep_script(lang: str, ui: dict[str, Any]) -> str:
    strings = {
        "error": ui["subError"],
        "saveFailed": ui["prepSaveFailed"],
        "status_todo": ui["prepTodo"],
        "status_doing": ui["prepDoing"],
        "status_done": ui["prepDone"],
        "nextTodo": ui["prepNextTodo"],
        "required": ui["prepRequired"],
        "optional": ui["prepOptional"],
        "original": ui["prepOriginal"],
        "translation": ui["prepTranslation"],
        "pendingData": ui["prepPendingData"],
        "noTopics": ui["prepNoTopics"],
        "noDeadlines": ui["prepNoDeadlines"],
        "closed": ui["prepClosed"],
        "all": ui["prepAll"],
        "pausedBadge": ui["prepPausedBadge"],
        "catStatement": ui["prepCatStatement"],
        "catResearch": ui["prepCatResearch"],
        "catEssay": ui["prepCatEssay"],
        "catOther": ui["prepCatOther"],
        "daysLeftToday": ui["prepDaysLeft"](0),
        "daysLeftTemplate": ui["prepDaysLeft"](12345).replace("12345", "{d}"),
        "progressTemplate": ui["prepProgress"](12345, 67890).replace("12345", "{d}").replace("67890", "{t}"),
        "overallLabel": ui["prepOverallLabel"],
        "nextDeadlineLabel": ui["prepNextDeadlineLabel"],
        "deadlineKindDocuments": ui["deadlineKindDocuments"],
        "deadlineKindOverseas": ui["deadlineKindOverseas"],
        # Issue #130：行事曆節點標籤
        "calKindApplication": ui["calKindApplication"],
        "cal_applicationStart": ui["calApplicationStart"],
        "cal_prepStart": ui["calPrepStart"],
        "cal_recommendInvite": ui["calRecommendInvite"],
        "cal_recommendRemind": ui["calRecommendRemind"],
        "cal_transcript": ui["calTranscript"],
        "cal_draft": ui["calDraft"],
        "cal_docCheck": ui["calDocCheck"],
        "cal_shipSafe": ui["calShipSafe"],
        "cal_uploadCheck": ui["calUploadCheck"],
        "calPast": ui["calPast"],
        "calPastGroupTemplate": ui["calPastGroup"],
        "calSchoolPage": ui["calSchoolPage"],
        "calOfficial": ui["calOfficial"],
        "calGuidelinePdf": ui["calGuidelinePdf"],
        "calChecklist": ui["calChecklist"],
        "calShippingGuide": ui["calShippingGuide"],
        "docPolicyTitle": ui["docPolicyTitle"], "docValidityMonths": ui["docValidityMonths"],
        "docValidityNone": ui["docValidityNone"], "docValidityUnspecified": ui["docValidityUnspecified"],
        "docTranscript": ui["docTranscript"], "docGradCert": ui["docGradCert"],
        "docOriginal": ui["docOriginal"], "docOriginalAfter": ui["docOriginalAfter"],
        "docSealedRequired": ui["docSealedRequired"], "docSealedNot": ui["docSealedNot"],
        "docElectronicAccepted": ui["docElectronicAccepted"], "docElectronicRejected": ui["docElectronicRejected"],
        "docUnspecified": ui["docUnspecified"], "docSource": ui["docSource"], "docChecked": ui["docChecked"],
        "calTranscriptWindow": ui["calTranscriptWindow"], "calTranscriptNoLimit": ui["calTranscriptNoLimit"],
        "calViewMonth": ui["calViewMonth"], "calViewWeek": ui["calViewWeek"], "calViewList": ui["calViewList"],
        "calPrev": ui["calPrev"], "calNext": ui["calNext"], "calToday": ui["calToday"],
        "calJumpNext": ui["calJumpNext"], "calMore": ui["calMore"],
        "calDayEvents": ui["calDayEvents"], "calNoDayEvents": ui["calNoDayEvents"],
        "calClose": ui["calClose"], "calOpenNewTab": ui["calOpenNewTab"],
        "calEventDetail": ui["calEventDetail"], "calLegend": ui["calLegend"],
        "calOverdue": ui["calOverdue"],
        "materialsLabel": ui["prepMaterialsLabel"],
        "targetSchoolsLabel": ui["prepSchoolsTitle"],
        "removeSchool": ui["prepRemoveSchool"],
        "removeSchoolConfirmTemplate": ui["prepRemoveSchoolConfirm"],
        "removeLastConfirmTemplate": ui["prepRemoveLastConfirm"],
        "removedTemplate": ui["prepRemoved"],
        "unsubscribed": ui["prepUnsubscribed"],
        "filtersModeNote": ui["prepFiltersModeNote"],
        "manageFilters": ui["prepManageFilters"],
        "cancelAll": ui["prepCancelAll"],
        "cancelAllConfirm": ui["prepCancelAllConfirm"],
        "commonSchoolsTemplate": ui["prepCommonSchools"],
        "commonRequiredAll": ui["prepCommonRequiredAll"],
        "commonRequiredSome": ui["prepCommonRequiredSome"],
        "commonMaxCopiesTemplate": ui["prepCommonMaxCopies"],
        "copiesTemplate": ui["prepCopies"](12345).replace("12345", "{n}"),
        "wordLimitTemplate": ui["prepWordLimit"](12345).replace("12345", "{n}"),
        # Issue #40：學校選擇器＋單校分頁
        "tabMaterials": ui["prepTabMaterials"],
        "tabCurriculum": ui["prepTabCurriculum"],
        "tabProfessors": ui["prepTabProfessors"],
        "tabTopics": ui["prepTabTopics"],
        "tabInterview": ui["prepTabInterview"],
        # Issue #75：課程講義分頁
        "currPending": ui["prepCurrPending"],
        "currStale": ui["prepCurrStale"],
        "currReqLabel": ui["prepCurrReqLabel"],
        "currAreasLabel": ui["prepCurrAreasLabel"],
        "currSourceLabel": ui["prepCurrSourceLabel"],
        "currCatRequired": ui["prepCurrCatRequired"],
        "currCatReqElective": ui["prepCurrCatReqElective"],
        "currCatElective": ui["prepCurrCatElective"],
        "currCatCore": ui["prepCurrCatCore"],
        "currCatSeminar": ui["prepCurrCatSeminar"],
        "currCatUnspecified": ui["prepCurrCatUnspecified"],
        "selectHint": ui["prepSelectHint"],
        "interviewGenericTitle": ui["prepInterviewGenericTitle"],
        "interviewPending": ui["prepInterviewPending"],
        "interviewFollowUps": ui["prepInterviewFollowUps"],
        # Issue #40 fix：面試形式摘要＋考點摘要
        "interviewFormat": ui["prepInterviewFormat"],
        "interviewMode": ui["prepInterviewMode"],
        "interviewModeOnsite": ui["prepInterviewModeOnsite"],
        "interviewModeOnline": ui["prepInterviewModeOnline"],
        "interviewModeBoth": ui["prepInterviewModeBoth"],
        "interviewDuration": ui["prepInterviewDuration"],
        "interviewDurationTemplate": ui["prepInterviewDurationTemplate"],
        "interviewLanguage": ui["prepInterviewLanguage"],
        "interviewParticipants": ui["prepInterviewParticipants"],
        "interviewKeyPoints": ui["prepInterviewKeyPoints"],
        # Issue #25 Phase 3：AI 模擬口試＋面試題目投稿
        "mockTitle": ui["mockTitle"],
        "mockDesc": ui["mockDesc"],
        "mockNoData": ui["mockNoData"],
        "mockLogin": ui["mockLogin"],
        "mockQuotaTemplate": ui["mockQuotaTemplate"](12345, 67890).replace("12345", "{t}").replace("67890", "{m}"),
        "mockBonusTemplate": ui["mockBonusTemplate"](12345).replace("12345", "{n}"),
        "mockTopicLabel": ui["mockTopicLabel"],
        "mockTopicPlaceholder": ui["mockTopicPlaceholder"],
        "mockStart": ui["mockStart"],
        "mockStarting": ui["mockStarting"],
        "mockRoundTemplate": ui["mockRoundTemplate"](12345, 67890).replace("12345", "{n}").replace("67890", "{m}"),
        "mockQuestionLabel": ui["mockQuestionLabel"],
        "mockAnswerLabel": ui["mockAnswerLabel"],
        "mockAnswerPlaceholder": ui["mockAnswerPlaceholder"],
        "mockSend": ui["mockSend"],
        "mockSending": ui["mockSending"],
        "mockFeedbackLabel": ui["mockFeedbackLabel"],
        "mockSummaryTitle": ui["mockSummaryTitle"],
        "mockDone": ui["mockDone"],
        "mockNew": ui["mockNew"],
        "mockSpeak": ui["mockSpeak"],
        "mockVoice": ui["mockVoice"],
        "mockVoiceListening": ui["mockVoiceListening"],
        "mockEmptyAnswer": ui["mockEmptyAnswer"],
        "mockLimit": ui["mockLimit"],
        "mockServiceError": ui["mockServiceError"],
        "mockSessionExpired": ui["mockSessionExpired"],
        "mockSessionInvalid": ui["mockSessionInvalid"],
        "mockAnswerTooLong": ui["mockAnswerTooLong"],
        "mockTopicHint": ui["mockTopicHint"],
        "mockAnswerHint": ui["mockAnswerHint"],
        "mockTopicTooLong": ui["mockTopicTooLong"],
        "charCountTemplate": ui["charCountTemplate"](12345, 67890).replace("12345", "{n}").replace("67890", "{m}"),
        "charAtLimitTemplate": ui["charAtLimitTemplate"](12345).replace("12345", "{m}"),
        "charOverLimitTemplate": ui["charOverLimitTemplate"](12345).replace("12345", "{m}"),
        # Issue #103：AI 報告保存＋完成寄信
        "mockEmailReport": ui["mockEmailReport"],
        "reportsTitle": ui["reportsTitle"],
        "reportsDesc": ui["reportsDesc"],
        "reportsEmpty": ui["reportsEmpty"],
        "reportsLoading": ui["reportsLoading"],
        "reportsError": ui["reportsError"],
        "reportTypeMock": ui["reportTypeMock"],
        "reportTypeResearch": ui["reportTypeResearch"],
        "reportTypeProfessor": ui["reportTypeProfessor"],
        "reportView": ui["reportView"],
        "reportDelete": ui["reportDelete"],
        "reportDeleting": ui["reportDeleting"],
        "reportDeleted": ui["reportDeleted"],
        "reportNotFound": ui["reportNotFound"],
        "reportBack": ui["reportBack"],
        "subTitle": ui["subTitle"],
        "subDesc": ui["subDesc"],
        "subLogin": ui["subLogin"],
        "subSchoolLabel": ui["subSchoolLabel"],
        "subYearLabel": ui["subYearLabel"],
        "subRoundLabel": ui["subRoundLabel"],
        "subRoundPlaceholder": ui["subRoundPlaceholder"],
        "subCategoryLabel": ui["subCategoryLabel"],
        "subCatGeneral": ui["subCatGeneral"],
        "subCatSchool": ui["subCatSchool"],
        "subCatFollowup": ui["subCatFollowup"],
        "subQuestionLabel": ui["subQuestionLabel"],
        "subQuestionEnLabel": ui["subQuestionEnLabel"],
        "subConsent": ui["subConsent"],
        "subConsentRequired": ui["subConsentRequired"],
        "subSubmit": ui["subSubmit"],
        "subSubmitting": ui["subSubmitting"],
        "subPending": ui["subPending"],
        "mockSubError": ui["mockSubError"],
        "subQuestionTooLong": ui["subQuestionTooLong"],
        "subQuestionHint": ui["subQuestionHint"],
        "subQuestionEnHint": ui["subQuestionEnHint"],
        "subDailyLimit": ui["subDailyLimit"],
        "subMissing": ui["subMissing"],
        "subCommunityTitle": ui["subCommunityTitle"],
        "subCommunityBadge": ui["subCommunityBadge"],
        "subMineTitle": ui["subMineTitle"],
        "subStatusPending": ui["subStatusPending"],
        "subStatusApproved": ui["subStatusApproved"],
        "subStatusRejected": ui["subStatusRejected"],
        # Issue #24 Phase 2：教授區＋研究主題配對
        "profTitle": ui["profTitle"],
        "researchLabel": ui["profResearch"],
        "practitionerLabel": ui["profPractitioner"],
        "papersLabel": ui["profPapers"],
        "ciniiLabel": ui["profCinii"],
        "noPapers": ui["profNoPapers"],
        "profPendingData": ui["profPendingData"],
        "subjectsLabel": ui["profSubjects"],
        "dataAsOfTemplate": ui["profDataAsOf"]("{d}"),
        "disclaimer": ui["profDisclaimer"],
        "researchmapLabel": ui["profResearchmap"],
        "matchBtn": ui["profMatchBtn"],
        "matchRunning": ui["profMatchRunning"],
        "matchLogin": ui["profMatchLogin"],
        "matchNoResult": ui["profMatchNoResult"],
        "matchServiceError": ui["profMatchServiceError"],
        "matchLimit": ui["profMatchLimit"],
        "matchAngle": ui["profMatchAngle"],
        "relevanceHigh": ui["profRelevanceHigh"],
        "relevanceMedium": ui["profRelevanceMedium"],
        "relevanceLow": ui["profRelevanceLow"],
        "remainingTemplate": ui["profMatchRemaining"](12345).replace("12345", "{n}"),
        # Issue #76：研究主題方向
        "researchSchoolCross": ui["researchSchoolCross"],
        "researchBtn": ui["researchBtn"],
        "researchRunning": ui["researchRunning"],
        "researchRemainingTemplate": ui["researchRemaining"](12345, 67890).replace("12345", "{t}").replace("67890", "{m}"),
        "researchLimit": ui["researchLimit"],
        "researchTooShort": ui["researchTooShort"],
        "researchTooLong": ui["researchTooLong"],
        "researchServiceError": ui["researchServiceError"],
        "researchSessionExpired": ui["researchSessionExpired"],
        "researchExtracting": ui["researchExtracting"],
        "researchExtractedTemplate": ui["researchExtracted"](12345).replace("12345", "{n}"),
        "researchExtractTruncated": ui["researchExtractTruncated"],
        "researchFileError": ui["researchFileError"],
        "researchFileTooLarge": ui["researchFileTooLarge"],
        "researchCharCountTemplate": ui["researchCharCount"](12345).replace("12345", "{n}"),
        "researchBackground": ui["researchBackground"],
        "researchQuestionLabel": ui["researchQuestionLabel"],
        "researchProfessors": ui["researchProfessors"],
        "researchCourses": ui["researchCourses"],
        "researchFollowUps": ui["researchFollowUps"],
        "researchPractitioner": ui["researchPractitioner"],
        "researchBringMock": ui["researchBringMock"],
        "researchBrought": ui["researchBrought"],
        "researchDisclaimer": ui["researchDisclaimer"],
        # Issue #183：個人化範例
        "examplesBtnSelfIntro": ui["examplesBtnSelfIntro"],
        "examplesBtnWrittenExam": ui["examplesBtnWrittenExam"],
        "examplesBtnMotivation": ui["examplesBtnMotivation"],
        "examplesBtnResearchPlan": ui["examplesBtnResearchPlan"],
        "examplesRunning": ui["examplesRunning"],
        "examplesRemainingTemplate": ui["examplesRemaining"](12345).replace("12345", "{n}"),
        "examplesLimit": ui["examplesLimit"],
        "examplesTooShort": ui["examplesTooShort"],
        "examplesTooLong": ui["examplesTooLong"],
        "examplesServiceError": ui["examplesServiceError"],
        "examplesExtractTruncated": ui["examplesExtractTruncated"],
        "examplesCharCountTemplate": ui["examplesCharCount"](12345).replace("12345", "{n}"),
        "examplesDisclaimer": ui["examplesDisclaimer"],
        "examplesWrittenNote": ui["examplesWrittenNote"],
        "examplesSchoolFacts": ui["examplesSchoolFacts"],
        "examplesTuition": ui["examplesTuition"],
        "examplesDeadline": ui["examplesDeadline"],
        "examplesScript": ui["examplesScript"],
        "examplesStructureTips": ui["examplesStructureTips"],
        "examplesFollowUps": ui["examplesFollowUps"],
        "examplesCautions": ui["examplesCautions"],
        "examplesBefore": ui["examplesBefore"],
        "examplesMain": ui["examplesMain"],
        "examplesAlternative": ui["examplesAlternative"],
        "examplesReason": ui["examplesReason"],
        "examplesTradeoff": ui["examplesTradeoff"],
        "examplesOutline": ui["examplesOutline"],
        "examplesSample": ui["examplesSample"],
        "reportTypeExample": ui["reportTypeExample"],
    }
    js = (
        PREP_JS.replace("__API_BASE__", API_BASE)
        .replace("__LANG__", lang)
        .replace("__STRINGS__", json.dumps(strings, ensure_ascii=False))
    )
    return "<script>\n" + js + "\n</script>"


PREP_PAGE_CSS = """
<style>
.prep-box { max-width: 860px; }
.prep-guide { border: 1px solid #dbeafe; background: #eff6ff; border-radius: 10px; padding: 16px; }
.prep-guide .prep-guide-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
/* Issue #40 方案 A：學校總表（一行一間）＋單校詳細內容（分頁切換）。 */
.prep-school-row { display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; text-align: left; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; margin: 8px 0; background: #fff; font: inherit; cursor: pointer; }
.prep-school-row:hover { border-color: var(--primary); }
.prep-school-row[aria-expanded="true"] { border-color: var(--primary); background: #eff6ff; }
.prep-school-row-name { font-weight: 700; flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.prep-school-row-deadline { flex-shrink: 0; }
.prep-row-progress { flex: 0 0 160px; display: flex; align-items: center; gap: 8px; min-width: 0; }
.prep-row-progress .prep-bar { display: block; }
.prep-row-progress .prep-bar-fill { display: block; }
.prep-row-pending { font-size: 0.85rem; color: var(--muted); flex-shrink: 0; }
.prep-detail { border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin: 16px 0; background: #fff; box-sizing: border-box; min-width: 0; }
.prep-detail-title { margin: 0 0 4px; font-size: 1.15rem; }
.prep-tabs { display: flex; gap: 4px; overflow-x: auto; border-bottom: 1px solid var(--border); margin: 12px 0 4px; }
.prep-tab { flex-shrink: 0; border: 1px solid transparent; border-bottom: none; background: none; border-radius: 8px 8px 0 0; padding: 8px 14px; font: inherit; font-size: 0.95rem; cursor: pointer; color: var(--muted); white-space: nowrap; }
.prep-tab[aria-selected="true"] { color: #0f172a; font-weight: 700; border-color: var(--border); background: #fff; }
.prep-tab-panel { padding-top: 8px; min-width: 0; }
.prep-interview-q { padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-interview-followups { margin: 6px 0 0; padding-left: 18px; font-size: 0.9rem; color: #475569; }
.prep-interview-format { margin: 8px 0 0; display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; font-size: 0.95rem; }
.prep-interview-format dt { color: #64748b; }
.prep-interview-format dd { margin: 0; }
/* Issue #25 Phase 3：AI 模擬口試對話＋題目投稿表單（面試分頁內）。 */
.prep-mock { margin-top: 20px; border-top: 1px solid #f1f5f9; padding-top: 12px; }
.prep-mock-start label, .prep-mock-chat label { display: block; font-size: 0.9rem; color: #334155; margin: 8px 0; }
.prep-mock textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font: inherit; resize: vertical; margin-top: 4px; }
.prep-mock-turn { padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-mock-q { font-size: 0.95rem; }
.prep-mock-a { font-size: 0.95rem; margin-top: 6px; }
.prep-mock-feedback { font-size: 0.9rem; color: #475569; margin-top: 6px; }
.prep-sub { margin-top: 20px; border-top: 1px solid #f1f5f9; padding-top: 12px; }
.prep-sub-form label { display: block; font-size: 0.9rem; color: #334155; margin: 8px 0; }
.prep-sub-form input[type="text"], .prep-sub-form select, .prep-sub-form textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font: inherit; margin-top: 4px; }
.prep-sub-form textarea { resize: vertical; }
.prep-sub-consent { display: flex !important; gap: 8px; align-items: flex-start; }
.prep-sub-consent input { margin-top: 3px; flex-shrink: 0; }
/* Issue #125：字數提示／即時計數（375px flex-wrap 自然換行不溢出；警示色
   達九成、紅字達／超過上限；tabular-nums 避免數字跳動）。 */
.prep-char-count { display: flex; flex-wrap: wrap; gap: 2px 8px; align-items: baseline; margin-top: 4px; font-size: 0.85rem; color: #64748b; min-height: 1.2em; }
.prep-char-count-num { white-space: nowrap; font-variant-numeric: tabular-nums; }
.prep-char-warn-state { color: #b45309; font-weight: 600; }
.prep-char-over { color: #b91c1c; font-weight: 700; }
.prep-char-warn { color: #b91c1c; font-weight: 600; }
.prep-card-meta { color: var(--muted); font-size: 0.9rem; margin: 0 0 8px; }
.prep-progress { display: flex; align-items: center; gap: 10px; margin: 10px 0; }
.prep-bar { flex: 1; height: 8px; background: var(--border); border-radius: 4px; overflow: hidden; }
.prep-bar-fill { height: 100%; background: var(--primary); }
.prep-progress-text { font-size: 0.9rem; color: #334155; white-space: nowrap; }
.prep-next { font-size: 0.95rem; margin: 8px 0; }
.prep-materials { list-style: none; padding: 0; margin: 8px 0 0; }
.prep-item { display: flex; gap: 10px; align-items: flex-start; padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-status { flex-shrink: 0; border: 1px solid #cbd5e1; background: #fff; border-radius: 999px; padding: 4px 12px; font-size: 0.85rem; cursor: pointer; }
.prep-st-todo { color: #475569; }
.prep-st-doing { color: #92400e; border-color: #f59e0b; background: #fffbeb; }
.prep-st-done { color: #166534; border-color: #22c55e; background: #f0fdf4; }
.prep-item-name { font-weight: 600; }
.prep-item-meta { font-size: 0.85rem; color: var(--muted); margin-top: 2px; }
.prep-item-notes { font-size: 0.85rem; color: #475569; margin-top: 2px; }
.prep-timeline { list-style: none; padding: 0; }
.prep-timeline li { padding: 6px 0; border-top: 1px solid #f1f5f9; }
/* Issue #130：行事曆節點＋寄送指南（375px：連結可換行、表格容器橫滑不溢出頁面）。 */
.prep-cal-node { overflow-wrap: anywhere; }
.prep-cal-past { color: var(--muted); }
.prep-cal-links { font-size: 0.85rem; margin-top: 2px; overflow-wrap: anywhere; }
.prep-cal-past-group summary { cursor: pointer; padding: 6px 0; }
/* Issue #143：圖形化行事曆（月格/週欄/清單、學校色、手機縮略+當日清單）。 */
.prep-calendar { min-width: 0; }
.prep-cal-toolbar { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; justify-content: space-between; margin: 8px 0; }
.prep-cal-views { display: inline-flex; border: 1px solid var(--border); border-radius: 999px; overflow: hidden; }
.prep-cal-viewbtn { border: 0; background: #fff; font: inherit; padding: 6px 16px; cursor: pointer; color: var(--muted); }
.prep-cal-viewbtn[aria-pressed="true"] { background: var(--primary); color: #fff; font-weight: 700; }
.prep-cal-nav { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.prep-cal-navbtn { border: 1px solid var(--border); background: #fff; border-radius: 999px; font: inherit; padding: 4px 12px; cursor: pointer; }
.prep-cal-period { min-width: 7em; text-align: center; }
.prep-cal-legend { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px; }
.prep-cal-legend-chip { display: inline-flex; gap: 6px; align-items: center; border: 1px solid var(--border); background: #fff; border-radius: 999px; font: inherit; font-size: 0.85rem; padding: 3px 10px; cursor: pointer; max-width: 100%; }
.prep-cal-legend-off { opacity: 0.4; text-decoration: line-through; }
.prep-cal-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.prep-cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.prep-cal-wd { text-align: center; font-size: 0.8rem; color: var(--muted); padding: 2px 0; }
.prep-cal-cell { border: 1px solid #e2e8f0; border-radius: 8px; min-height: 92px; padding: 4px; box-sizing: border-box; min-width: 0; background: #fff; }
.prep-cal-cell-out { background: #f8fafc; color: var(--muted); }
.prep-cal-cell-today { border-color: var(--primary); box-shadow: inset 0 0 0 1px var(--primary); }
.prep-cal-cell-sel { background: #eff6ff; }
.prep-cal-daynum { border: 0; background: none; font: inherit; font-weight: 700; cursor: pointer; padding: 2px 4px; border-radius: 6px; }
.prep-cal-chips { display: flex; flex-direction: column; gap: 3px; margin-top: 2px; min-width: 0; }
.prep-cal-chip { display: inline-flex; gap: 4px; align-items: center; border: 0; border-radius: 6px; font: inherit; font-size: 0.75rem; line-height: 1.3; padding: 2px 6px; cursor: pointer; text-align: left; max-width: 100%; box-sizing: border-box; }
.prep-cal-chip-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.prep-cal-chip-past { opacity: 0.55; }
.prep-cal-more { border: 0; background: none; font: inherit; font-size: 0.75rem; color: var(--primary); cursor: pointer; text-align: left; padding: 0 4px; }
.prep-cal-week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.prep-cal-weekcol { border: 1px solid #e2e8f0; border-radius: 8px; min-height: 140px; padding: 6px; box-sizing: border-box; min-width: 0; background: #fff; }
.prep-cal-daylist { margin-top: 14px; border-top: 1px solid #f1f5f9; }
.prep-cal-daylist h3 { margin: 10px 0 4px; font-size: 1rem; }
.prep-cal-overlay { position: fixed; inset: 0; background: rgba(15, 23, 42, 0.45); z-index: 60; display: flex; justify-content: flex-end; }
.prep-cal-drawer { background: #fff; width: min(380px, 92vw); height: 100%; overflow-y: auto; padding: 20px; box-sizing: border-box; position: relative; }
.prep-cal-drawer h3 { margin: 8px 0; }
.prep-cal-close { position: absolute; top: 10px; right: 12px; border: 0; background: none; font-size: 1.4rem; cursor: pointer; line-height: 1; }
@media (max-width: 640px) {
  .prep-cal-cell { min-height: 52px; padding: 2px; border-radius: 6px; }
  .prep-cal-chip { padding: 1px 3px; font-size: 0.65rem; justify-content: center; }
  .prep-cal-chip-text { display: none; }
  .prep-cal-more { font-size: 0.65rem; padding: 0 2px; }
  .prep-cal-week { grid-template-columns: minmax(0, 1fr); }
  .prep-cal-weekcol { min-height: 0; }
  .prep-cal-chips-week .prep-cal-chip-text { display: inline; }
  .prep-cal-period { min-width: 0; }
}
.prep-doc-policy { border:1px solid #e2e8f0; border-radius:8px; padding:10px 12px; margin:10px 0; overflow-wrap:anywhere; }
.prep-shipping { margin-top: 28px; }
.prep-shipping ol { padding-left: 20px; }
.prep-shipping li { margin: 6px 0; overflow-wrap: anywhere; }
.prep-courier-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
.prep-courier { border-collapse: collapse; min-width: 560px; width: 100%; font-size: 0.9rem; }
.prep-courier th, .prep-courier td { border: 1px solid var(--border); padding: 8px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
.prep-filters { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; margin: 10px 0; }
.prep-filters label { font-size: 0.9rem; color: #334155; }
.prep-topics { list-style: none; padding: 0; }
.prep-topic { padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-topic-prompt { margin-top: 4px; }
.prep-topic-word { font-weight: 400; color: var(--muted); font-size: 0.85rem; }
.prep-section-title { margin-top: 28px; }
.prep-overview { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 12px 0; }
.prep-stat { border: 1px solid var(--border); border-radius: 12px; padding: 14px; background: #fff; }
.prep-stat-value { font-size: 1.35rem; font-weight: 700; color: #0f172a; }
.prep-stat-label { font-size: 0.85rem; color: var(--muted); margin-top: 2px; }
.prep-stat-sub { font-size: 0.8rem; color: var(--muted); margin-top: 2px; }
.prep-overview-note { margin: 8px 0 0; }
/* Issue #24 Phase 2：教授區與研究主題配對（手機版優先，單欄）。 */
.prep-professors { margin-top: 14px; border-top: 1px solid #f1f5f9; padding-top: 10px; }
.prep-prof-title { font-size: 1rem; margin: 0 0 4px; }
.prep-prof-group { font-size: 0.95rem; margin: 12px 0 4px; }
.prep-prof { padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-prof-name { font-weight: 700; }
.prep-prof-title-text { color: var(--muted); font-size: 0.85rem; margin-top: 2px; }
.prep-prof-field { font-size: 0.9rem; margin-top: 2px; }
.prep-prof-tags { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 0; padding: 0; list-style: none; }
.prep-prof-tags li { border: 1px solid var(--border); border-radius: 999px; padding: 2px 10px; font-size: 0.8rem; }
.prep-prof-papers-title { font-size: 0.9rem; font-weight: 600; margin-top: 8px; }
.prep-prof-papers { margin: 4px 0 0; padding-left: 18px; font-size: 0.9rem; }
.prep-prof-papers li { margin: 4px 0; overflow-wrap: anywhere; }
.prep-source-badge { font-size: 0.75rem; color: #475569; border: 1px solid #cbd5e1; border-radius: 999px; padding: 1px 8px; margin-left: 6px; white-space: nowrap; }
.prep-prof-notes { font-size: 0.9rem; color: #475569; margin-top: 4px; }
.prep-disclaimer { font-size: 0.85rem; color: var(--muted); margin-top: 12px; }
.prep-match-box textarea { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font: inherit; resize: vertical; }
.prep-match-controls { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; align-items: center; }
.prep-match-result { border-top: 1px solid #f1f5f9; padding: 12px 0; }
/* Issue #76：研究主題方向（經歷貼上／上傳抽字預覽／結果卡）。 */
.prep-research-box label { display: block; font-size: 0.9rem; color: #334155; margin: 10px 0 4px; }
.prep-research-box textarea, .prep-research-box input[type="text"], .prep-research-box select { width: 100%; box-sizing: border-box; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font: inherit; margin-top: 4px; }
.prep-research-box textarea { resize: vertical; }
.prep-research-box input[type="file"] { display: block; margin-top: 4px; font: inherit; max-width: 100%; }
.prep-research-privacy { border: 1px solid #fde68a; background: #fffbeb; border-radius: 8px; padding: 10px 12px; font-size: 0.9rem; }
.prep-research-result { border-top: 1px solid #f1f5f9; padding: 14px 0; }
.prep-research-prof { padding: 6px 0; }
.prep-research-followups { margin: 4px 0 0; padding-left: 18px; font-size: 0.92rem; }
.prep-remove-btn { min-height: 44px; padding: 10px 16px; margin: 8px 0; }
.prep-detail-remove { margin: 8px 0; }
.prep-common-detail { font-size: 0.85rem; color: #475569; margin-top: 4px; }
.prep-common-detail summary { cursor: pointer; padding: 6px 0; overflow-wrap: anywhere; }
.prep-common-detail ul { margin: 4px 0; padding-left: 18px; }
@media (max-width: 768px) {
  /* iOS focus zoom 防護：表單字體 ≥16px（375px 靜態審計 2026-12-12）。 */
  .prep-research-box textarea, .prep-research-box input[type="text"], .prep-research-box select { font-size: 16px; }
}
@media (max-width: 768px) {
  /* 觸控目標 ≥44px（375px 靜態審計 2026-12-12）。 */
  .prep-tab { padding: 12px 16px; }
  .prep-status { padding: 12px 16px; }
}
@media (max-width: 640px) {
  .prep-overview { grid-template-columns: repeat(2, 1fr); }
  /* Issue #40：手機上學校選擇器置頂（可捲動）、分頁橫向滑動、卡片全寬。 */
  .prep-school-table-wrap { position: sticky; top: 0; z-index: 5; max-height: 45vh; overflow-y: auto; background: #fff; border-bottom: 1px solid var(--border); margin: 0 -4px; padding: 0 4px 4px; }
  .prep-school-row { flex-wrap: wrap; gap: 6px 10px; }
  .prep-row-progress { flex: 1 1 100%; }
  .prep-detail { padding: 12px; }
}
</style>
"""


_LATEST_UPDATE_CACHE: str | None = None


def _latest_update_date_from_file() -> str:
    """更新小紅點：build 時讀 data/updates.json 最新 entry 日期（YYYY-MM-DD），缺失回空字串。"""
    global _LATEST_UPDATE_CACHE
    if _LATEST_UPDATE_CACHE is None:
        _LATEST_UPDATE_CACHE = ""
        try:
            doc = json.loads(UPDATES_PATH.read_text(encoding="utf-8"))
            dates = [
                e["date"].strip() for e in doc.get("entries", [])
                if isinstance(e, dict) and isinstance(e.get("date"), str)
                and len(e["date"].strip()) == 10 and e["date"].strip()[4] == "-"
            ]
            if dates:
                _LATEST_UPDATE_CACHE = max(dates)
        except Exception:
            pass
    return _LATEST_UPDATE_CACHE


def render_topbar(lang: str, active: str, en_path: str, zh_path: str) -> str:
    """Issue #31：全站共用 56px topbar（#28 設計）。首頁、文章頁、管理頁、/prep/
    共用同一結構、同一順序：選校比較／COE 指南／免筆試／HSP 試算／關於／準備工作台／說明會／更新。
    右側為語系切換＋唯一登入狀態區（initialMe() 共用，不增加 API 請求）。"""
    ui = I18N_UI[lang]
    en_active = " active" if lang == "en" else ""
    zh_active = " active" if lang == "zh-Hant" else ""
    # 雙語路徑規律：中文版一律為 "/zh-tw" + 英文路徑，共用 prefix 即可。
    prefix = "" if lang == "en" else "/zh-tw"
    home_href = prefix + "/"
    programs_href = prefix + "/programs/"
    manage_href = prefix + "/manage/"
    coe_href = prefix + "/guides/japan-mba-student-visa-coe/"
    exam_href = prefix + "/guides/japan-mba-no-written-exam/"
    hsp_href = prefix + "/tools/hsp-calculator/"
    about_href = prefix + "/about/"
    prep_href = prefix + "/prep/"
    events_href = prefix + "/guides/admission-events/"
    scholarships_href = prefix + "/scholarships/"
    updates_href = prefix + "/updates/"
    if lang == "en":
        links = [
            ("home", programs_href, "Compare schools"),
            ("coe", coe_href, "COE Guide"),
            ("exam", exam_href, "No Exam"),
            ("hsp", hsp_href, "HSP Calculator"),
            ("about", about_href, "About"),
            ("prep", prep_href, "Prep"),
            ("events", events_href, "Events"),
            ("scholarships", scholarships_href, "Scholarships"),
            ("updates", updates_href, "Updates"),
        ]
    else:
        links = [
            ("home", programs_href, "選校比較"),
            ("coe", coe_href, "COE 指南"),
            ("exam", exam_href, "免筆試"),
            ("hsp", hsp_href, "HSP 試算"),
            ("about", about_href, "關於"),
            ("prep", prep_href, "準備工作台"),
            ("events", events_href, "說明會"),
            ("scholarships", scholarships_href, "獎學金"),
            ("updates", updates_href, "更新"),
        ]
    latest_update = _latest_update_date_from_file()
    new_label = "new update" if lang == "en" else "有新更新"
    def _link_html(key: str, href: str, label: str) -> str:
        cls = ' class="active"' if key == active else ""
        if key == "updates" and latest_update:
            return (
                f'      <a href="{href}"{cls} data-updates-link data-latest-update="{latest_update}" '
                f'data-new-label="{new_label}">{html.escape(label)}'
                f'<span class="updates-dot" data-updates-dot hidden aria-hidden="true"></span></a>'
            )
        return f'      <a href="{href}"{cls}>{html.escape(label)}</a>'
    links_html = "\n".join(_link_html(key, href, label) for key, href, label in links)
    updates_dot_script = r"""<script>
(function(){var a=document.querySelector("[data-updates-link]");if(!a)return;var latest=a.getAttribute("data-latest-update");if(!latest)return;var KEY="updatesSeen";try{if(/\/updates\/$/.test(location.pathname)){sessionStorage.setItem(KEY,latest);return;}if(sessionStorage.getItem(KEY)===latest)return;}catch(e){}var p=latest.split("-");var then=new Date(+p[0],+p[1]-1,+p[2]);var now=new Date();var today=new Date(now.getFullYear(),now.getMonth(),now.getDate());var diff=Math.round((today-then)/86400000);if(diff>=0&&diff<=7){var d=a.querySelector("[data-updates-dot]");if(d)d.hidden=false;a.setAttribute("aria-label",a.textContent.trim()+" ("+a.getAttribute("data-new-label")+")");}})();
</script>""" if latest_update else ""
    return f"""<nav class="topbar" aria-label="Primary Navigation">
  <a class="topbar-brand" href="{home_href}">Japan MBA DB</a>
  <div class="topbar-links">
{links_html}
  </div>
  <div class="topbar-right">
    <nav class="lang-switch" aria-label="Language Switcher">
      <a class="lang-btn{en_active}" href="{en_path}" hreflang="en">EN</a>
      <a class="lang-btn{zh_active}" href="{zh_path}" hreflang="zh-TW">繁中</a>
    </nav>
    <div class="header-auth">
      <button type="button" class="btn-secondary header-login-btn" id="header-login-btn">{html.escape(ui['headerSignIn'])}</button>
      <span id="header-account" class="header-account" hidden></span>
      <a id="header-manage-link" class="header-manage-link" href="{manage_href}" hidden>{html.escape(ui['headerMySub'])}</a>
    </div>
  </div>
</nav>{updates_dot_script}"""



# Issue #130：通用寄送指南＋台灣寄日本快遞比較。靜態渲染於 prep dashboard
# 之外，未登入/未訂閱也可看。快遞資訊 2026-12-28 查證各官網；無查證到
# 現行官方公開價者只連官方試算/資費頁，不列價格（嚴禁杜撰）。
COURIER_CHECKED = "2026-12-28"
COURIERS = [
    {
        "name_zh": "EMS（中華郵政國際快捷）", "name_en": "EMS (Chunghwa Post)",
        "transit_zh": "日本約 2–3 天（不含通關與日本國內投遞）",
        "transit_en": "Japan approx. 2-3 days (excluding customs and domestic delivery in Japan)",
        "fee_zh": "依中華郵政國際快捷資費表（本站未列未查證價格）",
        "fee_en": "Per Chunghwa Post EMS rate table (no unverified price listed here)",
        "note_zh": "一般文件性價比首選；必着前 7 天寄出為保險線。寄日本須先用 EZPost 輸入電子通關資料。",
        "note_en": "Best value for regular documents; ship 7 days before the must-arrive date. Use EZPost first for electronic customs data to Japan.",
        "url": "https://www.post.gov.tw/post/internet/U_english2/index.jsp?ID=3514040717",
        "url_label_zh": "中華郵政 EMS 寄達天數", "url_label_en": "Chunghwa Post EMS delivery days",
    },
    {
        "name_zh": "DHL Express", "name_en": "DHL Express",
        "transit_zh": "最快下一個工作日送達（依寄件地/目的地/服務，報價時顯示預估）",
        "transit_en": "As fast as next business day (estimate shown with quote, varies by lane/service)",
        "fee_zh": "官方線上報價試算（無帳戶也可取得報價）",
        "fee_en": "Official online quote (no account needed)",
        "note_zh": "急件選項；追蹤用 10 位數提單號碼。",
        "note_en": "Urgent option; track with the 10-digit waybill number.",
        "url": "https://www.dhl.com/tw-zh/home/express/shipping-and-tracking/shipping.html",
        "url_label_zh": "DHL 台灣寄件/報價", "url_label_en": "DHL Taiwan shipping/quote",
    },
    {
        "name_zh": "FedEx", "name_en": "FedEx",
        "transit_zh": "依官方 Rate Tool 試算顯示（服務/郵遞區號而異）",
        "transit_en": "Shown by the official Rate Tool (varies by service/postal code)",
        "fee_zh": "官方資費頁/Rate Tool 試算（2027-01-04 起新資費）",
        "fee_en": "Official rates page / Rate Tool (new rates from 2027-01-04)",
        "note_zh": "急件選項；文件封/袋有重量與包裝限制，試算時確認。",
        "note_en": "Urgent option; envelope/pak weight and packaging limits apply — confirm in the quote.",
        "url": "https://www.fedex.com/en-tw/shipping/rates.html",
        "url_label_zh": "FedEx 台灣資費", "url_label_en": "FedEx Taiwan rates",
    },
    {
        "name_zh": "順豐速運（台灣）", "name_en": "SF Express (Taiwan)",
        "transit_zh": "依官方運費及時效查詢（服務範圍而異）",
        "transit_en": "Per official rates & transit-time lookup (varies by service coverage)",
        "fee_zh": "官方運費及時效查詢試算（2027-01-01 起國際件價格調整）",
        "fee_en": "Official rates & transit-time lookup (international prices adjust from 2027-01-01)",
        "note_zh": "視服務範圍選用；下單前先查該日本地址是否在派送範圍。",
        "note_en": "Use depending on coverage; check the Japanese address is in the delivery area first.",
        "url": "https://htm.sf-express.com/TW/EN/index.html",
        "url_label_zh": "順豐台灣官網（運費及時效/追蹤）", "url_label_en": "SF Express Taiwan (rates & transit/tracking)",
    },
]

SHIPPING_STEPS = {
    "zh-Hant": [
        "確認收件地址：郵遞區號（〒）、都道府縣・市區町村・番地、建物名/室號，逐字照招生簡章的寄送地址抄寫；本站無各校官方地址資料，請依招生簡章確認，並從行事曆的簡章 PDF/官方申請連結核對。",
        "確認收件者/單位：研究科・入試課等單位名稱照簡章原文（不要自行翻譯或縮寫），並確認收件電話（學校代表號或入試課電話，照簡章）。",
        "文件逐項核對：對照簡章清單與 prep 清單，確認正本/影本份數、證明文件效期、推薦信是否需彌封、照片規格等。",
        "嚴封例外但書：成績單/畢業證明逐校不同——山口 MOT、小樽 OBS、長野 SI 必須密封（成績證明嚴封；香川成績證明亦須嚴封），無嚴封印可能不受理；神戶、中央、立教、青山、筑波經營學嚴封不要/須拆封掃描；其餘依 prep 文件政策框與簡章確認，不要自行密封或拆封。",
        "影本與掃描留存：寄出前把全部文件影印並掃描存檔，封口前拍照記錄內容物。",
        "包裝與標示：文件放防水袋/硬紙板防折，信封外清楚寫收件地址、收件者與寄件人聯絡方式；快遞單的收件電話必填。",
        "寄出時機：必着日前 7 天寄出為保險線（EMS 日本約 2–3 天＋通關/假日緩衝）；剩 3 天內只剩 DHL/FedEx 等急件且不保證必着。",
        "保存追蹤號碼：保留寄件收據與追蹤號碼，在快遞官網查詢進度；EMS 可同時查中華郵政與日本郵便。",
        "確認簽收：追蹤顯示送達後，保存簽收紀錄截圖；若簡章有受理確認方式（如系統狀態/Email），再確認學校已受理。",
    ],
    "en": [
        "Confirm the recipient address: postal code, prefecture/city/ward, street address, building name/room — copy it exactly from the admission guidelines. This site does not hold official school addresses; confirm from the guidelines via the calendar's guideline PDF / official link.",
        "Confirm the recipient/unit: write the graduate school / admissions office name exactly as printed in the guidelines (do not translate or abbreviate), plus the phone number shown there.",
        "Check every document against the guideline list and your prep checklist: originals vs copies, certificate validity, sealed recommendation letters, photo specs.",
        "Sealing exception: transcripts/graduation certificates differ by school — Yamaguchi MOT, Otaru OBS and Nagano SI must be sealed (transcript sealed; Kagawa transcript must also be sealed) — unsealed may not be accepted; Kobe, Chuo, Rikkyo, Aoyama and Tsukuba Business say do not seal / unseal to scan. For others follow the prep document-policy box and guidelines; do not seal or unseal on your own.",
        "Keep copies: photocopy and scan everything before sending, and photograph the contents before sealing the envelope.",
        "Pack and label: use a waterproof sleeve/cardboard against bending; write the recipient address, recipient name and your contact clearly; the courier waybill phone number is required.",
        "Timing: ship 7 days before the must-arrive date as a safety line (EMS to Japan approx. 2-3 days plus customs/holiday buffer); within 3 days only urgent couriers remain and arrival is not guaranteed.",
        "Keep the tracking number and receipt, and track on the courier's official site; for EMS check both Chunghwa Post and Japan Post.",
        "Confirm delivery: save a screenshot of the delivery record; if the guidelines offer an application-status check, confirm the school received it.",
    ],
}


def render_shipping_guide(lang: str) -> str:
    """Issue #130：寄送步驟＋快遞比較（zh/en，dashboard 外靜態區塊）。"""
    zh = lang != "en"
    title = "寄送指南：台灣寄日本申請文件" if zh else "Shipping guide: sending application documents from Taiwan to Japan"
    desc = ("紙本必着的學校，寄出前照這份清單確認收件資訊與文件；收件地址本站不代填，一律依招生簡章確認。"
            if zh else
            "For schools with paper must-arrive deadlines, confirm recipient details and documents with this checklist before sending. Addresses are not pre-filled here — always confirm from the admission guidelines.")
    steps = "".join(f"<li>{html.escape(t)}</li>" for t in SHIPPING_STEPS[lang])
    headers = (["快遞", "官方時效", "文件費用", "備註/追蹤", "官方連結"]
               if zh else ["Courier", "Official transit time", "Document fee", "Notes / tracking", "Official link"])
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    rows = ""
    for c in COURIERS:
        suf = "zh" if zh else "en"
        rows += ("<tr>"
                 f"<td><strong>{html.escape(c['name_' + suf])}</strong></td>"
                 f"<td>{html.escape(c['transit_' + suf])}</td>"
                 f"<td>{html.escape(c['fee_' + suf])}</td>"
                 f"<td>{html.escape(c['note_' + suf])}</td>"
                 f'<td><a href="{html.escape(c["url"])}" target="_blank" rel="noopener noreferrer">{html.escape(c["url_label_" + suf])} ↗</a>'
                 f"<br />{'查證日' if zh else 'Checked'} {COURIER_CHECKED}</td></tr>")
    rec = ("推薦邏輯：一般文件先比 EMS 性價比；必着剩 3–7 天改比 DHL/FedEx 急件報價；順豐先確認日本收件地址在服務範圍。費用與時效以各官網試算/公告為準，寄出前再查一次。"
           if zh else
           "How to choose: compare EMS first for regular documents; with 3-7 days left compare DHL/FedEx urgent quotes; for SF Express confirm the Japanese address is covered first. Fees and transit times follow each courier's official quote/notices — re-check before sending.")
    return f"""<section id="prep-shipping-guide" class="prep-shipping">
      <h2 class="prep-section-title">{html.escape(title)}</h2>
      <p class="sub-desc">{html.escape(desc)}</p>
      <ol>{steps}</ol>
      <div class="prep-courier-wrap"><table class="prep-courier"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>
      <p class="sub-desc">{html.escape(rec)}</p>
    </section>
"""

def render_prep_page(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    updated: str,
) -> str:
    """Issue #23 Phase 1：雙語申請準備工作台。noindex、且不列入 sitemap.xml。"""
    ui = I18N_UI[lang]
    prep_path = "/prep/" if lang == "en" else "/zh-tw/prep/"
    en_path = "/prep/"
    zh_path = "/zh-tw/prep/"
    home_href = "/" if lang == "en" else "/zh-tw/"
    manage_href = "/manage/" if lang == "en" else "/zh-tw/manage/"
    return f"""<!DOCTYPE html>
<html lang="{ui['htmlLang']}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(ui['prepTitle'])} | Japan MBA DB</title>
<meta name="description" content="{html.escape(ui['prepDesc'])}" />
<meta name="robots" content="noindex, nofollow" />
<link rel="canonical" href="{BASE_URL}{prep_path}" />
<link rel="alternate" hreflang="en" href="{BASE_URL}{en_path}" />
<link rel="alternate" hreflang="zh-TW" href="{BASE_URL}{zh_path}" />
<link rel="alternate" hreflang="x-default" href="{BASE_URL}{en_path}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{html.escape(ui['prepTitle'])} | Japan MBA DB" />
<meta property="og:description" content="{html.escape(ui['prepDesc'])}" />
<meta property="og:url" content="{BASE_URL}{prep_path}" />
<script async src="https://www.googletagmanager.com/gtag/js?id=G-4CQC6TWRVX"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-4CQC6TWRVX');
</script>
<link rel="stylesheet" href="/assets/css/main.css?v={assets_hash}" />
{PREP_PAGE_CSS}
</head>
<body>
{render_topbar(lang, "prep", en_path, zh_path)}
<div class="container">
  <header>
    <h1>{html.escape(ui['prepTitle'])}</h1>
    <p>{html.escape(ui['prepDesc'])}</p>
    <div class="header-meta">
      <span>{html.escape(ui['lastUpdatedPrefix'] + updated)}</span>
    </div>
  </header>

  <main class="sub-manage-box prep-box">
    <div id="prep-msg" class="sub-msg" role="status" aria-live="polite"></div>
    <p id="prep-loading" class="sub-desc">{html.escape(ui['subLoading'])}</p>
    <div id="prep-login-box" hidden>
      <p>{html.escape(ui['prepNotLoggedIn'])} {html.escape(ui['prepLoginPrompt'])}</p>
      <button type="button" class="btn-primary" id="sub-login-btn">{html.escape(ui['subLoginBtn'])}</button>
      <p class="sub-desc"><a href="{('/guides/example-journey/' if lang == 'en' else '/zh-tw/guides/example-journey/')}">{html.escape(ui['prepExampleJourney'])}</a></p>
    </div>
    <div id="prep-wrap" hidden>
      <div id="prep-empty-guide" class="prep-guide" hidden>
        <h2>{html.escape(ui['prepEmptyTitle'])}</h2>
        <p>{html.escape(ui['prepEmptyDesc'])}</p>
        <div class="prep-guide-actions">
          <a class="btn-primary" href="{home_href}">{html.escape(ui['prepBrowseSchools'])}</a>
          <a class="btn-secondary" href="{manage_href}">{html.escape(ui['manageLink'])}</a>
        </div>
      </div>
      <section id="prep-reports-section">
        <h2 class="prep-section-title">{html.escape(ui['reportsTitle'])}</h2>
        <p class="sub-desc">{html.escape(ui['reportsDesc'])}</p>
        <div id="prep-report-detail" hidden></div>
        <div id="prep-reports-list"></div>
      </section>
      <div id="prep-dashboard" hidden>
        <section>
          <h2 class="prep-section-title">{html.escape(ui['prepOverviewTitle'])}</h2>
          <div id="prep-overview" class="prep-overview"></div>
          <p id="prep-overview-note" class="prep-overview-note sub-desc" hidden></p>
        </section>
        <section>
          <h2 class="prep-section-title">{html.escape(ui['prepTimelineTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['prepTimelineDesc'])}</p>
          <div id="prep-timeline" class="prep-calendar"></div>
        </section>
        <section id="prep-common-section" hidden>
          <h2 class="prep-section-title">{html.escape(ui['prepCommonTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['prepCommonDesc'])}</p>
          <div id="prep-common"></div>
        </section>
        <section>
          <h2 class="prep-section-title">{html.escape(ui['prepSchoolsTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['prepSelectHint'])}</p>
          <div id="prep-sub-actions"></div>
          <div id="prep-school-table-wrap" class="prep-school-table-wrap"><div id="prep-cards"></div></div>
          <div id="prep-detail"></div>
        </section>
        <section id="prep-research-section">
          <h2 class="prep-section-title">{html.escape(ui['researchTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['researchDesc'])}</p>
          <p class="prep-research-privacy">{html.escape(ui['researchPrivacy'])}</p>
          <div class="prep-research-box">
            <label>{html.escape(ui['researchFileLabel'])}
              <input type="file" id="research-file" accept=".pdf,.txt,application/pdf,text/plain" />
            </label>
            <label>{html.escape(ui['researchResumeLabel'])}
              <textarea id="research-resume" rows="8" maxlength="5000" placeholder="{html.escape(ui['researchResumePlaceholder'])}" aria-label="{html.escape(ui['researchResumeLabel'])}"></textarea>
            </label>
            <p id="research-char-count" class="sub-desc"></p>
            <label>{html.escape(ui['researchSchoolLabel'])}
              <select id="research-school"><option value="">{html.escape(ui['researchSchoolCross'])}</option></select>
            </label>
            <label>{html.escape(ui['researchKeywordsLabel'])}
              <input type="text" id="research-keywords" maxlength="200" placeholder="{html.escape(ui['researchKeywordsPlaceholder'])}" aria-label="{html.escape(ui['researchKeywordsLabel'])}" />
            </label>
            <div class="prep-match-controls">
              <button type="button" class="btn-primary" id="research-btn">{html.escape(ui['researchBtn'])}</button>
            </div>
            <p id="research-msg" class="sub-msg" role="status" aria-live="polite"></p>
            <p id="research-login" class="sub-desc" hidden>{html.escape(ui['researchLogin'])}</p>
            <p id="research-remaining" class="sub-desc" hidden></p>
            <div id="research-results"></div>
            <p class="prep-disclaimer">{html.escape(ui['researchDisclaimer'])}</p>
          </div>
        </section>
        <section id="prep-examples-section">
          <h2 class="prep-section-title">{html.escape(ui['examplesTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['examplesDesc'])}</p>
          <p class="prep-research-privacy">{html.escape(ui['researchPrivacy'])}</p>
          <div class="prep-research-box">
            <label>{html.escape(ui['researchFileLabel'])}
              <input type="file" id="examples-file" accept=".pdf,.txt,application/pdf,text/plain" />
            </label>
            <label>{html.escape(ui['examplesResumeLabel'])}
              <textarea id="examples-resume" rows="8" maxlength="12000" placeholder="{html.escape(ui['researchResumePlaceholder'])}" aria-label="{html.escape(ui['examplesResumeLabel'])}"></textarea>
            </label>
            <p id="examples-char-count" class="sub-desc"></p>
            <label>{html.escape(ui['researchSchoolLabel'])}
              <select id="examples-school"><option value="">{html.escape(ui['researchSchoolCross'])}</option></select>
            </label>
            <label>{html.escape(ui['researchKeywordsLabel'])}
              <input type="text" id="examples-keywords" maxlength="200" placeholder="{html.escape(ui['researchKeywordsPlaceholder'])}" aria-label="{html.escape(ui['researchKeywordsLabel'])}" />
            </label>
            <div class="prep-match-controls">
              <button type="button" class="btn-primary" data-example-kind="self_intro">{html.escape(ui['examplesBtnSelfIntro'])}</button>
              <button type="button" class="btn-primary" data-example-kind="written_exam">{html.escape(ui['examplesBtnWrittenExam'])}</button>
              <button type="button" class="btn-primary" data-example-kind="motivation">{html.escape(ui['examplesBtnMotivation'])}</button>
              <button type="button" class="btn-primary" data-example-kind="research_plan">{html.escape(ui['examplesBtnResearchPlan'])}</button>
            </div>
            <p id="examples-msg" class="sub-msg" role="status" aria-live="polite"></p>
            <p id="examples-login" class="sub-desc" hidden>{html.escape(ui['examplesLogin'])}</p>
            <p id="examples-remaining" class="sub-desc" hidden></p>
            <div id="examples-results"></div>
            <p class="prep-disclaimer">{html.escape(ui['examplesDisclaimer'])}</p>
          </div>
        </section>
        <section id="prep-match-section">
          <h2 class="prep-section-title">{html.escape(ui['profMatchTitle'])}</h2>
          <p class="sub-desc">{html.escape(ui['profMatchDesc'])}</p>
          <div class="prep-match-box">
            <textarea id="prof-match-topic" rows="3" maxlength="500" placeholder="{html.escape(ui['profMatchPlaceholder'])}" aria-label="{html.escape(ui['profMatchTitle'])}"></textarea>
            <div class="prep-match-controls">
              <select id="prof-match-scope" aria-label="{html.escape(ui['profMatchTitle'])}">
                <option value="all">{html.escape(ui['profMatchScopeAll'])}</option>
                <option value="targets">{html.escape(ui['profMatchScopeTargets'])}</option>
              </select>
              <button type="button" class="btn-primary" id="prof-match-btn">{html.escape(ui['profMatchBtn'])}</button>
            </div>
            <p id="prof-match-msg" class="sub-msg" role="status" aria-live="polite"></p>
            <p id="prof-match-login" class="sub-desc" hidden>{html.escape(ui['profMatchLogin'])}</p>
            <p id="prof-match-remaining" class="sub-desc" hidden></p>
            <div id="prof-match-results"></div>
            <p class="prep-disclaimer">{html.escape(ui['profDisclaimer'])}</p>
          </div>
        </section>
        <section id="prep-topics-section">
          <h2 class="prep-section-title">{html.escape(ui['prepTopicsTitle'])}</h2>
          <div class="prep-filters">
            <label>{html.escape(ui['prepFilterSchool'])} <select id="prep-filter-school"></select></label>
            <label>{html.escape(ui['prepFilterYear'])} <select id="prep-filter-year"></select></label>
            <label>{html.escape(ui['prepFilterRound'])} <select id="prep-filter-round"></select></label>
          </div>
          <ul id="prep-topics" class="prep-topics"></ul>
        </section>
      </div>
    </div>
    {render_shipping_guide(lang)}
  </main>

  <footer class="disclaimer">
    {ui['footerHtml'](updated)}
  </footer>
</div>
{render_subscription_script(lang, ui, assets_hash)}
{render_prep_script(lang, ui)}
</body>
</html>
"""


def render_subscription_form_fields(lang: str, ui: dict[str, Any], schools: list[dict[str, Any]]) -> str:
    def opts(key: str) -> str:
        return "\n".join(
            f'          <option value="{html.escape(v)}">{html.escape(t)}</option>' for v, t in ui[key]
        )

    school_boxes = "\n".join(
        f'        <label><input type="checkbox" name="sub-school" value="{html.escape(str(s.get("id") or ""))}" /> {html.escape(get_field(s, "name", lang, ui["unknown"]))}</label>'
        for s in schools
    )
    return f"""<div class="sub-form-grid">
      <div class="control-group">
        <label for="sub-lang">{html.escape(ui['lblLang'])}</label>
        <select id="sub-lang">
{opts('langOpts')}
        </select>
      </div>
      <div class="control-group">
        <label for="sub-track">{html.escape(ui['lblTrack'])}</label>
        <select id="sub-track">
{opts('trackOpts')}
        </select>
      </div>
      <div class="control-group">
        <label for="sub-exam">{html.escape(ui['lblExam'])}</label>
        <select id="sub-exam">
{opts('examOpts')}
        </select>
      </div>
      <div class="control-group">
        <label for="sub-coe">{html.escape(ui['lblCoe'])}</label>
        <select id="sub-coe">
{opts('coeOpts')}
        </select>
      </div>
      <div class="control-group">
        <label for="sub-designated">{html.escape(ui['lblDesig'])}</label>
        <select id="sub-designated">
{opts('desigOpts')}
        </select>
      </div>
    </div>
    <fieldset class="sub-mode-row">
      <legend>{html.escape(ui['subLblMode'])}</legend>
      <label><input type="radio" name="sub-mode" id="sub-mode-filters" value="filters" checked /> {html.escape(ui['subModeFilters'])}</label>
      <label><input type="radio" name="sub-mode" id="sub-mode-schools" value="schools" /> {html.escape(ui['subModeSchools'])}</label>
    </fieldset>
    <div id="sub-school-wrap" style="display:none;">
      <p class="sub-desc">{html.escape(ui['subLblSchools'])}</p>
      <div class="sub-school-list">
{school_boxes}
      </div>
    </div>
    <div class="sub-events">
      <span class="sub-events-title">{html.escape(ui['subLblEvents'])}</span>
      <label><input type="checkbox" id="sub-ev-t30" checked /> {html.escape(ui['subEvT30'])}</label>
      <label><input type="checkbox" id="sub-ev-t7" checked /> {html.escape(ui['subEvT7'])}</label>
      <label><input type="checkbox" id="sub-ev-t1" checked /> {html.escape(ui['subEvT1'])}</label>
      <label><input type="checkbox" id="sub-ev-new" checked /> {html.escape(ui['subEvNew'])}</label>
      <label><input type="checkbox" id="sub-ev-changed" checked /> {html.escape(ui['subEvChanged'])}</label>
      <label><input type="checkbox" id="sub-ev-open-t3" checked /> {html.escape(ui['subEvOpenT3'])}</label>
      <label><input type="checkbox" id="sub-ev-events" checked /> {html.escape(ui['subEvEvents'])}</label>
      <label><input type="checkbox" id="sub-ev-scholarships" checked /> {html.escape(ui['subEvScholarships'])}</label>
    </div>"""


def render_subscription_script(lang: str, ui: dict[str, Any], assets_hash: str) -> str:
    # Issue #31：訂閱腳本本體為共用靜態檔 assets/js/subscription.js；逐頁參數
    # （語系、文案）以內聯 window.MBA_SUB_CONFIG 傳入，須先於本檔載入。
    strings = {
        "saving": ui["subSaving"],
        "saved": ui["subSaved"],
        "subscribeBtn": ui["subscribeBtn"],
        "subscribeBtnLogin": ui["subscribeBtnLogin"],
        "error": ui["subError"],
        "loginFailed": ui["subLoginFailed"],
        "unsubConfirm": ui["subUnsubConfirm"],
        "signedInAs": ui["subSignedInAs"],
        "statusPrefix": ui["subStatusPrefix"],
        "statusActive": ui["subStatusActive"],
        "statusPaused": ui["subStatusPaused"],
        "statusUnsub": ui["subStatusUnsub"],
        "modalDesc": ui["subModalDesc"],
        "modalDescExisting": ui["subModalDescExisting"],
        "pickSchool": ui["subPickSchool"],
    }
    config = {
        "apiBase": API_BASE,
        "lang": lang,
        "strings": strings,
        "pendingKey": PENDING_SUB_KEY,
    }
    return (
        "<script>\nwindow.MBA_SUB_CONFIG = "
        + json.dumps(config, ensure_ascii=False)
        + ";\n</script>\n"
        f'<script src="/assets/js/subscription.js?v={assets_hash}"></script>'
    )


def render_subscription_modal(lang: str, ui: dict[str, Any], schools: list[dict[str, Any]]) -> str:
    manage_href = "/manage/" if lang == "en" else "/zh-tw/manage/"
    fields = render_subscription_form_fields(lang, ui, schools)
    return f"""<div id="sub-modal" class="sub-modal" hidden>
  <div class="sub-modal-card" role="dialog" aria-modal="true" aria-labelledby="sub-modal-title">
    <h2 id="sub-modal-title">{html.escape(ui['subModalTitle'])}</h2>
    <p id="sub-account" class="sub-account" hidden></p>
    <p id="sub-desc" class="sub-desc">{html.escape(ui['subModalDesc'])}</p>
    <form id="sub-form">
{fields}
    </form>
    <div id="sub-msg" class="sub-msg" role="status" aria-live="polite"></div>
    <div class="sub-actions">
      <button type="button" class="btn-sub-primary" id="sub-save-btn">{html.escape(ui['subSave'])}</button>
      <button type="button" id="sub-pause-btn" hidden>{html.escape(ui['subPause'])}</button>
      <button type="button" id="sub-resume-btn" hidden>{html.escape(ui['subResume'])}</button>
      <button type="button" class="btn-sub-danger" id="sub-unsub-btn" hidden>{html.escape(ui['subUnsub'])}</button>
      <button type="button" id="sub-close-btn">{html.escape(ui['subClose'])}</button>
    </div>
    <p class="sub-note">{html.escape(ui['subNote'])} <a href="{manage_href}">{html.escape(ui['manageLink'])}</a></p>
  </div>
</div>"""


def render_manage_page(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    updated: str,
) -> str:
    """Issue #19 Phase 4：雙語訂閱管理頁。noindex、且不列入 sitemap.xml。"""
    ui = I18N_UI[lang]
    schools = schools_doc.get("schools", [])
    manage_path = "/manage/" if lang == "en" else "/zh-tw/manage/"
    en_path = "/manage/"
    zh_path = "/zh-tw/manage/"
    fields = render_subscription_form_fields(lang, ui, schools)
    return f"""<!DOCTYPE html>
<html lang="{ui['htmlLang']}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(ui['subManageTitle'])} | Japan MBA DB</title>
<meta name="description" content="{html.escape(ui['subManageDesc'])}" />
<meta name="robots" content="noindex, nofollow" />
<link rel="canonical" href="{BASE_URL}{manage_path}" />
<link rel="alternate" hreflang="en" href="{BASE_URL}{en_path}" />
<link rel="alternate" hreflang="zh-TW" href="{BASE_URL}{zh_path}" />
<link rel="alternate" hreflang="x-default" href="{BASE_URL}{en_path}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{html.escape(ui['subManageTitle'])} | Japan MBA DB" />
<meta property="og:description" content="{html.escape(ui['subManageDesc'])}" />
<meta property="og:url" content="{BASE_URL}{manage_path}" />
<script async src="https://www.googletagmanager.com/gtag/js?id=G-4CQC6TWRVX"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-4CQC6TWRVX');
</script>
<link rel="stylesheet" href="/assets/css/main.css?v={assets_hash}" />
</head>
<body>
{render_topbar(lang, "manage", en_path, zh_path)}
<div class="container">
  <header>
    <h1>{html.escape(ui['subManageTitle'])}</h1>
    <p>{html.escape(ui['subManageDesc'])}</p>
    <div class="header-meta">
      <span>{html.escape(ui['lastUpdatedPrefix'] + updated)}</span>
    </div>
  </header>

  <main class="sub-manage-box">
    <!-- #sub-msg 刻意放在 #sub-manage-wrap 外面：未登入者點信件退訂連結
         /manage/?unsubscribe=confirm&token=... 時 wrap 是隱藏的，訊息必須仍可見。 -->
    <div id="sub-msg" class="sub-msg" role="status" aria-live="polite"></div>
    <p id="sub-loading" class="sub-desc">{html.escape(ui['subLoading'])}</p>
    <div id="sub-login-box" hidden>
      <p>{html.escape(ui['subNotLoggedIn'])}</p>
      <button type="button" class="btn-primary" id="sub-login-btn">{html.escape(ui['subLoginBtn'])}</button>
    </div>
    <div id="sub-manage-wrap" hidden>
      <p id="sub-account" class="sub-account" hidden></p>
      <p id="sub-status-line" class="sub-account" hidden></p>
      <p id="sub-no-sub" class="sub-desc" hidden>{html.escape(ui['subNoSub'])}</p>
      <p id="sub-desc" class="sub-desc">{html.escape(ui['subManageDesc'])}</p>
      <form id="sub-form">
{fields}
      </form>
      <div class="sub-actions">
        <button type="button" class="btn-sub-primary" id="sub-save-btn">{html.escape(ui['subSave'])}</button>
        <button type="button" id="sub-pause-btn" hidden>{html.escape(ui['subPause'])}</button>
        <button type="button" id="sub-resume-btn" hidden>{html.escape(ui['subResume'])}</button>
        <button type="button" class="btn-sub-danger" id="sub-unsub-btn" hidden>{html.escape(ui['subUnsub'])}</button>
        <button type="button" id="sub-logout-btn">{html.escape(ui['subLogoutBtn'])}</button>
      </div>
      <p class="sub-note">{html.escape(ui['subNote'])}</p>
    </div>
  </main>

  <footer class="disclaimer">
    {ui['footerHtml'](updated)}
  </footer>
</div>
{render_subscription_script(lang, ui, assets_hash)}
</body>
</html>
"""


def render_highlight_bar(lang: str, updates_doc: dict[str, Any] | None) -> str:
    """Issue #49：首頁 1 行新功能公告條（Hero 下方，一次只顯示 1 條焦點）。

    內容來自 data/updates.json 的 highlight；enabled 非 true、檔案缺失或
    文字為空時回傳空字串（零破壞性）。href 僅允許站內相對路徑。
    """
    if not isinstance(updates_doc, dict):
        return ""
    highlight = updates_doc.get("highlight")
    if not isinstance(highlight, dict) or highlight.get("enabled") is not True:
        return ""
    is_en = lang == "en"
    text = str((highlight.get("textEn") if is_en else highlight.get("text")) or "").strip()
    if not text:
        return ""
    badge = str(highlight.get("badge") or "NEW").strip() or "NEW"
    cta_label = str((highlight.get("ctaLabelEn") if is_en else highlight.get("ctaLabel")) or "").strip()
    cta_href = safe_relative_href(highlight.get("hrefEn") if is_en else highlight.get("hrefZh"))
    cta_html = ""
    if cta_href and cta_label:
        cta_html = f'<a class="highlight-cta" href="{html.escape(cta_href)}">{html.escape(cta_label)} →</a>'
    more_href = "/updates/" if is_en else "/zh-tw/updates/"
    more_label = "View updates" if is_en else "查看更新紀錄"
    return (
        '<div class="highlight-bar" role="note">'
        f'<span class="highlight-badge">{html.escape(badge)}</span>'
        f'<span class="highlight-text">{html.escape(text)}</span>'
        f"{cta_html}"
        f'<a class="highlight-more" href="{more_href}">{html.escape(more_label)}</a>'
        "</div>\n"
    )



def render_home_insights(lang: str, schools: list[dict[str, Any]], insights_doc: dict[str, Any] | None) -> str:
    """Issue #146：首頁學校特色精選卡（A 桌面 3 欄＋C 手機單欄），build 期靜態渲染。
    資料重用 data/school_insights.json；無 insights／無特色摘要的學校不顯示，不杜撰。
    Issue #151：覆蓋擴至 21 校後首頁精選上限 9 張（資料順序前 9 校），其餘學校由專頁區塊呈現。"""
    if not insights_doc:
        return ""
    is_en = lang == "en"
    by_id = {s.get("id"): s for s in schools}
    cards = []
    for entry in (insights_doc.get("schools") or [])[:9]:
        sid = entry.get("schoolId")
        school = by_id.get(sid)
        if not sid or not school:
            continue
        feats = ((entry.get("schoolFeatures") or {}).get("en" if is_en else "zh")) or []
        summary = str(feats[0]).strip() if feats else ""
        if not summary:
            continue
        name = get_field(school, "name", lang, sid)
        badges = " ".join(
            f'<span class="badge b-gray">{html.escape(REASON_LABELS[r][0 if is_en else 1])}</span>'
            for r in (entry.get("choiceReasons") or []) if r in REASON_LABELS)
        article_count = len([a for a in (entry.get("referenceArticles") or [])
                             if str(a.get("url") or "").startswith(("http://", "https://"))])
        href = f"{'/programs/' if is_en else '/zh-tw/programs/'}{sid}/#school-insights"
        meta = (f"{article_count} reference articles" if is_en else f"參考文章 {article_count} 篇") if article_count else ""
        cta = "School highlights →" if is_en else "看學校特色 →"
        cards.append(
            f'<a class="home-insight-card" href="{html.escape(href)}">'
            f'<strong>{html.escape(name)}</strong>'
            f'<span class="home-insight-summary">{html.escape(summary)}</span>'
            + (f'<span class="home-insight-badges">{badges}</span>' if badges else "")
            + f'<span class="home-insight-meta">{html.escape(meta)}{" · " if meta else ""}{cta}</span></a>')
    if not cards:
        return ""
    title = "School Highlights: Why Students Choose These Programs" if is_en else "學校特色精選：為什麼選這所"
    total = len(insights_doc.get("schools") or [])
    intro = (f"Featured 9 of {total} school-insight pages, with student stories and reference articles on each program page. "
             f'<a href="/programs/">Browse all programs</a> for the rest.'
             if is_en else f"精選 9 校（共 {total} 校學校特色頁），點卡片看完整特色、選擇理由與參考文章；"
             f'其餘學校請由<a href="/zh-tw/programs/">選校頁查看全部學校</a>點入專頁。')
    return (f'<section class="home-insights" id="home-insights"><h2>{title}</h2><p>{intro}</p>'
            f'<div class="home-insights-grid">{"".join(cards)}</div></section>\n')



def render_home_journey(lang: str) -> str:
    """Issue #164（Roy 挑 B 範例旅程型）：首頁 hero 後的範例旅程區。

    5 步流程＋4 個範例人物卡（A 工程師轉 PM／B 金融業國際化／C 服務業創業接班／D 軟體 PM 做 AI 事業，每卡一張無文字 JPG 插圖，
    與 /guides/example-journey/ 同一組虛構人物，卡片直連對應分頁）
    ＋功能入口卡，最後 CTA 引導進入獨立選校頁（/programs/）。
    人物為虛構示範、契合度定性非分數；不硬編碼學校數字。
    樣式重用 home-insights 卡片（#146），不新增 CSS、避免 assets hash 全站 churn。
    """
    is_en = lang == "en"
    base = "" if is_en else "/zh-tw"
    if is_en:
        title = "From a sample resume to a 3-school shortlist"
        intro = ("See four featured fictional applicants here, then open the case page for all eight backgrounds, "
                 "then run the same steps with your own background.")
        steps = ["1 Sample resume", "2 Filter COE / language / budget",
                 "3 Compare 3 schools", "4 Professor & course matching",
                 "5 Mock interview + alerts"]
        cards = [
            (f"{base}/guides/example-journey/#persona-a",
             "Example A · Semiconductor engineer to PM",
             "32, seven years in equipment engineering, JLPT N2 in progress. "
             "Compares an MOT route, a national-university MBA and an English-taught MBA "
             "on COE, tuition and language bar.",
             "See Persona A's journey \u2192",
             "/assets/img/persona-a.jpg", "Illustration of a semiconductor engineer in a cleanroom"),
            (f"{base}/guides/example-journey/#persona-b",
             "Example B · Corporate banking RM going global",
             "28, five years in corporate banking, fluent English, JLPT N3 in progress. "
             "Weighs an English-taught MBA against Japanese-taught name schools.",
             "See Persona B's journey \u2192",
             "/assets/img/persona-b.jpg", "Illustration of a banking relationship manager meeting clients in Tokyo"),
            (f"{base}/guides/example-journey/#persona-c",
             "Example C · Family inn successor & guesthouse founder",
             "35, second-generation hot-spring inn operator with her own guesthouse brand, JLPT N2. "
             "Looks for evening/weekend and regional-management routes that fit running the family business.",
             "See Persona C's journey \u2192",
             "/assets/img/persona-c.jpg", "Illustration of a ryokan inn successor welcoming guests"),
            (f"{base}/guides/example-journey/#persona-d",
             "Example D · Software PM building an AI business",
             "30, six years as a software product manager, fluent English, JLPT N4 in progress. "
             "Compares English-taught MBAs in Tokyo for AI product and business-development roles.",
             "See Persona D's journey \u2192",
             "/assets/img/persona-d.jpg", "Illustration of a product manager leading an AI workshop"),
        ]
        feat_title = "Everything else on this site"
        feat_text = ("Compare programs, track deadlines, prepare documents, "
                     "match professors and check scholarships and info sessions.")
        feat_links = [(f"{base}/programs/", "Compare schools"), (f"{base}/prep/", "Prep workspace"),
                      (f"{base}/scholarships/", "Scholarships"),
                      (f"{base}/guides/admission-events/", "Info sessions")]
        note = ("Personas are fictional examples with no real user data; "
                "fit notes are qualitative, not match scores.")
        cta = "Start my school search \u2192"
        cta_title = "Now run it with your own background"
        cta_sub = "Filter 44 programs by COE, language, tuition and schedule, then build your 3-school shortlist."
    else:
        title = "貼上履歷，走到三校清單"
        intro = "首頁先看 4 個精選案例，點進案例頁看全部 8 個背景（含 40 歲以上人物），再換你自己做一次。"
        steps = ["1 範例履歷", "2 篩 COE／語言／預算", "3 三校對照",
                 "4 教授課程配對", "5 模擬口試＋提醒"]
        cards = [
            (f"{base}/guides/example-journey/#persona-a",
             "範例 A｜半導體工程師轉 PM",
             "32 歲、7 年設備工程經驗、日文 N2 學習中。對照 MOT、國立 MBA 與全英語 MBA "
             "三條路線的 COE、學費與語言門檻。",
             "看人物 A 的完整旅程 \u2192",
             "/assets/img/persona-a.jpg", "半導體工程師在無塵室的插圖"),
            (f"{base}/guides/example-journey/#persona-b",
             "範例 B｜銀行企金 RM 國際化",
             "28 歲、5 年企業金融經驗、英文流利、日文 N3 學習中。"
             "比較全英語 MBA 與日語名校兩條路怎麼取捨。",
             "看人物 B 的完整旅程 \u2192",
             "/assets/img/persona-b.jpg", "銀行企金 RM 與客戶開會的插圖"),
            (f"{base}/guides/example-journey/#persona-c",
             "範例 C｜家族旅館二代＋民宿創業者",
             "35 歲、家族溫泉旅館二代兼民宿品牌創辦人、日文 N2。找邊工作邊讀的夜間週末與地域管理路線，"
             "把家業與地方觀光一起升級。",
             "看人物 C 的完整旅程 \u2192",
             "/assets/img/persona-c.jpg", "溫泉旅館二代迎接客人的插圖"),
            (f"{base}/guides/example-journey/#persona-d",
             "範例 D｜軟體產品經理做 AI 事業",
             "30 歲、6 年軟體產品經理、英文流利、日文 N4 學習中。比較東京全英語 MBA，"
             "為 AI 產品與事業開發職涯鋪路。",
             "看人物 D 的完整旅程 \u2192",
             "/assets/img/persona-d.jpg", "產品經理主持 AI 工作坊的插圖"),
        ]
        feat_title = "網站其他功能"
        feat_text = "選校比較、截止提醒、申請工作台、教授配對、獎學金與說明會，一站完成。"
        feat_links = [(f"{base}/programs/", "選校比較"), (f"{base}/prep/", "準備工作台"),
                      (f"{base}/scholarships/", "獎學金"),
                      (f"{base}/guides/admission-events/", "說明會")]
        note = "人物皆為虛構示範，不含真實使用者資料；契合度為定性說明，不是配對分數。"
        cta = "開始我的選校 \u2192"
        cta_title = "換你開始選校"
        cta_sub = "用 COE、語言、學費與上課時段篩選 44 個課程，走到你的三校清單。"
    steps_html = " ".join(
        f'<span class="badge b-gray">{html.escape(s)}</span>' for s in steps)
    cards_html = "".join(
        f'<a class="home-insight-card home-journey-card" href="{html.escape(href)}">'
        f'<img src="{html.escape(img)}" alt="{html.escape(alt)}" loading="lazy" '
        'style="width:100%;height:150px;object-fit:cover;border-radius:10px">'
        f"<strong>{html.escape(name)}</strong>"
        f'<span class="home-insight-summary">{html.escape(text)}</span>'
        f'<span class="home-insight-meta">{html.escape(meta)}</span></a>'
        for href, name, text, meta, img, alt in cards)
    feat_links_html = " · ".join(
        f'<a href="{html.escape(href)}">{html.escape(label)}</a>'
        for href, label in feat_links)
    return (
        '<section class="home-insights home-journey" id="home-journey">'
        f"<h2>{html.escape(title)}</h2><p>{html.escape(intro)}</p>"
        f'<p class="home-journey-steps">{steps_html}</p>'
        '<div class="home-insights-grid" '
        'style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">'
        f'{cards_html}</div>'
        f'<p style="margin-top:14px"><a href="{base}/guides/example-journey/" style="font-weight:800">'
        f'{"See all 8 background cases (including applicants in their 40s) \u2192" if is_en else "看全部 8 個背景案例（含 40 歲以上人物）\u2192"}</a></p>'
        '<div class="home-insight-card" style="margin-top:12px">'
        f"<strong>{html.escape(feat_title)}</strong>"
        f'<span class="home-insight-summary">{html.escape(feat_text)}</span>'
        f'<span class="home-insight-meta">{feat_links_html}</span></div>'
        f"<p>{html.escape(note)}</p>"
        '<div class="home-journey-cta" style="margin-top:20px;padding:28px;border-radius:16px;'
        'background:linear-gradient(135deg,#0b2a6b,#155eef);color:#fff;text-align:center">'
        f'<div style="font-size:1.5rem;font-weight:800;margin-bottom:8px">{html.escape(cta_title)}</div>'
        f'<p style="margin:0 auto 20px;max-width:640px;color:#dbeafe">{html.escape(cta_sub)}</p>'
        f'<a href="{base}/programs/" style="display:inline-block;padding:16px 40px;border-radius:999px;'
        'background:#fff;color:#0b2a6b;font-size:1.125rem;font-weight:800;text-decoration:none;'
        f'box-shadow:0 8px 24px rgba(0,0,0,.25)">{html.escape(cta)}</a></div>'
        "</section>\n"
    )


def render_page(
    lang: str,
    schools_doc: dict[str, Any],
    excluded_doc: dict[str, Any] | None,
    schools_hash: str,
    assets_hash: str,
    today: date,
    updates_doc: dict[str, Any] | None = None,
    interaction_by_id: dict[str, dict[str, Any]] | None = None,
    living_doc: dict[str, Any] | None = None,
    insights_doc: dict[str, Any] | None = None,
    page: str = "home",
) -> str:
    ui = I18N_UI[lang]
    is_programs = page == "programs"
    prefix = "" if lang == "en" else "/zh-tw"
    canonical = f"{BASE_URL}{prefix}/programs/" if is_programs else ui["canonical"]
    page_title = ("Compare Japan MBA & MOT Programs | COE, Tuition & Admissions" if lang == "en" else "選校比較｜日本 MBA／MOT 學校 COE、學費與入學條件") if is_programs else ui["title"]
    schools = schools_doc.get("schools", [])
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    period = (
        schools_doc.get("referencePeriodEn") or schools_doc.get("referencePeriod") or ""
        if lang == "en"
        else (schools_doc.get("referencePeriod") or "")
    )
    open_noexam = sum(
        1 for s in schools if s.get("status") in ("open_spring", "open_fall") and s.get("exam") == "no"
    )
    desig_count = sum(1 for s in schools if s.get("designated") == "yes")
    coe_confirmed = sum(1 for s in schools if s.get("coe") == "confirmed")

    # Issue #173：完整排除清單拆到獨立頁，原處僅簡短提醒＋連結。
    _excl_href = f"{prefix}/guides/excluded-programs/"
    if lang == "en":
        excl_html = (f'Some commonly asked-about programs are not included because they do not sponsor a '
                     f'Japanese Student Visa (COE). <a href="{_excl_href}">See the excluded programs list →</a>')
    else:
        excl_html = (f'部分常見課程因不核發日本留學簽證（COE）未收錄於本表。'
                     f'<a href="{_excl_href}">查看未收錄排除課程清單 →</a>')

    rows_html = "\n".join(render_school_row(s, lang, ui, today, (interaction_by_id or {}).get(s.get("id")), living_doc) for s in schools)

    legacy_redirect = ""
    if lang == "en":
        legacy_redirect = """<script>
(function () {
  var p = new URLSearchParams(window.location.search);
  var l = (p.get("lang") || "").trim();
  if (l === "zh-Hant" || l === "zh-TW" || l === "zh") {
    p.delete("lang");
    var q = p.toString();
    window.location.replace("__ZH_REDIRECT__" + (q ? "?" + q : ""));
  }
})();
</script>
"""

    legacy_redirect = legacy_redirect.replace("__ZH_REDIRECT__", "/zh-tw/programs/" if is_programs else "/zh-tw/")
    manage_href = "/manage/" if lang == "en" else "/zh-tw/manage/"
    # Hero Pill Badge 只取追蹤年度（去掉「（動態更新）」等括號附註）。
    period_short = period.split("（")[0].split("(")[0].strip()

    page_html = f"""<!DOCTYPE html>
<html lang="{ui['htmlLang']}" data-schools-hash="{schools_hash}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(ui['description'])}" />
<link rel="canonical" href="{canonical}" />
<link rel="alternate" hreflang="en" href="{BASE_URL}{"/programs/" if is_programs else "/"}" />
<link rel="alternate" hreflang="zh-TW" href="{BASE_URL}/zh-tw{"/programs/" if is_programs else "/"}" />
<link rel="alternate" hreflang="x-default" href="{BASE_URL}{"/programs/" if is_programs else "/"}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{html.escape(page_title)}" />
<meta property="og:description" content="{html.escape(ui['description'])}" />
<meta property="og:url" content="{canonical}" />
<meta name="twitter:card" content="summary" />
<meta name="twitter:title" content="{html.escape(page_title)}" />
<meta name="twitter:description" content="{html.escape(ui['description'])}" />
{legacy_redirect}<script async src="https://www.googletagmanager.com/gtag/js?id=G-4CQC6TWRVX"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', 'G-4CQC6TWRVX');
</script>
<link rel="stylesheet" href="/assets/css/main.css?v={assets_hash}" />
</head>
<body>
{render_topbar(lang, "home" if is_programs else "", "/programs/" if is_programs else "/", "/zh-tw/programs/" if is_programs else "/zh-tw/")}
<div class="container">
  <header class="hero">
    <div class="hero-badge">{html.escape(period_short)} · {html.escape(ui['heroBadgeUpdated'])} {html.escape(updated)}</div>
    <h1>{html.escape(ui['h1'])}</h1>
    <p>{html.escape(ui['desc'].format(total=len(schools), coe_confirmed=coe_confirmed))}</p>
    <div class="hero-cta">
      <a class="btn-primary hero-cta-main" href="{"#filters" if is_programs else prefix + "/programs/"}">{html.escape(ui['heroCtaMain'])}</a>
      <button type="button" class="btn-secondary hero-cta-sub" id="hero-signin-btn">{html.escape(ui['heroSubscribe'])}</button>
      <a class="btn-secondary hero-cta-sub" id="hero-manage-cta" href="{manage_href}" hidden>{html.escape(ui['headerMySub'])}</a>
      <a class="btn-secondary hero-cta-sub" href="{('/guides/example-journey/' if lang == 'en' else '/zh-tw/guides/example-journey/')}">{html.escape(ui['exampleJourneyCta'])}</a>
    </div>
    <div class="trust-strip">{html.escape(ui['trustBar'].format(total=len(schools), coe_confirmed=coe_confirmed, open_noexam=open_noexam, desig=desig_count))}</div>
  </header>
{render_highlight_bar(lang, updates_doc)}{render_home_journey(lang)}  <details class="hsp-accordion">
    <summary><span>{html.escape(ui['hspSummary'])}</span><span class="hsp-arrow" aria-hidden="true">▸</span></summary>
    <div class="hsp-content">{ui['hspBoxHtml']}</div>
  </details>

  <div class="controls" id="filters">
    <div class="control-group">
      <label for="search">{html.escape(ui['lblSearch'])}</label>
      <input type="text" id="search" placeholder="{html.escape(ui['searchPlaceholder'])}" />
    </div>
    <div class="control-group">
      <label for="lang">{html.escape(ui['lblLang'])}</label>
      <select id="lang">
{render_options(ui['langOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="status">{html.escape(ui['lblStatus'])}</label>
      <select id="status">
{render_options(ui['statusOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="track">{html.escape(ui['lblTrack'])}</label>
      <select id="track">
{render_options(ui['trackOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="exam">{html.escape(ui['lblExam'])}</label>
      <select id="exam">
{render_options(ui['examOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="designated">{html.escape(ui['lblDesig'])}</label>
      <select id="designated">
{render_options(ui['desigOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="coe">{html.escape(ui['lblCoe'])}</label>
      <select id="coe">
{render_options(ui['coeOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="interaction">{html.escape(ui['lblInteraction'])}</label>
      <select id="interaction">
{render_options(ui['interactionOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="schedule">{html.escape(ui['lblSchedule'])}</label>
      <select id="schedule">
{render_options(ui['scheduleOpts'])}
      </select>
    </div>
    <div class="control-group">
      <label for="sort">{html.escape(ui['lblSort'])}</label>
      <select id="sort">
{render_options(ui['sortOpts'])}
      </select>
    </div>
  </div>

  <div class="action-bar">
    <div class="action-bar-left">
      <span id="resultCount">{html.escape(ui['resultCount'](len(schools)))}</span>
      <button type="button" class="btn-ghost" id="resetBtn">{html.escape(ui['resetBtn'])}</button>
{render_columns_popover(ui)}
    </div>
    <div class="action-bar-right">
      <button type="button" class="btn-primary" id="subscribe-btn">{html.escape(ui['subscribeBtnLogin'])}</button>
      <a class="sub-manage-link" id="home-manage-link" href="{manage_href}" hidden>{html.escape(ui['manageLink'])}</a>
    </div>
    <span id="sub-btn-msg" class="sub-msg" role="status"></span>
  </div>

  <div class="table-wrap">
    <table class="home-table" id="homeTable">
      <thead>
        <tr>
          <th data-col="school" style="width:15%;">{html.escape(ui['thSchool'])}</th>
          <th data-col="deadline" style="width:12%;">{html.escape(ui['thDeadline'])}</th>
          <th data-col="schedule" style="width:10%;">{html.escape(ui['thSchedule'])}</th>
          <th data-col="exam" style="width:12%;">{html.escape(ui['thExam'])}</th>
          <th data-col="coe" style="width:11%;">{html.escape(ui['thCoe'])}</th>
          <th data-col="tuition" style="width:9%;"><button type="button" class="th-sort" data-sort-col="tuition" aria-label="{html.escape(ui['sortByLabel'](ui['dlTuition']))}">{html.escape(ui['thTuition'])} <span class="sort-indicator" aria-hidden="true">↕</span></button></th>
          <th data-col="living" style="width:9%;"><button type="button" class="th-sort" data-sort-col="living" aria-label="{html.escape(ui['sortByLabel'](ui['dlLiving']))}">{html.escape(ui['thLiving'])} <span class="sort-indicator" aria-hidden="true">↕</span></button></th>
          <th data-col="total" style="width:8%;"><button type="button" class="th-sort" data-sort-col="total" aria-label="{html.escape(ui['sortByLabel'](ui['dlTotal']))}">{html.escape(ui['thTotal'])} <span class="sort-indicator" aria-hidden="true">↕</span></button></th>
          <th data-col="hsp" style="width:8%;">{ui['thHsp']}</th>
          <th data-col="focus" style="width:6%;">{html.escape(ui['thFocus'])}</th>
        </tr>
      </thead>
      <tbody id="tableBody">
{rows_html}
      </tbody>
    </table>
    <div id="emptyState" class="empty-state" style="display:none;">{html.escape(ui['emptyState'])}</div>
  </div>

  <p class="coe-note">{html.escape(ui['coeNotice'])}</p>
{render_living_note(lang, ui, living_doc)}
{render_home_insights(lang, schools, insights_doc)}
  <section class="home-register" id="home-register">
    <h2>{html.escape(ui['regTitle'])}</h2>
    <p>{html.escape(ui['regDesc'])}</p>
    <button type="button" class="btn-primary" id="register-signin-btn">{html.escape(ui['subLoginBtn'])}</button>
    <p class="home-register-note">{html.escape(ui['regNote'])}</p>
  </section>

  <div class="exclude-note">
    <h2>{html.escape(ui['excludeTitle'])}</h2>
    <p>{excl_html}</p>
  </div>

  <footer class="disclaimer">
    {ui['footerHtml'](updated)}
  </footer>
</div>
<script src="/assets/js/main.js?v={assets_hash}" defer></script>
{render_subscription_modal(lang, ui, schools)}
{render_subscription_script(lang, ui, assets_hash)}
</body>
</html>
"""
    # Issue #167：首頁只留引導（hero＋範例旅程＋精選），選校篩選/表格拆到 /programs/ 獨立頁。
    if is_programs:
        page_html = re.sub(r'<section class="home-insights home-journey".*?</section>\n', '', page_html, flags=re.S)
    else:
        page_html = re.sub(r'  <details class="hsp-accordion">.*?(?=<section class="home-insights" id="home-insights">|<section class="home-register")', '', page_html, flags=re.S)
        page_html = re.sub(r'<script src="/assets/js/main\.js[^>]*></script>\n', '', page_html)
    return page_html


_YMD_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _latest_update_date(updates_doc: dict[str, Any] | None, fallback: str) -> str:
    """取 updates.json 最新一筆合法 YYYY-MM-DD entry 日期；無合法日期時退回 fallback。"""
    if isinstance(updates_doc, dict) and isinstance(updates_doc.get("entries"), list):
        entry_dates = [
            str(e.get("date")).strip() for e in updates_doc["entries"]
            if isinstance(e, dict) and isinstance(e.get("date"), str) and _YMD_RE.match(e["date"].strip())
        ]
        if entry_dates:
            return max(entry_dates)
    return fallback


def build_sitemap(
    schools_doc: dict[str, Any],
    program_entries: list[tuple[str, str]],
    updates_doc: dict[str, Any] | None = None,
) -> str:
    lastmod = schools_doc.get("lastUpdated") or ""
    updates_lastmod = _latest_update_date(updates_doc, lastmod)
    base_urls = [
        (f"{BASE_URL}/", lastmod),
        (f"{BASE_URL}/zh-tw/", lastmod),
        (f"{BASE_URL}/programs/", lastmod),
        (f"{BASE_URL}/zh-tw/programs/", lastmod),
        (f"{BASE_URL}/guides/excluded-programs/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/excluded-programs/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-student-visa-coe/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-student-visa-coe/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-no-written-exam/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-no-written-exam/", lastmod),
        (f"{BASE_URL}/about/", lastmod),
        (f"{BASE_URL}/zh-tw/about/", lastmod),
        (f"{BASE_URL}/tools/hsp-calculator/", lastmod),
        (f"{BASE_URL}/zh-tw/tools/hsp-calculator/", lastmod),
        (f"{BASE_URL}/updates/", updates_lastmod),
        (f"{BASE_URL}/zh-tw/updates/", updates_lastmod),
        (f"{BASE_URL}/pro/", lastmod),
        (f"{BASE_URL}/zh-tw/pro/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-application-timeline/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-application-timeline/", lastmod),
        (f"{BASE_URL}/guides/english-mba-japan/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/english-mba-japan/", lastmod),
        (f"{BASE_URL}/guides/tuition-ranking/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/tuition-ranking/", lastmod),
        (f"{BASE_URL}/guides/coe-student-visa/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/coe-student-visa/", lastmod),
        (f"{BASE_URL}/guides/mot-vs-mba-japan/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/mot-vs-mba-japan/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-hsp-points/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-hsp-points/", lastmod),
        (f"{BASE_URL}/guides/tokyo-mba-japan/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/tokyo-mba-japan/", lastmod),
        (f"{BASE_URL}/guides/example-journey/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/example-journey/", lastmod),
        (f"{BASE_URL}/guides/admission-events/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/admission-events/", lastmod),
        (f"{BASE_URL}/scholarships/", lastmod),
        (f"{BASE_URL}/zh-tw/scholarships/", lastmod),
    ] + program_entries
    entries = "\n".join(
        f"  <url>\n    <loc>{u}</loc>" + (f"\n    <lastmod>{html.escape(lm)}</lastmod>" if lm else "") + "\n  </url>"
        for u, lm in base_urls
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n"
        "</urlset>\n"
    )


def main() -> None:
    schools_raw = SCHOOLS_PATH.read_bytes()
    schools_doc = json.loads(schools_raw.decode("utf-8"))
    # Issue #145：生活成本資料（缺檔安全降級為未確認）；納入 hash 讓前端 fetch 換版。
    living_path = DATA_DIR / "living_costs.json"
    living_raw = living_path.read_bytes() if living_path.exists() else b""
    living_doc = json.loads(living_raw.decode("utf-8")) if living_raw else None
    schools_hash = hashlib.sha256(schools_raw + living_raw).hexdigest()[:8]

    css_bytes = (ROOT / "assets" / "css" / "main.css").read_bytes()
    js_bytes = (ROOT / "assets" / "js" / "main.js").read_bytes()
    sub_js_bytes = (ROOT / "assets" / "js" / "subscription.js").read_bytes()
    assets_hash = hashlib.sha256(css_bytes + js_bytes + sub_js_bytes).hexdigest()[:8]
    hsp_js_hash = hashlib.sha256((ROOT / "assets" / "js" / "hsp-calculator.js").read_bytes()).hexdigest()[:8]

    excluded_doc = None
    if EXCLUDED_PATH.exists():
        excluded_doc = json.loads(EXCLUDED_PATH.read_text(encoding="utf-8"))

    # Issue #49：updates.json 缺失時公告條不渲染、/updates/ 以空狀態生成。
    updates_doc = None
    if UPDATES_PATH.exists():
        updates_doc = json.loads(UPDATES_PATH.read_text(encoding="utf-8"))

    # 使用 schools.json 的 lastUpdated 作為 build 日期基準，確保同資料重跑 SSG 結果完全穩定
    updated_str = schools_doc.get("lastUpdated") or "2026-11-29"
    try:
        y, m, d = [int(x) for x in updated_str.split("-")]
        baseline_date = date(y, m, d)
    except Exception:
        baseline_date = datetime.now().date()

    # Issue #113：課堂互動強度（data/interaction.json，缺檔安全降級）。
    interaction_by_id: dict[str, dict[str, Any]] = {}
    interaction_path = DATA_DIR / "interaction.json"
    if interaction_path.exists():
        int_doc = json.loads(interaction_path.read_text(encoding="utf-8"))
        for entry in int_doc.get("schools") or []:
            if entry.get("schoolId"):
                interaction_by_id[entry["schoolId"]] = entry

    insights_path = DATA_DIR / "school_insights.json"
    insights_doc = json.loads(insights_path.read_text(encoding="utf-8")) if insights_path.exists() else None

    (ROOT / "index.html").write_text(
        render_page("en", schools_doc, excluded_doc, schools_hash, assets_hash, baseline_date, updates_doc, interaction_by_id, living_doc, insights_doc),
        encoding="utf-8",
    )

    zh_dir = ROOT / "zh-tw"
    zh_dir.mkdir(parents=True, exist_ok=True)
    (zh_dir / "index.html").write_text(
        render_page("zh-Hant", schools_doc, excluded_doc, schools_hash, assets_hash, baseline_date, updates_doc, interaction_by_id, living_doc, insights_doc),
        encoding="utf-8",
    )

    # Issue #167：選校獨立頁（篩選＋44 校表格），首頁 CTA/topbar 引導至此。
    for p_lang, out_path in [("en", ROOT / "programs" / "index.html"), ("zh-Hant", zh_dir / "programs" / "index.html")]:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            render_page(p_lang, schools_doc, excluded_doc, schools_hash, assets_hash, baseline_date, updates_doc, interaction_by_id, living_doc, insights_doc, page="programs"),
            encoding="utf-8",
        )

    # Issue #49：/updates/ 最後更新日取最新一筆合法 entry 日期（無 entries 時退回資料基準日）。
    updates_updated = _latest_update_date(updates_doc, updated_str)

    # Issue #100：範例頁注入用文件（缺檔時安全降級為 None，頁面顯示整理中）。
    def _load_doc(name: str) -> dict[str, Any] | None:
        path = DATA_DIR / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    prep_doc = _load_doc("prep.json")
    curriculum_doc = _load_doc("curriculum.json")
    faculty_doc = _load_doc("faculty_papers.json")
    events_doc = _load_doc("events.json")
    scholarships_doc = _load_doc("scholarships.json")

    # Phase 3: 兩篇雙語指南 + About / Methodology
    en_disc = I18N_UI["en"]["footerHtml"](updated_str)
    zh_disc = I18N_UI["zh-Hant"]["footerHtml"](updated_str)
    # Issue #31：文章頁與首頁共用同一套 topbar＋登入狀態腳本（initialMe() 共用）。
    pages_to_write = [
        (ROOT / "guides" / "excluded-programs" / "index.html", build_excluded_programs_page(
            "en", schools_doc, excluded_doc, assets_hash, en_disc,
            topbar_html=render_topbar("en", "", "/guides/excluded-programs/", "/zh-tw/guides/excluded-programs/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "excluded-programs" / "index.html", build_excluded_programs_page(
            "zh-Hant", schools_doc, excluded_doc, assets_hash, zh_disc,
            topbar_html=render_topbar("zh-Hant", "", "/guides/excluded-programs/", "/zh-tw/guides/excluded-programs/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "guides" / "japan-mba-student-visa-coe" / "index.html", build_coe_guide(
            "en", schools_doc, excluded_doc, assets_hash, en_disc,
            topbar_html=render_topbar("en", "coe", "/guides/japan-mba-student-visa-coe/", "/zh-tw/guides/japan-mba-student-visa-coe/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "japan-mba-student-visa-coe" / "index.html", build_coe_guide(
            "zh-Hant", schools_doc, excluded_doc, assets_hash, zh_disc,
            topbar_html=render_topbar("zh-Hant", "coe", "/guides/japan-mba-student-visa-coe/", "/zh-tw/guides/japan-mba-student-visa-coe/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "guides" / "japan-mba-no-written-exam" / "index.html", build_no_exam_guide(
            "en", schools_doc, assets_hash, en_disc,
            topbar_html=render_topbar("en", "exam", "/guides/japan-mba-no-written-exam/", "/zh-tw/guides/japan-mba-no-written-exam/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "japan-mba-no-written-exam" / "index.html", build_no_exam_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc,
            topbar_html=render_topbar("zh-Hant", "exam", "/guides/japan-mba-no-written-exam/", "/zh-tw/guides/japan-mba-no-written-exam/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "about" / "index.html", build_about_page(
            "en", schools_doc, assets_hash, en_disc,
            topbar_html=render_topbar("en", "about", "/about/", "/zh-tw/about/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "about" / "index.html", build_about_page(
            "zh-Hant", schools_doc, assets_hash, zh_disc,
            topbar_html=render_topbar("zh-Hant", "about", "/about/", "/zh-tw/about/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "tools" / "hsp-calculator" / "index.html", build_hsp_calculator_page(
            "en", schools_doc, assets_hash, en_disc, hsp_js_hash,
            topbar_html=render_topbar("en", "hsp", "/tools/hsp-calculator/", "/zh-tw/tools/hsp-calculator/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "tools" / "hsp-calculator" / "index.html", build_hsp_calculator_page(
            "zh-Hant", schools_doc, assets_hash, zh_disc, hsp_js_hash,
            topbar_html=render_topbar("zh-Hant", "hsp", "/tools/hsp-calculator/", "/zh-tw/tools/hsp-calculator/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # Issue #49：雙語更新日誌（公開可索引，Topbar 不新增項目、active 無高亮）。
        (ROOT / "updates" / "index.html", build_updates_page(
            "en", updates_doc, assets_hash, en_disc, updates_updated,
            topbar_html=render_topbar("en", "", "/updates/", "/zh-tw/updates/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "updates" / "index.html", build_updates_page(
            "zh-Hant", updates_doc, assets_hash, zh_disc, updates_updated,
            topbar_html=render_topbar("zh-Hant", "", "/updates/", "/zh-tw/updates/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 成長驗證（2026-12-13）：Pro 預售登記頁＋申請時程總表（公開可索引）。
        (ROOT / "pro" / "index.html", build_pro_page(
            "en", assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/pro/", "/zh-tw/pro/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "pro" / "index.html", build_pro_page(
            "zh-Hant", assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/pro/", "/zh-tw/pro/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "guides" / "japan-mba-application-timeline" / "index.html", build_timeline_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/japan-mba-application-timeline/", "/zh-tw/guides/japan-mba-application-timeline/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "japan-mba-application-timeline" / "index.html", build_timeline_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/japan-mba-application-timeline/", "/zh-tw/guides/japan-mba-application-timeline/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "guides" / "english-mba-japan" / "index.html", build_english_mba_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/english-mba-japan/", "/zh-tw/guides/english-mba-japan/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "english-mba-japan" / "index.html", build_english_mba_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/english-mba-japan/", "/zh-tw/guides/english-mba-japan/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 內容第三篇（2026-12-14）：學費排行（tuitionNum 全 40 校齊全，build 時生成）。
        (ROOT / "guides" / "tuition-ranking" / "index.html", build_tuition_ranking_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/tuition-ranking/", "/zh-tw/guides/tuition-ranking/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "tuition-ranking" / "index.html", build_tuition_ranking_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/tuition-ranking/", "/zh-tw/guides/tuition-ranking/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 內容第四篇：COE 流程解說（與既有 COE 資格指南分工、互連）。
        (ROOT / "guides" / "coe-student-visa" / "index.html", build_coe_student_visa_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/coe-student-visa/", "/zh-tw/guides/coe-student-visa/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "coe-student-visa" / "index.html", build_coe_student_visa_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/coe-student-visa/", "/zh-tw/guides/coe-student-visa/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 內容第五篇：MOT vs MBA 怎麼選（分類與統計 build 時由 schools.json 生成）。
        (ROOT / "guides" / "mot-vs-mba-japan" / "index.html", build_mot_vs_mba_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/mot-vs-mba-japan/", "/zh-tw/guides/mot-vs-mba-japan/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "mot-vs-mba-japan" / "index.html", build_mot_vs_mba_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/mot-vs-mba-japan/", "/zh-tw/guides/mot-vs-mba-japan/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 內容第六篇：HSP 高度人才加分校總整理（hspMax/designated 全校齊全，build 時生成）。
        (ROOT / "guides" / "japan-mba-hsp-points" / "index.html", build_hsp_points_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/japan-mba-hsp-points/", "/zh-tw/guides/japan-mba-hsp-points/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "japan-mba-hsp-points" / "index.html", build_hsp_points_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/japan-mba-hsp-points/", "/zh-tw/guides/japan-mba-hsp-points/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # 內容第七篇：東京圈 MBA／MOT 比較（地點分類與統計 build 時由 schools.json 生成）。
        (ROOT / "guides" / "tokyo-mba-japan" / "index.html", build_tokyo_mba_guide(
            "en", schools_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/tokyo-mba-japan/", "/zh-tw/guides/tokyo-mba-japan/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "tokyo-mba-japan" / "index.html", build_tokyo_mba_guide(
            "zh-Hant", schools_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/tokyo-mba-japan/", "/zh-tw/guides/tokyo-mba-japan/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # Issue #100：範例圖文介紹頁（三人物分頁，學校數據 build 時由四份 JSON 注入）。
        (ROOT / "guides" / "example-journey" / "index.html", build_example_journey_guide(
            "en", schools_doc, prep_doc, curriculum_doc, faculty_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "", "/guides/example-journey/", "/zh-tw/guides/example-journey/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "example-journey" / "index.html", build_example_journey_guide(
            "zh-Hant", schools_doc, prep_doc, curriculum_doc, faculty_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "", "/guides/example-journey/", "/zh-tw/guides/example-journey/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        # Issue #110：全校入試說明會一覽（data/events.json，過期隱藏）。
        (ROOT / "guides" / "admission-events" / "index.html", build_events_page(
            "en", schools_doc, events_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "events", "/guides/admission-events/", "/zh-tw/guides/admission-events/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "guides" / "admission-events" / "index.html", build_events_page(
            "zh-Hant", schools_doc, events_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "events", "/guides/admission-events/", "/zh-tw/guides/admission-events/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
        (ROOT / "scholarships" / "index.html", build_scholarships_page(
            "en", scholarships_doc, assets_hash, en_disc, updated_str,
            topbar_html=render_topbar("en", "scholarships", "/scholarships/", "/zh-tw/scholarships/"),
            auth_script=render_subscription_script("en", I18N_UI["en"], assets_hash))),
        (ROOT / "zh-tw" / "scholarships" / "index.html", build_scholarships_page(
            "zh-Hant", scholarships_doc, assets_hash, zh_disc, updated_str,
            topbar_html=render_topbar("zh-Hant", "scholarships", "/scholarships/", "/zh-tw/scholarships/"),
            auth_script=render_subscription_script("zh-Hant", I18N_UI["zh-Hant"], assets_hash))),
    ]
    for out_path, content in pages_to_write:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")

    # Issue #19 Phase 4：雙語訂閱管理頁（noindex、不列入 sitemap.xml）
    manage_pages = [
        (ROOT / "manage" / "index.html", render_manage_page("en", schools_doc, assets_hash, updated_str)),
        (ROOT / "zh-tw" / "manage" / "index.html", render_manage_page("zh-Hant", schools_doc, assets_hash, updated_str)),
    ]
    for out_path, content in manage_pages:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")

    # Issue #23 Phase 1：雙語申請準備工作台（noindex、不列入 sitemap.xml）
    prep_pages = [
        (ROOT / "prep" / "index.html", render_prep_page("en", schools_doc, assets_hash, updated_str)),
        (ROOT / "zh-tw" / "prep" / "index.html", render_prep_page("zh-Hant", schools_doc, assets_hash, updated_str)),
    ]
    for out_path, content in prep_pages:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")

    # Phase 4 + Issue #75：各校獨立專頁（整合 data/curriculum.json，缺檔時安全降級）
    curriculum_path = ROOT / "data" / "curriculum.json"
    events_by_school: dict[str, dict[str, Any]] = {}
    events_cutoff = "2026-12-19"
    if events_doc:
        events_cutoff = events_doc.get("updatedAt") or events_cutoff
        for entry in events_doc.get("schools") or []:
            if entry.get("schoolId"):
                events_by_school[entry["schoolId"]] = entry
    insights_by_school: dict[str, dict[str, Any]] = {}
    if insights_doc:
        for entry in insights_doc.get("schools") or []:
            if entry.get("schoolId"):
                insights_by_school[entry["schoolId"]] = entry
    curriculum_by_school: dict[str, dict[str, Any]] = {}
    if curriculum_path.exists():
        curr_doc = json.loads(curriculum_path.read_text(encoding="utf-8"))
        for entry in curr_doc.get("schools") or []:
            if entry.get("schoolId"):
                curriculum_by_school[entry["schoolId"]] = entry

    schools_list = schools_doc.get("schools", [])
    program_sitemap_entries: list[tuple[str, str]] = []
    for s in schools_list:
        if s.get("id") in PROGRAM_PAGE_IDS and is_program_complete(s):
            sid = s["id"]
            lm = s.get("lastVerified") or updated_str
            for p_lang, out_dir, disc in [
                ("en", ROOT / "programs" / sid / "index.html", en_disc),
                ("zh-Hant", ROOT / "zh-tw" / "programs" / sid / "index.html", zh_disc),
            ]:
                out_dir.parent.mkdir(parents=True, exist_ok=True)
                out_dir.write_text(build_program_page(s, schools_list, p_lang, assets_hash, disc,
                    topbar_html=render_topbar(p_lang, "home", f"/programs/{sid}/", f"/zh-tw/programs/{sid}/"),
                    auth_script=render_subscription_script(p_lang, I18N_UI[p_lang], assets_hash),
                    ui=I18N_UI[p_lang],
                    curriculum_entry=curriculum_by_school.get(sid),
                    interaction_entry=interaction_by_id.get(sid),
                    events_entry=events_by_school.get(sid), events_cutoff=events_cutoff,
                    insights_entry=insights_by_school.get(sid)), encoding="utf-8")
            program_sitemap_entries.append((f"{BASE_URL}/programs/{sid}/", lm))
            program_sitemap_entries.append((f"{BASE_URL}/zh-tw/programs/{sid}/", lm))

    (ROOT / "sitemap.xml").write_text(build_sitemap(schools_doc, program_sitemap_entries, updates_doc), encoding="utf-8")
    print(f"SSG_BUILD_OK: schools={len(schools_doc.get('schools', []))}, schools_hash={schools_hash}, assets_hash={assets_hash}")


if __name__ == "__main__":
    main()
