#!/usr/bin/env python3
"""
Phase 3 雙語內容頁面產生器（COE 指南、免現場筆試比較、About / Methodology）
所有招生事實均嚴格來自 data/schools.json、data/excluded_schools.json 與官方來源。
"""

from __future__ import annotations

import html
from typing import Any

BASE_URL = "https://mba.vestential.com"


def render_top_nav(lang: str, active: str) -> str:
    if lang == "en":
        links = [
            ("home", "/", "Program Database"),
            ("coe", "/guides/japan-mba-student-visa-coe/", "COE Visa Guide"),
            ("exam", "/guides/japan-mba-no-written-exam/", "No Written Exam Guide"),
            ("about", "/about/", "About & Methodology"),
        ]
    else:
        links = [
            ("home", "/zh-tw/", "選校資料庫"),
            ("coe", "/zh-tw/guides/japan-mba-student-visa-coe/", "COE 留學簽證指南"),
            ("exam", "/zh-tw/guides/japan-mba-no-written-exam/", "免現場筆試比較"),
            ("about", "/zh-tw/about/", "關於與方法論"),
        ]
    items = "\n".join(
        f'        <a href="{href}"{" class=\"active\"" if key == active else ""}>{html.escape(label)}</a>'
        for key, href, label in links
    )
    return f'      <nav class="top-nav" aria-label="Primary Navigation">\n{items}\n      </nav>'


def render_article_shell(
    *,
    lang: str,
    active_nav: str,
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
) -> str:
    canonical = f"{BASE_URL}{en_path if lang == 'en' else zh_path}"
    en_url = f"{BASE_URL}{en_path}"
    zh_url = f"{BASE_URL}{zh_path}"
    en_active = " active" if lang == "en" else ""
    zh_active = " active" if lang == "zh-Hant" else ""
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
<div class="container">
  <header>
    <div class="header-top">
      <div class="header-title-wrap">
        <h1>{html.escape(h1)}</h1>
        <p>{html.escape(subtitle)}</p>
        <div class="header-meta">
          <span>{html.escape(updated_label)}</span>
          <span>{"2027 Academic Year Reference" if lang == "en" else "適用年度：2027 年度入學參考"}</span>
        </div>
{render_top_nav(lang, active_nav)}
      </div>
      <nav class="lang-switch" aria-label="Language Switcher">
        <a class="lang-btn{en_active}" href="{en_path}" hreflang="en">EN</a>
        <a class="lang-btn{zh_active}" href="{zh_path}" hreflang="zh-TW">繁中</a>
      </nav>
    </div>
  </header>

  <main class="article-wrap">
{body_html}
  </main>

  <footer class="disclaimer">
    {disclaimer_html}
  </footer>
</div>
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
<li>Return to the <a href="/">full searchable Japan MBA / MOT database</a>.</li>
</ul>
"""
        return render_article_shell(
            lang="en",
            active_nav="coe",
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
<li>返回 <a href="/zh-tw/">日本留學 MBA / MOT 選校資料庫首頁</a> 篩選所有學校。</li>
</ul>
"""
    return render_article_shell(
        lang="zh-Hant",
        active_nav="coe",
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
    )


def build_no_exam_guide(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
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
            active_nav="exam",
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
        active_nav="exam",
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
    )


