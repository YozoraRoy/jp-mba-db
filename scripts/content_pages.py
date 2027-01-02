#!/usr/bin/env python3
"""
Phase 3 雙語內容頁面產生器（COE 指南、免現場筆試比較、About / Methodology）
所有招生事實均嚴格來自 data/schools.json、data/excluded_schools.json 與官方來源。
"""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta, timezone
from typing import Any

BASE_URL = "https://mba.vestential.com"


def format_deadline_date(school: dict[str, Any], date_str: str, is_en: bool) -> str:
    """Issue #108：裸日期加性質註記（未標籤 = 出願截止，不加註）。"""
    kinds = school.get("deadlineKinds")
    kind = kinds.get(date_str) if isinstance(kinds, dict) else None
    if kind == "documents-arrive":
        return date_str + (" (documents must arrive)" if is_en else "（正本必着）")
    if kind == "overseas-arrive":
        return date_str + (" (overseas arrive / Japan postmark)" if is_en else "（國外必着／國內消印）")
    return date_str


def render_article_shell(
    *,
    lang: str,
    en_path: str,
    zh_path: str,
    title: str,
    description: str,
    h1: str,
    subtitle: str,
    updated: str,
    body_html: str,
    disclaimer_html: str,
    assets_hash: str,
    extra_script: str = "",
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    canonical = f"{BASE_URL}{en_path if lang == 'en' else zh_path}"
    en_url = f"{BASE_URL}{en_path}"
    zh_url = f"{BASE_URL}{zh_path}"
    updated_label = f"Last Updated: {updated}" if lang == "en" else f"最後更新日期：{updated}"

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}" />
<link rel="canonical" href="{canonical}" />
<link rel="alternate" hreflang="en" href="{en_url}" />
<link rel="alternate" hreflang="zh-TW" href="{zh_url}" />
<link rel="alternate" hreflang="x-default" href="{en_url}" />
<meta property="og:type" content="article" />
<meta property="og:title" content="{html.escape(title)}" />
<meta property="og:description" content="{html.escape(description)}" />
<meta property="og:url" content="{canonical}" />
<meta name="twitter:card" content="summary" />
<meta name="twitter:title" content="{html.escape(title)}" />
<meta name="twitter:description" content="{html.escape(description)}" />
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
{topbar_html}
<div class="container">
  <header>
    <h1>{html.escape(h1)}</h1>
    <p>{html.escape(subtitle)}</p>
    <div class="header-meta">
      <span>{html.escape(updated_label)}</span>
      <span>{"2027 Academic Year Reference" if lang == "en" else "適用年度：2027 年度入學參考"}</span>
    </div>
  </header>

  <main class="article-wrap">
{body_html}
  </main>

  <footer class="disclaimer">
    {disclaimer_html}
  </footer>
</div>
{extra_script}
{auth_script}
</body>
</html>
"""


def _field(s: dict[str, Any], key: str, lang: str) -> str:
    if lang == "en" and isinstance(s.get("en"), dict) and key in s["en"]:
        val = s["en"][key]
    else:
        val = s.get(key)
    if val is None or str(val).strip() == "":
        return "Not confirmed" if lang == "en" else "未確認"
    return str(val)


def build_coe_guide(
    lang: str,
    schools_doc: dict[str, Any],
    excluded_doc: dict[str, Any] | None,
    assets_hash: str,
    disclaimer_html: str,
    topbar_html: str = "",
    auth_script: str = ""
) -> str:
    schools = schools_doc.get("schools", [])
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    confirmed = [s for s in schools if s.get("coe") == "confirmed"]
    check_list = [s for s in schools if s.get("coe") == "check"]
    excluded = (excluded_doc or {}).get("excluded", [])

    def rows_for(items: list[dict[str, Any]]) -> str:
        out = []
        for s in items:
            name = html.escape(_field(s, "name", lang))
            coe_text = html.escape(_field(s, "coeText", lang))
            src = s.get("sourceUrl") or ""
            link = f'<a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">Official ↗</a>' if src else ("Not confirmed" if lang == "en" else "未確認")
            out.append(f"<tr><td><strong>{name}</strong></td><td>{coe_text}</td><td>{link}</td></tr>")
        return "\n".join(out)

    excl_items = "\n".join(
        f"<li><strong>{html.escape(e.get('nameEn') if lang == 'en' else e.get('name', ''))}</strong>: {html.escape(e.get('reasonEn') if lang == 'en' else e.get('reason', ''))}</li>"
        for e in excluded
    )

    if lang == "en":
        body = f"""
<h2>1. Can You Get a Japanese Student Visa (COE) for an MBA?</h2>
<p>Yes—provided you enroll in a qualifying on-campus degree program where the university sponsors your <strong>Certificate of Eligibility (COE)</strong> for "Student" residence status. A COE is issued by Japan's Immigration Services Agency (ISA) through the admitting university before you apply for a visa at a Japanese embassy or consulate abroad.</p>

<h2>2. Full-Time vs. Evening, Weekend &amp; Online Programs</h2>
<p>Visa sponsorship must be verified <strong>per specific program track</strong>, not merely by university brand. Under Japanese immigration practice, 100% online/correspondence programs cannot sponsor a Student Visa. Many evening or weekend tracks geared toward domestic working professionals also decline COE sponsorship, though certain universities explicitly support COE for designated tracks or require prior confirmation.</p>

<h2>3. Programs with Official COE Confirmation ({len(confirmed)} Programs)</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>Program</th><th>COE Policy (From Guidelines)</th><th>Source</th></tr></thead>
<tbody>{rows_for(confirmed)}</tbody>
</table>
</div>

<h2>4. Programs Requiring Advance COE Confirmation ({len(check_list)} Programs)</h2>
<p>For programs marked as "Confirm COE in Advance," guidelines either do not explicitly mention overseas COE filings (common at national universities) or feature evening/satellite formats. Contact the admissions office before paying application fees.</p>
<div class="table-wrap article-table">
<table>
<thead><tr><th>Program</th><th>Confirmation Notes</th><th>Source</th></tr></thead>
<tbody>{rows_for(check_list)}</tbody>
</table>
</div>

<h2>5. Excluded Programs (Verified Non-COE)</h2>
<ul>{excl_items}</ul>

<h2>6. Official Sources &amp; Checklist for Overseas Applicants</h2>
<ul>
<li><a href="https://www.moj.go.jp/isa/applications/status/student.html" target="_blank" rel="noopener noreferrer">Immigration Services Agency of Japan: Student Status</a></li>
<li><a href="https://www.studyinjapan.go.jp/en/planning/academic-visa/" target="_blank" rel="noopener noreferrer">JASSO / Study in Japan: Visa &amp; Residence Procedures</a></li>
<li>Confirm whether a Feb/Mar admission announcement leaves enough time (typically 1.5–3 months) for April COE issuance.</li>
<li>Step-by-step COE process, who applies and official timelines: <a href="/guides/coe-student-visa/">Japan COE &amp; student visa guide</a>.</li>
<li>Return to the <a href="/">full searchable Japan MBA / MOT database</a>.</li>
</ul>
"""
        return render_article_shell(
            lang="en",
            en_path="/guides/japan-mba-student-visa-coe/",
            zh_path="/zh-tw/guides/japan-mba-student-visa-coe/",
            title="Japan MBA Student Visa (COE) Eligibility Guide (2027)",
            description="Understand which Japanese MBA and MOT programs sponsor a Student Visa (COE), differences between full-time and evening tracks, and official ISA sources.",
            h1="Japan MBA & MOT Student Visa (COE) Eligibility Guide",
            subtitle="Compiled strictly from official university admission guidelines, ISA student status rules, and our verified program dataset.",
            updated=updated,
            body_html=body,
            disclaimer_html=disclaimer_html,
            assets_hash=assets_hash,
            topbar_html=topbar_html,
            auth_script=auth_script,
        )

    body = f"""
<h2>1. 讀日本 MBA 可以申請留學簽證（COE）嗎？</h2>
<p>可以，前提是您必須錄取具備實體修業型態、且學校願意代理申請<strong>在留資格認定證明書（Certificate of Eligibility，簡稱 COE）</strong>的正規學程。海外申請者須先由錄取大學向日本出入國在留管理廳取得 COE，再憑 COE 至當地日本駐外館處換發「留學」簽證。</p>

<h2>2. 全日制 vs. 夜間、週末與通信制課程的收錄判斷</h2>
<p>能否辦理 COE 必須<strong>依各別 Program / Track 判斷</strong>，不能只看學校名稱，也不能一概認定所有夜間或週末課程皆不符合 COE：</p>
<ul>
<li><strong>純線上／通信制課程</strong>：依法無法以「留學」在留資格赴日，一律不收錄。</li>
<li><strong>明確不發 COE 之夜間／週末在職班</strong>：多數僅招收已持有日本長期簽證的在職人士，不代辦海外 COE。</li>
<li><strong>日間全日制或設有留學生專班（如立命館 RJ 方式）</strong>：明確支援海外 COE 申請。</li>
</ul>

<h2>3. 官方明確可辦 COE 課程一覽（共 {len(confirmed)} 筆）</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>學校與專攻</th><th>COE 簽證機制說明</th><th>官方來源</th></tr></thead>
<tbody>{rows_for(confirmed)}</tbody>
</table>
</div>

<h2>4. 需事前發信確認 COE 課程（共 {len(check_list)} 筆）</h2>
<p>標示「需事前確認」代表簡章未明載海外 COE 代理程序（常見於國立大學共通簡章）或採平日夜間／週末衛星教室授課，報考繳費前務必先發信向事務室確認。</p>
<div class="table-wrap article-table">
<table>
<thead><tr><th>學校與專攻</th><th>確認重點</th><th>官方來源</th></tr></thead>
<tbody>{rows_for(check_list)}</tbody>
</table>
</div>

<h2>5. 本資料庫明確排除之無 COE 課程</h2>
<ul>{excl_items}</ul>

<h2>6. 官方參考來源與海外申請者確認清單</h2>
<ul>
<li><a href="https://www.moj.go.jp/isa/applications/status/student.html" target="_blank" rel="noopener noreferrer">日本出入國在留管理廳：在留資格「留学」官方說明</a></li>
<li><a href="https://www.studyinjapan.go.jp/ja/planning/academic-visa/" target="_blank" rel="noopener noreferrer">JASSO / Study in Japan：日本留學簽證申請指南</a></li>
<li>冬季 2 月放榜、4 月入學的梯次，辦理 COE 約需 1.5～3 個月，報考前請確認校方是否有短期滯在銜接或延後報到措施。</li>
<li>COE 申請步驟、誰來申請與官方時程：<a href="/zh-tw/guides/coe-student-visa/">日本留學 COE 與學生簽證流程全解</a>。</li>
<li>返回 <a href="/zh-tw/">日本留學 MBA / MOT 選校資料庫首頁</a> 篩選所有學校。</li>
</ul>
"""
    return render_article_shell(
        lang="zh-Hant",
        en_path="/guides/japan-mba-student-visa-coe/",
        zh_path="/zh-tw/guides/japan-mba-student-visa-coe/",
        title="日本 MBA 留學簽證（COE）申請條件與學校清單（2027）",
        description="完整解析日本 MBA／MOT 留學簽證 COE 資格、全日制與夜間週末班差異，並彙整官方確認可辦 COE 與須事前確認的學校清單。",
        h1="日本 MBA / MOT 留學簽證（COE）申請條件指南",
        subtitle="依據日本出入國在留管理廳規定、JASSO 官方資訊與各大學院 2027 年度招生簡章整理。",
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
    )


def build_no_exam_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    topbar_html: str = "",
    auth_script: str = ""
) -> str:
    schools = schools_doc.get("schools", [])
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    no_exam_working = [s for s in schools if (s.get("examWorking") or s.get("exam")) == "no"]
    yes_exam_working = [s for s in schools if (s.get("examWorking") or s.get("exam")) == "yes"]

    def rows_for(items: list[dict[str, Any]]) -> str:
        out = []
        for s in items:
            name = html.escape(_field(s, "name", lang))
            exam_text = html.escape(_field(s, "examText", lang))
            src = s.get("sourceUrl") or ""
            link = f'<a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">Official ↗</a>' if src else ("Not confirmed" if lang == "en" else "未確認")
            out.append(f"<tr><td><strong>{name}</strong></td><td>{exam_text}</td><td>{link}</td></tr>")
        return "\n".join(out)

    if lang == "en":
        body = f"""
<h2>1. What Does "No On-site Written Exam" Actually Mean?</h2>
<p>In Japanese MBA/MOT admissions, waiving the on-site written exam does <strong>not</strong> mean zero evaluation or no essays. Admission methods must be carefully distinguished:</p>
<ul>
<li><strong>No On-site Written Exam</strong>: You do not sit for a timed written test at a campus exam hall.</li>
<li><strong>Pre-submitted Essay / Research Plan</strong>: Almost all programs require statements of purpose, essays, or a 2,000-character research/case paper submitted beforehand (e.g., Kyushu QBS, Tsukuba MBA-IB).</li>
<li><strong>Online Interview vs. On-site Interview</strong>: English programs (Hitotsubashi ICS, IUJ, GLOBIS, Kyoto i-MBA) and select Japanese tracks (Yamaguchi MOT, Chuo CBS under distance rules, Kyushu QBS with qualifying English scores) allow online interviews; others (Waseda WBS, Meiji MBS, Kitakyushu K²BS) require or default to on-campus interviews unless specified.</li>
</ul>

<h2>2. Japanese vs. English-Taught Track Differences</h2>
<p><strong>English-taught MBAs</strong> generally follow global business school screening (document screening, essays, recommendation letters, English proficiency, GMAT/GRE where required, and online interviews). <strong>Japanese-taught MBAs</strong> vary by applicant track: working-professional tracks often waive timed written exams in favor of essays + interviews, while general academic tracks more frequently retain written exams.</p>

<h2>3. Programs Waiving On-site Written Exam (Working Track: {len(no_exam_working)} Programs)</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>Program</th><th>Screening, Pre-submitted Essays &amp; Interview Format</th><th>Source</th></tr></thead>
<tbody>{rows_for(no_exam_working)}</tbody>
</table>
</div>

<h2>4. Programs Requiring On-site Written Exam / Essay ({len(yes_exam_working)} Programs)</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>Program</th><th>Exam Requirements</th><th>Source</th></tr></thead>
<tbody>{rows_for(yes_exam_working)}</tbody>
</table>
</div>

<p>Use the <em>Applicant Track</em> and <em>Written Exam Requirement</em> filters on the <a href="/">main database page</a> to narrow down your exact eligibility.</p>
"""
        return render_article_shell(
            lang="en",
            en_path="/guides/japan-mba-no-written-exam/",
            zh_path="/zh-tw/guides/japan-mba-no-written-exam/",
            title="Japan MBA Without Written Exam | Screening & Interview Guide (2027)",
            description="Compare Japanese MBA and MOT programs with no on-site written exam. Understand pre-submitted essays, online vs. on-campus interviews, and working track rules.",
            h1="Japan MBA & MOT Without On-Site Written Exam: 2027 Comparison",
            subtitle="Distinguishing no written exam, pre-submitted essays, and online vs. on-campus interviews from verified guidelines.",
            updated=updated,
            body_html=body,
            disclaimer_html=disclaimer_html,
            assets_hash=assets_hash,
            topbar_html=topbar_html,
            auth_script=auth_script,
        )

    body = f"""
<h2>1. 「免現場筆試」不等於「免考試或免寫論文」</h2>
<p>在日本 MBA / MOT 招生制度中，必須嚴格區分以下五種選考型態，不能將「免現場筆試」誤解為只需交履歷即可入學：</p>
<ul>
<li><strong>免現場筆試（No On-site Written Exam）</strong>：不須親自到考場參加限時專業科目筆試或現場小論文。</li>
<li><strong>事前提交課題論文／研究計畫（Pre-submitted Essay）</strong>：多數學校仍要求事先繳交 2,000 字課題論文、研究計畫或英文 Essay（例如九州大學 QBS、筑波大學 MBA-IB）。</li>
<li><strong>線上面試（Online Interview）vs. 到校實體面試（On-site Interview）</strong>：全英語課程（一橋 ICS、IUJ、GLOBIS、京都 i-MBA）及部分日語課程（山口 MOT、符合條件之九州 QBS 與中央 CBS）可採線上面試；早稻田 WBS、明治 MBS 等則以到校面試為主。</li>
</ul>

<h2>2. 社會人 vs. 一般進學者、日語 vs. 全英語招生差異</h2>
<p><strong>全英語 MBA</strong> 普遍採歐美商學院書審（Essay、推薦信、英語檢定、部分需 GMAT/GRE）搭配線上面試，幾乎皆無現場筆試。<strong>日語授課 MBA</strong> 則高度依「報考身分」而異：具備 2～3 年以上工作經驗的「社會人組」常免除現場筆試（如法政 IM AO 組、北九州 K²BS 社會人組），而「一般進學者組」則較常保留現場小論文或專業筆試。</p>

<h2>3. 社會人組免現場筆試學校一覽（共 {len(no_exam_working)} 筆）</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>學校與專攻</th><th>實際選考內容（書審、事前課題與面試形式）</th><th>官方來源</th></tr></thead>
<tbody>{rows_for(no_exam_working)}</tbody>
</table>
</div>

<h2>4. 須現場筆試／小論文學校一覽（共 {len(yes_exam_working)} 筆）</h2>
<div class="table-wrap article-table">
<table>
<thead><tr><th>學校與專攻</th><th>筆試與面試規定</th><th>官方來源</th></tr></thead>
<tbody>{rows_for(yes_exam_working)}</tbody>
</table>
</div>

<p>歡迎回到 <a href="/zh-tw/">日本留學 MBA / MOT 選校資料庫首頁</a>，搭配「報考身分」與「現場筆試要求」雙重篩選您的目標學校。</p>
"""
    return render_article_shell(
        lang="zh-Hant",
        en_path="/guides/japan-mba-no-written-exam/",
        zh_path="/zh-tw/guides/japan-mba-no-written-exam/",
        title="日本 MBA 免現場筆試學校比較｜事前論文、線上面試與選考方式（2027）",
        description="整理免現場筆試的日本 MBA／MOT 學校，詳細區分事前課題論文、線上面試與到校面試要求，並比較社會人與一般進學者差異。",
        h1="日本 MBA / MOT 免現場筆試學校比較指南",
        subtitle="依各校最新官方招生簡章整理，明確區分免現場筆試、事前課題與線上／實體面試要求。",
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
    )


def build_excluded_programs_page(lang, schools_doc, excluded_doc, assets_hash, disclaimer_html, topbar_html="", auth_script=""):
    """Issue #173: excluded (non-COE) programs on their own page."""
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    excluded = (excluded_doc or {}).get("excluded", [])
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    items = "\n".join(
        f"<li><strong>{html.escape(e.get('nameEn') if is_en else e.get('name',''))}</strong>"
        f" — {html.escape(e.get('reasonEn') if is_en else e.get('reason',''))}</li>"
        for e in excluded if isinstance(e, dict))
    if not items:
        items = f"<li>{html.escape(schools_doc.get('excludedNoteEn') if is_en else schools_doc.get('excludedNote',''))}</li>"
    back = (f'<p><a href="{prefix}/programs/">← {"Back to program comparison" if is_en else "回上一頁：選校比較"}</a>'
            f' · <a href="{prefix}/">{"Home" if is_en else "回首頁"}</a></p>')
    if is_en:
        body = back + f"""
<h2>Why these programs are excluded</h2>
<p>This database only lists programs that can support a Japanese Student Visa (COE) application, or whose COE status is flagged for advance confirmation. The commonly asked-about programs below do not sponsor a Student Visa (COE) — for example 100% online/correspondence, evening/weekend working-professional tracks, or tracks whose guidelines state overseas COE filing is not supported — so they are not included in the comparison table. Always confirm with the university's latest official guidelines before applying.</p>
<ul>
{items}
</ul>
""" + back
        return render_article_shell(lang="en", en_path="/guides/excluded-programs/", zh_path="/zh-tw/guides/excluded-programs/",
            title="Excluded Programs (No Student Visa COE) | Japan MBA Database",
            description="Programs excluded from this Japan MBA/MOT database because they do not sponsor a Japanese Student Visa (COE), with reasons per program.",
            h1="Excluded Programs (Do Not Sponsor Japanese Student Visa COE)",
            subtitle="Commonly asked-about programs not included in the comparison table, and why.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html, assets_hash=assets_hash,
            topbar_html=topbar_html, auth_script=auth_script)
    body = back + f"""
<h2>為什麼未收錄</h2>
<p>本資料庫僅收錄可支援日本留學簽證（COE）申請、或 COE 狀態標示需事前確認之課程。以下常見被詢問的課程不核發／不代辦留學簽證（COE）——例如純線上／通信制、夜間／週末在職專班，或簡章明示不支援海外 COE 申請者——因此未列入選校比較表。報考前請務必以各校最新官方募集要項為準。</p>
<ul>
{items}
</ul>
""" + back
    return render_article_shell(lang="zh-Hant", en_path="/guides/excluded-programs/", zh_path="/zh-tw/guides/excluded-programs/",
        title="未收錄排除課程（不核發留學簽證 COE）｜日本 MBA／MOT 選校資料庫",
        description="本資料庫未收錄之常見排除課程清單：不核發日本留學簽證（COE）之課程與逐項原因。",
        h1="本資料庫「未收錄」之常見排除課程（不核發日本留學簽證 COE）",
        subtitle="常見被詢問但未列入選校比較表的課程，及其排除原因。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html, assets_hash=assets_hash,
        topbar_html=topbar_html, auth_script=auth_script)


def build_about_page(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    topbar_html: str = "",
    auth_script: str = ""
) -> str:
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    total = len(schools_doc.get("schools", []))

    if lang == "en":
        body = f"""
<h2>1. Project Mission &amp; COE Inclusion Policy</h2>
<p><strong>Vestential MBA</strong> (<a href="https://mba.vestential.com/">mba.vestential.com</a>) is a bilingual, open-access database tracking <strong>{total} Japanese MBA and MOT programs</strong>. COE status is checked and labeled <strong>per program</strong>: programs with officially confirmed Student Visa (COE) sponsorship are marked as such, programs whose guidelines do not explicitly confirm overseas COE filing are flagged for advance confirmation, and verified non-COE programs (e.g. 100% online tracks) are explicitly excluded.</p>

<h2>2. Data Collection &amp; Verification Pipeline</h2>
<ul>
<li><strong>Official University Sources</strong>: Every program entry links directly to the university's official admissions page or verified guideline PDF.</li>
<li><strong>Weekly Automated Crawl &amp; SHA-256 Change Detection</strong>: A scheduled crawler checks official pages every Monday and compares SHA-256 hashes to detect newly published admission guidelines.</li>
<li><strong>AI-Assisted Extraction + Human-in-the-Loop Review</strong>: Changed PDFs are parsed with Gemini multimodal models into structured bilingual JSON, followed by mandatory human Pull Request review before anything is published.</li>
<li><strong>Static Site Generation (SSG)</strong>: Verified JSON is compiled into static English (<code>/</code>) and Traditional Chinese (<code>/zh-tw/</code>) pages hosted on GitHub Pages with zero backend servers.</li>
</ul>

<h2>3. Data Integrity &amp; Regulatory References</h2>
<ul>
<li><strong>Unknown ≠ No</strong>: Any missing, null, or unconfirmed field is displayed as <em>Not confirmed</em>—never assumed to mean "No" or "Ineligible".</li>
<li><strong>Estimated Ratios</strong>: Where official entrance ratios are unavailable, reference estimates are clearly labeled and never fabricated.</li>
<li><strong>HSP &amp; PR Rules</strong>: Academic point caps (max 45 pts) are kept strictly distinct from HSP total points (70/80 pts). Permanent Residency guidance reflects the <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">ISA Oct 1, 2026 guideline revision</a>.</li>
</ul>

<h2>4. Third-Party Disclaimer &amp; Contact</h2>
<p>This website is an independent third-party compilation and is <strong>not endorsed by or affiliated with any Japanese university or the Immigration Services Agency of Japan</strong>. Always verify details against official university guidelines before applying, and consult a licensed Japanese <strong>Gyoseishoshi (Administrative Scrivener)</strong> for individual visa or legal advice.</p>
<p>For corrections, missing programs, or feedback, please email <a href="mailto:mba@vestential.com">mba@vestential.com</a>.</p>
<p>See <a href="/updates/">Updates &amp; New Features</a> for the latest features and data changes on this site.</p>
"""
        return render_article_shell(
            lang="en",
            en_path="/about/",
            zh_path="/zh-tw/about/",
            title="About & Methodology | Vestential Japan MBA Database",
            description="Learn how Vestential MBA verifies Japanese MBA/MOT Student Visa (COE) eligibility, tracks official PDFs with SHA-256, and maintains human-reviewed bilingual data.",
            h1="About & Data Methodology",
            subtitle="How we verify official Japanese MBA/MOT admission guidelines, COE eligibility, and HSP rules.",
            updated=updated,
            body_html=body,
            disclaimer_html=disclaimer_html,
            assets_hash=assets_hash,
            topbar_html=topbar_html,
            auth_script=auth_script,
        )

    body = f"""
<h2>1. 專案目標與 COE 收錄紅線</h2>
<p><strong>Vestential MBA</strong>（<a href="https://mba.vestential.com/zh-tw/">mba.vestential.com</a>）是一個專為赴日留學規劃設計的雙語選校資料庫，目前收錄 <strong>{total} 個日本 MBA / MOT 學程</strong>。本專案逐校查核並標示「<strong>日本留學簽證（COE）代辦狀態</strong>」：官方確認可辦者明確標示、簡章未明載海外 COE 程序者標示需事前確認，經查證不發放學生簽證者（如純線上通信制）明確排除。</p>

<h2>2. 資料取得、自動追蹤與人工審核流程</h2>
<ul>
<li><strong>官方來源為本</strong>：每筆學校資料皆附上大學官方招生入口網址，以各校當年度正式募集要項 PDF 為準。</li>
<li><strong>每週排程巡檢與 SHA-256 變更偵測</strong>：每週一自動巡檢各校招生頁，透過 SHA-256 雜湊比對偵測簡章是否改版更新。</li>
<li><strong>Gemini AI 協助解析＋Human-in-the-loop 人工審核</strong>：僅針對有變動的簡章由 Gemini 解析為中英雙語結構化 JSON，並搭配科系防呆檢查，最終必須經維護者人工審核 Pull Request 才會發布上線。</li>
<li><strong>純靜態架構（SSG）</strong>：由建置腳本產生英文（<code>/</code>）與繁體中文（<code>/zh-tw/</code>）獨立靜態頁面託管於 GitHub Pages，無後端資料庫、不存放金鑰。</li>
</ul>

<h2>3. 資料可信度與法規更新原則</h2>
<ul>
<li><strong>Unknown ≠ No</strong>：任何無官方來源或尚未確認的欄位皆明確標示為「未確認」，絕不推測或自動轉為「否／不符合」。</li>
<li><strong>HSP 與永住規則版本管理</strong>：明確區分「學歷加分上限 45 分」與「HSP 總積分門檻（70/80 分）」，並依 <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">日本出入國在留管理廳 2026/10/01 永住許可指引改定</a> 標示適用申請期間。</li>
</ul>

<h2>4. 第三方免責聲明與聯絡方式</h2>
<p>本網站為第三方資訊整理專案，<strong>不代表任何日本大學或日本出入國在留管理廳之官方立場或背書</strong>。報考前請務必以各大學當年度正式募集要項為準；涉及具體簽證申請或法律文書代理，請諮詢日本持牌<strong>「行政書士」</strong>。</p>
<p>若發現任何資料勘誤或希望補充收錄課程，歡迎來信：<a href="mailto:mba@vestential.com">mba@vestential.com</a>。</p>
<p>本站最新功能與資料異動請見<a href="/zh-tw/updates/">更新紀錄</a>。</p>
"""
    return render_article_shell(
        lang="zh-Hant",
        en_path="/about/",
        zh_path="/zh-tw/about/",
        title="關於本專案與資料方法論｜日本 MBA／MOT 選校資料庫",
        description="了解 Vestential MBA 如何逐校查核 COE 代辦狀態、透過 SHA-256 追蹤官方簡章 PDF，並結合人工審核 PR 維護雙語選校資料。",
        h1="關於本專案與資料方法論（Methodology）",
        subtitle="說明資料來源、SHA-256 變更偵測、人工審核流程與法規更新基準。",
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
    )


def safe_relative_href(href: Any) -> str | None:
    """Issue #49：updates.json 的 href 僅允許站內相對路徑。

    必須以單一 `/` 開頭（拒絕 `//` protocol-relative、`javascript:`、
    外部 URL 與含空白/控制字元者），否則回傳 None 不渲染連結。
    """
    if not isinstance(href, str):
        return None
    href = href.strip()
    if not href.startswith("/") or href.startswith("//") or "\\" in href:
        return None
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in href):
        return None
    return href


_UPDATE_CATEGORY_LABELS = {
    "feature": ("New Feature", "新功能"),
    "data": ("Data Update", "資料更新"),
    "ui": ("UX Improvement", "體驗優化"),
}


