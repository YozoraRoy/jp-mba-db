#!/usr/bin/env python3
"""Issue #131：獎學金頁模板（structured restrictions + 資格篩選器）。

單一資料基準：data/scholarships.json 的 structured.limits / warnings / filter。
接線方式（content_pages.py 內以 shim 取代舊 build_scholarships_page）：
    def build_scholarships_page(lang, scholarships_doc, assets_hash, disclaimer_html, updated, topbar_html="", auth_script=""):
        from scholarships_page import build_scholarships_page as _build
        return _build(lang, scholarships_doc, assets_hash, disclaimer_html, updated,
                      topbar_html=topbar_html, auth_script=auth_script,
                      render_article_shell=render_article_shell)
本模組由 #131 PR 新增，content_pages.py 已以 shim 接線至本模組
（build_site.py 既有 import 與呼叫不變），rebuild 會生成本模板的頁面。
"""

from __future__ import annotations

import html


# Issue #127/#131：獎學金獨立頁（data/scholarships.json structured limits 為單一基準）
def build_scholarships_page(lang, scholarships_doc, assets_hash, disclaimer_html, updated, topbar_html="", auth_script="", render_article_shell=None):
    if render_article_shell is None:
        from content_pages import render_article_shell
    is_en = lang == "en"
    items = (scholarships_doc or {}).get("scholarships") or []
    tier_label = {"general-mba": ("Generally applicable", "通用型"), "conditional-mba": ("Conditional", "有條件適用"), "mostly-ineligible": ("Mostly ineligible for MBA — check carefully", "MBA 多半不適用，請特別注意")}
    field_labels = [("age", "Age limit", "年齡限制"), ("nationality", "Nationality", "國籍"), ("region", "Residence / application region", "居住／申請區域"), ("schoolCourse", "Eligible schools / course types", "適用學校／課程類型"), ("country", "Destination country", "適用國家"), ("degree", "Degree level", "學位"), ("language", "Language / academic thresholds", "語言／學業門檻"), ("application", "Recommendation / application route", "推薦／申請方式"), ("mbaApplicability", "MBA/MOT applicability", "MBA/MOT 適用性")]
    cards = []
    filter_data = {}
    for it in items:
        en = it.get("en") or {}
        structured = it.get("structured") or {}
        limits = structured.get("limits") or {}
        if isinstance(structured.get("filter"), dict):
            filter_data[it.get("id") or ""] = structured["filter"]
        name = (en.get("name") if is_en else None) or it.get("name") or ""
        amt = (en.get("amount") if is_en else None) or it.get("amount") or ""
        cad = (en.get("cadenceText") if is_en else None) or it.get("cadenceText") or ""
        tier = tier_label.get(it.get("applicabilityTier"), ("", ""))[0 if is_en else 1]
        warn = ' style="border-left:4px solid #b45309;padding-left:12px"' if it.get("applicabilityTier") == "mostly-ineligible" else ""
        url = it.get("officialUrl") or ""
        link = f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{"Official page ↗" if is_en else "官方頁 ↗"}</a>' if url.startswith("https://") else ""
        rows = []
        for key, label_en, label_zh in field_labels:
            field = limits.get(key) or {}
            value = field.get("en" if is_en else "zh") or ""
            if not value:
                value = "Not published in official guidelines" if is_en else "官方未公布"
            ref = field.get("ref") or ""
            ref_html = f' <span class="schol-ref">({html.escape(ref)})</span>' if ref else ""
            rows.append(f'<div class="schol-row"><dt>{html.escape(label_en if is_en else label_zh)}</dt><dd>{html.escape(value)}{ref_html}</dd></div>')
        rows.append(f'<div class="schol-row"><dt>{"Amount / period" if is_en else "金額／期間"}</dt><dd>{html.escape(amt)}</dd></div>')
        rows.append(f'<div class="schol-row"><dt>{"Deadline / annual rhythm" if is_en else "截止／年度節奏"}</dt><dd>{html.escape(cad)}</dd></div>')
        source = structured.get("source") or {}
        source_url = source.get("url") or ""
        source_text = source.get("en" if is_en else "zh") or ""
        if source_text:
            source_html = f'<a href="{html.escape(source_url)}" target="_blank" rel="noopener noreferrer">{html.escape(source_text)} ↗</a>' if source_url.startswith("https://") else html.escape(source_text)
            rows.append(f'<div class="schol-row"><dt>{"Official source checked" if is_en else "查證來源"}</dt><dd>{source_html}</dd></div>')
        warnings = "".join(
            f'<p class="schol-warning" role="note"><strong>{"⚠ Please note: " if is_en else "⚠ 注意："}</strong>{html.escape(w.get("en" if is_en else "zh") or "")}</p>'
            for w in (structured.get("warnings") or []) if isinstance(w, dict) and (w.get("en" if is_en else "zh"))
        )
        cards.append(
            f'<section{warn} data-scholarship-id="{html.escape(str(it.get("id") or ""))}"><h2>{html.escape(name)}</h2>'
            f'<p><strong>{html.escape(tier)}</strong></p>'
            f'<div class="schol-verdict" data-verdict hidden></div>{warnings}'
            f'<dl class="schol-limits">{"".join(rows)}</dl>'
            f'<p>{link} · {"Checked" if is_en else "查證日"} {html.escape(str(it.get("lastVerified") or ""))}</p></section>'
        )
    checked = str((scholarships_doc or {}).get("updatedAt") or "")
    intro = ("<p>Scholarships Taiwan-based applicants to Japanese MBA/MOT programs may be able to use, compiled from official sources. Eligibility, amounts and deadlines change yearly — always confirm on the official page. Note: MEXT government scholarships require nationality of a country with diplomatic relations with Japan, so Taiwan applicants generally use the Japan–Taiwan Exchange Association route instead. School-specific scholarships and recommendation slots: check each school's latest official announcements. Restrictions below are structured field by field from the official guideline PDFs (page or section cited); anything not stated is marked as not published, never inferred.</p>" if is_en else "<p>整理台灣申請者報考日本 MBA/MOT 可能用到的獎學金，依官方來源查證。資格、金額與期限每年可能變動，申請前請以官方頁為準。注意：MEXT 國費留學須具與日本有邦交國國籍，台灣籍一般改走日本台灣交流協會獎學金。校內專屬獎學金與推薦名額請以該校最新官網公告為準。以下限制條件依官方募集要項 PDF 逐欄結構化（附頁碼或章節），未明文者標「官方未公布」，不推定。</p>")
    labels = {
        "title": "Eligibility filter" if is_en else "資格篩選器",
        "hint": "Enter your age, nationality and course type to see, for each scholarship, whether you appear eligible, ineligible, or need to confirm — with the reason. This is a guide only; the official guideline decides." if is_en else "輸入年齡、國籍與課程類型，即時顯示每項獎學金符合／不符合／需確認與原因。僅供初步判斷，以官方要項為準。",
        "age": "Your age" if is_en else "你的年齡",
        "nationality": "Nationality" if is_en else "國籍",
        "course": "Course type" if is_en else "課程類型",
        "any": "— not specified —" if is_en else "— 未指定 —",
        "clear": "Clear" if is_en else "清除",
        "eligible": "Eligible" if is_en else "符合",
        "ineligible": "Ineligible" if is_en else "不符合",
        "unknown": "Needs confirmation" if is_en else "需確認",
        "ageLabel": "Age" if is_en else "年齡",
        "nationalityLabel": "Nationality" if is_en else "國籍",
        "courseLabel": "Course type" if is_en else "課程類型",
    }
    nat_options = [("taiwan", "Taiwan (ROC)" if is_en else "台灣籍（中華民國）"), ("dualJapan", "Taiwan + Japan dual" if is_en else "台灣＋日本雙重國籍"), ("asiaOther", "Other Asian" if is_en else "亞洲其他國籍"), ("nonAsia", "Non-Asian" if is_en else "非亞洲國籍")]
    course_options = [("professional", "Professional graduate (MBA/MOT)" if is_en else "專門職大學院（MBA/MOT）"), ("generalMaster", "General master's" if is_en else "一般修士"), ("eveningWeekend", "Evening / weekend" if is_en else "夜間／週末"), ("doctoral", "Doctoral" if is_en else "博士")]
    def options(pairs):
        return f'<option value="">{html.escape(labels["any"])}</option>' + "".join(f'<option value="{k}">{html.escape(v)}</option>' for k, v in pairs)
    filter_html = (
        '<style>'
        '.schol-filter{box-sizing:border-box;border:1px solid #cbd5e1;border-radius:10px;padding:14px;margin:14px 0;background:#f8fafc}'
        '.schol-filter *{box-sizing:border-box}.schol-filter-grid{display:grid;grid-template-columns:1fr;gap:10px}'
        '@media(min-width:640px){.schol-filter-grid{grid-template-columns:repeat(3,1fr)}}'
        '.schol-filter label{display:block;font-weight:600;font-size:.9rem}.schol-filter input,.schol-filter select{width:100%;max-width:100%;margin-top:4px;padding:8px;border:1px solid #94a3b8;border-radius:6px;font-size:1rem;background:#fff;color:#0f172a}'
        '.schol-filter button{margin-top:10px;padding:7px 16px;border:1px solid #94a3b8;border-radius:6px;background:#fff;color:#0f172a;cursor:pointer}'
        '.schol-limits{margin:10px 0}.schol-row{display:grid;grid-template-columns:1fr;gap:2px;padding:7px 0;border-bottom:1px solid #e2e8f0}'
        '@media(min-width:640px){.schol-row{grid-template-columns:11em 1fr;gap:12px}}'
        '.schol-row dt{font-weight:700;color:#0f172a}.schol-row dd{margin:0;color:#334155;overflow-wrap:anywhere}'
        '.schol-ref{color:#64748b;font-size:.85em}.schol-warning{border-left:4px solid #b45309;background:#fffbeb;padding:9px 12px;color:#92400e}'
        '.schol-verdict{border-radius:8px;padding:9px 12px;margin:8px 0}.schol-verdict ul{margin:6px 0 0 18px}'
        '.schol-verdict-eligible{background:#ecfdf5;color:#065f46}.schol-verdict-ineligible{background:#fef2f2;color:#991b1b}.schol-verdict-unknown{background:#fffbeb;color:#92400e}'
        '</style>'
        f'<div class="schol-filter"><h2>{html.escape(labels["title"])}</h2><p>{html.escape(labels["hint"])}</p>'
        '<div class="schol-filter-grid">'
        f'<label>{html.escape(labels["age"])}<input type="number" id="schol-age" min="0" max="120" inputmode="numeric" /></label>'
        f'<label>{html.escape(labels["nationality"])}<select id="schol-nationality">{options(nat_options)}</select></label>'
        f'<label>{html.escape(labels["course"])}<select id="schol-course">{options(course_options)}</select></label>'
        '</div>'
        f'<button type="button" id="schol-clear">{html.escape(labels["clear"])}</button> '
        '<span id="schol-summary" aria-live="polite"></span></div>'
    )
    import json as _json
    colon = ": " if is_en else "："
    script = (
        '<script>(function(){'
        f'var DATA={_json.dumps(filter_data, ensure_ascii=False).replace("</", "<" + chr(92) + "/")};'
        f'var L={_json.dumps(labels, ensure_ascii=False)};'
        f'var LANG={_json.dumps("en" if is_en else "zh")};'
        'var ageEl=document.getElementById("schol-age"),natEl=document.getElementById("schol-nationality"),courseEl=document.getElementById("schol-course"),sumEl=document.getElementById("schol-summary");'
        'function ageVerdict(rule,age){if(rule==="unknown")return"unknown";var m;'
        'if(m=/^under-(\\d+)$/.exec(rule))return age<+m[1]?"eligible":"ineligible";'
        'if(m=/^at-most-(\\d+)-childbirth$/.exec(rule))return age<=+m[1]?"eligible":"unknown";'
        'if(m=/^at-most-(\\d+)$/.exec(rule))return age<=+m[1]?"eligible":"ineligible";return"unknown";}'
        'function run(){var age=ageEl.value===""?null:+ageEl.value,nat=natEl.value,course=courseEl.value;'
        'if(age!==null&&(isNaN(age)||age<0))age=null;'
        'var counts={eligible:0,ineligible:0,unknown:0},active=(age!==null&&!isNaN(age))||nat||course;'
        'document.querySelectorAll("[data-scholarship-id]").forEach(function(sec){'
        'var f=DATA[sec.getAttribute("data-scholarship-id")],box=sec.querySelector("[data-verdict]");'
        'if(!f||!active){box.hidden=true;box.innerHTML="";return;}var parts=[];'
        'if(age!==null&&!isNaN(age)&&f.age)parts.push([L.ageLabel,ageVerdict(f.age.rule,age),f.age[LANG]]);'
        'if(nat&&f.nationality)parts.push([L.nationalityLabel,f.nationality[nat]||"unknown",f.nationality[LANG]]);'
        'if(course&&f.course&&f.course[course])parts.push([L.courseLabel,f.course[course].verdict,f.course[course][LANG]]);'
        'var overall=parts.some(function(p){return p[1]==="ineligible";})?"ineligible":parts.some(function(p){return p[1]==="unknown";})?"unknown":"eligible";'
        'counts[overall]++;box.hidden=false;box.className="schol-verdict schol-verdict-"+overall;'
        f'box.innerHTML="<strong>"+L[overall]+"</strong><ul>"+parts.map(function(p){{return"<li>"+p[0]+"{colon}"+L[p[1]]+" — "+p[2]+"</li>";}}).join("")+"</ul>";}});'
        'sumEl.textContent=active?(L.eligible+" "+counts.eligible+" · "+L.ineligible+" "+counts.ineligible+" · "+L.unknown+" "+counts.unknown):"";}'
        '[ageEl,natEl,courseEl].forEach(function(el){el.addEventListener("input",run);el.addEventListener("change",run);});'
        'document.getElementById("schol-clear").addEventListener("click",function(){ageEl.value="";natEl.value="";courseEl.value="";run();});'
        '})();</script>'
    )
    body = intro + filter_html + "".join(cards) + script
    return render_article_shell(lang=lang, en_path="/scholarships/", zh_path="/zh-tw/scholarships/", title=("Scholarships for Japan MBA/MOT Applicants from Taiwan" if is_en else "日本 MBA/MOT 獎學金整理（台灣申請者）"), description=("Official-source scholarships for Taiwan applicants to Japanese MBA/MOT programs: structured age, nationality and course-type restrictions with an eligibility filter." if is_en else "台灣申請者可用的日本 MBA/MOT 獎學金：年齡、國籍、課程類型限制結構化呈現，附資格篩選器。"), h1=("Scholarships" if is_en else "獎學金申請整理"), subtitle=(f"Official sources · checked {checked}" if is_en and checked else "Official sources" if is_en else f"官方來源查證・{checked}" if checked else "官方來源查證"), updated=updated, body_html=body, disclaimer_html=disclaimer_html, assets_hash=assets_hash, topbar_html=topbar_html, auth_script=auth_script)
