#!/usr/bin/env python3
"""
自動化 SEO 與部署安全驗證腳本（第 15 節）
檢查項目：
1. CNAME 存在且內容為 mba.vestential.com
2. 所有已發布頁面之 Canonical、Hreflang 互相對應、HTTPS 網址、H1 與 Description
3. 雙語首頁 SSG 預先輸出完整學校資料、無 Date.now()、不依賴 localStorage
4. JSON 唯一性、中英文欄位對應、Unknown ≠ No 規則
5. Sitemap XML 格式、無重複 URL、結尾斜線一致、與 Canonical 吻合
6. Issue #19 Phase 4：/manage/ 訂閱管理頁為 noindex、不在 sitemap、不含 localStorage / Date.now()
7. Issue #31 後續：靜態 JS（assets/js）亦不得含 localStorage / Date.now()
   （外抽的 subscription.js 不在 HTML 內，需另外掃描）
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE_URL = "https://mba.vestential.com"

PAGE_PAIRS = [
    ("index.html", "zh-tw/index.html", "/", "/zh-tw/"),
    ("guides/japan-mba-student-visa-coe/index.html", "zh-tw/guides/japan-mba-student-visa-coe/index.html", "/guides/japan-mba-student-visa-coe/", "/zh-tw/guides/japan-mba-student-visa-coe/"),
    ("guides/japan-mba-no-written-exam/index.html", "zh-tw/guides/japan-mba-no-written-exam/index.html", "/guides/japan-mba-no-written-exam/", "/zh-tw/guides/japan-mba-no-written-exam/"),
    ("about/index.html", "zh-tw/about/index.html", "/about/", "/zh-tw/about/"),
    ("tools/hsp-calculator/index.html", "zh-tw/tools/hsp-calculator/index.html", "/tools/hsp-calculator/", "/zh-tw/tools/hsp-calculator/"),
    # Issue #49：雙語更新日誌（公開可索引，公開頁數 68 → 70）。
    ("updates/index.html", "zh-tw/updates/index.html", "/updates/", "/zh-tw/updates/"),
    ("pro/index.html", "zh-tw/pro/index.html", "/pro/", "/zh-tw/pro/"),
    ("guides/japan-mba-application-timeline/index.html", "zh-tw/guides/japan-mba-application-timeline/index.html", "/guides/japan-mba-application-timeline/", "/zh-tw/guides/japan-mba-application-timeline/"),
    ("guides/english-mba-japan/index.html", "zh-tw/guides/english-mba-japan/index.html", "/guides/english-mba-japan/", "/zh-tw/guides/english-mba-japan/"),
    ("guides/tuition-ranking/index.html", "zh-tw/guides/tuition-ranking/index.html", "/guides/tuition-ranking/", "/zh-tw/guides/tuition-ranking/"),
    ("guides/coe-student-visa/index.html", "zh-tw/guides/coe-student-visa/index.html", "/guides/coe-student-visa/", "/zh-tw/guides/coe-student-visa/"),
    ("guides/mot-vs-mba-japan/index.html", "zh-tw/guides/mot-vs-mba-japan/index.html", "/guides/mot-vs-mba-japan/", "/zh-tw/guides/mot-vs-mba-japan/"),
    ("guides/japan-mba-hsp-points/index.html", "zh-tw/guides/japan-mba-hsp-points/index.html", "/guides/japan-mba-hsp-points/", "/zh-tw/guides/japan-mba-hsp-points/"),
    ("guides/tokyo-mba-japan/index.html", "zh-tw/guides/tokyo-mba-japan/index.html", "/guides/tokyo-mba-japan/", "/zh-tw/guides/tokyo-mba-japan/"),
    # Issue #100：範例圖文介紹頁（公開頁數 116 → 118）。
    ("guides/example-journey/index.html", "zh-tw/guides/example-journey/index.html", "/guides/example-journey/", "/zh-tw/guides/example-journey/"),
    ("guides/admission-events/index.html", "zh-tw/guides/admission-events/index.html", "/guides/admission-events/", "/zh-tw/guides/admission-events/"),
    ("scholarships/index.html", "zh-tw/scholarships/index.html", "/scholarships/", "/zh-tw/scholarships/"),
]

# Program 專頁清單以 content_pages.PROGRAM_PAGE_IDS 為唯一來源，自動追隨增減。
sys.path.insert(0, str(ROOT / "scripts"))
from content_pages import PROGRAM_PAGE_IDS  # noqa: E402

PAGE_PAIRS += [
    (
        f"programs/{pid}/index.html",
        f"zh-tw/programs/{pid}/index.html",
        f"/programs/{pid}/",
        f"/zh-tw/programs/{pid}/",
    )
    for pid in PROGRAM_PAGE_IDS
]

# Issue #19 Phase 4：訂閱管理頁必須 noindex 且不得列入 sitemap。
# Issue #23 Phase 1：申請準備工作台 /prep/ 同樣處理。
# 刻意不加入 PAGE_PAIRS（否則會破壞 sitemap.xml 數量比對），改由獨立檢查段驗證。
NOINDEX_PAGES = ["manage/index.html", "zh-tw/manage/index.html", "prep/index.html", "zh-tw/prep/index.html"]


def check_page(file_rel: str, expected_lang: str, en_url: str, zh_url: str, own_url: str) -> None:
    p = ROOT / file_rel
    assert p.exists(), f"缺少頁面：{file_rel}"
    html_str = p.read_text(encoding="utf-8")
    assert f'<html lang="{expected_lang}"' in html_str, f"{file_rel} 語系屬性錯誤"
    assert f'<link rel="canonical" href="{own_url}"' in html_str, f"{file_rel} Canonical 錯誤"
    assert f'<link rel="alternate" hreflang="en" href="{en_url}"' in html_str, f"{file_rel} 缺 en hreflang"
    assert f'<link rel="alternate" hreflang="zh-TW" href="{zh_url}"' in html_str, f"{file_rel} 缺 zh-TW hreflang"
    assert f'<link rel="alternate" hreflang="x-default" href="{en_url}"' in html_str, f"{file_rel} 缺 x-default hreflang"
    assert "<h1>" in html_str and "</h1>" in html_str, f"{file_rel} 缺 H1"
    assert '<meta name="description"' in html_str, f"{file_rel} 缺 Meta Description"
    assert "og:image" not in html_str, f"{file_rel} 不應設假 og:image"
    assert "localStorage" not in html_str, f"{file_rel} 不應依賴 localStorage"
    assert "Date.now()" not in html_str, f"{file_rel} 不應使用 Date.now()"


def check_noindex_page(file_rel: str, sitemap_locs: list[str]) -> None:
    """Issue #19 Phase 4：驗證 noindex 訂閱管理頁（存在、noindex、不在 sitemap、無禁用的前端 API）。"""
    p = ROOT / file_rel
    assert p.exists(), f"缺少 noindex 頁面：{file_rel}"
    html_str = p.read_text(encoding="utf-8")
    assert '<meta name="robots" content="noindex, nofollow" />' in html_str, f"{file_rel} 缺 noindex, nofollow"
    assert "localStorage" not in html_str, f"{file_rel} 不應依賴 localStorage"
    assert "Date.now()" not in html_str, f"{file_rel} 不應使用 Date.now()"
    url_path = "/".join(file_rel.split("/")[:-1])
    assert f"{BASE_URL}/{url_path}/" not in sitemap_locs, f"{file_rel} 不應列入 sitemap.xml"


