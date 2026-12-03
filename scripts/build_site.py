#!/usr/bin/env python3
"""
Vestential MBA 靜態網站產生器 (SSG)
- 讀取 data/schools.json 與 data/excluded_schools.json
- 產生獨立語系頁面：/index.html (en) 與 /zh-tw/index.html (zh-Hant)
- 產出包含真實 lastmod 之 sitemap.xml（不每次無關 Build 改寫為當天）
- 嚴格遵守 Unknown ≠ No、HSP/永住 2026-10-01 規則版本與 CNAME 保護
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

I18N_UI: dict[str, dict[str, Any]] = {
    "en": {
        "htmlLang": "en",
        "canonical": f"{BASE_URL}/",
        "title": "Japan MBA & MOT Programs | COE, Tuition & Admissions",
        "description": "Compare Japanese MBA and MOT programs for international students. Explore student visa COE eligibility, tuition, admission requirements and application deadlines.",
        "h1": "Japan MBA / MOT Program Database (Student Visa COE Eligible Only)",
        "desc": "Strictly filtered by eligibility to sponsor a Japanese Student Visa (COE). 100% online and non-COE evening/weekend programs are excluded. Regularly updated from official admission guidelines with deadlines, exam requirements, tuition, and HSP academic point references.",
        "lastUpdatedPrefix": "Last Updated: ",
        "periodPrefix": "Tracking: ",
        "kpiTotalLabel": "COE-Eligible / Potential Programs",
        "kpiTotalSub": "Japanese- and English-taught on-campus programs",
        "kpiOpenLabel": "Open Now & No Written Exam",
        "kpiUpdatedPrefix": "Data baseline: ",
        "kpiDesigLabel": "MOJ Designated Schools (+10 pts)",
        "kpiDesigSub": "Stackable with JP Graduate Degree (+10 pts)",
        "kpiHspLabel": "Max HSP Academic Points (Not Total Score)",
        "kpiHspVal": "45 pts",
        "kpiHspSub": "Professional 25 + JP Grad 10 + Designated 10",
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
        "h1": "日本留學 MBA / MOT 選校資料庫（僅收錄可申請學生簽證 COE 課程）",
        "desc": "本資料庫以「能否合法申請日本留學在留資格（COE）」為唯一收錄紅線，嚴格排除純線上通信制與明確不核發學生簽證之在職課程，定期追蹤各校官方招生簡章，提供最新招生時程、筆試門檻、學費與高度人才（HSP）學歷加分檢核。",
        "lastUpdatedPrefix": "最後更新日期：",
        "periodPrefix": "追蹤範圍：",
        "kpiTotalLabel": "收錄具 COE 資格／潛力課程",
        "kpiTotalSub": "涵蓋日語及全英語實體課程",
        "kpiOpenLabel": "尚可申請且免現場筆試",
        "kpiUpdatedPrefix": "資料基準日：",
        "kpiDesigLabel": "法務大臣指定校（+10 分）",
        "kpiDesigSub": "可與日本大學院修了 (+10) 合法疊加",
        "kpiHspLabel": "HSP 學歷加分上限（非總分）",
        "kpiHspVal": "45 分",
        "kpiHspSub": "專門職 25 + 日本學歷 10 + 指定校 10",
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
<div class="container">
  <header>
    <div class="header-top">
      <div class="header-title-wrap">
        <h1>{html.escape(ui['h1'])}</h1>
        <p>{html.escape(ui['desc'])}</p>
        <div class="header-meta">
          <span>{html.escape(ui['lastUpdatedPrefix'] + updated)}</span>
          <span>{html.escape(ui['periodPrefix'] + period) if period else ""}</span>
        </div>
{render_top_nav(lang, "home")}
      </div>
      <nav class="lang-switch" aria-label="Language Switcher">
        <a class="lang-btn{en_active}" href="/" hreflang="en">EN</a>
        <a class="lang-btn{zh_active}" href="/zh-tw/" hreflang="zh-TW">繁中</a>
      </nav>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">{html.escape(ui['kpiTotalLabel'])}</div>
      <div class="kpi-value">{len(schools)}</div>
      <div class="kpi-sub">{html.escape(ui['kpiTotalSub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">{html.escape(ui['kpiOpenLabel'])}</div>
      <div class="kpi-value">{open_noexam}</div>
      <div class="kpi-sub">{html.escape(ui['kpiUpdatedPrefix'] + updated)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">{html.escape(ui['kpiDesigLabel'])}</div>
      <div class="kpi-value">{desig_count}</div>
      <div class="kpi-sub">{html.escape(ui['kpiDesigSub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">{html.escape(ui['kpiHspLabel'])}</div>
      <div class="kpi-value">{html.escape(ui['kpiHspVal'])}</div>
      <div class="kpi-sub">{html.escape(ui['kpiHspSub'])}</div>
    </div>
  </div>

  <div class="hsp-box">{ui['hspBoxHtml']}</div>

  <div class="controls">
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
    <div class="control-group">
      <button type="button" class="btn-reset" id="resetBtn">{html.escape(ui['resetBtn'])}</button>
    </div>
  </div>

  <div class="result-bar">
    <span id="resultCount">{html.escape(ui['resultCount'](len(schools)))}</span>
    <span>{html.escape(ui['coeNotice'])}</span>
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

  <div class="exclude-note">
    <h2>{html.escape(ui['excludeTitle'])}</h2>
    <p>{excl_html}</p>
  </div>

  <footer class="disclaimer">
    {ui['footerHtml'](updated)}
  </footer>
</div>
<script src="/assets/js/main.js?v={assets_hash}" defer></script>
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
