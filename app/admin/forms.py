"""Administrator forms for scheme management."""
from __future__ import annotations

import json

from flask_wtf import FlaskForm
from wtforms import (
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, URL

from app.auth.forms import STATES
from app.schemes.services import CATEGORIES

CATEGORY_CHOICES = [("", "Select a category")] + [
    (slug, meta["label"]) for slug, meta in CATEGORIES.items()
]


class SchemeForm(FlaskForm):
    name = StringField("Scheme name", validators=[DataRequired(), Length(max=200)])
    name_ta = StringField("Tamil name", validators=[Optional(), Length(max=220)])
    name_hi = StringField("Hindi name", validators=[Optional(), Length(max=220)])
    slug = StringField("URL slug", validators=[Optional(), Length(max=120)])
    short_description = StringField(
        "Short description", validators=[DataRequired(), Length(max=400)]
    )
    description = TextAreaField("Full description", validators=[DataRequired()], render_kw={"rows": 5})
    department = StringField("Department", validators=[DataRequired(), Length(max=200)])
    level = SelectField(
        "Level",
        choices=[("central", "Central government"), ("state", "State government")],
        validators=[DataRequired()],
    )
    state = SelectField(
        "State (for state schemes)",
        choices=[("", "Not applicable / central")] + [(state, state) for state in STATES],
        validators=[Optional()],
    )
    category = SelectField("Category", choices=CATEGORY_CHOICES, validators=[DataRequired()])
    target_beneficiaries = TextAreaField("Target beneficiaries", validators=[Optional()], render_kw={"rows": 2})
    benefits = TextAreaField("Benefits", validators=[Optional()], render_kw={"rows": 3})
    eligibility_summary = TextAreaField("Eligibility summary", validators=[Optional()], render_kw={"rows": 3})
    income_limit = IntegerField(
        "Income limit (₹ per year)", validators=[Optional(), NumberRange(min=0, max=100000000)]
    )
    age_min = IntegerField("Minimum age", validators=[Optional(), NumberRange(min=0, max=120)])
    age_max = IntegerField("Maximum age", validators=[Optional(), NumberRange(min=0, max=120)])
    application_mode = SelectField(
        "Application mode",
        choices=[("online", "Online"), ("offline", "Offline"), ("both", "Online and offline")],
        validators=[DataRequired()],
    )
    official_url = StringField(
        "Official portal URL", validators=[DataRequired(), URL(), Length(max=400)]
    )
    source_name = StringField("Source name", validators=[DataRequired(), Length(max=120)])
    source_url = StringField("Source URL", validators=[DataRequired(), URL(), Length(max=400)])
    tags = StringField("Tags (comma separated)", validators=[Optional(), Length(max=500)])
    application_process = TextAreaField(
        "Application steps (one per line: Title | Detail)", validators=[Optional()], render_kw={"rows": 5}
    )
    criteria_json = TextAreaField(
        "Eligibility rules (JSON array)", validators=[DataRequired()], render_kw={"rows": 8}
    )
    documents_json = TextAreaField(
        "Required documents (JSON array)", validators=[DataRequired()], render_kw={"rows": 6}
    )
    status = SelectField(
        "Status", choices=[("active", "Active"), ("inactive", "Inactive")], validators=[DataRequired()]
    )
    submit = SubmitField("Save scheme")


def process_to_text(process) -> str:
    lines = []
    for step in process or []:
        if isinstance(step, dict):
            title = step.get("step") or step.get("title") or ""
            detail = step.get("detail") or ""
            lines.append(f"{title} | {detail}" if detail else str(title))
        else:
            lines.append(str(step))
    return "\n".join(lines)


def parse_process(text: str) -> list[dict]:
    steps = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            title, detail = line.split("|", 1)
            steps.append({"step": title.strip()[:160], "detail": detail.strip()[:600]})
        else:
            steps.append({"step": line[:160], "detail": ""})
    return steps


def criteria_to_text(criteria) -> str:
    payload = [
        {
            "field": c.field,
            "operator": c.operator,
            "value": c.value,
            "label": c.label,
            "is_hard": c.is_hard,
        }
        for c in criteria
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)


def documents_to_text(documents) -> str:
    payload = [
        {
            "name": d.name,
            "description": d.description or "",
            "mandatory": d.mandatory,
        }
        for d in documents
    ]
    return json.dumps(payload, ensure_ascii=False, indent=2)
