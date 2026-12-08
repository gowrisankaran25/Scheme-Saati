"""Application tracking forms."""
from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import SelectField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class NewApplicationForm(FlaskForm):
    scheme_id = SelectField("Scheme", coerce=int, validators=[DataRequired()])
    status = SelectField(
        "Current stage",
        choices=[
            ("draft", "Draft - preparing my application"),
            ("documents_pending", "Documents pending"),
            ("ready_to_submit", "Ready to submit on the official portal"),
            ("submitted", "Submitted on the official portal"),
            ("under_review", "Under review by the department"),
        ],
        default="draft",
        validators=[DataRequired()],
    )
    notes = TextAreaField(
        "Notes", validators=[Optional(), Length(max=1000)], render_kw={"rows": 3}
    )
    submit = SubmitField("Start tracking")


class UpdateApplicationForm(FlaskForm):
    status = SelectField(
        "New stage",
        choices=[
            ("draft", "Draft"),
            ("documents_pending", "Documents pending"),
            ("ready_to_submit", "Ready to submit"),
            ("submitted", "Submitted on the official portal"),
            ("under_review", "Under review"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("withdrawn", "Withdrawn"),
        ],
        validators=[DataRequired()],
    )
    note = TextAreaField(
        "What changed?",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 3, "placeholder": "e.g. Submitted at the Taluk office and received an acknowledgement slip."},
    )
    submit = SubmitField("Save update")
