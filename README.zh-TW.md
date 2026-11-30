# 日本留學 MBA / MOT 選校資料庫（僅限可申請學生簽證 COE）

[English](./README.md) | [繁體中文](./README.zh-TW.md)

🌐 **公開網站（英文預設）**：[https://mba.vestential.com/](https://mba.vestential.com/)  
🌐 **公開網站（繁體中文）**：[https://mba.vestential.com/?lang=zh-Hant](https://mba.vestential.com/?lang=zh-Hant)

這是一個公開、支援中英雙語與手機版 RWD 的 **日本大學院 MBA / MOT 選校資料庫**。本專案以「**能否合法申請日本留學簽證（在留資格認定證明書 COE）**」為唯一收錄紅線，嚴格排除純線上通信制與不核發學生簽證的夜間／週末專班。

---

## 系統架構圖

本公開網站採用 **100% 純靜態架構** 託管於 GitHub Pages（無伺服器、無資料庫、不存放任何金鑰）。所有爬蟲、PDF 歸檔與 AI 簡章解析皆隔離在私有自動化管線中執行，並經過「人工審核 PR」後才同步發布。

```mermaid
flowchart TD
    subgraph Sources["1. 日本各大學官方來源"]
        U1["20+ 所日本 MBA / MOT<br/>官方招生頁與簡章 PDF"]
    end

    subgraph Pipeline["2. 私有自動化管線（每月排程）"]
        C1["排程爬蟲<br/>輕量 HTTP + 瀏覽器備援"]
        H1["SHA-256 雜湊比對<br/>未變動簡章直接略過"]
        K1["雲端金鑰保管庫<br/>受控身分動態取值"]
        L1["多模態 LLM 解析<br/>擷取日程、學費與 COE 規則"]
        M1["維運監控儀表板<br/>Token 用量與排程健康度"]
    end

    subgraph Review["3. 品質審核閘門"]
        PR["自動建立 Pull Request<br/>人工核對 Diff 後合併"]
    end

    subgraph Public["4. 公開靜態網站（本專案）"]
        GH["GitHub Pages<br/>index.html + data/schools.json"]
        USER["全球訪客<br/>EN / 繁中切換・電腦滿版與手機 RWD"]
    end

    U1 -->|"定期抓取官方簡章"| C1
    C1 --> H1
    K1 -.->|"執行時動態授權"| L1
    H1 -->|"僅送出有更新的 PDF"| L1
    L1 -.->|"回報用量與成本"| M1
    L1 -->|"產出中英雙語結構化資料"| PR
    PR -->|"合併後自動同步"| GH
    GH --> USER
```

---

## 運作流程白話說明

1. **每月自動巡檢**：私有排程於每月 1 日自動造訪日本各大學院招生頁，下載最新年度的募集要項 PDF。
2. **雜湊去重省成本**：透過 SHA-256 比對檔案指紋，內容沒變的簡章直接跳過，不重複呼叫 AI。
3. **AI 簡章解析與 COE 過濾**：僅針對有更新的 PDF 呼叫多模態 LLM，同步解析出 **英文與繁體中文** 的出願期間、筆試要求、學費與留學簽證條件，並自動過濾不核發學生簽證的課程。
4. **人工審核把關（Human-in-the-Loop）**：AI 解析結果不會直接覆蓋線上網站，而是自動發起 Pull Request 附上變更摘要，經人工確認無誤按下 Merge 才會發布。
5. **零伺服器公開託管**：審核通過後，僅將乾淨的 `index.html` 與 `data/schools.json` 同步到本公開 Repo，透過 GitHub Pages 提供全球快速瀏覽。

---

## 核心特色

- **嚴格把關留學簽證（COE）**：明確區分「官方明確可辦 COE」與「須事前發信確認 COE」，排除無法從海外申請學生簽證的純線上與在職專班。
- **高度人才（HSP）學歷積分檢核**：整合日本出入國在留管理廳「法務大臣指定校（+10 分）」清單，協助快速試算學歷加分上限（最高 45 分）。
- **中英雙語與跨語系搜尋**：預設英文介面，右上角可一鍵切換 **`EN | 繁中`**；搜尋框同時支援中英文關鍵字（例如輸入 `Waseda` 或 `早稻田` 皆可命中）。
- **真滿版桌面與手機卡片式 RWD**：大螢幕完整滿版呈現表格，手機與窄螢幕自動轉為直向卡片排版，免左右滑動。

---

## 專案目錄結構

```text
jp-mba-db/
├── CNAME                           # GitHub Pages 自訂網域（mba.vestential.com）
├── index.html                      # 英文首頁（SSG 預先生成靜態內容）
├── zh-tw/
│   ├── index.html                  # 繁體中文首頁（SSG 預先生成靜態內容）
│   ├── guides/                     # 繁體中文指南（COE 留學簽證、免現場筆試比較）
│   ├── programs/                   # 繁體中文一校一頁獨立專頁
│   └── about/                      # 繁體中文方法論與資料說明頁
├── guides/                         # 英文指南（COE 留學簽證、免現場筆試比較）
├── programs/                       # 英文一校一頁獨立專頁
├── about/                          # 英文方法論與資料說明頁
├── assets/
│   ├── css/main.css                # 共用響應式樣式表
│   └── js/main.js                  # 共用篩選、搜尋與即時倒數互動腳本
├── data/
│   ├── schools.json                # 結構化中英雙語選校資料庫
│   └── excluded_schools.json       # 結構化無 COE 排除課程清單
├── scripts/
│   ├── build_site.py               # 靜態網站產生器（SSG）
│   ├── content_pages.py            # 指南、About 與一校一頁模板模組
│   └── verify_seo.py               # 自動化 SEO 與部署安全驗證腳本
├── robots.txt                      # 搜尋引擎爬蟲設定
├── sitemap.xml                     # 自動生成 Sitemap（含真實 lastmod）
├── README.md                       # 說明文件（英文版）
└── README.zh-TW.md                 # 說明文件（繁體中文版）
```

---

## 問題回報與聯絡方式

如有任何資料勘誤、問題或建議，歡迎寄信至 **[mba@vestential.com](mailto:mba@vestential.com)**。

---

## 免責聲明

本網站所載各校招生日程、筆試規定、學費預估及高度人才（HSP）積分資訊皆整理自各校公開簡章，僅供留學選校參考。報考前請務必以各大學院最新官方公告為準；涉及具體簽證申請或法規認定，請諮詢日本持牌「行政書士」。
