"""Deterministic eligibility engine tests."""
from __future__ import annotations

from app.models import GovernmentScheme
from app.schemes.eligibility import (
    aggregate_missing,
    evaluate_all,
    evaluate_scheme,
    summarise,
)

FARMER_PROFILE = {
    "age": 42,
    "gender": "female",
    "state": "Tamil Nadu",
    "district": "Madurai",
    "area_type": "rural",
    "occupation": "farmer",
    "annual_income": 96000,
    "category": "obc",
    "family_size": 5,
    "landholding_acres": 1.5,
    "has_aadhaar": True,
    "has_bank_account": True,
    "is_bpl": True,
}


def test_farmer_is_eligible_for_pm_kisan(app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        assessment = evaluate_scheme(scheme, FARMER_PROFILE)
    assert assessment.verdict == "eligible"
    assert assessment.score == 100
    assert all(rule.status == "passed" for rule in assessment.rules)


def test_non_farmer_is_not_eligible(app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        assessment = evaluate_scheme(scheme, {**FARMER_PROFILE, "occupation": "salaried"})
    assert assessment.verdict == "ineligible"
    assert assessment.failed_rules
    assert "farmer" in " ".join(rule.detail.lower() for rule in assessment.failed_rules) or any(
        rule.status == "failed" for rule in assessment.rules
    )


def test_missing_fact_becomes_potentially_eligible(app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        profile = {key: value for key, value in FARMER_PROFILE.items() if key != "landholding_acres"}
        assessment = evaluate_scheme(scheme, profile)
    assert assessment.verdict == "potentially_eligible"
    assert any(item["field"] == "landholding_acres" for item in assessment.missing)


def test_evaluate_all_and_summary(app):
    with app.app_context():
        assessments = evaluate_all(FARMER_PROFILE)
        summary = summarise(assessments)
    assert summary["total"] == len(assessments) == 24
    assert summary["counts"]["eligible"] > 0
    assert summary["actionable"] >= summary["counts"]["eligible"]


def test_aggregate_missing_lists_questions(app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        assessments = [evaluate_scheme(scheme, {})]
    missing = aggregate_missing(assessments)
    assert missing
    assert {"field", "label", "question", "schemes"} <= set(missing[0])


def test_every_rule_has_an_explanation(app):
    with app.app_context():
        assessments = evaluate_all(FARMER_PROFILE)
    for assessment in assessments:
        for rule in assessment.rules:
            assert rule.label
            assert rule.status in {"passed", "failed", "missing"}
            assert rule.expected is not None
            assert rule.actual is not None


def test_assessment_serialises_for_api(app):
    with app.app_context():
        scheme = GovernmentScheme.query.filter_by(slug="pm-kisan").first()
        payload = evaluate_scheme(scheme, FARMER_PROFILE).to_dict()
    assert payload["slug"] == "pm-kisan"
    assert payload["verdict"] == "eligible"
    assert isinstance(payload["rules"], list)
    assert payload["data_status"] == "sample"