def build_updates_page(
    lang: str,
    updates_doc: dict[str, Any] | None,
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """Issue #49：雙語更新日誌／功能總覽頁（/updates/）。

    內容單一來源 data/updates.json 的 entries[]，依日期新到舊；
    檔案缺失或 entries 為空時仍生成頁面（功能速覽＋空狀態），零破壞性。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    entries = []
    if isinstance(updates_doc, dict) and isinstance(updates_doc.get("entries"), list):
        entries = [e for e in updates_doc["entries"] if isinstance(e, dict)]
    entries = sorted(entries, key=lambda e: str(e.get("date") or ""), reverse=True)

    overview_items = [
        (f"{prefix}/", "Compare Programs", "選校比較",
         "COE eligibility, tuition, exams, and deadlines for every program.",
         "逐校比較 COE 資格、學費、筆試面試與出願截止日。"),
        (f"{prefix}/manage/", "Deadline Alerts", "截止提醒",
         "Google sign-in subscriptions for T-30 / T-7 / T-1 deadline reminders.",
         "Google 登入訂閱 T-30／T-7／T-1 出願截止提醒。"),
        (f"{prefix}/tools/hsp-calculator/", "HSP Calculator", "HSP 試算",
         "Estimate Highly Skilled Professional academic points per program.",
         "試算各校高度人才（HSP）學歷積分上限。"),
        (f"{prefix}/prep/", "Prep Workspace", "準備工作台",
         "Material checklists, professor matching, and AI mock interviews.",
         "材料 checklist、教授配對與 AI 模擬口試集中一處。"),
    ]
    overview_html = "\n".join(
        f'<a href="{html.escape(href)}"><strong>{html.escape(title_en if is_en else title_zh)}</strong>'
        f'<span>{html.escape(desc_en if is_en else desc_zh)}</span></a>'
        for href, title_en, title_zh, desc_en, desc_zh in overview_items
    )

    cards = []
    for e in entries:
        category = str(e.get("category") or "")
        cat_label = _UPDATE_CATEGORY_LABELS.get(category, (category, category))[0 if is_en else 1]
        cat_class = category if category in _UPDATE_CATEGORY_LABELS else "ui"
        title = str((e.get("titleEn") if is_en else e.get("title")) or "")
        summary = str((e.get("summaryEn") if is_en else e.get("summary")) or "")
        href = safe_relative_href(e.get("hrefEn") if is_en else e.get("hrefZh"))
        link_html = ""
        if href:
            link_label = "Open feature →" if is_en else "前往功能 →"
            link_html = f'<p><a class="update-link" href="{html.escape(href)}">{html.escape(link_label)}</a></p>'
        cat_html = (
            f'<span class="update-cat update-cat-{html.escape(cat_class)}">{html.escape(cat_label)}</span>'
            if cat_label else ""
        )
        cards.append(
            '<article class="update-card">\n'
            f'<div class="update-meta"><span class="update-date">{html.escape(str(e.get("date") or ""))}</span>'
            f"{cat_html}</div>\n"
            f"<h3>{html.escape(title)}</h3>\n"
            f"<p>{html.escape(summary)}</p>\n"
            f"{link_html}</article>"
        )
    if not cards:
        empty_text = "No updates recorded yet." if is_en else "目前尚無更新紀錄。"
        cards.append(f'<p>{html.escape(empty_text)}</p>')

    overview_title = "Site Features at a Glance" if is_en else "本站主要功能速覽"
    timeline_title = "Update History" if is_en else "更新紀錄"
    body = (
        f"<h2>{html.escape(overview_title)}</h2>\n"
        f'<div class="updates-overview">\n{overview_html}\n</div>\n'
        f"<h2>{html.escape(timeline_title)}</h2>\n"
        + "\n".join(cards)
        + "\n"
    )

    if is_en:
        return render_article_shell(
            lang="en",
            en_path="/updates/",
            zh_path="/zh-tw/updates/",
            title="Updates & New Features | Vestential Japan MBA Database",
            description="Latest features and data updates on Vestential MBA: AI mock interviews, professor paper matching, the /prep/ workspace, and deadline alert subscriptions.",
            h1="Updates & New Features",
            subtitle="What is new on this site: feature launches and data updates, newest first.",
            updated=updated,
            body_html=body,
            disclaimer_html=disclaimer_html,
            assets_hash=assets_hash,
            topbar_html=topbar_html,
            auth_script=auth_script,
        )
    return render_article_shell(
        lang="zh-Hant",
        en_path="/updates/",
        zh_path="/zh-tw/updates/",
        title="更新紀錄與新功能｜日本 MBA／MOT 選校資料庫",
        description="Vestential MBA 最新功能與資料更新：AI 模擬口試、教授論文配對、/prep/ 申請準備工作台與截止提醒訂閱。",
        h1="更新紀錄與新功能",
        subtitle="本站功能上線與資料異動紀錄，依日期由新到舊排列。",
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
    )


def build_pro_page(
    lang: str,
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """Pro 預售登記頁（/pro/，2026-12-13 成長驗證）。

    誠實邊界：Pro 尚未開賣、不收費；本頁測意願登記與點擊，
    價格為預售假設價，正式開賣前以公告為準。免費功能維持免費。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    rows = [
        ("Deadline alerts (T-30/T-7/T-1)", "截止提醒（T-30/T-7/T-1）", "Free", "免費", "Free", "免費"),
        ("Program comparison & COE data", "選校比較與 COE 資料", "Free", "免費", "Free", "免費"),
        ("Prep checklists", "申請材料 checklist", "Free", "免費", "Free", "免費"),
        ("AI mock interviews", "AI 模擬口試", "1/day, 3/month", "每日 1 場、每月 3 場", "Higher quota", "額度加量"),
        ("Professor paper matching", "教授論文配對", "5/day", "每日 5 次", "Higher quota", "額度加量"),
        ("Essay topic bank & interview archive", "書類題目庫與面試題庫", "Basic", "基本版", "Full archive", "完整版"),
        ("Priority data updates", "資料優先更新通知", "—", "—", "Included", "包含"),
    ]
    rows_html = "\n".join(
        "<tr>"
        f"<td>{html.escape(feat_en if is_en else feat_zh)}</td>"
        f"<td>{html.escape(free_en if is_en else free_zh)}</td>"
        f"<td>{html.escape(pro_en if is_en else pro_zh)}</td>"
        "</tr>"
        for feat_en, feat_zh, free_en, free_zh, pro_en, pro_zh in rows
    )
    if is_en:
        body = f"""<h2>Free stays free</h2>
<p>Deadline alerts, program comparison, COE eligibility data, and prep checklists are free and will stay free. Pro is a planned paid tier for heavier prep usage during your application season.</p>
<h2>Planned Pro season pass</h2>
<p><strong>NT$1,990 per application season</strong> (pre-sale registration price, to be confirmed at launch). For reference, full-service study-abroad agencies in Taiwan typically charge NT$30,000–80,000 for Japan graduate applications; Pro is a self-serve tool, priced at a fraction of that.</p>
<table class="pro-table"><thead><tr><th>Feature</th><th>Free</th><th>Pro (planned)</th></tr></thead><tbody>
{rows_html}
</tbody></table>
<h2>Register your interest</h2>
<p>Pro is not on sale yet and no payment is taken on this page. Sign in and subscribe to the free deadline alerts; subscribers will be notified first when Pro opens, and your subscription tells us the demand is real.</p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
<p><a class="update-link" href="{prefix}/prep/">Open the prep workspace →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/pro/", zh_path="/zh-tw/pro/",
            title="Pro Season Pass (Pre-sale) | Vestential Japan MBA Database",
            description="Planned Pro tier for Japan MBA applicants: higher AI mock interview and professor matching quotas. Free deadline alerts stay free. Register interest via free subscription.",
            h1="Pro Season Pass — Pre-sale Registration",
            subtitle="Heavier prep quotas for your application season. Not on sale yet; register interest by subscribing free.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    body = f"""<h2>免費功能維持免費</h2>
<p>截止提醒、選校比較、COE 資格資料與申請材料 checklist 都是免費的，之後也維持免費。Pro 是規劃中的付費方案，給申請季需要大量練習的人。</p>
<h2>規劃中的 Pro 申請季包</h2>
<p><strong>NT$1,990／申請季</strong>（預售登記假設價，正式開賣以公告為準）。對照台灣日本研究所全包代辦約 NT$30,000–80,000，Pro 是自助工具，定價約為其零頭。</p>
<table class="pro-table"><thead><tr><th>功能</th><th>免費版</th><th>Pro（規劃中）</th></tr></thead><tbody>
{rows_html}
</tbody></table>
<h2>登記意願</h2>
<p>Pro 尚未開賣，本頁不收款。請先登入訂閱免費截止提醒；Pro 開放時訂閱者優先通知，你的訂閱本身就是需求驗證。</p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
<p><a class="update-link" href="{prefix}/prep/">前往申請準備工作台 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/pro/", zh_path="/zh-tw/pro/",
        title="Pro 申請季包（預售登記）｜日本 MBA／MOT 選校資料庫",
        description="規劃中的 Pro 付費方案：AI 模擬口試與教授配對額度加量。免費截止提醒維持免費，先訂閱登記意願。",
        h1="Pro 申請季包 — 預售登記",
        subtitle="申請季大量練習用的進階額度。尚未開賣，先免費訂閱登記意願。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


def build_timeline_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """日本 MBA/MOT 申請時程總表（/guides/japan-mba-application-timeline/）。

    表格由 schools.json deadlineDates 於 build 時生成，資料更新自動跟隨；
    無查證截止日的學校（stub）列為資料整理中，不捏造日期。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]
    dated: list[tuple[str, dict[str, Any]]] = []
    undated: list[dict[str, Any]] = []
    for s in schools:
        dates = [d for d in (s.get("deadlineDates") or []) if isinstance(d, str) and len(d) == 10]
        if dates:
            for d in dates:
                dated.append((d, s))
        else:
            undated.append(s)
    dated.sort(key=lambda x: x[0])

    def school_name(s: dict[str, Any]) -> str:
        if is_en:
            return str((s.get("en") or {}).get("name") or s.get("name") or "")
        return str(s.get("name") or "")

    def school_link(s: dict[str, Any]) -> str:
        sid = str(s.get("id") or "")
        name = html.escape(school_name(s))
        if sid in PROGRAM_PAGE_IDS:
            return f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        return name

    upcoming = [(d, s) for d, s in dated if d >= updated]
    past = [(d, s) for d, s in dated if d < updated]

    def table_html(items: list[tuple[str, dict[str, Any]]]) -> str:
        rows = "\n".join(
            f"<tr><td>{html.escape(format_deadline_date(s, d, is_en))}</td><td>{school_link(s)}</td>"
            f"<td>{html.escape(str(s.get('lang') or ''))}</td></tr>"
            for d, s in items
        )
        head = ("<tr><th>Deadline</th><th>Program</th><th>Language</th></tr>" if is_en
                else "<tr><th>出願截止</th><th>學校與專攻</th><th>授課語言</th></tr>")
        return f'<table class="pro-table"><thead>{head}</thead><tbody>\n{rows}\n</tbody></table>'

    undated_html = ""
    if undated:
        names = "、".join(school_link(s) for s in undated) if not is_en else ", ".join(school_link(s) for s in undated)
        label = "Programs with deadlines still being compiled" if is_en else "截止日資料整理中的課程"
        undated_html = f"<h2>{html.escape(label)}</h2>\n<p>{names}</p>\n"

    if is_en:
        body = f"""<p>Verified application deadlines for the {len(schools)} Japanese MBA/MOT programs in our database (COE sponsorship status is labeled per program), generated from our database (last updated {html.escape(updated)}). Each date is one application round; always confirm against the official guidelines before applying.</p>
<h2>Upcoming deadlines</h2>
{table_html(upcoming) if upcoming else "<p>No upcoming verified deadlines right now.</p>"}
<h2>Recent past deadlines (reference for the next cycle)</h2>
{table_html(past)}
{undated_html}<h2>Never miss a round</h2>
<p>Subscribe free for T-30 / T-7 / T-1 email reminders matched to your filters.</p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/japan-mba-application-timeline/",
            zh_path="/zh-tw/guides/japan-mba-application-timeline/",
            title="Japan MBA Application Deadlines Timeline | Vestential Japan MBA Database",
            description="Verified application deadline calendar for Japanese MBA/MOT programs with per-program COE status, with free T-30/T-7/T-1 email reminders.",
            h1="Japan MBA/MOT Application Timeline",
            subtitle="Every verified application round in one table, updated with the database.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    body = f"""<p>本站收錄 {len(schools)} 個日本 MBA／MOT 課程（COE 代辦狀態逐校標示），下列為查證過的出願截止日總表（資料基準日 {html.escape(updated)}，build 時由資料庫生成）。每個日期為一輪出願；正式出願前請以各校官方募集要項為準。</p>
<h2>即將截止</h2>
{table_html(upcoming) if upcoming else "<p>目前無即將到來的查證截止日。</p>"}
<h2>近期已截止（供下一週期參考）</h2>
{table_html(past)}
{undated_html}<h2>不要錯過任何一輪</h2>
<p>免費訂閱依你的篩選條件寄送 T-30／T-7／T-1 截止提醒。</p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/japan-mba-application-timeline/",
        zh_path="/zh-tw/guides/japan-mba-application-timeline/",
        title="日本 MBA／MOT 申請時程總表｜出願截止日一覽",
        description="日本 MBA/MOT 課程（COE 狀態逐校標示）查證出願截止日總表，附免費 T-30/T-7/T-1 截止提醒訂閱。",
        h1="日本 MBA／MOT 申請時程總表",
        subtitle="所有查證過的出願輪次一表看完，隨資料庫更新。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


ENGLISH_MBA_IDS = ("apu-mba", "iuj-gsim", "nucb-english", "globis-english", "waseda-imba")


def build_english_mba_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """全英語 MBA 比較（/guides/english-mba-japan/）。

    五校（APU／IUJ／NUCB／GLOBIS／早稻田 IMBA）欄位全由 schools.json 於
    build 時生成；缺值顯示資料整理中，不捏造數字。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    by_id = {s.get("id"): s for s in schools_doc.get("schools", []) if isinstance(s, dict)}
    missing = "Being compiled" if is_en else "資料整理中"

    def field(s: dict[str, Any], key: str) -> str:
        if is_en:
            v = (s.get("en") or {}).get(key) or s.get(key)
        else:
            v = s.get(key)
        return html.escape(str(v)) if v else missing

    rows = []
    for sid in ENGLISH_MBA_IDS:
        s = by_id.get(sid)
        if not s:
            rows.append(f"<tr><td>{html.escape(sid)}</td><td colspan=\"6\">{missing}</td></tr>")
            continue
        name = field(s, "name")
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        dates = [d for d in (s.get("deadlineDates") or []) if isinstance(d, str) and len(d) == 10]
        dates_html = "<br>".join(html.escape(format_deadline_date(s, d, is_en)) for d in dates) if dates else missing
        coe = str(s.get("coe") or "")
        coe_html = ("Confirmed" if coe == "confirmed" else "Check with school") if is_en else (
            "可辦（confirmed）" if coe == "confirmed" else "需向校方確認")
        hsp = s.get("hspMax")
        designated = str(s.get("designated") or "")
        hsp_html = f"{html.escape(str(hsp))}" if hsp else missing
        if designated == "yes":
            hsp_html += "（指定校）" if not is_en else " (designated)"
        rows.append(
            f"<tr><td>{name}</td><td>{field(s, 'meta')}</td><td>{field(s, 'tuitionText')}</td>"
            f"<td>{dates_html}</td><td>{coe_html}</td><td>{hsp_html}</td><td>{field(s, 'focus')}</td></tr>"
        )
    rows_html = "\n".join(rows)

    if is_en:
        head = ("<tr><th>Program</th><th>Type / Location</th><th>Tuition</th><th>Deadlines</th>"
                "<th>Student visa (COE)</th><th>HSP points</th><th>Focus</th></tr>")
        body = f"""<p>Five fully English-taught MBA programs in Japan that sponsor the student-visa COE, compared from our database (last updated {html.escape(updated)}; table generated at build time). All five are confirmed COE sponsors and screen by documents/interview rather than an on-site written exam. Always confirm tuition and deadlines against each school's official guidelines before applying.</p>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>How to choose</h2>
<p>By budget and length: NUCB (1-yr ¥2.88M) and Waseda IMBA (2-yr approx. ¥3.98M) are the lowest totals here; APU (¥4.4M/2 yrs) offers 30–100% tuition-reduction scholarships at application, and GLOBIS (¥4.725M/1 yr) up to 50%. By HSP points: IUJ and Waseda IMBA reach 45 (designated universities), APU 40. By location: GLOBIS and Waseda are in Tokyo; NUCB in Nagoya, IUJ in Niigata, APU in Beppu, Oita.</p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">Full application timeline →</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/english-mba-japan/",
            zh_path="/zh-tw/guides/english-mba-japan/",
            title="English-Taught MBA in Japan Compared: APU, IUJ, NUCB, GLOBIS, Waseda IMBA",
            description="Side-by-side comparison of five English-taught, COE-sponsoring MBA programs in Japan: tuition, deadlines, HSP points and focus.",
            h1="English-Taught MBA in Japan — 5 Programs Compared",
            subtitle="APU, IUJ, NUCB, GLOBIS and Waseda IMBA: tuition, deadlines, COE and HSP points in one table.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    head = ("<tr><th>學校與專攻</th><th>類型／地點</th><th>學費</th><th>出願截止</th>"
            "<th>留學簽證（COE）</th><th>HSP 積分</th><th>特色</th></tr>")
    body = f"""<p>五個全英語授課、可辦留學簽證（COE）的日本 MBA 課程比較，欄位全由本站資料庫生成（資料基準日 {html.escape(updated)}）。五校 COE 皆為 confirmed，選考以書審／面試為主、無現場筆試。學費與截止日正式出願前請以各校官方募集要項為準。</p>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>怎麼挑</h2>
<p>看預算與年制：NUCB（1 年 ¥288 萬）與早稻田 IMBA（2 年約 ¥398 萬）總額最低；APU（2 年 ¥440 萬）出願時可申請 30–100% 學費減免，GLOBIS（1 年 ¥472.5 萬）最高 50% 減免。看 HSP 積分：IUJ 與早稻田 IMBA 達 45 分（指定校），APU 40 分。看地點：GLOBIS、早稻田在東京，NUCB 名古屋、IUJ 新潟、APU 大分別府。</p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表 →</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/english-mba-japan/",
        zh_path="/zh-tw/guides/english-mba-japan/",
        title="日本全英語 MBA 比較：APU／IUJ／NUCB／GLOBIS／早稻田 IMBA",
        description="五個全英語授課、可辦 COE 的日本 MBA 課程並排比較：學費、出願截止日、HSP 積分與特色。",
        h1="日本全英語 MBA 比較 — 五校一表看完",
        subtitle="APU、IUJ、NUCB、GLOBIS、早稻田 IMBA 的學費、截止日、COE 與 HSP 積分。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )



def build_tuition_ranking_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """日本 MBA/MOT 學費排行（/guides/tuition-ranking/）。

    排名由 schools.json tuitionNum（萬日圓、課程總額口徑）於 build 時生成，
    同額同名次（competition ranking）；無 tuitionNum 者列為資料整理中，
    不捏造數字。tuitionText 明細原樣呈現，年制／區間／雙軌差異以明細為準。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]
    missing = "Being compiled" if is_en else "資料整理中"

    def tuition_num(s: dict[str, Any]) -> float | None:
        v = s.get("tuitionNum")
        return float(v) if isinstance(v, (int, float)) and v > 0 else None

    ranked = sorted(
        (s for s in schools if tuition_num(s) is not None),
        key=lambda s: (tuition_num(s), str(s.get("id") or "")),
    )
    unranked = [s for s in schools if tuition_num(s) is None]

    def field(s: dict[str, Any], key: str) -> str:
        v = (s.get("en") or {}).get(key) or s.get(key) if is_en else s.get(key)
        return html.escape(str(v)) if v else missing

    def fmt_total(n: float) -> str:
        if is_en:
            return "¥" + f"{n / 100:.3f}".rstrip("0").rstrip(".") + "M"
        return f"¥{n:g} 萬"

    lang_labels = {"日語": "Japanese", "全英語": "English", "日語／英語": "Japanese / English"}
    rows = []
    prev_num: float | None = None
    prev_rank = 0
    for i, s in enumerate(ranked, start=1):
        n = tuition_num(s)
        rank = prev_rank if n == prev_num else i
        prev_num, prev_rank = n, rank
        sid = str(s.get("id") or "")
        name = field(s, "name")
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        raw_lang = str(s.get("lang") or "")
        lang_html = html.escape(lang_labels.get(raw_lang, raw_lang)) if is_en else html.escape(raw_lang)
        coe = str(s.get("coe") or "")
        coe_html = ("Confirmed" if coe == "confirmed" else "Check with school") if is_en else (
            "可辦（confirmed）" if coe == "confirmed" else "需向校方確認")
        rows.append(
            f"<tr><td>{rank}</td><td>{name}</td><td>{lang_html or missing}</td>"
            f"<td>{fmt_total(n)}</td><td>{field(s, 'tuitionText')}</td>"
            f"<td>{coe_html}</td><td>{field(s, 'statusLabel')}</td></tr>"
        )
    rows_html = "\n".join(rows)

    nums = [tuition_num(s) for s in ranked]
    median = nums[len(nums) // 2] if len(nums) % 2 else (nums[len(nums) // 2 - 1] + nums[len(nums) // 2]) / 2
    mode_num = max(set(nums), key=nums.count)
    mode_count = nums.count(mode_num)
    unranked_html = ""
    if unranked:
        names = (", " if is_en else "、").join(field(s, "name") for s in unranked)
        label = "Programs with tuition still being compiled" if is_en else "學費資料整理中的課程"
        unranked_html = f"<h2>{html.escape(label)}</h2>\n<p>{names}</p>\n"

    if is_en:
        head = ("<tr><th>Rank</th><th>Program</th><th>Language</th><th>Recorded total</th>"
                "<th>Tuition detail</th><th>Student visa (COE)</th><th>Status</th></tr>")
        body = f"""<p>All {len(schools)} Japanese MBA/MOT programs in our database ranked by recorded total tuition (database last updated {html.escape(updated)}; table generated at build time, ties share a rank). Totals range from {fmt_total(nums[0])} to {fmt_total(nums[-1])}, with a median of {fmt_total(median)}; the most common total is {fmt_total(mode_num)} ({mode_count} programs, mostly national/public universities). Always confirm tuition against each school's official guidelines before applying.</p>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
{unranked_html}<h2>How to read this ranking</h2>
<p>The recorded total is the whole-program figure in our database, so 1-year and 2-year programs are ranked side by side — check the detail column for the length each total covers. Where a school offers both 1-year and 2-year tracks or quotes a range, the detail column shows both figures and the ranking uses the recorded total. Scholarships and tuition reductions are not deducted, and living costs are not included. Programs marked as still being compiled have basic data only; a COE status of \u201ccheck with school\u201d means sponsorship is unconfirmed, not unavailable.</p>
<p><a class="update-link" href="{prefix}/guides/english-mba-japan/">English-taught MBA comparison \u2192</a></p>
<p><a class="update-link" href="{prefix}/guides/mot-vs-mba-japan/">MOT vs MBA in Japan: how to choose \u2192</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">Full application timeline \u2192</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts \u2192</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/tuition-ranking/",
            zh_path="/zh-tw/guides/tuition-ranking/",
            title=f"Japan MBA/MOT Tuition Ranking: {len(ranked)} Programs by Total Cost",
            description="Japanese MBA/MOT programs ranked by recorded total tuition, with per-program detail, language, COE status and application status.",
            h1="Japan MBA/MOT Tuition Ranking",
            subtitle=f"{len(ranked)} programs ranked by recorded total tuition, lowest first.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    head = ("<tr><th>名次</th><th>學校與專攻</th><th>授課語言</th><th>收錄總額</th>"
            "<th>學費明細</th><th>留學簽證（COE）</th><th>狀態</th></tr>")
    body = f"""<p>本站收錄 {len(schools)} 個日本 MBA／MOT 課程，依收錄的課程總學費由低到高排行（資料基準日 {html.escape(updated)}，build 時由資料庫生成，同額同名次）。總額介於 {fmt_total(nums[0])} 至 {fmt_total(nums[-1])}，中位數 {fmt_total(median)}；最常見的總額為 {fmt_total(mode_num)}（共 {mode_count} 個課程，多為國公立大學）。正式出願前請以各校官方募集要項為準。</p>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
{unranked_html}<h2>怎麼看這份排行</h2>
<p>收錄總額為整個課程的總學費口徑，1 年制與 2 年制並列排行——請看明細欄確認每個總額涵蓋的年制。學校同時有 1 年／2 年雙軌或學費為區間時，明細欄會列出兩種數字，排行以收錄總額為準。獎學金與學費減免未扣除，生活費亦未包含。狀態為「資料整理中」者僅有基本資訊；COE「需向校方確認」代表代辦狀態未確認，不等於不能辦。</p>
<p><a class="update-link" href="{prefix}/guides/english-mba-japan/">全英語 MBA 比較 \u2192</a></p>
<p><a class="update-link" href="{prefix}/guides/mot-vs-mba-japan/">日本 MOT vs MBA 怎麼選 \u2192</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表 \u2192</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 \u2192</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/tuition-ranking/",
        zh_path="/zh-tw/guides/tuition-ranking/",
        title=f"日本 MBA／MOT 學費排行：{len(ranked)} 課程總學費由低到高",
        description="日本 MBA/MOT 課程依收錄總學費排行，附逐校學費明細、授課語言、COE 狀態與申請狀態。",
        h1="日本 MBA／MOT 學費排行",
        subtitle=f"{len(ranked)} 個課程依收錄總學費由低到高一表看完。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )

def build_coe_student_visa_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """COE 流程解說（/guides/coe-student-visa/，內容第四篇）。

    與既有 /guides/japan-mba-student-visa-coe/（資格判斷＋逐校 COE 政策原文）
    分工：本頁講 COE 是什麼、誰申請、步驟與時程；學校清單表由 schools.json
    的 coe 欄位於 build 時生成（confirmed／check 分組、筆數不硬編碼），
    逐校政策措辭連回既有指南。流程事實依出入國在留管理廳（ISA）官方頁、
    外務省査証頁與 JASSO Study in Japan，來源列於文末。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]
    confirmed = [s for s in schools if s.get("coe") == "confirmed"]
    check_list = [s for s in schools if s.get("coe") == "check"]

    def school_link(s: dict[str, Any]) -> str:
        sid = str(s.get("id") or "")
        name = html.escape(_field(s, "name", lang))
        if sid in PROGRAM_PAGE_IDS:
            return f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        return name

    def table_html(items: list[dict[str, Any]], status_label: str) -> str:
        rows = "\n".join(
            f"<tr><td>{school_link(s)}</td><td>{html.escape(status_label)}</td></tr>"
            for s in items
        )
        head = ("<tr><th>Program</th><th>COE sponsorship in our database</th></tr>" if is_en
                else "<tr><th>學校與專攻</th><th>本站 COE 代辦標示</th></tr>")
        return (f'<div class="table-wrap article-table"><table><thead>{head}</thead>'
                f"<tbody>\n{rows}\n</tbody></table></div>")

    isa_proc = "https://www.moj.go.jp/isa/applications/procedures/16-1.html"
    isa_student = "https://www.moj.go.jp/isa/applications/status/student.html"
    isa_qa = "https://www.moj.go.jp/isa/immigration/faq/kanri_qa.html"
    mofa_student = "https://www.mofa.go.jp/j_info/visit/visa/long/visa6.html"
    mofa_days = "https://www.mofa.go.jp/j_info/visit/visa/procedure/day.html"
    jasso = "https://www.studyinjapan.go.jp/en/planning/immigration-procedures/"

    if is_en:
        body = f"""<p>For most overseas applicants to a Japanese MBA/MOT, the student visa is a two-step process: first a <strong>Certificate of Eligibility (COE, 在留資格認定証明書)</strong> issued in Japan, then a visa at a Japanese embassy or consulate. This guide explains what the COE is, who files it, the steps and how long each stage takes, and which programs in our database sponsor it (table generated from our database, last updated {html.escape(updated)}). For per-program COE policy wording, see our <a href="{prefix}/guides/japan-mba-student-visa-coe/">COE eligibility guide</a>.</p>
<h2>1. What the COE is — and is not</h2>
<p>The COE is issued before entry by a regional immigration services bureau under Japan's Immigration Services Agency (ISA). It certifies that your planned activity in Japan — studying at a university, for the &ldquo;Student&rdquo; status of residence — fits the landing conditions under the Immigration Control Act. Presenting it makes both the visa application at the embassy/consulate and the landing examination on arrival go smoothly.</p>
<ul>
<li>It is <strong>not a visa</strong>: holding a COE alone does not let you enter Japan; you must still obtain a visa at a Japanese diplomatic mission abroad.</li>
<li>It <strong>does not guarantee</strong> that a visa will be issued or that landing will be permitted if circumstances have changed.</li>
<li>The period of stay for &ldquo;Student&rdquo; is designated individually, up to 4 years and 3 months.</li>
<li>Since 17 March 2023 the COE can be received by email; the email (or a printout) is presented for the visa application and on landing. A paper COE can likewise be presented as a copy.</li>
</ul>
<h2>2. Who applies: the school as proxy, in most cases</h2>
<p>Under ISA rules the COE application can be filed by the applicant, by staff of the receiving institution (or another prescribed proxy), or through an authorised intermediary when the applicant/proxy is in Japan. In practice, an overseas applicant is not in Japan, so <strong>in most cases the admitting school files as your proxy</strong> at the regional bureau covering the school's location; applications are not accepted by post, and an online filing route also exists. There is no ISA fee for the COE application itself.</p>
<p>If a school will not act as proxy, ask admissions in writing what school-issued documents it will provide and whether another prescribed proxy (for example a family member or financial supporter in Japan) can file instead — the application still needs documents from the school. Some schools file only after enrollment procedures are completed, so follow the admitted school's instructions and deadlines rather than assuming filing starts at the admission offer. If you already live in Japan under another status, the route is normally a change of status of residence, not a COE.</p>
<h2>3. Step by step</h2>
<ol>
<li><strong>Before applying:</strong> confirm the specific program track sponsors the COE (see the table below) — ideally before paying the application fee.</li>
<li><strong>Admission and enrollment:</strong> accept the offer and complete the school's enrollment procedures.</li>
<li><strong>Documents to the school:</strong> submit what the school requests for the COE filing — typically the COE application form, a photo, and evidence of ability to pay tuition and living costs (financial supporter documents). Foreign-language documents need a Japanese translation; certificates issued in Japan must be within 3 months of issue. ISA may ask for additional documents during examination.</li>
<li><strong>School files with ISA:</strong> the school (as proxy) submits the application to the regional immigration services bureau.</li>
<li><strong>COE issued and forwarded to you</strong> (by email or paper).</li>
<li><strong>Visa application abroad:</strong> apply at the Japanese embassy/consulate for your place of residence with passport, visa application form, photograph and the COE (original, copy, or printed electronic COE). Additional documents may be required depending on nationality — check the mission's website.</li>
<li><strong>Enter Japan:</strong> present passport, visa and COE at the landing examination. A residence card is issued to those staying over three months (at major airports, on arrival).</li>
</ol>
<h2>4. How long it takes</h2>
<table class="pro-table"><thead><tr><th>Stage</th><th>Standard timing (official)</th></tr></thead><tbody>
<tr><td>COE examination (ISA)</td><td>Standard processing period: <strong>1–3 months</strong>. File with enough margin before your planned entry; extra document requests can extend it.</td></tr>
<tr><td>Visa issuance (embassy/consulate)</td><td><strong>5 working days</strong> from the day after receipt, provided there is no particular problem with the application.</td></tr>
<tr><td>COE validity</td><td><strong>3 months from issue</strong>: you must apply for landing in Japan within that window or the COE loses effect. This is separate from the visa's validity.</td></tr>
</tbody></table>
<p>Practical consequence for MBA/MOT rounds: a February/March admission decision for April entry leaves a tight window against the 1–3 month COE standard. Before applying to a late round, ask admissions whether COE filing for April entry is realistic and what happens if issuance slips (late arrival, deferred enrollment).</p>
<h2>5. Evening, weekend, part-time and online tracks: the caveat</h2>
<p>COE sponsorship is decided <strong>per program track, not per university</strong>. Many evening/weekend tracks built for working professionals already living in Japan assume an existing long-term status and do not proxy COE applications for overseas applicants; others explicitly do, or decide case by case after advance confirmation. Purely online/correspondence programs involve no study activity in Japan and are excluded from this database. Never infer sponsorship from the university brand or from a daytime track at the same school — confirm for your exact track, in writing, before paying fees.</p>
<h2>6. Programs in our database by COE status</h2>
<p>Generated from our database at build time ({len(schools)} programs; data as of {html.escape(updated)}). &ldquo;Confirmed&rdquo; means the program's official guidelines or admissions office confirm COE sponsorship for overseas applicants; &ldquo;check&rdquo; means sponsorship is not explicitly stated or is format-dependent, so confirm with the school first. Per-program policy wording: <a href="{prefix}/guides/japan-mba-student-visa-coe/">COE eligibility guide</a>.</p>
<h3>COE sponsorship confirmed ({len(confirmed)} programs)</h3>
{table_html(confirmed, "Confirmed")}
<h3>Confirm with the school first ({len(check_list)} programs)</h3>
{table_html(check_list, "Check with school")}
<h2>7. Official sources</h2>
<ul>
<li><a href="{isa_proc}" target="_blank" rel="noopener noreferrer">Immigration Services Agency: Application for Certificate of Eligibility</a> (who can file, where, no fee, 1–3 month standard processing, email issuance)</li>
<li><a href="{isa_student}" target="_blank" rel="noopener noreferrer">Immigration Services Agency: Status of residence &ldquo;Student&rdquo;</a> (activity, period of stay, documents, translations)</li>
<li><a href="{isa_qa}" target="_blank" rel="noopener noreferrer">Immigration Services Agency: Immigration/residence examination Q&amp;A</a> (COE validity 3 months; COE alone does not permit entry)</li>
<li><a href="{mofa_student}" target="_blank" rel="noopener noreferrer">Ministry of Foreign Affairs: General visa — Student</a> (visa documents; COE does not guarantee visa issuance)</li>
<li><a href="{mofa_days}" target="_blank" rel="noopener noreferrer">Ministry of Foreign Affairs: Visa processing time</a> (5 working days standard)</li>
<li><a href="{jasso}" target="_blank" rel="noopener noreferrer">JASSO / Study in Japan: Immigration and student visas</a> (school as proxy in most cases; financial evidence; residence card)</li>
</ul>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">Full application timeline →</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/coe-student-visa/",
            zh_path="/zh-tw/guides/coe-student-visa/",
            title="Japan COE Explained: Certificate of Eligibility & Student Visa Steps",
            description="What Japan's Certificate of Eligibility (COE) is, who applies (school proxy vs self), step-by-step process, 1-3 month timeline, evening-program caveats, and MBA/MOT programs by COE status.",
            h1="Japan COE & Student Visa: How the Certificate of Eligibility Works",
            subtitle="Who files, the steps, official processing times, and which MBA/MOT programs sponsor the COE.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    body = f"""<p>多數海外申請者就讀日本 MBA／MOT 時，留學簽證是兩階段流程：先在日本取得<strong>在留資格認定證明書（Certificate of Eligibility，簡稱 COE）</strong>，再到日本駐外館處申請査証（簽證）。本頁說明 COE 是什麼、由誰申請、步驟與各階段時程，以及本站收錄課程的 COE 代辦狀態（表格於 build 時由資料庫生成，資料基準日 {html.escape(updated)}）。逐校 COE 政策原文見<a href="{prefix}/guides/japan-mba-student-visa-coe/">COE 資格指南</a>。</p>
<h2>1. COE 是什麼、不是什麼</h2>
<p>COE 由日本出入國在留管理廳所屬的地方出入國在留管理局在入境前交付，證明你在日本的活動（在大學就學，對應在留資格「留学」）符合入管法上的上陸條件。提出 COE 可讓駐外館處的査証申請與入境時的上陸審査順利進行。</p>
<ul>
<li>COE <strong>不是簽證</strong>：只持有 COE 不能入境，仍須到日本駐外館處取得査証。</li>
<li>COE <strong>不保證</strong>査証核發或上陸許可；情況有變時仍可能不予許可。</li>
<li>在留資格「留学」的在留期間由法務大臣個別指定，最長 4 年 3 個月。</li>
<li>2023 年 3 月 17 日起 COE 可用電子郵件受領；査証申請與上陸時出示該郵件或列印本即可，紙本 COE 亦可以影本提出。</li>
</ul>
<h2>2. 誰來申請：多數由學校代理</h2>
<p>依出入國在留管理廳規定，COE 交付申請可由申請人本人、受入機關職員（或其他法令所定代理人）提出，申請人或代理人在日本時也可經申請取次者提出。海外申請者本人不在日本，實務上<strong>多數由錄取學校擔任代理人</strong>，向學校所在地管轄的地方局申請；不接受郵寄申請，亦可線上申請。COE 交付申請本身不收手續費。</p>
<p>若學校不代理，請以書面（email）向事務室確認：學校願意提供哪些校方文件、是否可由其他法定代理人（如在日親族或經費支弁者）申請——申請仍需要學校出具的文件。有些學校在入學手續完成後才送件，請依錄取學校的指示與期限辦理，不要假設拿到錄取通知就已開始送件。已持其他在留資格住在日本者，原則上走在留資格變更，而非 COE。</p>
<h2>3. 申請步驟</h2>
<ol>
<li><strong>出願前確認</strong>：先確認目標課程（track）是否代辦 COE（見下方清單），最好在繳出願費之前。</li>
<li><strong>錄取與入學手續</strong>：接受錄取並完成學校的入學手續。</li>
<li><strong>繳交文件給學校</strong>：依學校要求準備 COE 申請文件，通常包括 COE 交付申請書、照片，以及支付學費與生活費能力的證明（經費支弁相關文件）。外語文件須附日文譯文；日本國內發行的證明書須為發行後 3 個月內。審査過程中出入國在留管理廳可能要求追加資料。</li>
<li><strong>學校向地方局送件</strong>：學校以代理人身分向管轄的地方出入國在留管理局提出申請。</li>
<li><strong>COE 交付並轉交給你</strong>（電子郵件或紙本）。</li>
<li><strong>在海外申請査証</strong>：向居住地管轄的日本大使館／領事館提出護照、査証申請書、照片與 COE（正本、影本或電子 COE 列印本）。依國籍可能需要追加文件，請查該館處網站。</li>
<li><strong>入境日本</strong>：上陸審査時出示護照、査証與 COE。滯在 3 個月以上者會交付在留卡（主要機場於入境時交付）。</li>
</ol>
<h2>4. 時程要多久</h2>
<table class="pro-table"><thead><tr><th>階段</th><th>官方標準時程</th></tr></thead><tbody>
<tr><td>COE 審査（出入國在留管理廳）</td><td>標準處理期間 <strong>1～3 個月</strong>。請預留充裕時間申請；被要求追加資料時可能更久。</td></tr>
<tr><td>査証核發（駐外館處）</td><td>受理翌日起 <strong>5 個工作天</strong>（申請內容無特別問題時）。</td></tr>
<tr><td>COE 有效期間</td><td><strong>交付日起 3 個月</strong>：須在期間內申請上陸，逾期失效。與査証本身的有效期間不同。</td></tr>
</tbody></table>
<p>對 MBA／MOT 梯次的實際影響：2～3 月放榜、4 月入學的冬季梯次，對照 COE 標準 1～3 個月非常緊湊。出願晚梯次前，先問事務室 4 月入學的 COE 是否來得及，以及來不及時的處理（延後報到、延後入學）。</p>
<h2>5. 夜間／週末／在職與線上課程的注意事項</h2>
<p>能否代辦 COE 是<strong>依課程（track）判斷，不是依學校</strong>。許多為已在日本工作的社會人設計的夜間／週末班，以持有既有長期在留資格為前提，不代理海外申請者的 COE；也有課程明確代辦，或須事前確認後個別判斷。純線上／通信制課程沒有在日本的就學活動，本站不收錄。不要用學校品牌或同校日間課程推定可辦——繳費前以書面確認你的課程是否代辦。</p>
<h2>6. 本站收錄課程的 COE 狀態清單</h2>
<p>下表於 build 時由本站資料庫生成（共 {len(schools)} 個課程，資料基準日 {html.escape(updated)}）。「可辦（confirmed）」表示官方簡章或事務室確認可代辦海外申請者 COE；「需向校方確認」表示簡章未明載或依授課型態而定，出願前請先向學校確認。逐校政策原文見<a href="{prefix}/guides/japan-mba-student-visa-coe/">COE 資格指南</a>。</p>
<h3>官方確認可辦 COE（{len(confirmed)} 個課程）</h3>
{table_html(confirmed, "可辦（confirmed）")}
<h3>需事前向校方確認（{len(check_list)} 個課程）</h3>
{table_html(check_list, "需向校方確認")}
<h2>7. 官方來源</h2>
<ul>
<li><a href="{isa_proc}" target="_blank" rel="noopener noreferrer">出入國在留管理廳：在留資格認定証明書交付申請</a>（申請人／代理人、申請先、不收費、標準處理期間 1～3 個月、電子郵件受領）</li>
<li><a href="{isa_student}" target="_blank" rel="noopener noreferrer">出入國在留管理廳：在留資格「留学」</a>（活動內容、在留期間、必要文件與譯文）</li>
<li><a href="{isa_qa}" target="_blank" rel="noopener noreferrer">出入國在留管理廳：出入国審査・在留審査 Q&amp;A</a>（COE 有效期間 3 個月；只持 COE 不能入境）</li>
<li><a href="{mofa_student}" target="_blank" rel="noopener noreferrer">外務省：General visa — Student</a>（査証必要文件；COE 不保證査証核發）</li>
<li><a href="{mofa_days}" target="_blank" rel="noopener noreferrer">外務省：Visa processing time</a>（標準 5 個工作天）</li>
<li><a href="{jasso}" target="_blank" rel="noopener noreferrer">JASSO / Study in Japan：Immigration and student visas</a>（多數由學校代理、經費證明、在留卡）</li>
</ul>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表 →</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/coe-student-visa/",
        zh_path="/zh-tw/guides/coe-student-visa/",
        title="日本留學 COE 是什麼？在留資格認定證明書申請流程與時程",
        description="COE（在留資格認定證明書）是什麼、誰申請（學校代理或本人）、申請步驟、1～3 個月標準時程、夜間課程注意事項，以及日本 MBA／MOT 課程 COE 可辦／需確認清單。",
        h1="日本留學 COE 與學生簽證：申請流程全解",
        subtitle="誰來申請、步驟、官方處理時程，以及哪些 MBA／MOT 課程可辦 COE。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


# Batch 1（2026-12-03）：coe == "confirmed" 全部 20 間先行。
# Batch 2（2026-12-03）：coe == "check" 8 間逐間核對 COE 措辭後加入，共 28 間全數上線。
PROGRAM_PAGE_IDS = (
    "kyushu-qbs",
    "doshisha-dbs",
    "keio-kbs",
    "waseda-wbs",
    "aoyama-abs",
    "meiji-mbs",
    "kitakyushu-k2bs",
    "hosei-im",
    "ritsumeikan-rbs",
    "ritsumeikan-mot",
    "kyoto-gsm",
    "kobe-mba",
    "hitotsubashi-ics",
    "iuj-gsim",
    "nucb-english",
    "globis-english",
    "kwansei-iba-imc",
    "kyoto-imba",
    "waseda-imba",
    "hitotsubashi-sba",
    "chuo-cbs",
    "yamaguchi-mot",
    "rikkyo-mba",
    "otaru-obs",
    "tsukuba-mba",
    "isct-mot",
    "tus-mot",
    "tsukuba-mba-ib",
    "tuat-mot",
    # Issue #47（2026-12-13）：専門職清單 stub 4 校（status=listed，資料整理中，
    # 基本資訊齊全）；COE 過篩後收錄，事業構想/日本工業暫緩、相模女子排除。
    "fukui-gcm",
    "kagawa-gsm",
    "nagano-si",
    "kaishi-mba",
    # Issue #48（2026-12-13）：APU MBA 指定校先行新增（全英語、AACSB+AMBA）。
    "apu-mba",
    # Issue #48 batch2（2026-12-13）：tmu 全量 confirmed、ynu 全量 check（不代辦附註）、
    # hyogo stub listed（COE 未確認）。
    "tmu-mba",
    "ynu-mba",
    "hyogo-mba",
    # Issue #48 batch3（2026-12-13）：doshisha-gmba 全量 confirmed、osaka 全量
    # （2026-12-14 釘選 2027 要項 PDF 查證日期，兩輪已截止 status=closed）、
    # shizenkan stub listed（COE 未確認）。
    "doshisha-gmba",
    "osaka-mba",
    "shizenkan-mba",
    # 2026-12-14 擴校：國立研究型 4 校（東大/北大/東北/廣島，COE confirmed 全量）。
    "utokyo-management",
    "hokudai-mba",
    "tohoku-econ-mgmt",
    "hiroshima-econ-mgmt",
)


def is_program_complete(school: dict[str, Any]) -> bool:
    """檢查學校資料是否足夠完整，才生成獨立 Programmatic SEO 專頁。"""
    required = ("id", "name", "meta", "deadline", "examText", "coeText", "tuitionText", "hspDetail", "focus", "sourceUrl")
    en = school.get("en") or {}
    return all(bool(str(school.get(k) or "").strip()) for k in required) and all(
        bool(str(en.get(k) or "").strip()) for k in ("name", "meta", "deadline", "examText", "coeText", "tuitionText", "hspDetail", "focus")
    )


def _hsp_degree_base(school: dict[str, Any]) -> tuple[int, int]:
    """由 hspMax 推導該校學位基礎分：hspMax = 學位基礎分 + 日本學位 10 + 指定校 10（若有）。
    nucb-english 的 hspDetail 標示 30–35 分區間（學位認列 20 或 25 未定），故 base_max = base + 5。"""
    hsp_max = int(school.get("hspMax") or 0)
    desig = 10 if school.get("designated") == "yes" else 0
    base = hsp_max - 10 - desig
    base_max = base + 5 if school.get("id") == "nucb-english" else base
    return base, base_max


def build_hsp_calculator_page(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    script_hash: str,
    topbar_html: str = "",
    auth_script: str = ""
) -> str:
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    schools = schools_doc.get("schools", [])
    is_en = lang == "en"

    options = []
    undecided = "Not decided yet (generic MBA/MOT)" if is_en else "尚未決定（一般 MBA／MOT 假設）"
    options.append(f'<option value="" data-base="25" data-base-max="25" data-designated="no">{undecided}</option>')
    for s in schools:
        base, base_max = _hsp_degree_base(s)
        desig = "yes" if s.get("designated") == "yes" else "no"
        name = html.escape(_field(s, "name", lang))
        options.append(
            f'<option value="{html.escape(s["id"])}" data-base="{base}" data-base-max="{base_max}" data-designated="{desig}">{name}</option>'
        )
    options_html = "\n              ".join(options)

    if is_en:
        labels = {
            "degree": "Current highest degree", "exp": "Relevant work experience", "age": "Current age",
            "income": "Expected annual income in Japan after graduation", "jlpt": "Japanese proficiency",
            "school": "Target program", "duration": "Program duration",
            "jp": "I already hold a Japanese degree", "desig": "I already graduated from an MOJ-designated school in Japan",
            "diff": "The MBA/MOT is in a different field from my existing graduate degree (multiple-degrees bonus +5)",
        }
        degree_opts = [(0, "No degree"), (10, "Bachelor's"), (20, "Master's (general)"), (25, "Professional degree (MBA/MOT etc.)"), (30, "Doctorate")]
        exp_opts = [(0, "Under 3 years"), (3, "3–4 years"), (5, "5–6 years"), (7, "7–9 years"), (10, "10+ years")]
        income_opts = [(0, "Under JPY 3M (below the legal minimum)"), (300, "JPY 3.0–3.99M"), (400, "JPY 4.0–4.99M"), (500, "JPY 5.0–5.99M"), (600, "JPY 6.0–6.99M"), (700, "JPY 7.0–7.99M"), (800, "JPY 8.0–8.99M"), (900, "JPY 9.0–9.99M"), (1000, "JPY 10M+")]
        jlpt_opts = [(0, "None / below N2"), (10, "JLPT N2 (+10)"), (15, "JLPT N1 (+15)")]
        duration_opts = [(1, "1 year"), (2, "2 years")]
        warn = "Warning: Highly Skilled Professional Category 1(b) requires an annual income of at least JPY 3M in Japan. Below that, the visa cannot be granted regardless of points — the totals below are for reference only."
        th = ("Category", "Now", "After graduation")
        intro = """
<h2>1. What this calculator does</h2>
<p>Estimate your <strong>Highly Skilled Professional (HSP) points</strong> under <strong>Category 1(b)</strong> — the track most MBA/MOT graduates use — <strong>now vs. after graduating</strong> from one of the programs in this database. The after-graduation column applies the program's degree points (derived per school from its official HSP academic-points data), the Japanese-degree bonus (+10), the MOJ designated-school bonus (+10 where applicable), and <strong>re-ages you by the program duration</strong>, because both age points and the age-banded income table are assessed at application time. Everything runs in your browser; nothing is sent or stored.</p>
"""
        notes = """
<h2>2. Rules applied &amp; important notes</h2>
<ul>
<li><strong>Education</strong>: Doctorate 30 / MBA-MOT professional degree 25 / general Master's 20 / Bachelor's 10. Only the highest degree counts; a second graduate degree in a different field adds +5.</li>
<li><strong>Work experience</strong> (relevant to the intended job only): 3 yrs 5 / 5 yrs 10 / 7 yrs 15 / 10 yrs 20.</li>
<li><strong>Annual income</strong> is scored on the ISA age-banded table and must be at least JPY 3M. <strong>Age</strong>: ≤29 → 15 / 30–34 → 10 / 35–39 → 5.</li>
<li><strong>Japanese</strong>: JLPT N1 +15 / N2 +10. Bonuses already held today are never double-counted after graduation.</li>
<li><strong>Thresholds</strong>: 70 pts shortens the PR residence requirement to 3 years; 80 pts to 1 year. Points alone do not guarantee PR: filings follow the <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">ISA Oct 1, 2026 revised PR guidelines</a> by application period. Official sources: <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">ISA Points Table</a> · <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">ISA HSP Q&amp;A</a>.</li>
<li>This is a planning estimate, not legal advice. Category 1(a)/(c), J-Skip, research achievements and licence bonuses are out of scope for this version.</li>
</ul>
"""
        title = "HSP Points Calculator | Japan MBA & Highly Skilled Professional Points"
        description = "Free HSP (Highly Skilled Professional) points calculator for Japan MBA/MOT applicants: compare your points now vs. after graduation, per program, with the official ISA table."
        h1 = "HSP Points Calculator"
        subtitle = "Highly Skilled Professional Category 1(b): your points now vs. after a Japanese MBA/MOT."
    else:
        labels = {
            "degree": "目前最高學歷", "exp": "相關實務職歷", "age": "目前年齡",
            "income": "畢業後預估年收（日本就職）", "jlpt": "日語能力",
            "school": "目標學校", "duration": "修業年限",
            "jp": "目前已持有日本學位", "desig": "已畢業於日本的法務大臣指定校",
            "diff": "MBA 與既有碩／博士學位不同領域（複數學位 +5）",
        }
        degree_opts = [(0, "無學位"), (10, "學士"), (20, "一般修士"), (25, "専門職学位（MBA／MOT 等）"), (30, "博士")]
        exp_opts = [(0, "未滿 3 年"), (3, "3–4 年"), (5, "5–6 年"), (7, "7–9 年"), (10, "10 年以上")]
        income_opts = [(0, "未滿 300 萬日圓（低於法定門檻）"), (300, "300–399 萬"), (400, "400–499 萬"), (500, "500–599 萬"), (600, "600–699 萬"), (700, "700–799 萬"), (800, "800–899 萬"), (900, "900–999 萬"), (1000, "1,000 萬以上")]
        jlpt_opts = [(0, "無／未達 N2"), (10, "JLPT N2（+10）"), (15, "JLPT N1（+15）")]
        duration_opts = [(1, "1 年"), (2, "2 年")]
        warn = "警語：高度専門職 1 號（ロ）規定在日本的年收須達 300 萬日圓以上，未達門檻即使分數滿 70 分也無法申請；以下試算僅供參考。"
        th = ("項目", "目前", "畢業後")
        intro = """
<h2>1. 這個試算器在算什麼</h2>
<p>依<strong>高度専門職 1 號（ロ）</strong>——多數 MBA／MOT 畢業生實際使用的軌道——試算你的高度人才積分<strong>「目前」與「畢業後」</strong>的差異。畢業後欄位會套用目標學校的學位分數（依各校官方學歷積分資料逐校推導）、日本學位加分（+10）、法務大臣指定校加分（+10，適用學校）、並<strong>依修業年限把年齡往後推</strong>：年齡分與年收級距都是以申請當下計算，在學的 1–2 年可能讓你跨過級距。全部運算在你的瀏覽器內完成，不送出、不儲存任何資料。</p>
"""
        notes = """
<h2>2. 計算規則與重要提醒</h2>
<ul>
<li><strong>學歷</strong>：博士 30／MBA・MOT 専門職学位 25／一般修士 20／學士 10；只計最高學位，第二個不同領域的碩博士學位 +5。</li>
<li><strong>職歷</strong>（僅計與預定從事業務相關者）：3 年 5／5 年 10／7 年 15／10 年 20。</li>
<li><strong>年收</strong>：依入管廳年齡分段表計分，且不得低於 300 萬日圓。<strong>年齡</strong>：29 歲以下 15／30–34 歲 10／35–39 歲 5。</li>
<li><strong>日語</strong>：JLPT N1 +15／N2 +10。目前已持有的加分，畢業後不會重複計算。</li>
<li><strong>門檻</strong>：70 分可將永住申請的在留期間要件縮短為 3 年、80 分為 1 年；分數達標不保證永住核准，永住申請須依 <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">出入國在留管理廳 2026/10/01 永住指引改定</a> 之申請期間判定。官方來源：<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">入管廳ポイント計算表</a>・<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">官方 HSP Q&amp;A</a>。</li>
<li>本試算僅供留學規劃參考，非法律意見；1 號（イ）／（ハ）、J-Skip、研究實績與國家資格等加分不在本版範圍。</li>
</ul>
"""
        title = "HSP 高度人才積分試算器｜日本 MBA 畢業前後分數對照"
        description = "免費試算高度専門職（HSP）積分：選定日本 MBA／MOT 學程，對照目前與畢業後的分數差距，依入管廳公式ポイント計算表逐校推導。"
        h1 = "HSP 高度人才積分試算器"
        subtitle = "高度専門職 1 號（ロ）：目前分數 vs 讀完日本 MBA／MOT 之後的分數。"

    def _opts(pairs, selected):
        return "\n              ".join(
            f'<option value="{v}"{" selected" if v == selected else ""}>{html.escape(t)}</option>' for v, t in pairs
        )

    body = f"""
{intro}
<form id="hsp-form" class="hsp-form">
  <div class="hsp-field">
    <label for="hsp-degree">{labels["degree"]}</label>
    <select id="hsp-degree">
              {_opts(degree_opts, 10)}
    </select>
  </div>
  <div class="hsp-field">
    <label for="hsp-exp">{labels["exp"]}</label>
    <select id="hsp-exp">
              {_opts(exp_opts, 0)}
    </select>
  </div>
  <div class="hsp-field">
    <label for="hsp-age">{labels["age"]}</label>
    <input id="hsp-age" type="number" min="18" max="65" value="30" />
  </div>
  <div class="hsp-field">
    <label for="hsp-income">{labels["income"]}</label>
    <select id="hsp-income">
              {_opts(income_opts, 600)}
    </select>
  </div>
  <div class="hsp-field">
    <label for="hsp-jlpt">{labels["jlpt"]}</label>
    <select id="hsp-jlpt">
              {_opts(jlpt_opts, 0)}
    </select>
  </div>
  <div class="hsp-field">
    <label for="hsp-school">{labels["school"]}</label>
    <select id="hsp-school">
              {options_html}
    </select>
  </div>
  <div class="hsp-field">
    <label for="hsp-duration">{labels["duration"]}</label>
    <select id="hsp-duration">
              {_opts(duration_opts, 2)}
    </select>
  </div>
  <div class="hsp-field hsp-check">
    <input id="hsp-jp" type="checkbox" />
    <label for="hsp-jp">{labels["jp"]}</label>
  </div>
  <div class="hsp-field hsp-check">
    <input id="hsp-desig" type="checkbox" />
    <label for="hsp-desig">{labels["desig"]}</label>
  </div>
  <div class="hsp-field hsp-check" id="hsp-diff-row" style="display:none">
    <input id="hsp-diff" type="checkbox" />
    <label for="hsp-diff">{labels["diff"]}</label>
  </div>
</form>
<div id="hsp-warn" class="hsp-warn" style="display:none">{warn}</div>
<div class="hsp-result">
  <table>
    <thead><tr><th>{th[0]}</th><th>{th[1]}</th><th>{th[2]}</th></tr></thead>
    <tbody id="hsp-rows"></tbody>
  </table>
  <p class="hsp-status" id="hsp-status"></p>
  <p id="hsp-age-note"></p>
</div>
<noscript><p>JavaScript is required for the calculator.</p></noscript>
{notes}
"""
    return render_article_shell(
        lang=lang,
        en_path="/tools/hsp-calculator/",
        zh_path="/zh-tw/tools/hsp-calculator/",
        title=title,
        description=description,
        h1=h1,
        subtitle=subtitle,
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
        extra_script=f'<script src="/assets/js/hsp-calculator.js?v={script_hash}" defer></script>',
    )


def _render_curriculum_section(
    school: dict[str, Any],
    curriculum_entry: dict[str, Any] | None,
    lang: str,
) -> str:
    """Issue #75：各校專頁的課程與講義內容區塊（published／stale／in_preparation fallback）。"""
    src_fallback = school.get("sourceUrl") or ""
    if not curriculum_entry or curriculum_entry.get("status") == "in_preparation" or not curriculum_entry.get("courses"):
        curr_url = (curriculum_entry or {}).get("curriculumUrl") or src_fallback
        if lang == "en":
            link_html = (
                f' Please refer to the <a href="{html.escape(curr_url)}" target="_blank" rel="noopener noreferrer">official program page ↗</a>.'
                if curr_url.startswith(("http://", "https://")) else ""
            )
            return f"""
<h2>Curriculum &amp; Core Courses</h2>
<p>Curriculum summary in preparation.{link_html}</p>
"""
        link_html = (
            f' 請先參考<a href="{html.escape(curr_url)}" target="_blank" rel="noopener noreferrer">官方招生／課程頁 ↗</a>。'
            if curr_url.startswith(("http://", "https://")) else ""
        )
        return f"""
<h2>課程與講義內容（Curriculum）</h2>
<p>課程內容整理中。{link_html}</p>
"""

    cat_labels = {
        "required": ("Required", "必修", "b-blue"),
        "required_elective": ("Required Elective", "選擇必修", "b-blue"),
        "elective": ("Elective", "選修", "b-gray"),
        "core": ("Core / Foundational", "核心／基盤", "b-green"),
        "seminar_project": ("Seminar / Project", "演習／專題", "b-amber"),
        "unspecified": ("Category unspecified", "分類未明載", "b-gray"),
    }
    overview = curriculum_entry.get("overviewEn") if lang == "en" else curriculum_entry.get("overview")
    overview = overview or curriculum_entry.get("overview") or curriculum_entry.get("overviewEn") or ""
    req = curriculum_entry.get("completionRequirementsEn") if lang == "en" else curriculum_entry.get("completionRequirements")
    tracks = curriculum_entry.get("tracks") or []
    track_badges = " ".join(
        f'<span class="badge b-gray">{html.escape((t.get("nameEn") if lang == "en" else t.get("nameZh")) or t.get("nameOriginal") or "")}</span>'
        for t in tracks if isinstance(t, dict)
    )
    stale_note = ""
    if curriculum_entry.get("status") == "stale":
        stale_note = (
            '<p class="badge b-amber">Source year is older; update in progress.</p>'
            if lang == "en"
            else '<p class="badge b-amber">來源年度較舊，整理更新中。</p>'
        )

    items_html: list[str] = []
    for c in curriculum_entry.get("courses") or []:
        if not isinstance(c, dict):
            continue
        en_l, zh_l, b_cls = cat_labels.get(c.get("category") or "unspecified", cat_labels["unspecified"])
        badge_txt = en_l if lang == "en" else zh_l
        orig = c.get("nameOriginal") or c.get("nameJa") or c.get("nameEn") or ""
        disp = (c.get("nameEn") if lang == "en" else c.get("nameZh")) or orig
        title_html = f"<strong>{html.escape(disp)}</strong>"
        if orig and orig.lower() != disp.lower():
            title_html += f" <span>({html.escape(orig)})</span>"
        credits_val = c.get("credits")
        cr_txt = ""
        if isinstance(credits_val, (int, float)) and credits_val > 0:
            cr_txt = f" · {credits_val:g} cr" if lang == "en" else f" · {credits_val:g} 學分"
        summ = (c.get("summaryEn") if lang == "en" else c.get("summary")) or c.get("summary") or c.get("summaryEn") or ""
        items_html.append(
            f'<li>{title_html} <span class="badge {b_cls}">{html.escape(badge_txt)}</span>{html.escape(cr_txt)}'
            + (f"<br />{html.escape(summ)}" if summ else "")
            + "</li>"
        )

    src_url = curriculum_entry.get("sourceUrl") or src_fallback
    src_year = curriculum_entry.get("sourceYear")
    lv = curriculum_entry.get("lastVerified") or ""
    if lang == "en":
        yr_txt = f"{src_year} " if src_year else ""
        src_line = (
            f'<p><small>Source: <a href="{html.escape(src_url)}" target="_blank" rel="noopener noreferrer">{yr_txt}official curriculum / pamphlet ↗</a>'
            + (f" (verified {html.escape(lv)})" if lv else "")
            + "</small></p>"
            if src_url.startswith(("http://", "https://")) else ""
        )
        req_html = f"<p><strong>Graduation Requirements:</strong> {html.escape(req)}</p>" if req else ""
        tracks_html = f"<p><strong>Core Areas:</strong> {track_badges}</p>" if track_badges else ""
        return f"""
<h2>Curriculum &amp; Core Courses</h2>
{stale_note}
<p>{html.escape(overview)}</p>
{req_html}
{tracks_html}
<ul>
{chr(10).join(items_html)}
</ul>
{src_line}
"""
    yr_txt = f"{src_year} 年度" if src_year else ""
    src_line = (
        f'<p><small>來源：<a href="{html.escape(src_url)}" target="_blank" rel="noopener noreferrer">{yr_txt}官方手冊／課程頁 ↗</a>'
        + (f"（查證日 {html.escape(lv)}）" if lv else "")
        + "</small></p>"
        if src_url.startswith(("http://", "https://")) else ""
    )
    req_html = f"<p><strong>修課／畢業學分要件：</strong>{html.escape(req)}</p>" if req else ""
    tracks_html = f"<p><strong>核心學習領域：</strong>{track_badges}</p>" if track_badges else ""
    return f"""
<h2>課程與講義內容（Curriculum）</h2>
{stale_note}
<p>{html.escape(overview)}</p>
{req_html}
{tracks_html}
<ul>
{chr(10).join(items_html)}
</ul>
{src_line}
"""


def _render_interaction_section(entry: dict[str, Any] | None, lang: str) -> str:
    """Issue #113：課堂互動強度區塊。unknown 明示尚未查證，不推測。"""
    level = (entry or {}).get("interactionLevel") or "unknown"
    labels = {
        "en": {"high": "High (discussion / case method)", "medium": "Medium (mixed lecture + discussion)", "low": "Low (lecture-centered)", "unknown": "Not checked yet"},
        "zh-Hant": {"high": "高（討論／個案法為主）", "medium": "中（講義與討論混合）", "low": "低（講義制為主）", "unknown": "尚未查證"},
    }[lang]
    title = "Class Interaction Intensity" if lang == "en" else "課堂互動強度（發言壓力）"
    if level == "unknown" or not entry:
        note = ("We have not verified this program's class format from official sources yet; do not assume it is lecture-based." if lang == "en"
                else "尚未以官方來源查證本學程上課形式，請勿推測為講義制。")
        return f"<h2>{title}</h2>\n<p><strong>{html.escape(labels['unknown'])}</strong> — {html.escape(note)}</p>"
    basis = entry.get("basisEn") if lang == "en" else entry.get("basis")
    src = entry.get("sourceUrl") or ""
    checked = entry.get("checkedAt") or ""
    src_html = f' <a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(src)} ↗</a>' if src else ""
    checked_label = "Checked" if lang == "en" else "查證日"
    return (f"<h2>{title}</h2>\n<p><strong>{html.escape(labels[level])}</strong></p>"
            f"<p>{html.escape(basis or '')}</p>"
            f"<p>{checked_label}: {html.escape(checked)}{src_html}</p>")
# Issue #110：入試說明會／線上試聽（data/events.json，官方來源逐校查證）
_EVENT_FORMAT = {"online": ("Online", "線上"), "in-person": ("In person", "對面"), "hybrid": ("Hybrid", "混合（線上＋對面）"), "unknown": ("See official page", "見官方頁")}
_EVENT_LANG = {"ja": ("Japanese", "日語"), "en": ("English", "英語"), "zh": ("Chinese", "中文"), "unknown": ("Not stated", "未明載")}

def _event_rows(events, lang, cutoff, school_name=None, prefix=""):
    is_en = lang == "en"
    rows = []
    for e in sorted(events or [], key=lambda x: str(x.get("startAt") or "")):
        start = str(e.get("startAt") or "")
        if e.get("status") == "cancelled" or start[:10] < cutoff:
            continue  # 過期／取消隱藏不刪除（資料保留）
        when = start[:10] + ((" " + start[11:16] + " JST") if e.get("timeKnown") and len(start) > 15 else (" (time TBA)" if is_en else "（時間見官方頁）"))
        fmt = _EVENT_FORMAT.get(e.get("format"), _EVENT_FORMAT["unknown"])[0 if is_en else 1]
        lng = _EVENT_LANG.get(e.get("language"), _EVENT_LANG["unknown"])[0 if is_en else 1]
        link_url = e.get("registrationUrl") or e.get("sourceUrl") or ""
        link_label = ("Register / details ↗" if e.get("registrationUrl") else "Official page ↗") if is_en else ("報名／詳情 ↗" if e.get("registrationUrl") else "官方頁 ↗")
        link = f'<a href="{html.escape(link_url)}" target="_blank" rel="noopener noreferrer">{link_label}</a>' if link_url.startswith(("http://","https://")) else ""
        school_cell = f"<td>{school_name}</td>" if school_name else ""
        rows.append(f"<tr><td>{html.escape(when)}</td>{school_cell}<td>{html.escape(str(e.get('title') or ''))}</td><td>{html.escape(fmt)}</td><td>{html.escape(lng)}</td><td>{link}</td></tr>")
    return rows

def _render_events_section(events_entry, lang, cutoff):
    is_en = lang == "en"
    entry = events_entry or {}
    rows = _event_rows(entry.get("events"), lang, cutoff)
    page_url = entry.get("eventPageUrl") or ""
    page_link = ""
    if page_url.startswith(("http://","https://")):
        page_link = (f' <a href="{html.escape(page_url)}" target="_blank" rel="noopener noreferrer">Official events page ↗</a>' if is_en else f' <a href="{html.escape(page_url)}" target="_blank" rel="noopener noreferrer">官方說明會頁 ↗</a>')
    checked = entry.get("checkedAt") or cutoff
    if rows:
        head = "<tr><th>Date (JST)</th><th>Event</th><th>Format</th><th>Language</th><th>Link</th></tr>" if is_en else "<tr><th>日期（JST）</th><th>活動</th><th>形式</th><th>語言</th><th>連結</th></tr>"
        title = "Admission Info Sessions & Trial Classes" if is_en else "入試說明會／線上試聽"
        note = f"Checked {checked} against official pages; verify before registering." if is_en else f"於 {checked} 依官方頁查證；報名前請再確認。"
        return f"<h2>{title}</h2><table>{head}{''.join(rows)}</table><p>{note}{page_link}</p>"
    if entry.get("noEventsFound"):
        msg = f"No upcoming info session announced as of {checked}." if is_en else f"截至 {checked} 查證，官方未公告即將舉行的說明會。"
    else:
        msg = "Info-session schedule being verified." if is_en else "說明會資訊查證中。"
    title = "Admission Info Sessions & Trial Classes" if is_en else "入試說明會／線上試聽"
    return f"<h2>{title}</h2><p>{msg}{page_link}</p>"

def build_events_page(lang, schools_doc, events_doc, assets_hash, disclaimer_html, updated, topbar_html="", auth_script=""):
    """全校說明會一覽（/guides/admission-events/），依日期排序，過期隱藏。"""
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    cutoff = (events_doc or {}).get("updatedAt") or updated
    names = {}
    for s in schools_doc.get("schools", []):
        names[s.get("id")] = str(((s.get("en") or {}).get("name") if is_en else None) or s.get("name") or s.get("id") or "")
    rows = []
    for entry in (events_doc or {}).get("schools", []):
        sid = entry.get("schoolId")
        name = html.escape(names.get(sid, sid or ""))
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(str(sid))}/">{name}</a>'
        rows += _event_rows(entry.get("events"), lang, cutoff, school_name=name)
    # 依日期排序（列首格為日期）
    rows.sort(key=lambda r: r.split("<td>",2)[1][:10] if "<td>" in r else "")
    head = "<tr><th>Date (JST)</th><th>Program</th><th>Event</th><th>Format</th><th>Language</th><th>Link</th></tr>" if is_en else "<tr><th>日期（JST）</th><th>學程</th><th>活動</th><th>形式</th><th>語言</th><th>連結</th></tr>"
    empty = "<p>No upcoming sessions listed.</p>" if is_en else "<p>目前無即將舉行的場次。</p>"
    table = f"<table>{head}{''.join(rows)}</table>" if rows else empty
    body = (f"<p>Admission info sessions, open campuses and trial classes across all listed programs, compiled from official university pages (checked {cutoff}). Past sessions are hidden; always confirm on the official page before registering.</p>{table}" if is_en else f"<p>彙整全部收錄學程的入試說明會、オープンキャンパス與模擬授業／試聽，依官方頁查證（{cutoff}）。過期場次自動隱藏；報名前請至官方頁再確認。</p>{table}")
    return render_article_shell(lang=lang, en_path="/guides/admission-events/", zh_path="/zh-tw/guides/admission-events/",
        title=("Japan MBA/MOT Admission Info Sessions" if is_en else "日本 MBA/MOT 入試說明會一覽"),
        description=("Upcoming admission info sessions and trial classes for Japanese MBA/MOT programs, from official pages." if is_en else "日本 MBA/MOT 各校入試說明會、線上試聽與模擬授業日期一覽，依官方頁查證。"),
        h1=("Admission Info Sessions" if is_en else "入試說明會／線上試聽一覽"),
        subtitle=("All programs · official sources" if is_en else "全部學程・官方來源查證"),
        updated=cutoff, body_html=body, disclaimer_html=disclaimer_html, assets_hash=assets_hash,
        topbar_html=topbar_html, auth_script=auth_script)


