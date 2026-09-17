from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict


# ---------- Category ----------
class CategoryBase(BaseModel):
    name: str
    description: Optional[str] = None
    sort_order: int = 0


class CategoryCreate(CategoryBase):
    pass


class CategoryOut(CategoryBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ---------- DocumentField ----------
class DocumentFieldBase(BaseModel):
    field_name: str
    field_value: Optional[str] = None
    field_type: str = "text"


class DocumentFieldCreate(DocumentFieldBase):
    pass


class DocumentFieldOut(DocumentFieldBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    extracted_by_ai: bool
    confirmed_by_human: bool
    updated_at: datetime


# ---------- Document ----------
class DocumentBase(BaseModel):
    title: str
    doc_type: Optional[str] = None
    category_id: int
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    notes: Optional[str] = None


class DocumentCreate(DocumentBase):
    fields: List[DocumentFieldCreate] = []


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    doc_type: Optional[str] = None
    category_id: Optional[int] = None
    issue_date: Optional[date] = None
    expiry_date: Optional[date] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class DocumentOut(DocumentBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    file_path: Optional[str] = None
    file_name_original: Optional[str] = None
    uploaded_at: datetime
    updated_at: datetime
    fields: List[DocumentFieldOut] = []
