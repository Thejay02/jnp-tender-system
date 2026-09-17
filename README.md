# JNP Mega Structures — Tender Eligibility & Comparison System

## What this is (Phase 1 of 4)

This phase delivers the **Master Database** — the foundation everything else
builds on:

- Flexible schema: documents organized by category (Legal, Financial,
  Registration, Experience/Projects, Machinery, Manpower, Solvency &
  Banking, Other), each with structured key-value fields
  (e.g. `turnover_fy_2023_24 = 45000000`)
- Full CRUD via API and a clean web admin UI
- Every field tracks `extracted_by_ai` and `confirmed_by_human` — ready for
  Phase 2, where AI-extracted fields will start unconfirmed and need review
- No AI / OCR yet. No tender comparison yet. This phase is manual data
  entry, so you can start building the real JNP master database today
  while later phases are built.

## Running it locally (test before deploying)

Requires Docker installed.

```bash
cd jnp-tender-system
docker compose up --build
```

Then open: **http://localhost:8000**

The API docs (for testing endpoints directly) are at **http://localhost:8000/docs**

## Running without Docker

```bash
cd backend
pip install -r requirements.txt

# Point at your Postgres instance:
export DATABASE_URL=postgresql://user:password@host:5432/jnp_tender_db

uvicorn main:app --reload --port 8000
```

The frontend is plain HTML/JS served by the backend itself — no build step.

## Deploying to the cloud

This project is set up for **Google Cloud + Firebase**:
- **Cloud Run** for the backend
- **Cloud SQL (PostgreSQL)** for the database
- **Firebase Storage** for uploaded document files

Full step-by-step instructions: see **GCLOUD_DEPLOY.md** in this folder.

**Before going live:** in `backend/main.py`, tighten `allow_origins` in the
CORS config from `"*"` to your actual frontend domain.

## Roadmap

| Phase | What it adds |
|---|---|
| **1 (this)** | Master DB schema + manual CRUD UI |
| **2** | Document upload → cloud storage → OCR/AI extraction → fields land as unconfirmed → human review screen |
| **3** | Tender PDF upload → OCR/AI extracts structured eligibility requirements |
| **4** | Rule-based comparison engine: tender requirements vs. master DB → PASS/FAIL/PENDING/CHECK table + overall verdict (ELIGIBLE / NOT ELIGIBLE / UNDER VERIFICATION) |

The schema already has placeholder tables for Phase 3/4 (`Tender`,
`TenderRequirement`, `ComparisonResult`) so nothing here needs to be torn
up later.

## Project structure

```
jnp-tender-system/
├── backend/
│   ├── main.py              # FastAPI app entrypoint
│   ├── database.py          # DB connection
│   ├── models.py            # SQLAlchemy schema
│   ├── schemas.py           # Pydantic request/response models
│   ├── routers/
│   │   ├── categories.py
│   │   └── documents.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   └── index.html           # Admin dashboard (vanilla JS, no build step)
├── docker-compose.yml
└── README.md
```

## What I need from you before Phase 2

- A Gemini or OpenAI API key (Phase 2 uses it for OCR + field extraction)
- Firebase Storage is already wired in for file storage — see GCLOUD_DEPLOY.md