def main() -> int:
    # 1. CNAME 與檔案安全
    cname = ROOT / "CNAME"
    assert cname.exists(), "缺少 CNAME"
    assert cname.read_text(encoding="utf-8").strip() == "mba.vestential.com", "CNAME 內容被竄改"

    # 2. JSON 檢查
    schools_doc = json.loads((ROOT / "data" / "schools.json").read_text(encoding="utf-8"))
    schools = schools_doc.get("schools", [])
    ids = [s["id"] for s in schools]
    assert len(ids) == len(set(ids)) and len(ids) >= 28, "學校 ID 重複或數量異常"
    for s in schools:
        assert isinstance(s.get("en"), dict) and s["en"].get("name"), f"{s['id']} 缺少英文欄位"
        assert s.get("sourceUrl", "").startswith("https://"), f"{s['id']} 缺少 HTTPS 官方來源"
        assert s.get("coe") in ("confirmed", "check"), f"{s['id']} COE 狀態不合法"

    excluded_doc = json.loads((ROOT / "data" / "excluded_schools.json").read_text(encoding="utf-8"))
    assert len(excluded_doc.get("excluded", [])) >= 7, "excluded_schools.json 資料異常"

    # 3. 雙語頁面 Hreflang / Canonical / HTML 檢查
    expected_sitemap_urls: list[str] = []
    for en_rel, zh_rel, en_path, zh_path in PAGE_PAIRS:
        en_url = f"{BASE_URL}{en_path}"
        zh_url = f"{BASE_URL}{zh_path}"
        check_page(en_rel, "en", en_url, zh_url, en_url)
        check_page(zh_rel, "zh-Hant", en_url, zh_url, zh_url)
        expected_sitemap_urls.extend([en_url, zh_url])

    # 4. 首頁 SSG 預先輸出檢查
    for home_rel in ("index.html", "zh-tw/index.html"):
        home_html = (ROOT / home_rel).read_text(encoding="utf-8")
        row_count = len(re.findall(r'<tr data-school-id="', home_html))
        assert row_count == len(schools), f"{home_rel} 預渲染筆數 ({row_count}) 與 JSON ({len(schools)}) 不符"
        assert "newimmiact_3_index.html" in home_html and "10_00279.html" in home_html, f"{home_rel} 缺 HSP/PR 官方來源"

    # 5. robots.txt & sitemap.xml 檢查
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8")
    assert f"Sitemap: {BASE_URL}/sitemap.xml" in robots, "robots.txt 異常"

    sitemap_str = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    tree = ET.fromstring(sitemap_str)
    locs = [el.text for el in tree.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert len(locs) == len(set(locs)) == len(expected_sitemap_urls), f"sitemap URL 數量或重複異常: {len(locs)}"
    assert set(locs) == set(expected_sitemap_urls), "sitemap 與實際 Canonical 清單不一致"

    # 6. noindex 訂閱管理頁與準備工作台檢查（Issue #19 Phase 4、Issue #23 Phase 1）
    for noindex_rel in NOINDEX_PAGES:
        check_noindex_page(noindex_rel, locs)

    # 7. 靜態 JS 檢查（Issue #31 後續）：#31 將訂閱腳本外抽為 assets/js/subscription.js，
    #    其內容不在 HTML 內，HTML 全文檢查覆蓋不到，需另外掃描 assets/js 下所有 .js。
    js_dir = ROOT / "assets" / "js"
    assert js_dir.is_dir(), "缺少 assets/js 目錄"
    js_files = sorted(js_dir.glob("*.js"))
    assert js_files, "assets/js 下無 JS 檔案"
    for js_file in js_files:
        js_text = js_file.read_text(encoding="utf-8")
        assert "localStorage" not in js_text, f"{js_file.name} 不應依賴 localStorage"
        assert "Date.now()" not in js_text, f"{js_file.name} 不應使用 Date.now()"

    print(f"ALL_SEO_CHECKS_PASSED: pages={len(locs)}, schools={len(schools)}, noindex_pages={len(NOINDEX_PAGES)}, cname=mba.vestential.com")
    return 0


if __name__ == "__main__":
    sys.exit(main())
