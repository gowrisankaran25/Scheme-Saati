"""Deterministic, explainable eligibility engine.

Rules are evaluated against the citizen's profile.  The engine never guesses:
when a required fact is absent the scheme is marked `potentially_eligible` and
the missing field is reported so the assistant can ask a follow-up question.

This rule layer is deliberately separate from the LLM.  The LLM only explains
and converses; the verdict comes from auditable rules stored in the database.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.extensions import db
from app.services.rag import get_retriever

logger = logging.getLogger(__name__)

VERDICTS = {
    "eligible": {
        "label": "Eligible",
        "short": "Eligible",
        "badge": "success",
        "icon": "bi-check-circle-fill",
        "order": 0,
    },
    "potentially_eligible": {
        "label": "Potentially eligible",
        "short": "Needs info",
        "badge": "warning",
        "icon": "bi-question-circle-fill",
        "order": 1,
    },
    "ineligible": {
        "label": "Not eligible",
        "short": "Not eligible",
        "badge": "secondary",
        "icon": "bi-x-circle-fill",
        "order": 2,
    },
}

FIELD_SPECS = {
    "age": {"label": "Age", "type": "number", "unit": "years", "question": "How old are you?"},
    "gender": {
        "label": "Gender",
        "type": "choice",
        "choices": ["female", "male", "other"],
        "question": "What is your gender?",
    },
    "state": {"label": "State", "type": "text", "question": "Which state do you live in?"},
    "district": {"label": "District", "type": "text", "question": "Which district do you live in?"},
    "area_type": {
        "label": "Area type",
        "type": "choice",
        "choices": ["rural", "urban"],
        "question": "Do you live in a rural or urban area?",
    },
    "occupation": {
        "label": "Occupation",
        "type": "choice",
        "choices": [
            "farmer", "student", "daily_wage", "salaried", "self_employed",
            "street_vendor", "artisan", "homemaker", "unemployed", "retired",
            "fisher", "weaver", "other",
        ],
        "question": "What is your main occupation?",
    },
    "employment_sector": {
        "label": "Employment sector",
        "type": "choice",
        "choices": ["organised", "unorganised"],
        "question": "Do you work in the organised or unorganised sector?",
    },
    "annual_income": {
        "label": "Annual household income",
        "type": "number",
        "unit": "INR",
        "question": "What is your annual household income (in rupees)?",
    },
    "category": {
        "label": "Social category",
        "type": "choice",
        "choices": ["general", "obc", "sc", "st", "ews"],
        "question": "Which social category do you belong to?",
    },
    "family_size": {
        "label": "Family size",
        "type": "number",
        "question": "How many people live in your household?",
    },
    "landholding_acres": {
        "label": "Landholding",
        "type": "number",
        "unit": "acres",
        "question": "How much agricultural land does your family own (in acres)?",
    },
    "is_student": {"label": "Student", "type": "boolean", "question": "Are you currently studying?"},
    "education_level": {
        "label": "Education",
        "type": "choice",
        "choices": ["none", "school", "plus_two", "graduate", "postgraduate"],
        "question": "What is your highest completed education?",
    },
    "disability_percent": {
        "label": "Disability percentage",
        "type": "number",
        "unit": "%",
        "question": "Do you have a certified disability? If yes, what percentage?",
    },
    "has_aadhaar": {"label": "Aadhaar", "type": "boolean", "question": "Do you have an Aadhaar card?"},
    "has_bank_account": {
        "label": "Bank account",
        "type": "boolean",
        "question": "Do you have a bank account in your name?",
    },
    "is_bpl": {
        "label": "BPL status",
        "type": "boolean",
        "question": "Is your household classified as below poverty line (BPL)?",
    },
    "owns_pucca_house": {
        "label": "Pucca house",
        "type": "boolean",
        "question": "Does your family already own a pucca house?",
    },
    "ration_card_type": {
        "label": "Ration card",
        "type": "choice",
        "choices": ["aay", "phh", "apl", "none"],
        "question": "What type of ration card does your family have (AAY, PHH, APL or none)?",
    },
    "is_street_vendor": {
        "label": "Street vendor",
        "type": "boolean",
        "question": "Are you a street vendor?",
    },
    "is_artisan": {
        "label": "Artisan",
        "type": "boolean",
        "question": "Do you work as an artisan or craftsperson?",
    },
    "has_business": {
        "label": "Business",
        "type": "boolean",
        "question": "Do you run a small business or non-farm enterprise?",
    },
    "is_woman_head": {
        "label": "Woman head of household",
        "type": "boolean",
        "question": "Are you the woman head of your household?",
    },
    "marital_status": {
        "label": "Marital status",
        "type": "choice",
        "choices": ["single", "married", "widowed", "divorced"],
        "question": "What is your marital status?",
    },
}

MISSING_VALUES = {None, "", "unknown", "prefer_not_to_say"}


@dataclass
class RuleResult:
    field: str
    label: str
    operator: str
    expected: str
    actual: str
    status: str  # passed | failed | missing
    is_hard: bool = True
    detail: str = ""
    sub_results: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "field": self.field,
            "label": self.label,
            "operator": self.operator,
            "expected": self.expected,
            "actual": self.actual,
            "status": self.status,
            "is_hard": self.is_hard,
            "detail": self.detail,
            "sub_results": [sub.to_dict() for sub in self.sub_results],
        }


@dataclass
class Assessment:
    scheme: object
    verdict: str
    score: int
    confidence: int
    rules: list[RuleResult] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    missing: list[dict] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)
    summary: str = ""

    @property
    def meta(self) -> dict:
        return VERDICTS[self.verdict]

    @property
    def passed_rules(self) -> list[RuleResult]:
        return [r for r in self.rules if r.status == "passed"]

    @property
    def failed_rules(self) -> list[RuleResult]:
        return [r for r in self.rules if r.status == "failed"]

    @property
    def is_actionable(self) -> bool:
        return self.verdict in {"eligible", "potentially_eligible"}

    def to_dict(self) -> dict:
        return {
            "scheme_id": self.scheme.id,
            "slug": self.scheme.slug,
            "name": self.scheme.name,
            "category": self.scheme.category,
            "level": self.scheme.level,
            "state": self.scheme.state,
            "verdict": self.verdict,
            "verdict_label": self.meta["label"],
            "badge": self.meta["badge"],
            "score": self.score,
            "confidence": self.confidence,
            "summary": self.summary,
            "reasons": self.reasons,
            "missing_fields": self.missing,
            "next_steps": self.next_steps,
            "rules": [r.to_dict() for r in self.rules],
            "data_status": self.scheme.data_status,
            "official_url": self.scheme.official_url,
            "source_name": self.scheme.source_name,
        }


def format_value(field_name: str, value) -> str:
    if value is None:
        return "not provided"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if field_name == "annual_income":
        try:
            return f"₹{int(value):,}"
        except (TypeError, ValueError):
            return str(value)
    if field_name == "landholding_acres":
        return f"{value} acres"
    if field_name == "age":
        return f"{value} years"
    if field_name == "disability_percent":
        return f"{value}%"
    if field_name == "ration_card_type":
        return {"aay": "AAY", "phh": "PHH", "apl": "APL", "none": "None"}.get(
            str(value).lower(), str(value)
        )
    return str(value).replace("_", " ")


def _to_number(value):
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalise(value):
    if isinstance(value, str):
        return value.strip().lower()
    return value


def parse_operator(operator: str, expected, actual):
    """Return (known, passed).  `known` is False when facts are missing."""
    if actual is None or (isinstance(actual, str) and actual.strip().lower() in MISSING_VALUES):
        return False, None
    op = (operator or "eq").lower()
    if op in {"gte", "lte", "gt", "lt", "between"}:
        number = _to_number(actual)
        if number is None:
            return False, None
        if op == "between":
            if not isinstance(expected, (list, tuple)) or len(expected) != 2:
                logger.warning("Invalid 'between' rule value: %r", expected)
                return True, False
            low, high = _to_number(expected[0]), _to_number(expected[1])
            if low is None or high is None:
                return True, False
            return True, low <= number <= high
        target = _to_number(expected)
        if target is None:
            return True, False
        return True, {
            "gte": number >= target,
            "lte": number <= target,
            "gt": number > target,
            "lt": number < target,
        }[op]
    if op in {"truthy", "falsy"}:
        if isinstance(actual, str):
            lowered = actual.strip().lower()
            if lowered in {"yes", "true", "1"}:
                actual = True
            elif lowered in {"no", "false", "0"}:
                actual = False
            else:
                return False, None
        passed = bool(actual) if op == "truthy" else not bool(actual)
        return True, passed
    if op == "in":
        if not isinstance(expected, (list, tuple, set)):
            expected = [expected]
        return True, _normalise(actual) in {_normalise(v) for v in expected}
    if op == "nin":
        if not isinstance(expected, (list, tuple, set)):
            expected = [expected]
        return True, _normalise(actual) not in {_normalise(v) for v in expected}
    if op == "neq":
        return True, _normalise(actual) != _normalise(expected)
    if op == "contains":
        return True, str(expected).lower() in str(actual).lower()
    # default eq
    if isinstance(actual, (int, float)) or isinstance(expected, (int, float)):
        left, right = _to_number(actual), _to_number(expected)
        if left is not None and right is not None:
            return True, left == right
    return True, _normalise(actual) == _normalise(expected)


def _expected_text(operator: str, expected) -> str:
    op = (operator or "eq").lower()
    if op == "between" and isinstance(expected, (list, tuple)) and len(expected) == 2:
        return f"{expected[0]} to {expected[1]}"
    if op in {"in", "nin"} and isinstance(expected, (list, tuple)):
        return ", ".join(format_value("", v) for v in expected)
    if op == "gte":
        return f"at least {format_value('', expected)}"
    if op == "lte":
        return f"at most {format_value('', expected)}"
    if op == "gt":
        return f"more than {format_value('', expected)}"
    if op == "lt":
        return f"less than {format_value('', expected)}"
    if op == "truthy":
        return "must be yes"
    if op == "falsy":
        return "must be no"
    if op == "neq":
        return f"not {format_value('', expected)}"
    return format_value("", expected)


def _evaluate_any_of(criterion, context: dict) -> RuleResult:
    """OR-group: passes if any sub-condition passes, needs info if none can pass yet."""
    from types import SimpleNamespace

    subs = []
    for spec in criterion.value or []:
        if not isinstance(spec, dict) or not spec.get("field"):
            continue
        subs.append(
            evaluate_criterion(
                SimpleNamespace(
                    field=spec["field"],
                    operator=spec.get("operator", "eq"),
                    value=spec.get("value"),
                    label=spec.get("label") or spec["field"].replace("_", " ").title(),
                    help_text=None,
                    is_hard=criterion.is_hard,
                ),
                context,
            )
        )

    if any(sub.status == "passed" for sub in subs):
        status = "passed"
        detail = "At least one alternative condition is met."
    elif subs and all(sub.status != "missing" for sub in subs):
        status = "failed"
        detail = "None of the alternative conditions are met."
    else:
        status = "missing"
        detail = "At least one of these facts is needed."

    actual = "; ".join(f"{sub.label}: {sub.actual}" for sub in subs)
    expected = " OR ".join(sub.expected for sub in subs)
    return RuleResult(
        field=criterion.field,
        label=criterion.label,
        operator="any_of",
        expected=expected,
        actual=actual,
        status=status,
        is_hard=criterion.is_hard,
        detail=detail,
        sub_results=subs,
    )


def evaluate_criterion(criterion, context: dict) -> RuleResult:
    if (criterion.operator or "").lower() == "any_of":
        return _evaluate_any_of(criterion, context)
    field_name = criterion.field
    actual_value = context.get(field_name)
    known, passed = parse_operator(criterion.operator, criterion.value, actual_value)
    actual_text = format_value(field_name, actual_value)
    expected_text = _expected_text(criterion.operator, criterion.value)

    if not known:
        return RuleResult(
            field=field_name,
            label=criterion.label,
            operator=criterion.operator,
            expected=expected_text,
            actual=actual_text,
            status="missing",
            is_hard=criterion.is_hard,
            detail="We need this information before deciding.",
        )

    if passed:
        detail = "Condition met."
        if criterion.help_text:
            detail = criterion.help_text
        return RuleResult(
            field=field_name,
            label=criterion.label,
            operator=criterion.operator,
            expected=expected_text,
            actual=actual_text,
            status="passed",
            is_hard=criterion.is_hard,
            detail=detail,
        )

    return RuleResult(
        field=field_name,
        label=criterion.label,
        operator=criterion.operator,
        expected=expected_text,
        actual=actual_text,
        status="failed",
        is_hard=criterion.is_hard,
        detail=f"Your value is {actual_text}; the condition is {expected_text}.",
    )


def _next_steps(scheme) -> list[str]:
    steps = []
    process = scheme.application_process or []
    if isinstance(process, list):
        for step in process[:3]:
            if isinstance(step, dict):
                steps.append(str(step.get("step") or step.get("title") or step))
            else:
                steps.append(str(step))
    if scheme.can_apply_online:
        steps.append(f"Apply or verify on the official portal: {scheme.official_url}")
    else:
        steps.append(f"Check the official source for the nearest office: {scheme.official_url}")
    return steps


def evaluate_scheme(scheme, context: dict) -> Assessment:
    rules = [evaluate_criterion(c, context) for c in scheme.criteria]
    hard_rules = [r for r in rules if r.is_hard]
    hard_failed = [r for r in hard_rules if r.status == "failed"]
    missing = [r for r in rules if r.status == "missing"]
    hard_passed = [r for r in hard_rules if r.status == "passed"]
    soft_failed = [r for r in rules if not r.is_hard and r.status == "failed"]

    if hard_failed:
        verdict = "ineligible"
    elif missing:
        verdict = "potentially_eligible"
    else:
        verdict = "eligible"

    total_hard = len(hard_rules) or 1
    score = int(round(len(hard_passed) / total_hard * 100))
    known = len(rules) - len(missing)
    confidence = int(round(known / len(rules) * 100)) if rules else 100

    reasons = []
    for rule in rules:
        if rule.status == "failed":
            reasons.append(f"{rule.label} — not met ({rule.detail})")
        elif rule.status == "missing":
            reasons.append(f"{rule.label} — needs your information")
    if verdict == "eligible" and not reasons:
        reasons.append("All stored eligibility conditions are met.")
    if soft_failed:
        reasons.append("Some preference conditions are not met, but they do not decide eligibility.")

    missing_payload = []
    seen = set()

    def _add_missing(field_name: str, detail: str):
        if not field_name or field_name in seen:
            return
        seen.add(field_name)
        spec = FIELD_SPECS.get(field_name, {})
        missing_payload.append(
            {
                "field": field_name,
                "label": spec.get("label", field_name.replace("_", " ").title()),
                "question": spec.get("question"),
                "detail": detail,
            }
        )

    for rule in missing:
        if rule.sub_results:
            for sub in rule.sub_results:
                if sub.status == "missing":
                    _add_missing(sub.field, rule.label)
        else:
            _add_missing(rule.field, rule.detail)

    if verdict == "eligible":
        summary = (
            f"You appear to meet all {len(rules)} checked condition(s) for {scheme.name}. "
            "The department makes the final decision after verifying your documents."
        )
    elif verdict == "potentially_eligible":
        summary = (
            f"You may qualify for {scheme.name}, but {len(missing)} condition(s) still need "
            "information. Add those details and run the check again."
        )
    else:
        summary = (
            f"Based on your profile you do not meet {len(hard_failed)} required condition(s) "
            f"for {scheme.name}."
        )

    return Assessment(
        scheme=scheme,
        verdict=verdict,
        score=score,
        confidence=confidence,
        rules=rules,
        reasons=reasons,
        missing=missing_payload,
        next_steps=_next_steps(scheme),
        summary=summary,
    )


def evaluate_all(context: dict, schemes: list | None = None) -> list[Assessment]:
    if schemes is None:
        from app.models import GovernmentScheme

        schemes = GovernmentScheme.query.filter_by(status="active").all()
    assessments = [evaluate_scheme(scheme, context) for scheme in schemes]
    assessments.sort(
        key=lambda a: (a.meta["order"], -a.score, -(a.scheme.view_count or 0), a.scheme.name)
    )
    return assessments


def summarise(assessments: list[Assessment]) -> dict:
    counts = {"eligible": 0, "potentially_eligible": 0, "ineligible": 0}
    for assessment in assessments:
        counts[assessment.verdict] += 1
    return {
        "total": len(assessments),
        "counts": counts,
        "actionable": counts["eligible"] + counts["potentially_eligible"],
    }


def aggregate_missing(assessments: list[Assessment], limit: int = 5) -> list[dict]:
    counts: dict[str, dict] = {}
    for assessment in assessments:
        for item in assessment.missing:
            entry = counts.setdefault(
                item["field"],
                {**item, "schemes": 0},
            )
            entry["schemes"] += 1
    ordered = sorted(counts.values(), key=lambda x: -x["schemes"])
    return ordered[:limit]


def recommend(context: dict, limit: int = 6) -> list[Assessment]:
    """Retrieve candidate schemes semantically, then apply the rule engine."""
    retrieved = get_retriever().for_profile(context, limit=max(limit * 3, 12))
    assessments = [evaluate_scheme(entry["scheme"], context) for entry in retrieved]
    actionable = [a for a in assessments if a.is_actionable]
    if len(actionable) < limit:
        # Fall back to the whole library so a sparse profile still gets value.
        seen = {a.scheme.id for a in assessments}
        for assessment in evaluate_all(context):
            if assessment.scheme.id not in seen and assessment.is_actionable:
                actionable.append(assessment)
            if len(actionable) >= limit:
                break
    actionable.sort(key=lambda a: (a.meta["order"], -a.score, -a.confidence))
    return actionable[:limit]


def persist_checks(user_id: int | None, assessments: list[Assessment], source: str = "dashboard", limit: int = 40) -> None:
    from app.models import EligibilityCheck

    try:
        for assessment in assessments[:limit]:
            db.session.add(
                EligibilityCheck(
                    user_id=user_id,
                    scheme_id=assessment.scheme.id,
                    verdict=assessment.verdict,
                    score=assessment.score,
                    reasons=[r.to_dict() for r in assessment.rules],
                    missing_fields=[m["field"] for m in assessment.missing],
                    source=source,
                )
            )
        db.session.commit()
    except Exception:
        db.session.rollback()
        logger.exception("Could not persist eligibility checks")
