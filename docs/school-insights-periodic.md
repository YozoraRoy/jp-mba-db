# School insights periodic review (#139)

Cadence: monthly; increase frequency during admissions season.
Registry: ai.vestential.com/schedules (converged schedule registry; the public site only presents data).

Each cycle:
1. Search public alumni/student articles per school (official alumni pages, Substack, note, blogs).
2. Analyse choice-reason themes; update `schoolFeatures` / `choiceReasons` only with traceable sources.
3. Dedupe by normalized URL + title/author; process only new or changed articles.
4. Check existing reference links for breakage; mark/remove dead links, keep `verifiedAt`.
5. AGY review before publishing: copyright (original short summary + link only, no copied text/images/paywall), correct school match, summary not a paragraph-by-paragraph rewrite, program-format differences noted in `programNote`.
6. Report additions, coverage, broken links and pending confirmations on the tracking issue.
