# Ascent — a personal AI career agent

Ascent is a career agent you run for yourself. Every morning it builds a
concrete plan from what is actually on your plate — upcoming interviews,
application deadlines, follow-ups that are due, and the gaps between your
profile and the jobs you want. It tracks applications, scores job
descriptions against your profile transparently, and runs mock interviews
with questions drawn partly from your own projects.

Everything the agent does is visible: each plan item, fit analysis and LLM
call records an inspectable trace of how it was decided.

A project by Sandeep Sagar

**Public demo (fictional sample data, read-only):** https://ascent-0fud.onrender.com

<p>
  <img src="docs/screenshots/today-plan.png" alt="Ascent - today's plan, built from deadlines and interviews, each item with its reason" width="720">
</p>

## What it is

- **Daily plan** — a deterministic planner turns interviews, deadlines,
  overdue follow-ups, applications that have gone quiet, JD-fit prep and
  practice into an ordered task list, each with the reason it was scheduled.
  "Gone quiet" means an application sitting in OA or interview with nothing
  logged on it for 14 days, judged from the activity log rather than from
  edits. Re-running the plan never duplicates tasks you already have.
- **Application tracker** — companies, roles, statuses, deadlines,
  follow-up dates and the pasted job description, all in one place, with how
  long it has been since anything was logged on each one.
- **Prep sheet per application** — one page for one company: the must-have and
  nice-to-have gaps from its latest fit analysis, the upcoming rounds with days
  left, practice logged in the last 30 days, and a checklist in the order a
  person would work (close must-have gaps, then get ready for the nearest
  round). Assembled from stored data only, so it is the same every time.
- **Activity timeline per application** — an append-only log of what happened
  to one application: saved, every status change with the old and new value,
  rounds added or marked done, tasks completed, fit analyses run. It is
  written by the app itself (nothing edits or deletes a line), it holds no
  notes, answers or job-description text, and it shows up both on the
  application's prep sheet and at `GET /api/applications/{id}/activity`.
- **JD fit analysis** — extracts the skills a job description asks for with
  a transparent phrase lexicon (every extracted skill can be pointed to in
  the text), matches them against your profile, lists the gaps, and routes
  each gap to interview-question categories to practice. Gaps are split into
  **must-have and nice-to-have**: a skill inherits the cue next to it
  ("required", "is a plus", "nice to have:"), and each label shows the words
  that decided it. An embedding
  cosine between the JD and your profile summary is shown as a labeled
  signal, not a verdict. Past analyses stay reopenable, and re-running
  the same JD after a profile update shows which gaps closed and which
  are new.

<p>
  <img src="docs/screenshots/prep-sheet.png" alt="Ascent - prep sheet for one application: must-have gaps, rounds and the next steps" width="390">
  <img src="docs/screenshots/fit-priority.png" alt="Ascent - JD fit: must-have gaps separated from nice-to-have gaps, with the cue that decided each label" width="720">
  <img src="docs/screenshots/fit-history.png" alt="Ascent - JD fit history: re-running the same job description against an updated profile shows the gap that closed" width="720">
</p>
- **Mock interviews** — a curated question bank (Python, SQL, DSA, web, ML,
  CS fundamentals, behavioral) plus questions generated from the projects
  in your profile. Answers are recorded with a self-rating so you can see
  practice volume and coverage over time. Interview rounds for real
  applications live next to the tracker, with outcomes logged in place.

<p>
  <img src="docs/screenshots/mock-session.png" alt="Ascent - mock interview session review: three SQL questions with self-ratings and a closing summary" width="720">
</p>
- **Status auto-sync** — adding an interview round moves its application
  forward (applied -> interview, or -> online assessment for an OA), and a
  logged Rejected or Offer outcome closes it. The rule is deterministic:
  forward-only, never touches an application already at offer, rejected or
  withdrawn, and every change is shown with its reason so you can undo it.

<p>
  <img src="docs/screenshots/status-sync.png" alt="Ascent - adding a technical round moves the application from Applied to Interview and says why" width="360">
</p>
- **Plan deep links** — each plan item and open task has a button that jumps
  to what it refers to: the application row, the interview round (briefly
  highlighted), the saved JD analysis, or the practice tab.

<p>
  <img src="docs/screenshots/plan-deeplinks.png" alt="Ascent - plan items with Open round / Open application buttons" width="360">
</p>
- **Weekly review** — a card on the Today tab that counts the last 7 days
  from what you logged: tasks closed, practice answers by category with
  self-rating averages (against the previous 7 days), applications added,
  rounds done, and the skills most often missing in the JDs you analysed.
  The focus suggestions are plain rules, and each one shows the numbers
  behind it (for example, a category averaging 3 or below over at least
  2 answers). No model is involved. Skipping a task now records when it
  was closed, so skipped tasks count too.

