"""
JNP Mega Structures - Tender Eligibility & Comparison System
Phase 1: Master DB backend (manual CRUD for documents + structured fields)

Run locally:
    pip install -r requirements.txt
    export DATABASE_URL=postgresql://user:pass@host:5432/jnp_tender_db
    uvicorn main:app --reload --port 8000

API docs available at http://localhost:8000/docs
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from database import Base, engine, SessionLocal
import models
from routers import categories, documents

DEFAULT_CATEGORIES = [
    ("Legal", "Company incorporation, PAN, GST, legal registrations", 1),
    ("Financial", "Turnover certificates, ITRs, balance sheets, net worth", 2),
    ("Registration", "Government/authority registrations, licenses", 3),
    ("Experience / Projects", "Work completion certificates, past project records", 4),
    ("Machinery", "Owned/leased machinery documents", 5),
    ("Manpower", "Staff qualifications, technical personnel records", 6),
    ("Solvency & Banking", "Solvency certificates, bank guarantees, credit lines", 7),
    ("Other", "Any other supporting certificates/documents", 8),
]


def seed_categories():
    db = SessionLocal()
    try:
        existing = {c.name for c in db.query(models.Category).all()}
        for name, desc, order in DEFAULT_CATEGORIES:
            if name not in existing:
                db.add(models.Category(name=name, description=desc, sort_order=order))
        db.commit()
    finally:
        db.close()


app = FastAPI(title="JNP Tender Eligibility & Comparison System", version="0.1.0-phase1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your actual frontend domain before going live
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(categories.router)
app.include_router(documents.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    seed_categories()


@app.get("/api/health")
def health():
    from routers.documents import USE_R2, R2_BUCKET_NAME
    return {
        "status": "ok",
        "storage_backend": "r2" if USE_R2 else "local_disk",
        "r2_bucket": R2_BUCKET_NAME if USE_R2 else None,
    }


# Serve the simple admin frontend (Phase 1 UI) as static files
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