# Issue #127/#131：獎學金獨立頁（data/scholarships.json structured limits 為單一基準）
# 模板已抽至 scholarships_page.py；此 shim 保持 build_site.py 既有 import 與呼叫不變。
def build_scholarships_page(lang, scholarships_doc, assets_hash, disclaimer_html, updated, topbar_html="", auth_script=""):
    from scholarships_page import build_scholarships_page as _build
    return _build(lang, scholarships_doc, assets_hash, disclaimer_html, updated,
                  topbar_html=topbar_html, auth_script=auth_script,
                  render_article_shell=render_article_shell)


# Issue #139：學校特色與為什麼選擇這所（data/school_insights.json，摘要自寫＋引導連結）
_REASON_LABELS = {
    "international": ("International environment", "國際化環境"),
    "case_method": ("Case method", "個案教學"),
    "industry_network": ("Industry links", "產學連結"),
    "alumni_network": ("Alumni network", "校友網絡"),
    "entrepreneurship": ("Entrepreneurship", "創業創新"),
    "faculty": ("Faculty", "教授陣容"),
    "part_time_flex": ("Working-adult flexibility", "在職彈性"),
    "location": ("Location", "地理區位"),
    "tuition_value": ("Tuition value", "學費性價比"),
    "tech_management": ("Technology management", "技術與科技管理"),
}
REASON_LABELS = _REASON_LABELS
_LANG_LABELS = {"zh-TW": ("Traditional Chinese", "繁體中文"), "zh": ("Chinese", "中文"), "en": ("English", "英文"), "ja": ("Japanese", "日文")}