<p>
  <img src="docs/screenshots/weekly-review.png" alt="Ascent - weekly review card with counts and focus suggestions, built from fictional sample data" width="360">
</p>
- **Pipeline health** — a card at the top of the Applications tab: how many
  applications sit in each stage, the share that has heard back (of sent
  applications, anything past "applied"; a rejection counts; hidden below 5
  sent), and a "gone quiet" list. An application is flagged only when it is
  still "applied", at least 14 days have passed since the applied date (or
  the day it was saved), no interview round is logged for it, and no
  future follow-up date is set. Each flag shows that rule with the days
  counted. It is read-only, plain rules, and only as accurate as the
  statuses you keep updated.

<p>
  <img src="docs/screenshots/pipeline.png" alt="Ascent - pipeline card with stage counts, heard-back share and two applications that went quiet, built from fictional sample data" width="360">
</p>
- **Crowded days** — under the pipeline on the Applications tab: dates in the
  next 14 days where two or more deadlines or upcoming interview rounds land
  together (crowded day), or three or more across two back-to-back dates (busy
  stretch). Each flag lists the items. Closed applications, finished rounds
  and follow-up dates are not counted, since follow-ups are soft reminders.
  A busy stretch can repeat items from a crowded day it contains. Rules only,
  no model.

<p>
  <img src="docs/screenshots/crowded-days.png" alt="Ascent - crowded days under the pipeline, built from fictional sample data" width="360">
</p>
- **Practice before upcoming rounds** — under the crowded days on the
  Applications tab: for each upcoming round in the next 14 days, how many
  practice answers you logged in the topics that kind of round usually covers
  (technical: Python, SQL, DSA, web, ML, CS; OA: DSA, SQL, Python; HR:
  behavioral, project; phone and other: all), over the last 30 days, with the
  least practiced topic named. "None logged" only means none logged in this
  app. It is a count, not a readiness score.

<p>
  <img src="docs/screenshots/prep-coverage.png" alt="Ascent - practice answers logged per topic before each upcoming round" width="360">
</p>
- **Calendar export** — a button under the application list downloads a
  standard `.ics` file with your upcoming application deadlines, follow-up
  dates (all-day events) and upcoming interview rounds (one-hour events at
  the clock time you entered). Past dates, closed applications (offer,
  rejected, withdrawn) and rounds that are done or cancelled are left out.
  Each event has a stable ID, so importing the file again normally updates
  events instead of duplicating them, though that depends on the calendar
  app. It is read-only and needs your login. It is a file download, not a
  live subscription.

<p>
  <img src="docs/screenshots/calendar-export.png" alt="Ascent - Download dates (.ics) button under the application list, built from fictional sample data" width="360">
</p>
- **Backup export** — a button on the Profile tab downloads one JSON file
  with your profile, skills, projects, applications, interview rounds,
  tasks, practice answers, mock sessions, saved JD analyses and the agent
  trace. It is read-only, needs your login, and leaves out the seeded
  question bank and the passphrase hash, salt and session secret.
  There is no import yet.
- **Applications as CSV** — next to the backup button, one spreadsheet row per
  application (company, role, status, applied date, deadline, follow-up date,
  source, link, notes), in the order you added them. Same read-only rule: it
  reads the application table and writes nothing. Commas, quotes and line
  breaks inside a note are quoted properly, and a free-text cell that starts
  like a formula (`=`, `+`, `-`, `@`, even behind a leading space) gets a
  leading apostrophe so a spreadsheet treats it as text instead of evaluating
  it on open.
- **This week** (`GET /api/weekly`) — one line over the tracked applications:
  applications added, status changes from the activity log, rounds added and
  finished, practice sessions with their average self-rating, and tasks actually
  completed, with a per-day count for the last seven days.
- **A data check** (`GET /api/data-check`) looks for the inconsistencies a
  tracker accumulates: the same company and role saved twice, a round whose
  application is gone, a task pointing at a row that no longer exists, and an
  application nothing was ever logged against. It reports and never repairs.
- **Duplicates are refused, not silently stored** — saving an application
  whose company and role are already on the list answers 409 with the existing
  application's id (case folded, whitespace collapsed), and the form offers to
  open it or to add a second one on purpose (`allow_duplicate`). A different
  role at the same company is not a duplicate.
- **One search box** (`GET /api/search?q=`) over applications, interview
  rounds and tasks. Each hit says which field matched and shows a snippet
  around the word rather than repeating the row, so a match buried in a note is
  visible as such.
- **Import that CSV back** — the same panel takes the file again
  (`POST /api/import/applications.csv`). A cell the export escaped loses
  exactly one apostrophe, so a round trip does not keep adding them; a row
  whose company and role are already in the tracker is skipped, so importing
  the same file twice adds nothing; a row without both is reported and not
  stored; a date that is not `YYYY-MM-DD` is cleared and flagged; an unknown
  status falls back to `saved`. A file whose header has no `company` or `role`
  column is refused before anything is written.

