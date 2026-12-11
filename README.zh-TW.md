# 日本留學 MBA / MOT 選校資料庫（僅限可申請學生簽證 COE）

[English](./README.md) | [繁體中文](./README.zh-TW.md)

🌐 **公開網站（英文預設）**：[https://mba.vestential.com/](https://mba.vestential.com/)  
🌐 **公開網站（繁體中文）**：[https://mba.vestential.com/?lang=zh-Hant](https://mba.vestential.com/?lang=zh-Hant)

這是一個公開、支援中英雙語與手機版 RWD 的 **日本大學院 MBA / MOT 選校資料庫**。本專案以「**能否合法申請日本留學簽證（在留資格認定證明書 COE）**」為唯一收錄紅線，嚴格排除純線上通信制與不核發學生簽證的夜間／週末專班。

---

## 系統架構圖

本公開網站本身是託管於 GitHub Pages 的**靜態站**。所有爬蟲、PDF 歸檔與 AI 簡章解析皆隔離在私有自動化管線中執行，並經過「人工審核 PR」後才同步發布。在靜態站之上，Issue #19 另外新增了一個小型訂閱通知服務（Cloudflare Worker + D1 + Resend + Google OAuth，見下方第 5 段）：訪客可用 Google 帳號登入，訂閱截止期限提醒，系統每天合併為一封 Daily Digest 寄出。Worker 每次排程直接讀取公開站上最新的 `data/schools.json`，不會寫回靜態站。

```mermaid
flowchart TD
    subgraph Sources["1. 日本各大學官方來源"]
        U1["20+ 所日本 MBA / MOT<br/>官方招生頁與簡章 PDF"]
    end

    subgraph Pipeline["2. 私有自動化管線（每週排程）"]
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

    subgraph Notify["5. 訂閱通知服務（Issue #19）"]
        W1["Cloudflare Worker<br/>mba-api.vestential.com"]
        D1["Cloudflare D1<br/>訂閱資料與寄信紀錄"]
        R1["Resend<br/>免費 100 封/天・3,000 封/月"]
        G1["Google OAuth 2.0<br/>驗證登入"]
        CR["排程 08:30 / 12:30 JST<br/>每日摘要 Daily Digest"]
    end

    U1 -->|"定期抓取官方簡章"| C1
    C1 --> H1
    K1 -.->|"執行時動態授權"| L1
    H1 -->|"僅送出有更新的 PDF"| L1
    L1 -.->|"回報用量與成本"| M1
    L1 -->|"產出中英雙語結構化資料"| PR
    PR -->|"合併後自動同步"| GH
    GH --> USER
    GH -.->|"讀取最新 schools.json"| W1
    USER -->|"Google 登入並訂閱"| W1
    G1 -.->|"驗證 id_token"| W1
    W1 <-->|"讀寫"| D1
    CR -->|"觸發"| W1
    W1 -->|"每日摘要"| R1
    R1 -->|"截止提醒"| USER
```

---

## 運作流程白話說明

1. **每週自動巡檢**：私有排程於每週一自動造訪日本各大學院招生頁，下載最新年度的募集要項 PDF。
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
- **訂閱通知（Issue #19）**：使用 Google 帳號登入，可依學校或篩選條件訂閱截止提醒（T-30／T-7／T-1）與異動通知，每天合併為一封 Daily Digest 寄出（排程 08:30／12:30 JST），隨時可在 `/manage/` 管理或退訂（雙語頁面，noindex）。

---

## 專案目錄結構

```text
jp-mba-db/
├── CNAME                           # GitHub Pages 自訂網域（mba.vestential.com）
├── index.html                      # 英文首頁（SSG 預先生成靜態內容）
├── manage/                         # 訂閱管理頁（英文版，noindex，不列入 sitemap）
├── prep/                           # 申請準備工作台（noindex，不列入 sitemap）
├── zh-tw/
│   ├── index.html                  # 繁體中文首頁（SSG 預先生成靜態內容）
│   ├── manage/                     # 訂閱管理頁（繁體中文版，noindex，不列入 sitemap）
│   ├── prep/                       # 申請準備工作台（繁體中文版，noindex，不列入 sitemap）
│   ├── guides/                     # 繁體中文指南（COE 留學簽證、免現場筆試比較）
│   ├── programs/                   # 繁體中文一校一頁獨立專頁
│   ├── tools/                      # 高度人才（HSP）積分試算工具（繁體中文版）
│   └── about/                      # 繁體中文方法論與資料說明頁
├── guides/                         # 英文指南（COE 留學簽證、免現場筆試比較）
├── programs/                       # 英文一校一頁獨立專頁
├── about/                          # 英文方法論與資料說明頁
├── assets/
│   ├── css/main.css                # 共用響應式樣式表
│   └── js/main.js                  # 共用篩選、搜尋與即時倒數互動腳本
├── data/
│   ├── schools.json                # 結構化中英雙語選校資料庫
│   ├── prep.json                   # 申請準備資料（材料清單與書類題目，爬蟲同步）
│   └── excluded_schools.json       # 結構化無 COE 排除課程清單
├── scripts/
│   ├── build_site.py               # 靜態網站產生器（SSG）
│   ├── content_pages.py            # 指南、About 與一校一頁模板模組
│   └── verify_seo.py               # 自動化 SEO 與部署安全驗證腳本
├── tools/                          # 高度人才（HSP）積分試算工具
├── worker/                         # Issue #19 訂閱通知 API（Cloudflare Worker + D1）
│   ├── wrangler.toml               # Worker 設定（mba-api.vestential.com、D1、排程）
│   ├── migrations/0001_init.sql    # D1 資料表：subscriptions / notification_logs / school_snapshots
│   ├── migrations/0002_prep_progress.sql # D1 資料表：prep_progress（Issue #23 Phase 1）
│   ├── src/                        # Worker 程式碼與測試
│   ├── README.md                   # Worker 說明文件與架構圖
│   └── TESTS.md                    # 測試說明、最近一次結果與未驗證清單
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
