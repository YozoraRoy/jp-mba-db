# Japan MBA / MOT Program Database (COE Eligible Only)

[English](./README.md) | [繁體中文](./README.zh-TW.md)

🌐 **Live website**: [https://mba.vestential.com/](https://mba.vestential.com/)
🌐 **繁體中文**: [https://mba.vestential.com/zh-tw/](https://mba.vestential.com/zh-tw/)
🔌 **API**: `https://mba-api.vestential.com` (Cloudflare Worker, see [`worker/`](./worker/))

A public, bilingual (English / Traditional Chinese), responsive database of
**Japanese MBA & MOT graduate programs**, filtered strictly by **student-visa
(Certificate of Eligibility / COE) sponsorship eligibility**, with application-prep
tools and deadline-reminder subscriptions on top.

**Snapshot (2026-12-15):** 44 programs listed · application-prep data for 38 schools ·
interview data for 39 schools · curriculum data for 44 schools (483 courses) ·
faculty-paper data for 24 schools (504 professors, 1030 audited papers). Counts grow as data is verified; a school without complete data is
shown as "data being compiled" rather than filled with guesses (unknown ≠ no).

---

## COE inclusion rule

COE sponsorship is the single inclusion threshold:

- Programs are listed only if an overseas applicant can plausibly obtain a student
  visa (COE) through them. Each program is labelled **COE confirmed** (officially
  supported) or **confirm COE in advance** (not yet confirmed — ask the school
  before applying).
- 100% online programs and non-COE evening/weekend tracks aimed at people already
  residing in Japan are excluded; known exclusions are recorded in
  [`data/excluded_schools.json`](./data/excluded_schools.json).
- Scope is MBA/MOT programs in MEXT's Business/MOT professional-degree category.
  Other professional degrees (accounting, public policy, public health, …) are
  out of scope and are not listed.

---

## Features

### Compare and research programs

- **Bilingual comparison table** with search and filters (COE status, exam format,
  tuition, deadlines, HSP points, …). Search works across languages — `Waseda`
  and `早稻田` both match. Full-width table on desktop, stacked cards on mobile.
- **One page per program** under [`programs/`](./programs/) (and `zh-tw/programs/`),
  with deadlines, tuition, exam format, COE status and official links.
- **HSP points reference & calculator** ([`tools/hsp-calculator/`](./tools/hsp-calculator/)):
  Highly Skilled Professional academic points, including the Ministry of Justice
  designated-university bonus (+10 pts, up to 45 pts for education).
- **Guides** (bilingual, under [`guides/`](./guides/) and `zh-tw/guides/`):
  - [Japan MBA & MOT student visa (COE) eligibility guide](https://mba.vestential.com/guides/japan-mba-student-visa-coe/)
  - [Japan COE explained: Certificate of Eligibility & student-visa steps](https://mba.vestential.com/guides/coe-student-visa/)
  - [Japan MBA/MOT application timeline](https://mba.vestential.com/guides/japan-mba-application-timeline/)
  - [Japan MBA & MOT without on-site written exam](https://mba.vestential.com/guides/japan-mba-no-written-exam/)
  - [English-taught MBA in Japan compared](https://mba.vestential.com/guides/english-mba-japan/)
  - [Japan MBA/MOT tuition ranking](https://mba.vestential.com/guides/tuition-ranking/)
  - [Tokyo-area MBA/MOT programs compared](https://mba.vestential.com/guides/tokyo-mba-japan/)
  - [Example journey: three personas comparing nine schools](https://mba.vestential.com/guides/example-journey/)
- **Updates page** ([`/updates/`](https://mba.vestential.com/updates/)) listing new
  features and data additions, driven by [`data/updates.json`](./data/updates.json).

### Application prep dashboard (`/prep/`, sign-in required, noindex)

Per-school prep workspace (bilingual, `/prep/` and `/zh-tw/prep/`):

- **Material checklists** per school with progress saved to your account.
- **Essay / statement topic bank** extracted from official guidelines.
- **Interview practice**: interview format and school-specific questions where
  verified, generic questions otherwise; **AI mock interview** (Gemini) with
  per-round feedback, plus moderated community question submissions.
- **Faculty & papers**: faculty rosters with representative publications for
  research faculty (practitioners are shown by experience/specialty), and
  AI-assisted professor–research-topic matching.
- **Curriculum** tab for schools with verified course data.
- **Research-topic suggestions**: paste or upload your résumé/experience text and
  get AI-suggested research directions matched against real professors and courses
  (allowlist-validated; résumé text is not stored).

### Deadline subscriptions

Sign in with Google and subscribe by school or by filter. Events are merged into
one **daily digest email** per day:

- `T-30` / `T-7` / `T-1` — 30 / 7 / 1 days before an application deadline
- `OPEN_T3` — 3 days before an application window opens, with application links
- `NEW_SCHOOL` — a newly listed program matches your subscription
- `DEADLINE_CHANGED` — a tracked deadline changed

Manage, pause or unsubscribe anytime at [`/manage/`](https://mba.vestential.com/manage/)
(bilingual, noindex).

### Pro pre-sale (`/pro/`)

[`/pro/`](https://mba.vestential.com/pro/) is a bilingual pre-sale registration page
comparing the free tier with the planned Pro season pass. Payment is **not open
yet** — the page collects interest only; no charge is made.

---

## Architecture

The public site is a **static site** (SSG output committed to this repo, hosted on
GitHub Pages). Crawling, PDF archiving and AI extraction happen in an isolated
**private crawler pipeline**; nothing goes live without human PR review. A small
**Cloudflare Worker** provides sign-in, subscriptions, prep progress and the AI
features; it reads the public `data/*.json` files and never writes back to the
static site.

```mermaid
flowchart TD
    subgraph Sources["1. Official university sources"]
        U1["44 Japanese MBA / MOT<br/>admissions pages & guideline PDFs"]
    end

    subgraph Pipeline["2. Private crawler pipeline"]
        C1["Scheduled crawler<br/>HTTP + headless browser"]
        H1["SHA-256 change detection<br/>skip unchanged PDFs"]
        L1["Multimodal LLM extraction<br/>deadlines · tuition · COE · prep data"]
    end

    subgraph Review["3. Quality gate"]
        PR["Pull request<br/>human review & merge"]
    end

    subgraph Public["4. Public static site (this repo)"]
        GH["GitHub Pages · mba.vestential.com<br/>SSG HTML + data/*.json"]
        USER["Visitors<br/>EN / 繁中 · desktop & mobile"]
    end

    subgraph Api["5. Worker API · mba-api.vestential.com"]
        W1["Cloudflare Worker"]
        D1["Cloudflare D1<br/>subscriptions · logs · prep progress · quotas"]
        R1["Resend<br/>daily digest email"]
        G1["Google OAuth 2.0<br/>sign-in"]
        GM["Gemini<br/>mock interview · professor &<br/>research-topic matching"]
        CR["Cron 07:30 / 11:30 Taipei<br/>(08:30 / 12:30 JST)"]
    end

    U1 -->|"fetch official PDFs"| C1
    C1 --> H1
    H1 -->|"only updated PDFs"| L1
    L1 -->|"structured bilingual JSON"| PR
    PR -->|"sync on merge"| GH
    GH --> USER
    USER -->|"sign in · subscribe · /prep/"| W1
    G1 -.->|"verify id_token"| W1
    W1 <-->|"read / write"| D1
    GH -.->|"read latest data/*.json"| W1
    W1 <-->|"AI features"| GM
    CR -->|"trigger digest"| W1
    W1 -->|"daily digest"| R1
    R1 -->|"deadline reminders"| USER
```

How it works, in plain terms:

1. **Scheduled scan** — the private crawler checks official admissions pages and
   downloads updated guideline PDFs.
2. **Change detection** — PDFs are hashed (SHA-256); unchanged documents are
   skipped to save cost.
3. **AI extraction + COE filter** — updated PDFs are parsed into bilingual
   structured data (deadlines, exam format, tuition, COE rules, prep materials);
   non-COE programs are filtered out.
4. **Human review** — updates arrive as pull requests with a change summary and
   are merged only after review.
5. **Static hosting + Worker** — merged HTML/JSON is served by GitHub Pages; the
   Worker handles accounts, subscriptions, the digest cron (07:30 Taipei main run,
   11:30 backup/dedupe run) and AI endpoints.

---

## Data files

All public data lives in [`data/`](./data/) as bilingual JSON, synced from the
private pipeline after review:

| File | Contents | Coverage (2026-12-15) |
|---|---|---|
| `data/schools.json` | Core program database: deadlines, application windows, tuition, exam format, COE status, HSP points, official links | 44 programs |
| `data/prep.json` | Application-prep data: material checklists and essay/statement topics per school | 38 schools |
| `data/interview.json` | Interview format, school-specific and generic interview questions | 39 schools |
| `data/curriculum.json` | Verified curriculum / course data | 44 schools |
| `data/faculty_papers.json` | Faculty rosters and representative publications (audited matches only) | 24 schools |
| `data/excluded_schools.json` | Programs excluded under the COE rule, with reasons | 12 programs |
| `data/updates.json` | `/updates/` entries and homepage announcement highlight | — |

---

## Repository layout

```text
jp-mba-db/
├── CNAME                    # GitHub Pages custom domain (mba.vestential.com)
├── index.html               # English homepage (SSG pre-rendered)
├── zh-tw/                   # Traditional Chinese site (mirrors the English tree)
├── programs/                # One page per program (EN; zh-tw/programs/ for zh-TW)
├── guides/                  # Guides listed above (EN; zh-tw/guides/ for zh-TW)
├── prep/                    # Application prep dashboard (noindex)
├── manage/                  # Subscription management (noindex)
├── pro/                     # Pro pre-sale registration page
├── updates/                 # Updates & new-features page
├── about/                   # Methodology & data policy
├── tools/hsp-calculator/    # HSP points calculator
├── assets/                  # Shared CSS/JS (main.css, main.js, subscription.js, …)
├── data/                    # Public JSON data files (see table above)
├── shared/                  # Strings shared by SSG and Worker (single source)
├── scripts/
│   ├── build_site.py        # Static site generator (SSG)
│   ├── content_pages.py     # Guide / about / program page templates
│   ├── verify_seo.py        # SEO & deployment-safety checks
│   ├── test_prep_frontend.mjs  # /prep/ frontend smoke test (stub DOM)
│   └── test_home_frontend.mjs  # homepage living-cost/columns smoke test (stub DOM)
├── worker/                  # Cloudflare Worker API (see worker/README.md)
│   ├── wrangler.toml        # Worker config: domain, D1 binding, cron
│   ├── migrations/          # D1 migrations 0001–0006, applied in order
│   └── src/                 # Worker code + node:test suites
├── robots.txt
└── sitemap.xml              # Generated, with verified lastmod
```

---

## Data Flow & Schedule

| Stage | Where | Cadence | Output |
|---|---|---|---|
| Scan official admission PDFs | Private crawler repo `jp-mba-crawler` (scheduled job) | Weekly, Monday 10:00 JST | Archived PDFs + change manifest (SHA-256) |
| Parse changed PDFs with Gemini; filter non-COE programs | Private crawler repo | Weekly, after scan | Structured bilingual JSON (`schools.json` etc.) |
| Human review gate | Pull Request in the private crawler repo | Every update | Reviewed, merged data only |
| Sync & rebuild | Sync workflow → this repo | On merge to crawler `main` (data paths) | Data JSON synced, `scripts/build_site.py` rebuilds static pages |
| Publish | GitHub Pages (custom domain via `CNAME`) | On push to this repo's `main` | https://mba.vestential.com (EN + `/zh-tw/`) |
| Deadline digest | Cloudflare Worker `worker/` (Cron) | Daily 08:30 / 12:30 JST | One digest email per subscriber per day |

The private crawler repository is the data engine; this repository is the public presentation layer. Nothing reaches this repo without passing the human review gate in the crawler repo. [實查 2026-12-14]

## Data Definitions

- **Coverage**: 44 programs in `data/schools.json` as of 2026-12-15. [實查]
- **`coe: "confirmed"`** (33 programs): official sources confirm the program can sponsor a Student Visa COE. **`coe: "check"`** (11 programs): COE sponsorship is not explicitly confirmed in the guideline — applicants must confirm with the university in advance; the site labels these distinctly and never presents them as confirmed. [實查]
- **`lastVerified`**: date the program's data was last checked against the official source; **`sourceUrl`** links to that official source. Always re-check the official guideline before applying.
- Programs that do not sponsor a COE (pure online / non-COE evening-weekend tracks) are excluded and listed in `data/excluded_schools.json`.

## Environment Variables (names only)

Static site: none. Worker (`worker/wrangler.toml` vars + Wrangler secrets; values are never committed):

`SITE_ORIGIN`, `API_ORIGIN`, `SCHOOLS_JSON_URL`, `FACULTY_PAPERS_JSON_URL`, `INTERVIEW_JSON_URL`, `CURRICULUM_JSON_URL`, `RESEARCH_DAILY_TOKEN_CAP`, `MOCK_DAILY_TOKEN_CAP`, `AI_CONTROL_USAGE_URL`, `MAIL_FROM`, `MAIL_REPLY_TO`, `ALERT_TO` (vars); `RESEND_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SESSION_SECRET`, `SESSION_SECRET_PREV`, `GEMINI_API_KEY`, `ADMIN_GOOGLE_SUBS`, `AI_CONTROL_INTERNAL_API_KEY` (secrets).

---

## Development

Prerequisites: Python 3 and Node.js. No package installation is required for the
SSG or the test suites.

```bash
# Rebuild the static site from data/*.json
python3 scripts/build_site.py

# Verify SEO / deployment safety (canonical, hreflang, sitemap, noindex pages, …)
python3 scripts/verify_seo.py

# /prep/ frontend smoke test (run after a build; tests the generated page)
node scripts/test_prep_frontend.mjs

# Homepage living-cost columns / sorting / column settings smoke test (#145)
node scripts/test_home_frontend.mjs

# Worker unit tests (no wrangler / D1 / Resend / Google account needed)
cd worker
node --test src/*.test.js
```

See [`worker/README.md`](./worker/README.md) and [`worker/TESTS.md`](./worker/TESTS.md)
for Worker architecture, endpoints and test coverage.

---

## Deployment

- **Static site**: GitHub Pages serves this repo's `main` branch at
  `mba.vestential.com`. Generated HTML is committed, so merging to `main`
  publishes automatically — run `build_site.py` + `verify_seo.py` before merging
  any change that touches data or templates.
- **Worker**: deployed manually with Wrangler from `worker/`
  (`npx wrangler deploy`). Secrets are set with `wrangler secret` and never
  committed to Git.
- **Order matters** when a change spans layers: apply new D1 migrations first
  (`npx wrangler d1 migrations apply mba-db --remote`, migrations run in filename
  order), then deploy the Worker, then merge the frontend that depends on the new
  endpoints.

---

## Contact & feedback

Data corrections, questions or suggestions: **[mba@vestential.com](mailto:mba@vestential.com)**

## Disclaimer

Deadlines, exam policies, tuition and visa/HSP rules are compiled from public
official university guidelines for informational reference only. Always verify
with the latest official admissions page before applying, and consult a licensed
Japanese *Gyoseishoshi* (administrative scrivener) for legal or visa advice.
