# Japan MBA / MOT Program Database (COE Eligible Only)

[English](./README.md) | [繁體中文](./README.zh-TW.md)

🌐 **Live Website**: [https://mba.vestential.com/](https://mba.vestential.com/)  
🌐 **繁體中文直連**: [https://mba.vestential.com/?lang=zh-Hant](https://mba.vestential.com/?lang=zh-Hant)

A public, bilingual, responsive database of **Japanese MBA & MOT graduate programs** filtered strictly by **Student Visa (Certificate of Eligibility / COE) sponsorship eligibility**. 100% online programs and non-COE evening/weekend tracks are excluded.

---

## System Architecture

The public website itself is a **static site** hosted on GitHub Pages. All crawling, PDF archiving, and AI parsing happen inside an isolated private pipeline with human-in-the-loop review before anything goes live. On top of the static site, Issue #19 added a small subscription-notification service (Cloudflare Worker + D1 + Resend + Google OAuth, step 5 below): visitors can sign in with Google and subscribe to deadline reminders, which are sent as a daily digest. The Worker reads the latest public `data/schools.json` on every run and never writes back to the static site.

```mermaid
flowchart TD
    subgraph Sources["1. Official University Sources"]
        U1["20+ Japanese MBA / MOT<br/>Admissions Pages & PDFs"]
    end

    subgraph Pipeline["2. Private Automation Pipeline (Weekly)"]
        C1["Scheduled Crawler<br/>HTTP + Headless Browser"]
        H1["SHA-256 Change Detection<br/>Skip Unchanged PDFs"]
        K1["Cloud Key Vault<br/>Managed Identity Auth"]
        L1["Multimodal LLM Parser<br/>Extract Deadlines, Tuition & COE"]
        M1["Monitoring Dashboard<br/>Token Usage & Schedule Health"]
    end

    subgraph Review["3. Quality Gate"]
        PR["Auto Pull Request<br/>Human Review & Merge"]
    end

    subgraph Public["4. Public Static Website (This Repo)"]
        GH["GitHub Pages<br/>index.html + data/schools.json"]
        USER["Global Visitors<br/>EN / 繁中 · Desktop & Mobile RWD"]
    end

    subgraph Notify["5. Subscription Notifications (Issue #19)"]
        W1["Cloudflare Worker<br/>mba-api.vestential.com"]
        D1["Cloudflare D1<br/>Subscriptions & Send Logs"]
        R1["Resend<br/>100/day · 3,000/month Free Tier"]
        G1["Google OAuth 2.0<br/>Verified Login"]
        CR["Cron 08:30 / 12:30 JST<br/>Daily Digest"]
    end

    U1 -->|"Fetch Official PDFs"| C1
    C1 --> H1
    K1 -.->|"Runtime Secrets Only"| L1
    H1 -->|"Only Updated PDFs"| L1
    L1 -.->|"Report Usage"| M1
    L1 -->|"Structured Bilingual JSON"| PR
    PR -->|"Auto Sync on Merge"| GH
    GH --> USER
    GH -.->|"Read Latest schools.json"| W1
    USER -->|"Google Login & Subscribe"| W1
    G1 -.->|"Verify id_token"| W1
    W1 <-->|"Read / Write"| D1
    CR -->|"Trigger"| W1
    W1 -->|"Daily Digest"| R1
    R1 -->|"Deadline Reminders"| USER
```

---

## How It Works (In Plain English)

1. **Automated Weekly Scan**: A private scheduled crawler checks official Japanese university admissions pages every Monday and downloads updated admission guideline PDFs.
2. **Smart Change Detection**: Each PDF is hashed (SHA-256). Unchanged documents are skipped to save cost and avoid unnecessary updates.
3. **AI-Assisted Extraction & COE Filter**: Updated PDFs are analyzed by a multimodal LLM to extract deadlines, exam formats, tuition, and visa rules in both **English and Traditional Chinese**. Programs that do not sponsor a Student Visa (COE) are filtered out.
4. **Human-in-the-Loop Verification**: Updates are never pushed blindly. The pipeline opens a Pull Request with a clear change summary so every update is reviewed before merging.
5. **Zero-Server Public Hosting**: Once approved, only `index.html` and `data/schools.json` are synced to this public repository and served globally via GitHub Pages.

---

## Key Features

- **Strict COE Eligibility Filter**: Distinguishes between *"COE Explicitly Supported"* and *"Confirm COE in Advance"*, excluding pure online and non-COE part-time tracks.
- **HSP Visa Points Reference**: Automatically calculates Japan's Highly Skilled Professional (HSP) academic points, including Ministry of Justice (MOJ) Designated University bonuses (+10 pts).
- **Bilingual & Cross-Language Search**: Defaults to English with instant switching to Traditional Chinese (`EN | 繁中`). Search works across both languages simultaneously (e.g., searching `"Waseda"` or `"早稻田"`).
- **Full-Width Desktop & Mobile Card Layout**: Clean full-width table on desktop; automatically transforms into stacked cards on mobile screens with zero horizontal scrolling.
- **Subscription Notifications (Issue #19)**: Sign in with Google to subscribe to deadline reminders (T-30 / T-7 / T-1) and change alerts for selected schools or filters, delivered as one Daily Digest per day (08:30 / 12:30 JST). Manage or unsubscribe anytime from `/manage/` (bilingual, noindex).

---

## Repository Contents

```text
jp-mba-db/
├── CNAME                           # GitHub Pages custom domain (mba.vestential.com)
├── index.html                      # English homepage (SSG pre-rendered)
├── manage/                         # Subscription management page (EN, noindex, not in sitemap)
├── prep/                           # Application prep dashboard (noindex, not in sitemap)
├── zh-tw/
│   ├── index.html                  # Traditional Chinese homepage (SSG pre-rendered)
│   ├── manage/                     # Subscription management page (zh-TW, noindex, not in sitemap)
│   ├── prep/                       # Application prep dashboard (zh-TW, noindex, not in sitemap)
│   ├── guides/                     # Localized guides (COE & No-Written-Exam)
│   ├── programs/                   # Localized individual program profiles
│   ├── tools/                      # HSP calculator (zh-TW)
│   └── about/                      # Methodology & data policy (zh-TW)
├── guides/                         # English guides (COE & No-Written-Exam)
├── programs/                       # English individual program profiles
├── about/                          # Methodology & data policy (EN)
├── assets/
│   ├── css/main.css                # Shared responsive stylesheet
│   └── js/main.js                  # Shared filter, search & live countdown hydration
├── data/
│   ├── schools.json                # Structured bilingual program database
│   ├── prep.json                   # Application prep data (materials + essay topics, synced from crawler)
│   └── excluded_schools.json       # Structured non-COE excluded program list
├── scripts/
│   ├── build_site.py               # Static Site Generator (SSG)
│   ├── content_pages.py            # Guide, About & Program page templates
│   └── verify_seo.py               # Automated SEO & deployment safety checks
├── tools/                          # HSP calculator
├── worker/                         # Issue #19 subscription API (Cloudflare Worker + D1)
│   ├── wrangler.toml               # Worker config (mba-api.vestential.com, D1, Cron)
│   ├── migrations/0001_init.sql    # D1 schema: subscriptions / notification_logs / school_snapshots
│   ├── migrations/0002_prep_progress.sql # D1 schema: prep_progress (Issue #23 Phase 1)
│   ├── src/                        # Worker code + tests
│   ├── README.md                   # Worker documentation & architecture
│   └── TESTS.md                    # Test guide, latest results & unverified items
├── robots.txt                      # Search crawler directives
├── sitemap.xml                     # Auto-generated sitemap (with verified lastmod)
├── README.md                       # Documentation (English)
└── README.zh-TW.md                 # Documentation (Traditional Chinese)
```

---

## Contact & Feedback

If you have any questions, data corrections, or suggestions, please email **[mba@vestential.com](mailto:mba@vestential.com)**.

---

## Disclaimer

All admission deadlines, exam policies, tuition estimates, and visa/HSP point rules are compiled from public official university guidelines for informational reference only. Always verify with the latest official university admissions page before applying, and consult a licensed Japanese *Gyoseishoshi* (Administrative Scrivener) for legal or visa advice.
