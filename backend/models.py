"""
Core data model for the JNP Master Database.

Design notes:
- Categories are fixed top-level buckets (Legal, Financial, Registration,
  Experience/Projects, Machinery, Manpower, Other) but are stored as data,
  not hardcoded, so new categories can be added later without a schema change.
- Documents belong to a category and represent one uploaded certificate/file.
- DocumentFields hold the actual extracted/entered structured data as
  flexible key-value pairs, so different document types (which have wildly
  different fields) don't need separate tables. Each field tracks whether
  it was AI-extracted and whether a human has confirmed it, which is
  important since AI extraction (added in Phase 2) must never be trusted
  blindly for eligibility decisions.
- ValidityWindow (issue_date / expiry_date) lives on the Document itself,
  since most JNP certificates (registrations, solvency, licenses) are
  time-bound and the comparison engine (Phase 4) needs to check currency.
- TenderRequirement / ComparisonResult are placeholders defined now so the
  schema doesn't need breaking changes in Phase 4 -- they are not used by
  the Phase 1 API yet.
"""
import enum
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Text, Date, DateTime, Boolean,
    ForeignKey, Enum, UniqueConstraint
)
from sqlalchemy.orm import relationship

from database import Base


class DocumentStatus(str, enum.Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"   # replaced by a newer version of the same doc
    ARCHIVED = "archived"


class FieldType(str, enum.Enum):
    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    CURRENCY = "currency"
    BOOLEAN = "boolean"


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    sort_order = Column(Integer, default=0)

    documents = relationship("Document", back_populates="category")


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)

    title = Column(String(255), nullable=False)          # e.g. "GST Registration Certificate"
    doc_type = Column(String(100), nullable=True)         # e.g. "GST Certificate", "ITR", "Solvency Certificate"
    file_path = Column(String(500), nullable=True)        # cloud storage key/URL (set in Phase 2)
    file_name_original = Column(String(255), nullable=True)

    issue_date = Column(Date, nullable=True)
    expiry_date = Column(Date, nullable=True)
    status = Column(Enum(DocumentStatus), default=DocumentStatus.ACTIVE, nullable=False)

    notes = Column(Text, nullable=True)

    uploaded_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("Category", back_populates="documents")
    fields = relationship("DocumentField", back_populates="document", cascade="all, delete-orphan")


class DocumentField(Base):
    """
    Flexible key-value structured data extracted from / entered for a document.
    e.g. field_name="turnover_fy_2023_24", field_value="45000000", field_type=CURRENCY
    """
    __tablename__ = "document_fields"
    __table_args__ = (
        UniqueConstraint("document_id", "field_name", name="uq_document_field_name"),
    )

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)

    field_name = Column(String(150), nullable=False)
    field_value = Column(Text, nullable=True)
    field_type = Column(Enum(FieldType), default=FieldType.TEXT, nullable=False)

    extracted_by_ai = Column(Boolean, default=False)   # True once Phase 2 AI extraction is wired in
    confirmed_by_human = Column(Boolean, default=True)  # manual entries are confirmed by default

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document = relationship("Document", back_populates="fields")


# --- Placeholders for Phase 3 / Phase 4 (tender analysis + comparison) ---
# Defined now to avoid breaking migrations later; not exposed via API yet.

class Tender(Base):
    __tablename__ = "tenders"

    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    department = Column(String(255), nullable=True)
    file_path = Column(String(500), nullable=True)
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    requirements = relationship("TenderRequirement", back_populates="tender", cascade="all, delete-orphan")


class TenderRequirement(Base):
    __tablename__ = "tender_requirements"

    id = Column(Integer, primary_key=True)
    tender_id = Column(Integer, ForeignKey("tenders.id"), nullable=False)

    requirement_text = Column(Text, nullable=False)       # raw clause text
    requirement_category = Column(String(100), nullable=True)  # maps to a Category name
    mapped_field_name = Column(String(150), nullable=True)     # maps to a DocumentField.field_name
    condition = Column(String(50), nullable=True)         # e.g. ">=", "==", "contains"
    threshold_value = Column(Text, nullable=True)

    tender = relationship("Tender", back_populates="requirements")


class ComparisonResultStatus(str, enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"
    CHECK = "CHECK"


class ComparisonResult(Base):
    __tablename__ = "comparison_results"

    id = Column(Integer, primary_key=True)
    tender_requirement_id = Column(Integer, ForeignKey("tender_requirements.id"), nullable=False)

    result = Column(Enum(ComparisonResultStatus), nullable=False)
    reason = Column(Text, nullable=True)
    evidence_document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