def _render_insights_section(entry, lang):
    if not entry:
        return ""
    is_en = lang == "en"
    feats = ((entry.get("schoolFeatures") or {}).get("en" if is_en else "zh")) or []
    sources = ((entry.get("schoolFeatures") or {}).get("sources")) or []
    reasons = entry.get("choiceReasons") or []
    articles = entry.get("referenceArticles") or []
    if not feats and not articles:
        return ""
    title = "School Highlights and Why Students Choose This Program" if is_en else "學校特色與為什麼選擇這所"
    feat_html = "".join(f"<li>{html.escape(str(f))}</li>" for f in feats)
    badges = " ".join(
        f'<span class="badge b-gray">{html.escape(_REASON_LABELS.get(r, (r, r))[0 if is_en else 1])}</span>'
        for r in reasons if r in _REASON_LABELS)
    src_links = " · ".join(
        f'<a href="{html.escape(u)}" target="_blank" rel="noopener noreferrer">{"Feature source ↗" if is_en else "特色來源 ↗"}</a>'
        for u in sources if isinstance(u, str) and u.startswith(("http://", "https://")))
    cards = []
    for a in articles:
        url = a.get("url") or ""
        if not url.startswith(("http://", "https://")):
            continue
        summary = ((a.get("summary") or {}).get("en" if is_en else "zh")) or ""
        note = ((a.get("programNote") or {}).get("en" if is_en else "zh")) or ""
        meta_bits = [x for x in [a.get("author"), a.get("sourceName"), a.get("publishedAt"),
                                 _LANG_LABELS.get(a.get("lang"), (a.get("lang"), a.get("lang")))[0 if is_en else 1]] if x]
        cards.append(
            f'<section style="border:1px solid #e5e7eb;border-radius:12px;padding:14px 16px;margin:12px 0;max-width:100%;box-sizing:border-box">'
            f'<h3 style="margin:0 0 6px;overflow-wrap:anywhere">{html.escape(str(a.get("title") or ""))}</h3>'
            f'<p><small>{html.escape(" · ".join(str(x) for x in meta_bits))}</small></p>'
            f'<p>{html.escape(summary)}</p>'
            + (f'<p><strong>{"Program note" if is_en else "學制註記"}:</strong> {html.escape(note)}</p>' if note else "")
            + f'<p><a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{"Read the original ↗" if is_en else "閱讀原文 ↗"}</a>'
            f' · {"Checked" if is_en else "查證日"} {html.escape(str(a.get("verifiedAt") or ""))}</p></section>')
    intro = ("Original short summaries by Japan MBA DB, linking to the source articles. Read the original for the full story."
             if is_en else "以下為本站自寫短摘要並引導至原文，完整內容請閱讀原文。")
    return (f'<section id="school-insights" style="scroll-margin-top:80px"><h2>{title}</h2><p>{intro}</p>'
            + (f"<ul>{feat_html}</ul>" if feat_html else "")
            + (f"<p>{badges}</p>" if badges else "")
            + (f"<p><small>{src_links}</small></p>" if src_links else "")
            + "".join(cards) + "</section>\n")


# Issue #149：上課時段（方案 A 互斥主值）專頁顯示；與 build_site.py
# SCHEDULE_BADGE_KEYS／assets/js/main.js SCHEDULE_BADGES 同步。
_SCHEDULE_LABELS = {
    "daytime": ("Weekday Daytime", "平日白天"),
    "evening_weekend": ("Evenings / Weekends", "夜間／週末"),
    "mixed": ("Daytime + Evenings/Weekends", "白天＋夜間週末"),
    "online": ("Mostly Online", "線上為主"),
    "unknown": ("Schedule Not Stated", "時段未明文"),
}


def _schedule_html(school: dict[str, Any], lang: str) -> str:
    val = school.get("schedule") if school.get("schedule") in _SCHEDULE_LABELS else "unknown"
    label = _SCHEDULE_LABELS[val][0 if lang == "en" else 1]
    cls = {"daytime": "b-blue", "evening_weekend": "b-amber", "mixed": "b-green", "online": "b-green"}.get(val, "b-gray")
    note = _field(school, "scheduleNote", lang)
    src = str(school.get("scheduleSourceUrl") or "")
    checked = str(school.get("scheduleCheckedAt") or "")
    parts = [f'<span class="badge {cls}">{html.escape(label)}</span>']
    if note:
        parts.append(html.escape(note))
    if src.startswith(("https://", "http://")):
        src_label = "Official schedule source ↗" if lang == "en" else "官方時段來源 ↗"
        parts.append(f'<a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{src_label}</a>')
    if checked:
        parts.append(html.escape(f"Checked {checked}" if lang == "en" else f"查證日期 {checked}"))
    heading = "Class Schedule" if lang == "en" else "上課時段"
    return f"<p><strong>{heading}:</strong> " + " · ".join(parts) + "</p>\n"


def build_program_page(
    school: dict[str, Any],
    all_schools: list[dict[str, Any]],
    lang: str,
    assets_hash: str,
    disclaimer_html: str,
    topbar_html: str = "",
    auth_script: str = "",
    ui: dict[str, Any] | None = None,
    curriculum_entry: dict[str, Any] | None = None,
    interaction_entry: dict[str, Any] | None = None,
    events_entry: dict[str, Any] | None = None,
    events_cutoff: str = "2026-12-19",
    insights_entry: dict[str, Any] | None = None,
) -> str:
    sid = school["id"]
    name = _field(school, "name", lang)
    meta = _field(school, "meta", lang)
    status_label = _field(school, "statusLabel", lang)
    deadline = _field(school, "deadline", lang)
    exam_text = _field(school, "examText", lang)
    coe_text = _field(school, "coeText", lang)
    tuition = _field(school, "tuitionText", lang)
    hsp_detail = _field(school, "hspDetail", lang)
    ratio = _field(school, "ratio", lang)
    focus = _field(school, "focus", lang)
    src = school.get("sourceUrl") or ""
    last_verified = school.get("lastVerified") or "2026-11-29"
    teach_lang = ("Japanese-taught" if school.get("lang") == "日語" else "English-taught") if lang == "en" else (school.get("lang") or "未確認")
    # jp-mba-crawler #95：人工查證 langText（入學梯次別授課語言）優先於 lang 推導顯示；
    # 篩選欄位為 langs（雙語／多梯次，#134）或 lang（單語 fallback），不因 langText 改變。
    _lang_text = (school.get("en") or {}).get("langText") if lang == "en" else school.get("langText")
    if isinstance(_lang_text, str) and _lang_text.strip():
        teach_lang = _lang_text.strip()
    # jp-mba-crawler #95：sourceUrls 為人工查證補充官方來源，專頁來源區一併列出。
    _extra_sources = [
        u.strip() for u in (school.get("sourceUrls") or [])
        if isinstance(u, str) and u.strip().startswith(("https://", "http://")) and u.strip() != src
    ]
    extra_sources_html = "".join(
        f'<p><a href="{html.escape(u)}" target="_blank" rel="noopener noreferrer">{html.escape(u)} ↗</a></p>\n'
        for u in _extra_sources
    )

    # Issue #15：專頁 §7 補 COE 徽章，與首頁表格同一套文案與 class。
    # ui 由 build_site.py 傳入 I18N_UI[lang]；直接呼叫時退回同文案的內建值。
    if ui is None:
        ui = {
            "badgeCoeOk": "Official COE Confirmed" if lang == "en" else "官方確認可辦 COE",
            "badgeCoeCheck": "Confirm COE in Advance" if lang == "en" else "需事前確認 COE",
            "badgeCoeUnknown": "Not confirmed" if lang == "en" else "未確認",
        }
    coe_val = school.get("coe")
    if coe_val == "confirmed":
        coe_badge = f'<span class="badge b-green">{ui["badgeCoeOk"]}</span>'
    elif coe_val == "check":
        coe_badge = f'<span class="badge b-amber">{ui["badgeCoeCheck"]}</span>'
    else:
        coe_badge = f'<span class="badge b-gray">{ui["badgeCoeUnknown"]}</span>'

    page_others = [o for o in all_schools if o["id"] in PROGRAM_PAGE_IDS and o["id"] != sid]
    # Related 最多 5 間：同授課語言優先，其次高度人才指定校；同順位維持資料原始順序。
    page_others.sort(key=lambda o: (o.get("lang") != school.get("lang"), o.get("designated") != "yes"))
    others = page_others[:5]
    related_links = "\n".join(
        f'<li><a href="{("/programs/" if lang == "en" else "/zh-tw/programs/")}{o["id"]}/">{html.escape(_field(o, "name", lang))}</a> — {html.escape(_field(o, "meta", lang))}</li>'
        for o in others
    )

    curriculum_html = _render_curriculum_section(school, curriculum_entry, lang)
    interaction_html = _render_interaction_section(interaction_entry, lang)
    events_html = _render_events_section(events_entry, lang, events_cutoff)
    insights_html = _render_insights_section(insights_entry, lang)

    if lang == "en":
        track_desc = (
            "Working professionals only"
            if school.get("applicantTrack") == "working_only"
            else "Both working professionals and general/fresh graduates (requirements vary by track)"
        )
        body = f"""
<h2>1. Program Overview</h2>
<p><strong>{html.escape(name)}</strong> ({html.escape(meta)}). Core curriculum focus: {html.escape(focus)}.</p>
{curriculum_html}
{interaction_html}
{insights_html}<h2>2. Admission Requirements &amp; Applicant Tracks</h2>
<p><strong>Eligible Tracks:</strong> {html.escape(track_desc)}. Estimated historical ratio: {html.escape(ratio)}.</p>

<h2>3. Application Period &amp; Current Status</h2>
<p><strong>Status:</strong> {html.escape(status_label)}<br /><strong>Schedule:</strong> {html.escape(deadline)}</p>
{events_html}

<h2>4. Examination &amp; Interview Format</h2>
<p>{html.escape(exam_text)}</p>

<h2>5. Teaching Language &amp; Class Schedule</h2>
<p>{html.escape(teach_lang)}</p>
{_schedule_html(school, lang)}

<h2>6. Estimated Total Tuition</h2>
<p><strong>{html.escape(tuition)}</strong> (verify latest enrollment &amp; facility fees in the official guidelines).</p>
<p>Possibly applicable scholarships: <a href="/scholarships/">Scholarships overview</a> (general schemes; school-specific scholarships and recommendation slots per the school's latest official announcements — please confirm).</p>

<h2>7. Student Visa (COE) Eligibility</h2>
<p>{coe_badge}</p>
<p>{html.escape(coe_text)}</p>

<h2>8. Highly Skilled Professional (HSP) Points &amp; PR Reference</h2>
<p><strong>Academic Points Reference:</strong> {html.escape(hsp_detail)}. Note: Academic points (max 45 pts) are one component of the 70/80-pt HSP total score. Permanent Residency filings follow the <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">ISA Oct 1, 2026 revised PR guidelines</a> (applied by filing period through Mar 31, 2027 and Apr 1, 2027 onward). See <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">ISA HSP Q&amp;A</a>.</p>
<p><a href="/tools/hsp-calculator/?school={sid}">Calculate your full HSP score with this program →</a></p>

<h2>9. Official Sources</h2>
<p><a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(src)} ↗</a></p>
{extra_sources_html}

<h2>10. Last Verified</h2>
<p>{html.escape(last_verified)} (compiled from official university admission guidelines).</p>

<h2>11. Related Programs</h2>
<ul>
{related_links}
<li><a href="/">Compare all programs on the main database (COE status labeled per program)</a></li>
<li><a href="/guides/japan-mba-student-visa-coe/">Japan MBA Student Visa (COE) Eligibility Guide</a></li>
</ul>
"""
        return render_article_shell(
            lang="en",
            en_path=f"/programs/{sid}/",
            zh_path=f"/zh-tw/programs/{sid}/",
            title=f"{name} | COE, Tuition, Deadlines & HSP Points",
            description=f"Official 2027 admission details for {name}: Student Visa (COE) eligibility, deadlines, exam/interview format, tuition ({tuition}), and HSP points.",
            h1=name,
            subtitle=f"{meta} · Verified 2027 Admission & Student Visa (COE) Profile",
            updated=last_verified,
            body_html=body,
            disclaimer_html=disclaimer_html,
            assets_hash=assets_hash,
            topbar_html=topbar_html,
            auth_script=auth_script,
        )

    track_desc_zh = (
        "僅限具實務工作經驗之社會人"
        if school.get("applicantTrack") == "working_only"
        else "同時開放社會人與一般／進學者報考（各組選考科目不同）"
    )
    body = f"""
<h2>1. 學程總覽（Program Overview）</h2>
<p><strong>{html.escape(name)}</strong>（{html.escape(meta)}）。核心課程方向：{html.escape(focus)}。</p>
{curriculum_html}
{interaction_html}
{insights_html}<h2>2. 報考身分與申請門檻（Admission Requirements）</h2>
<p><strong>適用身分：</strong>{html.escape(track_desc_zh)}。歷史／推估倍率：{html.escape(ratio)}。</p>

<h2>3. 出願期限與當期狀態（Application Period）</h2>
<p><strong>狀態：</strong>{html.escape(status_label)}<br /><strong>時程摘要：</strong>{html.escape(deadline)}</p>
{events_html}

<h2>4. 選考方式與筆試／面試（Examination &amp; Interview）</h2>
<p>{html.escape(exam_text)}</p>

<h2>5. 授課語言與上課時段（Teaching Language &amp; Class Schedule）</h2>
<p>{html.escape(teach_lang)}</p>
{_schedule_html(school, lang)}

<h2>6. 預估總學費（Tuition）</h2>
<p><strong>{html.escape(tuition)}</strong>（實際學雜費與入學金請以當年度官方募集要項為準）。</p>
<p>可能適用的獎學金：<a href="/zh-tw/scholarships/">獎學金整理</a>（通用型為主；校內專屬獎學金與推薦名額請以該校最新官網公告為準，需再確認）。</p>

<h2>7. 留學簽證（COE）申請資格</h2>
<p>{coe_badge}</p>
<p>{html.escape(coe_text)}</p>

<h2>8. 高度人才（HSP）學歷積分與永住規則參考</h2>
<p><strong>學歷加分參考：</strong>{html.escape(hsp_detail)}。請注意 45 分為「學歷單項上限」，並非 HSP 70／80 分總積分門檻。永住申請須依 <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">出入國在留管理廳 2026/10/01 永住指引改定</a> 之申請期間判定，並可對照 <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">官方 HSP Q&amp;A（2026/04）</a>。</p>
<p><a href="/zh-tw/tools/hsp-calculator/?school={sid}">用本學程試算你的 HSP 總分 →</a></p>

<h2>9. 官方資料來源（Official Sources）</h2>
<p><a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(src)} ↗</a></p>
{extra_sources_html}

<h2>10. 最後核實日期（Last Verified）</h2>
<p>{html.escape(last_verified)}（依據大學官方最新招生簡章整理）。</p>

<h2>11. 相關推薦學程與指南（Related Programs）</h2>
<ul>
{related_links}
<li><a href="/zh-tw/">返回選校資料庫比較全部課程（COE 狀態逐校標示）</a></li>
<li><a href="/zh-tw/guides/japan-mba-student-visa-coe/">日本 MBA / MOT 留學簽證（COE）申請條件指南</a></li>
</ul>
"""
    return render_article_shell(
        lang="zh-Hant",
        en_path=f"/programs/{sid}/",
        zh_path=f"/zh-tw/programs/{sid}/",
        title=f"{name}｜COE 留學簽證、學費、出願期限與 HSP 積分",
        description=f"彙整 {name} 最新 2027 招生資訊：COE 留學簽證資格、出願期限、免筆試／面試規定、預估學費（{tuition}）與 HSP 學歷積分。",
        h1=name,
        subtitle=f"{meta}・2027 年度招生與 COE 簽證完整整理",
        updated=last_verified,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
        topbar_html=topbar_html,
        auth_script=auth_script,
    )



