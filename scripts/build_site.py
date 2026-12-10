#!/usr/bin/env python3
"""
Vestential MBA 靜態網站產生器 (SSG)
- 讀取 data/schools.json 與 data/excluded_schools.json
- 產生獨立語系頁面：/index.html (en) 與 /zh-tw/index.html (zh-Hant)
- 產出包含真實 lastmod 之 sitemap.xml（不每次無關 Build 改寫為當天）
- 嚴格遵守 Unknown ≠ No、HSP/永住 2026-10-01 規則版本與 CNAME 保護
- Issue #19 Phase 4：首頁訂閱按鈕 + 確認 Modal、雙語 /manage/ 訂閱管理頁
  （noindex、不列入 sitemap.xml）；全站產出 HTML 嚴禁 localStorage / Date.now()
- Issue #23 Phase 1：雙語 /prep/ 申請準備工作台（noindex、不列入 sitemap.xml；
  倒數用 Worker 回傳的 todayJst 計算，嚴禁 localStorage / Date.now()）
"""

from __future__ import annotations

import hashlib
import html
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from content_pages import (
    PROGRAM_PAGE_IDS,
    build_about_page,
    build_coe_guide,
    build_hsp_calculator_page,
    build_no_exam_guide,
    build_program_page,
    is_program_complete,
    render_top_nav,
)

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SCHOOLS_PATH = DATA_DIR / "schools.json"
EXCLUDED_PATH = DATA_DIR / "excluded_schools.json"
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
        "h1": "All-in-One Japan MBA & MOT Admissions Hub (COE-Eligible Only)",
        "desc": "Compare {total} verified COE-eligible programs, set deadline alerts, and calculate HSP points in one place.",
        "heroCtaMain": "Start comparing schools \u2193",
        "heroSubscribe": "Get free deadline alerts",
        "heroBadgeUpdated": "Last updated",
        "trustBar": "{total} COE-eligible programs \u00b7 {open_noexam} no written exam \u00b7 {desig} designated schools \u00b7 HSP up to 45 pts",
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
        "lblSort": "Sort By",
        "sortOpts": [
            ("default", "Default Order"),
            ("deadlineAsc", "Deadline: Soonest First"),
            ("tuitionAsc", "Tuition: Low to High"),
            ("tuitionDesc", "Tuition: High to Low"),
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
        "subNote": "Alerts are sent from Japan MBA DB (notify@mba.vestential.com). You can unsubscribe anytime from any alert email or from this page.",
        # Issue #23 Phase 1：申請準備工作台 /prep/
        "prepNav": "Prep",
        "prepTitle": "Application Prep Dashboard",
        "prepDesc": "Track your target schools' deadlines, application materials and essay topics in one place. Sign in with Google to continue.",
        "prepNotLoggedIn": "You are not signed in.",
        "prepLoginPrompt": "Sign in to see your prep dashboard.",
        "prepEmptyTitle": "No target schools yet",
        "prepEmptyDesc": "Your prep dashboard follows your deadline-alert subscription. Pick your target schools first, then come back to track materials and essay topics.",
        "prepBrowseSchools": "Browse schools",
        "prepTimelineTitle": "Upcoming deadlines",
        "prepNoDeadlines": "No upcoming deadlines for your target schools.",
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
        "coeNotice": "※ Winter rounds announced in Feb have a tight 1.5–3 month COE timeline; verify enrollment timing with admissions before applying.",
        "thSchool": "University & Program",
        "thDeadline": "Deadlines & Status",
        "thExam": "Screening & Exams",
        "thCoe": "Student Visa (COE)",
        "thTuition": "Est. Total Tuition",
        "thHsp": "HSP Academic Pts<br>(incl. Designated)",
        "thFocus": "Competition & Core Focus",
        "dlSchool": "University & Program",
        "dlDeadline": "Deadlines & Status",
        "dlExam": "Screening & Exams",
        "dlCoe": "Student Visa (COE)",
        "dlTuition": "Est. Total Tuition",
        "dlHsp": "HSP Academic Pts",
        "dlFocus": "Competition & Core Focus",
        "unknown": "Not confirmed",
        "officialLink": "Official Admissions ↗",
        "badgeTrackWorkingOnly": "Working Only",
        "badgeWorkingNoExam": "Working: No Exam",
        "badgeWorkingYesExam": "Working: Exam",
        "badgeGeneralNoExam": "General: No Exam",
        "badgeGeneralYesExam": "General: Exam",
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
        "emptyState": "No matching programs found. Please broaden your filters or click Reset Filters.",
        "excludeTitle": "Excluded Programs (Do Not Sponsor Japanese Student Visa COE)",
        "resultCount": lambda n: f"Showing {n} / {n} programs",
        "footerHtml": lambda updated: (
            f'<strong>[Data Baseline &amp; Disclaimer]</strong><br />'
            f'1. <strong>Data Freshness</strong>: Admission guidelines, deadlines, exam formats, tuition estimates, and MOJ designated university listings are compiled as of <strong>{html.escape(updated)}</strong>. Universities and the Immigration Services Agency of Japan (ISA) may revise policies at any time; always verify with the latest official guidelines before applying.<br />'
            f'2. <strong>Competition &amp; Unconfirmed Fields</strong>: Competition ratios marked as estimates are for reference only. Any unverified or unavailable field is explicitly displayed as "Not confirmed" and never assumed to mean "No" or "Ineligible".<br />'
            f'3. <strong>Visa &amp; Legal Compliance</strong>: HSP academic point caps (max 45 pts) and PR guidelines (revised Oct 1, 2026) follow current ISA public rules; final assessment rests solely with the Immigration Services Agency of Japan. This site is a third-party aggregation and does not constitute legal advice. Consult a licensed Japanese <strong>Gyoseishoshi (Administrative Scrivener)</strong> for individual visa filings.<br />'
            f'4. <strong>Feedback &amp; Contact</strong>: If you have any questions, corrections, or suggestions, please email <a href="mailto:mba@vestential.com">mba@vestential.com</a>. This site uses Google Analytics for anonymous traffic statistics only.'
        ),
    },
    "zh-Hant": {
        "htmlLang": "zh-Hant",
        "canonical": f"{BASE_URL}/zh-tw/",
        "title": "日本 MBA／MOT 學校比較｜COE 留學簽證、學費與入學條件",
        "description": "比較日本 MBA／MOT 大學院的留學簽證 COE、入學條件、筆試面試、學費與招生期限，附大學官方資料來源。",
        "h1": "日本留學 MBA／MOT 申請準備平台（僅收錄可辦 COE 課程）",
        "desc": "從 {total} 所官方簡章選校、免費截止提醒到 HSP 積分試算，一站完成赴日商學院申請。",
        "heroCtaMain": "開始篩選學校 ↓",
        "heroSubscribe": "免費開啟截止提醒",
        "heroBadgeUpdated": "最後更新",
        "trustBar": "{total} 所 COE 課程 · {open_noexam} 所免筆試 · {desig} 所指定校 · HSP 最高 45 分",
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
        "lblSort": "排序方式",
        "sortOpts": [
            ("default", "預設分類排序"),
            ("deadlineAsc", "截止時間：最近優先"),
            ("tuitionAsc", "學費：由低到高"),
            ("tuitionDesc", "學費：由高到低"),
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
        "subNote": "提醒信由 Japan MBA DB（notify@mba.vestential.com）寄出。你可以隨時從提醒信或本頁取消訂閱。",
        # Issue #23 Phase 1：申請準備工作台 /prep/
        "prepNav": "準備工作台",
        "prepTitle": "申請準備工作台",
        "prepDesc": "一次追蹤目標學校的截止倒數、申請材料與書類題目。請先使用 Google 登入。",
        "prepNotLoggedIn": "尚未登入。",
        "prepLoginPrompt": "登入後即可查看你的申請準備工作台。",
        "prepEmptyTitle": "尚未設定目標學校",
        "prepEmptyDesc": "準備工作台會跟著你的截止提醒訂閱走。請先選好目標學校並儲存訂閱，再回來看材料清單與題目庫。",
        "prepBrowseSchools": "去選校比較",
        "prepTimelineTitle": "即將到來的截止日",
        "prepNoDeadlines": "目標學校目前沒有即將到來的截止日。",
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
        "coeNotice": "※ 冬季 2 月放榜梯次辦理 COE 約需 1.5～3 個月，報考前務必向事務局確認入學時程。",
        "thSchool": "學校與專攻",
        "thDeadline": "出願期限與狀態",
        "thExam": "選考方式與筆試",
        "thCoe": "COE 簽證狀態",
        "thTuition": "預估總學費",
        "thHsp": "HSP 學歷分<br>(含指定校)",
        "thFocus": "估計倍率與核心課程",
        "dlSchool": "學校與專攻",
        "dlDeadline": "出願期限與狀態",
        "dlExam": "選考方式與筆試",
        "dlCoe": "COE 簽證狀態",
        "dlTuition": "預估總學費",
        "dlHsp": "HSP 學歷分 (含指定校)",
        "dlFocus": "估計倍率與核心課程",
        "unknown": "未確認",
        "officialLink": "官方招生頁 ↗",
        "badgeTrackWorkingOnly": "僅限社會人",
        "badgeWorkingNoExam": "社會人免筆試",
        "badgeWorkingYesExam": "社會人須筆試",
        "badgeGeneralNoExam": "進學者免筆試",
        "badgeGeneralYesExam": "進學者須筆試",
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
        "emptyState": "沒有符合篩選條件的學校，請放寬條件或點選「重設篩選」。",
        "excludeTitle": "本資料庫「未收錄」之常見排除課程（不核發日本留學簽證 COE）",
        "resultCount": lambda n: f"顯示 {n} / {n} 筆課程",
        "footerHtml": lambda updated: (
            f'<strong>【資料基準與免責聲明】</strong><br />'
            f'1. <strong>資料時效性</strong>：本網站所載各校招生簡章、出願期限、選考方式、學費標準及日本法務大臣指定大學名單，最新更新基準日為 <strong>{html.escape(updated)}</strong>。各大學院之招生要項與日本出入國在留管理廳之指定校清單可能隨時修訂，報考前請務必以各校最新官方募集要項及官網公告為準。<br />'
            f'2. <strong>推估數據與未確認欄位原則</strong>：表內所列之「估計倍率」若標註推估或參考，僅供選校參考；任何無官方來源或尚未確認之欄位一律標示為「未確認」，絕不會自動視為「否」或「不適用」。<br />'
            f'3. <strong>簽證與法規合規提示</strong>：高度人才（HSP）學歷積分上限（45 分）及永住許可指引（含 2026/10/01 改定）均依現行公開法規彙整，最終點數採認與簽證核發以日本出入國在留管理廳實務審查為準。本網站為第三方資訊整理，不代表任何大學或官方背書；涉及具體簽證申請或法律文書代理，請務必委任日本持牌<strong>「行政書士」</strong>辦理。<br />'
            f'4. <strong>問題回報與聯絡方式</strong>：如有任何資料勘誤、問題或建議，歡迎來信至 <a href="mailto:mba@vestential.com">mba@vestential.com</a>。本網站僅使用 Google Analytics 進行匿名瀏覽流量統計。'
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


def compute_urgency(school: dict[str, Any], today: date) -> tuple[str, int]:
    dates = school.get("deadlineDates") or []
    min_days: int | None = None
    for d_str in dates:
        try:
            parts = [int(x) for x in str(d_str).split("-")]
            if len(parts) != 3:
                continue
            target = date(parts[0], parts[1], parts[2])
            diff = (target - today).days
            if diff >= 0 and (min_days is None or diff < min_days):
                min_days = diff
        except Exception:
            continue
    if min_days is not None:
        if min_days <= 14:
            return "urgent", min_days
        if min_days <= 45:
            return "tight", min_days
        return "plenty", min_days
    if school.get("status") != "closed":
        return "rolling", 9998
    return "closed", 9999


def render_school_row(school: dict[str, Any], lang: str, ui: dict[str, Any], today: date) -> str:
    sid = html.escape(str(school.get("id") or ""))
    status = school.get("status")
    status_label = html.escape(get_field(school, "statusLabel", lang, ui["unknown"]))
    status_cls = "b-green" if status == "open_spring" else ("b-blue" if status == "open_fall" else "b-gray")
    status_badge = f'<span class="badge {status_cls}">{status_label}</span>'

    urg_level, urg_days = compute_urgency(school, today)
    if urg_level == "urgent":
        urg_html = f'<span class="badge b-red">{html.escape(ui["urgencyUrgent"](urg_days))}</span>'
    elif urg_level == "tight":
        urg_html = f'<span class="badge b-amber">{html.escape(ui["urgencyTight"](urg_days))}</span>'
    elif urg_level == "plenty":
        urg_html = f'<span class="badge b-green">{html.escape(ui["urgencyPlenty"](urg_days))}</span>'
    elif urg_level == "rolling":
        urg_html = f'<span class="badge b-gray">{html.escape(ui["urgencyRolling"])}</span>'
    else:
        urg_html = ""
    urgency_slot = f'<span class="urgency-slot">{urg_html}</span>'

    ex_w = school.get("examWorking") or school.get("exam")
    track = school.get("applicantTrack")
    ex_g = school.get("examGeneral") or ("na" if track == "working_only" else school.get("exam"))
    working_badge = (
        f'<span class="badge b-green">{ui["badgeWorkingNoExam"]}</span>'
        if ex_w == "no"
        else f'<span class="badge b-amber">{ui["badgeWorkingYesExam"]}</span>'
    )
    if track == "working_only" or ex_g == "na":
        general_badge = f'<span class="badge b-gray">{ui["badgeTrackWorkingOnly"]}</span>'
    elif ex_g == "no":
        general_badge = f'<span class="badge b-blue">{ui["badgeGeneralNoExam"]}</span>'
    else:
        general_badge = f'<span class="badge b-amber">{ui["badgeGeneralYesExam"]}</span>'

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

    return f"""        <tr data-school-id="{sid}">
          <td data-label="{html.escape(ui['dlSchool'])}">
            <div class="school-name">{name_html}</div>
            <div class="school-meta">{meta}</div>
            {source_link}
          </td>
          <td data-label="{html.escape(ui['dlDeadline'])}">{status_badge}{urgency_slot}<div style="margin-top:4px;">{deadline}</div></td>
          <td data-label="{html.escape(ui['dlExam'])}">{working_badge}{general_badge}<div style="margin-top:4px;">{exam_text}</div></td>
          <td data-label="{html.escape(ui['dlCoe'])}">{coe_badge}<div style="margin-top:4px;">{coe_text}</div></td>
          <td data-label="{html.escape(ui['dlTuition'])}"><strong>{tuition_text}</strong></td>
          <td data-label="{html.escape(ui['dlHsp'])}">{desig_badge}<div style="margin-top:4px;font-size:0.8rem;">{hsp_detail}</div></td>
          <td data-label="{html.escape(ui['dlFocus'])}">
            <div style="font-weight:600;color:#334155;">{html.escape(ui['ratioPrefix'])}{ratio}</div>
            <div style="margin-top:4px;font-size:0.8rem;color:#475569;">{focus}</div>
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

SUBSCRIPTION_JS = r"""
(function () {
  "use strict";
  var API_BASE = "__API_BASE__";
  var PAGE_LANG = "__LANG__";
  var STR = __STRINGS__;
  var PENDING_KEY = "__PENDING_KEY__";

  function $(id) { return document.getElementById(id); }

  function authStartUrl(returnTo) {
    return API_BASE + "/api/auth/google/start?returnTo=" + encodeURIComponent(returnTo);
  }

  function defaultFilters() {
    return {
      mode: "filters", schoolIds: [],
      lang: "all", applicantTrack: "all", exam: "all", coe: "all", designated: "all",
      notifyEvents: { deadlineT30: true, deadlineT7: true, deadlineT1: true, newSchool: true, deadlineChanged: true }
    };
  }

  // 首頁當下篩選列的條件（select id 與 assets/js/main.js 一致）。
  function homeFilters() {
    function v(id) { var el = $(id); return el ? el.value : "all"; }
    var f = defaultFilters();
    f.lang = v("lang");
    f.applicantTrack = v("track");
    f.exam = v("exam");
    f.coe = v("coe");
    f.designated = v("designated");
    return f;
  }

  function collectFormFilters() {
    var mode = "filters";
    var radios = document.querySelectorAll('input[name="sub-mode"]');
    for (var i = 0; i < radios.length; i++) { if (radios[i].checked) { mode = radios[i].value; } }
    var schoolIds = [];
    var boxes = document.querySelectorAll('input[name="sub-school"]:checked');
    for (var j = 0; j < boxes.length; j++) { schoolIds.push(boxes[j].value); }
    function fv(id, dflt) { var el = $(id); return el ? el.value : dflt; }
    function cv(id) { var el = $(id); return el ? el.checked : true; }
    return {
      mode: mode, schoolIds: schoolIds,
      lang: fv("sub-lang", "all"), applicantTrack: fv("sub-track", "all"),
      exam: fv("sub-exam", "all"), coe: fv("sub-coe", "all"), designated: fv("sub-designated", "all"),
      notifyEvents: {
        deadlineT30: cv("sub-ev-t30"), deadlineT7: cv("sub-ev-t7"), deadlineT1: cv("sub-ev-t1"),
        newSchool: cv("sub-ev-new"), deadlineChanged: cv("sub-ev-changed")
      }
    };
  }

  function toggleSchoolList() {
    var wrap = $("sub-school-wrap");
    if (!wrap) return;
    var r = $("sub-mode-schools");
    wrap.style.display = (r && r.checked) ? "" : "none";
  }

  function applyFiltersToForm(f) {
    if (!f) return;
    function sv(id, val) { var el = $(id); if (el && val !== undefined && val !== null) { el.value = val; } }
    sv("sub-lang", f.lang);
    sv("sub-track", f.applicantTrack);
    sv("sub-exam", f.exam);
    sv("sub-coe", f.coe);
    sv("sub-designated", f.designated);
    var mode = (f.mode === "schools") ? "schools" : "filters";
    var r = $("sub-mode-" + mode);
    if (r) { r.checked = true; }
    toggleSchoolList();
    var ids = {};
    (f.schoolIds || []).forEach(function (id) { ids[id] = true; });
    var boxes = document.querySelectorAll('input[name="sub-school"]');
    for (var i = 0; i < boxes.length; i++) { boxes[i].checked = !!ids[boxes[i].value]; }
    var ev = f.notifyEvents || {};
    function sc(id, val) { var el = $(id); if (el) { el.checked = val !== false; } }
    sc("sub-ev-t30", ev.deadlineT30);
    sc("sub-ev-t7", ev.deadlineT7);
    sc("sub-ev-t1", ev.deadlineT1);
    sc("sub-ev-new", ev.newSchool);
    sc("sub-ev-changed", ev.deadlineChanged);
  }

  function setMsg(text, isError) {
    ["sub-msg", "sub-btn-msg"].forEach(function (id) {
      var m = $(id);
      if (!m) return;
      m.textContent = text || "";
      m.className = "sub-msg" + (isError ? " sub-msg-error" : "");
    });
  }

  function statusLabel(status) {
    if (status === "paused") return STR.statusPaused;
    if (status === "unsubscribed") return STR.statusUnsub;
    return STR.statusActive;
  }

  // Worker 可能回傳 filters（已解析物件）或 filters_json（字串），兩者都接受。
  function subFilters(sub) {
    if (!sub) return null;
    var f = sub.filters || sub.filters_json || null;
    if (typeof f === "string") {
      try { f = JSON.parse(f); } catch (e) { return null; }
    }
    return f;
  }

  function apiMe() {
    return fetch(API_BASE + "/api/subscriptions/me", { credentials: "include" })
      .then(function (res) {
        if (res.status === 401) { return { loggedIn: false }; }
        if (!res.ok) { throw new Error("me:" + res.status); }
        return res.json().then(function (data) { return { loggedIn: true, data: data }; });
      });
  }

  function apiSave(filters, status) {
    return fetch(API_BASE + "/api/subscriptions/me", {
      method: "PUT",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locale: PAGE_LANG, status: status, filters: filters })
    }).then(function (res) {
      if (!res.ok) { throw new Error("save:" + res.status); }
      return res.json();
    });
  }

  // 首頁載入時查一次登入狀態（決定按鈕文案／頁首入口／管理連結顯示），
  // 結果在同頁內快取共用：登入回來自動彈 Modal 的分支與 /manage/ 載入分支
  // 都用同一份，避免重複呼叫。API 失敗時呼叫端一律視為未登入。
  var initialMePromise = null;
  function initialMe() {
    if (!initialMePromise) { initialMePromise = apiMe(); }
    return initialMePromise;
  }
  // Issue #23 Phase 1：/prep/ 與本頁共用同一份登入狀態（快取的 Promise），
  // 不多發一次 /api/subscriptions/me。prep 頁的獨立 IIFE 透過此掛載點取用。
  window.mbaInitialMe = initialMe;

  // 依登入狀態更新頁首入口與首頁訂閱按鈕文案。
  // 未登入：頁首顯示「登入」按鈕，訂閱按鈕顯示「登入以訂閱」文案，
  // 首頁「管理我的訂閱」連結隱藏。已登入：頁首顯示帳號＋「我的訂閱」連結。
  // 使用者名稱／email 一律以 textContent 輸出，不拼 HTML。
  function updateHeaderAuth(me) {
    var loggedIn = !!(me && me.loggedIn);
    var user = (loggedIn && me.data) ? (me.data.user || null) : null;
    var loginBtn = $("header-login-btn");
    if (loginBtn) { loginBtn.hidden = loggedIn; }
    var account = $("header-account");
    if (account) {
      if (user && (user.displayName || user.email)) {
        account.textContent = user.displayName || user.email;
        account.hidden = false;
      } else { account.hidden = true; }
    }
    var manageLink = $("header-manage-link");
    if (manageLink) { manageLink.hidden = !loggedIn; }
    var subBtn = $("subscribe-btn");
    if (subBtn) { subBtn.textContent = loggedIn ? STR.subscribeBtn : STR.subscribeBtnLogin; }
    var homeManage = $("home-manage-link");
    if (homeManage) { homeManage.hidden = !loggedIn; }
    var heroSignin = $("hero-signin-btn");
    if (heroSignin) { heroSignin.hidden = loggedIn; }
    var heroManage = $("hero-manage-cta");
    if (heroManage) { heroManage.hidden = !loggedIn; }
    var homeRegister = $("home-register");
    if (homeRegister) { homeRegister.hidden = loggedIn; }
  }

  var currentSub = null;
  var currentUser = null;

  function refreshStateUI() {
    var account = $("sub-account");
    if (account) {
      if (currentUser && currentUser.email) {
        account.textContent = STR.signedInAs + currentUser.email;
        account.hidden = false;
      } else { account.hidden = true; }
    }
    var statusLine = $("sub-status-line");
    if (statusLine) {
      if (currentSub) {
        statusLine.textContent = STR.statusPrefix + statusLabel(currentSub.status);
        statusLine.hidden = false;
      } else { statusLine.hidden = true; }
    }
    var pauseBtn = $("sub-pause-btn");
    var resumeBtn = $("sub-resume-btn");
    var unsubBtn = $("sub-unsub-btn");
    if (pauseBtn) { pauseBtn.hidden = !(currentSub && currentSub.status === "active"); }
    if (resumeBtn) { resumeBtn.hidden = !(currentSub && currentSub.status === "paused"); }
    if (unsubBtn) { unsubBtn.hidden = !(currentSub && currentSub.status !== "unsubscribed"); }
    var desc = $("sub-desc");
    if (desc) { desc.textContent = currentSub ? STR.modalDescExisting : STR.modalDesc; }
    var noSub = $("sub-no-sub");
    if (noSub) { noSub.hidden = !!currentSub; }
  }

  function openModal(prefill) {
    var modal = $("sub-modal");
    if (!modal) return;
    if (prefill) { applyFiltersToForm(prefill); }
    else {
      var f = subFilters(currentSub);
      if (f) { applyFiltersToForm(f); } else { applyFiltersToForm(homeFilters()); }
    }
    refreshStateUI();
    setMsg("");
    modal.hidden = false;
  }

  function closeModal() {
    var modal = $("sub-modal");
    if (modal) { modal.hidden = true; }
  }

  function afterSave(result) {
    if (result && result.subscription) {
      currentSub = result.subscription;
      return Promise.resolve();
    }
    return apiMe().then(function (me) {
      if (me.loggedIn && me.data) {
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
      }
    });
  }

  function saveCurrent(status) {
    var filters = collectFormFilters();
    if (filters.mode === "schools" && filters.schoolIds.length === 0) {
      setMsg(STR.pickSchool, true);
      return;
    }
    // 未指定狀態時：目前為 paused 保留 paused，其餘（包含首次登入、callback
    // 先建的 unsubscribed 列）一律傳 active，避免新用戶第一次儲存反而送出
    // "unsubscribed" 而永遠無法啟用。
    var nextStatus = status || (currentSub && currentSub.status === "paused" ? "paused" : "active");
    setMsg(STR.saving);
    apiSave(filters, nextStatus)
      .then(afterSave)
      .then(function () { refreshStateUI(); setMsg(STR.saved); })
      .catch(function () { setMsg(STR.error, true); });
  }

  // 取出登入前暫存的篩選條件（用後即刪；解析失敗視為無暫存）。
  function takePending() {
    var raw = null;
    try { raw = sessionStorage.getItem(PENDING_KEY); } catch (e) {}
    if (!raw) return null;
    try { sessionStorage.removeItem(PENDING_KEY); } catch (e) {}
    try {
      var p = JSON.parse(raw);
      return (p && p.filters) ? p.filters : null;
    } catch (e) { return null; }
  }

  // --- 首頁：訂閱按鈕 ---
  var subBtn = $("subscribe-btn");
  if (subBtn) {
    subBtn.addEventListener("click", function () {
      setMsg("");
      apiMe().then(function (me) {
        if (!me.loggedIn) {
          try { sessionStorage.setItem(PENDING_KEY, JSON.stringify({ filters: homeFilters(), locale: PAGE_LANG })); } catch (e) {}
          window.location.href = authStartUrl(window.location.pathname || "/");
          return;
        }
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
        openModal(homeFilters());
      }).catch(function () { setMsg(STR.error, true); });
    });
  }

  // --- 首頁：Google 登入回來後，自動彈出確認 Modal ---
  var modalEl = $("sub-modal");
  if (modalEl) {
    var pending = takePending();
    if (pending) {
      initialMe().then(function (me) {
        if (!me.loggedIn) { setMsg(STR.loginFailed, true); return; }
        currentUser = me.data.user || null;
        currentSub = me.data.subscription || null;
        openModal(pending);
      }).catch(function () { setMsg(STR.error, true); });
    }
  }

  // --- /manage/：載入登入狀態與訂閱 ---
  var manageWrap = $("sub-manage-wrap");
  if (manageWrap) {
    // 信件一鍵退訂：Worker GET /api/subscriptions/unsubscribe 會導向
    // /manage/?unsubscribe=confirm&token=...；GET 本身不退訂（防郵件掃描器預載），
    // 由本頁確認後以 POST 完成退訂。
    (function () {
      var q = new URLSearchParams(window.location.search);
      if (q.get("unsubscribe") !== "confirm") { return; }
      var token = q.get("token") || "";
      if (!token) { setMsg(STR.error, true); return; }
      if (!window.confirm(STR.unsubConfirm)) { return; }
      fetch(API_BASE + "/api/subscriptions/unsubscribe?token=" + encodeURIComponent(token), { method: "POST" })
        .then(function (res) { if (!res.ok) { throw new Error("unsubscribe:" + res.status); } setMsg(STR.saved); })
        .catch(function () { setMsg(STR.error, true); });
    })();
    var loadingEl = $("sub-loading");
    var loginBox = $("sub-login-box");
    initialMe().then(function (me) {
      if (loadingEl) { loadingEl.hidden = true; }
      updateHeaderAuth(me);
      if (!me.loggedIn) {
        if (loginBox) { loginBox.hidden = false; }
        return;
      }
      currentUser = me.data.user || null;
      currentSub = me.data.subscription || null;
      var pendingFilters = takePending();
      if (pendingFilters) { applyFiltersToForm(pendingFilters); }
      else {
        var f = subFilters(currentSub);
        if (f) { applyFiltersToForm(f); } else { applyFiltersToForm(defaultFilters()); }
      }
      refreshStateUI();
      manageWrap.hidden = false;
    }).catch(function () {
      if (loadingEl) { loadingEl.hidden = true; }
      updateHeaderAuth({ loggedIn: false });
      setMsg(STR.error, true);
    });
  }

  // --- 載入時查登入狀態（只查一次，失敗視為未登入）---
  // 決定頁首入口、訂閱按鈕文案與「管理我的訂閱」連結顯示。
  // 失敗時不顯示錯誤、不影響篩選、搜尋與表格渲染。
  // 點擊訂閱按鈕時仍會即時再查一次（狀態可能已變），此處只做初始顯示。
  if ($("subscribe-btn") || $("header-login-btn")) {
    initialMe().then(function (me) {
      currentUser = (me && me.loggedIn && me.data) ? (me.data.user || null) : null;
      currentSub = (me && me.loggedIn && me.data) ? (me.data.subscription || null) : null;
      updateHeaderAuth(me);
    }).catch(function () {
      updateHeaderAuth({ loggedIn: false });
    });
  }

  // --- 共用按鈕綁定（元素不存在的頁面自動跳過） ---
  var saveBtn = $("sub-save-btn");
  if (saveBtn) { saveBtn.addEventListener("click", function () { saveCurrent(currentSub && currentSub.status === "paused" ? "paused" : "active"); }); }
  var pauseBtn = $("sub-pause-btn");
  if (pauseBtn) { pauseBtn.addEventListener("click", function () { saveCurrent("paused"); }); }
  var resumeBtn = $("sub-resume-btn");
  if (resumeBtn) { resumeBtn.addEventListener("click", function () { saveCurrent("active"); }); }
  var unsubBtn = $("sub-unsub-btn");
  if (unsubBtn) {
    unsubBtn.addEventListener("click", function () {
      if (!window.confirm(STR.unsubConfirm)) return;
      saveCurrent("unsubscribed");
    });
  }
  var closeBtn = $("sub-close-btn");
  if (closeBtn) { closeBtn.addEventListener("click", closeModal); }
  if (modalEl) {
    modalEl.addEventListener("click", function (e) { if (e.target === modalEl) { closeModal(); } });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { closeModal(); } });
  }
  var form = $("sub-form");
  if (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      saveCurrent(currentSub && currentSub.status === "paused" ? "paused" : "active");
    });
  }
  var modeRadios = document.querySelectorAll('input[name="sub-mode"]');
  for (var k = 0; k < modeRadios.length; k++) {
    modeRadios[k].addEventListener("change", toggleSchoolList);
  }
  var loginBtn = $("sub-login-btn");
  if (loginBtn) {
    loginBtn.addEventListener("click", function () {
      window.location.href = authStartUrl(window.location.pathname || "/");
    });
  }
  var headerLoginBtn = $("header-login-btn");
  if (headerLoginBtn) {
    headerLoginBtn.addEventListener("click", function () {
      window.location.href = authStartUrl(window.location.pathname || "/");
    });
  }
  // Hero 副 CTA「免費開啟截止提醒」：與訂閱按鈕同一流程（未登入先暫存篩選再登入，
  // 已登入直接開 Modal），不直接跳 Google 登入。
  var heroSigninBtn = $("hero-signin-btn");
  if (heroSigninBtn) {
    heroSigninBtn.addEventListener("click", function () {
      var sb = $("subscribe-btn");
      if (sb) { sb.click(); }
    });
  }
  var registerSigninBtn = $("register-signin-btn");
  if (registerSigninBtn) {
    registerSigninBtn.addEventListener("click", function () {
      window.location.href = authStartUrl(window.location.pathname || "/");
    });
  }
  var logoutBtn = $("sub-logout-btn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", function () {
      fetch(API_BASE + "/api/auth/logout", { method: "POST", credentials: "include" })
        .then(function () { window.location.reload(); })
        .catch(function () { setMsg(STR.error, true); });
    });
  }
})();
"""


# ---------------------------------------------------------------------------
# Issue #23 Phase 1：申請準備工作台 /prep/ 前端
#
# 設計要點（對照 Roy review #23 comment 7579887520）：
# - 登入狀態沿用同一份 initialMe()（SUBSCRIPTION_JS 以 window.mbaInitialMe 掛出，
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
# ---------------------------------------------------------------------------

PREP_JS = r"""
(function () {
  "use strict";
  var API_BASE = "__API_BASE__";
  var PAGE_LANG = "__LANG__";
  var STR = __STRINGS__;
  var SCHOOLS_URL = "/data/schools.json";
  var PREP_URL = "/data/prep.json";
  var STATUS_ORDER = ["todo", "doing", "done"];

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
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
    if (filters.lang && filters.lang !== "all" && school.lang !== filters.lang) return false;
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
  var allTopics = [];
  var subscription = null;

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
  function nextDeadline(school) {
    if (!todayJst) return null;
    var best = null;
    (school.deadlineDates || []).forEach(function (d) {
      var days = diffDays(d, todayJst);
      if (days === null || days < 0) return;
      if (!best || days < best.days) best = { date: d, days: days };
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

  function renderCards() {
    var host = $("prep-cards");
    if (!host) return;
    host.innerHTML = targetSchools.map(function (school) {
      var entry = prepBySchool[school.id];
      var mats = entry ? (entry.materials || []) : null;
      var nd = nextDeadline(school);
      var deadlineHtml = nd
        ? '<span class="badge b-blue">' + esc(daysLabel(nd.days)) + " · " + esc(nd.date) + "</span>"
        : '<span class="badge b-gray">' + esc(STR.closed) + "</span>";
      var body = "";
      if (!mats || mats.length === 0) {
        // prep.json 無此校資料：顯示「資料整理中」，不擋其他學校。
        body = '<p class="sub-desc">' + esc(STR.pendingData) + "</p>";
      } else {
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
        body = '<div class="prep-progress"><div class="prep-bar"><div class="prep-bar-fill" style="width:' + pct + '%"></div></div>'
          + '<span class="prep-progress-text">' + esc(fmt(STR.progressTemplate, { d: done, t: mats.length })) + "</span></div>"
          + (next ? '<p class="prep-next">' + esc(STR.nextTodo) + "： " + esc(pickLang(next.name, next.nameEn)) + "</p>" : "")
          + '<ul class="prep-materials">' + items + "</ul>";
      }
      var paused = subscription && subscription.status === "paused"
        ? ' <span class="badge b-gray">' + esc(STR.pausedBadge) + "</span>" : "";
      var meta = pickLang(school.meta, school.en && school.en.meta);
      return '<section class="prep-card" data-school-id="' + esc(school.id) + '">'
        + '<h2 class="prep-card-title">' + esc(schoolName(school)) + paused + "</h2>"
        + (meta ? '<p class="prep-card-meta">' + esc(meta) + "</p>" : "")
        + "<p>" + deadlineHtml + "</p>"
        + body + "</section>";
    }).join("");
  }

  function renderTimeline() {
    var host = $("prep-timeline");
    if (!host) return;
    var rows = [];
    targetSchools.forEach(function (school) {
      (school.deadlineDates || []).forEach(function (d) {
        var days = todayJst ? diffDays(d, todayJst) : null;
        if (days === null || days < 0) return;
        rows.push({ school: school, date: d, days: days });
      });
    });
    rows.sort(function (a, b) { return a.days - b.days || (a.date < b.date ? -1 : 1); });
    if (rows.length === 0) {
      host.innerHTML = '<li class="sub-desc">' + esc(STR.noDeadlines) + "</li>";
    } else {
      host.innerHTML = rows.map(function (r) {
        return "<li><strong>" + esc(r.date) + "</strong> · " + esc(schoolName(r.school)) + " · " + esc(daysLabel(r.days)) + "</li>";
      }).join("");
    }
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

  // 材料狀態切換：樂觀更新＋重繪，PUT 失敗時回滾並提示。
  function onCardClick(e) {
    var btn = e.target && e.target.closest ? e.target.closest(".prep-status") : null;
    if (!btn) return;
    var schoolId = btn.getAttribute("data-school");
    var itemId = btn.getAttribute("data-item");
    var prev = btn.getAttribute("data-status") || "todo";
    var next = cycleStatus(prev);
    progress[schoolId + "|" + itemId] = next;
    renderCards();
    fetch(API_BASE + "/api/prep/progress", {
      method: "PUT", credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schoolId: schoolId, itemId: itemId, status: next })
    }).then(function (res) {
      if (!res.ok) throw new Error("put:" + res.status);
    }).catch(function () {
      progress[schoolId + "|" + itemId] = prev;
      renderCards();
      setMsg(STR.saveFailed, true);
    });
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
      subscription = (me.data && me.data.subscription) || null;
      return Promise.all([
        fetchJson(SCHOOLS_URL).catch(function () { return { schools: [] }; }),
        fetchJson(PREP_URL).catch(function () { return { schools: [] }; }),
        fetch(API_BASE + "/api/prep/progress", { credentials: "include" })
          .then(function (res) { if (!res.ok) throw new Error("progress:" + res.status); return res.json(); })
          .catch(function () { setMsg(STR.error, true); return null; })
      ]).then(function (results) {
        var schoolsDoc = results[0] || { schools: [] };
        var prepDoc = results[1] || { schools: [] };
        var prog = results[2];
        var schools = schoolsDoc.schools || [];
        schools.forEach(function (s) { schoolsById[s.id] = s; });
        (prepDoc.schools || []).forEach(function (entry) { prepBySchool[entry.schoolId] = entry; });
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
        renderCards();
        renderTimeline();
        fillTopicFilters();
        renderTopics();
        var dashboard = $("prep-dashboard");
        if (dashboard) dashboard.hidden = false;
        wrap.hidden = false;
      });
    }).catch(function () {
      var loadingEl2 = $("prep-loading");
      if (loadingEl2) loadingEl2.hidden = true;
      setMsg(STR.error, true);
    });
  }

  var cardsHost = $("prep-cards");
  if (cardsHost) cardsHost.addEventListener("click", onCardClick);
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
        "copiesTemplate": ui["prepCopies"](12345).replace("12345", "{n}"),
        "wordLimitTemplate": ui["prepWordLimit"](12345).replace("12345", "{n}"),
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
.prep-card { border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px; margin: 16px 0; background: #fff; }
.prep-card-title { margin: 0 0 4px; font-size: 1.15rem; }
.prep-card-meta { color: #64748b; font-size: 0.9rem; margin: 0 0 8px; }
.prep-progress { display: flex; align-items: center; gap: 10px; margin: 10px 0; }
.prep-bar { flex: 1; height: 8px; background: #e2e8f0; border-radius: 4px; overflow: hidden; }
.prep-bar-fill { height: 100%; background: #1a56db; }
.prep-progress-text { font-size: 0.9rem; color: #334155; white-space: nowrap; }
.prep-next { font-size: 0.95rem; margin: 8px 0; }
.prep-materials { list-style: none; padding: 0; margin: 8px 0 0; }
.prep-item { display: flex; gap: 10px; align-items: flex-start; padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-status { flex-shrink: 0; border: 1px solid #cbd5e1; background: #fff; border-radius: 999px; padding: 4px 12px; font-size: 0.85rem; cursor: pointer; }
.prep-st-todo { color: #475569; }
.prep-st-doing { color: #92400e; border-color: #f59e0b; background: #fffbeb; }
.prep-st-done { color: #166534; border-color: #22c55e; background: #f0fdf4; }
.prep-item-name { font-weight: 600; }
.prep-item-meta { font-size: 0.85rem; color: #64748b; margin-top: 2px; }
.prep-item-notes { font-size: 0.85rem; color: #475569; margin-top: 2px; }
.prep-timeline { list-style: none; padding: 0; }
.prep-timeline li { padding: 6px 0; border-top: 1px solid #f1f5f9; }
.prep-filters { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; margin: 10px 0; }
.prep-filters label { font-size: 0.9rem; color: #334155; }
.prep-topics { list-style: none; padding: 0; }
.prep-topic { padding: 10px 0; border-top: 1px solid #f1f5f9; }
.prep-topic-prompt { margin-top: 4px; }
.prep-topic-word { font-weight: 400; color: #64748b; font-size: 0.85rem; }
.prep-section-title { margin-top: 28px; }
</style>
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
    en_active = " active" if lang == "en" else ""
    zh_active = " active" if lang == "zh-Hant" else ""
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
<div class="container">
  <header>
    <div class="header-top">
      <div class="header-title-wrap">
        <h1>{html.escape(ui['prepTitle'])}</h1>
        <p>{html.escape(ui['prepDesc'])}</p>
        <div class="header-meta">
          <span>{html.escape(ui['lastUpdatedPrefix'] + updated)}</span>
        </div>
{render_top_nav(lang, "prep")}
      </div>
      <div class="header-side">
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
    </div>
  </header>

  <main class="sub-manage-box prep-box">
    <div id="prep-msg" class="sub-msg" role="status" aria-live="polite"></div>
    <p id="prep-loading" class="sub-desc">{html.escape(ui['subLoading'])}</p>
    <div id="prep-login-box" hidden>
      <p>{html.escape(ui['prepNotLoggedIn'])} {html.escape(ui['prepLoginPrompt'])}</p>
      <button type="button" class="btn-primary" id="sub-login-btn">{html.escape(ui['subLoginBtn'])}</button>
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
      <div id="prep-dashboard" hidden>
        <section>
          <h2 class="prep-section-title">{html.escape(ui['prepTimelineTitle'])}</h2>
          <ul id="prep-timeline" class="prep-timeline"></ul>
        </section>
        <section>
          <h2 class="prep-section-title">{html.escape(ui['prepSchoolsTitle'])}</h2>
          <div id="prep-cards"></div>
        </section>
        <section>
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
  </main>

  <footer class="disclaimer">
    {ui['footerHtml'](updated)}
  </footer>
</div>
{render_subscription_script(lang, ui)}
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
    </div>"""


def render_subscription_script(lang: str, ui: dict[str, Any]) -> str:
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
    js = (
        SUBSCRIPTION_JS.replace("__API_BASE__", API_BASE)
        .replace("__LANG__", lang)
        .replace("__PENDING_KEY__", PENDING_SUB_KEY)
        .replace("__STRINGS__", json.dumps(strings, ensure_ascii=False))
    )
    return "<script>\n" + js + "\n</script>"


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
    en_active = " active" if lang == "en" else ""
    zh_active = " active" if lang == "zh-Hant" else ""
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
<div class="container">
  <header>
    <div class="header-top">
      <div class="header-title-wrap">
        <h1>{html.escape(ui['subManageTitle'])}</h1>
        <p>{html.escape(ui['subManageDesc'])}</p>
        <div class="header-meta">
          <span>{html.escape(ui['lastUpdatedPrefix'] + updated)}</span>
        </div>
{render_top_nav(lang, "manage")}
      </div>
      <div class="header-side">
        <nav class="lang-switch" aria-label="Language Switcher">
          <a class="lang-btn{en_active}" href="{en_path}" hreflang="en">EN</a>
          <a class="lang-btn{zh_active}" href="{zh_path}" hreflang="zh-TW">繁中</a>
        </nav>
        <div class="header-auth">
          <button type="button" class="btn-secondary header-login-btn" id="header-login-btn">{html.escape(ui['headerSignIn'])}</button>
          <span id="header-account" class="header-account" hidden></span>
          <a id="header-manage-link" class="header-manage-link" href="{manage_path}" hidden>{html.escape(ui['headerMySub'])}</a>
        </div>
      </div>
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
{render_subscription_script(lang, ui)}
</body>
</html>
"""


def render_page(
    lang: str,
    schools_doc: dict[str, Any],
    excluded_doc: dict[str, Any] | None,
    schools_hash: str,
    assets_hash: str,
    today: date,
) -> str:
    ui = I18N_UI[lang]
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

    if excluded_doc and isinstance(excluded_doc.get("excluded"), list):
        sep = "; " if lang == "en" else "、"
        excl_html = sep.join(
            f'<strong>{html.escape(e.get("nameEn") if lang == "en" else e.get("name", ""))}</strong>'
            f'（{html.escape(e.get("reasonEn") if lang == "en" else e.get("reason", ""))}）'
            for e in excluded_doc["excluded"]
        )
    else:
        excl_html = html.escape(
            schools_doc.get("excludedNoteEn") if lang == "en" else schools_doc.get("excludedNote", "")
        )

    rows_html = "\n".join(render_school_row(s, lang, ui, today) for s in schools)

    legacy_redirect = ""
    if lang == "en":
        legacy_redirect = """<script>
(function () {
  var p = new URLSearchParams(window.location.search);
  var l = (p.get("lang") || "").trim();
  if (l === "zh-Hant" || l === "zh-TW" || l === "zh") {
    p.delete("lang");
    var q = p.toString();
    window.location.replace("/zh-tw/" + (q ? "?" + q : ""));
  }
})();
</script>
"""

    en_active = " active" if lang == "en" else ""
    zh_active = " active" if lang == "zh-Hant" else ""
    manage_href = "/manage/" if lang == "en" else "/zh-tw/manage/"
    home_href = "/" if lang == "en" else "/zh-tw/"
    about_href = "/about/" if lang == "en" else "/zh-tw/about/"
    hsp_href = "/tools/hsp-calculator/" if lang == "en" else "/zh-tw/tools/hsp-calculator/"
    coe_guide_href = "/guides/japan-mba-student-visa-coe/" if lang == "en" else "/zh-tw/guides/japan-mba-student-visa-coe/"
    exam_guide_href = "/guides/japan-mba-no-written-exam/" if lang == "en" else "/zh-tw/guides/japan-mba-no-written-exam/"
    prep_href = "/prep/" if lang == "en" else "/zh-tw/prep/"
    # Hero Pill Badge 只取追蹤年度（去掉「（動態更新）」等括號附註）。
    period_short = period.split("（")[0].split("(")[0].strip()
    if lang == "en":
        topbar_links = [
            (home_href, "Compare schools", True),
            (prep_href, "Prep", False),
            (coe_guide_href, "COE Guide", False),
            (exam_guide_href, "No Exam", False),
            (hsp_href, "HSP Calculator", False),
            (about_href, "About", False),
        ]
    else:
        topbar_links = [
            (home_href, "選校比較", True),
            (prep_href, "準備工作台", False),
            (coe_guide_href, "COE 指南", False),
            (exam_guide_href, "免筆試", False),
            (hsp_href, "HSP 試算", False),
            (about_href, "關於", False),
        ]
    topbar_links_html = "\n".join(
        f'      <a href="{href}"{" class=\"active\"" if active else ""}>{html.escape(label)}</a>'
        for href, label, active in topbar_links
    )

    return f"""<!DOCTYPE html>
<html lang="{ui['htmlLang']}" data-schools-hash="{schools_hash}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(ui['title'])}</title>
<meta name="description" content="{html.escape(ui['description'])}" />
<link rel="canonical" href="{ui['canonical']}" />
<link rel="alternate" hreflang="en" href="{BASE_URL}/" />
<link rel="alternate" hreflang="zh-TW" href="{BASE_URL}/zh-tw/" />
<link rel="alternate" hreflang="x-default" href="{BASE_URL}/" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{html.escape(ui['title'])}" />
<meta property="og:description" content="{html.escape(ui['description'])}" />
<meta property="og:url" content="{ui['canonical']}" />
<meta name="twitter:card" content="summary" />
<meta name="twitter:title" content="{html.escape(ui['title'])}" />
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
<nav class="topbar" aria-label="Primary Navigation">
  <a class="topbar-brand" href="{home_href}">Japan MBA DB</a>
  <div class="topbar-links">
{topbar_links_html}
  </div>
  <div class="topbar-right">
    <nav class="lang-switch" aria-label="Language Switcher">
      <a class="lang-btn{en_active}" href="/" hreflang="en">EN</a>
      <a class="lang-btn{zh_active}" href="/zh-tw/" hreflang="zh-TW">繁中</a>
    </nav>
    <div class="header-auth">
      <button type="button" class="btn-secondary header-login-btn" id="header-login-btn">{html.escape(ui['headerSignIn'])}</button>
      <span id="header-account" class="header-account" hidden></span>
      <a id="header-manage-link" class="header-manage-link" href="{manage_href}" hidden>{html.escape(ui['headerMySub'])}</a>
    </div>
  </div>
</nav>
<div class="container">
  <header class="hero">
    <div class="hero-badge">{html.escape(period_short)} · {html.escape(ui['heroBadgeUpdated'])} {html.escape(updated)}</div>
    <h1>{html.escape(ui['h1'])}</h1>
    <p>{html.escape(ui['desc'].format(total=len(schools)))}</p>
    <div class="hero-cta">
      <a class="btn-primary hero-cta-main" href="#filters">{html.escape(ui['heroCtaMain'])}</a>
      <button type="button" class="btn-secondary hero-cta-sub" id="hero-signin-btn">{html.escape(ui['heroSubscribe'])}</button>
      <a class="btn-secondary hero-cta-sub" id="hero-manage-cta" href="{manage_href}" hidden>{html.escape(ui['headerMySub'])}</a>
    </div>
    <div class="trust-strip">{html.escape(ui['trustBar'].format(total=len(schools), open_noexam=open_noexam, desig=desig_count))}</div>
  </header>

  <details class="hsp-accordion">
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
    </div>
    <div class="action-bar-right">
      <button type="button" class="btn-primary" id="subscribe-btn">{html.escape(ui['subscribeBtnLogin'])}</button>
      <a class="sub-manage-link" id="home-manage-link" href="{manage_href}" hidden>{html.escape(ui['manageLink'])}</a>
    </div>
    <span id="sub-btn-msg" class="sub-msg" role="status"></span>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th style="width:19%;">{html.escape(ui['thSchool'])}</th>
          <th style="width:15%;">{html.escape(ui['thDeadline'])}</th>
          <th style="width:16%;">{html.escape(ui['thExam'])}</th>
          <th style="width:15%;">{html.escape(ui['thCoe'])}</th>
          <th style="width:10%;">{html.escape(ui['thTuition'])}</th>
          <th style="width:11%;">{ui['thHsp']}</th>
          <th style="width:14%;">{html.escape(ui['thFocus'])}</th>
        </tr>
      </thead>
      <tbody id="tableBody">
{rows_html}
      </tbody>
    </table>
    <div id="emptyState" class="empty-state" style="display:none;">{html.escape(ui['emptyState'])}</div>
  </div>

  <p class="coe-note">{html.escape(ui['coeNotice'])}</p>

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
{render_subscription_script(lang, ui)}
</body>
</html>
"""


def build_sitemap(schools_doc: dict[str, Any], program_entries: list[tuple[str, str]]) -> str:
    lastmod = schools_doc.get("lastUpdated") or ""
    lastmod_tag = f"\n    <lastmod>{html.escape(lastmod)}</lastmod>" if lastmod else ""
    base_urls = [
        (f"{BASE_URL}/", lastmod),
        (f"{BASE_URL}/zh-tw/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-student-visa-coe/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-student-visa-coe/", lastmod),
        (f"{BASE_URL}/guides/japan-mba-no-written-exam/", lastmod),
        (f"{BASE_URL}/zh-tw/guides/japan-mba-no-written-exam/", lastmod),
        (f"{BASE_URL}/about/", lastmod),
        (f"{BASE_URL}/zh-tw/about/", lastmod),
        (f"{BASE_URL}/tools/hsp-calculator/", lastmod),
        (f"{BASE_URL}/zh-tw/tools/hsp-calculator/", lastmod),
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
    schools_hash = hashlib.sha256(schools_raw).hexdigest()[:8]

    css_bytes = (ROOT / "assets" / "css" / "main.css").read_bytes()
    js_bytes = (ROOT / "assets" / "js" / "main.js").read_bytes()
    assets_hash = hashlib.sha256(css_bytes + js_bytes).hexdigest()[:8]
    hsp_js_hash = hashlib.sha256((ROOT / "assets" / "js" / "hsp-calculator.js").read_bytes()).hexdigest()[:8]

    excluded_doc = None
    if EXCLUDED_PATH.exists():
        excluded_doc = json.loads(EXCLUDED_PATH.read_text(encoding="utf-8"))

    # 使用 schools.json 的 lastUpdated 作為 build 日期基準，確保同資料重跑 SSG 結果完全穩定
    updated_str = schools_doc.get("lastUpdated") or "2026-11-29"
    try:
        y, m, d = [int(x) for x in updated_str.split("-")]
        baseline_date = date(y, m, d)
    except Exception:
        baseline_date = datetime.now().date()

    (ROOT / "index.html").write_text(
        render_page("en", schools_doc, excluded_doc, schools_hash, assets_hash, baseline_date),
        encoding="utf-8",
    )

    zh_dir = ROOT / "zh-tw"
    zh_dir.mkdir(parents=True, exist_ok=True)
    (zh_dir / "index.html").write_text(
        render_page("zh-Hant", schools_doc, excluded_doc, schools_hash, assets_hash, baseline_date),
        encoding="utf-8",
    )

    # Phase 3: 兩篇雙語指南 + About / Methodology
    en_disc = I18N_UI["en"]["footerHtml"](updated_str)
    zh_disc = I18N_UI["zh-Hant"]["footerHtml"](updated_str)
    pages_to_write = [
        (ROOT / "guides" / "japan-mba-student-visa-coe" / "index.html", build_coe_guide("en", schools_doc, excluded_doc, assets_hash, en_disc)),
        (ROOT / "zh-tw" / "guides" / "japan-mba-student-visa-coe" / "index.html", build_coe_guide("zh-Hant", schools_doc, excluded_doc, assets_hash, zh_disc)),
        (ROOT / "guides" / "japan-mba-no-written-exam" / "index.html", build_no_exam_guide("en", schools_doc, assets_hash, en_disc)),
        (ROOT / "zh-tw" / "guides" / "japan-mba-no-written-exam" / "index.html", build_no_exam_guide("zh-Hant", schools_doc, assets_hash, zh_disc)),
        (ROOT / "about" / "index.html", build_about_page("en", schools_doc, assets_hash, en_disc)),
        (ROOT / "zh-tw" / "about" / "index.html", build_about_page("zh-Hant", schools_doc, assets_hash, zh_disc)),
        (ROOT / "tools" / "hsp-calculator" / "index.html", build_hsp_calculator_page("en", schools_doc, assets_hash, en_disc, hsp_js_hash)),
        (ROOT / "zh-tw" / "tools" / "hsp-calculator" / "index.html", build_hsp_calculator_page("zh-Hant", schools_doc, assets_hash, zh_disc, hsp_js_hash)),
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

    # Phase 4: 3 校一校一頁獨立專頁（嚴格檢查資料完整度）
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
                out_dir.write_text(build_program_page(s, schools_list, p_lang, assets_hash, disc), encoding="utf-8")
            program_sitemap_entries.append((f"{BASE_URL}/programs/{sid}/", lm))
            program_sitemap_entries.append((f"{BASE_URL}/zh-tw/programs/{sid}/", lm))

    (ROOT / "sitemap.xml").write_text(build_sitemap(schools_doc, program_sitemap_entries), encoding="utf-8")
    print(f"SSG_BUILD_OK: schools={len(schools_doc.get('schools', []))}, schools_hash={schools_hash}, assets_hash={assets_hash}")


if __name__ == "__main__":
    main()
