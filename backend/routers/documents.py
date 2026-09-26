import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session, joinedload
from typing import Optional

from database import get_db
import models
import schemas

router = APIRouter(prefix="/api/documents", tags=["documents"])

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")
ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx"}
MAX_FILE_SIZE_MB = 20

# --- Cloud storage (Cloudflare R2 / any S3-compatible service) ---
# If these env vars are set, files go to R2 instead of local disk.
# Falls back to local disk storage automatically if they're not set
# (e.g. when running locally with docker-compose).
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY")
R2_BUCKET_NAME = os.getenv("R2_BUCKET_NAME")

USE_R2 = all([R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME])

_r2_client = None
if USE_R2:
    import boto3
    _r2_client = boto3.client(
        "s3",
        endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto",
    )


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
    _delete_stored_file(doc.file_path)
    db.delete(doc)
    db.commit()
    return {"ok": True}


def _delete_stored_file(file_path: Optional[str]):
    """Remove a file from whichever backend it's stored in (R2 or local disk)."""
    if not file_path:
        return
    if file_path.startswith("r2:"):
        if USE_R2:
            try:
                _r2_client.delete_object(Bucket=R2_BUCKET_NAME, Key=file_path[3:])
            except Exception:
                pass
    elif os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass


# ---------- File upload (stored on local disk / Docker volume) ----------

@router.post("/{document_id}/upload", response_model=schemas.DocumentOut)
def upload_file(document_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"File type '{ext}' not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}")

    max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
    contents = file.file.read(max_bytes + 1)
    if len(contents) > max_bytes:
        raise HTTPException(400, f"File exceeds {MAX_FILE_SIZE_MB}MB limit")

    stored_name = f"{uuid.uuid4().hex}{ext}"

    # remove whatever was there before (replace, not accumulate)
    _delete_stored_file(doc.file_path)

    if USE_R2:
        object_key = f"documents/{stored_name}"
        _r2_client.put_object(
            Bucket=R2_BUCKET_NAME,
            Key=object_key,
            Body=contents,
            ContentType=file.content_type or "application/octet-stream",
        )
        doc.file_path = f"r2:{object_key}"
    else:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        dest_path = os.path.join(UPLOAD_DIR, stored_name)
        with open(dest_path, "wb") as out:
            out.write(contents)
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

    filename = doc.file_name_original or "document"

    if doc.file_path.startswith("r2:"):
        if not USE_R2:
            raise HTTPException(500, "R2 storage is not configured on this server")
        object_key = doc.file_path[3:]
        try:
            obj = _r2_client.get_object(Bucket=R2_BUCKET_NAME, Key=object_key)
        except _r2_client.exceptions.NoSuchKey:
            raise HTTPException(404, "File missing from storage")
        return StreamingResponse(
            obj["Body"].iter_chunks(),
            media_type=obj.get("ContentType", "application/octet-stream"),
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    if not os.path.isfile(doc.file_path):
        raise HTTPException(404, "File missing from storage")
    return FileResponse(doc.file_path, filename=filename)


@router.delete("/{document_id}/file")
def delete_file(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(models.Document, document_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    _delete_stored_file(doc.file_path)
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