def build_mot_vs_mba_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """MOT vs MBA 怎麼選（/guides/mot-vs-mba-japan/，內容第五篇）。

    分類口徑透明化：focus 欄位明示「技術經營（MOT）」者列為 MOT 導向，
    其餘收錄課程列為 MBA／經營管理類（含研究型經營學碩士，不宣稱全為
    MBA 學位）。筆數、學費中位數／區間、授課語言與 COE 統計全由
    schools.json 於 build 時生成，不硬編碼、不捏造。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]
    mot = [s for s in schools if "技術經營（MOT）" in str(s.get("focus") or "")]
    other = [s for s in schools if s not in mot]
    missing = "Being compiled" if is_en else "資料整理中"

    def field(s: dict[str, Any], key: str) -> str:
        v = (s.get("en") or {}).get(key) or s.get(key) if is_en else s.get(key)
        return html.escape(str(v)) if v else missing

    def fmt_total(n: float) -> str:
        if is_en:
            return "¥" + f"{n / 100:.3f}".rstrip("0").rstrip(".") + "M"
        return f"¥{n:g} 萬"

    def stats(group: list[dict[str, Any]]) -> dict[str, Any]:
        nums = sorted(float(s["tuitionNum"]) for s in group
                      if isinstance(s.get("tuitionNum"), (int, float)) and s["tuitionNum"] > 0)
        median = (nums[len(nums) // 2] if len(nums) % 2
                  else (nums[len(nums) // 2 - 1] + nums[len(nums) // 2]) / 2) if nums else None
        return {
            "count": len(group),
            "median": fmt_total(median) if median else missing,
            "range": f"{fmt_total(nums[0])}–{fmt_total(nums[-1])}" if nums else missing,
            "coe_confirmed": sum(1 for s in group if s.get("coe") == "confirmed"),
            "japanese": sum(1 for s in group if s.get("lang") == "日語"),
            "english": sum(1 for s in group if s.get("lang") == "全英語"),
            "open": sum(1 for s in group if str(s.get("status") or "").startswith("open")),
        }

    ms, os_ = stats(mot), stats(other)

    rows = []
    for s in sorted(mot, key=lambda x: (x.get("tuitionNum") or 10**9, str(x.get("id") or ""))):
        sid = str(s.get("id") or "")
        name = field(s, "name")
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        dates = [d for d in (s.get("deadlineDates") or []) if isinstance(d, str) and len(d) == 10]
        dates_html = "<br>".join(html.escape(format_deadline_date(s, d, is_en)) for d in dates) if dates else missing
        coe = str(s.get("coe") or "")
        coe_html = ("Confirmed" if coe == "confirmed" else "Check with school") if is_en else (
            "可辦（confirmed）" if coe == "confirmed" else "需向校方確認")
        rows.append(
            f"<tr><td>{name}</td><td>{field(s, 'meta')}</td><td>{field(s, 'tuitionText')}</td>"
            f"<td>{dates_html}</td><td>{coe_html}</td><td>{field(s, 'focus')}</td></tr>"
        )
    rows_html = "\n".join(rows)

    if is_en:
        head = ("<tr><th>Program</th><th>Type / Location</th><th>Tuition</th><th>Deadlines</th>"
                "<th>Student visa (COE)</th><th>Focus</th></tr>")
        summary = (
            "<table class=\"pro-table\"><thead><tr><th></th><th>MOT-leaning</th>"
            "<th>MBA / management (rest of database)</th></tr></thead><tbody>"
            f"<tr><td>Programs listed</td><td>{ms['count']}</td><td>{os_['count']}</td></tr>"
            f"<tr><td>Median recorded total tuition</td><td>{ms['median']}</td><td>{os_['median']}</td></tr>"
            f"<tr><td>Tuition range</td><td>{ms['range']}</td><td>{os_['range']}</td></tr>"
            f"<tr><td>Japanese-taught / English-taught<br><small>(counted by each program's primary language filter; Yamaguchi MOT also has an October English-taught intake — see the list below)</small></td><td>{ms['japanese']} / {ms['english']}</td>"
            f"<td>{os_['japanese']} / {os_['english']}</td></tr>"
            f"<tr><td>COE sponsorship confirmed</td><td>{ms['coe_confirmed']} of {ms['count']}</td>"
            f"<td>{os_['coe_confirmed']} of {os_['count']}</td></tr>"
            f"<tr><td>Currently open (spring/fall intake)</td><td>{ms['open']}</td><td>{os_['open']}</td></tr>"
            "</tbody></table>"
        )
        body = f"""<p>“Should I apply for an MOT or an MBA in Japan?” is the first fork most engineers and R&amp;D professionals hit. Of the {len(schools)} programs in our database (last updated {html.escape(updated)}), {ms['count']} state Management of Technology (MOT) explicitly in their focus and {os_['count']} are MBA / management programs (including research-track management master's degrees). Every number below is generated from the database at build time — confirm details against each school's official guidelines before applying.</p>
<h2>The short answer</h2>
<p>An MBA trains general management: strategy, marketing, finance, accounting, organisational leadership — the toolkit for running a business unit or company. An MOT (Management of Technology, 技術経営) applies management to technology itself: R&amp;D management, intellectual-property strategy, technology commercialisation, innovation and DX. If your career asset is technical expertise and you want to lead product, R&amp;D or technology strategy, MOT builds directly on it; if you want to move into general management, marketing or finance roles, an MBA's breadth usually fits better. The boundary is porous — several business schools teach MOT themes inside an MBA, and degree titles vary by school — so judge each program by its curriculum and faculty, not the label alone.</p>
<h2>Side by side in our database</h2>
{summary}
<p>Two practical consequences stand out. First, language: the MOT-leaning programs we list are mostly Japanese-taught, with an English-taught intake exception (Yamaguchi MOT's October 2027 intake at the Ube campus is taught in English), while English-taught options are still concentrated mainly on the MBA side — if you need English instruction, start from the <a href="{prefix}/guides/english-mba-japan/">English-taught MBA comparison</a>. Second, cost: the MOT median recorded total ({ms['median']}) sits below the MBA-side median ({os_['median']}), largely because most MOT programs here are national universities; see the full <a href="{prefix}/guides/tuition-ranking/">tuition ranking</a> for program-by-program figures. COE sponsorship also needs care on the MOT side — only {ms['coe_confirmed']} of {ms['count']} are confirmed sponsors, so check the <a href="{prefix}/guides/coe-student-visa/">COE &amp; student visa guide</a> and confirm with the school before paying any fees.</p>
<h2>The {ms['count']} MOT-leaning programs</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>How to decide</h2>
<p>Ask three questions. (1) What will you sell after graduation — technical leadership (product/R&amp;D/IP strategy) or general management? (2) Can you study in Japanese? Most of the {ms['count']} MOT-leaning programs above are Japanese-taught (the exception is Yamaguchi MOT: its April intake is Japanese-taught and its October intake at the Ube campus is English-taught), so check each program page to confirm the language of each intake, the exam format and whether an on-site written exam applies (see also <a href="{prefix}/guides/japan-mba-no-written-exam/">programs without a written exam</a>). (3) Does the school sponsor your COE and fit your timeline? Cross-check deadlines on the <a href="{prefix}/guides/japan-mba-application-timeline/">application timeline</a>. When in doubt, compare curricula and faculty on the individual program pages linked above rather than relying on the MOT/MBA label.</p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">Tuition ranking →</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">Full application timeline →</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/mot-vs-mba-japan/",
            zh_path="/zh-tw/guides/mot-vs-mba-japan/",
            title=f"MOT vs MBA in Japan: How to Choose ({ms['count']} MOT Programs Compared)",
            description="MOT (Management of Technology) vs MBA in Japan: curriculum focus, language, tuition medians, COE status and the MOT-leaning programs in our database.",
            h1="MOT vs MBA in Japan — How to Choose",
            subtitle=f"{ms['count']} MOT-leaning vs {os_['count']} MBA/management programs: focus, language, tuition and COE in one comparison.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    head = ("<tr><th>學校與專攻</th><th>類型／地點</th><th>學費</th><th>出願截止</th>"
            "<th>留學簽證（COE）</th><th>特色</th></tr>")
    summary = (
        "<table class=\"pro-table\"><thead><tr><th></th><th>MOT 導向</th>"
        "<th>MBA／經營管理類（其餘收錄）</th></tr></thead><tbody>"
        f"<tr><td>收錄課程數</td><td>{ms['count']}</td><td>{os_['count']}</td></tr>"
        f"<tr><td>收錄總學費中位數</td><td>{ms['median']}</td><td>{os_['median']}</td></tr>"
        f"<tr><td>學費區間</td><td>{ms['range']}</td><td>{os_['range']}</td></tr>"
        f"<tr><td>日語授課／全英語授課<br><small>（上表依主篩選欄位統計，其中山口 MOT 另有 10 月全英語梯次（詳見下方清單））</small></td><td>{ms['japanese']}／{ms['english']}</td>"
        f"<td>{os_['japanese']}／{os_['english']}</td></tr>"
        f"<tr><td>COE 代辦已確認</td><td>{ms['coe_confirmed']}／{ms['count']}</td>"
        f"<td>{os_['coe_confirmed']}／{os_['count']}</td></tr>"
        f"<tr><td>目前開放申請（春／秋入學）</td><td>{ms['open']}</td><td>{os_['open']}</td></tr>"
        "</tbody></table>"
    )
    body = f"""<p>「去日本讀 MOT 還是 MBA？」是工程師與研發背景申請者最先遇到的分岔。本站收錄 {len(schools)} 個課程（資料基準日 {html.escape(updated)}），其中 {ms['count']} 個在特色欄位明示技術經營（MOT），{os_['count']} 個為 MBA／經營管理類（含研究型經營學碩士）。以下所有數字皆於 build 時由資料庫生成；正式出願前請以各校官方募集要項為準。</p>
<h2>一句話結論</h2>
<p>MBA 訓練的是綜合經營管理：策略、行銷、財務、會計、組織領導——經營一個事業單位或公司所需的工具箱。MOT（Management of Technology，技術經營）則把管理用在「技術」本身：研發管理、智慧財產戰略、技術商品化、創新與 DX。若你的職涯資產是技術專業，想往產品、研發或技術戰略領導走，MOT 直接疊加在既有優勢上；若想轉向綜合管理、行銷或財務職能，MBA 的廣度通常更合適。兩者邊界並不絕對——不少商學院在 MBA 內教 MOT 主題，各校學位名稱也不同——請以課程與師資判斷，不要只看標籤。</p>
<h2>本站資料並排比較</h2>
{summary}
<p>兩個實務後果最值得注意。第一是語言：本站 MOT 導向課程多以日語授課，但有全英語梯次例外（如山口 MOT 2027 年 10 月宇部教室為全英語授課）；全英語選項仍主要集中在 MBA 側——需要英語授課者請先看<a href="{prefix}/guides/english-mba-japan/">全英語 MBA 比較</a>。第二是費用：MOT 收錄總學費中位數（{ms['median']}）低於 MBA 側（{os_['median']}），主因是 MOT 多為國立大學；逐校數字見<a href="{prefix}/guides/tuition-ranking/">學費排行</a>。COE 方面 MOT 側僅 {ms['coe_confirmed']}／{ms['count']} 已確認代辦，繳費前請先看<a href="{prefix}/guides/coe-student-visa/">COE 與學生簽證流程指南</a>並向校方確認。</p>
<h2>{ms['count']} 個 MOT 導向課程</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>怎麼決定</h2>
<p>問自己三個問題。（1）畢業後要賣的是什麼——技術領導（產品／研發／智財戰略）還是綜合管理？（2）能用日語上課嗎？上表 {ms['count']} 個 MOT 導向課程以日語授課為主（僅山口 MOT 10 月宇部梯次為全英語），請逐校看專頁確認各梯次授課語言、選考方式與是否需現場筆試（另見<a href="{prefix}/guides/japan-mba-no-written-exam/">免現場筆試課程比較</a>）。（3）學校是否代辦 COE、時程是否配合？截止日請對照<a href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表</a>。拿不定主意時，比較上表連結的各校專頁課程與師資，比只看 MOT／MBA 標籤可靠。</p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">學費排行 →</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表 →</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/mot-vs-mba-japan/",
        zh_path="/zh-tw/guides/mot-vs-mba-japan/",
        title=f"日本 MOT vs MBA 怎麼選：{ms['count']} 個技術經營課程比較",
        description="日本 MOT（技術經營）與 MBA 的差別：課程重點、授課語言、學費中位數、COE 狀態，以及本站 MOT 導向課程一表比較。",
        h1="日本 MOT vs MBA 怎麼選",
        subtitle=f"{ms['count']} 個 MOT 導向 vs {os_['count']} 個 MBA／經營管理課程：重點、語言、學費與 COE 一次看完。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


def build_hsp_points_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """HSP 高度人才加分校總整理（/guides/japan-mba-hsp-points/，內容第六篇）。

    排名口徑：schools.json 的 hspMax（學位基礎分＋日本學位加分＋
    法務大臣指定校加分後的收錄上限）由高到低，同分以 tuitionNum
    由低到高。分級筆數、指定校／COE／開放申請統計與學費區間全於
    build 時生成，不硬編碼。coe=check 一律標示「需向校方確認」，
    不宣稱可辦；hspDetail 含區間者（如學位認列未定）另行註明，
    不把區間上限當成確定分數。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]
    missing = "Being compiled" if is_en else "資料整理中"

    def field(s: dict[str, Any], key: str) -> str:
        v = (s.get("en") or {}).get(key) or s.get(key) if is_en else s.get(key)
        return html.escape(str(v)) if v else missing

    def fmt_total(n: float) -> str:
        if is_en:
            return "¥" + f"{n / 100:.3f}".rstrip("0").rstrip(".") + "M"
        return f"¥{n:g} 萬"

    def coe_html(s: dict[str, Any]) -> str:
        if s.get("coe") == "confirmed":
            return "Confirmed" if is_en else "可辦（confirmed）"
        return "Check with school" if is_en else "需向校方確認（check）"

    def designated_html(s: dict[str, Any]) -> str:
        if s.get("designated") == "yes":
            return "Yes" if is_en else "是"
        return "No" if is_en else "否"

    ranked = sorted(
        schools,
        key=lambda s: (-(s.get("hspMax") or 0), s.get("tuitionNum") or 10**9,
                       str(s.get("id") or "")),
    )
    tiers = sorted({int(s["hspMax"]) for s in schools
                    if isinstance(s.get("hspMax"), (int, float))}, reverse=True)
    top_tier = tiers[0] if tiers else 0
    top = [s for s in schools if s.get("hspMax") == top_tier]
    designated = [s for s in schools if s.get("designated") == "yes"]
    range_schools = [s for s in schools if "–" in str(s.get("hspDetail") or "")]
    # 短名單：最高分級＋COE 已確認＋目前開放申請，依學費取前五（全生成）。
    shortlist = [s for s in ranked
                 if s.get("hspMax") == top_tier and s.get("coe") == "confirmed"
                 and str(s.get("status") or "").startswith("open")][:5]

    def tier_stats(tier: int) -> dict[str, Any]:
        group = [s for s in schools if s.get("hspMax") == tier]
        nums = sorted(float(s["tuitionNum"]) for s in group
                      if isinstance(s.get("tuitionNum"), (int, float)) and s["tuitionNum"] > 0)
        return {
            "count": len(group),
            "designated": sum(1 for s in group if s.get("designated") == "yes"),
            "coe_confirmed": sum(1 for s in group if s.get("coe") == "confirmed"),
            "coe_check": sum(1 for s in group if s.get("coe") != "confirmed"),
            "open": sum(1 for s in group if str(s.get("status") or "").startswith("open")),
            "range": f"{fmt_total(nums[0])}–{fmt_total(nums[-1])}" if nums else missing,
        }

    summary_rows = "\n".join(
        f"<tr><td>{tier}</td><td>{st['count']}</td><td>{st['designated']}</td>"
        f"<td>{st['coe_confirmed']} / {st['coe_check']}</td><td>{st['open']}</td>"
        f"<td>{st['range']}</td></tr>"
        for tier in tiers for st in [tier_stats(tier)]
    )

    rows = []
    for s in ranked:
        sid = str(s.get("id") or "")
        name = field(s, "name")
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        rows.append(
            f"<tr><td>{name}</td><td>{field(s, 'meta')}</td>"
            f"<td>{html.escape(str(s.get('hspMax') if s.get('hspMax') is not None else missing))}</td>"
            f"<td>{field(s, 'hspDetail')}</td><td>{designated_html(s)}</td>"
            f"<td>{field(s, 'tuitionText')}</td><td>{field(s, 'statusLabel')}</td>"
            f"<td>{coe_html(s)}</td></tr>"
        )
    rows_html = "\n".join(rows)

    shortlist_items = "\n".join(
        f'<li><a href="{prefix}/programs/{html.escape(str(s.get("id") or ""))}/">'
        f"{field(s, 'name')}</a> — {field(s, 'tuitionText')} · {field(s, 'statusLabel')}</li>"
        if str(s.get("id") or "") in PROGRAM_PAGE_IDS else
        f"<li>{field(s, 'name')} — {field(s, 'tuitionText')} · {field(s, 'statusLabel')}</li>"
        for s in shortlist
    )
    range_note_names = "、".join(field(s, "name") for s in range_schools) if not is_en else \
        ", ".join(field(s, "name") for s in range_schools)

    if is_en:
        head = ("<tr><th>Program</th><th>Type / Location</th><th>Recorded HSP ceiling</th>"
                "<th>Points breakdown</th><th>MOJ-designated</th><th>Tuition</th>"
                "<th>Status</th><th>Student visa (COE)</th></tr>")
        summary = (
            "<table class=\"pro-table\"><thead><tr><th>Recorded ceiling</th><th>Programs</th>"
            "<th>MOJ-designated</th><th>COE confirmed / check</th><th>Currently open</th>"
            "<th>Tuition range</th></tr></thead><tbody>\n"
            f"{summary_rows}\n</tbody></table>"
        )
        range_note = (
            f"<p>Note: {range_note_names} show a points range in their breakdown because how "
            "Immigration counts the degree title is not settled in our data; the table sorts by "
            "the recorded ceiling value, so treat that program's figure as unconfirmed until "
            "verified.</p>" if range_schools else ""
        )
        body = f"""<p>“Which Japanese MBA gives me the most Highly Skilled Professional (HSP) points?” Of the {len(schools)} programs in our database (last updated {html.escape(updated)}), {len(designated)} are MOJ-designated schools and {len(top)} reach the highest recorded ceiling of {top_tier} points. Every count, tier and tuition range below is generated from the database at build time — confirm your own score with the <a href="{prefix}/tools/hsp-calculator/">HSP points calculator</a> and the official ISA points table before relying on it.</p>
<h2>How the school-side points stack</h2>
<p>The ceiling in the table combines three school-side components recorded per program: the degree base (a professional MBA/MOT degree scores higher than a general master's), the bonus for graduating from a Japanese university, and the additional bonus for an MOJ-designated school. That is why two programs with the same degree title can differ: a designated professional-degree program sits at the top tier, while a non-designated one loses the designated-school bonus, and a general master's loses a further step on the degree base. The breakdown column shows exactly how each program's recorded ceiling is composed, so you can see which component is missing rather than guessing from the school's reputation.</p>
<p>School-side points are only part of an HSP application: age, relevant work experience, expected income in Japan and Japanese proficiency are scored on you, not the school, and the income floor and category rules still apply. Points also do not guarantee permanent residence — filings follow the ISA guidelines in force for the application period. Use the <a href="{prefix}/tools/hsp-calculator/">calculator</a> to model your total now vs. after graduation, and check the <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">official ISA points table</a>.</p>
<h2>Tiers at a glance</h2>
{summary}
<p>Read the COE column carefully: a high HSP ceiling does not mean the school sponsors a student-visa COE for overseas applicants. Programs marked “Check with school” are not confirmed sponsors in our data — see the <a href="{prefix}/guides/coe-student-visa/">COE &amp; student visa guide</a> and confirm with the school before paying any fees. Likewise, “currently open” follows each program's recorded status; cross-check deadlines on the <a href="{prefix}/guides/japan-mba-application-timeline/">application timeline</a>.</p>
<h2>All {len(schools)} programs ranked by recorded HSP ceiling</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
{range_note}
<h2>A practical shortlist</h2>
<p>If HSP points are a deciding factor, start from programs that combine the top recorded ceiling ({top_tier}), confirmed COE sponsorship and an open intake, cheapest first:</p>
<ul>
{shortlist_items}
</ul>
<p>Then filter by fit, not points alone: language of instruction (see the <a href="{prefix}/guides/english-mba-japan/">English-taught MBA comparison</a>), whether a written exam applies (see <a href="{prefix}/guides/japan-mba-no-written-exam/">programs without a written exam</a>), total cost (see the <a href="{prefix}/guides/tuition-ranking/">tuition ranking</a>) and curriculum — the <a href="{prefix}/guides/mot-vs-mba-japan/">MOT vs MBA guide</a> helps if you are choosing between degree types, which also affects the degree-base component above. The designated-school list and points rules can change; verify the current list with ISA and each school's official guidelines before applying.</p>
<p><a class="update-link" href="{prefix}/tools/hsp-calculator/">HSP points calculator →</a></p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">Tuition ranking →</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/japan-mba-hsp-points/",
            zh_path="/zh-tw/guides/japan-mba-hsp-points/",
            title=f"Japan MBA HSP Points: {len(top)} Programs at the {top_tier}-Point Ceiling",
            description="Which Japanese MBA/MOT programs give the most Highly Skilled Professional (HSP) points: recorded ceiling, designated-school bonus, COE status and tuition for every program in our database.",
            h1="Japan MBA Programs Ranked by HSP Points",
            subtitle=f"{len(top)} of {len(schools)} programs reach the {top_tier}-point recorded ceiling; {len(designated)} are MOJ-designated schools.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    head = ("<tr><th>學校與專攻</th><th>類型／地點</th><th>收錄 HSP 上限</th>"
            "<th>分數組成</th><th>法務大臣指定校</th><th>學費</th>"
            "<th>申請狀態</th><th>留學簽證（COE）</th></tr>")
    summary = (
        "<table class=\"pro-table\"><thead><tr><th>收錄上限</th><th>課程數</th>"
        "<th>指定校數</th><th>COE 可辦／需確認</th><th>目前開放申請</th>"
        "<th>學費區間</th></tr></thead><tbody>\n"
        f"{summary_rows}\n</tbody></table>"
    )
    range_note = (
        f"<p>註：{range_note_names} 的分數組成呈現為區間，因其學位名稱的入管認列方式在本站資料中尚未定案；"
        "上表以收錄上限值排序，該校分數請視為未確認，申請前務必查證。</p>" if range_schools else ""
    )
    body = f"""<p>「讀哪間日本 MBA，高度人才（HSP）加分最多？」本站收錄 {len(schools)} 個課程（資料基準日 {html.escape(updated)}），其中 {len(designated)} 個為法務大臣指定校、{len(top)} 個達到最高收錄上限 {top_tier} 分。以下所有筆數、分級與學費區間皆於 build 時由資料庫生成；自己的總分請用<a href="{prefix}/tools/hsp-calculator/">HSP 高度人才積分試算器</a>與入管廳官方ポイント計算表確認，不要只看學校側分數。</p>
<h2>學校側分數怎麼疊</h2>
<p>表中上限由三個逐校收錄的學校側項目組成：學位基礎分（専門職学位 MBA／MOT 高於一般修士）、日本大學畢業加分、以及法務大臣指定校的額外加分。因此學位名稱相同的課程分數也可能不同：指定校的専門職課程位居最高級距，非指定校少了指定校加分，一般修士則在學位基礎分再少一階。「分數組成」欄逐校寫明上限如何組成，缺哪一項一目瞭然，不必用學校名氣猜。</p>
<p>學校側分數只是高度専門職申請的一部分：年齡、相關職歷、在日本的預估年收與日語能力是算在你身上，不是學校；年收門檻與類別要件同樣適用。分數達標也不保證永住核准，永住申請須依申請期間適用的入管廳指引判定。請用<a href="{prefix}/tools/hsp-calculator/">試算器</a>對照目前與畢業後的總分，並查<a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_evaluate_index.html" target="_blank" rel="noopener noreferrer">入管廳官方ポイント計算表</a>。</p>
<h2>分級一覽</h2>
{summary}
<p>請特別看 COE 欄：HSP 上限高，不代表學校會為海外申請者代辦留學 COE。標示「需向校方確認（check）」者在本站資料中尚未確認可辦——繳費前請先看<a href="{prefix}/guides/coe-student-visa/">COE 與學生簽證流程指南</a>並向校方確認。「目前開放申請」依各課程收錄狀態計算，截止日請對照<a href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表</a>。</p>
<h2>{len(schools)} 個課程依收錄 HSP 上限排名</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
{range_note}
<h2>實務短名單</h2>
<p>若 HSP 分數是決定因素，先從同時滿足最高收錄上限（{top_tier} 分）、COE 已確認可辦、且目前開放申請的課程看起，依學費由低到高：</p>
<ul>
{shortlist_items}
</ul>
<p>接著用適配度篩選，不要只看分數：授課語言（見<a href="{prefix}/guides/english-mba-japan/">全英語 MBA 比較</a>）、是否需現場筆試（見<a href="{prefix}/guides/japan-mba-no-written-exam/">免現場筆試課程比較</a>）、總費用（見<a href="{prefix}/guides/tuition-ranking/">學費排行</a>）與課程內容——若在學位類型間猶豫，<a href="{prefix}/guides/mot-vs-mba-japan/">MOT vs MBA 怎麼選</a>可協助判斷，該選擇也會影響上表的學位基礎分。指定校名單與積分規則可能調整，出願前請以入管廳現行名單與各校官方募集要項為準。</p>
<p><a class="update-link" href="{prefix}/tools/hsp-calculator/">HSP 高度人才積分試算器 →</a></p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">學費排行 →</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/japan-mba-hsp-points/",
        zh_path="/zh-tw/guides/japan-mba-hsp-points/",
        title=f"日本 MBA 高度人才加分校總整理：{len(top)} 校達 {top_tier} 分上限",
        description="日本 MBA／MOT 哪間高度人才（HSP）加分最多：逐校收錄上限、法務大臣指定校加分、COE 狀態與學費一表排名，數字由資料庫生成。",
        h1="日本 MBA 高度人才（HSP）加分校總整理",
        subtitle=f"{len(schools)} 個課程中 {len(top)} 個達 {top_tier} 分收錄上限，{len(designated)} 個為法務大臣指定校。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


