import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload
from typing import Optional

from database import get_db
import models
import schemas

router = APIRouter(prefix="/api/documents", tags=["documents"])

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx"}
MAX_FILE_SIZE_MB = 20


@router.get("", response_model=list[schemas.DocumentOut])
def list_documents(
    category_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(models.Document).options(joinedload(models.Document.fields))
    if category_id:
        q = q.filter(models.Document.category_id == category_id)
    if status:
        q = q.filter(models.Document.status == status)
    if search:
        q = q.filter(models.Document.title.ilike(f"%{search}%"))
    return q.order_by(models.Document.updated_at.desc()).all()


@router.get("/{document_id}", response_model=schemas.DocumentOut)
def get_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.query(models.Document).options(joinedload(models.Document.fields)).get(document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.post("", response_model=schemas.DocumentOut)
def create_document(payload: schemas.DocumentCreate, db: Session = Depends(get_db)):
    category = db.get(models.Category, payload.category_id)
    if not category:
        raise HTTPException(400, "Invalid category_id")

    doc_data = payload.model_dump(exclude={"fields"})
    doc = models.Document(**doc_data)
    db.add(doc)
    db.flush()  # get doc.id before adding fields

    for f in payload.fields:
        db.add(models.DocumentField(document_id=doc.id, **f.model_dump()))

    db.commit()
    db.refresh(doc)
    return doc


@router.put("/{document_id}", response_model=schemas.DocumentOut)
def update_document(document_id: int, payload: schemas.DocumentUpdate, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(doc, key, value)

    db.commit()
    db.refresh(doc)
    return doc


@router.delete("/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    # also remove the stored file, if any, so orphan files don't pile up
    if doc.file_path and os.path.isfile(doc.file_path):
        try:
            os.remove(doc.file_path)
        except OSError:
            pass
    db.delete(doc)
    db.commit()
    return {"ok": True}


# ---------- File upload (stored on local disk / Docker volume) ----------

@router.post("/{document_id}/upload", response_model=schemas.DocumentOut)
def upload_file(document_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"File type '{ext}' not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    os.makedirs(UPLOAD_DIR, exist_ok=True)

    stored_name = f"{uuid.uuid4().hex}{ext}"
    dest_path = os.path.join(UPLOAD_DIR, stored_name)
    max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
    written = 0
    with open(dest_path, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            written += len(chunk)
            if written > max_bytes:
                out.close()
                os.remove(dest_path)
                raise HTTPException(400, f"File exceeds {MAX_FILE_SIZE_MB}MB limit")
            out.write(chunk)

    if doc.file_path and os.path.isfile(doc.file_path) and doc.file_path != dest_path:
        try:
            os.remove(doc.file_path)
        except OSError:
            pass

    doc.file_path = dest_path
    doc.file_name_original = file.filename
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{document_id}/file")
def download_file(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc or not doc.file_path:
        raise HTTPException(404, "No file uploaded for this document")
    if not os.path.isfile(doc.file_path):
        raise HTTPException(404, "File missing from storage")
    return FileResponse(doc.file_path, filename=doc.file_name_original or os.path.basename(doc.file_path))


@router.delete("/{document_id}/file")
def delete_file(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    if doc.file_path and os.path.isfile(doc.file_path):
        try:
            os.remove(doc.file_path)
        except OSError:
            pass
    doc.file_path = None
    doc.file_name_original = None
    db.commit()
    return {"ok": True}


# ---------- Fields ----------

@router.post("/{document_id}/fields", response_model=schemas.DocumentFieldOut)
def add_field(document_id: int, payload: schemas.DocumentFieldCreate, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    field = models.DocumentField(document_id=document_id, **payload.model_dump())
    db.add(field)
    db.commit()
    db.refresh(field)
    return field


@router.put("/fields/{field_id}", response_model=schemas.DocumentFieldOut)
def update_field(field_id: int, payload: schemas.DocumentFieldCreate, db: Session = Depends(get_db)):
    field = db.get(models.DocumentField, field_id)
    if not field:
        raise HTTPException(404, "Field not found")
    for key, value in payload.model_dump().items():
        setattr(field, key, value)
    field.confirmed_by_human = True
    db.commit()
    db.refresh(field)
    return field


@router.delete("/fields/{field_id}")
def delete_field(field_id: int, db: Session = Depends(get_db)):
    field = db.get(models.DocumentField, field_id)
    if not field:
        raise HTTPException(404, "Field not found")
    db.delete(field)
    db.commit()
    return {"ok": True}
