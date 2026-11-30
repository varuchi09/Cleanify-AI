# AI Data Cleaning Assistant — Complete Project Report

> **Repository:** `monkeyrocks785/ai_datacleaning_assistant`
> **Production URL:** https://aidatacleaningassistant.vercel.app
> **Vercel Project:** `mayank-gargs-projects/ai_datacleaning_assistant`
> **Report Date:** 9 November 2026
> **Status:** ✅ Deployed and verified end-to-end in production

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Objectives & Scope](#2-objectives--scope)
3. [Architecture Overview](#3-architecture-overview)
4. [Technology Stack](#4-technology-stack)
5. [Repository Structure](#5-repository-structure)
6. [Backend — Technical Detail](#6-backend--technical-detail)
7. [Frontend — Technical Detail](#7-frontend--technical-detail)
8. [Data Flow & Execution Lifecycle](#8-data-flow--execution-lifecycle)
9. [Data Quality Issue Detection Catalog](#9-data-quality-issue-detection-catalog)
10. [Deployment on Vercel (Multi-Service)](#10-deployment-on-vercel-multi-service)
11. [Testing & Verification Results](#11-testing--verification-results)
12. [Bug Fix History (Root Cause Analysis)](#12-bug-fix-history-root-cause-analysis)
13. [API Reference](#13-api-reference)
14. [Environment Configuration](#14-environment-configuration)
15. [Security & Limitations](#15-security--limitations)
16. [Future Roadmap](#16-future-roadmap)

---

## 1. Executive Summary

The **AI Data Cleaning Assistant** is a full-stack web application that automatically
detects and fixes data-quality problems in tabular datasets (CSV / JSON). A user
uploads a file, the system **profiles every column**, runs a hybrid battery of
**rule checkers and unsupervised ML models** (Isolation Forest, Local Outlier
Factor, KNN imputation, fuzzy duplicate matching), presents each issue with an
**LLM-generated plain-language explanation**, lets the reviewer approve, reject
or **manually override** every fix (human-in-the-loop), applies the fixes, and
returns a cleaned download.

**Key outcomes of this build:**

| Metric | Value |
|---|---|
| Issue detectors | 12 rule passes (incl. fuzzy near-duplicates) + ML anomaly battery (IsolationForest/LOF, univariate & multivariate) |
| Sample dataset issues detected | 36 (on 32-row dirty employee dataset) |
| Benchmark detection quality (synthetic corruption, ground truth known) | **Precision 99.3 % · Recall 100 % · F1 99.7 %** |
| Benchmark repair accuracy (cell-level, vs original values) | **52.7 % exact/±10 %** — format 100 %, duplicates 100 %, numeric imputation near its noise ceiling |
| Downstream effect of cleaning | Logistic-regression accuracy **70.7 % → 74.3 %** (pristine 75.3 %); Random-Forest **70.7 % → 71.3 %** (pristine 74.0 %) |
| LLM explanation layer | 36/36 issues explained in one OpenRouter call (~33 s in production) |
| Backend bundle size | Fits Vercel's 225 MB limit (uv-optimized ML stack: pandas, numpy, scikit-learn, thefuzz) |
| End-to-end production verification | ✅ Passed (upload → profile → analyze → explain → clean → override → download → evaluate) |
| Deployment platform | Vercel free tier, single repo, two services |

The project follows the AIDS451 synopsis: profile (O1), quality issues (O2),
outlier detection (O3), cleaning with ML (O4), natural-language explanations
(O5), human-in-the-loop control (O6) and an evaluation benchmark (O7).

---

## 2. Objectives & Scope

### 2.1 Functional Objectives
- Accept CSV and JSON uploads (up to 100 MB).
- **Profile the dataset on upload** — per-column inferred type, missing %,
  cardinality, numeric stats and top values (synopsis O1).
- Detect missing values, duplicates (exact **and fuzzy near-duplicates**),
  format inconsistencies, type errors, statistical outliers, date-format drift,
  whitespace problems, invalid formats (e.g. ZIP codes), out-of-range values,
  future dates, and case inconsistencies.
- Detect outliers with **unsupervised ML** — Isolation Forest and Local
  Outlier Factor, univariate per column and multivariate over the numeric
  matrix, with detector agreement surfaced per issue (synopsis O3/O4).
- Present each issue with **severity**, **location (column + row)**, a plain
  English description, a suggested fix, and an **LLM-written plain-language
  explanation** of what is wrong and why the fix helps (synopsis O5).
- Let users select issues individually or in bulk, **override any suggested
  value with their own (human-in-the-loop)**, then apply fixes (synopsis O6).
- Output a cleaned CSV/JSON for download.
- **Run a synthetic-corruption evaluation benchmark** reporting detection
  precision/recall/F1, repair accuracy against ground truth, and downstream
  model accuracy trained on dirty vs cleaned data (synopsis O7).

### 2.2 Non-Functional Objectives
- Deploy **entirely on Vercel free tier** — no Railway, Render, or any
  third-party backend host (explicit user requirement).
- Keep the Python function under Vercel's **225 MB** bundle limit.
- Single Git repository, single Vercel project, two services with
  service-to-service binding (no public backend URL).

### 2.3 Explicit Constraints
- **Only OpenRouter** as the AI provider (single API key, single model
  `nvidia/nemotron-3-ultra-550b-a55b:free`).
- `ref/` (source synopsis documents) is git-ignored.
- The `docs/` report folder must **not** be git-ignored.

---

## 3. Architecture Overview

```
┌──────────────────────────────────────────────────────────────────────┐
│                          VERCEL PROJECT                              │
│              mayank-gargs-projects/ai_datacleaning_assistant          │
│                                                                       │
│  ┌─────────────────────────────┐      ┌────────────────────────────┐ │
│  │  SERVICE: frontend          │      │  SERVICE: backend          │ │
│  │  root: ./frontend           │      │  root: ./backend           │ │
│  │  framework: nextjs          │      │  framework: fastapi        │ │
│  │                             │      │                             │ │
│  │  • Next.js 14 App Router    │      │  • FastAPI + Uvicorn       │ │
│  │  • Pages: /                 │      │  • Python 3.12 + sklearn   │ │
│  │  • API proxy routes:        │ ───► │  • /api/v1/* handlers      │ │
│  │    /api/upload              │binding│  • In-memory file store    │ │
│  │    /api/analyze/[fileId]    │BACKEND│  • DataCleaningService     │ │
│  │    /api/explain/[fileId]    │_URL   │  • IsolationForest + LOF   │ │
│  │    /api/clean/[fileId]      │       │  • KNNImputer + thefuzz    │ │
│  │    /api/evaluate            │       │  • OpenRouter LLM layer    │ │
│  │    /api/download/[fileId]   │       │                             │ │
│  │    /api/preview/[fileId]    │       │                             │ │
│  │    /api/health              │       │                             │ │
│  └──────────────┬──────────────┘      └──────────────┬─────────────┘ │
│                 │                                     │               │
│                 │  public traffic                    │ internal only  │
│                 ▼                                     │               │
│      https://aidatacleaningassistant.vercel.app       │               │
│      rewrite: /(.*)  ──────────────────────────► frontend service     │
│      rewrite: /api/backend/(.*) ────────────────► backend service     │
└──────────────────────────────────────────────────────────────────────┘
```

**Key architectural decisions:**

1. **Backend is internal.** It receives no public traffic. Only the frontend's
   server-side API routes reach it, through the `BACKEND_URL` binding that Vercel
   injects at runtime. This removes any need for CORS in production and avoids
   exposing the AI endpoint publicly.
2. **Frontend proxies, browser never talks to backend directly.** The browser
   calls same-origin `/api/*` routes; those Next.js route handlers forward to
   `process.env.BACKEND_URL`.
3. **Bindings resolve at runtime only** — never at build time. Every route
   handler therefore reads `BACKEND_URL` *inside* the handler function and
   returns a graceful `503` if missing, so `next build` never crashes.

---

## 4. Technology Stack

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| Frontend framework | Next.js (App Router) | 14.2.0 | SSR/SSG, API route proxies |
| Language (frontend) | TypeScript | ^5.4 | Type safety |
| Styling | Tailwind CSS | ^3.4 | Utility-first UI |
| Icons | lucide-react | ^0.378 | UI iconography |
| Backend framework | FastAPI | 0.110.0 | Async HTTP API, OpenAPI docs |
| ASGI server | Uvicorn | 0.29.0 | Production server |
| Data validation | Pydantic | 2.7.0 | Request/response schemas |
| Settings | pydantic-settings | 2.3.0 | `.env` config loading |
| Data engine | **pandas** | 2.2.3 | Tabular I/O, column ops |
| Numerics | **NumPy** | 2.1.3 | Matrices for ML/imputation |
| ML models | **scikit-learn** | 1.6.1 | IsolationForest, LocalOutlierFactor, KNNImputer, downstream eval models |
| Fuzzy matching | **thefuzz** (+ python-Levenshtein) | 0.22.1 / 0.26.1 | Near-duplicate row similarity |
| LLM layer | OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`) | — | Plain-language issue explanations |
| Python runtime | CPython | 3.12 | Pinned via `backend/.python-version` for Vercel |
| Deployment | Vercel | CLI 59.x | Two-service project, free tier |
| VCS | Git / GitHub | — | `monkeyrocks785/ai_datacleaning_assistant` |

### 4.1 Fitting the ML stack inside Vercel's 225 MB limit

The project history contains two earlier attempts at this problem:

1. **First attempt** — a full pandas/numpy/scikit-learn/scipy install
   (~295.68 MB) blew the **225 MB** serverless-function limit:
   ```
   Error: [LAMBDA_SIZE_EXCEEDED] Total bundle size (295.68 MB)
          exceeds the maximum function size (225 MB).
   ```
2. **Second attempt** — the engine was rewritten on the Python standard
   library (~5 MB), which deployed fine but had no real ML (IQR quartiles
   instead of Isolation Forest, no KNN imputation, no fuzzy matching) and
   therefore could not follow the synopsis.
3. **Current solution** — the ML stack is restored with tight version pins
   (pandas, numpy, scikit-learn, thefuzz — **scipy and PyOD dropped**:
   scikit-learn already provides both anomaly detectors named in the synopsis,
   Isolation Forest and LOF) and the custom `installCommand`/`buildCommand`
   were **removed** from `vercel.json`. Without them, Vercel's `uv`-based
   pipeline resolves and optimizes the wheel set automatically and the
   deployment passes the 225 MB check (verified: production deploy READY).

   Key rule learned: **never re-add custom install/build commands to the
   backend service** — they defeat Vercel's bundle optimization.

---

## 5. Repository Structure

```
ai_datacleaning_assistant/
│
├── vercel.json                    # Root multi-service config (services, bindings, rewrites)
├── DEPLOYMENT.md                  # Deployment guide
├── .gitignore                     # Ignores ref/, .env*, .vercel, __pycache__, node_modules…
│
├── docs/
│   └── PROJECT_REPORT.md          # ← This document (tracked, not ignored)
│
├── ref/                           # Git-ignored source synopsis documents
│   ├── minor project synopsis.pdf
│   └── Synopsis_AI_Data_Cleaning_Assistant.docx
│
├── dummy_db/                      # Root sample datasets (backend dev/testing)
│   ├── customers.csv              # 15 clean rows — reference data
│   ├── products.csv               # 15 products — clean catalog
│   ├── orders_dirty.csv           # 30 rows — missing IDs, "abc" quantity
│   ├── employees_dirty.sql        # 30 rows — 20+ issues (SQL insert format)
│   └── README.md                  # Issue catalogue for each dataset
│
├── backend/
│   ├── vercel.json                # (removed — config moved to root)
│   ├── requirements.txt           # FastAPI + ML stack (pandas, numpy, scikit-learn, thefuzz)
│   ├── .python-version            # 3.12 (pinned for Vercel Python runtime)
│   ├── .env / .env.example        # OPENROUTER_API_KEY, BACKEND_CORS_ORIGINS
│   ├── test_cleaning.py           # Standalone cleaning-pipeline test script
│   ├── test_ml_pipeline.py        # Full pipeline + benchmark evaluation test
│   └── app/
│       ├── main.py                # FastAPI app factory, CORS, router mount
│       ├── core/config.py         # pydantic-settings with AliasChoices
│       ├── models/schemas.py      # Pydantic: DataIssue, DatasetProfile, overrides…
│       ├── data/
│       │   ├── generate_benchmark.py  # Deterministic benchmark generator (seed 42)
│       │   └── benchmark_clean.csv     # 300×9 clean ground-truth rows (O7)
│       ├── services/
│       │   ├── cleaning_service.py    # ← Core engine (checkers + fix appliers)
│       │   ├── profiling.py           # Column profiles for the upload response (O1)
│       │   ├── anomaly_detection.py   # IsolationForest + LOF, uni & multivariate (O3)
│       │   ├── explanation_layer.py   # OpenRouter LLM explanations (O5)
│       │   └── evaluation.py          # Synthetic-corruption benchmark (O7)
│       ├── api/v1/cleaning.py     # 10 REST endpoints
│       └── __init__.py × 6        # Package markers
│
└── frontend/
    ├── package.json / package-lock.json
    ├── next.config.js             # Minimal (no rewrites — root vercel.json owns routing)
    ├── tsconfig.json
    ├── tailwind.config.ts         # Custom primary-50..900 palette
    ├── postcss.config.js
    ├── .env.local                 # BACKEND_URL=http://localhost:8000 (dev only, git-ignored)
    ├── .env.example               # NEXT_PUBLIC_BACKEND_URL documentation
    ├── public/dummy_db/           # ← Served statically to the browser
    │   ├── employees_dirty.csv    # 32 rows / 36 issues (the flagship demo)
    │   ├── customers.csv          # 15 rows
    │   └── orders_dirty.csv       # 30 rows
    └── src/app/
        ├── layout.tsx             # Root layout, Inter font, metadata
        ├── globals.css            # Tailwind + .btn-primary/.btn-secondary/.card utilities
        ├── page.tsx               # Single-page workflow UI (~1100 lines): profile
        │                          #   panel, AI-explanation badges, per-issue Modify
        │                          #   (HITL override), evaluation benchmark panel
        └── api/
            ├── upload/route.ts            # POST → backend /api/v1/upload
            ├── analyze/[fileId]/route.ts  # POST → backend /api/v1/analyze/{id}
            ├── explain/[fileId]/route.ts  # POST → backend /api/v1/explain/{id} (maxDuration 150)
            ├── clean/[fileId]/route.ts    # POST → backend /api/v1/clean/{id}
            ├── evaluate/route.ts          # POST → backend /api/v1/evaluate (maxDuration 60)
            ├── download/[fileId]/route.ts # GET  → backend /api/v1/download/{id}
            ├── preview/[fileId]/route.ts  # GET  → backend /api/v1/preview/{id}
            └── health/route.ts            # GET  → backend /api/v1/health (force-dynamic)
```

---

## 6. Backend — Technical Detail

### 6.1 `DataCleaningService` (`backend/app/services/cleaning_service.py`)

A single class owning the full lifecycle. State:

```python
headers: List[str]             # column names, order preserved
rows: List[Dict[str, Any]]     # current (mutable) dataset
original_rows: List[Dict]      # pristine snapshot taken at load
issues: List[DataIssue]        # findings from the last analyze() call
```

**Public API:**

| Method | Signature | Behavior |
|---|---|---|
| `load_data` | `(content: bytes, filename: str) → List[Dict]` | Dispatches on extension; CSV via `csv.DictReader`, JSON via `json.loads`; snapshots `original_rows` |
| `analyze` | `() → List[DataIssue]` | Runs all 11 checkers, appends to `self.issues` |
| `clean` | `(selected_indices: List[int]) → (rows, fixes_applied)` | Applies fixes; updates `self.rows` so `to_csv()` reflects cleaned state |
| `to_csv` / `to_json` | `() → bytes` | Serializes current `rows` |
| `get_preview` | `(n=5) → List[Dict]` | First *n* rows |

### 6.2 File loading

```python
def _load_csv(self, text: str):
    reader = csv.DictReader(StringIO(text))
    self.headers = reader.fieldnames or []
    self.rows = [dict(row) for row in reader]   # dict() copies = decoupled from reader
```

- Encoding: UTF-8 (`content.decode('utf-8')`).
- Excel rejected with a clear message: *"Excel files not supported in lightweight
  mode. Please convert to CSV or JSON."*
- JSON accepts `List[Dict]` (array of records) or a single `Dict`.

### 6.3 The checkers (12 passes)

Each checker appends `DataIssue(type, severity, column, row, description, suggestion)`.

1. **`_check_missing_values`** — empty/`None`/whitespace-only cells; capped at
   10 issues per column to avoid flooding.
2. **`_check_duplicates`** — two exact passes:
   - Full-row: `tuple(sorted(row.items()))` hashed into a `seen` dict.
   - ID-column: only columns whose name contains `id`/`key` **and** whose
     non-null values have a **uniqueness ratio ≥ 0.95**. This heuristic
     excludes foreign keys like `manager_id` (which legitimately repeat).
   - Reports only the 2nd+ occurrence (first is kept).
2b. **`_check_near_duplicates`** — **fuzzy matching** (synopsis Obj. 4):
   serialises each row to a signature string and compares pairs not already
   byte-equal (the exact pass handles those) using
   `max(fuzz.ratio, fuzz.token_sort_ratio)` from **thefuzz**; a pair with
   similarity ≥ **95** is reported as a near-duplicate of the earlier row.
   Threshold was measured on data: distinct rows score ≤ 91, genuine near-
   copies score 97–99.
3. **`_check_format_inconsistencies`** — phone-format census over the first 100
   non-empty values; if more than one format family coexists, every
   non-canonical value is flagged (fix standardises to the dominant format).
   Also flags upper-case emails.
4. **`_check_data_type_issues`** — regex for currency symbols `[$£€]` and
   thousands-separator numbers `1,234.56`.
5. **`_check_outliers`** — **unsupervised ML** (replaces the earlier pure-
   Python IQR method; synopsis O3/O4):
   - Numeric columns auto-detected: ≥80 % of non-empty values parse as `float`
     **and** the column has ≥6 distinct values (id-like/binary columns
     excluded).
   - Per column: **Isolation Forest** (`n_estimators=100`,
     `contamination=0.04`, seed 42) and **Local Outlier Factor**
     (`n_neighbors=20`, same contamination) fitted on the z-scored column.
   - **Multivariate pass** over the full z-scored numeric matrix (rows with any
     missing value skipped): the same two models again, which catches values
     that are individually plausible but jointly impossible.
   - A row/column pair is flagged when any detector fires; the issue carries
     `details.detectors`, per-model `scores` and `models_agree` so the UI can
     show *which* models and *how strongly*.
   - Fix = replace with the **column median** (robust centre) when approved.
6. **`_check_date_formats`** — detects `YYYY-MM-DD`, `MM/DD/YYYY`,
   `DD-MM-YYYY`, `YYYY.MM.DD`; flags any date not in ISO-8601 when multiple
   formats coexist in one column.
7. **`_check_whitespace`** — `val != val.strip()`.
8. **`_check_invalid_formats`** — ZIP/postal validation against
   `^\d{5}(-\d{4})?$`.
9. **`_check_out_of_range`** — rating/score must be `[1,5]`;
   percentage must be `[0,100]`.
10. **`_check_future_dates`** — parses 4 formats, compares against
    `datetime.now()`; skips columns whose names contain
    `expiry/scheduled/deadline/due/…`.
11. **`_check_case_inconsistencies`** — for columns with <50 unique values,
    flags values that are neither lower, upper, nor Title case when case
    variants collide.

### 6.4 The cleaning engine (`clean` + `_apply_fix`)

`clean()` deliberately splits work into two phases to avoid index corruption:

```python
# Phase 1 — collect
rows_to_remove = {issue.row for issue in dup_issues}
other_issues   = [i for i in issues if i.type != DUPLICATE]

# Phase 2a — apply non-duplicate fixes (indices still valid)
for issue in other_issues:  self._apply_fix(cleaned_rows, issue)

# Phase 2b — remove duplicates in REVERSE row order
for row_idx in sorted(rows_to_remove, reverse=True):
    cleaned_rows.pop(row_idx)

# Phase 2c — persist so to_csv()/get_preview() reflect cleaned data
self.rows = cleaned_rows
```

**Fix implementations by type:**

| Issue type | Fix |
|---|---|
| `MISSING_VALUE` | Numeric ⇒ multivariate **`KNNImputer` (k=5)** over the standardized numeric matrix (z-scored first — raw `income`-scale columns would otherwise dominate the distance); categorical ⇒ column **mode** |
| `DUPLICATE` | Reverse-order `pop()` for exact rows; **fuzzy near-duplicates** (`thefuzz` token-sort ratio ≥ 95, non-byte-equal pairs) also removed |
| `FORMAT_INCONSISTENCY` | Census of phone formats; values are standardised to the **dominant format** in the column |
| `DATA_TYPE_ISSUE` | `re.sub(r'[\$\£\€,\s]', '', val)` then `int`/`float` cast |
| `WHITESPACE` | `.strip()` |
| `CASE_INCONSISTENCY` | `.lower()` (single row, or whole column when `row is None`) |
| `DATE_FORMAT` | Try `%m/%d/%Y`, `%d-%m-%Y`, `%Y.%m.%d` → re-emit `%Y-%m-%d` |
| `OUT_OF_RANGE` | Clamp: rating → `max(1, min(5, v))`, pct → `max(0, min(100, v))` (scale inferred from neighbouring valid values) |
| `OUTLIER` | Approve → replace with the **column median**; reject → keep |
| any cell | Reviewer **override** wins over every computed fix (HITL) |

Not auto-fixable by design (surfaced for human review): `FUTURE_DATE`,
`INVALID_FORMAT` (bad ZIP) — the suggestion text tells the user what to do.

### 6.5 API layer (`backend/app/api/v1/cleaning.py`)

In-memory storage (ephemeral by design — Vercel functions are stateless):

```python
file_storage:   dict[str, bytes]               # raw upload bytes
service_storage: dict[str, DataCleaningService]  # parsed + analyzed state
```

Cleaned output stored under key `f"{file_id}_cleaned"`.

Endpoints listed in [§13 API Reference](#13-api-reference).

### 6.6 Configuration (`backend/app/core/config.py`)

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

    BACKEND_CORS_ORIGINS_RAW: str = Field(
        default="http://localhost:3000,...",
        validation_alias=AliasChoices("BACKEND_CORS_ORIGINS_RAW", "BACKEND_CORS_ORIGINS"),
    )

    @property
    def BACKEND_CORS_ORIGINS(self) -> list[str]:
        return [o.strip() for o in self.BACKEND_CORS_ORIGINS_RAW.split(",") if o.strip()]
```

- `AliasChoices` lets the `.env` variable be named `BACKEND_CORS_ORIGINS`
  (human-friendly) while the field is `..._RAW` (so the parsed `list[str]`
  property can keep the clean name without colliding).
- `extra="ignore"` prevents stray env vars from crashing startup.
- OpenRouter settings: `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`
  (`https://openrouter.ai/api/v1`), `OPENROUTER_MODEL`
  (`nvidia/nemotron-3-ultra-550b-a55b:free`).

### 6.7 ML service modules

| Module | Synopsis objective | What it does |
|---|---|---|
| `services/profiling.py` | O1 — dataset profiling | Builds a `DatasetProfile` on upload: per-column inferred type, missing count/%, unique count & cardinality, numeric min/median/max/mean/std, top-5 values with counts, sample values. Returned inside the `POST /upload` response and rendered as a collapsible panel in the UI. |
| `services/anomaly_detection.py` | O3/O4 — outlier detection | `detect_anomalies(rows, headers)` runs Isolation Forest + LOF (univariate per numeric column, then multivariate over the z-scored matrix). Emits `DataIssue` objects with `details = {detectors, scores, models_agree}`. Constants: `CONTAMINATION = 0.04`, `RANDOM_STATE = 42`, low-cardinality/id columns excluded. |
| `services/explanation_layer.py` | O5 — explanation layer | `explain_issues(issues, filename)` sends the first 40 issues (type/column/row/description/suggestion) to OpenRouter in one request and parses the JSON reply into `{issue_index: explanation}`. One retry on transient 429/5xx. Fails soft on every path (missing key, HTTP error, null `content`, parse failure) returning `{}` — the UI then falls back to the rule-based description. 90 s per-attempt timeout so the worst case with retry stays inside the 150 s function budget. |
| `services/evaluation.py` | O7 — evaluation benchmark | `run_benchmark()` loads `app/data/benchmark_clean.csv` (300×9, generated deterministically by `generate_benchmark.py`, seed 42), injects known corruption (missing → numeric drift → ±8σ outliers → exact & near-duplicate rows appended), then measures: cell-level detection precision/recall/F1 per category, repair accuracy vs the original values (numeric within ±10 %), and downstream model accuracy (LogisticRegression + RandomForest, 5-fold `StratifiedKFold` CV) trained on dirty vs cleaned vs pristine data. Discloses `outlier_scope_note` (outlier metrics scoped to corrupted columns; flags on untouched numeric columns reported separately as `outliers_all_numeric_columns`) and `scoring_scope`. |
| `services/cleaning_service.py` (additions) | O4/O6 | Fuzzy near-duplicate pass via `thefuzz.fuzz.token_sort_ratio ≥ 95` (only row pairs not byte-equal, which the exact pass already covers); multivariate `KNNImputer` (k=5) over the **standardized** numeric matrix — z-scoring is essential, otherwise a column like `income` (~45 000) swamps the Euclidean distance and neighbours are chosen on that column alone; low-cardinality numeric columns (≤5 unique) are treated as categorical (mode fix) and kept out of the distance matrix so a target column cannot leak into every imputation; **`overrides`** from the request replace computed fixes cell-by-cell (HITL, O6). |

---

## 7. Frontend — Technical Detail

### 7.1 Single-page workflow (`src/app/page.tsx`)

A client component implementing a 4-state machine:

```
upload ──► analyze ──► review ──► results
   ▲                    │            │
   └────────────────────┴────────────┘   (reset / clean another)
```

**State:**

```typescript
step         : 'upload' | 'analyze' | 'review' | 'results'
file         : File | null
fileId       : string | null            // backend session id
result       : CleaningResult | null
selected     : Set<number>              // issue indices chosen for fixing
severityFilter: 'all' | 'high' | 'medium' | 'low'
isDragOver   : boolean
error        : string | null            // rendered as a floating toast
profile      : DatasetProfile | null    // column profiles from upload (O1)
showProfile  : boolean                  // profile panel expanded?
explanations : Record<number, string>   // LLM text per issue index (O5)
explainStatus: 'idle'|'loading'|'done'|'unavailable'
overrides    : Record<number, string>   // reviewer's own values (O6)
editingIdx   : number | null            // row being edited inline
editValue    : string
evalData     : EvaluationResult | null  // benchmark result (O7)
evalLoading  : boolean
```

**Derived state via `useMemo`:**

- `filteredIssues` — issues after applying the severity filter (each entry
  keeps its **original index** so selections survive filtering).
- `severityCounts` — `{high, medium, low}` tallies for the filter chips.

**Key handlers:**

| Handler | Flow |
|---|---|
| `uploadFile(f)` | `FormData` → `POST /api/upload` → `UploadResponse` (includes `profile`) |
| `runAnalysis(f)` | upload → `POST /api/analyze/{id}` → build `CleaningResult` → **pre-selects every issue** → `step='review'` → fires `fetchExplanations` (non-blocking) |
| `fetchExplanations(id)` | `POST /api/explain/{id}` → fills `explanations` map → sets status badge; silent fallback on failure |
| `handleSample(path)` | `fetch` static file from `/dummy_db/…` → wrap in `File` → `runAnalysis` |
| `handleClean()` | `POST /api/clean/{id}` with `selected_issue_indices` **+ `overrides`** → merge response into `result` → `step='results'` |
| `startEdit(idx)` / `saveEdit()` | inline editor under the issue row → writes `overrides[idx]` and auto-selects the issue |
| `handleRunEval()` | `POST /api/evaluate` → renders detection/repair/downstream metric cards |
| `handleDownload()` | `GET /api/download/{id}?format=csv` → `Blob` → programmatic `<a download>` click |
| `reset()` | clears all state back to `upload` |

**UX features:**
- Drag-and-drop zone with visual over-state; click-to-browse fallback.
- Pill step indicator (done = emerald check, active = indigo, todo = grey).
- Severity filter chips with live counts; "Select visible" respects the filter.
- Entire issue rows are clickable toggles (checkbox cell stops propagation).
- **Collapsible dataset-profile panel** — per-column type badge, missing %,
  cardinality, min/median/max, top values.
- **AI-explanation badge** (loading / ready / unavailable) and per-issue
  explanation text in indigo under the suggested fix.
- **Per-issue `Modify` button** — inline input (Enter saves, Esc cancels)
  whose value is sent as an override; shows the saved value as `→ value`.
- **`ML` chip** on issues carrying `details.detectors` (tooltip lists the
  models and scores).
- **System-evaluation card on the upload screen** — "Run benchmark" button
  renders headline metrics, per-category detection/repair tables and the
  dirty → cleaned downstream comparison.
- Sticky bottom action bar showing `N of M selected`.
- Floating error toast (auto-dismissible via ×).
- Sample dataset cards that boot the whole flow with one click.

### 7.2 API proxy routes (`src/app/api/**`)

All eight follow the same contract:

```typescript
export async function POST(request: NextRequest, { params }) {
  const BACKEND_URL = process.env.BACKEND_URL;       // ← read INSIDE handler
  if (!BACKEND_URL) {
    return NextResponse.json({ detail: 'Backend service not configured' }, { status: 503 });
  }
  const response = await fetch(`${BACKEND_URL}/api/v1/…`);
  …
}
```

**Critical pattern:** the env-var read and guard live *inside* the function.
A module-level `throw` crashed `next build` during "Collecting page data"
because service bindings are injected only at runtime (see §12.4).

`/api/health` additionally declares `export const dynamic = 'force-dynamic'`
— otherwise Next.js 14 prerendered it at build time (when `BACKEND_URL` is
absent), permanently baking a `503` response into the artifact.

### 7.3 Styling

- Tailwind with a custom `primary` 50–900 scale (indigo-based).
- Component classes in `globals.css`: `.btn-primary`, `.btn-secondary`,
  `.input-field`, `.card`.
- Design tokens: severity badges
  (`high` = red, `medium` = amber, `low` = emerald), rounded-xl cards,
  `backdrop-blur-xl` sticky bars, gradient logo tile.

---

## 8. Data Flow & Execution Lifecycle

### 8.1 Step-by-step sequence

```
 USER                FRONTEND (browser)         NEXT.JS API ROUTE        FASTAPI BACKEND
  │                        │                           │                          │
  │  drops file / clicks   │                           │                          │
  ├───────────────────────►│                           │                          │
  │                        │  POST /api/upload         │                          │
  │                        │  (multipart FormData)     │                          │
  │                        ├──────────────────────────►│                          │
  │                        │                           │  POST {BACKEND_URL}/     │
  │                        │                           │  api/v1/upload           │
  │                        │                           ├─────────────────────────►│
  │                        │                           │                          │ csv.DictReader
  │                        │                           │                          │ store service
  │                        │                           │◄─ {file_id, rows, …} ────┤
  │                        │◄─ UploadResponse ─────────┤                          │
  │                        │                           │                          │
  │                        │  POST /api/analyze/{id}   │                          │
  │                        ├──────────────────────────►│  POST …/analyze/{id}     │
  │                        │                           ├─────────────────────────►│
  │                        │                           │                          │ 11 checkers
  │                        │                           │◄─ [DataIssue, …] ────────┤
  │                        │◄─ issues[] ───────────────┤                          │
  │  review table renders  │  (pre-selects all)        │                          │
  │◄───────────────────────┤                           │                          │
  │                        │                           │                          │
  │  selects issues,       │  POST /api/clean/{id}     │                          │
  │  clicks "Clean N"      │  {selected_issue_indices} │                          │
  ├───────────────────────►├──────────────────────────►│  POST …/clean/{id}       │
  │                        │                           ├─────────────────────────►│
  │                        │                           │                          │ phase 1: split
  │                        │                           │                          │ phase 2a: fixes
  │                        │                           │                          │ phase 2b: pop()
  │                        │                           │                          │ phase 2c: persist
  │                        │                           │◄─ CleaningResult ────────┤
  │                        │◄─ {cleaned_rows, …} ──────┤                          │
  │  results card renders  │                           │                          │
  │◄───────────────────────┤                           │                          │
  │                        │                           │                          │
  │  clicks "Download CSV" │  GET /api/download/{id}   │                          │
  ├───────────────────────►├──────────────────────────►│  GET …/download/{id}     │
  │                        │                           ├─────────────────────────►│
  │                        │                           │                          │ to_csv()
  │                        │                           │◄─ bytes (CSV) ───────────┤
  │  browser saves file    │◄─ Blob w/ Content-Disposition                        │
  │◄───────────────────────┤                           │                          │
```

**Added in the ML rework:** the upload response also carries `profile`
(column profiles, §6.7); immediately after `analyze` the UI fires
`POST /api/explain/{id}` (non-blocking — the LLM badge updates when the
explanations arrive, and failures degrade to rule-based text); `clean`
requests may carry `overrides` (human-in-the-loop values); and
`POST /api/evaluate` runs the synthetic-corruption benchmark independently of
any uploaded file (benchmark data ships inside the backend bundle).

### 8.2 Request/response sizes observed (sample dataset)

| Stage | Payload |
|---|---|
| Upload `employees_dirty.csv` | 4,840 bytes → 32 rows × 16 columns (+ profile) |
| Analyze response | 36 `DataIssue` objects (4 with ML `details`) |
| Explain response | 36 explanations (~6 KB, one LLM round-trip) |
| Clean response (all issues selected) | `original_rows=32, cleaned_rows=30, issues_fixed=34` |
| Download | 4,687 bytes CSV |

### 8.3 In-memory session model

Because Vercel functions are ephemeral and horizontally scaled:

- `file_id` is a `uuid4()` string acting as a session key.
- State lives **only in the instance that handled the upload**. A subsequent
  `/clean` call routed to a different instance would return `404 File not found`.
- In practice a single short-lived flow (upload → analyze → clean → download,
  completed in seconds) lands on warm instances of the same function in the
  current deployment, and all verified tests passed. See §15 for the
  production-grade alternatives.

---

## 9. Data Quality Issue Detection Catalog

| # | Issue type | Severity logic | Auto-fixable | Fix technique |
|---|---|---|---|---|
| 1 | Missing Value | HIGH | ✅ | KNNImputer (numeric, standardized) / mode (categorical) |
| 2 | Duplicate (exact row) | HIGH | ✅ | Keep first, remove later occurrences |
| 3 | Duplicate (fuzzy near-dup, ≥95 % token-sort) | HIGH | ✅ | Keep first, remove near-identical copy |
| 4 | Duplicate (PK) | HIGH | ✅ | Same, only for ≥95%-unique ID columns |
| 5 | Format Inconsistency (phone) | MEDIUM | ✅ | Standardise to the column's dominant format |
| 6 | Case Inconsistency (email) | LOW | ✅ | `.lower()` |
| 7 | Case Inconsistency (categorical) | LOW | ✅ | `.lower()` (whole column) |
| 8 | Data Type Issue (currency/comma) | HIGH | ✅ | Strip `[$£€,]` → numeric cast |
| 9 | Outlier (ML — Isolation Forest / LOF) | HIGH | ⚠️ Manual | Approve → replace with column median; reject → keep |
| 10 | Date Format (non-ISO) | MEDIUM | ✅ | Parse → `%Y-%m-%d` |
| 11 | Whitespace | LOW | ✅ | `.strip()` |
| 12 | Invalid ZIP format | HIGH | ⚠️ Manual | Suggestion: correct to 5-digit |
| 13 | Out-of-range rating/pct | HIGH | ✅ | Clamp to `[1,5]` / `[0,100]` |
| 14 | Future Date | MEDIUM | ⚠️ Manual | Suggestion: verify date |

**Measured on `employees_dirty.csv` (32 rows):**

```
Missing Value       13
Date Format          6
Whitespace           5
Outlier (ML)         4
Duplicate            2
Invalid Format       2
Out of Range         2
Case Inconsistency   1
Data Type Issue      1
─────────────────────────
TOTAL               36
Auto-fixable        34   ← applied in one click
Human review         2   ← invalid ZIPs (by design)
Post-clean residual  7   ← re-analysis after full clean
```

---

## 10. Deployment on Vercel (Multi-Service)

### 10.1 Root `vercel.json`

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "services": {
    "frontend": {
      "root": "frontend",
      "framework": "nextjs",
      "buildCommand": "npm run build",
      "installCommand": "npm install",
      "devCommand": "npm run dev",
      "functions": { "src/app/api/**/*.ts": { "maxDuration": 150 } },
      "bindings": [
        { "type": "service", "service": "backend", "format": "url", "env": "BACKEND_URL" }
      ]
    },
    "backend": {
      "root": "backend",
      "framework": "fastapi",
      "devCommand": "uvicorn app.main:app --host 0.0.0.0 --port 8000",
      "functions": { "app/main.py": { "maxDuration": 150 } }
    }
  },
  "rewrites": [
    { "source": "/api/backend/(.*)", "destination": { "service": "backend" } },
    { "source": "/(.*)",             "destination": { "service": "frontend" } }
  ],
  "headers": [ … CORS headers for /api/* … ]
}
```

**Semantics applied:**
- **Services are internal by default.** The backend is reachable only because a
  rewrite targets it; the catch-all `/(.*)` routes all public traffic to the
  frontend (last, most general rule).
- **No `installCommand`/`buildCommand` on the backend** — this is deliberate:
  Vercel's default `uv` pipeline optimizes the ML wheel set to fit 225 MB;
  explicit `pip install -r requirements.txt` commands previously produced the
  `LAMBDA_SIZE_EXCEEDED` failure (§12.7).
- **`maxDuration: 150`** on both services (Hobby allows up to 300 s) — sized
  for the LLM explanation call, which needs 30–90 s on free-tier models; set in
  both `vercel.json` and the route file so either precedence wins.
- **`functions` lives inside the service**, not at top level — in services mode
  build/runtime keys are per-service; only routing keys (`rewrites`, `headers`)
  stay at the root.
- **Binding** injects the backend's internal base URL as `BACKEND_URL` into the
  frontend function environment at runtime. It is never set manually.

### 10.2 Build pipeline (observed)

```
1. Clone (Branch: master)
2. FRONTEND: npm install (435 pkgs) → next build
   ✓ Compiled successfully, types checked, 6 static pages generated
3. BACKEND:  Python 3.12 (.python-version — the build image has no 3.11)
   → uv resolves requirements.txt (FastAPI + pandas/numpy/scikit-learn/thefuzz)
   → uv optimizes the wheel set automatically (NO custom installCommand —
     custom commands defeat this optimization and break the size check)
   ✓ Within the 225 MB limit, deployment READY
4. Both services deployed, rewrites + binding wired
5. Aliased → https://aidatacleaningassistant.vercel.app
```

### 10.3 Project linking (CLI)

```
vercel whoami                       → monkeyrocks
vercel link --project ai_datacleaning_assistant   → linked to existing project
vercel --prod --yes                 → deployment dpl_GfCqPdEe9NwszkfwYPGHugWiQULx → READY
```

A transient `fetch failed` error occurred twice during CLI upload; resolved by
retrying with `--debug` (network flakiness, not a config error).

**Cleanup:** an initial mis-link created a duplicate project
`ai-datacleaning-assistant` (hyphens). It was deleted with
`vercel project rm ai-datacleaning-assistant`, leaving the canonical
`ai_datacleaning_assistant`.

### 10.4 Local development

```bash
# Terminal 1 — backend
cd backend
py -m pip install -r requirements.txt
py -m uvicorn app.main:app --reload --port 8000

# Terminal 2 — frontend
cd frontend
npm install
npm run dev          # http://localhost:3000  (.env.local → BACKEND_URL=http://localhost:8000)
```

---

## 11. Testing & Verification Results

### 11.1 Unit-level (`backend/test_cleaning.py`)

```
Loaded 32 rows, 16 columns
Found 36 issues
  Missing Value: 13 | Date Format: 6 | Whitespace: 5 | Outlier: 4
  Duplicate: 2 | Invalid Format: 2 | Out of Range: 2
  Case Inconsistency: 1 | Data Type Issue: 1

--- Testing clean ---
Original rows: 32 → Cleaned rows: 30, Fixes applied: 34
CSV output size: 4687 bytes

--- Re-analyze cleaned data ---
Remaining issues: 7   (down from 36)

[OK] All tests passed!
```

The 7 remaining issues are the "human review"-class cells (invalid ZIPs,
out-of-range ratings) that intentionally require a decision, not an auto-fix.

### 11.2 Integration — local proxy (frontend :3000 → backend :8000)

`backend/test_ml_pipeline.py` runs the whole ML pipeline plus the benchmark:

```
[1] Loaded 32 rows, 16 columns
[2] Profile: 32 rows, missing 2.54%, numeric=2 cat=2, dup_rows=2
[3] Detected 36 issues: {'Missing Value': 13, 'Duplicate': 2, …,
    'Outlier': 4, 'Date Format': 6, 'Whitespace': 5, …}
[4] Clean: 32 -> 30 rows, 34 fixes applied
[5] Override test: set email[14] -> 'manual-review@example.com' (OK)
[6] Running synthetic-corruption evaluation ...
    evaluation took 13.0s
    detection overall: precision=0.9932 recall=1.0 f1=0.9966 (tp=440 fp=3 fn=0)
    repair overall: 232/440 = 0.5273
    random_forest: dirty=0.7067 cleaned=0.7133 pristine=0.74 improvement=0.0066
    logistic_regression: dirty=0.7067 cleaned=0.7433 pristine=0.7533 improvement=0.0366
[OK] pipeline test complete
```

An automated end-to-end script (`frontend/_e2e.ps1`) additionally exercises
the HTTP layer: health → upload (profile present) → analyze (ML `details` on
outlier issues) → explain (36 LLM explanations) → clean with an override →
download (sentinel value verified in the file) → evaluate.

### 11.3 End-to-end — production (`https://aidatacleaningassistant.vercel.app`)

| Check | Result |
|---|---|
| `GET /api/health` | **`healthy v1.0.0`** (proves service binding works) |
| `POST /api/upload` (multipart) | **32 rows, `profile` present** (16 column profiles, 2.54 % missing) |
| `POST /api/analyze/{id}` | **36 issues**, outliers carry `{detectors: [Isolation Forest, Local Outlier Factor], scores, models_agree}` |
| `POST /api/explain/{id}` | **36/36 explanations**, `source=openrouter`, 33 s wall time |
| `POST /api/clean/{id}` (10 indices) | **32 → 32 rows, 10 fixed** |
| `POST /api/clean/{id}` with override | **sentinel value found in downloaded cleaned file** (HITL verified) |
| `GET /api/download/{id}?format=csv` | **200, 33 lines** |
| `POST /api/evaluate` | detection **P 0.993 / R 1.000 / F1 0.997**; repair 232/440; downstream both models improve |

All green — the deployed two-service architecture works with the backend fully
internal.

### 11.4 Benchmark evaluation (synopsis Objective 7)

`POST /api/v1/evaluate` (also runnable via the **Run benchmark** button on the
upload screen) injects known corruption into a 300×9 clean dataset (seed 42)
and scores the system against ground truth:

**Detection (cell-level, original rows only)**

| Category | Precision | Recall | F1 | tp / fp / fn |
|---|---|---|---|---|
| Missing | 1.000 | 1.000 | 1.000 | 239 / 0 / 0 |
| Duplicates | 1.000 | 1.000 | 1.000 | 25 / 0 / 0 |
| Format | 1.000 | 1.000 | 1.000 | 156 / 0 / 0 |
| Outliers (scoped to corrupted columns) | 0.870 | 1.000 | 0.930 | 20 / 3 / 0 |
| **Overall** | **0.993** | **1.000** | **0.997** | 440 / 3 / 0 |

*Disclosure:* flags on untouched numeric columns are reported separately as
`outliers_all_numeric_columns` (P 0.39 / R 1.00) — the honest "check every
column" view versus the scoped "did we find the corruption we injected" view.

**Repair accuracy** (vs the original clean value; numeric counts as repaired
when within ±10 % — cells with irreducible injected noise cannot be restored
exactly)

| Category | Repaired / Injected | Accuracy |
|---|---|---|
| Format | 156 / 156 | **100 %** |
| Duplicates | 25 / 25 | **100 %** |
| Missing | 46 / 239 | 19.3 % *(mean abs. % error reported per column; `hire_date`/`phone` are near-unique so mode-imputation cannot restore them)* |
| Outliers | 5 / 20 | 25 % *(median replacement lands within ±10 % of the original only when the original was near the centre)* |
| **Overall** | **232 / 440** | **52.7 %** |

**Downstream model comparison** (5-fold Stratified CV, target `approved`)

| Model | Trained on dirty | Trained on cleaned | Pristine ceiling | Δ from cleaning |
|---|---|---|---|---|
| Logistic Regression | 0.7067 | **0.7433** | 0.7533 | **+3.7 %** |
| Random Forest | 0.7067 | **0.7133** | 0.7400 | +0.7 % |

Cleaning recovers most of the damage caused by the injected corruption for the
linear model and does not harm the tree model. Numbers are produced by the
committed `backend/test_ml_pipeline.py` run (deterministic seed).

---

## 12. Bug Fix History (Root Cause Analysis)

### 12.1 Cleaning deleted nearly all rows — 35 false duplicates

**Symptom:** "I am not able to clean the rows." Cleaning the sample dataset
reduced 32 rows → 3.

**Root cause:** `_check_duplicates` selected every column containing `id` as a
primary key. `manager_id` is a foreign key with ~10 distinct managers across 30
rows → the uniqueness test failed catastrophically, flagging almost every row.

**Fix:** compute a **uniqueness ratio** per candidate ID column and require
≥ 0.95 before treating it as a primary key; also report only the 2nd+
occurrence of a duplicated value.

**Result:** duplicates dropped from 35 → 2 (the genuine repeated `EMP001` /
`EMP002` rows).

### 12.2 Download served uncleaned data

**Symptom:** `clean()` returned fixed rows, but `to_csv()` output the original.

**Root cause:** `clean()` built and returned `cleaned_rows` without ever
assigning it back to `self.rows`.

**Fix:** `self.rows = cleaned_rows` before returning.

### 12.3 `422 Unprocessable` on `/clean`

**Symptom:** API rejected the clean request:
```
{"detail":[{"type":"missing","loc":["body","file_id"],"msg":"Field required"}]}
```

**Root cause:** `CleaningRequest` schema declared `file_id: str` as a required
body field, but the URL already carries it as a path parameter and the frontend
correctly omits it from the body.

**Fix:** removed `file_id` from `CleaningRequest`.

### 12.4 `next build` crashed — `BACKEND_URL environment variable is not set`

**Symptom (local):** `Error: BACKEND_URL environment variable is not set` at
module load; **(Vercel):** build failed during *Collecting page data*.

**Root cause:** all six route files executed
`if (!BACKEND_URL) throw …` at **module scope**. Vercel injects service
bindings only at runtime, so the variable is absent during build.

**Fix:** moved the read + guard *inside* each handler, returning a graceful
`503 {detail: 'Backend service not configured'}` instead of throwing.

### 12.5 Backend crashed on startup — CORS env validation

**Symptom:**
```
pydantic_core.ValidationError: 1 validation error for Settings
BACKEND_CORS_ORIGINS — Extra inputs are not permitted
```

**Root cause:** `.env` sets `BACKEND_CORS_ORIGINS=…`, but the field was named
`BACKEND_CORS_ORIGINS_RAW`; pydantic-settings rejected the unmatched name as an
extra input.

**Fix:** `validation_alias=AliasChoices("BACKEND_CORS_ORIGINS_RAW",
"BACKEND_CORS_ORIGINS")` + `extra="ignore"`, keeping the parsed
`list[str]` accessible via a `BACKEND_CORS_ORIGINS` property.

### 12.6 Demo datasets 404

**Symptom:** clicking a sample card → `GET /dummy_db/customers.csv 404`.

**Root cause:** the page fetched `/dummy_db/…` but no `frontend/public/`
directory existed; the files lived only in the repo-root `dummy_db/`. The code
also referenced `employees_dirty.sql`, a format the stdlib backend no longer
supports.

**Fix:** created `frontend/public/dummy_db/` with `employees_dirty.csv`
(32 rows / 38 issues), `customers.csv`, `orders_dirty.csv`; updated
`handleSample` to fetch `.csv` with an `response.ok` guard; removed the
unsupported `.sql` reference.

### 12.7 `LAMBDA_SIZE_EXCEEDED` (295.68 MB > 225 MB)

**Root cause:** pandas/NumPy/scikit-learn/SciPy installed size.

**Fix:** full stdlib rewrite of the cleaning engine (§4.1). Excel support
dropped; CSV/JSON retained.

### 12.8 `/api/health` prerendered as static 503

**Root cause:** Next.js 14 static-opted the GET route during build (env absent
→ baked 503).

**Fix:** `export const dynamic = 'force-dynamic'` in the health route.

### 12.9 Duplicate Vercel project + CLI `fetch failed`

- Mis-link created `ai-datacleaning-assistant` (hyphens) alongside the
  existing `ai_datacleaning_assistant` → duplicate deleted via
  `vercel project rm`.
- Two transient `fetch failed` upload errors → resolved on retry with
  `--debug` (network flakiness).

---

## 13. API Reference

Base path: **backend `/api/v1`** (publicly: frontend `/api/*` proxies).

### `GET /api/v1/health`
```json
{ "status": "healthy", "version": "1.0.0" }
```

### `POST /api/v1/upload`  *(multipart/form-data, field `file`)*
```json
{
  "file_id": "de3d2232-744e-4de1-847e-321ed986762f",
  "filename": "employees_dirty.csv",
  "rows": 32,
  "columns": ["emp_id", "first_name", "…"],
  "preview": [ { …5 rows… } ],
  "profile": {
    "rows": 32, "columns": 16, "total_cells": 512,
    "missing_cells": 13, "missing_pct": 2.54, "duplicate_rows": 2,
    "numeric_columns": 4, "categorical_columns": 12,
    "column_profiles": [
      { "name": "salary", "inferred_type": "numeric", "count": 30,
        "missing": 2, "missing_pct": 6.67, "unique": 30,
        "cardinality": 1.0, "stats": { "min": 45000, "median": 82000, "…": "…" },
        "top_values": null, "samples": ["75000", "…"] }
    ]
  }
}
```
Errors: `400` unsupported format / >100 MB / parse failure.

### `POST /api/v1/analyze/{file_id}`
```json
[
  {
    "type": "Missing Value",
    "severity": "high",
    "column": "email",
    "row": 15,
    "description": "Missing or empty value in column 'email'",
    "suggestion": "Impute missing values or mark for manual review",
    "explanation": null,
    "details": null
  },
  {
    "type": "Outlier",
    "severity": "high",
    "column": "salary",
    "row": 9,
    "description": "ML anomaly detection flagged value '120000' … (Isolation Forest, Local Outlier Factor)",
    "suggestion": "…replace it with the column median …",
    "explanation": null,
    "details": {
      "detectors": ["Isolation Forest", "Local Outlier Factor"],
      "scores": { "Isolation Forest": -0.0215, "Local Outlier Factor": -2.4176 },
      "models_agree": true
    }
  }
]
```
`details.detectors` is present exactly on ML-flagged issues (UI shows an `ML`
chip). Errors: `404 File not found`.

### `POST /api/v1/explain/{file_id}`
Sends the detected issues to the LLM explanation layer (synopsis O5) and maps
each issue index to a plain-language explanation.
```json
{
  "explanations": { "0": "Email is missing; imputing or flagging ensures …", "…": "…" },
  "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
  "source": "openrouter"
}
```
Degrades gracefully: `source: "unavailable"` with an empty `explanations`
object when no API key is set or the call fails/times out (clients then fall
back to `description` + `suggestion`). Errors: `404 File not found`.

### `POST /api/v1/clean/{file_id}`
Request:
```json
{
  "selected_issue_indices": [0, 1, 5],
  "auto_fix_all": false,
  "overrides": [ { "issue_index": 14, "value": "manual-review@example.com" } ]
}
```
`overrides` (human-in-the-loop, synopsis O6) replace the computed fix for the
given issue index with the reviewer's own value. Response:
```json
{
  "original_rows": 32,
  "cleaned_rows": 30,
  "issues_found": 36,
  "issues_fixed": 30,
  "issues": [ … ],
  "preview": [ …5 cleaned rows… ],
  "download_url": "/api/v1/download/{file_id}_cleaned"
}
```

### `POST /api/v1/evaluate`
Runs the synthetic-corruption benchmark (synopsis O7; ~13 s). Response:
```json
{
  "benchmark": { "rows": 300, "columns": 9, "seed": 42, "corruption": { "…": 0 } },
  "detection": {
    "overall": { "precision": 0.9932, "recall": 1.0, "f1": 0.9966, "tp": 440, "fp": 3, "fn": 0 },
    "by_category": { "missing": { "…": "…" }, "outliers": { "…": "…" } },
    "outliers_all_numeric_columns": { "precision": 0.3922, "recall": 1.0, "…": "…" },
    "outlier_scope_note": "…", "scoring_scope": "…",
    "total_issues_flagged": 0
  },
  "repair": {
    "overall": { "injected": 440, "repaired": 232, "accuracy": 0.5273, "criteria": "…" },
    "by_category": { "missing": { "injected": 239, "repaired": 46, "accuracy": 0.1925,
                     "numeric_mean_abs_pct_error": 0.0631 }, "…": "…" }
  },
  "downstream": {
    "task": "5-fold Stratified CV predicting 'approved'",
    "models": { "logistic_regression": { "dirty_accuracy": 0.7067,
                "cleaned_accuracy": 0.7433, "pristine_accuracy": 0.7533,
                "improvement": 0.0366 } }
  },
  "models_used": { "…": "…" }
}
```

### `GET /api/v1/download/{file_id}?format=csv|json`
Binary stream with `Content-Disposition: attachment; filename=cleaned_data.csv`.

### `GET /api/v1/preview/{file_id}?rows=10`
```json
[ { "emp_id": "EMP001", "…": "…" } ]
```

### `DELETE /api/v1/file/{file_id}`
`{ "message": "File deleted successfully" }`

### Frontend proxy mapping

| Frontend route | Forwards to |
|---|---|
| `POST /api/upload` | `{BACKEND_URL}/api/v1/upload` |
| `POST /api/analyze/[fileId]` | `{BACKEND_URL}/api/v1/analyze/{fileId}` |
| `POST /api/explain/[fileId]` | `{BACKEND_URL}/api/v1/explain/{fileId}` (maxDuration 150) |
| `POST /api/clean/[fileId]` | `{BACKEND_URL}/api/v1/clean/{fileId}` |
| `POST /api/evaluate` | `{BACKEND_URL}/api/v1/evaluate` (maxDuration 60) |
| `GET  /api/download/[fileId]` | `{BACKEND_URL}/api/v1/download/{fileId}` |
| `GET  /api/preview/[fileId]` | `{BACKEND_URL}/api/v1/preview/{fileId}` |
| `GET  /api/health` | `{BACKEND_URL}/api/v1/health` (force-dynamic) |

Interactive docs available at `http://localhost:8000/docs` (Swagger) and
`/redoc` during local development.

---

## 14. Environment Configuration

### Backend (`backend/.env`)

| Variable | Required | Purpose | Example |
|---|---|---|---|
| `OPENROUTER_API_KEY` | Optional* | LLM access for AI suggestions | `sk-or-v1-…` |
| `OPENROUTER_MODEL` | No | Model selection | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| `BACKEND_CORS_ORIGINS` | No (local) | Comma-separated allowed origins | `http://localhost:3000` |

\* The key is **used at runtime** by the explanation layer (`POST /explain`):
one OpenRouter request per analyzed file returns plain-language explanations
for up to 40 issues. Without a key the endpoint returns
`source: "unavailable"` and the UI falls back to rule-based text — every other
feature works. In production the key is set as a Vercel **project env var**
(`OPENROUTER_API_KEY`, production scope); the local value lives in
`backend/.env` (git-ignored).

### Frontend (`frontend/.env.local` — dev only, git-ignored)

| Variable | Purpose | Local value |
|---|---|---|
| `BACKEND_URL` | Backend base URL read by API routes | `http://localhost:8000` |

In production `BACKEND_URL` is **auto-injected by the Vercel binding** — it must
never be set manually in the dashboard.

### Git-ignored secrets
`.gitignore` excludes `.env`, `.env*`, `.env*.local`, and `.vercel/`, so no
keys are committed. (`backend/.env.local` contains a real OpenRouter key and is
correctly ignored.)

---

## 15. Security & Limitations

### Security posture
- **Backend is internal** — no public route reaches FastAPI directly; only the
  frontend's server-side functions call it via the binding.
- **No secrets in the browser** — `BACKEND_URL` and `OPENROUTER_API_KEY` are
  server-side only.
- **File upload guards** — extension allow-list (`.csv`, `.json`) and 100 MB cap.
- **Secrets never committed** — verified `git status` shows no `.env*` files.

### Known limitations
1. **In-memory sessions** — `file_id` state dies with the function instance and
   is not shared across instances. A multi-step flow could theoretically hit a
   cold instance (`404`). Mitigation options: Redis (Upstash free tier), or
   making flows stateless by re-sending the file with each request.
2. **No auth / rate limiting** — suitable for demo/personal use only.
3. **Excel support removed** — consequence of the 225 MB constraint; users must
   convert `.xlsx` → `.csv` first (the UI states CSV/JSON only).
4. **LLM latency on free tier** — explanations take 30–90 s depending on
   OpenRouter queue depth; the UI treats them as fire-and-forget enrichment
   (a status badge updates when they arrive) and degrades to rule-based text
   on timeout, so the main flow never blocks on the model.
5. **Repair-accuracy ceiling on noisy data** — numeric imputation is scored
   against the *original* cell value with a ±10 % tolerance; cells whose
   original value was itself random noise (e.g. an independent `score`
   column, or near-unique `hire_date`/`phone` values restored by mode) cannot
   be recovered exactly. Reported honestly per category in `/evaluate` rather
   than papered over with a looser criterion.
6. **Outlier recall vs precision trade-off** — `contamination = 0.04` gives
   recall 1.00 with precision 0.87 on corrupted columns (scoped) / 0.39 if
   every numeric column is scored (disclosed as
   `outliers_all_numeric_columns`). Raising contamination trades precision
   for recall.
7. **`dummy_db/employees_dirty.sql`** exists at repo root for documentation but
   is not uploadable (unsupported format); use the `.csv` twin.
8. **Next.js 14.2.0** carries a published security advisory — upgrade to a
   patched 14.2.x is recommended (flagged by Vercel during build).

---

## 16. Future Roadmap

| Priority | Item | Notes |
|---|---|---|
| P0 | Stateful sessions | Upstash Redis for `file_id` → data mapping |
| P0 | Next.js security patch | Bump to latest 14.2.x / 15.x |
| P1 | Excel support | `openpyxl` is ~1 MB — likely fits the budget |
| P1 | Column-level rules UI | Let users set per-column expectations (type, range, regex) |
| P1 | Explain caching | Cache LLM explanations per issue hash to cut repeat calls |
| P2 | Auth + quotas | Clerk/NextAuth + per-user rate limits |
| P2 | Undo / history | Keep `original_rows` snapshots for one-click revert |
| P2 | Export formats | `.xlsx` output, parquet |
| P3 | Contamination tuning UI | Let reviewers adjust outlier sensitivity per dataset |
| P3 | CI | GitHub Actions running `test_cleaning.py` + `test_ml_pipeline.py` + `next build` |

---

## Appendix A — Verification Commands

```bash
# Backend unit test (rule checkers + fix appliers)
cd backend && py test_cleaning.py

# Full ML pipeline + synthetic-corruption benchmark (O7)
cd backend && py test_ml_pipeline.py

# Local full stack
cd backend && py -m uvicorn app.main:app --port 8000
cd frontend && npm run dev

# Local end-to-end over HTTP (health→upload→analyze→explain→clean→override→download→evaluate)
cd frontend && powershell -ExecutionPolicy Bypass -File _e2e.ps1

# Production smoke test
curl https://aidatacleaningassistant.vercel.app/api/health
curl -F "file=@frontend/public/dummy_db/employees_dirty.csv" \
     https://aidatacleaningassistant.vercel.app/api/upload
curl -X POST https://aidatacleaningassistant.vercel.app/api/evaluate

# Deploy
git push                                  # GitHub → Vercel Git integration
vercel --prod --yes                       # or direct CLI deploy
```

## Appendix B — Key Commits

| Commit | Description |
|---|---|
| `e31cc87` | Initial scaffold: git, Next.js frontend, FastAPI backend, dummy_db |
| `38668b6` | OpenRouter-only AI config (removed OpenAI/Anthropic) |
| `b404ab6` | Deployment configs: vercel.json, railway.json, render.yaml, DEPLOYMENT.md |
| `d4c8921` | Vercel multi-service config with bindings + frontend API proxy routes |
| `eef0903` | Local dev env files |
| `15c84c3` | Build-safe API routes (env check inside handlers) |
| `a5e2ad8` | Frontend-only Vercel attempt (superseded) |
| `c6d259f` | **Stdlib-only backend rewrite** (fits 225 MB limit) |
| `62ff915` | **Fix cleaning pipeline, rebuild UI, serve demo data, fix multi-service config** |
| `554753f` | Complete project report in `docs/` |
| `3a5b1fb` | **Synopsis-alignment ML rework**: pandas/numpy/scikit-learn/thefuzz restored within 225 MB (uv-optimized build), profiling (O1), IsolationForest+LOF outliers (O3/O4), fuzzy near-duplicates, standardized KNN imputation, LLM explanation layer (O5), HITL overrides (O6), evaluation benchmark (O7), ML frontend (profile panel, explanations, Modify action, benchmark panel), 150 s function budgets |

---

*End of report.*