def build_tokyo_mba_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """東京圈 MBA／MOT 比較（/guides/tokyo-mba-japan/，內容第七篇）。

    分類口徑透明化：meta 欄位「｜」前段（類型・地點）含「東京」者為東京、
    含「神奈川」者為神奈川（橫濱・日吉），兩者合稱東京圈；其餘為非東京圈。
    筆數、學費中位數／區間、授課語言、COE、筆試與開放狀態統計全由
    schools.json 於 build 時生成，不硬編碼、不捏造。
    """
    is_en = lang == "en"
    prefix = "" if is_en else "/zh-tw"
    schools = [s for s in schools_doc.get("schools", []) if isinstance(s, dict)]

    def location(s: dict[str, Any]) -> str:
        return str(s.get("meta") or "").split("｜")[0]

    tokyo = [s for s in schools if "東京" in location(s)]
    kanagawa = [s for s in schools if "神奈川" in location(s)]
    metro = tokyo + kanagawa
    rest = [s for s in schools if s not in metro]
    nat_pub = [s for s in metro if str(s.get("meta") or "").startswith(("國立", "公立"))]
    private = [s for s in metro if str(s.get("meta") or "").startswith("私立")]
    missing = "Being compiled" if is_en else "資料整理中"

    def field(s: dict[str, Any], key: str) -> str:
        v = (s.get("en") or {}).get(key) or s.get(key) if is_en else s.get(key)
        return html.escape(str(v)) if v else missing

    def fmt_total(n: float) -> str:
        if is_en:
            return "¥" + f"{n / 100:.3f}".rstrip("0").rstrip(".") + "M"
        return f"¥{n:g} 萬"

    def stats(group: list[dict[str, Any]]) -> dict[str, Any]:
        nums = sorted(float(s["tuitionNum"]) for s in group
                      if isinstance(s.get("tuitionNum"), (int, float)) and s["tuitionNum"] > 0)
        median = (nums[len(nums) // 2] if len(nums) % 2
                  else (nums[len(nums) // 2 - 1] + nums[len(nums) // 2]) / 2) if nums else None
        return {
            "count": len(group),
            "median": fmt_total(median) if median else missing,
            "range": f"{fmt_total(nums[0])}–{fmt_total(nums[-1])}" if nums else missing,
            "nat_pub": sum(1 for s in group
                           if str(s.get("meta") or "").startswith(("國立", "公立"))),
            "private": sum(1 for s in group if str(s.get("meta") or "").startswith("私立")),
            "japanese": sum(1 for s in group if s.get("lang") == "日語"),
            "english": sum(1 for s in group if s.get("lang") == "全英語"),
            "coe_confirmed": sum(1 for s in group if s.get("coe") == "confirmed"),
            "no_exam": sum(1 for s in group if s.get("exam") == "no"),
            "open": sum(1 for s in group if str(s.get("status") or "").startswith("open")),
        }

    ms, rs = stats(metro), stats(rest)
    ns, ps = stats(nat_pub), stats(private)

    rows = []
    for s in sorted(metro, key=lambda x: (x.get("tuitionNum") or 10**9, str(x.get("id") or ""))):
        sid = str(s.get("id") or "")
        name = field(s, "name")
        if sid in PROGRAM_PAGE_IDS:
            name = f'<a href="{prefix}/programs/{html.escape(sid)}/">{name}</a>'
        dates = [d for d in (s.get("deadlineDates") or []) if isinstance(d, str) and len(d) == 10]
        dates_html = "<br>".join(html.escape(format_deadline_date(s, d, is_en)) for d in dates) if dates else missing
        coe_html = (("Confirmed" if s.get("coe") == "confirmed" else "Check with school") if is_en
                    else ("可辦（confirmed）" if s.get("coe") == "confirmed" else "需向校方確認"))
        exam = str(s.get("exam") or "")
        if is_en:
            exam_html = {"no": "No", "yes": "Yes"}.get(exam, "Check guidelines")
        else:
            exam_html = {"no": "免", "yes": "需"}.get(exam, "請查要項")
        rows.append(
            f"<tr><td>{name}</td><td>{field(s, 'meta')}</td><td>{field(s, 'tuitionText')}</td>"
            f"<td>{dates_html}</td><td>{coe_html}</td><td>{exam_html}</td>"
            f"<td>{field(s, 'focus')}</td></tr>"
        )
    rows_html = "\n".join(rows)

    if is_en:
        head = ("<tr><th>Program</th><th>Type / Location</th><th>Tuition</th><th>Deadlines</th>"
                "<th>Student visa (COE)</th><th>Written exam</th><th>Focus</th></tr>")
        summary = (
            "<table class=\"pro-table\"><thead><tr><th></th><th>Greater Tokyo</th>"
            "<th>Rest of database</th></tr></thead><tbody>"
            f"<tr><td>Programs listed</td><td>{ms['count']}</td><td>{rs['count']}</td></tr>"
            f"<tr><td>National/public / private</td><td>{ms['nat_pub']} / {ms['private']}</td>"
            f"<td>{rs['nat_pub']} / {rs['private']}</td></tr>"
            f"<tr><td>Median recorded total tuition</td><td>{ms['median']}</td><td>{rs['median']}</td></tr>"
            f"<tr><td>Tuition range</td><td>{ms['range']}</td><td>{rs['range']}</td></tr>"
            f"<tr><td>Japanese-taught / English-taught</td><td>{ms['japanese']} / {ms['english']}</td>"
            f"<td>{rs['japanese']} / {rs['english']}</td></tr>"
            f"<tr><td>COE sponsorship confirmed</td><td>{ms['coe_confirmed']} of {ms['count']}</td>"
            f"<td>{rs['coe_confirmed']} of {rs['count']}</td></tr>"
            f"<tr><td>No on-site written exam</td><td>{ms['no_exam']} of {ms['count']}</td>"
            f"<td>{rs['no_exam']} of {rs['count']}</td></tr>"
            f"<tr><td>Currently open (spring/fall intake)</td><td>{ms['open']}</td><td>{rs['open']}</td></tr>"
            "</tbody></table>"
        )
        body = f"""<p>“Which MBA in Tokyo?” is the most common starting point we hear — so here is every Greater Tokyo program in our database in one table. Of the {len(schools)} programs listed (data as of {html.escape(updated)}), {len(tokyo)} are recorded in Tokyo and {len(kanagawa)} in Kanagawa (Yokohama / Hiyoshi), {ms['count']} in total. Every number below is generated from the database at build time; confirm details against each school's official guidelines before applying.</p>
<h2>Greater Tokyo vs the rest, in numbers</h2>
{summary}
<p>Three patterns matter for shortlisting. First, budget splits by sector, not by postcode: within Greater Tokyo the {ns['count']} national/public programs record a median total of {ns['median']} ({ns['range']}), while the {ps['count']} private programs record {ps['median']} ({ps['range']}) — compare the full <a href="{prefix}/guides/tuition-ranking/">tuition ranking</a> before assuming Tokyo means expensive. Second, visa sponsorship needs checking here more than elsewhere: only {ms['coe_confirmed']} of {ms['count']} Greater Tokyo programs are confirmed COE sponsors, so read the <a href="{prefix}/guides/coe-student-visa/">COE &amp; student visa guide</a> and confirm with the school before paying any fees. Third, language and exam format still filter hard: {ms['english']} of the {ms['count']} are English-taught (see the <a href="{prefix}/guides/english-mba-japan/">English-taught MBA comparison</a>) and {ms['no_exam']} need no on-site written exam (see <a href="{prefix}/guides/japan-mba-no-written-exam/">programs without a written exam</a>).</p>
<h2>All {ms['count']} Greater Tokyo programs, by recorded tuition</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>How to shortlist</h2>
<p>Filter in this order. (1) Sector and budget: national/public vs private is the single biggest tuition divide in the table above. (2) Language: Japanese-taught programs dominate the list, so be honest about your Japanese level before falling for a curriculum. (3) COE and exam format: a program you cannot get a student visa for, or cannot sit the exam for, is not really an option — cross-check both columns, then the <a href="{prefix}/guides/japan-mba-application-timeline/">application timeline</a> for deadlines. (4) Focus: general MBA vs MOT-leaning curricula differ more than campus location does; if that is your fork, read <a href="{prefix}/guides/mot-vs-mba-japan/">MOT vs MBA in Japan</a>. Finally, open the individual program pages linked above for curriculum, faculty and exam details — location should be the last filter, not the first.</p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">Tuition ranking →</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">Full application timeline →</a></p>
<p><a class="update-link" href="{prefix}/manage/">Subscribe to free deadline alerts →</a></p>
"""
        return render_article_shell(
            lang="en", en_path="/guides/tokyo-mba-japan/",
            zh_path="/zh-tw/guides/tokyo-mba-japan/",
            title=f"MBA in Tokyo: {ms['count']} Greater Tokyo Programs Compared (Tuition, COE, Exams)",
            description="Every Greater Tokyo MBA/MOT program in our database compared: national/public vs private tuition, language, COE sponsorship, written exams and deadlines.",
            h1="MBA in Tokyo — Greater Tokyo Programs Compared",
            subtitle=f"{len(tokyo)} programs in Tokyo + {len(kanagawa)} in Kanagawa: tuition, language, COE and exam format in one table.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    head = ("<tr><th>學校與專攻</th><th>類型／地點</th><th>學費</th><th>出願截止</th>"
            "<th>留學簽證（COE）</th><th>現場筆試</th><th>特色</th></tr>")
    summary = (
        "<table class=\"pro-table\"><thead><tr><th></th><th>東京圈</th>"
        "<th>非東京圈（其餘收錄）</th></tr></thead><tbody>"
        f"<tr><td>收錄課程數</td><td>{ms['count']}</td><td>{rs['count']}</td></tr>"
        f"<tr><td>國公立／私立</td><td>{ms['nat_pub']}／{ms['private']}</td>"
        f"<td>{rs['nat_pub']}／{rs['private']}</td></tr>"
        f"<tr><td>收錄總學費中位數</td><td>{ms['median']}</td><td>{rs['median']}</td></tr>"
        f"<tr><td>學費區間</td><td>{ms['range']}</td><td>{rs['range']}</td></tr>"
        f"<tr><td>日語授課／全英語授課</td><td>{ms['japanese']}／{ms['english']}</td>"
        f"<td>{rs['japanese']}／{rs['english']}</td></tr>"
        f"<tr><td>COE 代辦已確認</td><td>{ms['coe_confirmed']}／{ms['count']}</td>"
        f"<td>{rs['coe_confirmed']}／{rs['count']}</td></tr>"
        f"<tr><td>免現場筆試</td><td>{ms['no_exam']}／{ms['count']}</td>"
        f"<td>{rs['no_exam']}／{rs['count']}</td></tr>"
        f"<tr><td>目前開放申請（春／秋入學）</td><td>{ms['open']}</td><td>{rs['open']}</td></tr>"
        "</tbody></table>"
    )
    body = f"""<p>「東京有哪些 MBA 可以讀？」是最常見的起點——這篇把本站收錄的東京圈課程全部放在同一張表。本站收錄 {len(schools)} 個課程（資料基準日 {html.escape(updated)}），其中地點記錄為東京者 {len(tokyo)} 個、神奈川（橫濱・日吉）{len(kanagawa)} 個，東京圈合計 {ms['count']} 個。以下所有數字皆於 build 時由資料庫生成；正式出願前請以各校官方募集要項為準。</p>
<h2>東京圈 vs 非東京圈：數字先說話</h2>
{summary}
<p>三個模式最影響短名單。第一，預算分水嶺是國公立／私立，不是地點：東京圈內 {ns['count']} 個國公立課程收錄總學費中位數 {ns['median']}（{ns['range']}），{ps['count']} 個私立課程則為 {ps['median']}（{ps['range']}）——先看完整<a href="{prefix}/guides/tuition-ranking/">學費排行</a>，不要先入為主覺得東京一定貴。第二，簽證代辦在東京圈更需要逐校確認：{ms['count']} 個課程中僅 {ms['coe_confirmed']} 個已確認可辦 COE，繳費前請先看<a href="{prefix}/guides/coe-student-visa/">COE 與學生簽證流程指南</a>並向校方確認。第三，語言與選考方式仍是硬篩選：{ms['count']} 個中全英語授課 {ms['english']} 個（見<a href="{prefix}/guides/english-mba-japan/">全英語 MBA 比較</a>）、免現場筆試 {ms['no_exam']} 個（見<a href="{prefix}/guides/japan-mba-no-written-exam/">免現場筆試課程比較</a>）。</p>
<h2>東京圈 {ms['count']} 個課程一覽（依收錄學費排序）</h2>
<table class="pro-table"><thead>{head}</thead><tbody>
{rows_html}
</tbody></table>
<h2>怎麼縮小短名單</h2>
<p>建議依序篩選。（1）國公立／私立與預算：這是上表最大的學費分水嶺。（2）授課語言：清單以日語授課為主，先誠實評估自己的日語程度，再談課程吸引力。（3）COE 與選考方式：辦不了留學簽證、或無法應試的課程就不是選項——對照上表兩欄，再用<a href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表</a>確認截止日。（4）課程方向：綜合 MBA 與 MOT 導向的差別比校區地點更大；若卡在這個分岔，先讀<a href="{prefix}/guides/mot-vs-mba-japan/">MOT vs MBA 怎麼選</a>。最後點開上表連結的各校專頁看課程、師資與選考細節——地點應該是最後一個篩選條件，不是第一個。</p>
<p><a class="update-link" href="{prefix}/guides/tuition-ranking/">學費排行 →</a></p>
<p><a class="update-link" href="{prefix}/guides/japan-mba-application-timeline/">申請時程總表 →</a></p>
<p><a class="update-link" href="{prefix}/manage/">訂閱免費截止提醒 →</a></p>
"""
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/tokyo-mba-japan/",
        zh_path="/zh-tw/guides/tokyo-mba-japan/",
        title=f"東京 MBA 怎麼選：東京圈 {ms['count']} 個課程學費・COE・筆試比較",
        description="本站收錄的東京圈 MBA／MOT 課程一表比較：國公立與私立學費中位數、授課語言、COE 代辦、現場筆試與出願截止，數字由資料庫生成。",
        h1="東京 MBA 怎麼選：東京圈課程比較",
        subtitle=f"東京 {len(tokyo)} 個＋神奈川 {len(kanagawa)} 個課程：學費、語言、COE 與選考方式一次看完。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )


# ---------------------------------------------------------------------------
# Issue #100：範例圖文介紹頁（/guides/example-journey/）
# 八個人物分頁：範例履歷 → 選三校 → 評估分析結果。
# 人物履歷／研究主題示範／定性契合度與缺口文案為靜態示範（虛構人物）；
# 學校學費／截止日／COE／狀態／代表課程原名／教授與論文／書類件數
# 全由四份 JSON 於 build 時注入，不硬編碼數字，避免與主站漂移。
# ---------------------------------------------------------------------------

_EXAMPLE_PERSONAS: list[dict[str, Any]] = [
    {
        "key": "a",
        "tab": {"zh": "A 工程師轉 PM", "en": "A · Engineer to PM"},
        "title": {"zh": "人物 A：半導體設備工程師，想轉 PM／事業開發",
                  "en": "Persona A: Semiconductor equipment engineer aiming for PM / business development"},
        "resume": {
            "zh": [("背景", "32 歲，台灣半導體設備業製程／設備工程師 7 年，帶過跨國裝機與良率改善專案"),
                   ("技能", "Python 數據分析、專案管理、供應商協調、技術文件撰寫"),
                   ("代表成就", "主導產線設備升級，良率提升；跨部門專案準時交付；培訓新人工程師"),
                   ("語言", "英文 TOEIC 850、日文 N2 學習中"),
                   ("申請動機", "從技術執行走向產品與事業決策，理解技術如何變成生意")],
            "en": [("Background", "32, process/equipment engineer in Taiwan's semiconductor equipment industry for 7 years; led cross-border installation and yield-improvement projects"),
                   ("Skills", "Python data analysis, project management, supplier coordination, technical writing"),
                   ("Highlights", "Led a production-line equipment upgrade that lifted yield; delivered cross-functional projects on time; mentored junior engineers"),
                   ("Languages", "English TOEIC 850; Japanese JLPT N2 in progress"),
                   ("Motivation", "Move from technical execution to product and business decisions — how technology becomes a business")],
        },
        "schools": [
            {"id": "tus-mot",
             "why": {"zh": "私立 MOT，直接承接設備工程背景：科技與經營融合、創新事業創出。",
                     "en": "Private MOT that builds directly on an equipment-engineering background: technology–business integration and corporate venturing."},
             "topics": {"zh": ["設備廠商的服務化轉型：從賣機台到賣稼動率保證",
                               "半導體供應鏈的技術路線圖與事業開發決策"],
                        "en": ["Servitization at equipment makers: from selling machines to selling uptime",
                               "Technology roadmaps and business-development decisions in the semiconductor supply chain"]},
             "fit": {"zh": "履歷的專案管理與良率改善經驗，對應 MOT 的技術經營與研發管理課程；教授群的實務背景與他的產業現場距離最近。",
                     "en": "Project management and yield-improvement experience maps onto MOT courses in technology management and R&D management; the practitioner-heavy faculty is closest to his industry floor."},
             "gaps": {"zh": "日文 N2 需再強化到能應付日語授課與面試；研究計畫書要把技術經驗轉成經營課題。",
                      "en": "Japanese needs to go beyond N2 for Japanese-taught classes and interviews; the research plan must reframe technical experience as a management question."}},
            {"id": "kyushu-qbs",
             "why": {"zh": "國立低學費＋亞洲商業視角，預算友善的對照組；海外線上口試對在職申請者友善。",
                     "en": "National-university tuition with an Asia-business lens — the budget-friendly contrast; online interviews from overseas suit working applicants."},
             "topics": {"zh": ["台灣半導體供應鏈企業的亞洲布局與組織變革",
                               "製造業 DX 導入的現場阻力與變革管理"],
                        "en": ["Asia expansion and organizational change at Taiwanese semiconductor supply-chain firms",
                               "Shop-floor resistance and change management in manufacturing DX adoption"]},
             "fit": {"zh": "亞洲商業與企業變革方向接得住他跨國專案經驗；國立學費讓自費留學的財務壓力最低。",
                     "en": "Asia business and corporate-transformation themes connect with his cross-border project experience; national tuition keeps self-funding pressure lowest."},
             "gaps": {"zh": "日語授課，N1 程度是實質門檻；福岡生活圈與東京就業市場的距離要先想清楚。",
                      "en": "Japanese-taught, so near-N1 ability is the real bar; weigh Fukuoka life against distance from Tokyo's job market."}},
            {"id": "doshisha-gmba",
             "why": {"zh": "全英語選項：英文已達標、日文還在路上時，不必等 N1 就能先出發。",
                     "en": "The English-taught option: with English ready and Japanese still in progress, no need to wait for N1 to start."},
             "topics": {"zh": ["全球半導體設備市場的永續經營與公司治理",
                               "跨國專案團隊的領導與組織行為"],
                        "en": ["Sustainability and governance in the global semiconductor equipment market",
                               "Leadership and organizational behavior in cross-border project teams"]},
             "fit": {"zh": "全英語環境放大他的英文優勢，全球經營課程補上 PM 需要的商業全貌；京都生活成本低於東京。",
                     "en": "The English-taught setting plays to his English strength, and global-management courses fill the business picture a PM needs; Kyoto living costs beat Tokyo."},
             "gaps": {"zh": "畢業後想在日本就業，日文仍要補；GMAT／英文書類與推薦信需提早準備。",
                      "en": "Japanese still matters for post-graduation jobs in Japan; GMAT, English documents and recommendations need early preparation."}},
        ],
    },
    {
        "key": "b",
        "tab": {"zh": "B 金融業國際化", "en": "B · Finance, going global"},
        "title": {"zh": "人物 B：銀行企金 RM，比較全英語與日語名校兩條路",
                  "en": "Persona B: Corporate banking RM weighing English-taught vs Japanese-taught routes"},
        "resume": {
            "zh": [("背景", "28 歲，銀行企業金融 RM 5 年，服務中大型企業客戶授信與財務規劃"),
                   ("技能", "財務分析、授信評估、客戶關係管理、產業研究"),
                   ("代表成就", "維護企業客戶組合、主導聯貸案件協調、開發新戶"),
                   ("語言", "英文流利、日文 N3 學習中"),
                   ("申請動機", "進跨國企業或外商金融，補上經營全貌與國際視野")],
            "en": [("Background", "28, corporate banking relationship manager for 5 years; credit and financial planning for mid-to-large corporate clients"),
                   ("Skills", "Financial analysis, credit assessment, client relationship management, industry research"),
                   ("Highlights", "Managed a corporate client portfolio; coordinated syndicated-loan cases; developed new accounts"),
                   ("Languages", "Fluent English; Japanese JLPT N3 in progress"),
                   ("Motivation", "Move into a multinational or foreign financial firm with a full management picture and global perspective")],
        },
        "schools": [
            {"id": "doshisha-gmba",
             "why": {"zh": "全英語路線：英文流利是最大資產，先用英文讀完 MBA，日文邊讀邊補。",
                     "en": "The English-taught route: fluent English is her biggest asset — finish the MBA in English while building Japanese alongside."},
             "topics": {"zh": ["ESG 與永續金融在亞洲企業融資中的角色",
                               "跨國企業的公司治理與利害關係人管理"],
                        "en": ["ESG and sustainable finance in Asian corporate lending",
                               "Corporate governance and stakeholder management in multinationals"]},
             "fit": {"zh": "永續與全球經營方向接得住企金實務；全英語授課讓她能立刻把 RM 經驗帶進課堂討論。",
                     "en": "Sustainability and global-management themes connect with corporate-banking practice; English-taught classes let her bring RM experience into discussion immediately."},
             "gaps": {"zh": "GMAT 與英文研究計畫書是主戰場；想留日本金融業，日文要同步衝刺。",
                      "en": "GMAT and the English research plan are the main battlefield; Japanese must advance in parallel for Japan finance jobs."}},
            {"id": "keio-kbs",
             "why": {"zh": "日語名校路線：個案教學法＋全日制綜合管理，品牌與校友網絡最強。",
                     "en": "The Japanese-taught prestige route: case-method, full-time general management, strongest brand and alumni network."},
             "topics": {"zh": ["日本企業的資本政策與股東價值創造",
                               "金融機構的數位轉型與組織變革個案"],
                        "en": ["Capital policy and shareholder value creation at Japanese firms",
                               "Digital transformation and organizational change cases in financial institutions"]},
             "fit": {"zh": "個案討論能放大她的產業判斷力；全日制投入換取最完整的轉職跳板。",
                     "en": "Case discussions amplify her industry judgment; full-time immersion buys the most complete career-switch springboard."},
             "gaps": {"zh": "日語授課＋現場筆試，N3 到能應試的距離最大；學費三校最高，需財務規劃。",
                      "en": "Japanese-taught with an on-site written exam — the longest road from N3; highest tuition of the three, so financing needs planning."}},
            {"id": "chuo-cbs",
             "why": {"zh": "財務・會計專長對口：把 RM 的財務底子深化成專業定位。",
                     "en": "Finance and accounting depth: turn an RM's financial base into a specialist positioning."},
             "topics": {"zh": ["企業價值評估與融資決策的實務整合",
                               "經營法務視角下的授信風險管理"],
                        "en": ["Integrating corporate valuation with financing decisions in practice",
                               "Credit risk management through a business-law lens"]},
             "fit": {"zh": "戰略、財務金融、經營法務的課程組合，與企金工作內容高度重疊，學以致用最直接。",
                     "en": "The strategy, finance and business-law course mix overlaps most directly with corporate-banking work — the most immediately applicable option."},
             "gaps": {"zh": "COE 代辦狀態需向校方確認（見下方徽章）；日語授課同樣需要語言衝刺。",
                      "en": "COE sponsorship needs confirmation with the school (see badge below); Japanese-taught classes likewise require a language sprint."}},
        ],
    },
    {
        "key": "c",
        "tab": {"zh": "C 服務業創業接班", "en": "C · Hospitality founder / successor"},
        "title": {"zh": "人物 C：家族旅館二代＋民宿創業者，邊工作邊讀",
                  "en": "Persona C: Family inn successor and guesthouse founder, studying while working"},
        "resume": {
            "zh": [("背景", "35 歲，家族溫泉旅館二代，自己創辦民宿品牌，負責營運與行銷"),
                   ("技能", "服務營運、品牌行銷、人員管理、地方合作夥伴開發"),
                   ("代表成就", "民宿品牌從零做到穩定住房率；與地方農家、餐廳合作推出體驗行程"),
                   ("語言", "日文 N2、英文可溝通"),
                   ("申請動機", "把經驗變成可複製的經營方法，帶動家業與地方觀光升級")],
            "en": [("Background", "35, second-generation family hot-spring inn operator who also founded her own guesthouse brand; runs operations and marketing"),
                   ("Skills", "Service operations, brand marketing, people management, local partnership development"),
                   ("Highlights", "Built a guesthouse brand from zero to stable occupancy; co-created experience tours with local farms and restaurants"),
                   ("Languages", "Japanese JLPT N2; conversational English"),
                   ("Motivation", "Turn experience into a replicable management method and upgrade both the family business and local tourism")],
        },
        "schools": [
            {"id": "otaru-obs",
             "why": {"zh": "創業專攻對口：新事業創出與中小企業經營，正是接班者的課題。",
                     "en": "Entrepreneurship focus: new-business creation and SME management are exactly a successor's agenda."},
             "topics": {"zh": ["家族企業接班與組織革新：旅館業的案例研究",
                               "地方觀光事業的社會企業模式"],
                        "en": ["Family-business succession and organizational renewal: an inn-industry case study",
                               "Social-enterprise models for local tourism businesses"]},
             "fit": {"zh": "創業與中小企業經營的教授群，與她的現場課題距離最近；國立學費負擔低。",
                     "en": "Faculty in entrepreneurship and SME management sit closest to her on-the-ground questions; national tuition keeps the burden low."},
             "gaps": {"zh": "COE 代辦狀態需向校方確認（見下方徽章）；北海道與家業據點的往返安排要先規劃。",
                      "en": "COE sponsorship needs confirmation with the school (see badge below); travel between Hokkaido and the family business needs planning."}},
            {"id": "kagawa-gsm",
             "why": {"zh": "地域管理專攻＋平日夜間週六上課，邊工作邊讀的設計最明確。",
                     "en": "Regional management with weekday-evening and Saturday classes — the clearest study-while-working design."},
             "topics": {"zh": ["地域公共振興與觀光事業的公私協力",
                               "地方中小企業的品牌與通路策略"],
                        "en": ["Public–private collaboration in regional revitalization and tourism",
                               "Brand and channel strategy for local SMEs"]},
             "fit": {"zh": "地域振興視角直接對應她與地方夥伴的合作經驗；夜間週六制不中斷家業營運。",
                     "en": "The regional-revitalization lens maps directly onto her local-partnership experience; evening/Saturday format keeps the family business running."},
             "gaps": {"zh": "現場筆試需準備；研究計畫書要把地方實務寫成可驗證的課題。",
                      "en": "An on-site written exam to prepare for; the research plan must turn local practice into a testable question."}},
            {"id": "rikkyo-mba",
             "why": {"zh": "商業設計視角：把服務體驗當產品設計，東京據點方便通勤與人脈。",
                     "en": "Business-design lens: treat the service experience as product design, with a Tokyo base for commuting and networks."},
             "topics": {"zh": ["旅館服務體驗的商業設計與顧客旅程重構",
                               "組織策略視角下的家業品牌再造"],
                        "en": ["Business design of inn service experiences and customer-journey redesign",
                               "Rebuilding a family-business brand through organizational strategy"]},
             "fit": {"zh": "商業設計與組織策略課程，能把她的民宿品牌經驗系統化；免現場筆試降低在職準備負擔。",
                     "en": "Business-design and organizational-strategy courses systematize her guesthouse-brand experience; no on-site written exam lightens working-applicant prep."},
             "gaps": {"zh": "COE 代辦狀態需向校方確認（見下方徽章）；私立學費高於國立兩校，需預算取捨。",
                      "en": "COE sponsorship needs confirmation with the school (see badge below); private tuition exceeds the two national options, so budget trade-offs apply."}},
        ],
    },
    {
        "key": "d",
        "tab": {"zh": "D 軟體 PM 做 AI 事業", "en": "D · Software PM, AI business"},
        "title": {"zh": "人物 D：軟體產品經理，想在日本做 AI 產品與事業開發",
                  "en": "Persona D: Software product manager aiming for AI product and business development in Japan"},
        "resume": {
            "zh": [("背景", "30 歲，軟體公司產品經理 6 年，主導 B2B SaaS 與 AI 功能從 0 到 1"),
                   ("技能", "產品策略、數據分析、跨國團隊協作、客戶訪談與定價"),
                   ("代表成就", "AI 功能上線帶動付費轉換；建立產品指標儀表板；主導海外市場試點"),
                   ("語言", "英文流利、日文 N4 學習中"),
                   ("申請動機", "補上經營與財務全貌，轉向 AI 事業開發與跨國產品領導")],
            "en": [("Background", "30, software product manager for 6 years; led B2B SaaS and AI features from zero to one"),
                   ("Skills", "Product strategy, data analysis, cross-border team collaboration, customer discovery and pricing"),
                   ("Highlights", "Launched AI features that lifted paid conversion; built product metrics dashboards; led an overseas market pilot"),
                   ("Languages", "Fluent English; Japanese JLPT N4 in progress"),
                   ("Motivation", "Add a full management and finance picture and move into AI business development and cross-border product leadership")],
        },
        "schools": [
            {"id": "hitotsubashi-ics",
             "why": {"zh": "國立全英語＋東京據點：全球經營視角與學費負擔的平衡點。",
                     "en": "National university, English-taught, in Tokyo: a balance of global-management perspective and tuition burden."},
             "topics": {"zh": ["AI 產品的跨國市場進入與定價策略",
                               "平台型事業的生態系經營與合作夥伴策略"],
                        "en": ["Cross-border market entry and pricing strategy for AI products",
                               "Ecosystem management and partner strategy for platform businesses"]},
             "fit": {"zh": "全英語環境直接放大英文與產品經驗，全球經營課程補上事業開發需要的策略與財務。",
                     "en": "The English-taught setting plays directly to her English and product experience; global-management courses add the strategy and finance business development needs."},
             "gaps": {"zh": "研究計畫書要把產品經驗寫成經營課題；想留日本科技業，日文要同步累積。",
                      "en": "The research plan must reframe product experience as a management question; Japanese needs parallel investment for Japan tech roles."}},
            {"id": "globis-english",
             "why": {"zh": "全英語 1 年全日制：離職時間最短，實務導向課程貼近創業與事業開發現場。",
                     "en": "One-year full-time English-taught program: shortest time out of work, practice-oriented courses close to venturing and business development."},
             "topics": {"zh": ["AI 新創的事業模式驗證與募資敘事",
                               "企業導入 AI 的組織變革與人才策略"],
                        "en": ["Business-model validation and fundraising narratives for AI startups",
                               "Organizational change and talent strategy for enterprise AI adoption"]},
             "fit": {"zh": "案例與實務課程能直接對照她的產品現場，同儕的產業多樣性有助跨界事業機會。",
                     "en": "Case and practitioner courses map directly onto her product floor; peer industry diversity helps cross-sector business opportunities."},
             "gaps": {"zh": "1 年制節奏緊湊，申請書類與英文面試要提早準備；學費需與國立選項對照取捨。",
                      "en": "The one-year pace is intense, so documents and English interviews need early preparation; tuition needs weighing against the national option."}},
            {"id": "waseda-imba",
             "why": {"zh": "全英語 2 年制＋綜合大學資源：時間換深度，校友與跨領域連結最廣。",
                     "en": "Two-year English-taught program with full-university resources: depth over speed, with the broadest alumni and cross-field connections."},
             "topics": {"zh": ["生成式 AI 時代的產品組織與治理",
                               "日本企業數位轉型的事業開發機會"],
                        "en": ["Product organization and governance in the generative-AI era",
                               "Business-development opportunities in Japanese firms' digital transformation"]},
             "fit": {"zh": "兩年時間能把經營基礎打深，也留出在日本實習與累積人脈的空間。",
                     "en": "Two years deepens management foundations and leaves room for internships and network-building in Japan."},
             "gaps": {"zh": "修業期間較長，機會成本與生活費要先算清楚；英文書類與推薦信需提早佈局。",
                      "en": "The longer program means opportunity cost and living expenses need clear math first; English documents and recommendations need early planning."}},
        ],
    },
{'key': 'e', 'tab': {'zh': 'E 42歲醫療營運', 'en': 'E · Healthcare ops, 42'}, 'title': {'zh': '人物 E：42 歲醫療營運經理，想做數位健康事業', 'en': 'Persona E: Healthcare operations manager, 42, aiming for digital health ventures'}, 'resume': {'zh': [('背景', '42 歲，醫院營運與品質改善經理 15 年，帶 20 人團隊'), ('技能', '醫療流程、數據治理、跨部門專案、服務設計'), ('代表成就', '導入遠距照護流程、縮短候診與行政作業時間'), ('語言', '英文可工作、日文 N3 學習中'), ('申請動機', '從營運管理走向數位健康產品與跨國事業開發')], 'en': [('Background', '42, hospital operations and quality-improvement manager for 15 years, leading a team of 20'), ('Skills', 'Healthcare processes, data governance, cross-functional projects, service design'), ('Highlights', 'Launched telehealth workflows and cut waiting and administrative time'), ('Languages', 'Working English; Japanese JLPT N3 in progress'), ('Motivation', 'Move from operations into digital-health products and cross-border business development')]}, 'schools': [{'id': 'apu-mba', 'why': {'zh': '全英語與國際學生環境，適合醫療服務國際化。', 'en': 'English-taught and international, suited to globalizing healthcare services.'}, 'topics': {'zh': ['高齡社會的數位健康服務模式', '醫院營運數據治理與價值醫療'], 'en': ['Digital-health service models for aging societies', 'Hospital data governance and value-based care']}, 'fit': {'zh': '營運與品質經驗可直接對照服務管理與創新課程。', 'en': 'Operations and quality experience maps onto service-management and innovation courses.'}, 'gaps': {'zh': '英文書類與研究計畫需提早準備，留日就業仍需日文。', 'en': 'English documents and research plan need early work; Japanese still matters for Japan roles.'}}, {'id': 'hosei-im', 'why': {'zh': '創新管理視角承接數位健康新事業。', 'en': 'Innovation management for new digital-health ventures.'}, 'topics': {'zh': ['醫療新創的事業模式驗證', '組織導入 AI 的治理與變革'], 'en': ['Business-model validation for health startups', 'Governance and change in organizational AI adoption']}, 'fit': {'zh': '專案與跨部門協作經驗契合創新管理。', 'en': 'Project and cross-functional experience fits innovation management.'}, 'gaps': {'zh': '確認授課語言、COE 與在職安排。', 'en': 'Confirm teaching language, COE and work-study arrangements.'}}, {'id': 'ritsumeikan-rbs', 'why': {'zh': '綜合經營基礎補齊財務與策略。', 'en': 'General management foundations in finance and strategy.'}, 'topics': {'zh': ['醫療服務品牌與顧客體驗', '健康產業的策略聯盟'], 'en': ['Healthcare service branding and customer experience', 'Strategic alliances in the health industry']}, 'fit': {'zh': '15 年管理經驗能深化課堂討論。', 'en': 'Fifteen years of management deepens class discussion.'}, 'gaps': {'zh': '日語授課門檻與離職機會成本需評估。', 'en': 'Assess Japanese-taught requirements and opportunity cost.'}}]},
{'key': 'f', 'tab': {'zh': 'F 45歲供應鏈主管', 'en': 'F · Supply chain, 45'}, 'title': {'zh': '人物 F：45 歲供應鏈主管，想升級全球營運與事業領導', 'en': 'Persona F: Supply-chain executive, 45, upgrading to global operations leadership'}, 'resume': {'zh': [('背景', '45 歲，電子製造供應鏈主管 18 年，管理跨國採購與物流'), ('技能', 'S&OP、供應商策略、風險管理、ERP 導入'), ('代表成就', '建立多來源採購與庫存預警機制'), ('語言', '英文流利、日文 N2'), ('申請動機', '從功能主管走向事業部經營與全球布局決策')], 'en': [('Background', '45, electronics supply-chain executive for 18 years across global sourcing and logistics'), ('Skills', 'S&OP, supplier strategy, risk management, ERP implementation'), ('Highlights', 'Built multi-sourcing and inventory early-warning systems'), ('Languages', 'Fluent English; Japanese JLPT N2'), ('Motivation', 'Move from functional leadership to business-unit and global-footprint decisions')]}, 'schools': [{'id': 'isct-mot', 'why': {'zh': '技術經營與創新，承接製造與供應鏈現場。', 'en': 'Technology management and innovation for manufacturing and supply chains.'}, 'topics': {'zh': ['供應鏈韌性與技術投資決策', '智慧工廠的組織變革'], 'en': ['Supply-chain resilience and technology investment', 'Organizational change in smart factories']}, 'fit': {'zh': '跨國營運經驗與 MOT 課題高度相關。', 'en': 'Global operations experience is highly relevant to MOT themes.'}, 'gaps': {'zh': '確認 COE、授課時段與研究指導。', 'en': 'Confirm COE, schedule and research supervision.'}}, {'id': 'tus-mot', 'why': {'zh': 'MOT 直接對應技術與經營融合。', 'en': 'MOT directly integrates technology and management.'}, 'topics': {'zh': ['供應商生態系與事業開發', '製造業服務化轉型'], 'en': ['Supplier ecosystems and business development', 'Servitization in manufacturing']}, 'fit': {'zh': '採購與物流經驗可轉成經營研究。', 'en': 'Sourcing and logistics experience becomes management research.'}, 'gaps': {'zh': '日語面試與研究計畫需強化。', 'en': 'Strengthen Japanese interviews and research plan.'}}, {'id': 'kwansei-iba-imc', 'why': {'zh': '國際經營視角補全球布局。', 'en': 'International management for global footprint decisions.'}, 'topics': {'zh': ['亞洲供應鏈重組與組織能力', '跨國團隊領導'], 'en': ['Asia supply-chain restructuring and organizational capability', 'Cross-border team leadership']}, 'fit': {'zh': '國際供應鏈背景契合全球經營討論。', 'en': 'International supply-chain background fits global-management discussion.'}, 'gaps': {'zh': '確認語言門檻與 COE。', 'en': 'Confirm language requirements and COE.'}}]},
{'key': 'g', 'tab': {'zh': 'G 41歲品牌行銷', 'en': 'G · Brand marketing, 41'}, 'title': {'zh': '人物 G：41 歲品牌行銷經理，想做日本市場與事業成長', 'en': 'Persona G: Brand marketing manager, 41, targeting Japan-market growth'}, 'resume': {'zh': [('背景', '41 歲，消費品牌行銷經理 14 年，負責產品上市與電商成長'), ('技能', '品牌策略、消費者洞察、數位行銷、通路管理'), ('代表成就', '新品牌上市與海外市場試點'), ('語言', '英文流利、日文 N2 學習中'), ('申請動機', '補經營財務與組織領導，轉向事業負責人')], 'en': [('Background', '41, consumer-brand marketing manager for 14 years across launches and e-commerce growth'), ('Skills', 'Brand strategy, consumer insight, digital marketing, channel management'), ('Highlights', 'Launched a new brand and overseas market pilots'), ('Languages', 'Fluent English; Japanese JLPT N2 in progress'), ('Motivation', 'Add finance and organizational leadership to become a business owner')]}, 'schools': [{'id': 'aoyama-abs', 'why': {'zh': '行銷與綜合管理，東京人脈優勢。', 'en': 'Marketing and general management with Tokyo networks.'}, 'topics': {'zh': ['日本消費者洞察與品牌在地化', 'D2C 品牌的成長策略'], 'en': ['Japanese consumer insight and brand localization', 'Growth strategy for D2C brands']}, 'fit': {'zh': '品牌實務可直接帶入個案討論。', 'en': 'Brand practice feeds directly into case discussion.'}, 'gaps': {'zh': '日語授課與筆試準備。', 'en': 'Prepare for Japanese-taught classes and exams.'}}, {'id': 'meiji-mbs', 'why': {'zh': '實務導向補經營全貌。', 'en': 'Practice-oriented general management.'}, 'topics': {'zh': ['電商通路與品牌價值', '中小企業海外市場進入'], 'en': ['E-commerce channels and brand value', 'Overseas market entry for SMEs']}, 'fit': {'zh': '通路與成長經驗契合實務課程。', 'en': 'Channel and growth experience fits practitioner courses.'}, 'gaps': {'zh': '確認 COE 與上課時段。', 'en': 'Confirm COE and class schedule.'}}, {'id': 'rikkyo-mba', 'why': {'zh': '商業設計把品牌體驗系統化。', 'en': 'Business design systematizes brand experience.'}, 'topics': {'zh': ['服務品牌體驗設計', '顧客旅程與組織策略'], 'en': ['Service-brand experience design', 'Customer journeys and organizational strategy']}, 'fit': {'zh': '消費者洞察經驗可深化設計方法。', 'en': 'Consumer-insight experience deepens design methods.'}, 'gaps': {'zh': '研究計畫需從行銷執行提升到經營課題。', 'en': 'Lift the research plan from marketing execution to management questions.'}}]},
{'key': 'h', 'tab': {'zh': 'H 43歲永續顧問', 'en': 'H · Sustainability, 43'}, 'title': {'zh': '人物 H：43 歲永續顧問，想做氣候科技與企業轉型', 'en': 'Persona H: Sustainability consultant, 43, aiming for climate-tech transformation'}, 'resume': {'zh': [('背景', '43 歲，永續與能源顧問 16 年，協助企業減碳與 ESG 策略'), ('技能', '碳盤查、能源策略、利害關係人溝通、專案融資'), ('代表成就', '主導製造業減碳路徑與再生能源採購'), ('語言', '英文流利、日文 N3'), ('申請動機', '從顧問走向氣候科技事業開發與經營領導')], 'en': [('Background', '43, sustainability and energy consultant for 16 years in decarbonization and ESG strategy'), ('Skills', 'Carbon accounting, energy strategy, stakeholder engagement, project finance'), ('Highlights', 'Led manufacturing decarbonization roadmaps and renewable procurement'), ('Languages', 'Fluent English; Japanese JLPT N3'), ('Motivation', 'Move from consulting to climate-tech business development and leadership')]}, 'schools': [{'id': 'kyoto-gsm', 'why': {'zh': '經營與永續議題結合，國際視角。', 'en': 'Management with sustainability themes and global perspective.'}, 'topics': {'zh': ['企業減碳投資與價值創造', '氣候科技商業模式'], 'en': ['Decarbonization investment and value creation', 'Climate-tech business models']}, 'fit': {'zh': '顧問經驗可對照策略與永續課程。', 'en': 'Consulting experience maps onto strategy and sustainability courses.'}, 'gaps': {'zh': '確認授課語言與研究指導。', 'en': 'Confirm teaching language and supervision.'}}, {'id': 'kobe-mba', 'why': {'zh': '綜合經營與組織變革，補領導全貌。', 'en': 'General management and organizational change for leadership breadth.'}, 'topics': {'zh': ['企業永續轉型的組織能力', '供應鏈減碳治理'], 'en': ['Organizational capability for sustainability transformation', 'Supply-chain decarbonization governance']}, 'fit': {'zh': '跨企業專案經驗契合變革討論。', 'en': 'Cross-company projects fit transformation discussion.'}, 'gaps': {'zh': '日語門檻與 COE 需確認。', 'en': 'Confirm Japanese requirements and COE.'}}, {'id': 'nucb-english', 'why': {'zh': '全英語選項，英文優勢可立即發揮。', 'en': 'English-taught option where English strength applies immediately.'}, 'topics': {'zh': ['ESG 揭露與投資人溝通', '循環經濟新事業'], 'en': ['ESG disclosure and investor communication', 'Circular-economy ventures']}, 'fit': {'zh': 'ESG 實務可直接帶入課堂。', 'en': 'ESG practice enters class discussion directly.'}, 'gaps': {'zh': '畢業留日仍需補日文與在地人脈。', 'en': 'Japanese and local networks still matter after graduation.'}}]},
]


# Issue #181: per-persona deep examples — research-direction matching
# (before/after with reasons), realistic hypothetical scenario, oral
# self-introduction sample, common essay prompt types with outlines and
# sample paragraphs. Fictional personas, qualitative only, no scores;
# essay prompts are common types, not any school's official prompts.
_EXAMPLE_DEEP: dict[str, Any] = {'a': {'zh': {'before': '配對前只有履歷時，方向停在「半導體 × 經營」這種大詞：想研究技術管理，卻說不清要解決哪個現場問題、對應哪門課。',
              'after': '配對後收斂成一條主線＋一條備選：主線「設備廠商的服務化轉型——從賣機台到賣稼動率保證」，備選「製造業 DX 導入的現場阻力」。前者接理科大 MOT '
                       '的技術經營與創新事業，後者接九州 QBS 的企業變革。',
              'why': '推薦原因：主線直接用得上他 7 '
                     '年裝機與良率改善的第一手經驗，研究材料（客戶抱怨停機、保養合約談判）就在手邊；備選則在日文衝刺不如預期、全英語路線優先時，仍能改寫成跨國專案領導題目，不必重寫整份計畫。',
              'scenario': '仿真實情境：假設他負責的產線稼動率連續兩季低於客戶目標，客戶要求降價續約，業務想讓利、工程想加派駐點人力。研究問題就從這裡長出來——設備廠該用什麼合約與數據服務，把「賣設備」改成「賣保證產能」，同時不讓服務成本失控？',
              'oral': '「我有 7 '
                      '年半導體設備工程經驗，負責跨國裝機與良率改善。過去我解決的是『機器怎麼跑得更好』，但在與客戶談保養合約時，我發現真正的決策在經營層：服務模式、定價與風險分配。我想在日本的 '
                      'MOT 課程把技術經驗轉成事業開發能力，畢業後先進設備廠商或科技公司的產品／事業開發部門，長期把服務化模式帶回台灣供應鏈。」（約 75 秒）',
              'followups': ['為什麼不留在台灣讀 EMBA？→ 回答要點：目標客戶與設備廠總部多在日本，想近距離理解日系廠商的服務與事業邏輯，並累積日文工作能力。',
                            '研究計畫的資料從哪來？→ 以公開財報、產業報告與訪談為主，不使用前雇主未公開數據，先講清楚研究倫理邊界。',
                            '日文目前 N2，上課跟得上嗎？→ 誠實說明衝刺計畫與全英語備選校，不誇大。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：現場轉折事件 → 缺的能力 → 為何此校課程對應 → 畢業後路徑。',
                          '範例段：「在一次續約談判中，客戶問的不是機台規格，而是『你們能保證多少稼動率』。那一刻我意識到，設備業的競爭已從硬體轉向服務與數據，而這正是我想在貴校 MOT '
                          '學習的技術經營課題。」'),
                         ('研究計畫（常見題型）',
                          '大綱：問題意識 → 先行研究 → 研究方法（案例比較＋訪談）→ 預期貢獻。',
                          '範例段：「本研究比較日台設備廠商的服務合約模式，探討稼動率保證型合約的定價與風險分擔，並提出台灣供應鏈可導入的服務化路徑。」')]},
       'en': {'before': 'Before matching, with only a resume, the direction stays a vague slogan — '
                        "'semiconductors × management' — with no concrete floor problem or course link.",
              'after': "After matching it narrows to one main line plus a backup: main, 'servitization at "
                       "equipment makers — from selling machines to selling uptime'; backup, 'shop-floor "
                       "resistance in manufacturing DX'. The first fits TUS MOT technology management; the "
                       'second fits Kyushu QBS corporate transformation.',
              'why': 'Why this order: the main line uses his seven years of installation and yield work '
                     'first-hand — client downtime complaints and maintenance-contract talks are ready '
                     'research material. The backup can be rewritten for an English-taught route without '
                     'redoing the whole plan.',
              'scenario': "Realistic scenario: suppose his line's uptime misses the client target two "
                          'quarters running; the client demands a discount, sales wants to concede, '
                          'engineering wants more resident staff. The research question grows from there — '
                          "what contract and data service turns 'selling equipment' into 'selling guaranteed "
                          "capacity' without service costs exploding?",
              'oral': "'I have seven years in semiconductor equipment, leading cross-border installations "
                      'and yield improvement. I used to solve how machines run better; negotiating '
                      'maintenance contracts showed me the real decisions are managerial — service models, '
                      'pricing, risk sharing. In a Japanese MOT I want to turn technical experience into '
                      'business-development capability, then join a product or BD team at an equipment or '
                      "tech firm, and eventually bring servitization models back to Taiwan's supply chain.' "
                      '(about 75 seconds)',
              'followups': ['Why not an EMBA in Taiwan? → Key clients and equipment HQs are in Japan; he '
                            'wants first-hand understanding of Japanese service/business logic plus working '
                            'Japanese.',
                            'Where will research data come from? → Public filings, industry reports and '
                            'interviews — no former-employer non-public data; state the ethics boundary up '
                            'front.',
                            'Is N2 Japanese enough? → Give an honest study plan and the English-taught '
                            'backup; do not overclaim.'],
              'essays': [('Statement of purpose (common prompt type)',
                          "Outline: turning-point episode → missing capability → why this program's courses "
                          '→ post-graduation path.',
                          "Sample: 'In a renewal negotiation the client did not ask about machine specs but "
                          '"how much uptime can you guarantee?" That moment showed me competition has '
                          'shifted from hardware to services and data — exactly the technology-management '
                          "agenda I want to study in your MOT.'"),
                         ('Research plan (common prompt type)',
                          'Outline: problem → prior research → method (case comparison + interviews) → '
                          'expected contribution.',
                          "Sample: 'This study compares service-contract models at Japanese and Taiwanese "
                          'equipment makers, examining pricing and risk sharing in uptime-guarantee '
                          "contracts and a servitization path for Taiwan's supply chain.'")]}},
 'b': {'zh': {'before': '配對前方向是「金融 × ESG」兩個熱門詞拼在一起，看不出與她企金 RM 日常的關係，教授會追問：你實際碰過什麼案子？',
              'after': '配對後主線：「ESG 連結貸款在亞洲企業融資的定價與授信條件設計」，備選：「日本企業資本政策與股東價值」。主線接同志社 GMBA 永續與全球經營，備選接慶應 KBS '
                       '個案與財務。',
              'why': '推薦原因：主線把她聯貸協調經驗變成研究資產——ESG '
                     '條款怎麼寫進授信條件、利率優惠如何交換揭露承諾，都是她談過的現場；備選保留日語名校路線，若日文衝刺達標可切換，不浪費準備。',
              'scenario': '仿真實情境：假設一家製造業客戶想申請永續連結貸款，財務長只想拿利率優惠、不想承諾減碳 KPI，授信部門擔心漂綠風險。她在中間協調——研究問題正是：銀行如何設計 '
                          'KPI 與驗證機制，讓優惠有對價、風險可控？',
              'oral': '「我擔任企業金融 RM 五年，服務中大型企業授信與財務規劃，主導過聯貸案件協調。近年客戶最常問的，不只是利率，而是 ESG 要求會如何改變融資條件。我想透過全英語 MBA '
                      '補上經營全貌與永續金融專業，畢業後進跨國金融機構或企業財務部門，負責亞洲市場的永續融資與資本策略。」（約 70 秒）',
              'followups': ['為什麼現在離職讀書？→ 用職涯節點回答：RM 做到能獨立承作後，缺的是經營與策略視角，現在補最划算。',
                            'GMAT／英文書類準備如何？→ 給具體時間表，不空談。',
                            '畢業後留日本還是回台灣？→ 兩條路都準備：日文同步衝刺，但不把話說死。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：客戶現場問題 → 能力缺口 → 課程對應 → 職涯目標。',
                          '範例段：「當客戶財務長問我『減碳承諾能不能換到更低利率』時，我能回答產品條件，卻答不出這背後的價值創造邏輯。這是我想在貴校學習永續金融與公司治理的原因。」'),
                         ('職涯目標（常見題型）',
                          '大綱：短期職位 → 中期專業定位 → 長期貢獻，並與課程連結。',
                          '範例段：「短期我希望進入跨國金融機構的企業融資部門，中期成為能設計永續連結融資架構的專家，長期協助亞洲企業把減碳投資轉成可融資的計畫。」')]},
       'en': {'before': "Before matching, 'finance × ESG' is two buzzwords glued together; faculty will ask "
                        'what deals she has actually touched.',
              'after': "After matching: main line, 'pricing and covenant design of sustainability-linked "
                       "loans in Asian corporate lending'; backup, 'capital policy and shareholder value at "
                       "Japanese firms'. The first fits Doshisha GMBA sustainability/global management; the "
                       'second fits Keio KBS cases and finance.',
              'why': 'Why: the main line turns her syndicated-loan coordination into a research asset — how '
                     'ESG clauses enter covenants and how rate discounts trade against disclosure '
                     'commitments are negotiations she has run. The backup keeps the Japanese-taught '
                     'prestige route open if her Japanese sprint lands.',
              'scenario': 'Realistic scenario: a manufacturing client wants a sustainability-linked loan; '
                          'the CFO wants the discount without decarbonization KPIs, credit officers fear '
                          'greenwashing. She mediates — the research question: how should banks design KPIs '
                          'and verification so discounts have consideration and risk stays controlled?',
              'oral': "'I have been a corporate banking RM for five years, handling credit and financial "
                      'planning for mid-to-large clients and coordinating syndicated loans. Recently clients '
                      'ask not only about rates but how ESG requirements change financing terms. Through an '
                      'English-taught MBA I want the full management picture and sustainable-finance '
                      'expertise, then join a multinational financial firm or corporate treasury team '
                      "working on sustainable finance and capital strategy in Asia.' (about 70 seconds)",
              'followups': ['Why leave work now? → Career-node logic: after running deals independently, the '
                            'missing piece is management/strategy perspective.',
                            'GMAT and English documents? → Give a concrete timetable.',
                            'Stay in Japan or return? → Prepare both: Japanese in parallel, no absolute '
                            'promises.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: client-floor problem → capability gap → course fit → career goal.',
                          "Sample: 'When a CFO asked whether decarbonization commitments could earn a lower "
                          'rate, I could quote product terms but not the value-creation logic behind them. '
                          "That is why I want to study sustainable finance and governance at your school.'"),
                         ('Career goals (common prompt type)',
                          'Outline: short-term role → mid-term specialization → long-term contribution, '
                          'linked to courses.',
                          "Sample: 'Short term, corporate lending at a multinational financial firm; mid "
                          'term, a specialist who designs sustainability-linked structures; long term, '
                          'helping Asian firms turn decarbonization investment into financeable '
                          "projects.'")]}},
 'c': {'zh': {'before': '配對前方向是「地方創生 × 觀光」，太像政策口號，落不到她家旅館與民宿的帳本和人力問題。',
              'after': '配對後主線：「家族旅館接班的組織革新——從二代個人能力到可複製的營運系統」，備選：「旅館服務體驗的商業設計」。主線接小樽 OBS '
                       '創業與中小企業經營，備選接立教商業設計。',
              'why': '推薦原因：主線同時回答她最痛的兩個問題——家業接班要制度化、自己民宿要規模化；研究成果畢業就能用。備選在 COE 或通勤條件不利時，仍能以東京據點的設計視角切入同一課題。',
              'scenario': '仿真實情境：假設旺季住房率創新高，但老員工離職、訂房平台抽成上升，父親堅持傳統服務流程、她想導入自助入住與體驗行程。研究問題：接班者如何用數據與小步試驗，讓長輩與員工接受流程革新，而不是硬碰硬？',
              'oral': '「我是家族溫泉旅館的二代，也自己創辦民宿品牌，負責營運與行銷。過去幾年我把民宿做到穩定住房率，也和地方農家、餐廳合作體驗行程。但我發現，靠個人經驗撐起的營運無法複製，接班更需要組織與財務的系統能力。我想在日本學習創業與中小企業經營，把家業和地方觀光一起升級。」（約 '
                      '75 秒）',
              'followups': ['讀書期間家業誰顧？→ 說明夜間週六制／家人分工的具體安排，展現可行性。',
                            '為什麼選日本而不是台灣觀光研究所？→ 日本旅館業接班與地方振興案例豐富，且日文已達 N2 可直接田野訪談。',
                            '畢業後計畫？→ 回家業導入營運系統，並把民宿模式授權或展店，給時間軸。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：接班現場衝突 → 系統能力缺口 → 課程對應 → 回鄉實踐。',
                          '範例段：「旺季滿房的那個月，我同時失去了兩位資深員工。我意識到，旅館的瓶頸不在客人，而在組織——這是我想學習中小企業經營與組織革新的起點。」'),
                         ('研究計畫（常見題型）',
                          '大綱：接班課題 → 案例研究設計 → 訪談對象 → 預期產出（營運手冊框架）。',
                          '範例段：「本研究以日台家族旅館接班案例為對象，分析流程制度化與員工接受度的關係，提出接班期組織革新的步驟模型。」')]},
       'en': {'before': "Before matching, 'regional revitalization × tourism' reads like a policy slogan, "
                        "detached from her inn's ledger and staffing problems.",
              'after': "After matching: main line, 'organizational renewal in family-inn succession — from "
                       "one successor's ability to a replicable operating system'; backup, 'business design "
                       "of inn service experiences'. The first fits Otaru OBS entrepreneurship/SME "
                       'management; the second fits Rikkyo business design.',
              'why': 'Why: the main line answers her two sharpest pains — institutionalizing succession and '
                     'scaling her own guesthouse — with results usable right after graduation. The backup '
                     'keeps a Tokyo-based design angle if COE or commuting conditions turn unfavorable.',
              'scenario': 'Realistic scenario: peak-season occupancy hits a record, but veteran staff quit, '
                          'platform commissions rise, her father defends traditional service flow while she '
                          'wants self check-in and experience tours. Research question: how does a successor '
                          'use data and small experiments to win family and staff acceptance instead of '
                          'head-on conflict?',
              'oral': "'I am the second generation of a family hot-spring inn and also founded my own "
                      'guesthouse brand, running operations and marketing. I built stable occupancy and '
                      'co-created experience tours with local farms and restaurants. But operations held up '
                      'by personal experience cannot scale, and succession needs organizational and '
                      'financial systems. In Japan I want to study entrepreneurship and SME management to '
                      "upgrade both the family business and local tourism.' (about 75 seconds)",
              'followups': ['Who runs the business while you study? → Concrete evening/Saturday format and '
                            'family division of labor.',
                            'Why Japan, not a Taiwan tourism program? → Rich inn-succession and '
                            'regional-revitalization cases; N2 Japanese enables field interviews.',
                            'After graduation? → Install the operating system at home, license or expand the '
                            'guesthouse model, with a timeline.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: succession-floor conflict → systems gap → course fit → hometown '
                          'practice.',
                          "Sample: 'In our fullest month I also lost two veteran staff. I realized the "
                          'bottleneck was not guests but organization — the starting point for studying SME '
                          "management and organizational renewal.'"),
                         ('Research plan (common prompt type)',
                          'Outline: succession problem → case-study design → interviewees → output '
                          '(operations-manual framework).',
                          "Sample: 'Comparing family-inn succession cases in Japan and Taiwan, this study "
                          'analyzes process institutionalization and staff acceptance, proposing a step '
                          "model for succession-period renewal.'")]}},
 'd': {'zh': {'before': '配對前方向是「AI × 產品」，和每個 PM 的申請書長得一樣，沒有她的獨特現場。',
              'after': '配對後主線：「AI 功能的定價與付費轉換——B2B SaaS 從免費試用到企業合約的跨國差異」，備選：「企業導入 AI 的組織變革」。主線接一橋 ICS '
                       '全球經營，備選接 GLOBIS 實務課程。',
              'why': '推薦原因：定價是她親手做過、又最少 PM 能講深的題目，面試追問時有真實決策可講；備選則把視角從產品端換到客戶端，適合想轉事業開發的敘事。',
              'scenario': '仿真實情境：假設 AI 功能上線後試用熱烈、付費卻卡住，日本客戶要求地端部署與更長評估期，美國客戶卻接受雲端月費。研究問題：同一 AI '
                          '功能在不同市場，定價單位（席位／用量／成果）與合約型態該如何設計？',
              'oral': '「我擔任軟體產品經理六年，主導 B2B SaaS 與 AI 功能從 0 到 '
                      '1，負責產品策略、定價與海外市場試點。我發現產品做得出來只是開始，定價、通路與組織導入決定它能不能變成事業。我想在日本的全英語 MBA 補上經營與財務全貌，畢業後從事 '
                      'AI 事業開發與跨國產品領導，把台灣的產品經驗帶進日本市場。」（約 75 秒）',
              'followups': ['為什麼不直接去日本工作？→ 說明簽證與職級現實：MBA 是補經營能力與在地網絡的跳板，不是逃避。',
                            'AI 產品經驗如何驗證？→ 用可公開的指標區間與決策過程回答，不洩漏公司未公開數字。',
                            '日文 N4 夠嗎？→ 全英語課程先行＋在學期間日文目標，誠實給計畫。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：產品現場轉折 → 經營能力缺口 → 課程對應 → 跨國職涯。',
                          '範例段：「AI '
                          '功能試用數創新高、付費轉換卻不如預期時，我第一次被迫回答產品以外的問題：定價單位、合約型態與客戶組織的導入成本。這些正是貴校全球經營課程要訓練的判斷。」'),
                         ('研究計畫（常見題型）',
                          '大綱：定價問題 → 跨國案例比較 → 訪談與公開資料 → 定價設計框架。',
                          '範例段：「本研究比較日美 B2B SaaS 的 AI 功能定價模式，探討席位制、用量制與成果制在不同企業文化下的適用條件。」')]},
       'en': {'before': "Before matching, 'AI × product' looks like every PM application, with none of her "
                        'specific floor experience.',
              'after': "After matching: main line, 'AI-feature pricing and paid conversion — cross-border "
                       "differences from free trials to enterprise contracts in B2B SaaS'; backup, "
                       "'organizational change in enterprise AI adoption'. The first fits Hitotsubashi ICS "
                       'global management; the second fits GLOBIS practitioner courses.',
              'why': 'Why: pricing is something she has personally owned and few PMs can discuss deeply — '
                     'real decisions to talk about under follow-up questions. The backup flips the lens from '
                     'product side to client side, fitting a business-development narrative.',
              'scenario': 'Realistic scenario: AI features draw hot trials but paid conversion stalls; '
                          'Japanese clients demand on-premise deployment and longer evaluation, US clients '
                          'accept cloud subscriptions. Research question: how should pricing units (seat / '
                          'usage / outcome) and contract forms differ by market for the same AI feature?',
              'oral': "'I have been a software product manager for six years, leading B2B SaaS and AI "
                      'features from zero to one — product strategy, pricing and overseas pilots. Building '
                      'the product is only the start; pricing, channels and organizational adoption decide '
                      'whether it becomes a business. In an English-taught MBA in Japan I want the full '
                      'management and finance picture, then work in AI business development and cross-border '
                      "product leadership, bringing Taiwan product experience into the Japanese market.' "
                      '(about 75 seconds)',
              'followups': ['Why not just work in Japan? → Visa and seniority reality: the MBA builds '
                            'management capability and local networks.',
                            'How to verify AI product experience? → Public metric ranges and decision '
                            'process, no non-public company numbers.',
                            'Is N4 Japanese enough? → English-taught first plus in-program Japanese targets, '
                            'honestly stated.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: product-floor turning point → management gap → course fit → cross-border '
                          'career.',
                          "Sample: 'When AI trials hit records but paid conversion lagged, I first had to "
                          'answer beyond product: pricing units, contract forms, client adoption costs. '
                          "Those are exactly the judgments your global-management courses train.'"),
                         ('Research plan (common prompt type)',
                          'Outline: pricing problem → cross-border case comparison → interviews/public data '
                          '→ pricing framework.',
                          "Sample: 'Comparing AI-feature pricing in Japanese and US B2B SaaS, this study "
                          'examines when seat-based, usage-based and outcome-based models fit different '
                          "corporate cultures.'")]}},
 'e': {'zh': {'before': '配對前方向是「醫療 × 數位轉型」，42 歲申請者最怕被問：這和你 15 年營運經驗有什麼具體關係？',
              'after': '配對後主線：「遠距照護導入的營運設計——候診、人力與品質指標如何同時改善」，備選：「醫院數據治理與價值醫療」。主線接 APU 全英語國際環境，備選接法政創新管理。',
              'why': '推薦原因：主線把年資變資產——她帶過 20 人團隊、真的導入過遠距流程，教授追問細節時答得出來；備選把題目拉高到治理層，適合想往事業開發走的第二敘事。',
              'scenario': '仿真實情境：假設遠距照護上線後，醫師抱怨系統多一步、行政抱怨資料要重複輸入、病患卻很滿意。研究問題：導入設計如何分配「方便」與「負擔」，才不會讓第一線 '
                          'quietly 抵制、最後專案無疾而終？',
              'oral': '「我在醫院營運與品質改善領域工作 15 年，帶領 20 人團隊，主導遠距照護流程導入，縮短候診與行政作業時間。42 歲決定讀 '
                      'MBA，是因為我看到高齡社會的照護需求正在重塑醫療事業，而營運經驗需要加上產品與事業開發能力。我希望在日本學習數位健康與服務管理，畢業後投入數位健康產品或跨國醫療服務事業。」（約 '
                      '80 秒）',
              'followups': ['42 歲讀書，機會成本怎麼看？→ 直接算給教授聽：離職期間、家庭安排、畢業後回收路徑，成熟申請者的優勢是想清楚。',
                            '英文／日文程度？→ 全英語課程為主、日文目標明確，不誇大。',
                            '研究資料涉及病患隱私？→ 說明只用流程與彙總指標、去識別化，先講倫理邊界。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：營運現場 → 事業能力缺口 → 課程對應 → 數位健康職涯。',
                          '範例段：「遠距照護上線那天，病患滿意度上升，第一線同仁卻多了一倍輸入工作。我學到醫療創新的成敗不在技術，而在營運設計——這是我想在貴校深入研究的課題。」'),
                         ('職涯目標（常見題型）',
                          '大綱：短期產品／事業開發職 → 中期跨國醫療服務 → 長期高齡照護模式輸出。',
                          '範例段：「短期我希望進入數位健康企業的事業開發部門，中期協助台灣醫療服務模式進入日本高齡市場，長期建立可複製的遠距照護營運框架。」')]},
       'en': {'before': "Before matching, 'healthcare × digital transformation' invites the 42-year-old "
                        "applicant's hardest question: how exactly does this connect to 15 years of "
                        'operations?',
              'after': "After matching: main line, 'operations design for telehealth adoption — improving "
                       "waiting time, staffing and quality metrics together'; backup, 'hospital data "
                       "governance and value-based care'. The first fits APU's English-taught international "
                       'setting; the second fits Hosei innovation management.',
              'why': 'Why: the main line turns seniority into an asset — she has led a team of 20 and '
                     'actually launched telehealth workflows, so detail follow-ups are answerable. The '
                     'backup lifts the topic to governance level for a business-development second '
                     'narrative.',
              'scenario': 'Realistic scenario: after telehealth launch, physicians complain about an extra '
                          'step, admin staff re-enter data, patients are delighted. Research question: how '
                          'should adoption design distribute convenience and burden so frontline staff do '
                          'not quietly resist until the project dies?',
              'oral': "'I have worked in hospital operations and quality improvement for 15 years, leading a "
                      'team of 20 and launching telehealth workflows that cut waiting and administrative '
                      'time. At 42 I chose an MBA because aging-society care demand is reshaping healthcare '
                      'business, and operations experience needs product and business-development capability '
                      'added. In Japan I want to study digital health and service management, then work in '
                      "digital-health products or cross-border healthcare services.' (about 80 seconds)",
              'followups': ['Opportunity cost at 42? → Show the math: leave period, family arrangements, '
                            'payback path — maturity is the advantage.',
                            'English/Japanese level? → English-taught main route with clear Japanese '
                            'targets, no overclaiming.',
                            'Patient privacy in research data? → Process and aggregate metrics only, '
                            'de-identified; state ethics first.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: operations floor → business-capability gap → course fit → digital-health '
                          'career.',
                          "Sample: 'On telehealth launch day patient satisfaction rose while frontline data "
                          'entry doubled. I learned healthcare innovation succeeds or fails on operations '
                          "design, not technology — the agenda I want to study at your school.'"),
                         ('Career goals (common prompt type)',
                          'Outline: short-term product/BD role → mid-term cross-border services → long-term '
                          'aging-care model export.',
                          "Sample: 'Short term, business development at a digital-health firm; mid term, "
                          "bringing Taiwan healthcare service models into Japan's aging market; long term, a "
                          "replicable telehealth operations framework.'")]}},
 'f': {'zh': {'before': '配對前方向是「供應鏈韌性」，45 歲主管講這個題目，教授只會問：然後呢？你想做什麼決策？',
              'after': '配對後主線：「多來源採購的投資決策——韌性溢價多少才合理」，備選：「智慧工廠導入的組織變革」。主線接東科大 MOT 技術經營，備選接理科大 MOT 創新事業。',
              'why': '推薦原因：主線把他的採購現場變成可量化研究——多來源、庫存預警、供應商分級都是他建過的機制；備選保留組織面，讓申請敘事不只談成本、也談人。',
              'scenario': '仿真實情境：假設關鍵零件單一供應商產能吃緊，業務要求保供、財務要求壓庫存、工程要求規格不變。他在會議裡要拍板：多付多少溢價換第二來源？研究問題正是把這種拍板變成可複製的決策框架。',
              'oral': '「我在電子製造供應鏈工作 18 年，負責跨國採購與物流，建立多來源採購與庫存預警機制。45 歲讀 '
                      'MBA，不是為了轉行，而是從功能主管走向事業經營：我需要財務、策略與組織領導的完整訓練，才能參與全球布局與投資決策。日本的 MOT '
                      '課程結合技術與經營，正是我把供應鏈現場經驗升級成經營判斷的地方。」（約 80 秒）',
              'followups': ['年資這麼深，還需要學位嗎？→ 回答缺口而非年資：投資決策與事業部經營是他沒被訓練過的。',
                            '離職讀書家庭與財務？→ 給具體安排，展現成熟申請者的規劃。',
                            '研究會不會只是工作報告？→ 說明案例比較與決策框架的學術化設計。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：拍板現場 → 決策能力缺口 → MOT 課程對應 → 事業領導目標。',
                          '範例段：「當供應商產能吃緊，我要在保供與成本之間拍板，卻發現自己缺的是投資決策的框架，而不只是採購經驗。這是我選擇貴校 MOT 的原因。」'),
                         ('研究計畫（常見題型）',
                          '大綱：韌性溢價問題 → 案例與公開資料 → 決策模型 → 實務貢獻。',
                          '範例段：「本研究探討電子製造業多來源採購的溢價合理區間，結合供應中斷機率與庫存成本，提出供應鏈韌性投資的決策框架。」')]},
       'en': {'before': "Before matching, 'supply-chain resilience' from a 45-year-old executive draws one "
                        'question: so what decision do you want to make?',
              'after': "After matching: main line, 'investment decisions in multi-sourcing — how much "
                       "resilience premium is rational'; backup, 'organizational change in smart-factory "
                       "adoption'. The first fits Institute of Science Tokyo MOT; the second fits TUS MOT "
                       'venturing.',
              'why': 'Why: the main line turns his sourcing floor into quantifiable research — '
                     'multi-sourcing, inventory early-warning and supplier tiering are mechanisms he built. '
                     'The backup keeps a people/organization angle so the narrative is not only about cost.',
              'scenario': 'Realistic scenario: a sole-source key component tightens; sales demands supply '
                          'assurance, finance demands lower inventory, engineering demands unchanged specs. '
                          'He must decide how much premium a second source is worth — the research question '
                          'turns that call into a replicable decision framework.',
              'oral': "'I have worked in electronics supply chains for 18 years across global sourcing and "
                      'logistics, building multi-sourcing and inventory early-warning systems. At 45, an MBA '
                      'is not a career change but a move from functional leadership to business management: '
                      'I need full training in finance, strategy and organizational leadership to join '
                      'global-footprint and investment decisions. A Japanese MOT integrating technology and '
                      'management is where I upgrade supply-chain floor experience into management '
                      "judgment.' (about 80 seconds)",
              'followups': ['With this seniority, why a degree? → Name the gap, not the years: investment '
                            'decisions and business-unit management are untrained.',
                            'Family and finances while studying? → Concrete arrangements show mature '
                            'planning.',
                            'Will research be just a work report? → Explain case comparison and '
                            'decision-framework design.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: decision-floor moment → decision-capability gap → MOT course fit → '
                          'business-leadership goal.',
                          "Sample: 'When supplier capacity tightened and I had to choose between assurance "
                          'and cost, I found I lacked an investment-decision framework, not sourcing '
                          "experience. That is why I chose your MOT.'"),
                         ('Research plan (common prompt type)',
                          'Outline: resilience-premium problem → cases/public data → decision model → '
                          'practical contribution.',
                          "Sample: 'This study examines rational premium ranges for multi-sourcing in "
                          'electronics manufacturing, combining disruption probability and inventory cost '
                          "into a resilience-investment decision framework.'")]}},
 'g': {'zh': {'before': '配對前方向是「品牌 × 日本市場」，聽起來像想去日本做行銷，而不是讀經營。',
              'after': '配對後主線：「台灣品牌進入日本市場的在地化決策——通路、定價與訊息如何取捨」，備選：「D2C 品牌成長與顧客旅程設計」。主線接青山 ABS '
                       '行銷與綜合管理，備選接立教商業設計。',
              'why': '推薦原因：主線用她海外試點的真實取捨當研究材料，教授能追問、她能答；備選把題目拉回體驗設計，適合強調消費者洞察的學校。',
              'scenario': '仿真實情境：假設台灣品牌在日本電商試點點擊率高、轉換低，通路夥伴要求降價促銷，總部堅持品牌定位。她要決定先改訊息、改通路還是改價格——研究問題就是這三者的優先順序與證據標準。',
              'oral': '「我從事消費品牌行銷 14 年，負責產品上市與電商成長，也做過海外市場試點。41 歲讀 '
                      'MBA，是想從行銷功能走向事業負責人：我需要財務、組織與策略的完整訓練，才能對損益負責。日本市場是我長期想深耕的舞台，我希望在東京學習綜合管理，同時用日文理解消費者與通路夥伴。」（約 '
                      '75 秒）',
              'followups': ['行銷人為什麼讀綜合管理？→ 回答損益責任與跨部門決策的缺口。',
                            '日文 N2 學習中跟得上嗎？→ 給衝刺計畫與備選校，不誇大。',
                            '畢業後進日本企業還是回台灣品牌？→ 兩條路的邏輯都講清楚，重點是事業負責人定位。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：海外試點取捨 → 經營能力缺口 → 課程對應 → 事業負責人目標。',
                          '範例段：「日本試點點擊率高、轉換卻低時，我發現問題不在廣告，而在通路、定價與定位的整體決策——這正是我想在貴校學習的綜合管理。」'),
                         ('研究計畫（常見題型）',
                          '大綱：在地化決策問題 → 案例比較 → 消費者與通路訪談 → 決策順序框架。',
                          '範例段：「本研究比較台灣消費品牌進入日本市場的在地化策略，探討訊息、通路與定價調整的優先順序與成效條件。」')]},
       'en': {'before': "Before matching, 'brand × Japan market' sounds like wanting a marketing job in "
                        'Japan, not studying management.',
              'after': "After matching: main line, 'localization decisions for Taiwanese brands entering "
                       "Japan — trade-offs among channel, pricing and message'; backup, 'D2C brand growth "
                       "and customer-journey design'. The first fits Aoyama ABS marketing/general "
                       'management; the second fits Rikkyo business design.',
              'why': 'Why: the main line uses real trade-offs from her overseas pilots as research material '
                     '— faculty can probe, she can answer. The backup returns to experience design for '
                     'schools emphasizing consumer insight.',
              'scenario': "Realistic scenario: a Taiwanese brand's Japan e-commerce pilot gets high clicks, "
                          'low conversion; channel partners demand discount promotions, HQ defends '
                          'positioning. She must choose whether to change message, channel or price first — '
                          'the research question is that priority order and its evidence standard.',
              'oral': "'I have worked in consumer-brand marketing for 14 years across product launches and "
                      'e-commerce growth, including overseas market pilots. At 41, an MBA moves me from '
                      'marketing function to business owner: I need full training in finance, organization '
                      'and strategy to own P&L. Japan is the market I want to cultivate long term, studying '
                      'general management in Tokyo while understanding consumers and channel partners in '
                      "Japanese.' (about 75 seconds)",
              'followups': ['Why general management for a marketer? → P&L responsibility and '
                            'cross-functional decision gaps.',
                            'Japanese still in progress — can you keep up? → Sprint plan and backup schools, '
                            'no overclaiming.',
                            'Japanese firm or back to a Taiwan brand? → Logic for both paths, anchored on '
                            'business-owner positioning.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: overseas-pilot trade-off → management gap → course fit → business-owner '
                          'goal.',
                          "Sample: 'When our Japan pilot drew clicks but not conversion, the problem was not "
                          'advertising but the whole decision across channel, pricing and positioning — the '
                          "general management I want to study at your school.'"),
                         ('Research plan (common prompt type)',
                          'Outline: localization problem → case comparison → consumer/channel interviews → '
                          'decision-sequence framework.',
                          "Sample: 'Comparing localization strategies of Taiwanese consumer brands entering "
                          'Japan, this study examines the priority order and effectiveness conditions of '
                          "message, channel and pricing adjustments.'")]}},
 'h': {'zh': {'before': '配對前方向是「ESG × 氣候科技」，顧問講這個太理所當然，教授會問：你想從顧問變成什麼？',
              'after': '配對後主線：「企業減碳投資的價值創造——從合規成本到事業機會的決策條件」，備選：「供應鏈減碳治理」。主線接京都 GSM 經營與永續，備選接神戶 MBA 組織變革。',
              'why': '推薦原因：主線正面回答轉型問題——她做過減碳路徑與再生能源採購，研究的是客戶為什麼願意投資；備選把題目放進組織與供應鏈，適合強調變革管理的學校。',
              'scenario': '仿真實情境：假設製造業客戶減碳路徑做完了，財務長卻把預算砍半，理由是客戶沒要求、法規還沒到。她要說服董事會：哪些投資現在做是成本、哪些是搶先的事業機會？研究問題就是這個判斷標準。',
              'oral': '「我擔任永續與能源顧問 16 年，協助企業減碳與 ESG 策略，主導製造業減碳路徑與再生能源採購。43 歲讀 '
                      'MBA，是想從顧問走向事業經營：我需要財務、策略與組織領導訓練，才能把減碳建議變成可投資、可營運的事業。日本企業在供應鏈減碳的壓力與經驗，是我最想近距離學習的現場。」（約 '
                      '80 秒）',
              'followups': ['顧問收入不錯，為什麼讀書？→ 回答職涯天花板與事業經營目標，不談逃避。',
                            '研究與顧問工作如何區隔？→ 公開資料與案例比較，不用客戶未公開資訊。',
                            '日文 N3 夠嗎？→ 全英語備選＋日文目標，誠實說明。'],
              'essays': [('志望理由（常見題型）',
                          '大綱：董事會說服現場 → 經營能力缺口 → 課程對應 → 氣候科技事業目標。',
                          '範例段：「減碳路徑完成後預算被砍半的那天，我明白顧問的建議需要經營者的語言：投資回收、風險與事業機會。這是我想在貴校學習的判斷。」'),
                         ('研究計畫（常見題型）',
                          '大綱：減碳投資決策問題 → 日台企業案例 → 訪談與揭露資料 → 決策條件框架。',
                          '範例段：「本研究探討製造業減碳投資從合規成本轉為事業機會的條件，比較日台企業的投資決策與供應鏈要求。」')]},
       'en': {'before': "Before matching, 'ESG × climate tech' from a consultant is too obvious; faculty "
                        'will ask what she wants to become beyond consulting.',
              'after': "After matching: main line, 'value creation in corporate decarbonization investment — "
                       "when compliance cost becomes business opportunity'; backup, 'supply-chain "
                       "decarbonization governance'. The first fits Kyoto GSM management/sustainability; the "
                       'second fits Kobe MBA organizational change.',
              'why': 'Why: the main line answers the transition question head-on — she has built '
                     'decarbonization roadmaps and renewable procurement, and studies why clients invest. '
                     'The backup places the topic in organization and supply chains for change-management '
                     'schools.',
              'scenario': "Realistic scenario: a manufacturer's decarbonization roadmap is done, but the CFO "
                          'halves the budget — clients have not asked, regulation has not arrived. She must '
                          'persuade the board which investments are cost now and which are first-mover '
                          'opportunity. That judgment standard is the research question.',
              'oral': "'I have been a sustainability and energy consultant for 16 years, leading "
                      'manufacturing decarbonization roadmaps and renewable-energy procurement. At 43, an '
                      'MBA moves me from consulting to business management: I need finance, strategy and '
                      'organizational leadership to turn decarbonization advice into investable, operable '
                      "businesses. Japanese firms' supply-chain decarbonization pressure and experience are "
                      "the floor I most want to learn from up close.' (about 80 seconds)",
              'followups': ['Consulting pays well — why study? → Career ceiling and business-management '
                            'goal, not escape.',
                            'How is research separated from client work? → Public data and case comparison, '
                            'no client non-public information.',
                            'Is N3 Japanese enough? → English-taught backup plus Japanese targets, honestly '
                            'stated.'],
              'essays': [('Statement of purpose (common prompt type)',
                          'Outline: boardroom persuasion floor → management gap → course fit → climate-tech '
                          'business goal.',
                          "Sample: 'The day our decarbonization budget was halved after the roadmap was "
                          "finished, I understood consultant advice needs an operator's language: payback, "
                          'risk and business opportunity. That judgment is what I want to study at your '
                          "school.'"),
                         ('Research plan (common prompt type)',
                          'Outline: decarbonization-investment problem → Japan/Taiwan cases → '
                          'interviews/disclosures → decision-condition framework.',
                          "Sample: 'This study examines when manufacturing decarbonization investment shifts "
                          'from compliance cost to business opportunity, comparing investment decisions and '
                          "supply-chain requirements in Japan and Taiwan.'")]}}}


