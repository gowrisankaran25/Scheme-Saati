"""Document centre forms."""
from __future__ import annotations

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import BooleanField, SelectField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional

from app.models import UploadedDocument

ALLOWED = ["pdf", "png", "jpg", "jpeg", "webp"]


class UploadDocumentForm(FlaskForm):
    doc_type = SelectField(
        "Document type",
        choices=UploadedDocument.DOC_TYPES,
        validators=[DataRequired()],
    )
    scheme_id = SelectField("Link to a scheme (optional)", coerce=int, default=0)
    file = FileField(
        "File",
        validators=[
            FileRequired(message="Choose a PDF or image to upload."),
            FileAllowed(ALLOWED, message="Only PDF, JPG, PNG or WEBP files are accepted."),
        ],
    )
    consent = BooleanField(
        "I consent to Scheme Saathi reading this document for my own checklist.",
        validators=[DataRequired(message="Consent is required before processing a document.")],
    )
    submit = SubmitField("Upload document")


class ReviewDocumentForm(FlaskForm):
    doc_type = SelectField(
        "Document type", choices=UploadedDocument.DOC_TYPES, validators=[DataRequired()]
    )
    note = TextAreaField(
        "Review note", validators=[Optional(), Length(max=1000)], render_kw={"rows": 3}
    )
    confirm_reviewed = BooleanField(
        "I have compared this file with the original. I understand this is not government verification.",
        validators=[DataRequired(message="Please confirm you reviewed the document.")],
    )
    submit = SubmitField("Save review")
