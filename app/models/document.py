"""Document requirement and uploaded document models."""
from __future__ import annotations

from app.extensions import db
from app.models.user import utcnow


class RequiredDocument(db.Model):
    __tablename__ = "required_documents"

    id = db.Column(db.Integer, primary_key=True)
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="CASCADE"), nullable=False
    )
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(500), nullable=True)
    mandatory = db.Column(db.Boolean, nullable=False, default=True)
    accepted_formats = db.Column(db.String(120), nullable=False, default="PDF, JPG, PNG")
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    scheme = db.relationship("GovernmentScheme", back_populates="required_documents")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<RequiredDocument {self.name}>"


class UploadedDocument(db.Model):
    __tablename__ = "uploaded_documents"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("government_schemes.id", ondelete="SET NULL"), nullable=True
    )
    requirement_id = db.Column(
        db.Integer, db.ForeignKey("required_documents.id", ondelete="SET NULL"), nullable=True
    )

    doc_type = db.Column(db.String(80), nullable=False, default="other")
    original_filename = db.Column(db.String(200), nullable=False)
    stored_filename = db.Column(db.String(120), nullable=False, unique=True)
    storage_path = db.Column(db.String(400), nullable=False)
    mime_type = db.Column(db.String(100), nullable=True)
    size_bytes = db.Column(db.Integer, nullable=False, default=0)
    sha256 = db.Column(db.String(64), nullable=False, index=True)

    status = db.Column(db.String(30), nullable=False, default="uploaded")
    ocr_backend = db.Column(db.String(40), nullable=True)
    extracted_text = db.Column(db.Text, nullable=True)
    extracted_fields = db.Column(db.JSON, nullable=False, default=dict)
    confidence = db.Column(db.Float, nullable=True)
    review_notes = db.Column(db.Text, nullable=True)

    # Scheme Saathi never performs official government verification.  This flag
    # only records that the owner or an administrator has reviewed the upload.
    is_reviewed = db.Column(db.Boolean, nullable=False, default=False)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    consent_given = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="documents")
    scheme = db.relationship("GovernmentScheme")
    requirement = db.relationship("RequiredDocument")

    STATUS_META = {
        "uploaded": ("Uploaded", "secondary"),
        "processing": ("Processing", "info"),
        "extracted": ("Text extracted", "success"),
        "needs_review": ("Needs review", "warning"),
        "ocr_unavailable": ("Manual review needed", "warning"),
        "rejected": ("Rejected", "danger"),
    }

    DOC_TYPES = [
        ("aadhaar", "Aadhaar card"),
        ("income_certificate", "Income certificate"),
        ("caste_certificate", "Caste / community certificate"),
        ("ration_card", "Ration card"),
        ("bank_passbook", "Bank passbook"),
        ("land_record", "Land record / patta"),
        ("birth_certificate", "Birth certificate"),
        ("marksheet", "Marksheet / certificate"),
        ("disability_certificate", "Disability certificate"),
        ("domicile", "Domicile certificate"),
        ("other", "Other document"),
    ]

    @property
    def status_label(self) -> str:
        return self.STATUS_META.get(self.status, (self.status.title(), "secondary"))[0]

    @property
    def status_badge(self) -> str:
        return self.STATUS_META.get(self.status, (self.status, "secondary"))[1]

    @property
    def doc_type_label(self) -> str:
        return dict(self.DOC_TYPES).get(self.doc_type, self.doc_type.replace("_", " ").title())

    @property
    def size_human(self) -> str:
        size = float(self.size_bytes or 0)
        for unit in ("B", "KB", "MB"):
            if size < 1024 or unit == "MB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} MB"

    @property
    def is_image(self) -> bool:
        return (self.mime_type or "").startswith("image/")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "doc_type": self.doc_type,
            "doc_type_label": self.doc_type_label,
            "original_filename": self.original_filename,
            "size_bytes": self.size_bytes,
            "status": self.status,
            "status_label": self.status_label,
            "ocr_backend": self.ocr_backend,
            "extracted_fields": self.extracted_fields or {},
            "is_reviewed": self.is_reviewed,
            "scheme_id": self.scheme_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<UploadedDocument {self.id} {self.doc_type}>"
