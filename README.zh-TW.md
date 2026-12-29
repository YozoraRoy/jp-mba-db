# 日本留學 MBA / MOT 選校資料庫（僅限可申請學生簽證 COE）

[English](./README.md) | [繁體中文](./README.zh-TW.md)

🌐 **公開網站**：[https://mba.vestential.com/](https://mba.vestential.com/)
🌐 **繁體中文**：[https://mba.vestential.com/zh-tw/](https://mba.vestential.com/zh-tw/)
🔌 **API**：`https://mba-api.vestential.com`（Cloudflare Worker，見 [`worker/`](./worker/)）

這是一個公開、支援中英雙語與手機版 RWD 的 **日本大學院 MBA / MOT 選校資料庫**，
以「**能否合法申請日本留學簽證（在留資格認定證明書 COE）**」為收錄紅線，
並在此之上提供申請準備工具與截止提醒訂閱。

**現況快照（2026-12-15）**：收錄 44 個課程 · 申請準備資料 38 校 ·
面試資料 39 校 · 課程（curriculum）資料 44 校（483 門課）·
教授論文資料 24 校（504 位教授、1030 篇經稽核論文）。
數字隨資料查證逐步增加；資料未齊的學校會標示「資料整理中」，
不會用推測填補（unknown ≠ no）。

---

## COE 收錄規則

能否核發 COE 是唯一收錄門檻：

- 僅收錄海外申請者有機會透過該課程取得留學簽證（COE）的課程，
  並逐校標示「**官方明確可辦 COE**」或「**須事前發信確認 COE**」
  （尚未確認，報考前請先向學校確認）。
- 純線上通信制、以及以日本在住者為對象且不核發學生簽證的夜間／週末專班
  一律排除；已知排除名單記錄於
  [`data/excluded_schools.json`](./data/excluded_schools.json)。
- 收錄範圍限文部科學省「經營／MOT」類專業學位課程中的 MBA／MOT；
  會計、公共政策、公共衛生等其他專業學位不在範圍內，不予收錄。

---

## 功能

### 選校比較與研究

- **中英雙語比較表**：支援搜尋與篩選（COE 狀態、考試形式、學費、截止日、
  HSP 積分等）；搜尋跨語系，輸入 `Waseda` 或 `早稻田` 皆可命中。
  桌面為滿版表格，手機自動轉為卡片排版。
- **一校一頁專頁**：[`programs/`](./programs/)（繁中版 `zh-tw/programs/`），
  含截止日、學費、考試形式、COE 狀態與官方連結。
- **高度人才（HSP）積分檢核與試算工具**
  （[`tools/hsp-calculator/`](./tools/hsp-calculator/)）：含法務大臣指定校
  加分（+10 分，學歷積分最高 45 分）。
- **指南**（雙語，[`guides/`](./guides/) 與 `zh-tw/guides/`）：
  - [日本 MBA／MOT 留學簽證（COE）資格指南](https://mba.vestential.com/zh-tw/guides/japan-mba-student-visa-coe/)
  - [日本 COE 說明：在留資格認定證明書與留學簽證流程](https://mba.vestential.com/zh-tw/guides/coe-student-visa/)
  - [日本 MBA／MOT 申請時間軸](https://mba.vestential.com/zh-tw/guides/japan-mba-application-timeline/)
  - [日本 MBA／MOT 免現場筆試比較](https://mba.vestential.com/zh-tw/guides/japan-mba-no-written-exam/)
  - [日本英語授課 MBA 比較](https://mba.vestential.com/zh-tw/guides/english-mba-japan/)
  - [日本 MBA／MOT 學費排行](https://mba.vestential.com/zh-tw/guides/tuition-ranking/)
  - [東京圈 MBA／MOT 比較](https://mba.vestential.com/zh-tw/guides/tokyo-mba-japan/)
  - [範例旅程：三種背景、九所學校完整示範](https://mba.vestential.com/zh-tw/guides/example-journey/)
- **更新日誌頁**（[`/zh-tw/updates/`](https://mba.vestential.com/zh-tw/updates/)）：
  新功能與資料新增紀錄，內容來自 [`data/updates.json`](./data/updates.json)。

### 申請準備工作台（`/prep/`，需登入，noindex）

逐校申請準備工作台（雙語，`/prep/` 與 `/zh-tw/prep/`）：

- **材料清單**：逐校待辦清單，進度保存在你的帳號。
- **書類題目庫**：自官方募集要項擷取的志望理由書／小論文題目。
- **面試練習**：已查證學校的面試形式與校屬題目（未查證者顯示通用題目）；
  **AI 模擬口試**（Gemini）逐輪回饋，並支援經審核的社群題目投稿。
- **教授與論文**：研究型教員列出代表作品（實務家教員以經歷／專長呈現），
  並提供 AI 教授—研究主題相關度配對。
- **課程（curriculum）分頁**：已查證課程資料的學校可瀏覽課表內容。
- **研究主題方向建議**：貼上或上傳履歷／經歷文字，AI 依真實教授與課程
  （allowlist 驗證、防捏造）建議研究方向；履歷原文不儲存。

### 截止提醒訂閱

以 Google 帳號登入，可依學校或篩選條件訂閱；所有事件每天合併為
**一封 Daily Digest** 寄出：

- `T-30`／`T-7`／`T-1` — 截止日前 30／7／1 天提醒
- `OPEN_T3` — 出願開始前 3 天提醒，附申請連結
- `NEW_SCHOOL` — 新收錄課程符合你的訂閱條件
- `DEADLINE_CHANGED` — 追蹤中的截止日發生異動

隨時可在 [`/zh-tw/manage/`](https://mba.vestential.com/zh-tw/manage/)
管理、暫停或退訂（雙語，noindex）。

### Pro 預售登記（`/pro/`）

[`/zh-tw/pro/`](https://mba.vestential.com/zh-tw/pro/) 為雙語預售登記頁，
比較免費版與規劃中的 Pro 季票。**尚未開放付款**——此頁僅登記意願，
不會收取任何費用。

---

## 系統架構

公開站是**靜態站**（SSG 產出提交至本 repo，託管於 GitHub Pages）。
爬蟲、PDF 歸檔與 AI 解析皆隔離在**私有爬蟲管線**中執行，
未經人工 PR 審核不會上線。小型 **Cloudflare Worker** 提供登入、訂閱、
準備進度與 AI 功能；它讀取公開的 `data/*.json`，不會寫回靜態站。

```mermaid
flowchart TD
    subgraph Sources["1. 日本各大學官方來源"]
        U1["44 個日本 MBA / MOT<br/>官方招生頁與募集要項 PDF"]
    end

    subgraph Pipeline["2. 私有爬蟲管線"]
        C1["排程爬蟲<br/>HTTP + 瀏覽器備援"]
        H1["SHA-256 雜湊比對<br/>未變動簡章直接略過"]
        L1["多模態 LLM 解析<br/>日程 · 學費 · COE · 準備資料"]
    end

    subgraph Review["3. 品質審核閘門"]
        PR["Pull Request<br/>人工核對後合併"]
    end

    subgraph Public["4. 公開靜態站（本 repo）"]
        GH["GitHub Pages · mba.vestential.com<br/>SSG HTML + data/*.json"]
        USER["訪客<br/>EN / 繁中 · 桌面與手機"]
    end

    subgraph Api["5. Worker API · mba-api.vestential.com"]
        W1["Cloudflare Worker"]
        D1["Cloudflare D1<br/>訂閱 · 寄信紀錄 · 準備進度 · 額度"]
        R1["Resend<br/>每日摘要信"]
        G1["Google OAuth 2.0<br/>登入"]
        GM["Gemini<br/>模擬口試 · 教授與<br/>研究主題配對"]
        CR["排程 07:30 / 11:30 台北<br/>(08:30 / 12:30 JST)"]
    end

    U1 -->|"抓取官方簡章"| C1
    C1 --> H1
    H1 -->|"僅送出有更新的 PDF"| L1
    L1 -->|"中英雙語結構化 JSON"| PR
    PR -->|"合併後同步"| GH
    GH --> USER
    USER -->|"登入 · 訂閱 · /prep/"| W1
    G1 -.->|"驗證 id_token"| W1
    W1 <-->|"讀寫"| D1
    GH -.->|"讀取最新 data/*.json"| W1
    W1 <-->|"AI 功能"| GM
    CR -->|"觸發每日摘要"| W1
    W1 -->|"Daily Digest"| R1
    R1 -->|"截止提醒"| USER
```

運作流程白話說明：

1. **排程巡檢**：私有爬蟲定期造訪官方招生頁，下載最新募集要項 PDF。
2. **雜湊去重**：PDF 以 SHA-256 比對，內容沒變直接略過，省成本。
3. **AI 解析與 COE 過濾**：有更新的 PDF 解析為中英雙語結構化資料
   （日程、考試形式、學費、COE 規則、準備材料），無 COE 課程自動排除。
4. **人工審核**：更新以 Pull Request 附變更摘要送審，核對無誤才合併。
5. **靜態託管 + Worker**：合併後的 HTML／JSON 由 GitHub Pages 提供；
   Worker 處理帳號、訂閱、每日摘要排程（台北 07:30 主班、11:30 備援／去重班）
   與 AI 端點。

---

## 資料檔案

公開資料皆位於 [`data/`](./data/)，為中英雙語 JSON，
經審核後自私有管線同步：

| 檔案 | 內容 | 覆蓋（2026-12-15） |
|---|---|---|
| `data/schools.json` | 核心課程資料庫：截止日、出願期間、學費、考試形式、COE 狀態、HSP 積分、官方連結 | 44 個課程 |
| `data/prep.json` | 申請準備資料：逐校材料清單與書類題目 | 38 校 |
| `data/interview.json` | 面試形式、校屬面試題與通用題目 | 39 校 |
| `data/curriculum.json` | 已查證的課程／課表資料 | 44 校 |
| `data/faculty_papers.json` | 教員名冊與代表作品（僅計入經稽核確認的配對） | 24 校 |
| `data/excluded_schools.json` | 依 COE 規則排除的課程與原因 | 12 個課程 |
| `data/updates.json` | `/updates/` 條目與首頁公告 highlight | — |

---

## 專案目錄結構

```text
jp-mba-db/
├── CNAME                    # GitHub Pages 自訂網域（mba.vestential.com）
├── index.html               # 英文首頁（SSG 預先生成）
├── zh-tw/                   # 繁體中文站（鏡像英文目錄結構）
├── programs/                # 一校一頁專頁（英文；繁中版 zh-tw/programs/）
├── guides/                  # 上列指南（英文；繁中版 zh-tw/guides/）
├── prep/                    # 申請準備工作台（noindex）
├── manage/                  # 訂閱管理頁（noindex）
├── pro/                     # Pro 預售登記頁
├── updates/                 # 更新日誌頁
├── about/                   # 方法論與資料說明
├── tools/hsp-calculator/    # HSP 積分試算工具
├── assets/                  # 共用 CSS/JS（main.css、main.js、subscription.js 等）
├── data/                    # 公開 JSON 資料檔（見上表）
├── shared/                  # SSG 與 Worker 共用字串（單一來源）
├── scripts/
│   ├── build_site.py        # 靜態網站產生器（SSG）
│   ├── content_pages.py     # 指南／About／專頁模板模組
│   ├── verify_seo.py        # SEO 與部署安全驗證
│   ├── test_prep_frontend.mjs  # /prep/ 前端 smoke 測試（stub DOM）
│   └── test_home_frontend.mjs  # 首頁生活成本欄位 smoke 測試（stub DOM）
├── worker/                  # Cloudflare Worker API（見 worker/README.md）
│   ├── wrangler.toml        # Worker 設定：網域、D1 binding、排程
│   ├── migrations/          # D1 遷移 0001–0006，依序套用
│   └── src/                 # Worker 程式碼與 node:test 測試
├── robots.txt
└── sitemap.xml              # 自動生成，含真實 lastmod
```

---

## 資料流與排程

| 階段 | 位置 | 頻率 | 產出 |
|---|---|---|---|
| 掃描各校官方招生簡章 PDF | 私有爬蟲 repo `jp-mba-crawler`（排程工作） | 每週一 10:00 JST | PDF 歸檔＋SHA-256 變更清單 |
| Gemini 解析有變動的 PDF、過濾不核發 COE 的課程 | 私有爬蟲 repo | 每週，掃描後 | 中英雙語結構化 JSON（`schools.json` 等） |
| 人工審核 gate | 私有爬蟲 repo 的 Pull Request | 每次更新 | 經審核合併的資料 |
| 同步與重建 | 同步 workflow → 本 repo | 爬蟲 `main` 資料路徑合併時 | 資料 JSON 同步、`scripts/build_site.py` 重建靜態頁 |
| 發布 | GitHub Pages（`CNAME` 綁定自訂網域） | 本 repo `main` 有 push 時 | https://mba.vestential.com（英文＋`/zh-tw/`） |
| 截止提醒摘要 | Cloudflare Worker `worker/`（Cron） | 每日 08:30 / 12:30 JST | 每位訂閱者每日一封摘要信 |

私有爬蟲 repo 是資料引擎，本 repo 是公開呈現層；未經爬蟲 repo 人工審核 gate 的資料不會進到本 repo。[實查 2026-12-14]

## 資料口徑

- **收錄範圍**：`data/schools.json` 共 44 個課程（2026-12-15）。[實查]
- **`coe: "confirmed"`**（33 個）：官方來源確認可代理申請留學 COE。**`coe: "check"`**（11 個）：簡章未明確確認 COE 代理，申請前須先向校方確認；站上明確區分標示，絕不冒充已確認。[實查]
- **`lastVerified`**：該課程資料最後對照官方來源查證的日期；**`sourceUrl`** 為官方來源連結。申請前請務必再核對最新簡章。
- 不核發 COE 的課程（純線上／夜間週末專班）不收錄，列於 `data/excluded_schools.json`。

## 環境變數清單（只列名稱）

靜態站：無。Worker（`worker/wrangler.toml` vars＋Wrangler secrets，值絕不進 repo）：

`SITE_ORIGIN`、`API_ORIGIN`、`SCHOOLS_JSON_URL`、`FACULTY_PAPERS_JSON_URL`、`INTERVIEW_JSON_URL`、`CURRICULUM_JSON_URL`、`RESEARCH_DAILY_TOKEN_CAP`、`MOCK_DAILY_TOKEN_CAP`、`AI_CONTROL_USAGE_URL`、`MAIL_FROM`、`MAIL_REPLY_TO`、`ALERT_TO`（vars）；`RESEND_API_KEY`、`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`、`SESSION_SECRET`、`SESSION_SECRET_PREV`、`GEMINI_API_KEY`、`ADMIN_GOOGLE_SUBS`、`AI_CONTROL_INTERNAL_API_KEY`（secrets）。

---

## 開發

前置需求：Python 3 與 Node.js。SSG 與測試皆不需安裝套件。

```bash
# 由 data/*.json 重建靜態站
python3 scripts/build_site.py

# 驗證 SEO／部署安全（canonical、hreflang、sitemap、noindex 頁等）
python3 scripts/verify_seo.py

# /prep/ 前端 smoke 測試（先跑 build，測的是產出頁）
node scripts/test_prep_frontend.mjs

# 首頁生活成本三欄／排序／欄位設定 smoke 測試（#145）
node scripts/test_home_frontend.mjs

# Worker 單元測試（不需 wrangler／D1／Resend／Google 帳號）
cd worker
node --test src/*.test.js
```

Worker 架構、端點與測試覆蓋見 [`worker/README.md`](./worker/README.md)
與 [`worker/TESTS.md`](./worker/TESTS.md)。

---

## 部署

- **靜態站**：GitHub Pages 直接提供本 repo `main` 分支於
  `mba.vestential.com`。產出的 HTML 有提交進 repo，
  合併至 `main` 即自動發布——凡更動資料或模板，
  合併前請先跑 `build_site.py` + `verify_seo.py`。
- **Worker**：於 `worker/` 以 Wrangler 手動部署（`npx wrangler deploy`）。
  密鑰一律走 `wrangler secret`，絕不寫入 Git。
- **跨層更動順序**：先套用新的 D1 遷移
  （`npx wrangler d1 migrations apply mba-db --remote`，依檔名順序），
  再部署 Worker，最後合併依賴新端點的前端。

---

## 問題回報與聯絡方式

資料勘誤、問題或建議：**[mba@vestential.com](mailto:mba@vestential.com)**

## 免責聲明

本網站所載各校招生日程、考試規定、學費及簽證／HSP 積分資訊皆整理自
各校公開簡章，僅供選校參考。報考前請務必以各大學院最新官方公告為準；
涉及具體簽證申請或法規認定，請諮詢日本持牌「行政書士」。