def build_about_page(
    lang: str,
    schools_doc: dict[str, Any],
    assets_hash: str,
    disclaimer_html: str,
) -> str:
    updated = schools_doc.get("lastUpdated") or "2026-11-29"
    total = len(schools_doc.get("schools", []))

    if lang == "en":
        body = f"""
<h2>1. Why I Built This (From the Maintainer)</h2>
<p>I am applying to Japanese MBA programs myself. This database started as my own school-selection tool: I needed to know, program by program, which ones can actually sponsor a student visa (COE), which ones need no written exam, and when the deadlines fall — and that information was scattered across Japanese-only guideline PDFs. I built the crawler and this site to answer those questions for my own applications, and opened it up because every applicant I talked to ran into the same wall.</p>
<p>This is an independent personal project, not a study-abroad agency: no program pays to be listed, and the inclusion criteria below apply equally to the schools I am applying to. If you spot an error, you are helping me as much as every other reader — corrections are very welcome at the contact address below.</p>

<h2>2. Project Mission &amp; COE Inclusion Policy</h2>
<p><strong>Vestential MBA</strong> (<a href="https://mba.vestential.com/">mba.vestential.com</a>) is a bilingual, open-access database tracking <strong>{total} Japanese MBA and MOT programs</strong>. Our single strict inclusion criterion is <strong>Student Visa (COE) sponsorship eligibility</strong>: 100% online programs and non-COE evening/weekend tracks are explicitly excluded so overseas applicants do not waste time preparing ineligible applications.</p>

<h2>3. Data Collection &amp; Verification Pipeline</h2>
<ul>
<li><strong>Official University Sources</strong>: Every program entry links directly to the university's official admissions page or verified guideline PDF.</li>
<li><strong>Monthly Automated Crawl &amp; SHA-256 Change Detection</strong>: A scheduled crawler checks official pages on the 1st of each month and compares SHA-256 hashes to detect newly published admission guidelines.</li>
<li><strong>AI-Assisted Extraction + Human-in-the-Loop Review</strong>: Changed PDFs are parsed with Gemini multimodal models into structured bilingual JSON, followed by mandatory human Pull Request review before anything is published.</li>
<li><strong>Static Site Generation (SSG)</strong>: Verified JSON is compiled into static English (<code>/</code>) and Traditional Chinese (<code>/zh-tw/</code>) pages hosted on GitHub Pages with zero backend servers.</li>
</ul>

<h2>4. Data Integrity &amp; Regulatory References</h2>
<ul>
<li><strong>Unknown ≠ No</strong>: Any missing, null, or unconfirmed field is displayed as <em>Not confirmed</em>—never assumed to mean "No" or "Ineligible".</li>
<li><strong>Estimated Ratios</strong>: Where official entrance ratios are unavailable, reference estimates are clearly labeled and never fabricated.</li>
<li><strong>HSP &amp; PR Rules</strong>: Academic point caps (max 45 pts) are kept strictly distinct from HSP total points (70/80 pts). Permanent Residency guidance reflects the <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">ISA Oct 1, 2026 guideline revision</a>.</li>
</ul>

<h2>5. Third-Party Disclaimer &amp; Contact</h2>
<p>This website is an independent third-party compilation and is <strong>not endorsed by or affiliated with any Japanese university or the Immigration Services Agency of Japan</strong>. Always verify details against official university guidelines before applying, and consult a licensed Japanese <strong>Gyoseishoshi (Administrative Scrivener)</strong> for individual visa or legal advice.</p>
<p>For corrections, missing programs, or feedback, please email <a href="mailto:mba@vestential.com">mba@vestential.com</a>.</p>
"""
        return render_article_shell(
            lang="en",
            active_nav="about",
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
        )

    body = f"""
<h2>1. 站長的話：這是我做給自己用的資料庫</h2>
<p>我自己正在申請日本 MBA。這個資料庫最初是我個人的選校工具：我想逐間確認哪個學程真的能辦學生簽證（COE）、哪間免筆試、截止日是什麼時候，卻發現這些資訊散落在各校的日文募集要項 PDF 裡。我寫了爬蟲、做了這個站，先是為了自己的申請；開放給大家用，是因為身邊每位申請者都卡在同樣的問題上。</p>
<p>這是一個獨立的個人專案，不是留學代辦：沒有任何學校付費上架，下列收錄標準對我自己要申請的學校一體適用。若你發現資料有誤，你幫到的不只是其他讀者，也包括我——勘誤來信非常歡迎（聯絡方式見文末）。</p>

<h2>2. 專案目標與 COE 收錄紅線</h2>
<p><strong>Vestential MBA</strong>（<a href="https://mba.vestential.com/zh-tw/">mba.vestential.com</a>）是一個專為赴日留學規劃設計的雙語選校資料庫，目前收錄 <strong>{total} 個日本 MBA / MOT 學程</strong>。本專案以「<strong>能否合法申請日本留學簽證（COE）</strong>」作為核心收錄紅線，明確排除純線上通信制與不發放學生簽證的夜間／週末班。</p>

<h2>3. 資料取得、自動追蹤與人工審核流程</h2>
<ul>
<li><strong>官方來源為本</strong>：每筆學校資料皆附上大學官方招生入口網址，以各校當年度正式募集要項 PDF 為準。</li>
<li><strong>每月排程巡檢與 SHA-256 變更偵測</strong>：每月 1 日自動巡檢各校招生頁，透過 SHA-256 雜湊比對偵測簡章是否改版更新。</li>
<li><strong>Gemini AI 協助解析＋Human-in-the-loop 人工審核</strong>：僅針對有變動的簡章由 Gemini 解析為中英雙語結構化 JSON，並搭配科系防呆檢查，最終必須經維護者人工審核 Pull Request 才會發布上線。</li>
<li><strong>純靜態架構（SSG）</strong>：由建置腳本產生英文（<code>/</code>）與繁體中文（<code>/zh-tw/</code>）獨立靜態頁面託管於 GitHub Pages，無後端資料庫、不存放金鑰。</li>
</ul>

<h2>4. 資料可信度與法規更新原則</h2>
<ul>
<li><strong>Unknown ≠ No</strong>：任何無官方來源或尚未確認的欄位皆明確標示為「未確認」，絕不推測或自動轉為「否／不符合」。</li>
<li><strong>HSP 與永住規則版本管理</strong>：明確區分「學歷加分上限 45 分」與「HSP 總積分門檻（70/80 分）」，並依 <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">日本出入國在留管理廳 2026/10/01 永住許可指引改定</a> 標示適用申請期間。</li>
</ul>

<h2>5. 第三方免責聲明與聯絡方式</h2>
<p>本網站為第三方資訊整理專案，<strong>不代表任何日本大學或日本出入國在留管理廳之官方立場或背書</strong>。報考前請務必以各大學當年度正式募集要項為準；涉及具體簽證申請或法律文書代理，請諮詢日本持牌<strong>「行政書士」</strong>。</p>
<p>若發現任何資料勘誤或希望補充收錄課程，歡迎來信：<a href="mailto:mba@vestential.com">mba@vestential.com</a>。</p>
"""
    return render_article_shell(
        lang="zh-Hant",
        active_nav="about",
        en_path="/about/",
        zh_path="/zh-tw/about/",
        title="關於本專案與資料方法論｜日本 MBA／MOT 選校資料庫",
        description="了解 Vestential MBA 如何以 COE 資格為收錄紅線、透過 SHA-256 追蹤官方簡章 PDF，並結合人工審核 PR 維護雙語選校資料。",
        h1="關於本專案與資料方法論（Methodology）",
        subtitle="說明資料來源、SHA-256 變更偵測、人工審核流程與法規更新基準。",
        updated=updated,
        body_html=body,
        disclaimer_html=disclaimer_html,
        assets_hash=assets_hash,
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
)