def build_example_journey_guide(
    lang: str,
    schools_doc: dict[str, Any],
    prep_doc: dict[str, Any] | None,
    curriculum_doc: dict[str, Any] | None,
    faculty_doc: dict[str, Any] | None,
    assets_hash: str,
    disclaimer_html: str,
    updated: str,
    topbar_html: str = "",
    auth_script: str = "",
) -> str:
    """範例圖文介紹頁（/guides/example-journey/，Issue #100）。

    八個人物分頁各走「範例履歷 → 選三校 → 評估分析結果」。
    靜態示範：人物履歷、研究主題方向、定性契合度與準備缺口（虛構人物、
    無配對分數）。build 時動態注入：學費、截止日、COE 與狀態徽章、
    代表課程原名、教授與代表論文、書類清單件數——全來自四份 JSON，
    資料更新後本頁自動跟上，不會與主站漂移。
    """
    is_en = lang == "en"
    lk = "en" if is_en else "zh"
    prefix = "" if is_en else "/zh-tw"
    schools = {s.get("id"): s for s in schools_doc.get("schools", []) if isinstance(s, dict)}
    prep = {e.get("schoolId"): e for e in (prep_doc or {}).get("schools", []) if isinstance(e, dict)}
    curr = {e.get("schoolId"): e for e in (curriculum_doc or {}).get("schools", []) if isinstance(e, dict)}
    fac = {e.get("schoolId"): e for e in (faculty_doc or {}).get("schools", []) if isinstance(e, dict)}
    missing = "Being compiled" if is_en else "資料整理中"
    esc = html.escape

    def sfield(s: dict[str, Any], key: str) -> str:
        v = (s.get("en") or {}).get(key) or s.get(key) if is_en else s.get(key)
        return esc(str(v)) if v else missing

    def coe_badge(s: dict[str, Any]) -> str:
        if s.get("coe") == "confirmed":
            return f'<span class="badge b-green">{"COE confirmed" if is_en else "COE 可辦（confirmed）"}</span>'
        return f'<span class="badge b-amber">{"COE: check with school" if is_en else "COE 需向校方確認"}</span>'

    def status_badge(s: dict[str, Any]) -> str:
        label = sfield(s, "statusLabel")
        cls = "b-blue" if str(s.get("status") or "").startswith("open") else "b-gray"
        return f'<span class="badge {cls}">{label}</span>'

    def deadlines(s: dict[str, Any]) -> str:
        # Roy 2027-01-02：過去截止日不顯示；無未來日期時只推估月份並明示推估，不捏造精確日。
        today = datetime.now(timezone(timedelta(hours=9))).date()
        parsed = []
        for d in (s.get("deadlineDates") or []):
            if isinstance(d, str) and len(d) == 10:
                try:
                    parsed.append((date.fromisoformat(d), d))
                except ValueError:
                    pass
        future = [(dt, d) for dt, d in sorted(parsed) if dt >= today]
        if future:
            return "<br>".join(esc(format_deadline_date(s, d, is_en)) for _, d in future)
        if parsed:
            latest = max(dt for dt, _ in parsed)
            est_year = latest.year
            while date(est_year, latest.month, 1) <= today:
                est_year += 1
            if is_en:
                month_name = ["January", "February", "March", "April", "May", "June",
                              "July", "August", "September", "October", "November",
                              "December"][latest.month - 1]
                return (f'<span class="ej-est">Estimated: around {month_name} {est_year} '
                        f"(based on the previous round's month; not an official announcement)</span>")
            return f'<span class="ej-est">推估：約 {est_year} 年 {latest.month} 月（依上一輪月份推估，非官方公告）</span>'
        return "Deadline not announced yet" if is_en else "截止日未公告／整理中"

    def course_items(sid: str) -> str:
        courses = (curr.get(sid) or {}).get("courses") or []
        items = []
        for c in courses[:3]:
            orig = c.get("nameOriginal") or c.get("nameJa") or ""
            trans = c.get("nameEn") if is_en else c.get("nameZh")
            label = esc(str(orig)) + (f"（{esc(str(trans))}）" if trans and trans != orig else "")
            items.append(f"<li>{label}</li>")
        return "".join(items) or f"<li>{missing}</li>"

    def faculty_items(sid: str) -> str:
        profs = [p for p in ((fac.get(sid) or {}).get("faculty") or []) if p.get("papers")]
        profs.sort(key=lambda p: (-len(p.get("papers") or []), str(p.get("nameJa") or "")))
        items = []
        for p in profs[:2]:
            name = (p.get("nameEn") or p.get("nameJa")) if is_en else (p.get("nameJa") or p.get("nameEn"))
            field = p.get("field") or ""
            paper = (p.get("papers") or [{}])[0]
            ptitle = paper.get("titleEn") or paper.get("title") or ""
            year = paper.get("year") or ""
            url = paper.get("url") or ""
            plink = (f'<a href="{esc(str(url))}" target="_blank" rel="noopener noreferrer">{esc(str(ptitle))}</a>'
                     if url else esc(str(ptitle)))
            items.append(
                f"<li><strong>{esc(str(name or ''))}</strong>"
                + (f"（{esc(str(field))}）" if field and not is_en else "")
                + f"<br>{plink}" + (f"（{esc(str(year))}）" if year else "") + "</li>"
            )
        return "".join(items) or f"<li>{missing}</li>"

    def prep_count(sid: str) -> str:
        n = len((prep.get(sid) or {}).get("materials") or [])
        if not n:
            return missing
        return f"{n} items on the document checklist" if is_en else f"書類清單 {n} 項"

    L = {
        "demo_note": ("Fictional example personas for illustration only — no real user data. "
                      "Fit assessments are qualitative demos, not match scores. School tuition, deadlines, "
                      "COE/status badges, courses, faculty and papers below are generated from our database at build time."
                      if is_en else
                      "以下人物皆為虛構範例，僅供示範，不含任何真實使用者資料；契合度為定性示範，不是配對分數。"
                      "各校學費、截止日、COE／狀態徽章、課程、教授與論文皆於 build 時由本站資料庫生成，與主站同步。"),
        "steps": (["1 · Resume, de-identified", "2 · Compare 3 schools", "3 · Faculty & course match", "4 · Mock interview / alerts"]
                  if is_en else ["1 · 履歷去個資", "2 · 三校對照", "3 · 教授／課程配對", "4 · 模擬口試／訂閱提醒"]),
        "resume_h": "Step 1 · Sample resume" if is_en else "步驟 1 · 範例履歷",
        "resume_note": ("In the real workspace you paste text or upload a PDF/TXT; text is extracted in your browser and the original is never stored."
                        if is_en else "實際使用時在工作台貼上文字或上傳 PDF／TXT，瀏覽器端抽字、原文不儲存。"),
        "upload_h": "Upload example: input, process and result" if is_en else "上傳範例：輸入、流程與結果呈現",
        "upload_input_h": "Example text after upload / paste (de-identified)" if is_en else "上傳／貼上後的範例文字（已去個資）",
        "upload_process_h": "Process" if is_en else "處理流程",
        "upload_process": (["Upload a PDF/TXT or paste text in the prep workspace.", "Text is extracted in your browser; review and remove personal information (no de-identification code is assigned).", "Choose an optional target school and keywords, then generate research-topic directions.", "Read the result, compare schools, faculty and courses, and save the AI report if needed."] if is_en else ["在準備工作台上傳 PDF／TXT，或直接貼上經歷文字。", "瀏覽器端抽取文字；送出前自行檢查並刪除姓名、聯絡方式等個資（系統不另給去識別代號）。", "可選目標學校與關鍵字，產生研究主題方向。", "閱讀結果，對照學校、教授與課程；AI 報告可保存回顧。"]),
        "upload_result_h": "Example result presentation (static demo)" if is_en else "結果呈現範例（靜態示範）",
        "upload_result_note": ("This is a fictional static example of the output format, not a live AI run or a match score. The original resume text is not stored; only usage counts and AI reports may be saved." if is_en else "這是虛構人物的靜態輸出格式示範，不是即時 AI 執行結果，也不是配對分數。履歷原文不儲存；僅用量計數與 AI 報告可能保存。"),
        "upload_link": "Upload your resume in the prep workspace →" if is_en else "前往準備工作台上傳履歷 →",
        "examples_link": "Generate personalised examples (self-introduction / written-exam types / statement of purpose / research plan) →" if is_en else "依你的經歷產生個人化範例（口試自我介紹／書審題目／志望理由／研究計畫）→",
        "pick_h": "Step 2 · Three schools picked" if is_en else "步驟 2 · 選出的三校",
        "eval_h": "Step 3 · Evaluation" if is_en else "步驟 3 · 評估分析結果",
        "why": "Why this school" if is_en else "挑選理由",
        "topics": "Suggested research directions (demo)" if is_en else "AI 研究主題配對示範方向",
        "fit": "Qualitative fit (demo)" if is_en else "契合度說明（定性示範）",
        "gaps": "Preparation gaps" if is_en else "準備缺口",
        "courses": "Representative courses (official names)" if is_en else "代表課程（官方原名）",
        "faculty": "Related faculty & papers (audited data)" if is_en else "相關教授與代表論文（經稽核資料）",
        "tuition": "Tuition" if is_en else "學費",
        "deadline": "Application deadlines" if is_en else "出願截止日",
        "prep": "Documents" if is_en else "書類準備",
        "school": "School" if is_en else "學校",
        "meta": "Type / language" if is_en else "類型／語言",
        "coe": "Student visa (COE)" if is_en else "留學簽證（COE）",
        "status": "Status" if is_en else "當期狀態",
        "cta_h": "Step 4 · Your turn" if is_en else "步驟 4 · 換你上船",
        "cta": ("Bring your own resume to the prep workspace for research-topic matching and a mock interview, "
                "and subscribe to deadline alerts (T-30 / T-7 / T-1) so no round slips by."
                if is_en else
                "把你的履歷帶進申請準備工作台，做研究主題配對與模擬口試，並訂閱截止提醒（T-30／T-7／T-1），不再錯過任何一輪。"),
        "cta_prep": "Open the prep workspace →" if is_en else "開啟申請準備工作台 →",
        "cta_alerts": "Subscribe to free deadline alerts →" if is_en else "訂閱免費截止提醒 →",
        "cta_schools": "Compare all programs →" if is_en else "比較全部課程 →",
        "deep_h": "Step 3.5 · Deep dive: research matching, oral intro, essay examples" if is_en else "步驟 3.5 · 深化範例：研究配對前後、口試自我介紹、書審題目",
        "deep_before": "Before matching (resume only)" if is_en else "配對前（只有履歷時）",
        "deep_after": "After matching (narrowed direction)" if is_en else "配對後（收斂後的研究方向）",
        "deep_why": "Why this recommendation / trade-off" if is_en else "推薦原因與取捨",
        "deep_scenario": "Realistic hypothetical scenario" if is_en else "仿真實情境假設",
        "deep_oral": "Oral self-introduction sample (60–90 seconds)" if is_en else "口試自我介紹範例（60–90 秒）",
        "deep_followups": "Common follow-up questions & answer points" if is_en else "常見追問與回答要點",
        "deep_essays": "Document essay examples (common prompt types)" if is_en else "書審題目範例（常見題型）",
        "deep_essay_note": ("These are common prompt types for illustration, not any school's official prompts — always check the official application guidelines. All personas and scenarios are fictional." if is_en else "以下為常見題型示範，不是各校官方題目，出願前請以官方募集要項為準。人物與情境皆為虛構假設。"),
    }

    step_icons = [
        '<circle cx="20" cy="14" r="7"/><path d="M6 36c2-8 8-12 14-12s12 4 14 12"/>',
        '<rect x="6" y="8" width="8" height="28" rx="2"/><rect x="16" y="8" width="8" height="28" rx="2"/><rect x="26" y="8" width="8" height="28" rx="2"/>',
        '<circle cx="16" cy="16" r="9"/><path d="M23 23l10 10"/>',
        '<path d="M8 14h24v14H18l-7 6v-6H8z"/><path d="M14 20h12M14 25h8"/>',
    ]
    steps_html = "".join(
        f'<div class="ej-step"><svg viewBox="0 0 40 40" width="40" height="40" fill="none" '
        f'stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true">{icon}</svg><span>{esc(label)}</span></div>'
        + ('<div class="ej-arrow" aria-hidden="true">→</div>' if i < 3 else "")
        for i, (icon, label) in enumerate(zip(step_icons, L["steps"]))
    )

    tabs_html = "".join(
        f'<button type="button" class="ej-tab" data-persona="{p["key"]}" '
        f'aria-pressed="{"true" if i == 0 else "false"}">{esc(p["tab"][lk])}</button>'
        for i, p in enumerate(_EXAMPLE_PERSONAS)
    )

    sections = []
    for idx, p in enumerate(_EXAMPLE_PERSONAS):
        resume_rows = "".join(
            f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in p["resume"][lk]
        )
        upload_input = "\n".join(f"{k}：{v}" for k, v in p["resume"][lk])
        upload_process = "".join(f"<li>{esc(x)}</li>" for x in L["upload_process"])
        upload_result = "".join(
            f"<li><strong>{esc(entry['topics'][lk][0])}</strong> — {esc(entry['fit'][lk])}</li>"
            for entry in p["schools"] if entry["topics"][lk]
        )
        compare_rows = []
        cards = []
        for entry in p["schools"]:
            sid = entry["id"]
            s = schools.get(sid) or {}
            name = sfield(s, "name")
            if sid in PROGRAM_PAGE_IDS:
                name = f'<a href="{prefix}/programs/{esc(sid)}/">{name}</a>'
            compare_rows.append(
                f"<tr><td data-label=\"{L['school']}\"><strong>{name}</strong></td>"
                f"<td data-label=\"{L['meta']}\">{sfield(s, 'meta')}</td>"
                f"<td data-label=\"{L['tuition']}\">{sfield(s, 'tuitionText')}</td>"
                f"<td class=\"ej-deadline\" data-label=\"{L['deadline']}\">{deadlines(s)}</td>"
                f"<td data-label=\"{L['coe']}\">{coe_badge(s)}</td>"
                f"<td data-label=\"{L['status']}\">{status_badge(s)}</td></tr>"
            )
            topics = "".join(f"<li>{esc(t)}</li>" for t in entry["topics"][lk])
            cards.append(f"""
<div class="ej-card">
<h3>{name}</h3>
<p>{coe_badge(s)} {status_badge(s)}</p>
<p><strong>{L['why']}：</strong>{esc(entry['why'][lk])}</p>
<p><strong>{L['topics']}：</strong></p>
<ul>{topics}</ul>
<p><strong>{L['fit']}：</strong>{esc(entry['fit'][lk])}</p>
<p><strong>{L['gaps']}：</strong>{esc(entry['gaps'][lk])}</p>
<p><strong>{L['courses']}：</strong></p>
<ul>{course_items(sid)}</ul>
<p><strong>{L['faculty']}：</strong></p>
<ul>{faculty_items(sid)}</ul>
<p><strong>{L['tuition']}：</strong>{sfield(s, 'tuitionText')}<br>
<strong>{L['deadline']}：</strong>{deadlines(s)}<br>
<strong>{L['prep']}：</strong>{prep_count(sid)}</p>
</div>""")
        deep = (_EXAMPLE_DEEP.get(p["key"]) or {}).get(lk) or {}
        deep_html = ""
        if deep:
            followups = "".join(f"<li>{esc(x)}</li>" for x in deep.get("followups") or [])
            essays = "".join(
                f"<h4>{esc(t)}</h4><p>{esc(o)}</p><blockquote>{esc(sample)}</blockquote>"
                for t, o, sample in deep.get("essays") or []
            )
            deep_html = f"""
<h3>{L['deep_h']}</h3>
<div class="ej-card">
<p><strong>{L['deep_before']}：</strong>{esc(deep.get('before', ''))}</p>
<p><strong>{L['deep_after']}：</strong>{esc(deep.get('after', ''))}</p>
<p><strong>{L['deep_why']}：</strong>{esc(deep.get('why', ''))}</p>
<p><strong>{L['deep_scenario']}：</strong>{esc(deep.get('scenario', ''))}</p>
</div>
<div class="ej-card">
<h4>{L['deep_oral']}</h4>
<blockquote>{esc(deep.get('oral', ''))}</blockquote>
<p><strong>{L['deep_followups']}：</strong></p>
<ul>{followups}</ul>
</div>
<div class="ej-card">
<h4>{L['deep_essays']}</h4>
<p>{esc(L['deep_essay_note'])}</p>
{essays}
</div>"""
        hidden = "" if idx == 0 else " hidden"
        sections.append(f"""
<section class="ej-persona" id="persona-{p['key']}" data-persona="{p['key']}"{hidden}>
<h2>{esc(p['title'][lk])}</h2>
<p><img src="/assets/img/persona-{p['key']}.jpg" alt="{esc(p['title'][lk])}" loading="lazy" style="width:100%;max-height:360px;object-fit:cover;border-radius:12px"></p>
<h3>{L['resume_h']}</h3>
<div class="table-wrap article-table"><table class="pro-table"><tbody>{resume_rows}</tbody></table></div>
<p>{L['resume_note']}</p>
<div class="ej-card">
<h3>{L['upload_h']}</h3>
<p><a class="update-link" href="{prefix}/prep/#prep-research-section">{L['upload_link']}</a></p>
<p><a class="update-link" href="{prefix}/prep/#prep-examples-section">{L['examples_link']}</a></p>
<h4>{L['upload_input_h']}</h4>
<pre style="white-space:pre-wrap;word-break:break-word;background:var(--primary-light);border-radius:10px;padding:14px">{esc(upload_input)}</pre>
<h4>{L['upload_process_h']}</h4>
<ol>{upload_process}</ol>
<h4>{L['upload_result_h']}</h4>
<ul>{upload_result}</ul>
<p>{L['upload_result_note']}</p>
</div>
<h3>{L['pick_h']}</h3>
<div class="table-wrap article-table ej-compare-wrap"><table class="pro-table ej-compare">
<thead><tr><th>{L['school']}</th><th>{L['meta']}</th><th>{L['tuition']}</th><th>{L['deadline']}</th><th>{L['coe']}</th><th>{L['status']}</th></tr></thead>
<tbody>{''.join(compare_rows)}</tbody></table></div>
<h3>{L['eval_h']}</h3>
{''.join(cards)}
{deep_html}
</section>""")

    body = f"""
<style>
.ej-steps {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin:14px 0 18px; color:var(--primary); }}
.ej-step {{ display:flex; flex-direction:column; align-items:center; gap:4px; flex:1 1 120px; text-align:center;
  border:1px solid var(--border); border-radius:10px; padding:12px 8px; background:var(--primary-light); }}
.ej-step span {{ color:var(--text); font-size:0.85rem; font-weight:700; }}
.ej-arrow {{ color:var(--muted); font-weight:700; }}
.ej-tabs {{ display:flex; flex-wrap:wrap; gap:8px; margin:14px 0; }}
.ej-tab {{ border:1px solid var(--border); background:var(--card); color:var(--text); border-radius:999px;
  padding:10px 16px; font-size:0.92rem; font-weight:700; cursor:pointer; min-height:44px; }}
.ej-tab[aria-pressed="true"] {{ background:var(--primary); border-color:var(--primary); color:#fff; }}
.ej-card {{ border:1px solid var(--border); border-radius:12px; padding:16px 18px; margin-bottom:16px; background:var(--card); }}
.ej-card h3 {{ margin-bottom:8px; }}
.ej-note {{ background:var(--amber-bg); color:var(--amber-text); border-radius:10px; padding:12px 14px; font-size:0.9rem; }}
.ej-compare-wrap {{ overflow-x:auto; -webkit-overflow-scrolling:touch; }}
.ej-compare {{ min-width:840px; }}
.ej-compare th, .ej-compare td {{ vertical-align:top; }}
.ej-compare .ej-deadline {{ min-width:132px; white-space:nowrap; }}
.ej-compare .ej-deadline .ej-est {{ display:inline-block; min-width:160px; white-space:normal; }}
@media (max-width: 720px) {{
  .ej-compare {{ min-width:0; }}
  .ej-compare thead {{ display:none; }}
  .ej-compare, .ej-compare tbody, .ej-compare tr, .ej-compare td {{ display:block; width:100%; }}
  .ej-compare tr {{ border:1px solid var(--border); border-radius:12px; padding:10px 12px; margin-bottom:12px; background:var(--card); }}
  .ej-compare td {{ border:0; padding:6px 0; }}
  .ej-compare td::before {{ content:attr(data-label); display:block; font-size:0.78rem; font-weight:800; color:var(--muted); margin-bottom:2px; }}
  .ej-compare .ej-deadline {{ min-width:0; white-space:normal; }}
}}
@media (max-width: 560px) {{ .ej-arrow {{ display:none; }} .ej-step {{ flex-basis:42%; }} }}
</style>
<p class="ej-note">{esc(L['demo_note'])}</p>
<div class="ej-steps">{steps_html}</div>
<div class="ej-tabs" role="group" aria-label="{'Example personas' if is_en else '範例人物'}">{tabs_html}</div>
{''.join(sections)}
<h2>{L['cta_h']}</h2>
<p>{esc(L['cta'])}</p>
<p><a class="update-link" href="{prefix}/prep/">{L['cta_prep']}</a></p>
<p><a class="update-link" href="{prefix}/manage/">{L['cta_alerts']}</a></p>
<p><a class="update-link" href="{prefix}/">{L['cta_schools']}</a></p>
<script>
(function () {{
  var KEY = "mba_example_persona_v1";
  var tabs = document.querySelectorAll(".ej-tab");
  var sections = document.querySelectorAll(".ej-persona");
  function show(key) {{
    var found = false;
    sections.forEach(function (sec) {{
      var on = sec.getAttribute("data-persona") === key;
      sec.hidden = !on;
      if (on) found = true;
    }});
    if (!found) return;
    tabs.forEach(function (tab) {{
      tab.setAttribute("aria-pressed", tab.getAttribute("data-persona") === key ? "true" : "false");
    }});
    try {{ sessionStorage.setItem(KEY, key); }} catch (e) {{}}
  }}
  tabs.forEach(function (tab) {{
    tab.addEventListener("click", function () {{ show(tab.getAttribute("data-persona")); }});
  }});
  var initial = null;
  if (window.location.hash.indexOf("#persona-") === 0) initial = window.location.hash.slice(9);
  if (!initial) {{ try {{ initial = sessionStorage.getItem(KEY); }} catch (e) {{}} }}
  if (initial) show(initial);
}})();
</script>
"""
    if is_en:
        return render_article_shell(
            lang="en", en_path="/guides/example-journey/",
            zh_path="/zh-tw/guides/example-journey/",
            title="Example Journey: Sample Resume → 3 Schools → Evaluation | Japan MBA DB",
            description="Eight fictional applicants walk through resume import, picking three Japanese MBA/MOT programs, and reading the evaluation — with live tuition, deadlines, COE status, courses and faculty data.",
            h1="Example Journey: From Resume to Shortlist in One Minute",
            subtitle="Eight fictional personas, including applicants in their 40s from healthcare, supply chain, marketing and sustainability — each picks three programs and reads the evaluation.",
            updated=updated, body_html=body, disclaimer_html=disclaimer_html,
            assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
        )
    return render_article_shell(
        lang="zh-Hant", en_path="/guides/example-journey/",
        zh_path="/zh-tw/guides/example-journey/",
        title="範例旅程：範例履歷 → 選三校 → 評估分析結果 | Japan MBA DB",
        description="八位虛構申請者示範履歷匯入、挑選三間日本 MBA／MOT、閱讀評估結果的完整流程，學費、截止日、COE 狀態、課程與教授資料皆與主站同步。",
        h1="範例旅程：1 分鐘看懂從履歷到短名單",
        subtitle="八位虛構人物，包含 40 歲以上醫療、供應鏈、行銷與永續背景，各選三校並讀評估結果。",
        updated=updated, body_html=body, disclaimer_html=disclaimer_html,
        assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script,
    )