- **Optional LLM features** — an AI prep brief for a fit analysis and AI
  feedback on a practice answer. These are layered on top of the
  deterministic core and are strictly opt-in per call (see Privacy).

## Why the architecture looks like this

The agent's spine is deterministic and testable. Rules, a curated lexicon
and small ONNX embeddings decide what goes on your plan and how a JD maps
to your profile, because those decisions must be explainable in an
interview and reproducible in tests. The LLM is an optional narrator and
coach on top — never the part that decides.

## Access and deployment model

Ascent is single-owner software with two deployment modes:

- **Private instance (default)** — first run asks you to create an owner
  passphrase (salted PBKDF2 hash, standard library only). Every `/api`
  route requires the signed, expiring HttpOnly session cookie it issues;
  there is no unauthenticated read or write. Run it on your own machine
  (`python run.py` or Docker) and your data never leaves your hands.
- **Public demo (`ASCENT_DEMO=1`)** — for showcasing. Reads are open, but
  every mutation is rejected (`demo_read_only`), the LLM endpoints are
  refused, and the LLM client is force-disabled so a configured key cannot
  be spent by public traffic. Seed it with `samples/seed_demo.py`
  (fictional persona) — there is no way to enter real personal data.

Free-hosting note: free web-service tiers (e.g. Render) have ephemeral
filesystems, so SQLite there is not durable — fine for the stateless-ish
demo, not for your private data. Your private instance belongs on your own
machine; durable free hosting for it is a separate decision.

Set `ASCENT_SECURE_COOKIE=1` when serving over HTTPS.

## Privacy: preview before send

Free LLM tiers may review submitted content, so Ascent treats every
outbound call as a privacy decision:

1. **Minimal construction** — payloads are built server-side from only the
   fields a feature needs (e.g. a skill list, or one question plus the
   answer just typed). Stored profile data is never attached silently.
2. **Preview before send** — the UI shows the exact system instruction and
   message that would be sent. The send endpoint re-reads the stored
   payload by id (the client cannot alter it after preview) and verifies
   its hash before calling a provider.
3. **Policy guard** — `app/llm/policy.py` inspects every payload for
   configured personal terms and generic patterns (emails, phone-like
   numbers, long identifiers). Modes: `block` (default — refuse),
   `redact` (mask, then send), `allow` (fictional test data only). The
   guard is a backstop; the construction rules and the preview are the
   real boundary.
4. **Budget caps** — per-IP and global daily call limits; a free-tier
   exhaustion stops the feature, it never falls over into a paid plan.
5. **Trace** — every send is recorded in `agent_run` with the guard's
   decision.

No LLM provider key is required to run the app; without one the
deterministic features work fully and the AI buttons report that LLM is
not configured.

## Tech stack

Python · FastAPI · SQLite · scikit-learn · ONNX Runtime (all-MiniLM-L6-v2,
384-dim, quantized, baked into the image) · vanilla HTML/CSS/JS (mobile-first)

LLM provider is pluggable: Gnani Vachana (OpenAI-compatible) or any
OpenAI-compatible endpoint, via environment variables.

## How to run it

```bash
pip install -r requirements.txt
python run.py          # http://localhost:8000
```

Demo persona (fictional — for screenshots and demos only):

```bash
ASCENT_DEMO=1 python samples/seed_demo.py
```

Configuration (all optional):

| Env var | Purpose |
| --- | --- |
| `ASCENT_DB` | SQLite path (default `./ascent.db`) |
| `LLM_PROVIDER` | `gnani` or `openai`-compatible |
| `LLM_API_KEY` | Provider key (server-side only) |
| `LLM_BASE_URL` / `LLM_MODEL` | Endpoint and model |
| `LLM_PRIVACY_MODE` | `block` (default) / `redact` / `allow` |
| `LLM_PII_TERMS` | JSON list of personal terms the guard must catch |
| `LLM_PER_IP_DAILY_LIMIT` / `LLM_GLOBAL_DAILY_LIMIT` | Call budgets |

## Docker / deploy

```bash
docker build -t ascent .
docker run -p 8000:8000 -v ascent-data:/data ascent
```

The image is self-contained (embedding model included); no network calls
are needed at runtime unless an LLM provider is configured. Deploys as-is
on a free web-service tier such as Render.

## Limits

- **One person, one database.** There is no multi-user model: an owner access
  code protects a single deployment, and every row belongs to that owner.
- **The planner is rules, not a model.** It orders what you have logged and
  says why; it knows nothing you have not entered.