def is_program_complete(school: dict[str, Any]) -> bool:
    """檢查學校資料是否足夠完整，才生成獨立 Programmatic SEO 專頁。"""
    required = ("id", "name", "meta", "deadline", "examText", "coeText", "tuitionText", "hspDetail", "focus", "sourceUrl")
    en = school.get("en") or {}
    return all(bool(str(school.get(k) or "").strip()) for k in required) and all(
        bool(str(en.get(k) or "").strip()) for k in ("name", "meta", "deadline", "examText", "coeText", "tuitionText", "hspDetail", "focus")
    )


def build_program_page(
    school: dict[str, Any],
    all_schools: list[dict[str, Any]],
    lang: str,
    assets_hash: str,
    disclaimer_html: str,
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

    page_others = [o for o in all_schools if o["id"] in PROGRAM_PAGE_IDS and o["id"] != sid]
    # Related 最多 5 間：同授課語言優先，其次高度人才指定校；同順位維持資料原始順序。
    page_others.sort(key=lambda o: (o.get("lang") != school.get("lang"), o.get("designated") != "yes"))
    others = page_others[:5]
    related_links = "\n".join(
        f'<li><a href="{("/programs/" if lang == "en" else "/zh-tw/programs/")}{o["id"]}/">{html.escape(_field(o, "name", lang))}</a> — {html.escape(_field(o, "meta", lang))}</li>'
        for o in others
    )

    if lang == "en":
        track_desc = (
            "Working professionals only"
            if school.get("applicantTrack") == "working_only"
            else "Both working professionals and general/fresh graduates (requirements vary by track)"
        )
        body = f"""
<h2>1. Program Overview</h2>
<p><strong>{html.escape(name)}</strong> ({html.escape(meta)}). Core curriculum focus: {html.escape(focus)}.</p>

<h2>2. Admission Requirements &amp; Applicant Tracks</h2>
<p><strong>Eligible Tracks:</strong> {html.escape(track_desc)}. Estimated historical ratio: {html.escape(ratio)}.</p>

<h2>3. Application Period &amp; Current Status</h2>
<p><strong>Status:</strong> {html.escape(status_label)}<br /><strong>Schedule:</strong> {html.escape(deadline)}</p>

<h2>4. Examination &amp; Interview Format</h2>
<p>{html.escape(exam_text)}</p>

<h2>5. Teaching Language</h2>
<p>{html.escape(teach_lang)}</p>

<h2>6. Estimated Total Tuition</h2>
<p><strong>{html.escape(tuition)}</strong> (verify latest enrollment &amp; facility fees in the official guidelines).</p>

<h2>7. Student Visa (COE) Eligibility</h2>
<p>{html.escape(coe_text)}</p>

<h2>8. Highly Skilled Professional (HSP) Points &amp; PR Reference</h2>
<p><strong>Academic Points Reference:</strong> {html.escape(hsp_detail)}. Note: Academic points (max 45 pts) are one component of the 70/80-pt HSP total score. Permanent Residency filings follow the <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">ISA Oct 1, 2026 revised PR guidelines</a> (applied by filing period through Mar 31, 2027 and Apr 1, 2027 onward). See <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">ISA HSP Q&amp;A</a>.</p>

<h2>9. Official Sources</h2>
<p><a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(src)} ↗</a></p>

<h2>10. Last Verified</h2>
<p>{html.escape(last_verified)} (compiled from official university admission guidelines).</p>

<h2>11. Related Programs</h2>
<ul>
{related_links}
<li><a href="/">Compare all 28 COE-eligible programs on the main database</a></li>
<li><a href="/guides/japan-mba-student-visa-coe/">Japan MBA Student Visa (COE) Eligibility Guide</a></li>
</ul>
"""
        return render_article_shell(
            lang="en",
            active_nav="home",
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
        )

    track_desc_zh = (
        "僅限具實務工作經驗之社會人"
        if school.get("applicantTrack") == "working_only"
        else "同時開放社會人與一般／進學者報考（各組選考科目不同）"
    )
    body = f"""
<h2>1. 學程總覽（Program Overview）</h2>
<p><strong>{html.escape(name)}</strong>（{html.escape(meta)}）。核心課程方向：{html.escape(focus)}。</p>

<h2>2. 報考身分與申請門檻（Admission Requirements）</h2>
<p><strong>適用身分：</strong>{html.escape(track_desc_zh)}。歷史／推估倍率：{html.escape(ratio)}。</p>

<h2>3. 出願期限與當期狀態（Application Period）</h2>
<p><strong>狀態：</strong>{html.escape(status_label)}<br /><strong>時程摘要：</strong>{html.escape(deadline)}</p>

<h2>4. 選考方式與筆試／面試（Examination &amp; Interview）</h2>
<p>{html.escape(exam_text)}</p>

<h2>5. 授課語言（Teaching Language）</h2>
<p>{html.escape(teach_lang)}</p>

<h2>6. 預估總學費（Tuition）</h2>
<p><strong>{html.escape(tuition)}</strong>（實際學雜費與入學金請以當年度官方募集要項為準）。</p>

<h2>7. 留學簽證（COE）申請資格</h2>
<p>{html.escape(coe_text)}</p>

<h2>8. 高度人才（HSP）學歷積分與永住規則參考</h2>
<p><strong>學歷加分參考：</strong>{html.escape(hsp_detail)}。請注意 45 分為「學歷單項上限」，並非 HSP 70／80 分總積分門檻。永住申請須依 <a href="https://www.moj.go.jp/isa/10_00279.html" target="_blank" rel="noopener noreferrer">出入國在留管理廳 2026/10/01 永住指引改定</a> 之申請期間判定，並可對照 <a href="https://www.moj.go.jp/isa/applications/resources/newimmiact_3_qa.html" target="_blank" rel="noopener noreferrer">官方 HSP Q&amp;A（2026/04）</a>。</p>

<h2>9. 官方資料來源（Official Sources）</h2>
<p><a href="{html.escape(src)}" target="_blank" rel="noopener noreferrer">{html.escape(src)} ↗</a></p>

<h2>10. 最後核實日期（Last Verified）</h2>
<p>{html.escape(last_verified)}（依據大學官方最新招生簡章整理）。</p>

<h2>11. 相關推薦學程與指南（Related Programs）</h2>
<ul>
{related_links}
<li><a href="/zh-tw/">返回選校資料庫比較全部 28 所可辦 COE 學校</a></li>
<li><a href="/zh-tw/guides/japan-mba-student-visa-coe/">日本 MBA / MOT 留學簽證（COE）申請條件指南</a></li>
</ul>
"""
    return render_article_shell(
        lang="zh-Hant",
        active_nav="home",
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
    )

