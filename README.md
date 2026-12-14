# LeadFlow

**LeadFlow** is a local, single-user LinkedIn lead extraction and Excel management tool. It takes a LinkedIn post URL plus user-provided post/comment content (paste, file import, or screenshot OCR), extracts **EMPLOYERS** (post author) and **RECRUITMENT PARTNERS** (explicit staffing/recruitment commenters), and exports a formatted `.xlsx` workbook with two sheets.

---

## Prerequisites
- **Python 3.11+**
- **Node.js 20+** & **npm**
- **Optional — Ollama** (for local LLM classification):
  ```bash
  ollama pull llama3.2
  ```
  If Ollama is not running, LeadFlow automatically falls back to the deterministic `RuleBasedProvider` and labels the UI accordingly.

---

## Setup

1. **Environment**
   ```bash
   cp .env.example .env
   ```
   *(All settings have safe local defaults; no paid API keys are required.)*

2. **Backend**
   ```bash
   cd backend
   python3.11 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

3. **Frontend**
   ```bash
   cd frontend
   npm install
   ```

---

## Run Locally

Start both servers with one command:
```bash
make dev
```
- Frontend: `http://127.0.0.1:3000`
- Backend API: `http://127.0.0.1:8000` (`http://127.0.0.1:8000/health`)

Run tests:
```bash
make test          # Backend pytest + Frontend typecheck & lint
make test-e2e      # Playwright E2E against running local servers
```

---

## How to Use (Paste-First Workflow)

1. Open `http://127.0.0.1:3000/analyse` (or paste a LinkedIn post URL on the Dashboard).
2. Enter the **LinkedIn Post URL** (`/posts/...` or `/feed/update/urn:li:activity:...`).
3. Copy the post and comments from LinkedIn in your browser and paste them into the **Capture Box** (`Ctrl+V` focuses it automatically), or upload a `.txt`/`.md`/`.json`/`.csv`/`.html` export, or upload a screenshot for OCR review.
4. Click **Acquire & Parse Split** to review the deterministic split and detected contacts.
5. Click **Run Extraction & Save** to classify employers and recruitment partners, inspect `SourceChip` evidence, and edit any cell inline.
6. Click **Export Excel** to download `leadflow_YYYY-MM-DD_HHMM.xlsx` with `EMPLOYERS` and `RECRUITMENT PARTNERS` sheets.

---

## Connecting an Authorised Provider Later

Data acquisition is decoupled from extraction via `ContentProvider` in `backend/app/providers/base.py`.
To connect an official LinkedIn API integration later:
1. Implement `OfficialLinkedInApiProvider.acquire()` in `backend/app/providers/official_api.py` using your approved OAuth credentials from environment variables.
2. Register it in `backend/app/providers/registry.py`.
No changes to the extraction pipeline, database, or Excel exporter are required.

---

## What Is Tested / What Is Not

### Tested
- **56 backend pytest tests** covering URL normalisation, SQLite models & cascade deletes, deterministic splitting & regex extraction (including obfuscated emails and false-positive traps), evidence/hallucination guard, rule-based fallback, within-post deduplication, Excel export (`openpyxl` verification + formula-injection safety), and all 6 synthetic post fixtures.
- **Playwright E2E test** in headless Chrome against `http://127.0.0.1:3000` covering paste flow, rule-based fallback banner, inline cell editing, `SourceChip` evidence modal, `.xlsx` download, `/history`, and post deletion.
- **Frontend TypeScript (`tsc --noEmit`) & ESLint (`npm run lint`)**.

### Not Verified
- **Live LinkedIn API access**: `OfficialLinkedInApiProvider` is an unauthenticated stub; no live LinkedIn data was fetched or tested.
- **Local Ollama LLM**: Ollama is not installed in the test environment, so AI extraction was verified via `RuleBasedProvider` and mocked LLM responses.
- **LibreOffice `.xlsx` conversion**: LibreOffice is not installed in the test environment; `.xlsx` structure was verified with `openpyxl`.