- **Fit analysis is lexical.** Skills are matched against a curated lexicon,
  so it measures word overlap with a job description, not understanding of it.
- **LLM features are optional.** Without a key the core product works offline;
  on the public demo they are switched off entirely.
- **The evals are regression guards, not validation.** The fixtures were
  written by the same person as the matcher, so they catch regressions and
  prove nothing about performance on unseen job descriptions.
- **Free-tier hosting sleeps.** The public demo can take up to a minute to
  wake, and it ships with fictional sample data, read-only.

## Tests and evaluations

```bash
python -m pytest tests/ -q     # 170 tests: planner, fit, priority split, prep sheet, interview, skill matcher, privacy guard, API, LLM flow
python evals/run_evals.py      # extraction (3 sets) / priority (v4) / planner-ordering / fit fixtures
```

The eval harness measures JD skill extraction (precision/recall against
hand-labeled job descriptions), planner ordering, and fit matched/missing
separation. Fixture limits are stated in the harness itself: 5
hand-labeled cases written by the same author as the matcher, with
annotations completed during development — they are exploratory regression
guards, not an independent validation set, and support no performance
claim beyond those cases. LLM output quality is not measured here and
would need a configured provider plus its own labeled set.

A second fixture set (`evals/jd_fixtures_v2.json`, 10 cases) targets words
that are also ordinary English or abbreviations: Go, R, Express, Render,
Spring, REST, Node, ml. It was written before running the matcher. First run
before any fix: precision 0.792, recall 0.955, which exposed real bugs ("go
through the logs" read as the Go language, "the rest of the day" read as
REST API, "500 ml" read as Machine Learning, "R&D" read as R). Those words
now count only in their technical spelling, covered by
`tests/test_skill_ambiguity.py`. After the fix: precision 0.978, recall 1.0.
One false positive remains and is listed in the report rather than hidden:
"leadership" as a plain noun. A later rule drops a skill that sits inside a
longer skill phrase ("GitHub" inside "GitHub Actions"); that also meant
removing one label from the first set, noted in its annotation_notes. Same author as the matcher, so this is still a development
guard, not an independent validation.

A fourth set (`evals/jd_fixtures_v4.json`, 14 cases, 45 labelled skills) was
written on 2026-12-09 for the must-have / nice-to-have split, before the
priority pass was run on it. It covers headings ("Nice to have:" bullets),
inline cues ("is a plus", "required", "bonus points"), soft phrasing
("familiarity with", "exposure to"), label lines ("Must have: ...") and
postings with no cues at all. First run: 44 of 45 labels correct (accuracy
0.978), nice-to-have precision 1.0, recall 1.0. The one miss was a wrong key
in the fixture, not a wrong verdict: it asked for "Spring" while the extractor
reports "Spring Boot". No rule was changed after seeing the set. The split is
a rule system, not a reader of intent: a posting that lists everything in one
comma sentence with no cues comes out all must-have, and every verdict shows
the cue and the sentence it came from so a wrong call is visible.

A third set (`evals/jd_fixtures_v3.json`, 12 cases) was written on 2026-12-06
before running the matcher. It mixes ordinary-word collisions (excel, spark,
rails, lambda, swift, mocha, "C-level", Oracle) with formatting variety
(version numbers, slash lists, "no X experience needed"). First run before
any fix: precision 0.907, recall 0.961 (5 false positives, 2 misses). Four
causes were fixed with tests: "lambda functions" in Python read as AWS Lambda
(Lambda now needs its capitalised spelling), HTML5 and CSS3 were missed,
"C-level" and "Vitamin C" read as the C language, and skills inside "No Java
or C# experience needed" were counted. After the fixes: precision 0.981,
recall 1.0. One error stays listed in the report: Oracle as a company name
reads as the database, because telling them apart needs context the phrase
matcher does not use. The "no X experience" rule is deliberately narrow (it
stops at commas and sentence ends), so other phrasings of negation are not
handled. Same author as the matcher, so this is still a development guard.

## Project layout

```
app/
  main.py            FastAPI routes
  db.py              SQLite schema + helpers
  agent/
    planner.py       daily-plan rules
    fit.py           JD fit engine
    prep_sheet.py    per-application interview sheet, with its history
    interview.py     question bank, sessions, stats
    data/            curated question bank
  nlp/
    skills.py        transparent skill lexicon + phrase matcher
    priority.py      must-have vs nice-to-have cues for JD skills
    extract.py       JD structure extraction
    embed.py         ONNX MiniLM embeddings
  llm/
    client.py        provider clients + budget caps
    policy.py        privacy guard (block/redact/allow)
    features.py      preview-before-send payload flow
  static/index.html  the whole UI
evals/               fixture-based evaluation harness
samples/seed_demo.py fictional demo persona
tests/               the test suite (167 tests)
```
